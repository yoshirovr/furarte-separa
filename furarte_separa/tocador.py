"""Toca as faixas separadas juntas (voz principal, backing, instrumental) com volume de cada uma.

Usa o QAudioSink do Qt no modo "empurra": a cada 15 ms escreve o pedaço que cabe no buffer, já misturado.
"""
from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from . import ia

log = logging.getLogger(__name__)
TAXA = ia.TAXA


class Tocador(QObject):
    mudou = Signal()          # tocou / pausou

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.faixas: dict = {}           # nome → int16 [n, 2]
        self.volumes = {"lead": 1.0, "backing": 1.0, "instrumental": 1.0}
        self.n = 0
        self._sink = None
        self._dev = None
        self._inicio = 0.0               # posição (s) quando começou a tocar
        self._cursor = 0                 # próxima amostra a escrever
        self._parado_em = 0.0
        self.erro = ""
        self._timer = QTimer(self)
        self._timer.setInterval(15)
        self._timer.timeout.connect(self._encher)

    # ---------------------------------------------------------------- carga (pode rodar numa thread)
    @staticmethod
    def ler(arquivos: dict[str, Path]) -> dict:
        import numpy as np
        out = {}
        for nome, arq in arquivos.items():
            if arq and Path(arq).is_file():
                a = ia.ler_audio(Path(arq))                       # float32 [2, n]
                out[nome] = (np.clip(a.T, -1, 1) * 32767).astype(np.int16)
        return out

    def carregar(self, faixas: dict) -> None:
        self.parar()
        self.faixas = faixas
        self.n = max((len(f) for f in faixas.values()), default=0)

    @property
    def duracao(self) -> float:
        return self.n / TAXA

    # ---------------------------------------------------------------- controle
    @property
    def tocando(self) -> bool:
        return self._sink is not None

    def posicao(self) -> float:
        if self._sink is None:
            return self._parado_em
        return min(self.duracao, self._inicio + self._sink.processedUSecs() / 1e6)

    def tocar(self, desde: float | None = None) -> bool:
        if not self.faixas:
            return False
        pos = self._parado_em if desde is None else desde
        self._parar_sink()
        try:
            from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices
            fmt = QAudioFormat()
            fmt.setSampleRate(TAXA)
            fmt.setChannelCount(2)
            fmt.setSampleFormat(QAudioFormat.Int16)
            sink = QAudioSink(QMediaDevices.defaultAudioOutput(), fmt, self)
            sink.setBufferSize(int(TAXA * 4 * 0.12))
            dev = sink.start()
            if dev is None:
                raise RuntimeError("sem saída de áudio")
        except Exception as e:  # noqa: BLE001
            self.erro = str(e)
            log.warning("áudio não abriu: %s", e)
            return False
        self._sink, self._dev = sink, dev
        self._inicio = max(0.0, min(pos, self.duracao))
        self._cursor = int(self._inicio * TAXA)
        self._encher()
        self._timer.start()
        self.mudou.emit()
        return True

    def pausar(self) -> None:
        if self._sink is not None:
            self._parado_em = self.posicao()
            self._parar_sink()
            self.mudou.emit()

    def parar(self) -> None:
        self.pausar()

    def ir(self, seg: float) -> None:
        seg = max(0.0, min(seg, self.duracao))
        if self.tocando:
            self.tocar(seg)
        else:
            self._parado_em = seg

    def _parar_sink(self) -> None:
        self._timer.stop()
        if self._sink is not None:
            try:
                self._sink.stop()
            except RuntimeError:
                pass
            self._sink.deleteLater()
        self._sink = self._dev = None

    def _encher(self) -> None:
        import numpy as np
        if self._sink is None:
            return
        livre = self._sink.bytesFree() // 4
        if livre <= 0:
            return
        if self._cursor >= self.n:
            if self.posicao() >= self.duracao - 0.02:
                self._parado_em = self.duracao
                self._parar_sink()
                self.mudou.emit()
            return
        a, b = self._cursor, min(self.n, self._cursor + livre)
        mix = np.zeros((b - a, 2), np.int32)
        for nome, f in self.faixas.items():
            v = self.volumes.get(nome, 1.0)
            if v <= 0.001 or a >= len(f):
                continue
            pedaco = f[a:min(b, len(f))]
            mix[: len(pedaco)] += (pedaco.astype(np.int32) * int(v * 256)) >> 8
        np.clip(mix, -32768, 32767, out=mix)
        self._dev.write(mix.astype(np.int16).tobytes())
        self._cursor = b
