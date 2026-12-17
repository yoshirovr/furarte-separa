"""Baixa na primeira vez os programas que o FurArte Separa usa: ffmpeg (lê e grava o áudio), yt-dlp e deno
(o yt-dlp usa pra ler o YouTube).
Tudo vem das páginas oficiais de release no GitHub; versões fixas são conferidas por SHA-256.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import stat
import tarfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

from . import caminhos

Progresso = Callable[[str, float], None]
W = caminhos.WINDOWS

FFMPEG_WIN_URL = "https://github.com/GyanD/codexffmpeg/releases/download/8.0.1/ffmpeg-8.0.1-essentials_build.zip"
FFMPEG_WIN_SHA = "e2aaeaa0fdbc397d4794828086424d4aaa2102cef1fb6874f6ffd29c0b88b673"
FFMPEG_LINUX_URL = ("https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/"
                    "ffmpeg-master-latest-linux64-gpl.tar.xz")

DENO_VER = "v2.9.8"
DENO_WIN_URL = f"https://github.com/denoland/deno/releases/download/{DENO_VER}/deno-x86_64-pc-windows-msvc.zip"
DENO_WIN_SHA = "cba84b26e0df5ae7f74fc66b86a95b866872a86292ebd84fa1e959927edd93bf"
DENO_LINUX_URL = f"https://github.com/denoland/deno/releases/download/{DENO_VER}/deno-x86_64-unknown-linux-gnu.zip"
DENO_LINUX_SHA = "e890975bc2549807bbcc0b584ffafda72cc7c93349dd99c80483dd784f6c4609"

# o yt-dlp muda toda semana (o YouTube muda), então vai sempre o mais novo, conferido pelo SHA2-256SUMS da release
YTDLP_BASE = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/"
YTDLP_NOME = "yt-dlp.exe" if W else "yt-dlp_linux"


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def _baixar(url: str, destino: Path, etapa: str, progresso: Progresso, sha: str | None = None) -> Path:
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_name(destino.name + ".baixando")
    req = urllib.request.Request(url, headers={"User-Agent": "FurArteSepara"})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        feito = 0
        while True:
            bloco = r.read(1 << 18)
            if not bloco:
                break
            f.write(bloco)
            feito += len(bloco)
            progresso(etapa, feito / total if total else 0.0)
    if sha and _sha256(tmp) != sha:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"o arquivo baixado não bate com o esperado (SHA-256): {url.rsplit('/', 1)[-1]}")
    tmp.replace(destino)
    return destino


def _executavel(p: Path) -> None:
    if not W:
        p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def faltando() -> list[str]:
    out = []
    if not caminhos.achar_ffmpeg():
        out.append("ffmpeg")
    if not caminhos.achar_ytdlp():
        out.append("yt-dlp")
    if not caminhos.achar_deno():
        out.append("deno")
    return out


def garantir_ffmpeg(progresso: Progresso) -> None:
    if caminhos.achar_ffmpeg():
        return
    pasta = caminhos.pasta_bin() / "ffmpeg"
    if W:
        arq = _baixar(FFMPEG_WIN_URL, pasta / "ffmpeg.zip", "ffmpeg", progresso, FFMPEG_WIN_SHA)
        with zipfile.ZipFile(arq) as z:
            for nome in z.namelist():
                if nome.endswith(("/bin/ffmpeg.exe", "/bin/ffprobe.exe")):
                    with z.open(nome) as src, open(pasta / os.path.basename(nome), "wb") as dst:
                        shutil.copyfileobj(src, dst)
    else:
        arq = _baixar(FFMPEG_LINUX_URL, pasta / "ffmpeg.tar.xz", "ffmpeg", progresso)
        with tarfile.open(arq) as t:
            for m in t.getmembers():
                if m.name.endswith(("/bin/ffmpeg", "/bin/ffprobe")) and m.isfile():
                    src = t.extractfile(m)
                    if src:
                        with open(pasta / os.path.basename(m.name), "wb") as dst:
                            shutil.copyfileobj(src, dst)
                        _executavel(pasta / os.path.basename(m.name))
    arq.unlink(missing_ok=True)
    if not caminhos.achar_ffmpeg():
        raise RuntimeError("o pacote do ffmpeg veio sem o ffmpeg")


def garantir_ytdlp(progresso: Progresso) -> None:
    if caminhos.achar_ytdlp():
        return
    pasta = caminhos.pasta_bin() / "yt-dlp"
    somas = urllib.request.urlopen(urllib.request.Request(YTDLP_BASE + "SHA2-256SUMS",
                                                          headers={"User-Agent": "FurArteSepara"}),
                                   timeout=30).read().decode()
    sha = next((ln.split()[0] for ln in somas.splitlines() if ln.strip().endswith(" " + YTDLP_NOME)), None)
    destino = pasta / ("yt-dlp.exe" if W else "yt-dlp")
    _baixar(YTDLP_BASE + YTDLP_NOME, destino, "yt-dlp", progresso, sha)
    _executavel(destino)


def garantir_deno(progresso: Progresso) -> None:
    if caminhos.achar_deno():
        return
    pasta = caminhos.pasta_bin() / "deno"
    url, sha = (DENO_WIN_URL, DENO_WIN_SHA) if W else (DENO_LINUX_URL, DENO_LINUX_SHA)
    arq = _baixar(url, pasta / "deno.zip", "deno", progresso, sha)
    with zipfile.ZipFile(arq) as z:
        z.extractall(pasta)
    arq.unlink(missing_ok=True)
    _executavel(pasta / ("deno.exe" if W else "deno"))


ETAPAS = [("ffmpeg", garantir_ffmpeg), ("yt-dlp", garantir_ytdlp), ("deno", garantir_deno)]
