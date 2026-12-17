"""Pega o título e baixa só o áudio de um vídeo do YouTube (ou de outro site que o yt-dlp abre)."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

from . import caminhos, config

_SEM_JANELA = 0x08000000 if caminhos.WINDOWS else 0  # CREATE_NO_WINDOW
_URL = re.compile(r"^\s*(https?://)?([\w-]+\.)+[a-z]{2,}(/\S*)?\s*$", re.I)


class Cancelado(Exception):
    pass


def parece_link(texto: str) -> bool:
    return bool(_URL.match(texto or "")) and "." in (texto or "")


def comando_base() -> list[str]:
    exe = caminhos.achar_ytdlp()
    if exe:
        base = [str(exe)]
    elif not getattr(sys, "frozen", False):
        base = [sys.executable, "-m", "yt_dlp"]   # desenvolvimento: pacote do pip
    else:
        raise RuntimeError("yt-dlp não encontrado.")
    deno = caminhos.achar_deno()
    if deno:
        base += ["--js-runtimes", f"deno:{deno}"]
    base += ["--no-warnings", "--encoding", "utf-8", "--color", "never", "--no-playlist"]
    return base


def _erro(stderr: bytes) -> str:
    linhas = [ln for ln in stderr.decode("utf-8", "replace").strip().splitlines() if ln.strip()]
    return linhas[-1].replace("ERROR: ", "") if linhas else "yt-dlp falhou"


def info(url: str) -> dict:
    """{"titulo", "duracao", "id"} sem baixar nada."""
    r = subprocess.run(comando_base() + ["-J", "--skip-download", url.strip()], capture_output=True, timeout=60,
                       creationflags=_SEM_JANELA)
    if r.returncode != 0:
        raise RuntimeError(_erro(r.stderr))
    e = json.loads(r.stdout.decode("utf-8", "replace"))
    if e.get("_type") == "playlist":
        raise RuntimeError("isso é uma playlist: cole o link de um vídeo só")
    return {"titulo": e.get("title") or e.get("id") or "audio", "duracao": int(e.get("duration") or 0),
            "id": e.get("id") or ""}


def baixar_audio(url: str, pasta: Path, progresso: Callable[[float], None],
                 cancelado: Callable[[], bool] = lambda: False) -> Path:
    """Baixa o melhor áudio em pasta/<id>.<ext> e devolve o caminho."""
    pasta.mkdir(parents=True, exist_ok=True)
    nome = f"yt_{int(time.time() * 1000)}"
    args = ["-f", "bestaudio/best", "--newline", "--progress", "--quiet",
            "--progress-template", "download:PCT %(progress._percent_str)s",
            "--no-part", "--no-mtime", "-o", str(pasta / f"{nome}.%(ext)s")]
    ff = caminhos.achar_ffmpeg()
    if ff:
        args += ["--ffmpeg-location", str(ff.parent)]
    proc = subprocess.Popen(comando_base() + args + [url.strip()], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            creationflags=_SEM_JANELA)
    assert proc.stdout is not None
    for linha in iter(proc.stdout.readline, b""):
        if cancelado():
            proc.kill()
            proc.wait()
            for p in pasta.glob(nome + ".*"):
                p.unlink(missing_ok=True)
            raise Cancelado()
        s = linha.decode("utf-8", "replace").strip()
        if s.startswith("PCT"):
            try:
                progresso(min(0.99, float(s[3:].strip().rstrip("%")) / 100))
            except ValueError:
                pass
    proc.wait()
    feitos = [p for p in pasta.glob(nome + ".*") if p.is_file() and p.stat().st_size > 0]
    if proc.returncode != 0 or not feitos:
        raise RuntimeError(_erro(proc.stderr.read() if proc.stderr else b""))
    progresso(1.0)
    return feitos[0]


def baixar_video(url: str, pasta: Path, progresso: Callable[[float], None],
                 cancelado: Callable[[], bool] = lambda: False) -> Path:
    """Baixa o vídeo (até 1080p, sem áudio) pra usar de fundo do karaokê."""
    pasta.mkdir(parents=True, exist_ok=True)
    nome = f"fundo_{int(time.time() * 1000)}"
    args = ["-f", "bv*[height<=1080][ext=mp4]/bv*[height<=1080]/b[height<=1080]/b", "--newline", "--progress",
            "--quiet", "--progress-template", "download:PCT %(progress._percent_str)s",
            "--no-part", "--no-mtime", "-o", str(pasta / f"{nome}.%(ext)s")]
    ff = caminhos.achar_ffmpeg()
    if ff:
        args += ["--ffmpeg-location", str(ff.parent)]
    proc = subprocess.Popen(comando_base() + args + [url.strip()], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            creationflags=_SEM_JANELA)
    assert proc.stdout is not None
    for linha in iter(proc.stdout.readline, b""):
        if cancelado():
            proc.kill()
            proc.wait()
            for p in pasta.glob(nome + ".*"):
                p.unlink(missing_ok=True)
            raise Cancelado()
        s = linha.decode("utf-8", "replace").strip()
        if s.startswith("PCT"):
            try:
                progresso(min(0.99, float(s[3:].strip().rstrip("%")) / 100))
            except ValueError:
                pass
    proc.wait()
    feitos = [p for p in pasta.glob(nome + ".*") if p.is_file() and p.stat().st_size > 0]
    if proc.returncode != 0 or not feitos:
        raise RuntimeError(_erro(proc.stderr.read() if proc.stderr else b""))
    final = feitos[0].with_name("Vídeo original" + feitos[0].suffix)
    try:
        final.unlink(missing_ok=True)
        feitos[0].rename(final)
    except OSError:
        final = feitos[0]
    progresso(1.0)
    return final


def atualizar_ytdlp() -> str | None:
    """Roda `yt-dlp -U` no binário próprio, no máximo 1x por dia (o YouTube muda toda semana)."""
    exe = caminhos.achar_ytdlp()
    if not exe or not str(exe).startswith(str(caminhos.pasta_bin())):
        return None
    if time.time() - float(config.get("ultimo_update_ytdlp") or 0) < 20 * 3600:
        return None
    try:
        r = subprocess.run([str(exe), "-U"], capture_output=True, timeout=120, creationflags=_SEM_JANELA)
        config.set("ultimo_update_ytdlp", time.time())
        return r.stdout.decode("utf-8", "replace").strip().splitlines()[-1]
    except (OSError, subprocess.SubprocessError, IndexError):
        return None
