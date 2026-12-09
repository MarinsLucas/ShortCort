"""Informações do vídeo (ffprobe), comandos do ffmpeg e fila de renderização."""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, Signal

from .models import FILL, FIT  # noqa: F401  (reexportados)
from .sysdeps import FFMPEG, FFPROBE, FONTS_DIR, NO_WINDOW, filter_path
BLACK = "black"
BLUR = "blur"


@dataclass
class VideoInfo:
    path: Path
    duration: float
    fps: float
    width: int
    height: int


def probe(path: Path) -> VideoInfo:
    out = subprocess.run(
        [FFPROBE, "-v", "error", "-print_format", "json",
         "-show_streams", "-show_format", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True, **NO_WINDOW,
    ).stdout
    data = json.loads(out)
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    if video is None:
        raise ValueError("O arquivo não tem faixa de vídeo.")
    duration = float(data.get("format", {}).get("duration") or video.get("duration") or 0)
    fps = 30.0
    rate = video.get("avg_frame_rate") or video.get("r_frame_rate") or "30/1"
    try:
        num, den = rate.split("/")
        if float(den) > 0 and float(num) > 0:
            fps = float(num) / float(den)
    except ValueError:
        pass
    return VideoInfo(path, duration, fps, int(video.get("width", 0)), int(video.get("height", 0)))


@dataclass
class RenderSettings:
    width: int = 1080
    height: int = 1920
    mode: str = FIT
    background: str = BLUR
    crf: int = 20


def _even(n: float) -> int:
    return max(2, int(round(n / 2)) * 2)


def _escape(text: str, chars: str) -> str:
    return "".join("\\" + c if c in chars else c for c in text)


def _filter_path(path: Path) -> str:
    """Caminho como valor de opção dentro de um filter_complex.

    O ffmpeg interpreta escapes em dois níveis: primeiro o grafo
    (separadores de filtros), depois as opções do filtro.
    """
    return _escape(_escape(filter_path(path), "\\':"), "\\'[],;")


def build_filter(s: RenderSettings, ass: Path | None = None) -> str:
    """filter_complex que gera o rótulo [v]; com `ass`, queima a legenda."""
    base = _build_frame_filter(s)
    if ass is not None:
        # fontsdir: fontes que acompanham o programa (Roboto), também no Windows.
        base = (base[: -len("[v]")]
                + f",ass=filename={_filter_path(ass)}:fontsdir={_filter_path(FONTS_DIR)}[v]")
    return base


def _build_frame_filter(s: RenderSettings) -> str:
    w, h = s.width, s.height
    if s.mode == FILL:
        return (f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,"
                f"crop={w}:{h},setsar=1[v]")
    fg = f"scale={w}:{h}:force_original_aspect_ratio=decrease"
    if s.background == BLACK:
        return f"[0:v]{fg},pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,setsar=1[v]"
    # Fundo desfocado: desfoca numa versão reduzida (bem mais rápido) e amplia.
    sw, sh = _even(w / 4), _even(h / 4)
    return (f"[0:v]split=2[bg][fg];"
            f"[bg]scale={sw}:{sh}:force_original_aspect_ratio=increase,crop={sw}:{sh},"
            f"boxblur=10:2,scale={w}:{h},eq=brightness=-0.08[bgb];"
            f"[fg]{fg}[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2,setsar=1[v]")


def build_command(src: Path, s: RenderSettings, start: float, end: float, out: Path,
                  ass: Path | None = None) -> list[str]:
    return [
        FFMPEG, "-hide_banner", "-y", "-nostats", "-progress", "pipe:1",
        "-ss", f"{start:.3f}", "-i", str(src), "-t", f"{end - start:.3f}",
        "-filter_complex", build_filter(s, ass),
        "-map", "[v]", "-map", "0:a?",
        "-c:v", "libx264", "-preset", "medium", "-crf", str(s.crf), "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        str(out),
    ]


@dataclass
class Job:
    command: list[str]
    duration: float
    output: Path


class Renderer(QObject):
    """Executa os jobs em sequência, um processo ffmpeg por vez."""

    progress = Signal(float, str)   # fração 0..1, mensagem
    finished = Signal(bool, str)    # sucesso, mensagem

    def __init__(self, parent=None):
        super().__init__(parent)
        self._jobs: list[Job] = []
        self._index = 0
        self._done_secs = 0.0
        self._total_secs = 0.0
        self._stderr_tail = ""
        self._cancelled = False
        self._proc: QProcess | None = None

    @property
    def running(self) -> bool:
        return self._proc is not None

    def start(self, jobs: list[Job]) -> None:
        self._jobs = jobs
        self._index = 0
        self._done_secs = 0.0
        self._total_secs = sum(j.duration for j in jobs) or 1.0
        self._cancelled = False
        self._next()

    def cancel(self) -> None:
        if self._proc is not None:
            self._cancelled = True
            self._proc.kill()

    def _next(self) -> None:
        if self._index >= len(self._jobs):
            self._proc = None
            self.finished.emit(True, f"{len(self._jobs)} corte(s) renderizado(s).")
            return
        job = self._jobs[self._index]
        self._stderr_tail = ""
        proc = QProcess(self)
        proc.readyReadStandardOutput.connect(self._on_stdout)
        proc.readyReadStandardError.connect(self._on_stderr)
        proc.finished.connect(self._on_finished)
        proc.errorOccurred.connect(self._on_error)
        self._proc = proc
        self._emit_progress(0.0)
        proc.start(job.command[0], job.command[1:])

    def _emit_progress(self, current: float) -> None:
        job = self._jobs[self._index]
        current = min(max(current, 0.0), job.duration)
        frac = (self._done_secs + current) / self._total_secs
        self.progress.emit(frac, f"Renderizando corte {self._index + 1} de {len(self._jobs)}…")

    def _on_stdout(self) -> None:
        data = bytes(self._proc.readAllStandardOutput()).decode(errors="replace")
        for line in data.splitlines():
            key, _, value = line.partition("=")
            if key in ("out_time_us", "out_time_ms") and value.strip().lstrip("-").isdigit():
                self._emit_progress(int(value) / 1_000_000)

    def _on_stderr(self) -> None:
        data = bytes(self._proc.readAllStandardError()).decode(errors="replace")
        self._stderr_tail = (self._stderr_tail + data)[-3000:]

    def _on_error(self, error) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self._fail("Não foi possível iniciar o ffmpeg. Ele está instalado?")

    def _on_finished(self, code: int, status) -> None:
        if self._proc is None:
            return
        job = self._jobs[self._index]
        if self._cancelled:
            job.output.unlink(missing_ok=True)
            self._proc.deleteLater()
            self._proc = None
            self.finished.emit(False, "Renderização cancelada.")
            return
        if code != 0 or status != QProcess.ExitStatus.NormalExit:
            job.output.unlink(missing_ok=True)
            lines = [l for l in self._stderr_tail.strip().splitlines() if l.strip()]
            self._fail("O ffmpeg falhou:\n\n" + "\n".join(lines[-8:]))
            return
        self._proc.deleteLater()
        self._done_secs += job.duration
        self._index += 1
        self._next()

    def _fail(self, message: str) -> None:
        if self._proc is not None:
            self._proc.deleteLater()
        self._proc = None
        self.finished.emit(False, message)
