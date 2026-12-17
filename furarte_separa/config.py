"""Configurações salvas em config.json na pasta de dados."""
from __future__ import annotations

import json
import threading
from typing import Any

PADRAO: dict[str, Any] = {
    "idioma": "",                 # "" = automático pelo sistema
    "pasta_saida": "",            # "" = Músicas/FurArte Separa
    "formato": "mp3",             # mp3 / wav / flac
    "faixas": ["lead", "backing", "instrumental"],   # o que gravar (também: "voz", "karaoke")
    "ia_gpu": True,               # usa a placa de vídeo quando dá (Windows: DirectML)
    "verificar_updates": True,
    "ultimo_update_ytdlp": 0,
    "pular_versao": "",
    "geometria": "",
}

_lock = threading.Lock()
_dados: dict[str, Any] | None = None


def _arquivo():
    from .caminhos import pasta_dados
    return pasta_dados() / "config.json"


def _carregar() -> dict[str, Any]:
    global _dados
    if _dados is None:
        d = dict(PADRAO)
        try:
            d.update(json.loads(_arquivo().read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
        _dados = d
    return _dados


def get(chave: str) -> Any:
    with _lock:
        return _carregar().get(chave, PADRAO.get(chave))


def set(chave: str, valor: Any) -> None:  # noqa: A001
    with _lock:
        d = _carregar()
        d[chave] = valor
        tmp = _arquivo().with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(_arquivo())
