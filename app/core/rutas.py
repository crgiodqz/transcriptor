"""Dónde vive cada cosa: datos de la app, herramientas (ffmpeg, yt-dlp) y temporales."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

NOMBRE_APP = "Transcriptor"
ES_WINDOWS = sys.platform == "win32"
EMPAQUETADO = getattr(sys, "frozen", False)

# Carpeta raíz del proyecto (en desarrollo) o del .exe (empaquetado).
if EMPAQUETADO:
    RAIZ = Path(sys.executable).parent
    RECURSOS = Path(getattr(sys, "_MEIPASS", RAIZ))
else:
    RAIZ = Path(__file__).resolve().parents[2]
    RECURSOS = RAIZ

# Evita que cada llamada a ffmpeg/yt-dlp abra una ventana negra de consola en Windows.
SIN_VENTANA = subprocess.CREATE_NO_WINDOW if ES_WINDOWS else 0


def carpeta_datos() -> Path:
    """Ajustes, historial y log. Se puede cambiar con TRANSCRIPTOR_HOME (para pruebas)."""
    if os.environ.get("TRANSCRIPTOR_HOME"):
        base = Path(os.environ["TRANSCRIPTOR_HOME"])
    elif ES_WINDOWS:
        base = Path(os.environ.get("APPDATA", Path.home())) / NOMBRE_APP
    else:
        base = Path.home() / ".config" / NOMBRE_APP.lower()
    base.mkdir(parents=True, exist_ok=True)
    return base


def carpeta_bin_usuario() -> Path:
    """Copia actualizable de yt-dlp (el .exe empaquetado no se puede modificar)."""
    d = carpeta_datos() / "bin"
    d.mkdir(exist_ok=True)
    return d


def buscar_herramienta(nombre: str) -> str | None:
    """Busca ffmpeg / ffprobe / yt-dlp: primero la copia actualizada, luego la incluida, luego el PATH."""
    archivo = nombre + (".exe" if ES_WINDOWS else "")
    for carpeta in (carpeta_bin_usuario(), RECURSOS / "bin", RAIZ / "bin"):
        candidato = carpeta / archivo
        if candidato.is_file():
            return str(candidato)
    return shutil.which(nombre)


def escritorio() -> Path:
    for nombre in ("Desktop", "Escritorio"):
        p = Path.home() / nombre
        if p.is_dir():
            return p
    return Path.home()


def abrir_en_explorador(ruta: str | Path, seleccionar: bool = False) -> None:
    ruta = str(ruta)
    if ES_WINDOWS:
        if seleccionar and os.path.isfile(ruta):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(ruta)])
        else:
            os.startfile(ruta if os.path.isdir(ruta) else os.path.dirname(ruta))  # type: ignore[attr-defined]
    else:
        destino = ruta if os.path.isdir(ruta) else os.path.dirname(ruta)
        subprocess.Popen(["xdg-open", destino])
