# Receta de PyInstaller para generar dist\Transcriptor\Transcriptor.exe (la usa crear_exe.bat).
import sys
from pathlib import Path

raiz = Path(SPECPATH)
ext = ".exe" if sys.platform == "win32" else ""

# ffmpeg, ffprobe y yt-dlp viajan dentro de la app, en la subcarpeta bin.
binarios = [(str(raiz / "bin" / f"{n}{ext}"), "bin") for n in ("ffmpeg", "ffprobe", "yt-dlp")
            if (raiz / "bin" / f"{n}{ext}").exists()]

a = Analysis(
    ["iniciar.py"],
    pathex=[str(raiz)],
    binaries=binarios,
    datas=[(str(raiz / "recursos"), "recursos")],
    hiddenimports=["keyring.backends.Windows", "win32ctypes.core"],
    excludes=["tkinter", "pytest", "yt_dlp", "PySide6.QtWebEngineCore", "PySide6.QtQuick", "PySide6.QtQml",
              "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtCharts", "PySide6.QtDataVisualization"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Transcriptor",
    console=False,
    icon=str(raiz / "recursos" / "icono.ico"),
)
coll = COLLECT(exe, a.binaries, a.datas, name="Transcriptor")
