"""Lo que comparten todas las pantallas: ajustes, historial, clientes, log y herramientas."""
import logging
import logging.handlers
import os
import shutil
import subprocess
import sys

from PySide6.QtCore import QObject, Signal

from descargador import Descargador

from ..core import credenciales
from ..core.ajustes import Ajustes
from ..core.clientes import Clientes
from ..core.errores import ErrorAmigable
from ..core.historial import Historial
from ..core.rutas import EMPAQUETADO, SIN_VENTANA, buscar_herramienta, carpeta_bin_usuario, carpeta_datos
from ..core.transcriptor import OpenAITranscriber

log = logging.getLogger("transcriptor")


def configurar_log() -> str:
    ruta = carpeta_datos() / "transcriptor.log"
    manejador = logging.handlers.RotatingFileHandler(ruta, maxBytes=2_000_000, backupCount=2, encoding="utf-8")
    manejador.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(manejador)
    log.setLevel(logging.INFO)
    return str(ruta)


class Servicios(QObject):
    mensaje_log = Signal(str, str)       # (texto, nivel: info / detalle / error)
    clientes_cambiaron = Signal()
    ajustes_cambiaron = Signal()
    api_key_cambio = Signal()

    def __init__(self):
        super().__init__()
        self.ruta_log = configurar_log()
        self.ajustes = Ajustes()
        self.historial = Historial()

    # --- log -----------------------------------------------------------------------
    def info(self, texto: str):
        log.info(texto)
        self.mensaje_log.emit(texto, "info")

    def detalle(self, texto: str):
        """Detalle técnico: va al archivo de log y al panel en gris."""
        log.info(texto)
        self.mensaje_log.emit(texto, "detalle")

    def error(self, texto: str, detalle: str = ""):
        log.error(texto + (f"\n{detalle}" if detalle else ""))
        self.mensaje_log.emit(texto, "error")
        if detalle:
            self.mensaje_log.emit(detalle.strip()[-1500:], "detalle")

    # --- clientes --------------------------------------------------------------------
    @property
    def clientes(self) -> Clientes:
        return Clientes(self.ajustes["carpeta_clientes"])

    # --- OpenAI ----------------------------------------------------------------------
    def api_key(self) -> str | None:
        return credenciales.leer_api_key()

    def transcriber(self, modelo: str) -> OpenAITranscriber:
        key = self.api_key()
        if not key:
            raise ErrorAmigable("Falta cargar la API key de OpenAI en Ajustes.")
        return OpenAITranscriber(key, modelo)

    # --- yt-dlp ----------------------------------------------------------------------
    def comando_ytdlp(self) -> list[str] | None:
        ruta = buscar_herramienta("yt-dlp")
        if ruta:
            return [ruta]
        if not EMPAQUETADO:
            try:
                import yt_dlp  # noqa: F401  (instalado con pip, en desarrollo)
                python = sys.executable.replace("pythonw.exe", "python.exe")
                return [python, "-m", "yt_dlp"]
            except ImportError:
                pass
        return None

    def descargador(self) -> Descargador | None:
        cmd = self.comando_ytdlp()
        if not cmd:
            return None
        ffmpeg = buscar_herramienta("ffmpeg")
        return Descargador(cmd, os.path.dirname(ffmpeg) if ffmpeg else None,
                           self.ajustes["navegador_cookies"], registrar=self.detalle)

    def actualizar_ytdlp(self) -> tuple[bool, str]:
        """Se llama en segundo plano. Devuelve (ok, mensaje claro)."""
        cmd = self.comando_ytdlp()
        if not cmd:
            return False, "No encuentro yt-dlp."
        if len(cmd) > 1:  # versión de pip (modo desarrollo)
            r = subprocess.run([cmd[0], "-m", "pip", "install", "-U", "yt-dlp"], capture_output=True,
                               text=True, creationflags=SIN_VENTANA)
            self.detalle(r.stdout[-1500:] + r.stderr[-1500:])
            return r.returncode == 0, "yt-dlp actualizado." if r.returncode == 0 else "No se pudo actualizar yt-dlp."
        # El .exe incluido en la app no se puede modificar: se copia a la carpeta de datos y se actualiza esa.
        destino = carpeta_bin_usuario() / os.path.basename(cmd[0])
        if os.path.abspath(cmd[0]) != os.path.abspath(destino):
            shutil.copy2(cmd[0], destino)
        ok, salida = Descargador(str(destino)).actualizar()
        self.detalle(salida)
        if ok and "up to date" in salida.lower():
            return True, "yt-dlp ya estaba en la última versión."
        return ok, "yt-dlp actualizado." if ok else "No se pudo actualizar yt-dlp (detalle en el registro)."
