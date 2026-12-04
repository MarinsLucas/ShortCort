"""Roda o transcribe_worker num QProcess e repassa o progresso para a interface."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _nvidia_lib_dirs() -> list[str]:
    """Bibliotecas CUDA instaladas via pip (nvidia-cublas-cu12, nvidia-cudnn-cu12)."""
    try:
        import nvidia  # pacote namespace
    except ImportError:
        return []
    dirs = []
    for base in nvidia.__path__:
        for name in sorted(os.listdir(base)):
            lib = os.path.join(base, name, "lib")
            if os.path.isdir(lib):
                dirs.append(lib)
    return dirs


class Transcriber(QObject):
    status = Signal(str)
    progress = Signal(float)                 # fração total 0..1
    finished = Signal(bool, str, object)     # sucesso, mensagem, {índice: [palavras]}

    def __init__(self, parent=None):
        super().__init__(parent)
        self._proc: QProcess | None = None
        self._buf = ""
        self._stderr = ""
        self._results: dict[int, list] = {}
        self._count = 0
        self._cancelled = False
        self._ended = False

    @property
    def running(self) -> bool:
        return self._proc is not None

    def start(self, path: Path, segments: list[tuple[float, float]], model: str, language: str) -> None:
        self._buf, self._stderr, self._results = "", "", {}
        self._count = len(segments)
        self._cancelled = self._ended = False
        proc = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        libs = _nvidia_lib_dirs()
        if libs:
            current = env.value("LD_LIBRARY_PATH", "")
            env.insert("LD_LIBRARY_PATH", ":".join(libs + ([current] if current else [])))
        env.insert("PYTHONUNBUFFERED", "1")
        env.insert("HF_HUB_DISABLE_PROGRESS_BARS", "1")
        proc.setProcessEnvironment(env)
        proc.setWorkingDirectory(str(PROJECT_ROOT))
        proc.readyReadStandardOutput.connect(self._on_stdout)
        proc.readyReadStandardError.connect(self._on_stderr)
        proc.finished.connect(self._on_finished)
        proc.errorOccurred.connect(self._on_error)
        self._proc = proc
        proc.start(sys.executable, ["-m", "shorts_app.transcribe_worker"])
        job = {"path": str(path), "segments": [list(s) for s in segments],
               "model": model, "language": language or None}
        proc.write(json.dumps(job).encode())
        proc.closeWriteChannel()

    def cancel(self) -> None:
        if self._proc is not None:
            self._cancelled = True
            self._proc.kill()

    def _on_stdout(self) -> None:
        self._buf += bytes(self._proc.readAllStandardOutput()).decode(errors="replace")
        *lines, self._buf = self._buf.split("\n")
        for line in lines:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            kind = msg.get("type")
            if kind == "status":
                self.status.emit(msg["msg"])
            elif kind == "progress":
                self.progress.emit((msg["index"] + msg["frac"]) / max(1, self._count))
            elif kind == "segment":
                self._results[msg["index"]] = [tuple(w) for w in msg["words"]]
                self.progress.emit(len(self._results) / max(1, self._count))
            elif kind == "error":
                self._finish(False, "Erro na transcrição:\n\n" + msg["msg"])

    def _on_stderr(self) -> None:
        data = bytes(self._proc.readAllStandardError()).decode(errors="replace")
        self._stderr = (self._stderr + data)[-3000:]

    def _on_error(self, error) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self._finish(False, "Não foi possível iniciar a transcrição.")

    def _on_finished(self, code: int, status) -> None:
        if self._proc is None:
            return
        if self._cancelled:
            self._finish(False, "Transcrição cancelada.")
        elif code == 0 and len(self._results) == self._count:
            self._finish(True, "", self._results)
        else:
            lines = [l for l in self._stderr.strip().splitlines() if l.strip()]
            self._finish(False, "A transcrição falhou:\n\n" + "\n".join(lines[-8:]))

    def _finish(self, ok: bool, message: str, results=None) -> None:
        if self._ended:
            return
        self._ended = True
        proc, self._proc = self._proc, None
        if proc is not None:
            if proc.state() != QProcess.ProcessState.NotRunning:
                proc.kill()
            proc.deleteLater()
        self.finished.emit(ok, message, results or {})
