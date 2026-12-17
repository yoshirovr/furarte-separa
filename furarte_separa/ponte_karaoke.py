"""Manda o vídeo pronto pro FurArte Karaokê.

O Separa só deixa o MP4 + um .json com o nome da música na pasta "entrada" do Karaokê. O Karaokê (1.5 ou mais novo)
olha essa pasta quando abre e a cada poucos segundos, e importa sozinho como vídeo de karaokê (letra já no vídeo).
"""
from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path

from . import caminhos
from .projeto import Projeto


def pasta_karaoke() -> Path:
    ov = os.environ.get("FURARTE_DATA")
    if ov:
        return Path(ov)
    if caminhos.WINDOWS:
        return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "FurArteKaraoke"
    return Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))) / "FurArteKaraoke"


def karaoke_instalado() -> bool:
    return pasta_karaoke().is_dir()


def mandar(video: Path, p: Projeto) -> Path:
    if not video.is_file():
        raise FileNotFoundError(video.name)
    base = pasta_karaoke()
    if not base.is_dir():
        raise RuntimeError("o FurArte Karaokê não foi aberto neste computador ainda")
    entrada = base / "entrada"
    entrada.mkdir(parents=True, exist_ok=True)
    nome = f"separa_{int(time.time() * 1000)}"
    tmp = entrada / (nome + ".mp4.parcial")
    shutil.copyfile(video, tmp)
    tmp.replace(entrada / (nome + ".mp4"))
    info = {"musica": p.titulo, "artista": p.artista, "karaoke": True, "origem": video.name,
            "de": "FurArte Separa"}
    j = entrada / (nome + ".json.parcial")
    j.write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    j.replace(entrada / (nome + ".json"))       # o .json chega por último: aí o Karaokê sabe que o vídeo está inteiro
    return entrada
