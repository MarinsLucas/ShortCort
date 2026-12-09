"""Extrai a forma de onda do áudio com ffmpeg em segundo plano."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, QProcess, Signal

from .sysdeps import FFMPEG

SAMPLE_RATE = 4000      # Hz do áudio decodificado (mono)
PEAKS_PER_SEC = 100     # resolução da forma de onda guardada


class WaveformLoader(QObject):
    ready = Signal(object, float)   # picos (np.ndarray 0..1), picos por segundo

    def __init__(self, parent=None):
        super().__init__(parent)
        self._proc: QProcess | None = None
        self._buf = bytearray()

    def load(self, path: Path) -> None:
        self.cancel()
        self._buf = bytearray()
        proc = QProcess(self)
        proc.readyReadStandardOutput.connect(lambda: self._buf.extend(bytes(proc.readAllStandardOutput())))
        proc.finished.connect(lambda code, status: self._on_finished(proc, code, status))
        self._proc = proc
        proc.start(FFMPEG, ["-v", "error", "-nostdin", "-i", str(path), "-map", "0:a:0", "-vn",
                              "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "s16le", "-"])

    def cancel(self) -> None:
        if self._proc is not None:
            proc, self._proc = self._proc, None
            proc.kill()
            proc.waitForFinished(1000)
            proc.deleteLater()

    def _on_finished(self, proc: QProcess, code: int, status) -> None:
        if proc is not self._proc:   # carregamento antigo, cancelado
            return
        self._buf.extend(bytes(proc.readAllStandardOutput()))
        self._proc = None
        proc.deleteLater()
        if code != 0 or status != QProcess.ExitStatus.NormalExit or len(self._buf) < 4:
            return  # sem faixa de áudio ou erro: timeline fica sem forma de onda
        samples = np.frombuffer(bytes(self._buf[: len(self._buf) // 2 * 2]), dtype=np.int16)
        self._buf = bytearray()
        block = SAMPLE_RATE // PEAKS_PER_SEC
        n = len(samples) // block * block
        if n == 0:
            return
        peaks = np.abs(samples[:n].astype(np.int32)).reshape(-1, block).max(axis=1).astype(np.float32)
        ref = float(np.percentile(peaks, 99.5)) or float(peaks.max()) or 1.0
        peaks = np.clip(peaks / ref, 0.0, 1.0) ** 0.75  # realça partes baixas
        self.ready.emit(peaks, float(PEAKS_PER_SEC))
