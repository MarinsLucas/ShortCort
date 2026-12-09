"""Ponto de entrada do executável empacotado (PyInstaller).

    CortesVerticais                     abre o programa
    CortesVerticais video.mp4           abre o programa com um vídeo
    CortesVerticais --transcribe-worker processo interno de transcrição
    CortesVerticais --self-test LOG [--with-model]   verificação do pacote
"""
import os
import sys


def _ensure_streams() -> None:
    # Executável sem console (Windows): stdout/stderr podem não existir.
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))


def entry() -> int:
    from shorts_app.sysdeps import WORKER_FLAG

    if WORKER_FLAG in sys.argv:
        from shorts_app.transcribe_worker import run
        return run()
    _ensure_streams()
    if "--self-test" in sys.argv:
        from shorts_app.selftest import run_selftest
        return run_selftest(sys.argv)
    from shorts_app.__main__ import main
    return main()


if __name__ == "__main__":
    sys.exit(entry())
