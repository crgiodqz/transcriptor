"""Descarga de audio desde URLs (YouTube, Instagram, TikTok, etc.) con yt-dlp.

Módulo independiente: no depende de la interfaz ni del resto de la app, así se
puede copiar a otro proyecto. Solo necesita la ruta de yt-dlp y (opcional) de ffmpeg.

Uso mínimo:
    d = Descargador("yt-dlp", navegador_cookies="firefox")
    info = d.info("https://youtu.be/...")
    ruta = d.descargar_audio(info.url, Path("carpeta"))
"""
from .descargador import Descargador, ErrorDescarga, InfoVideo, extraer_urls, es_url, traducir_error

__all__ = ["Descargador", "ErrorDescarga", "InfoVideo", "extraer_urls", "es_url", "traducir_error"]
