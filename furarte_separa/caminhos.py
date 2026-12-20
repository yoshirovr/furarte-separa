"""Onde ficam os dados, as músicas separadas e os programas auxiliares."""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

WINDOWS = sys.platform == "win32"
RAIZ_PROJETO = Path(__file__).resolve().parent.parent
EXE = ".exe" if WINDOWS else ""


def pasta_dados() -> Path:
    """%LOCALAPPDATA%\\FurArteSepara no Windows, ~/.local/share/FurArteSepara no Linux.

    FURARTE_SEPARA_DATA troca a pasta (usado nos testes)."""
    ov = os.environ.get("FURARTE_SEPARA_DATA")
    if ov:
        base = Path(ov)
    elif WINDOWS:
        base = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "FurArteSepara"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))) / "FurArteSepara"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _sub(nome: str) -> Path:
    p = pasta_dados() / nome
    p.mkdir(parents=True, exist_ok=True)
    return p


def pasta_bin() -> Path:
    return _sub("bin")


def pasta_temp() -> Path:
    """Onde o áudio do YouTube é baixado antes de separar (apagado depois)."""
    return _sub("temp")


def pasta_musicas() -> Path:
    """A pasta Músicas do sistema (no Linux respeita o XDG_MUSIC_DIR)."""
    if not WINDOWS:
        try:
            cfg = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))) / "user-dirs.dirs"
            for linha in cfg.read_text(encoding="utf-8").splitlines():
                if linha.startswith("XDG_MUSIC_DIR="):
                    v = linha.split("=", 1)[1].strip().strip('"').replace("$HOME", str(Path.home()))
                    if v and Path(v) != Path.home():
                        return Path(v)
        except OSError:
            pass
    return Path.home() / "Music"


def pasta_saida() -> Path:
    from . import config  # evita import circular
    p = config.get("pasta_saida")
    padrao = pasta_musicas() / "FurArte Separa"
    # a pasta escolhida pode ter sumido (pendrive tirado, disco desligado): aí volta pra pasta Música
    for pasta in ([Path(p)] if p else []) + [padrao, pasta_dados() / "Separadas"]:
        try:
            pasta.mkdir(parents=True, exist_ok=True)
            return pasta
        except OSError:
            continue
    return padrao


def pasta_recursos() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "furarte_separa" / "recursos"  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent / "recursos"


def recurso(nome: str) -> str:
    return str(pasta_recursos() / nome)


def _procurar(nome: str, *subpastas: str) -> Path | None:
    """Procura nos dados do app, na pasta dev_bin do projeto, dentro do pacote e no PATH."""
    candidatos = [pasta_bin() / nome]
    for sub in subpastas:
        candidatos.append(pasta_bin() / sub / nome)
        candidatos.append(RAIZ_PROJETO / "dev_bin" / sub / nome)
    if getattr(sys, "frozen", False):
        candidatos.append(Path(sys._MEIPASS) / "bin" / nome)  # type: ignore[attr-defined]
    for c in candidatos:
        if c.is_file():
            return c
    if getattr(sys, "frozen", False) and not WINDOWS:
        # AppImage: só os programas que o app baixa (os testados). O ffmpeg/yt-dlp da distro podem ser velhos
        # ou montados de outro jeito; sem eles o app baixa os seus na primeira vez.
        return None
    achado = shutil.which(nome)
    return Path(achado) if achado else None


def achar_ffmpeg() -> Path | None:
    p = _procurar("ffmpeg" + EXE, "ffmpeg")
    if p or not WINDOWS:
        return p
    base = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    if base.is_dir():
        for exe in base.glob("Gyan.FFmpeg*/**/bin/ffmpeg.exe"):
            return exe
    return None


def achar_ytdlp() -> Path | None:
    return _procurar(("yt-dlp.exe" if WINDOWS else "yt-dlp"), "yt-dlp")


def achar_deno() -> Path | None:
    return _procurar("deno" + EXE, "deno")
