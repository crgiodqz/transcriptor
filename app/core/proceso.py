"""El paso a paso de cada trabajo: conseguir el audio, prepararlo, transcribir y unir."""
import json
import re
import shutil
import tempfile
import threading
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Callable

from descargador import Descargador, ErrorDescarga
from descargador.descargador import DescargaCancelada

from . import audio
from .errores import Cancelado, ErrorAmigable
from .subtitulos import Formato, a_srt, desplazar, resegmentar
from .transcriptor import Opciones, Palabra, Resultado, Transcriber

Avisar = Callable[[float, str], None]  # (fracción 0..1, texto de estado)
Registrar = Callable[[str], None]


@dataclass
class Fuente:
    valor: str                 # ruta de archivo o URL
    es_url: bool = False
    titulo: str = ""           # para mostrar
    canal: str = ""
    duracion: str = ""
    usa_cookies: bool = False

    def __post_init__(self):
        if not self.titulo:
            self.titulo = self.valor if self.es_url else Path(self.valor).name


@dataclass
class Contexto:
    transcriber: Transcriber
    opciones: Opciones
    descargador: Descargador | None = None
    cancelar: threading.Event = field(default_factory=threading.Event)
    registrar: Registrar = lambda _m: None


def _revisar(ctx: Contexto):
    if ctx.cancelar.is_set():
        raise Cancelado()


def transcribir_fuente(fuente: Fuente, ctx: Contexto, avisar: Avisar) -> Resultado:
    """Transcribe una fuente completa. Si es larga, la corta en partes y une los resultados."""
    tmp = Path(tempfile.mkdtemp(prefix="transcriptor_"))
    try:
        if fuente.es_url:
            if ctx.descargador is None:
                raise ErrorAmigable("No encuentro yt-dlp para descargar links.")
            avisar(0.0, "Descargando audio…")
            try:
                archivo = ctx.descargador.descargar_audio(
                    fuente.valor, tmp / "descarga", lambda f: avisar(0.3 * f, "Descargando audio…"),
                    ctx.cancelar, fuente.usa_cookies)
            except DescargaCancelada:
                raise Cancelado()
            except ErrorDescarga as e:
                raise ErrorAmigable(e.mensaje, e.detalle, e.sugerir_actualizar)
            base = 0.3
        else:
            archivo = Path(fuente.valor)
            if not archivo.is_file():
                raise ErrorAmigable(f"No encuentro el archivo «{archivo.name}». ¿Se movió o se borró?")
            base = 0.0

        _revisar(ctx)
        avisar(base + 0.02, "Preparando audio…")
        partes = audio.preparar_y_cortar(archivo, tmp, ctx.cancelar)
        ctx.registrar(f"{fuente.titulo}: audio listo, {len(partes)} parte(s), "
                      f"{partes[-1].fin:.0f} s en total.")

        textos: list[str] = []
        palabras: list[Palabra] = []
        idioma = ""
        tramo = (1.0 - base - 0.1) / len(partes)
        for n, parte in enumerate(partes):
            _revisar(ctx)
            etiqueta = f"Transcribiendo parte {n + 1} de {len(partes)}…" if len(partes) > 1 else "Transcribiendo…"
            avisar(base + 0.1 + tramo * n, etiqueta)
            r = ctx.transcriber.transcribir(parte.ruta, ctx.opciones)
            textos.append(r.texto)
            idioma = idioma or r.idioma
            if r.palabras:
                palabras.extend(desplazar(r.palabras, parte.inicio))
        _revisar(ctx)
        avisar(1.0, "Listo")
        return Resultado(texto=" ".join(t for t in textos if t).strip(),
                         palabras=palabras if ctx.opciones.con_palabras else None, idioma=idioma)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def unir_audios(textos: list[str]) -> str:
    """Pestaña Audio rápido: varios audios en un solo texto con separadores."""
    if len(textos) == 1:
        return textos[0]
    return "\n\n".join(f"Audio {n}\n{t}" for n, t in enumerate(textos, 1))


# --- Subtítulos --------------------------------------------------------------------

def nombre_seguro(texto: str, largo: int = 60) -> str:
    texto = re.sub(r'[<>:"/\\|?*\x00-\x1f#]', "", texto)
    texto = re.sub(r"\s+", "_", texto.strip())
    return texto[:largo].strip("._") or "video"


def ruta_libre(base: Path, extension: str) -> Path:
    """No pisa archivos existentes: agrega (2), (3)…"""
    ruta = base.with_name(base.name + extension)
    n = 2
    while ruta.exists():
        ruta = base.with_name(f"{base.name} ({n}){extension}")
        n += 1
    return ruta


def base_salida(fuente: Fuente, cliente: str, carpeta_urls: str, hoy: date | None = None) -> Path:
    """Archivo local: al lado del original, mismo nombre. URL: cliente_fecha_título en la carpeta por defecto."""
    if not fuente.es_url:
        p = Path(fuente.valor)
        return p.with_name(p.stem)
    fecha = (hoy or date.today()).strftime("%Y-%m-%d")
    partes = [nombre_seguro(cliente, 30)] if cliente else []
    partes += [fecha, nombre_seguro(fuente.titulo)]
    return Path(carpeta_urls) / "_".join(partes)


DURACION_MINIMA_PALABRA = 0.1  # Whisper a veces da start == end; así ninguna palabra dura 0 s


def estirar_palabras_cortas(palabras: list[Palabra], minimo: float = DURACION_MINIMA_PALABRA) -> list[Palabra]:
    """Da a cada palabra al menos `minimo` segundos, sin superponerlas.

    Primero usa el silencio de después y el de antes; si no alcanza, le saca tiempo
    a la palabra vecina (solo lo que le sobre por encima del mínimo).
    """
    ps = [Palabra(p.texto, p.inicio, p.fin) for p in palabras]
    for i, p in enumerate(ps):
        falta = minimo - (p.fin - p.inicio)
        if falta <= 1e-9:
            continue
        ant = ps[i - 1] if i > 0 else None
        sig = ps[i + 1] if i + 1 < len(ps) else None
        tomar = min(falta, max(0.0, sig.inicio - p.fin) if sig else falta)  # silencio después
        p.fin += tomar
        falta -= tomar
        tomar = min(falta, max(0.0, p.inicio - (ant.fin if ant else 0.0)))  # silencio antes
        p.inicio -= tomar
        falta -= tomar
        if ant and falta > 1e-9:  # de la palabra anterior
            tomar = min(falta, max(0.0, ant.fin - ant.inicio - minimo))
            ant.fin -= tomar
            p.inicio = min(p.inicio, ant.fin)
            falta -= tomar
        if sig and falta > 1e-9:  # de la palabra siguiente
            tomar = min(falta, max(0.0, sig.fin - sig.inicio - minimo))
            sig.inicio += tomar
            p.fin = max(p.fin, sig.inicio)
    return ps


def a_json_palabras(palabras: list[Palabra]) -> str:
    """Lista [{"id", "text", "start", "end"}] en segundos del archivo completo, una palabra por línea.

    Es el formato de transcripción que usa HyperFrames (ids "w0", "w1", …).
    """
    palabras = estirar_palabras_cortas([p for p in palabras if p.texto.strip()])
    lineas = [json.dumps({"id": f"w{n}", "text": p.texto, "start": round(p.inicio, 3), "end": round(p.fin, 3)},
                         ensure_ascii=False)
              for n, p in enumerate(palabras)]
    return "[\n" + ",\n".join(lineas) + "\n]\n" if lineas else "[]\n"


def guardar_subtitulos(resultado: Resultado, formato: Formato, base: Path,
                       srt: bool, txt: bool, palabras_json: bool = False) -> tuple[list[Path], str]:
    """Escribe .srt, .txt y/o .words.json. Devuelve (archivos escritos, contenido del SRT)."""
    contenido_srt = a_srt(resegmentar(resultado.palabras or [], formato))
    base.parent.mkdir(parents=True, exist_ok=True)
    escritos = []
    destino_srt = None
    if srt:
        destino_srt = ruta_libre(base, ".srt")
        destino_srt.write_text(contenido_srt, encoding="utf-8")
        escritos.append(destino_srt)
    if txt:
        destino = ruta_libre(base, ".txt")
        destino.write_text(resultado.texto + "\n", encoding="utf-8")
        escritos.append(destino)
    if palabras_json:
        # Mismo nombre que el .srt recién escrito ("v (2).srt" -> "v (2).words.json").
        destino = (destino_srt.with_name(destino_srt.stem + ".words.json") if destino_srt
                   else ruta_libre(base, ".words.json"))
        destino.write_text(a_json_palabras(resultado.palabras or []), encoding="utf-8")
        escritos.append(destino)
    return escritos, contenido_srt
