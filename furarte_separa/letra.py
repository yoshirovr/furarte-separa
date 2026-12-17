"""Letras: busca no LRCLIB (grátis, sem conta) e lê o formato LRC.

A letra fica guardada como texto: se tiver marcas de tempo [mm:ss.xx] é sincronizada
(destaca a linha da vez), senão é texto simples (rola devagar até o fim da música).
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request

from . import REPO, VERSAO

API = "https://lrclib.net/api/search"
_TEMPO = re.compile(r"\[(\d{1,3}):(\d{1,2}(?:[.,]\d{1,3})?)\]")
_TAG = re.compile(r"^\[[a-zA-Z]+:.*\]$")     # [ar:...], [ti:...], [offset:...]


def buscar(musica: str, artista: str = "", duracao: float = 0, timeout: float = 12) -> str | None:
    """Devolve a letra (LRC se tiver sincronizada, senão texto simples) ou None se não achou."""
    musica, artista = (musica or "").strip(), (artista or "").strip()
    if not musica:
        return None
    tentativas = []
    if artista:
        tentativas.append({"track_name": musica, "artist_name": artista})
    tentativas.append({"q": f"{artista} {musica}".strip()})
    for params in tentativas:
        url = API + "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={
            "User-Agent": f"FurArteSepara/{VERSAO} (https://github.com/{REPO})"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            res = json.loads(r.read().decode("utf-8"))
        melhor = escolher(res if isinstance(res, list) else [], duracao)
        if melhor:
            return melhor
    return None


def escolher(res: list[dict], duracao: float) -> str | None:
    """A melhor: duração parecida (até 4 s) e sincronizada primeiro."""
    def nota(d: dict) -> tuple:
        dif = abs(float(d.get("duration") or 0) - duracao) if duracao else 0
        return (dif > 4, not d.get("syncedLyrics"), dif)
    bons = [d for d in res if not d.get("instrumental") and (d.get("syncedLyrics") or d.get("plainLyrics"))]
    if duracao:
        perto = [d for d in bons if abs(float(d.get("duration") or 0) - duracao) <= 15]
        bons = perto or []
    if not bons:
        return None
    d = min(bons, key=nota)
    return (d.get("syncedLyrics") or d.get("plainLyrics") or "").strip() or None


def analisar(texto: str) -> tuple[list[tuple[float, str]] | None, list[str]]:
    """(linhas com tempo, ou None se não for sincronizada; linhas de texto simples)."""
    sinc: list[tuple[float, str]] = []
    simples: list[str] = []
    for bruta in (texto or "").replace("\r", "").split("\n"):
        linha = bruta.strip()
        if _TAG.match(linha) and not _TEMPO.match(linha):
            continue
        tempos = []
        while True:
            m = _TEMPO.match(linha)
            if not m:
                break
            tempos.append(int(m.group(1)) * 60 + float(m.group(2).replace(",", ".")))
            linha = linha[m.end():].lstrip()
        linha = re.sub(r"<\d{1,3}:\d{1,2}(?:[.,]\d{1,3})?>", "", linha).strip()   # tempo por palavra
        if tempos:
            sinc.extend((t, linha) for t in tempos)
        simples.append(linha)
    while simples and not simples[0]:
        simples.pop(0)
    while simples and not simples[-1]:
        simples.pop()
    if sinc:
        sinc.sort(key=lambda x: x[0])
        return sinc, [l for _, l in sinc]
    return None, simples


def sincronizada(texto: str) -> bool:
    return analisar(texto)[0] is not None


def linha_em(sinc: list[tuple[float, str]], t: float) -> int:
    """Índice da linha que está valendo no tempo t (-1 = antes da primeira)."""
    i = -1
    for n, (tt, _) in enumerate(sinc):
        if tt <= t:
            i = n
        else:
            break
    return i
