"""Monta um projeto de karaokê a partir das faixas separadas: letra + sincronia pela IA."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

from . import letra as _letra
from . import silabas, sincronia
from .ia import Cancelado
from .projeto import Linha, Palavra, Projeto, Silaba

log = logging.getLogger(__name__)


def linha_de_palavras(ps: list[sincronia.Palavra], idioma: str, voz: str = "lead") -> Linha:
    return Linha([Palavra([Silaba(t, a, b) for t, a, b in sincronia.silabas_da_palavra(p, idioma)]) for p in ps],
                 voz=voz)


def buscar_letra(titulo: str, artista: str, duracao: float) -> str | None:
    try:
        return _letra.buscar(titulo, artista, duracao)
    except Exception as e:  # noqa: BLE001  (sem internet, LRCLIB fora do ar)
        log.warning("LRCLIB: %s", e)
        return None


def separar_titulo(titulo: str) -> tuple[str, str]:
    """'Queen - Somebody to Love (Official Video)' -> ('Somebody to Love', 'Queen')."""
    import re
    t = re.sub(r"\s*[\(\[][^)\]]*[\)\]]", "", titulo or "").strip()
    for sep in (" - ", " – ", " — ", " | "):
        if sep in t:
            a, m = t.split(sep, 1)
            return m.strip(), a.strip()
    return t, ""


def montar(titulo: str, artista: str, origem: str, audios: dict, duracao: float,
           texto_letra: str | None = None,
           progresso: Callable[[str, float], None] = lambda e, f: None,
           cancelado: Callable[[], bool] = lambda: False) -> Projeto:
    """Faz tudo: busca a letra (se não veio), baixa o Whisper (1ª vez), sincroniza e sugere backing.

    progresso(etapa, 0..1) com etapa em: "whisper", "letra", "voz", "ajuste", "backing"."""
    if not sincronia.whisper_pronto():
        sincronia.baixar_whisper(lambda f: progresso("whisper", f), cancelado)
    if cancelado():
        raise Cancelado()
    progresso("letra", 0.0)
    if texto_letra is None:
        texto_letra = buscar_letra(titulo, artista, duracao) or ""
    sinc, simples = _letra.analisar(texto_letra)
    linhas_txt = [l for l in simples if l.strip()]
    tempos_lrc: list[float | None] | None = None
    if sinc:
        pares = [(t, l) for t, l in sinc if l.strip()]
        linhas_txt = [l for _, l in pares]
        tempos_lrc = [t for t, _ in pares]
    idioma = silabas.idioma_do_texto(" ".join(linhas_txt)) if linhas_txt else None

    voz = sincronia.ler_16k(audios["lead"])
    frases, idioma_ouvido = sincronia.transcrever(
        voz, idioma, dica=" ".join(linhas_txt[:12]), progresso=lambda f: progresso("voz", f), cancelado=cancelado)
    idioma = idioma or ("en" if idioma_ouvido == "en" else "pt")
    ouvidas = [p for fr in frases for p in fr]

    p = Projeto(titulo=titulo, artista=artista, origem=origem, idioma=idioma, duracao=duracao,
                audios={k: str(Path(v).resolve()) for k, v in audios.items()})
    if linhas_txt:
        n_reouvir = [0]

        def reouvir(a: float, b: float, texto: str):
            if cancelado():
                raise Cancelado()
            n_reouvir[0] += 1
            progresso("ajuste", min(0.99, n_reouvir[0] / max(1, len(linhas_txt) * 0.3)))
            return sincronia.transcrever_trecho(voz, a, b, idioma, texto)
        alinhadas = sincronia.alinhar(linhas_txt, ouvidas, duracao, tempos_lrc, audio=voz, reouvir=reouvir)
    else:   # sem letra: a própria IA escreve
        alinhadas = sincronia.frases_em_linhas(frases)
    parenteses: list[Linha] = []
    for ps in alinhadas:
        principal, extra = separar_parenteses(ps)
        if principal:
            p.linhas.append(linha_de_palavras(principal, idioma))
        parenteses += [linha_de_palavras(g, idioma, "backing") for g in extra]

    ouvidas_back: list[Linha] = []
    if audios.get("backing"):
        try:
            back = sincronia.ler_16k(audios["backing"])
            fb, _ = sincronia.transcrever(back, idioma, dica=" ".join(linhas_txt[:12]),
                                          progresso=lambda f: progresso("backing", f), cancelado=cancelado)
            ouvidas_back = [linha_de_palavras(ps, idioma, "backing")
                           for ps in sincronia.sugestoes_backing(fb, alinhadas)
                           if not any(abs(ps[0].ini - x.ini) < 1.5 for x in parenteses)]
        except Cancelado:
            raise
        except Exception as e:  # noqa: BLE001  (sugestão é bônus: sem ela o projeto segue)
            log.warning("sugestões de backing: %s", e)
    for l in parenteses + ouvidas_back:
        l.ativa = False          # sugestão: só entra no vídeo se a pessoa marcar
        p.linhas.append(l)
    p.ordenar()
    return p


def separar_parenteses(ps: list[sincronia.Palavra]):
    """'Take a look in the mirror and cry (and cry)': o que está entre parênteses é backing."""
    principal: list[sincronia.Palavra] = []
    grupos: list[list[sincronia.Palavra]] = []
    dentro = False
    for p in ps:
        t = p.texto
        abre = t.startswith("(")
        if abre:
            dentro = True
            grupos.append([])
        fecha = dentro and t.rstrip(",.!?;:").endswith(")")
        limpo = t.replace("(", "").replace(")", "")
        if dentro:
            if limpo:
                grupos[-1].append(sincronia.Palavra(limpo, p.ini, p.fim, p.prob))
        else:
            principal.append(p)
        if fecha:
            dentro = False
    return principal, [g for g in grupos if g]


def projeto_de_faixas(pasta: Path) -> dict:
    """Acha lead/backing/instrumental numa pasta de músicas separadas pelo app."""
    from . import textos
    achados = {}
    for f in Path(pasta).iterdir():
        for faixa in ("lead", "backing", "instrumental"):
            for cod in ("pt", "en"):
                nome = (textos.PT if cod == "pt" else textos.EN)["faixa_" + faixa]
                if f.stem.endswith(" - " + nome):
                    achados.setdefault(faixa, f)
    return achados
