"""Divide palavras em sílabas (português e inglês) pra pintar a letra sílaba por sílaba.

Não precisa ser perfeito: é o ponto de partida, e no editor dá pra juntar e separar sílabas.
O que importa pro karaokê é ter um pedaço pra cada nota cantada.
"""
from __future__ import annotations

import re

VOGAIS = set("aeiouáéíóúâêôãõàüyAEIOUÁÉÍÓÚÂÊÔÃÕÀÜY")
_ACENTO_FORTE = set("áéíóúâêôÁÉÍÓÚÂÊÔ")
# consoante + l/r que fica junto no começo da sílaba (pra-to, a-bra-ço, ca-bra, a-tlas)
_GRUPOS = {a + b for a in "pbtdcfgvk" for b in "lr"} | {"tl"}
# dígrafos que não se separam (ca-chor-ro, fi-lho, ni-nho, que-ro, guer-ra) + inglês (th, sh, ph, wh, ck)
_DIGRAFOS = {"ch", "lh", "nh", "qu", "gu", "th", "sh", "ph", "wh", "ck"}
_PT = re.compile(r"[ãõçáéíóúâêôà]|\b(que|não|eu|você|meu|minha|pra|com|uma|mas|tudo|nada|amor|coração)\b",
                 re.I)
_EN = re.compile(r"\b(the|you|and|i'm|don't|love|baby|my|your|is|it's|can't|we|me|oh|what|this)\b", re.I)


def idioma_do_texto(texto: str) -> str:
    """'pt' ou 'en', pelo jeito do texto."""
    pt, en = len(_PT.findall(texto)), len(_EN.findall(texto))
    return "en" if en > pt * 1.3 else "pt"


def _eh_vogal(c: str) -> bool:
    return c in VOGAIS


def _nucleos(p: str, idioma: str) -> list[tuple[int, int]]:
    """Trechos [ini, fim) de vogais que formam o núcleo de cada sílaba."""
    low = p.lower()
    n = len(low)
    nucleos: list[tuple[int, int]] = []
    i = 0
    while i < n:
        if not _eh_vogal(low[i]):
            i += 1
            continue
        # "qu"/"gu" + vogal: o u não é núcleo (que, guerra), menos com trema
        if low[i] == "u" and i > 0 and low[i - 1] in "qg" and i + 1 < n and _eh_vogal(low[i + 1]):
            i += 1
            continue
        j = i + 1
        while j < n and _eh_vogal(low[j]):
            if idioma == "en":
                if low[j] == "i" and low[j + 1:j + 3] == "ng":
                    break       # go-ing, do-ing
                j += 1
                continue
            a, b = low[j - 1], low[j]
            # ditongo decrescente (pai, meu, céu, mãe, pão, põe) fica junto; o resto é hiato (sa-ú-de, di-a)
            if (b in "iu" and a not in "iu" and b not in _ACENTO_FORTE) or a + b in ("ão", "ãe", "õe", "ui", "iu"):
                j += 1
                continue
            break
        nucleos.append((i, j))
        i = j
    if idioma == "en" and len(nucleos) > 1:
        # "e" mudo no fim (love, time, lives, used), mas "-le" depois de consoante é sílaba (lit-tle)
        a, b = nucleos[-1]
        fim = low[b:]
        if low[a:b] == "e" and fim in ("", "s", "d") and a > 0 and not _eh_vogal(low[a - 1]):
            if not (fim == "" and low[a - 1] == "l" and a > 1 and not _eh_vogal(low[a - 2])) and \
                    not (fim == "d" and low[a - 1] in "td"):
                nucleos.pop()
    return nucleos


def _corte(cons: str) -> int:
    """Quantas consoantes do meio ficam com a sílaba anterior."""
    k = len(cons)
    if k <= 1:
        return 0
    if k == 2:
        if cons in _GRUPOS or cons in _DIGRAFOS:
            return 0
        return 1                       # par-te, car-ro, nas-cer, ab-so-lu-to
    if cons[-2:] in _GRUPOS or cons[-2:] in _DIGRAFOS:
        return k - 2                   # ins-tru-men-to, en-tre
    return k - 1                       # pers-pi-caz


def dividir(palavra: str, idioma: str = "pt") -> list[str]:
    """'coração' -> ['co', 'ra', 'ção']. Pontuação fica grudada na sílaba vizinha."""
    if not palavra:
        return []
    meio = palavra.strip("-")
    if "-" in meio:                      # "Ooh-ooh", "hard-earned", "diz-me": cada pedaço à parte, o hífen fica
        k = palavra.index("-", len(palavra) - len(palavra.lstrip("-")) + 1)
        return dividir(palavra[:k + 1], idioma) + dividir(palavra[k + 1:], idioma)
    letras = [i for i, c in enumerate(palavra) if c.isalpha()]
    if not letras:
        return [palavra]
    so = "".join(palavra[i] for i in letras)
    nuc = _nucleos(so, idioma)
    if len(nuc) <= 1:
        return [palavra]
    cortes = []
    for (a, b), (c, _) in zip(nuc, nuc[1:]):
        cons = so[b:c].lower()
        cortes.append(b + _corte(cons))
    # volta pros índices da palavra original (com apóstrofos, hífens, pontuação)
    partes, ini = [], 0
    for corte in cortes:
        pos = letras[corte]
        partes.append(palavra[ini:pos])
        ini = pos
    partes.append(palavra[ini:])
    return [p for p in partes if p]


def dividir_linha(texto: str, idioma: str = "pt") -> list[list[str]]:
    """Cada palavra da linha vira a lista das sílabas dela."""
    return [dividir(p, idioma) for p in texto.split()]
