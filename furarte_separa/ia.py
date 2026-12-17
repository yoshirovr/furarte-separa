"""Separa as faixas com IA: duas redes MDX-Net do projeto Ultimate Vocal Remover (UVR), no ONNX Runtime.

1. UVR-MDX-NET-Inst_HQ_3 tira o instrumental da música; a voz é o que sobra (música - instrumental).
2. UVR_MDXNET_KARA_2 (a rede "karaokê" do UVR) roda em cima dessa voz e separa a voz principal (lead);
   os backing vocals são o que sobra (voz - lead). É o "Vocal Splitter" do UVR.

O áudio é decodificado pelo ffmpeg, separado em pedaços de ~6 s (com sobreposição) e cada faixa volta pro
ffmpeg pra virar MP3/WAV/FLAC.
"""
from __future__ import annotations

import hashlib
import logging
import os
import subprocess
import threading
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import caminhos

log = logging.getLogger("furarte")

URL_BASE = "https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/"


@dataclass(frozen=True)
class Modelo:
    arquivo: str
    sha256: str
    tamanho: int          # bytes (pra conferir se o download terminou)
    n_fft: int
    dim_f: int
    # o que a rede devolve: "resto" = a música sem a parte procurada (instrumental / voz sem o lead)
    devolve: str


INST = Modelo("UVR-MDX-NET-Inst_HQ_3.onnx",
              "317554b07fe1ea5279a77f2b1520a41ea4b93432560c4ffd08792c30fddf9adc", 66_759_214,
              n_fft=6144, dim_f=3072, devolve="resto")
LEAD = Modelo("UVR_MDXNET_KARA_2.onnx",
              "bf32e15105a09c0f7dddd2b67346146334d6f3ecb399ed7638eba2ab07cbf5f4", 52_786_726,
              n_fft=5120, dim_f=2048, devolve="resto")
MODELOS = (INST, LEAD)

TAXA = 44100
HOP, DIM_T = 1024, 256
CHUNK = HOP * (DIM_T - 1)          # 261120 amostras (~5,9 s)
SOBREPOSICAO = 0.25

_lock_modelo = threading.Lock()
_lock_sessao = threading.Lock()
_sessoes: dict[str, object] = {}
_sessoes_gpu: dict[str, bool] = {}
_SEM_JANELA = 0x08000000 if caminhos.WINDOWS else 0


class Cancelado(Exception):
    pass


# ------------------------------------------------------------ disponibilidade
_disp: bool | None = None


def disponivel() -> bool:
    """numpy e onnxruntime estão no app?"""
    global _disp
    if _disp is None:
        try:
            import numpy  # noqa: F401
            import onnxruntime  # noqa: F401
            _disp = True
        except Exception:          # noqa: BLE001  (DLL faltando também cai aqui)
            log.exception("IA indisponível")
            _disp = False
    return _disp


def caminho_modelo(m: Modelo) -> Path:
    p = caminhos.pasta_bin() / "modelos"
    p.mkdir(parents=True, exist_ok=True)
    return p / m.arquivo


def modelo_pronto(m: Modelo) -> bool:
    p = caminho_modelo(m)
    return p.is_file() and p.stat().st_size == m.tamanho


def modelos_faltando() -> list[Modelo]:
    return [m for m in MODELOS if not modelo_pronto(m)]


def baixar_modelo(m: Modelo, progresso: Callable[[float], None] = lambda p: None,
                  cancelado: Callable[[], bool] = lambda: False) -> None:
    with _lock_modelo:
        if modelo_pronto(m):
            return
        destino = caminho_modelo(m)
        tmp = destino.with_suffix(".part")
        h = hashlib.sha256()
        req = urllib.request.Request(URL_BASE + m.arquivo, headers={"User-Agent": "FurArteSepara"})
        with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
            total = int(r.headers.get("Content-Length") or m.tamanho)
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
                progresso(feito / total if total else 0.0)
        if h.hexdigest() != m.sha256:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(f"o modelo baixado não bate com o esperado (SHA-256): {m.arquivo}")
        tmp.replace(destino)
        log.info("modelo baixado: %s", destino)


# ------------------------------------------------------------ ONNX
_GPUS = ("DmlExecutionProvider", "CUDAExecutionProvider")   # DirectML = qualquer placa de vídeo no Windows


def gpu_disponivel() -> bool:
    """O app tem como usar a placa de vídeo na IA? (No Windows sim, pelo DirectML; no Linux só com CUDA.)"""
    if not disponivel():
        return False
    try:
        import onnxruntime as ort
        return any(p in ort.get_available_providers() for p in _GPUS)
    except Exception:  # noqa: BLE001
        return False


def _quer_gpu() -> bool:
    from . import config
    return bool(config.get("ia_gpu")) and gpu_disponivel()


def _criar_sessao(m: Modelo, gpu: bool):
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.intra_op_num_threads = max(1, (os.cpu_count() or 4) - 1)
    so.inter_op_num_threads = 1
    disp = ort.get_available_providers()
    tentativas = []
    if gpu:
        so.enable_mem_pattern = False                         # exigido pelo DirectML
        so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        tentativas += [[p, "CPUExecutionProvider"] for p in _GPUS if p in disp]
    tentativas.append(["CPUExecutionProvider"])
    erro = None
    for prov in tentativas:
        try:
            s = ort.InferenceSession(str(caminho_modelo(m)), sess_options=so, providers=prov)
            log.info("%s usando %s", m.arquivo, s.get_providers()[0])
            return s
        except Exception as e:     # noqa: BLE001  (driver velho, placa sem DirectX 12...: vai de processador)
            erro = e
            log.warning("%s: %s falhou: %s", m.arquivo, prov[0], e)
    raise RuntimeError(f"não deu pra carregar o modelo {m.arquivo}: {erro}")


def usando_gpu() -> bool:
    """A última separação rodou na placa de vídeo?"""
    return any(s.get_providers()[0] in _GPUS for s in _sessoes.values())  # type: ignore[attr-defined]


def _sessao(m: Modelo):
    gpu = _quer_gpu()
    with _lock_sessao:
        if m.arquivo not in _sessoes or _sessoes_gpu.get(m.arquivo) != gpu:
            _sessoes.pop(m.arquivo, None)
            _sessoes[m.arquivo] = _criar_sessao(m, gpu)
            _sessoes_gpu[m.arquivo] = gpu
        return _sessoes[m.arquivo]


# ------------------------------------------------------------ STFT (igual ao torch.stft center=True)
_cache: dict[int, dict] = {}


def _consts(n_fft: int) -> dict:
    c = _cache.get(n_fft)
    if c is None:
        import numpy as np
        jan = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(n_fft) / n_fft)).astype(np.float32)   # Hann periódica
        idx = np.arange(DIM_T)[:, None] * HOP + np.arange(n_fft)[None, :]
        norm = np.zeros(n_fft + HOP * (DIM_T - 1), np.float32)
        for t in range(DIM_T):
            norm[t * HOP:t * HOP + n_fft] += jan ** 2
        c = _cache[n_fft] = dict(jan=jan, idx=idx, norm=np.maximum(norm, 1e-8))
    return c


def _stft(x, m: Modelo):
    """x [2, CHUNK] → espectro [1, 4, dim_f, DIM_T] (canal0 real, canal0 imag, canal1 real, canal1 imag)."""
    import numpy as np
    c = _consts(m.n_fft)
    p = np.pad(x, ((0, 0), (m.n_fft // 2, m.n_fft // 2)), mode="reflect")
    quadros = p[:, c["idx"]] * c["jan"]                      # [2, T, n_fft]
    spec = np.fft.rfft(quadros, axis=-1).transpose(0, 2, 1)[:, :m.dim_f]   # [2, F, T]
    return np.stack([spec.real, spec.imag], axis=1).reshape(1, 4, m.dim_f, DIM_T).astype(np.float32)


def _istft(s, m: Modelo):
    """[1, 4, dim_f, DIM_T] → [2, CHUNK]."""
    import numpy as np
    c = _consts(m.n_fft)
    s = s.reshape(2, 2, m.dim_f, DIM_T)
    cheio = np.zeros((2, m.n_fft // 2 + 1, DIM_T), np.complex64)
    cheio[:, :m.dim_f] = s[:, 0] + 1j * s[:, 1]
    quadros = np.fft.irfft(cheio.transpose(0, 2, 1), n=m.n_fft, axis=-1).astype(np.float32) * c["jan"]
    out = np.zeros((2, c["norm"].shape[0]), np.float32)
    for t in range(DIM_T):
        out[:, t * HOP:t * HOP + m.n_fft] += quadros[:, t]
    out /= c["norm"]
    return out[:, m.n_fft // 2:m.n_fft // 2 + CHUNK]


def rodar_modelo(m: Modelo, mix, progresso: Callable[[float], None] = lambda p: None,
                 cancelado: Callable[[], bool] = lambda: False):
    """mix [2, N] float32 (44,1 kHz) → o que a rede devolve [2, N]."""
    import numpy as np
    sess = _sessao(m)
    trim = m.n_fft // 2
    gen = CHUNK - 2 * trim
    n = mix.shape[1]
    pad = gen + trim - (n % gen)
    mistura = np.concatenate([np.zeros((2, trim), np.float32), mix, np.zeros((2, pad), np.float32)], axis=1)
    total = mistura.shape[1]
    passo = int((1 - SOBREPOSICAO) * CHUNK)
    res = np.zeros_like(mistura)
    div = np.zeros(total, np.float32)
    inicios = list(range(0, total, passo))
    for k, i in enumerate(inicios):
        if cancelado():
            raise Cancelado()
        fim = min(i + CHUNK, total)
        real = fim - i
        parte = mistura[:, i:fim]
        if real < CHUNK:
            parte = np.concatenate([parte, np.zeros((2, CHUNK - real), np.float32)], axis=1)
        spec = _stft(parte, m)
        spec[:, :, :3, :] = 0                     # igual ao UVR: zera as 3 primeiras faixas
        pred = sess.run(None, {"input": spec})[0]
        onda = _istft(pred, m)[:, :real]
        w = np.hanning(real).astype(np.float32) if real > 1 else np.ones(real, np.float32)
        res[:, i:fim] += onda * w
        div[i:fim] += w
        progresso((k + 1) / len(inicios))
    res /= np.maximum(div, 1e-8)
    return res[:, trim:trim + n]


def separar(mix, quer_lead: bool = True, progresso: Callable[[float], None] = lambda p: None,
            cancelado: Callable[[], bool] = lambda: False) -> dict:
    """mix [2, N] → {"instrumental", "voz", e se quer_lead: "lead", "backing"} (todos [2, N])."""
    peso_inst = 0.5 if quer_lead else 1.0
    inst = rodar_modelo(INST, mix, lambda p: progresso(peso_inst * p), cancelado)
    voz = mix - inst
    out = {"instrumental": inst, "voz": voz}
    if quer_lead:
        resto = rodar_modelo(LEAD, voz, lambda p: progresso(0.5 + 0.5 * p), cancelado)
        out["backing"] = resto
        out["lead"] = voz - resto
    progresso(1.0)
    return out


# ------------------------------------------------------------ arquivos
def _ffmpeg() -> str:
    p = caminhos.achar_ffmpeg()
    if not p:
        raise RuntimeError("ffmpeg não encontrado")
    return str(p)


def ler_audio(arquivo: Path):
    import numpy as np
    r = subprocess.run([_ffmpeg(), "-v", "error", "-i", str(arquivo), "-vn", "-ac", "2", "-ar", str(TAXA),
                        "-f", "f32le", "-"], capture_output=True, creationflags=_SEM_JANELA)
    if r.returncode != 0:
        erro = r.stderr.decode("utf-8", "replace").strip().splitlines()
        raise RuntimeError(erro[-1] if erro else "o ffmpeg não conseguiu ler o arquivo")
    a = np.frombuffer(r.stdout, np.float32)
    a = a[: a.size - a.size % 2].reshape(-1, 2).T.copy()
    if a.shape[1] < TAXA // 2:
        raise RuntimeError("o arquivo não tem áudio (ou tem menos de meio segundo)")
    return a


FORMATOS = {   # extensão → argumentos do ffmpeg
    "mp3": ["-c:a", "libmp3lame", "-b:a", "320k"],
    "wav": ["-c:a", "pcm_s16le"],
    "flac": ["-c:a", "flac"],
}


def gravar_audio(onda, destino: Path) -> None:
    import numpy as np
    fmt = destino.suffix.lstrip(".").lower()
    tmp = destino.with_name(destino.stem + ".tmp" + destino.suffix)
    dados = np.clip(onda.T, -1.0, 1.0).astype(np.float32).tobytes()
    r = subprocess.run([_ffmpeg(), "-v", "error", "-y", "-f", "f32le", "-ac", "2", "-ar", str(TAXA), "-i", "-",
                        *FORMATOS[fmt], str(tmp)], input=dados, capture_output=True, creationflags=_SEM_JANELA)
    if r.returncode != 0:
        tmp.unlink(missing_ok=True)
        erro = r.stderr.decode("utf-8", "replace").strip().splitlines()
        raise RuntimeError(erro[-1] if erro else "o ffmpeg não conseguiu gravar o arquivo")
    tmp.replace(destino)
