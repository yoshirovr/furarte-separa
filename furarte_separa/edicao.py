"""Mexidas na letra que o editor faz: trocar o texto, dividir/juntar sílabas e linhas, empurrar no tempo.

No campo de texto, "/" separa sílabas e "|" quebra a linha em duas. Ex.: "Ca/da ma/nhã | eu a/cor/do".
"""
from __future__ import annotations

from . import silabas
from .projeto import Linha, Palavra, Silaba

MIN_SIL = 0.05


def texto_com_silabas(l: Linha) -> str:
    return " ".join("/".join(s.texto for s in p.silabas) for p in l.palavras)


def _ler(texto: str, idioma: str) -> list[list[list[str]]]:
    """'Ca/da ma/nhã | eu' -> [[['Ca','da'], ['ma','nhã']], [['eu']]]. Palavra sem "/" é dividida sozinha."""
    linhas = []
    for parte in texto.split("|"):
        pals = []
        for w in parte.split():
            if "/" in w:
                sil = [s for s in w.split("/") if s]
            else:
                sil = silabas.dividir(w, idioma)
            if sil:
                pals.append(sil)
        if pals:
            linhas.append(pals)
    return linhas


def _pesos(textos: list[str]) -> list[float]:
    return [max(1, sum(c.isalnum() for c in x)) + 0.5 for x in textos]


def _repartir(ini: float, fim: float, pesos: list[float]) -> list[tuple[float, float]]:
    total = sum(pesos) or 1
    out, t = [], ini
    for w in pesos:
        d = (fim - ini) * w / total
        out.append((t, t + d))
        t += d
    return out


def refazer(l: Linha, texto: str, idioma: str) -> list[Linha]:
    """Troca o texto da linha mantendo os tempos que dá pra manter. Pode devolver mais de uma linha."""
    novas = _ler(texto, idioma)
    if not novas:
        return []
    velhas_pal = l.palavras
    velhas_sil = l.silabas()
    todas = [p for ln in novas for p in ln]
    n_sil = sum(len(p) for p in todas)
    tempos_pal: list[tuple[float, float]]
    if n_sil == len(velhas_sil):                       # só mudou a grafia: cada sílaba fica no lugar
        it = iter(velhas_sil)
        palavras = []
        for p in todas:
            sil = []
            for s in p:
                v = next(it)
                sil.append(Silaba(s, v.ini, v.fim))
            palavras.append(Palavra(sil))
    else:
        if len(todas) == len(velhas_pal):               # mesmas palavras, sílabas diferentes
            tempos_pal = [(p.ini, p.fim) for p in velhas_pal]
        else:                                           # reparte a linha toda pelo tamanho das palavras
            tempos_pal = _repartir(l.ini, max(l.fim, l.ini + 0.2 * len(todas)), _pesos(["".join(p) for p in todas]))
            tempos_pal = [(a, a + (b - a) * 0.94) for a, b in tempos_pal]
        palavras = []
        for sil, (a, b) in zip(todas, tempos_pal):
            palavras.append(Palavra([Silaba(s, x, y) for s, (x, y) in zip(sil, _repartir(a, b, _pesos(sil)))]))
    out, k = [], 0
    for ln in novas:
        out.append(Linha(palavras[k:k + len(ln)], voz=l.voz, ativa=l.ativa))
        k += len(ln)
    return out


def nova(texto: str, ini: float, idioma: str, voz: str = "lead") -> list[Linha]:
    pals = [p for ln in _ler(texto, idioma) for p in ln]
    if not pals:
        return []
    dur = sum(0.12 + 0.07 * len("".join(p)) for p in pals)
    tempos = _repartir(ini, ini + dur, _pesos(["".join(p) for p in pals]))
    palavras = [Palavra([Silaba(s, x, y) for s, (x, y) in zip(sil, _repartir(a, a + (b - a) * 0.94, _pesos(sil)))])
                for sil, (a, b) in zip(pals, tempos)]
    linhas, k = [], 0
    for ln in _ler(texto, idioma):
        linhas.append(Linha(palavras[k:k + len(ln)], voz=voz))
        k += len(ln)
    return linhas


def deslocar(l: Linha, dt: float) -> None:
    dt = max(dt, -l.ini)
    for s in l.silabas():
        s.ini += dt
        s.fim += dt


def juntar(a: Linha, b: Linha) -> Linha:
    return Linha(a.palavras + b.palavras, voz=a.voz, ativa=a.ativa or b.ativa)


def esticar(l: Linha, ini: float, fim: float) -> None:
    """Muda o começo e o fim da linha inteira, esticando/encolhendo as sílabas na mesma proporção."""
    a0, b0 = l.ini, l.fim
    if b0 - a0 < 0.01 or fim - ini < 0.05:
        return
    k = (fim - ini) / (b0 - a0)
    for s in l.silabas():
        s.ini = ini + (s.ini - a0) * k
        s.fim = ini + (s.fim - a0) * k


def consertar(l: Linha) -> None:
    """Sem sílaba de trás pra frente nem passando por cima da seguinte."""
    sil = l.silabas()
    for i, s in enumerate(sil):
        if i:
            s.ini = max(s.ini, sil[i - 1].ini + 0.01)
            if sil[i - 1].fim > s.ini:
                sil[i - 1].fim = s.ini
        s.fim = max(s.fim, s.ini + MIN_SIL)
