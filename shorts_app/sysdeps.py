"""Diferenças entre sistemas (Linux / Windows) e entre rodar do código ou empacotado.

- ffmpeg/ffprobe: usa os executáveis que vêm junto do programa (pasta `bin/`),
  senão os do sistema (PATH).
- GPU (CUDA) para a transcrição: só no Linux. No Windows a transcrição roda na CPU.
- Empacotado (PyInstaller): o worker de transcrição é o próprio executável com
  `--transcribe-worker`.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")
FROZEN = getattr(sys, "frozen", False)

# Pasta do pacote shorts_app (no executável empacotado, dentro de _internal).
PACKAGE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = PACKAGE_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"

# Onde procurar ffmpeg/ffprobe que acompanham o programa.
_BIN_DIRS = [
    Path(sys.executable).resolve().parent / "bin",   # ao lado do .exe
    PACKAGE_DIR.parent / "bin",                       # raiz do projeto / _internal
]

WORKER_FLAG = "--transcribe-worker"

# Sem janela de console piscando a cada chamada do ffmpeg (Windows).
NO_WINDOW: dict = {"creationflags": subprocess.CREATE_NO_WINDOW} if IS_WINDOWS else {}

GPU_SUPPORTED = IS_LINUX and not os.environ.get("SHORTCORT_FORCE_CPU")  # força CPU p/ testes


def _find_tool(name: str) -> str:
    exe = name + (".exe" if IS_WINDOWS else "")
    for d in _BIN_DIRS:
        candidate = d / exe
        if candidate.is_file():
            return str(candidate)
    return shutil.which(name) or name


FFMPEG = _find_tool("ffmpeg")
FFPROBE = _find_tool("ffprobe")


def worker_command() -> list[str]:
    """Comando que inicia o processo de transcrição."""
    if FROZEN:
        return [sys.executable, WORKER_FLAG]
    return [sys.executable, "-m", "shorts_app.transcribe_worker"]


def nvidia_lib_dirs() -> list[str]:
    """Bibliotecas CUDA instaladas via pip (nvidia-cublas-cu12, nvidia-cudnn-cu12). Só Linux."""
    if not GPU_SUPPORTED:
        return []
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


def filter_path(path: Path) -> str:
    """Caminho em formato aceito pelos filtros do ffmpeg (barras normais no Windows)."""
    return path.as_posix() if IS_WINDOWS else str(path)
