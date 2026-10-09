"""Preparación del audio con ffmpeg: mono + comprimido, y corte en partes por silencios."""
import json
import re
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path

from .errores import Cancelado, ErrorAmigable
from .rutas import SIN_VENTANA, buscar_herramienta

# Mono, 16 kHz, MP3 a 32 kbps: suficiente para voz (es lo que usa Whisper por dentro)
# y ~14 MB por hora, muy por debajo del límite de 25 MB de la API.
FRECUENCIA = 16000
BITRATE = "32k"
LIMITE_API_BYTES = 24 * 1024 * 1024
# Partes de hasta 20 minutos: seguro para todos los modelos de transcripción.
DURACION_MAX_PARTE = 20 * 60

EXTENSIONES_AUDIO = {".opus", ".ogg", ".oga", ".m4a", ".mp3", ".wav", ".aac", ".flac", ".wma", ".amr"}
EXTENSIONES_VIDEO = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".wmv", ".mts", ".3gp", ".flv"}
EXTENSIONES = EXTENSIONES_AUDIO | EXTENSIONES_VIDEO


@dataclass
class Parte:
    ruta: Path
    inicio: float  # segundos desde el comienzo del audio original
    fin: float


def _herramienta(nombre: str) -> str:
    ruta = buscar_herramienta(nombre)
    if not ruta:
        raise ErrorAmigable(f"No encuentro {nombre}. Reinstalá la app o ejecutá abrir_app.bat de nuevo.")
    return ruta


def _correr(args: list[str], cancelar: threading.Event | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            creationflags=SIN_VENTANA)
    while True:
        try:
            out, err = proc.communicate(timeout=0.3)
            break
        except subprocess.TimeoutExpired:
            if cancelar is not None and cancelar.is_set():
                proc.kill()
                proc.communicate()
                raise Cancelado()
    return subprocess.CompletedProcess(args, proc.returncode,
                                       out.decode("utf-8", "replace"), err.decode("utf-8", "replace"))


def duracion(ruta: Path) -> float:
    r = _correr([_herramienta("ffprobe"), "-v", "error", "-show_entries", "format=duration",
                 "-of", "json", str(ruta)])
    try:
        return float(json.loads(r.stdout)["format"]["duration"])
    except (KeyError, ValueError, json.JSONDecodeError):
        raise ErrorAmigable(f"No pude leer el archivo «{ruta.name}». ¿Está dañado?", r.stderr)


def preparar(origen: Path, destino: Path, cancelar: threading.Event | None = None) -> Path:
    """Extrae el audio (también de videos), lo pasa a mono y lo comprime."""
    r = _correr([_herramienta("ffmpeg"), "-y", "-hide_banner", "-i", str(origen),
                 "-vn", "-ac", "1", "-ar", str(FRECUENCIA), "-c:a", "libmp3lame", "-b:a", BITRATE,
                 str(destino)], cancelar)
    if r.returncode != 0 or not destino.exists():
        if "does not contain any stream" in r.stderr or "Output file #0 does not contain" in r.stderr:
            raise ErrorAmigable(f"«{origen.name}» no tiene audio.", r.stderr[-2000:])
        raise ErrorAmigable(f"No pude leer el audio de «{origen.name}».", r.stderr[-2000:])
    return destino


def detectar_silencios(ruta: Path, umbral_db: int = -35, minimo: float = 0.3,
                       cancelar: threading.Event | None = None) -> list[tuple[float, float]]:
    r = _correr([_herramienta("ffmpeg"), "-hide_banner", "-i", str(ruta), "-af",
                 f"silencedetect=noise={umbral_db}dB:d={minimo}", "-f", "null", "-"], cancelar)
    return parsear_silencios(r.stderr)


def parsear_silencios(salida_ffmpeg: str) -> list[tuple[float, float]]:
    silencios, inicio = [], None
    for linea in salida_ffmpeg.splitlines():
        m = re.search(r"silence_start: (-?[\d.]+)", linea)
        if m:
            inicio = max(0.0, float(m.group(1)))
            continue
        m = re.search(r"silence_end: ([\d.]+)", linea)
        if m and inicio is not None:
            silencios.append((inicio, float(m.group(1))))
            inicio = None
    return silencios


def planear_cortes(total: float, silencios: list[tuple[float, float]],
                   maximo: float = DURACION_MAX_PARTE) -> list[float]:
    """Elige dónde cortar: en el silencio más largo de la última parte de cada tramo.

    Nunca corta en medio de una palabra si hay algún silencio disponible; solo si
    no hay ninguno en el tramo, corta en el máximo permitido.
    """
    cortes: list[float] = []
    inicio = 0.0
    while total - inicio > maximo:
        desde, hasta = inicio + maximo * 0.6, inicio + maximo
        candidatos = [(f - i, (i + f) / 2) for i, f in silencios if desde <= (i + f) / 2 <= hasta]
        if candidatos:
            # El silencio más largo; a igual largo, el más tardío.
            corte = max(candidatos)[1]
        else:
            corte = hasta
        cortes.append(round(corte, 3))
        inicio = corte
    return cortes


def cortar(ruta: Path, cortes: list[float], total: float, carpeta: Path,
           cancelar: threading.Event | None = None) -> list[Parte]:
    if not cortes:
        return [Parte(ruta, 0.0, total)]
    bordes = [0.0, *cortes, total]
    partes = []
    for n, (a, b) in enumerate(zip(bordes, bordes[1:]), 1):
        destino = carpeta / f"parte_{n:02d}.mp3"
        r = _correr([_herramienta("ffmpeg"), "-y", "-hide_banner", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}",
                     "-i", str(ruta), "-ac", "1", "-ar", str(FRECUENCIA), "-c:a", "libmp3lame",
                     "-b:a", BITRATE, str(destino)], cancelar)
        if r.returncode != 0:
            raise ErrorAmigable("No pude cortar el audio en partes.", r.stderr[-2000:])
        partes.append(Parte(destino, a, b))
    return partes


def preparar_y_cortar(origen: Path, carpeta: Path, cancelar: threading.Event | None = None,
                      maximo: float | None = None) -> list[Parte]:
    maximo = maximo or DURACION_MAX_PARTE
    preparado = preparar(origen, carpeta / "audio.mp3", cancelar)
    total = duracion(preparado)
    if total < 0.1:
        raise ErrorAmigable(f"«{origen.name}» no tiene audio.")
    cortes: list[float] = []
    if total > maximo or preparado.stat().st_size > LIMITE_API_BYTES:
        cortes = planear_cortes(total, detectar_silencios(preparado, cancelar=cancelar), maximo)
    partes = cortar(preparado, cortes, total, carpeta, cancelar)
    for p in partes:
        if p.ruta.stat().st_size > LIMITE_API_BYTES:
            raise ErrorAmigable("Una parte del audio quedó más pesada que el límite de OpenAI.")
    return partes
