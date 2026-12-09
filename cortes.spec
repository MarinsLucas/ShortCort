# -*- mode: python ; coding: utf-8 -*-
# Empacotamento com PyInstaller (pasta com executável).
#   pyinstaller cortes.spec --noconfirm
# Se existir a pasta bin/ com ffmpeg(.exe) e ffprobe(.exe), eles vão junto.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = Path(SPECPATH)
IS_WINDOWS = sys.platform == "win32"

datas = [
    (str(ROOT / "shorts_app" / "assets"), "shorts_app/assets"),
    (str(ROOT / "THIRD_PARTY_NOTICES.md"), "."),
]
datas += collect_data_files("faster_whisper")      # modelo do filtro de voz (VAD)

binaries = []
binaries += collect_dynamic_libs("ctranslate2")
binaries += collect_dynamic_libs("onnxruntime")

bin_dir = ROOT / "bin"
for name in ("ffmpeg", "ffprobe"):
    exe = bin_dir / (name + (".exe" if IS_WINDOWS else ""))
    if exe.is_file():
        binaries.append((str(exe), "bin"))
for extra in bin_dir.glob("LICENSE*"):
    datas.append((str(extra), "bin"))

a = Analysis(
    [str(ROOT / "cortes.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=["shorts_app.transcribe_worker", "shorts_app.selftest"],
    excludes=[
        "nvidia",            # CUDA: só no Linux rodando do código
        "tkinter", "matplotlib", "IPython", "pytest",
        "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
        "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtPdf", "PySide6.QtCharts",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="CortesVerticais",
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="CortesVerticais")
