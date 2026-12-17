"""Um trabalho = uma música (link ou arquivo) → pasta com as faixas separadas."""
from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import caminhos, ia, youtube
from .textos import t

log = logging.getLogger("furarte")

FAIXAS = ("lead", "backing", "instrumental", "voz", "karaoke")   # ordem na tela
PRECISA_LEAD = {"lead", "backing", "karaoke"}
MAX_MIN = 20        # músicas mais longas gastariam memória demais (cada faixa fica inteira na memória)

Progresso = Callable[[str, float], None]     # (texto da etapa, 0..1 do trabalho todo)


class Cancelado(Exception):
    pass


@dataclass
class Trabalho:
    origem: str                     # link ou caminho do arquivo
    faixas: list[str]
    formato: str = "mp3"
    titulo: str = ""
    estado: str = "esperando"       # esperando / rodando / pronto / erro / cancelado
    erro: str = ""
    progresso: float = 0.0
    etapa: str = ""
    pasta: Path | None = None
    arquivos: dict[str, Path] = field(default_factory=dict)
    segundos: float = 0.0

    @property
    def eh_link(self) -> bool:
        return not Path(self.origem).is_file() and youtube.parece_link(self.origem)


def nome_arquivo(s: str, limite: int = 80) -> str:
    """Tira o que o Windows não aceita em nome de arquivo."""
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", s or "")
    s = re.sub(r"\s+", " ", s).strip(" .")
    return (s[:limite].rstrip(" .") or "musica")


def _pasta_nova(base: Path, nome: str) -> Path:
    p = base / nome
    n = 2
    while p.exists():
        p = base / f"{nome} ({n})"
        n += 1
    p.mkdir(parents=True)
    return p


def executar(tr: Trabalho, progresso: Progresso, cancelado: Callable[[], bool] = lambda: False) -> None:
    """Roda o trabalho todo (na thread de quem chamar). Preenche tr.pasta e tr.arquivos."""
    inicio = time.time()
    quer_lead = bool(PRECISA_LEAD & set(tr.faixas))
    baixado: Path | None = None

    def checar() -> None:
        if cancelado():
            raise Cancelado()

    try:
        # 1. a IA (só na primeira vez)
        faltam = [m for m in ia.modelos_faltando() if m is ia.INST or (quer_lead and m is ia.LEAD)]
        for k, m in enumerate(faltam):
            ia.baixar_modelo(m, lambda f, k=k: progresso(t("etapa_ia", n=k + 1, total=len(faltam), p=int(f * 100)),
                                                         0.0), cancelado)
        checar()

        # 2. a música
        if tr.eh_link:
            progresso(t("etapa_info"), 0.0)
            inf = youtube.info(tr.origem)
            tr.titulo = inf["titulo"]
            if inf["duracao"] > MAX_MIN * 60:
                raise RuntimeError(t("erro_longa", m=MAX_MIN))
            checar()
            baixado = youtube.baixar_audio(tr.origem, caminhos.pasta_temp(),
                                           lambda f: progresso(t("etapa_baixando"), 0.08 * f), cancelado)
            arquivo = baixado
        else:
            arquivo = Path(tr.origem)
            tr.titulo = tr.titulo or arquivo.stem
        checar()
        progresso(t("etapa_lendo"), 0.08)
        mix = ia.ler_audio(arquivo)
        if mix.shape[1] > MAX_MIN * 60 * ia.TAXA:
            raise RuntimeError(t("erro_longa", m=MAX_MIN))
        checar()

        # 3. separa
        def prog_ia(f: float) -> None:
            if quer_lead and f > 0.5:
                progresso(t("etapa_lead"), 0.1 + 0.8 * f)
            else:
                progresso(t("etapa_voz"), 0.1 + 0.8 * f)
        try:
            out = ia.separar(mix, quer_lead, prog_ia, cancelado)
        except ia.Cancelado:
            raise Cancelado() from None
        if "karaoke" in tr.faixas:
            out["karaoke"] = out["instrumental"] + out["backing"]
        del mix

        # 4. grava
        base = nome_arquivo(tr.titulo)
        tr.pasta = _pasta_nova(caminhos.pasta_saida(), base)
        escolhidas = [f for f in FAIXAS if f in tr.faixas]
        for k, f in enumerate(escolhidas):
            checar()
            progresso(t("etapa_salvando"), 0.9 + 0.1 * k / len(escolhidas))
            destino = tr.pasta / f"{base} - {t('faixa_' + f)}.{tr.formato}"
            ia.gravar_audio(out[f], destino)
            tr.arquivos[f] = destino
        tr.segundos = time.time() - inicio
        progresso(t("etapa_pronto"), 1.0)
        log.info("separou %s em %.0f s (%s)", tr.titulo, tr.segundos, "placa" if ia.usando_gpu() else "processador")
    except BaseException as e:
        # não deixa pasta pela metade
        for arq in tr.arquivos.values():
            arq.unlink(missing_ok=True)
        tr.arquivos.clear()
        if tr.pasta and tr.pasta.is_dir():
            for sobra in tr.pasta.glob("*.tmp.*"):
                sobra.unlink(missing_ok=True)
            if not any(tr.pasta.iterdir()):
                tr.pasta.rmdir()
        tr.pasta = None
        if isinstance(e, (youtube.Cancelado, ia.Cancelado)):
            raise Cancelado() from None
        raise
    finally:
        if baixado:
            baixado.unlink(missing_ok=True)
