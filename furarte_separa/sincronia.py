"""Sincronia da letra com a voz, pela IA Whisper (faster-whisper, roda no próprio PC).

O Whisper ouve a voz principal já separada (sem instrumento atrapalhando) e devolve cada palavra com
o tempo em que ela começa e termina. Depois a letra certa (do LRCLIB ou digitada) é casada com essas
palavras: o texto vem da letra, o tempo vem da IA. Onde a IA não ouviu, o tempo é repartido entre as
palavras vizinhas que ela ouviu. Sem letra, o próprio Whisper escreve.
"""
from __future__ import annotations

import difflib
import hashlib
import logging
import re
import subprocess
import threading
import unicodedata
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import caminhos, silabas
from .ia import Cancelado, _SEM_JANELA, _ffmpeg

log = logging.getLogger(__name__)

# Whisper "small" multilíngue (CTranslate2), fixado num commit pra não mudar por baixo
WHISPER_REPO = "https://huggingface.co/Systran/faster-whisper-small/resolve/536b0662742c02347bc0e980a01041f333bce120/"
WHISPER_ARQS = {   # arquivo: (sha256, tamanho)
    "config.json": ("b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828", 2370),
    "model.bin": ("3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671", 483546902),
    "tokenizer.json": ("fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab", 2203239),
    "vocabulary.txt": ("34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913", 459861),
}
WHISPER_MB = sum(t for _, t in WHISPER_ARQS.values()) // 1_000_000
TAXA = 16000
_lock = threading.Lock()
_modelo = None


@dataclass
class Palavra:
    texto: str
    ini: float
    fim: float
    prob: float = 1.0


# ------------------------------------------------------------ modelo
def disponivel() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except Exception as e:  # noqa: BLE001
        log.warning("faster-whisper não carregou: %s", e)
        return False


def pasta_whisper() -> Path:
    p = caminhos.pasta_bin() / "modelos" / "whisper-small"
    p.mkdir(parents=True, exist_ok=True)
    return p


def whisper_pronto() -> bool:
    p = pasta_whisper()
    return all((p / a).is_file() and (p / a).stat().st_size == t for a, (_, t) in WHISPER_ARQS.items())


def baixar_whisper(progresso: Callable[[float], None] = lambda p: None,
                   cancelado: Callable[[], bool] = lambda: False) -> None:
    with _lock:
        pasta = pasta_whisper()
        total = sum(t for _, t in WHISPER_ARQS.values())
        feito_antes = 0
        for nome, (sha, tam) in WHISPER_ARQS.items():
            destino = pasta / nome
            if destino.is_file() and destino.stat().st_size == tam:
                feito_antes += tam
                continue
            tmp = destino.with_suffix(destino.suffix + ".part")
            h = hashlib.sha256()
            req = urllib.request.Request(WHISPER_REPO + nome, headers={"User-Agent": "FurArteSepara"})
            with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
                feito = 0
                while True:
                    if cancelado():
                        f.close()
                        tmp.unlink(missing_ok=True)
                        raise Cancelado()
                    bloco = r.read(1 << 18)
                    if not bloco:
                        break
                    f.write(bloco)
                    h.update(bloco)
                    feito += len(bloco)
                    progresso((feito_antes + feito) / total)
            if h.hexdigest() != sha:
                tmp.unlink(missing_ok=True)
                raise RuntimeError(f"o arquivo baixado da IA Whisper não bate com o esperado: {nome}")
            tmp.replace(destino)
            feito_antes += tam
        log.info("Whisper pronto em %s", pasta)


def _carregar():
    global _modelo
    with _lock:
        if _modelo is None:
            from faster_whisper import WhisperModel
            import os
            nucleos = max(1, (os.cpu_count() or 4) - 1)
            _modelo = WhisperModel(str(pasta_whisper()), device="cpu", compute_type="int8", cpu_threads=nucleos)
        return _modelo


def ler_16k(arquivo: Path):
    """Áudio mono 16 kHz (o que o Whisper quer)."""
    import numpy as np
    r = subprocess.run([_ffmpeg(), "-v", "error", "-i", str(arquivo), "-vn", "-ac", "1", "-ar", str(TAXA),
                        "-f", "f32le", "-"], capture_output=True, creationflags=_SEM_JANELA)
    if r.returncode != 0:
        raise RuntimeError("o ffmpeg não conseguiu ler " + Path(arquivo).name)
    return np.frombuffer(r.stdout, np.float32).copy()


# ------------------------------------------------------------ transcrição
def transcrever(audio, idioma: str | None = None, dica: str = "",
                progresso: Callable[[float], None] = lambda p: None,
                cancelado: Callable[[], bool] = lambda: False) -> tuple[list[list[Palavra]], str]:
    """(frases com as palavras e tempos, idioma). `audio` = mono 16 kHz."""
    modelo = _carregar()
    dur = len(audio) / TAXA
    segs, info = modelo.transcribe(
        audio, language=idioma, task="transcribe", beam_size=5, word_timestamps=True,
        vad_filter=True, vad_parameters={"min_silence_duration_ms": 400, "speech_pad_ms": 200},
        condition_on_previous_text=False, initial_prompt=dica[:400] or None,
        no_speech_threshold=0.5)
    frases: list[list[Palavra]] = []
    for s in segs:
        if cancelado():
            raise Cancelado()
        ps = [Palavra(w.word.strip(), float(w.start), float(w.end), float(w.probability))
              for w in (s.words or []) if w.word.strip()]
        if ps:
            frases.append(ps)
        progresso(min(1.0, float(s.end) / dur) if dur else 0.0)
    return frases, info.language


def transcrever_trecho(audio, ini: float, fim: float, idioma: str | None, texto: str) -> list[Palavra]:
    """Ouve de novo só um pedaço (sem pular silêncio), já sabendo o que deve ser cantado ali."""
    modelo = _carregar()
    pedaco = audio[int(ini * TAXA): int(fim * TAXA)]
    if len(pedaco) < TAXA // 2:
        return []
    segs, _ = modelo.transcribe(pedaco, language=idioma, beam_size=1, word_timestamps=True, vad_filter=False,
                                condition_on_previous_text=False, initial_prompt=texto[:300] or None)
    return [Palavra(w.word.strip(), ini + float(w.start), ini + float(w.end), float(w.probability))
            for sg in segs for w in (sg.words or []) if w.word.strip()]


# ------------------------------------------------------------ casar letra com as palavras ouvidas
def normal(p: str) -> str:
    p = unicodedata.normalize("NFD", p.lower())
    p = "".join(c for c in p if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]", "", p)


def energia(audio, passo: float = 0.02):
    """Onde tem voz: (tempos dos quadros de 20 ms, True/False por quadro)."""
    import numpy as np
    n = int(TAXA * passo)
    q = len(audio) // n
    if q == 0:
        return np.zeros(0), np.zeros(0, bool)
    rms = np.sqrt((audio[: q * n].reshape(q, n) ** 2).mean(axis=1) + 1e-12)
    ref = np.percentile(rms, 95)
    ativa = rms > max(ref * 0.08, 1e-4)
    # tapa buraquinhos (consoantes, respiração curta): dilata e depois erode
    jan = np.ones(9)
    dil = np.convolve(ativa.astype(float), jan, "same") > 0
    fechado = np.convolve(dil.astype(float), jan, "same") >= len(jan) - 0.5
    return np.arange(q) * passo, fechado | ativa


class _Voz:
    def __init__(self, audio) -> None:
        import numpy as np
        self.np = np
        self.t, self.ativa = energia(audio) if audio is not None else (None, None)

    def recorte(self, a: float, b: float):
        """Quadros com voz entre a e b (ou None se não sei)."""
        if self.t is None or b - a < 0.05:
            return None
        np = self.np
        i, j = np.searchsorted(self.t, a), np.searchsorted(self.t, b)
        ts = self.t[i:j][self.ativa[i:j]]
        return ts if len(ts) >= 3 else None


def _mediana(xs):
    xs = sorted(xs)
    return xs[len(xs) // 2] if xs else None


def alinhar(linhas: list[str], ouvidas: list[Palavra], duracao: float,
            tempos_lrc: list[float | None] | None = None, audio=None,
            reouvir: Callable[[float, float, str], list[Palavra]] | None = None) -> list[list[Palavra]]:
    """Dá tempo a cada palavra da letra. Devolve, pra cada linha, as palavras com ini/fim.

    audio = voz principal mono 16 kHz (pra saber onde tem voz); reouvir(ini, fim, texto) = transcreve só
    aquele trecho de novo (pra linhas que a IA pulou)."""
    letra: list[tuple[int, str]] = [(i, w) for i, l in enumerate(linhas) for w in l.split()]
    if not letra:
        return [[] for _ in linhas]
    n = len(letra)
    nl = len(linhas)
    voz = _Voz(audio)
    a = [normal(w) for _, w in letra]
    pal_da_linha: list[list[int]] = [[] for _ in linhas]
    for k, (i, _) in enumerate(letra):
        pal_da_linha[i].append(k)
    tempos: list[tuple[float, float] | None] = [None] * n
    confia = [False] * n

    def casar(ks: list[int], ouv: list[Palavra]) -> None:
        b = [normal(p.texto) for p in ouv]
        sm = difflib.SequenceMatcher(None, [a[k] for k in ks], b, autojunk=False)
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op == "equal":
                for d in range(i2 - i1):
                    p = ouv[j1 + d]
                    tempos[ks[i1 + d]] = (p.ini, p.fim)
                    confia[ks[i1 + d]] = True
            elif op == "replace" and (i2 - i1) <= 2 * (j2 - j1) + 1 and (j2 - j1) <= 2 * (i2 - i1) + 1:
                # ouviu outra coisa no lugar ("virundum"): usa o tempo do trecho
                ini, fim = ouv[j1].ini, ouv[j2 - 1].fim
                _repartir(tempos, a, ks[i1:i2], ini, fim, None)

    casar(list(range(n)), ouvidas)

    # ---- com LRC: a linha manda, a IA acerta dentro dela
    if tempos_lrc and any(t is not None for t in tempos_lrc):
        lrc = list(tempos_lrc)
        for i in range(nl):           # linhas sem tempo herdam da anterior
            if lrc[i] is None:
                lrc[i] = lrc[i - 1] if i else 0.0
        # diferença entre o LRC e esse áudio (versões diferentes, intro mais longa...), linha a linha
        dif = [None] * nl
        for i in range(nl):
            ks = pal_da_linha[i]
            if ks and confia[ks[0]]:
                dif[i] = tempos[ks[0]][0] - lrc[i]
        geral = _mediana([d for d in dif if d is not None]) or 0.0
        ok = [d for d in dif if d is not None]
        cor = []
        for i in range(nl):
            perto = [dif[j] for j in range(max(0, i - 4), min(nl, i + 5)) if dif[j] is not None
                     and abs(dif[j] - geral) < 8]
            cor.append(_mediana(perto) if len(perto) >= 2 else geral)
        if len(ok) < 3:
            cor = [geral if len(ok) else 0.0] * nl
        ini_l = [max(0.0, lrc[i] + cor[i]) for i in range(nl)]
        for i in range(1, nl):
            ini_l[i] = max(ini_l[i], ini_l[i - 1])
        fim_l = [ini_l[i + 1] if i + 1 < nl else duracao for i in range(nl)]
        # casamento longe da linha = engano
        for i in range(nl):
            for k in pal_da_linha[i]:
                if tempos[k] and not (ini_l[i] - 1.5 <= tempos[k][0] <= fim_l[i] + 1.0):
                    tempos[k] = None
                    confia[k] = False
        # linha que a IA pulou: ouve de novo só aquele trecho
        if reouvir:
            for i in range(nl):
                ks = pal_da_linha[i]
                if not ks or sum(confia[k] for k in ks) * 2 >= len(ks):
                    continue
                a0, b0 = max(0.0, ini_l[i] - 0.4), min(duracao, max(fim_l[i], ini_l[i] + 1.5) + 0.3)
                try:
                    ouv = [p for p in reouvir(a0, b0, linhas[i]) if a0 - 0.1 <= p.ini <= b0]
                except Exception as e:  # noqa: BLE001
                    log.warning("reouvir %.1f-%.1f: %s", a0, b0, e)
                    ouv = []
                if ouv:
                    livres = [k for k in ks if not confia[k]]
                    casar(livres, ouv)
        # preenche dentro de cada linha
        for i in range(nl):
            ks = pal_da_linha[i]
            if not ks:
                continue
            if tempos[ks[0]] is None:
                tempos[ks[0]] = (ini_l[i], ini_l[i])
                _preencher(tempos, a, ks, ini_l[i], fim_l[i], voz, ancora_ini=True)
            else:
                _preencher(tempos, a, ks, ini_l[i], fim_l[i], voz)
    else:
        _preencher(tempos, a, list(range(n)), 0.0, duracao, voz)

    # sem voltar no tempo, duração mínima e máxima
    ult = 0.0
    saida: list[list[Palavra]] = [[] for _ in linhas]
    for k, ((i, w), t) in enumerate(zip(letra, tempos)):
        ini, fim = t
        ini = max(ini, ult)
        fim = max(fim, ini + 0.08)
        prox = next((tempos[q][0] for q in range(k + 1, n) if tempos[q]), None)
        if prox is not None and fim > prox and prox > ini + 0.08:
            fim = prox
        ultima_da_linha = k + 1 >= n or letra[k + 1][0] != i
        fim = min(fim, ini + (8.0 if ultima_da_linha else 3.0))
        saida[i].append(Palavra(w, round(ini, 3), round(fim, 3), 1.0 if confia[k] else 0.5))
        ult = fim
    return saida


def _preencher(tempos, a, ks: list[int], ini: float, fim: float, voz: _Voz, ancora_ini: bool = False) -> None:
    """Palavras sem tempo (em ks) ganham tempo entre as vizinhas conhecidas, só onde tem voz."""
    if ancora_ini:
        tempos[ks[0]] = None
    p = 0
    m = len(ks)
    while p < m:
        if tempos[ks[p]] is not None:
            p += 1
            continue
        q = p
        while q < m and tempos[ks[q]] is None:
            q += 1
        a0 = tempos[ks[p - 1]][1] if p > 0 else ini
        b0 = tempos[ks[q]][0] if q < m else fim
        qtd = q - p
        if q >= m:   # fim da linha: termina onde a voz para (não no começo da próxima linha)
            ts = voz.recorte(a0, b0)
            if ts is not None:
                b0 = min(b0, float(ts[-1]) + 0.1)
            else:
                b0 = min(b0, a0 + 0.5 * qtd + 0.4)
        if p == 0 and not ancora_ini:
            ts = voz.recorte(a0, b0)
            if ts is not None:
                a0 = max(a0, float(ts[0]))
        if b0 - a0 < 0.1 * qtd:
            b0 = a0 + 0.1 * qtd
        _repartir(tempos, a, ks[p:q], a0, b0, voz)
        p = q


def _repartir(tempos, a, ks, ini, fim, voz: _Voz | None) -> None:
    pesos = [max(1, len(a[k])) + 1 for k in ks]
    total = sum(pesos)
    ts = voz.recorte(ini, fim) if voz is not None else None
    if ts is not None and len(ts) >= 2 * len(ks):
        # anda só pelos quadros com voz: pausa no meio não vira sílaba esticada
        acum = 0
        for k, w in zip(ks, pesos):
            i0 = int(len(ts) * acum / total)
            acum += w
            i1 = max(i0, int(len(ts) * acum / total) - 1)
            tempos[k] = (float(ts[i0]), float(ts[i1]) + 0.02)
        return
    t = ini
    for k, w in zip(ks, pesos):
        d = (fim - ini) * w / total
        tempos[k] = (t, t + d * 0.92)
        t += d


# ------------------------------------------------------------ sílabas
def silabas_da_palavra(p: Palavra, idioma: str) -> list[tuple[str, float, float]]:
    """Reparte o tempo da palavra entre as sílabas. Nota longa ("amoooor") fica na última sílaba."""
    partes = silabas.dividir(p.texto, idioma)
    n = len(partes)
    dur = p.fim - p.ini
    if n == 1:
        return [(partes[0], p.ini, p.fim)]
    pesos = [max(1, sum(c.isalpha() for c in s)) for s in partes]
    total = sum(pesos)
    normal_por_letra = 0.075
    if dur <= total * normal_por_letra * 1.6:
        durs = [dur * w / total for w in pesos]
    else:   # palavra esticada: as primeiras no ritmo normal, o resto vai pra última
        durs = [min(dur * w / total, max(0.12, w * normal_por_letra)) for w in pesos[:-1]]
        durs.append(dur - sum(durs))
    out, t = [], p.ini
    for s, d in zip(partes, durs):
        out.append((s, round(t, 3), round(t + d, 3)))
        t += d
    return out


# ------------------------------------------------------------ sem letra: frases do próprio Whisper
def frases_em_linhas(frases: list[list[Palavra]], max_palavras: int = 8) -> list[list[Palavra]]:
    """Quebra as frases do Whisper em linhas de karaokê (pausa > 0,6 s ou palavras demais)."""
    linhas: list[list[Palavra]] = []
    for fr in frases:
        atual: list[Palavra] = []
        for p in fr:
            if atual and (p.ini - atual[-1].fim > 0.6 or len(atual) >= max_palavras):
                linhas.append(atual)
                atual = []
            atual.append(p)
        if atual:
            linhas.append(atual)
    return linhas


# ------------------------------------------------------------ sugestões de backing
def sugestoes_backing(frases: list[list[Palavra]], lead: list[list[Palavra]]) -> list[list[Palavra]]:
    """Frases que a IA ouviu na faixa de backing. Tira o que é só eco da voz principal (mesmas palavras
    na mesma hora) e o que ela ouviu com pouca certeza."""
    principal = [(normal(p.texto), p.ini, p.fim) for l in lead for p in l]
    out = []
    for fr in frases_em_linhas(frases, 7):
        boas = [p for p in fr if p.prob >= 0.35]
        if len(boas) < max(1, len(fr) // 2):
            continue
        eco = 0
        for p in fr:
            np_ = normal(p.texto)
            if any(np_ == w and abs(p.ini - i) < 0.35 for w, i, _ in principal):
                eco += 1
        if eco >= len(fr) * 0.6:
            continue
        out.append(fr)
    return out
