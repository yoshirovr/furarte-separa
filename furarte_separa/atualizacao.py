"""Confere se saiu versão nova no GitHub e atualiza o app sozinho.

Windows (.exe): baixa o .exe novo do lado do atual, um .bat espera o app fechar, troca e abre de novo.
Linux (AppImage): baixa o AppImage novo por cima do atual e reabre.
Rodando pelo código-fonte: só avisa e abre a página da release.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import REPO, VERSAO, caminhos

API = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET_WIN = "FurArteSepara.exe"
ASSET_LINUX = "FurArteSepara-x86_64.AppImage"


@dataclass
class Novidade:
    versao: str
    pagina: str
    notas: str
    url: str | None
    sha256: str | None


def _tupla(v: str) -> tuple[int, ...]:
    partes = []
    for p in v.lstrip("vV").split("."):
        num = "".join(ch for ch in p if ch.isdigit())
        partes.append(int(num) if num else 0)
    return tuple(partes)


def modo() -> str:
    """'exe', 'appimage' ou 'fonte'."""
    if getattr(sys, "frozen", False) and caminhos.WINDOWS:
        return "exe"
    if os.environ.get("APPIMAGE"):
        return "appimage"
    return "fonte"


def verificar(timeout: float = 10) -> Novidade | None:
    req = urllib.request.Request(API, headers={"User-Agent": "FurArteSepara",
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.loads(r.read().decode())
    tag = d.get("tag_name") or ""
    if not tag or _tupla(tag) <= _tupla(VERSAO):
        return None
    nome = ASSET_WIN if caminhos.WINDOWS else ASSET_LINUX
    asset = next((a for a in d.get("assets", []) if a.get("name") == nome), None)
    sha = None
    if asset and str(asset.get("digest") or "").startswith("sha256:"):
        sha = asset["digest"].split(":", 1)[1]
    return Novidade(versao=tag.lstrip("vV"), pagina=d.get("html_url") or f"https://github.com/{REPO}/releases",
                    notas=d.get("body") or "", url=asset.get("browser_download_url") if asset else None,
                    sha256=sha)


def _baixar(url: str, destino: Path, progresso: Callable[[float], None], sha: str | None) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "FurArteSepara"})
    h = hashlib.sha256()
    with urllib.request.urlopen(req, timeout=60) as r, open(destino, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        feito = 0
        while True:
            bloco = r.read(1 << 18)
            if not bloco:
                break
            f.write(bloco)
            h.update(bloco)
            feito += len(bloco)
            progresso(feito / total if total else 0.0)
    if sha and h.hexdigest() != sha:
        destino.unlink(missing_ok=True)
        raise RuntimeError("o arquivo baixado não bate com o da release (SHA-256)")


def aplicar(nov: Novidade, progresso: Callable[[float], None]) -> Callable[[], None]:
    """Baixa a versão nova e devolve a função que troca e reabre (chame logo antes de fechar o app)."""
    if not nov.url:
        raise RuntimeError("a release não tem o arquivo pra este sistema")
    m = modo()
    if m == "exe":
        atual = Path(sys.executable)
        novo = atual.with_name(atual.stem + ".novo.exe")
        _baixar(nov.url, novo, progresso, nov.sha256)
        bat = Path(tempfile.gettempdir()) / "furarte_separa_atualizar.bat"
        bat.write_text(
            "@echo off\r\n"
            f"set PID={os.getpid()}\r\n"
            ":espera\r\n"
            'tasklist /FI "PID eq %PID%" 2>NUL | find "%PID%" >NUL\r\n'
            "if not errorlevel 1 (timeout /t 1 /nobreak >NUL & goto espera)\r\n"
            "set N=0\r\n"
            ":troca\r\n"        # o .exe de um arquivo só leva um instante pra soltar o arquivo
            f'move /y "{novo}" "{atual}" >NUL 2>&1\r\n'
            "if not errorlevel 1 goto abre\r\n"
            "set /a N+=1\r\n"
            "if %N% GEQ 30 goto abre\r\n"
            "timeout /t 1 /nobreak >NUL\r\n"
            "goto troca\r\n"
            ":abre\r\n"
            f'start "" "{atual}"\r\n'
            'del "%~f0"\r\n', encoding="mbcs")

        def trocar() -> None:
            # sem janela + separado; se o app estiver dentro de um "job" do Windows (alguns lançadores fazem
            # isso), tenta sair dele, senão o bat morre junto quando o app fecha
            base = 0x08000000 | 0x00000008
            try:
                subprocess.Popen(["cmd", "/c", str(bat)], creationflags=base | 0x01000000, close_fds=True)
            except OSError:
                subprocess.Popen(["cmd", "/c", str(bat)], creationflags=base, close_fds=True)
        return trocar
    if m == "appimage":
        atual = Path(os.environ["APPIMAGE"])
        novo = atual.with_name(atual.name + ".novo")
        _baixar(nov.url, novo, progresso, nov.sha256)
        novo.chmod(0o755)
        os.replace(novo, atual)   # no Linux dá pra trocar o arquivo com o app aberto

        def reabrir() -> None:
            subprocess.Popen([str(atual)], start_new_session=True, close_fds=True)
        return reabrir
    raise RuntimeError("fonte")
