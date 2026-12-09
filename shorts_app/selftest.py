"""Autoteste do programa (usado no build do Windows, onde não há quem teste à mão).

Uso:  CortesVerticais --self-test RELATORIO.txt [--with-model]

Verifica: ffmpeg/ffprobe incluídos, renderização com legenda e fonte Roboto,
abertura da janela com o player, e (com --with-model) o worker de transcrição
na CPU com o modelo "tiny". Código de saída 0 = tudo certo.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path


def run_selftest(argv: list[str]) -> int:
    idx = argv.index("--self-test")
    log_path = Path(argv[idx + 1]) if len(argv) > idx + 1 and not argv[idx + 1].startswith("-") \
        else Path("selftest.log")
    lines: list[str] = []

    def log(msg: str) -> None:
        lines.append(msg)
        try:
            print(msg, flush=True)
        except Exception:
            pass
        log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    ok = True

    def check(name: str, fn) -> None:
        nonlocal ok
        try:
            detail = fn()
            log(f"[OK]    {name}" + (f": {detail}" if detail else ""))
        except Exception as exc:
            ok = False
            log(f"[FALHA] {name}: {type(exc).__name__}: {exc}")
            log(traceback.format_exc())

    from . import sysdeps
    from .render import RenderSettings, build_command, probe
    from .subtitles import SubtitleStyle, build_ass, build_events

    log(f"Sistema: {sys.platform} · empacotado: {sysdeps.FROZEN} · GPU habilitada: {sysdeps.GPU_SUPPORTED}")
    log(f"ffmpeg: {sysdeps.FFMPEG}")
    tmp = Path(tempfile.mkdtemp(prefix="cortes_selftest_"))
    video = tmp / "teste com espaço.mp4"

    def ffmpeg_version():
        out = subprocess.run([sysdeps.FFMPEG, "-version"], capture_output=True, text=True,
                             check=True, **sysdeps.NO_WINDOW).stdout
        return out.splitlines()[0]

    def make_video():
        subprocess.run([sysdeps.FFMPEG, "-v", "error", "-y",
                        "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=3",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
                        "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", str(video)],
                       capture_output=True, check=True, **sysdeps.NO_WINDOW)
        info = probe(video)
        return f"{info.width}x{info.height}, {info.duration:.1f}s"

    def render_with_subs():
        style = SubtitleStyle()
        st = RenderSettings(width=540, height=960)
        words = [(0.1, 0.5, "Teste"), (0.5, 1.0, "de"), (1.0, 1.6, "legenda")]
        ass = tmp / "legenda.ass"
        ass.write_text(build_ass(build_events(words, style, 2.0), style, st.width, st.height), encoding="utf-8")
        out = tmp / "saída.mp4"
        cmd = build_command(video, st, 0.5, 2.5, out, ass)
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           **sysdeps.NO_WINDOW)
        if r.returncode != 0 or not out.exists():
            raise RuntimeError(r.stderr[-1500:])
        if "fontselect" in r.stderr and "Roboto" not in r.stderr:
            return f"{out.stat().st_size} bytes (aviso de fonte: {r.stderr[-300:]})"
        return f"{out.stat().st_size} bytes"

    def open_window():
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication

        from .main_window import MainWindow
        app = QApplication.instance() or QApplication([])
        win = MainWindow()
        win.open_video(video)
        result = {}

        def done():
            result["duration"] = win.timeline.duration
            result["wave"] = win.timeline.peaks is not None
            win.waveform.cancel()
            app.quit()
        QTimer.singleShot(4000, done)
        app.exec()
        if not result.get("duration"):
            raise RuntimeError("vídeo não carregou na janela")
        return f"duração {result['duration']:.1f}s, forma de onda: {result['wave']}"

    def worker():
        job = {"path": str(video), "segments": [[0.0, 2.0]], "model": "tiny", "language": "pt"}
        env = dict(os.environ, PYTHONUNBUFFERED="1", HF_HUB_DISABLE_PROGRESS_BARS="1",
                   HF_HUB_DISABLE_SYMLINKS_WARNING="1")
        libs = sysdeps.nvidia_lib_dirs()
        if libs:
            env["LD_LIBRARY_PATH"] = ":".join(libs + [env.get("LD_LIBRARY_PATH", "")])
        cmd = sysdeps.worker_command()
        r = subprocess.run(cmd, input=json.dumps(job), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=env, timeout=900,
                           cwd=None if sysdeps.FROZEN else str(sysdeps.PACKAGE_DIR.parent),
                           **sysdeps.NO_WINDOW)
        events = [json.loads(l) for l in r.stdout.splitlines() if l.startswith("{")]
        kinds = [e["type"] for e in events]
        if "done" not in kinds:
            raise RuntimeError(f"saída: {r.stdout[-800:]}\nerros: {r.stderr[-1500:]}")
        status = [e["msg"] for e in events if e["type"] == "status"]
        return status[-1] if status else "ok"

    check("ffmpeg executa", ffmpeg_version)
    check("gera e lê vídeo de teste", make_video)
    check("renderiza vertical com legenda (libass + Roboto)", render_with_subs)
    check("abre a janela e carrega o vídeo", open_window)
    if "--with-model" in argv:
        check("worker de transcrição (modelo tiny)", worker)
    log("RESULTADO: " + ("TUDO OK" if ok else "HOUVE FALHAS"))
    return 0 if ok else 1
