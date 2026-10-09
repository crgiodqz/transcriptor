import json
import os
import re
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

SIN_VENTANA = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0

_URL = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)


class ErrorDescarga(Exception):
    def __init__(self, mensaje: str, detalle: str = "", sugerir_actualizar: bool = False,
                 pide_sesion: bool = False):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.detalle = detalle
        self.sugerir_actualizar = sugerir_actualizar
        self.pide_sesion = pide_sesion


class DescargaCancelada(Exception):
    pass


@dataclass
class InfoVideo:
    url: str
    titulo: str
    canal: str
    duracion: float | None  # segundos
    sitio: str
    usa_cookies: bool = False

    @property
    def duracion_texto(self) -> str:
        if not self.duracion:
            return "?"
        s = int(self.duracion)
        return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def es_url(texto: str) -> bool:
    return bool(_URL.fullmatch(texto.strip()))


def extraer_urls(texto: str) -> list[str]:
    """Todas las URLs de un texto (una por línea o mezcladas), sin repetir y en orden."""
    vistas, urls = set(), []
    for u in _URL.findall(texto or ""):
        u = u.rstrip(".,;)")
        if u not in vistas:
            vistas.add(u)
            urls.append(u)
    return urls


# (patrón en el error de yt-dlp, mensaje claro, sugerir actualizar, pide sesión)
_ERRORES = [
    (r"could not (find|copy).*cookie|failed to (decrypt|load) .*cookies|cookies database",
     "No pude leer las cookies del navegador. Abrí ese navegador, iniciá sesión en el sitio y "
     "cerralo antes de reintentar (o cambiá el navegador en Ajustes).", False, False),
    (r"private video|this video is private|is private|account is private",
     "El video es privado.", False, True),
    (r"instagram.*(login|log in|cookies)|(login|log in).*instagram|instagram.*rate.?limit",
     "Instagram pide iniciar sesión. Entrá a Instagram desde Firefox con tu cuenta y probá de nuevo.",
     False, True),
    (r"sign in to confirm you.?re not a bot",
     "YouTube pide confirmar que no sos un robot. Entrá a YouTube desde Firefox con tu cuenta y probá de nuevo.",
     False, True),
    (r"sign in to confirm your age|age.?restricted|inappropriate for some users",
     "El video tiene restricción de edad: hace falta haber iniciado sesión en el navegador.", False, True),
    (r"login required|log in|requires? (authentication|login)|use --cookies|members.only|join this channel",
     "Este contenido pide iniciar sesión. Entrá al sitio desde el navegador configurado en Ajustes.",
     False, True),
    (r"unsupported url|is not a valid url|no such host|name or service not known.*?http",
     "El link no es válido o ese sitio no está soportado.", False, False),
    (r"video unavailable|has been removed|no longer available|does not exist|http error 404|not found",
     "El video no existe, fue borrado o no está disponible en tu país.", False, False),
    (r"geo.?restrict|not available in your country",
     "El video no está disponible en tu país.", False, False),
    (r"is live|live event|premieres in",
     "Es una transmisión en vivo o un estreno que todavía no terminó.", False, False),
    (r"unable to download webpage|getaddrinfo|timed out|connection (reset|refused|aborted)|"
     r"network is unreachable|temporary failure in name resolution|unable to connect|proxyerror|"
     r"tunnel connection failed|connection error",
     "No hay conexión o el sitio no responde. Revisá tu internet.", False, False),
    (r"unable to extract|signature extraction|nsig|http error 403|requested format is not available|"
     r"please report this issue|update to the latest version",
     "El sitio cambió algo y yt-dlp necesita actualizarse.", True, False),
]


def traducir_error(salida: str) -> ErrorDescarga:
    lineas = [l for l in salida.splitlines() if "ERROR" in l] or salida.splitlines()[-3:]
    texto = "\n".join(lineas).lower()
    for patron, mensaje, actualizar, sesion in _ERRORES:
        if re.search(patron, texto):
            return ErrorDescarga(mensaje, salida.strip(), actualizar, sesion)
    return ErrorDescarga("No se pudo descargar el audio. Probá actualizar yt-dlp en Ajustes.",
                         salida.strip(), True, False)


class Descargador:
    def __init__(self, ytdlp: str | list[str], ffmpeg_dir: str | None = None, navegador_cookies: str | None = "firefox",
                 registrar: Callable[[str], None] | None = None):
        # Ruta del ejecutable, o lista (ej. [python, "-m", "yt_dlp"]).
        self.ytdlp = [ytdlp] if isinstance(ytdlp, str) else list(ytdlp)
        self.ffmpeg_dir = ffmpeg_dir
        self.navegador_cookies = None if navegador_cookies in (None, "", "ninguno") else navegador_cookies
        self.registrar = registrar or (lambda _m: None)

    # --- ejecución -------------------------------------------------------------
    def _base(self, con_cookies: bool) -> list[str]:
        args = [*self.ytdlp, "--no-playlist", "--no-warnings", "--encoding", "utf-8"]
        if self.ffmpeg_dir:
            args += ["--ffmpeg-location", self.ffmpeg_dir]
        if con_cookies and self.navegador_cookies:
            args += ["--cookies-from-browser", self.navegador_cookies]
        return args

    def _correr(self, args: list[str], cancelar: threading.Event | None = None,
                al_leer_linea: Callable[[str], None] | None = None) -> tuple[int, str, str]:
        self.registrar("yt-dlp " + " ".join(args[len(self.ytdlp):]))
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                creationflags=SIN_VENTANA, env=env)
        salida: list[str] = []
        errores: list[str] = []

        def leer(flujo, destino, callback):
            for crudo in iter(flujo.readline, b""):
                linea = crudo.decode("utf-8", "replace").rstrip()
                destino.append(linea)
                if callback:
                    callback(linea)
            flujo.close()

        hilos = [threading.Thread(target=leer, args=(proc.stdout, salida, al_leer_linea), daemon=True),
                 threading.Thread(target=leer, args=(proc.stderr, errores, None), daemon=True)]
        for h in hilos:
            h.start()
        while proc.poll() is None:
            if cancelar is not None and cancelar.is_set():
                proc.kill()
                proc.wait()
                raise DescargaCancelada()
            time.sleep(0.2)
        for h in hilos:
            h.join(timeout=2)
        return proc.returncode, "\n".join(salida), "\n".join(errores)

    def _con_reintento(self, armar: Callable[[bool], list[str]], cancelar=None, al_leer_linea=None,
                       empezar_con_cookies: bool = False):
        """Primero sin cookies; si el sitio pide sesión, reintenta con las del navegador."""
        con_cookies = empezar_con_cookies and bool(self.navegador_cookies)
        codigo, out, err = self._correr(armar(con_cookies), cancelar, al_leer_linea)
        if codigo != 0:
            error = traducir_error(err or out)
            if error.pide_sesion and self.navegador_cookies and not con_cookies:
                self.registrar(f"El sitio pide sesión; reintento con cookies de {self.navegador_cookies}.")
                con_cookies = True
                codigo, out, err = self._correr(armar(True), cancelar, al_leer_linea)
                if codigo != 0:
                    raise traducir_error(err or out)
            else:
                raise error
        return out, con_cookies

    # --- API pública -----------------------------------------------------------
    def info(self, url: str, cancelar: threading.Event | None = None) -> InfoVideo:
        if not es_url(url):
            raise ErrorDescarga("El link no es válido.", url)
        out, con_cookies = self._con_reintento(
            lambda c: self._base(c) + ["-J", "--skip-download", url], cancelar)
        try:
            datos = json.loads(out.strip().splitlines()[-1])
        except (json.JSONDecodeError, IndexError):
            raise ErrorDescarga("yt-dlp devolvió una respuesta que no entiendo.", out[-2000:], True)
        if datos.get("_type") == "playlist" and not datos.get("duration"):
            raise ErrorDescarga("Es una lista de reproducción. Pegá el link de un video puntual.", url)
        return InfoVideo(
            url=datos.get("webpage_url") or url,
            titulo=datos.get("title") or datos.get("fulltitle") or "Sin título",
            canal=datos.get("channel") or datos.get("uploader") or datos.get("uploader_id") or "",
            duracion=datos.get("duration"),
            sitio=datos.get("extractor_key") or datos.get("extractor") or "",
            usa_cookies=con_cookies,
        )

    def descargar_audio(self, url: str, carpeta: Path, progreso: Callable[[float], None] | None = None,
                        cancelar: threading.Event | None = None, usa_cookies: bool = False) -> Path:
        """Baja SOLO el audio (la mejor pista de audio disponible) a `carpeta`."""
        carpeta.mkdir(parents=True, exist_ok=True)
        plantilla = str(carpeta / "descarga.%(ext)s")

        def linea(l: str):
            m = re.match(r"PROGRESO\s+([\d.]+)%", l.strip())
            if m and progreso:
                progreso(min(1.0, float(m.group(1)) / 100))

        self._con_reintento(
            lambda c: self._base(c) + [
                "-f", "bestaudio/best", "-o", plantilla, "--newline", "--progress",
                "--progress-template", "download:PROGRESO %(progress._percent_str)s", url],
            cancelar, linea, empezar_con_cookies=usa_cookies)
        archivos = [p for p in carpeta.glob("descarga.*") if not p.name.endswith((".part", ".ytdl"))]
        if not archivos:
            raise ErrorDescarga("La descarga terminó pero no encuentro el archivo.", str(carpeta))
        return max(archivos, key=lambda p: p.stat().st_size)

    def version(self) -> str:
        try:
            codigo, out, _ = self._correr([*self.ytdlp, "--version"])
            return out.strip() if codigo == 0 else "?"
        except OSError:
            return "no encontrado"

    def actualizar(self) -> tuple[bool, str]:
        """Actualiza el ejecutable de yt-dlp (solo funciona con la versión .exe independiente)."""
        codigo, out, err = self._correr([*self.ytdlp, "-U"])
        texto = (out + "\n" + err).strip()
        return codigo == 0, texto
