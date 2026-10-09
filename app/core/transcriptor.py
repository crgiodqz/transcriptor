"""Motores de transcripción detrás de una interfaz común.

El resto de la app solo conoce `Transcriber`. Para sumar Whisper local más adelante
alcanza con escribir otra clase que implemente `transcribir()`.
"""
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Palabra:
    texto: str
    inicio: float
    fin: float


@dataclass
class Opciones:
    prompt: str = ""
    keywords: list[str] = field(default_factory=list)
    idioma: str = ""          # ISO-639-1 ("es") o vacío para detección automática
    temperatura: float = 0.0
    con_palabras: bool = False  # pedir timestamps por palabra


@dataclass
class Resultado:
    texto: str
    palabras: list[Palabra] | None = None
    idioma: str = ""


class Transcriber(ABC):
    nombre: str = ""
    da_timestamps: bool = False
    max_prompt: int | None = None

    @abstractmethod
    def transcribir(self, audio: Path, opciones: Opciones) -> Resultado:
        ...


# Qué sabe hacer cada modelo de OpenAI (verificado en la documentación, octubre 2026).
MODELOS_OPENAI = {
    "gpt-transcribe": {"timestamps": False, "keywords": True,
                       "descripcion": "El más preciso. Solo texto."},
    "gpt-4o-transcribe": {"timestamps": False, "keywords": False,
                          "descripcion": "Generación anterior. Solo texto."},
    "gpt-4o-mini-transcribe": {"timestamps": False, "keywords": False,
                               "descripcion": "Más barato. Solo texto."},
    "whisper-1": {"timestamps": True, "keywords": False,
                  "descripcion": "El único con tiempos por palabra (subtítulos)."},
}


class OpenAITranscriber(Transcriber):
    def __init__(self, api_key: str, modelo: str, cliente=None):
        if modelo not in MODELOS_OPENAI:
            raise ValueError(f"Modelo desconocido: {modelo}")
        self.nombre = modelo
        self.capacidades = MODELOS_OPENAI[modelo]
        self.da_timestamps = self.capacidades["timestamps"]
        # whisper-1 solo tiene en cuenta el final del prompt (~224 tokens).
        self.max_prompt = 800 if modelo == "whisper-1" else 4000
        if cliente is None:
            import openai
            cliente = openai.OpenAI(api_key=api_key, timeout=600, max_retries=2)
        self.cliente = cliente

    def transcribir(self, audio: Path, opciones: Opciones) -> Resultado:
        import openai

        from .errores import traducir_error_openai

        params: dict = {"model": self.nombre}
        if opciones.prompt:
            params["prompt"] = opciones.prompt[-self.max_prompt:]
        if opciones.temperatura:
            params["temperature"] = opciones.temperatura
        if self.capacidades["keywords"]:
            if opciones.keywords:
                params["keywords"] = opciones.keywords
            if opciones.idioma:
                params["languages"] = [opciones.idioma]
        elif opciones.idioma:
            params["language"] = opciones.idioma

        quiere_palabras = opciones.con_palabras and self.da_timestamps
        if quiere_palabras:
            params["response_format"] = "verbose_json"
            params["timestamp_granularities"] = ["word", "segment"]
        else:
            params["response_format"] = "json"

        try:
            with open(audio, "rb") as f:
                r = self.cliente.audio.transcriptions.create(file=f, **params)
        except openai.OpenAIError as e:
            raise traducir_error_openai(e)

        texto = (getattr(r, "text", "") or "").strip()
        idioma = getattr(r, "language", "") or ""
        if not quiere_palabras:
            return Resultado(texto=texto, idioma=idioma)
        crudas = [Palabra(w.word, float(w.start), float(w.end)) for w in (getattr(r, "words", None) or [])]
        return Resultado(texto=texto, palabras=puntuar_palabras(crudas, texto), idioma=idioma)


def _normalizar(s: str) -> str:
    return re.sub(r"[^\w]", "", s.lower())


def puntuar_palabras(palabras: list[Palabra], texto: str) -> list[Palabra]:
    """Whisper devuelve las palabras con tiempos pero SIN puntuación ni mayúsculas.

    Esto recorre el texto completo (que sí está puntuado) y le pone a cada palabra
    su forma con puntuación, para que los subtítulos queden bien escritos.
    """
    tokens = texto.split()
    salida: list[Palabra] = []
    i = j = 0
    while i < len(palabras):
        p = palabras[i]
        if j >= len(tokens):
            salida.append(p)
            i += 1
            continue
        tok = tokens[j]
        nt, np_ = _normalizar(tok), _normalizar(p.texto)
        if not nt:  # token que es solo puntuación (ej. "—"): se pega a la palabra anterior
            if salida:
                salida[-1].texto += " " + tok
            j += 1
            continue
        if nt == np_:
            salida.append(Palabra(tok, p.inicio, p.fin))
            i += 1
            j += 1
            continue
        # Una palabra del texto que Whisper partió en varias ("bien-estar", "3,5").
        k, acumulado = i, ""
        while k < len(palabras) and len(acumulado) < len(nt):
            acumulado += _normalizar(palabras[k].texto)
            k += 1
        if acumulado == nt and k > i + 1:
            salida.append(Palabra(tok, p.inicio, palabras[k - 1].fin))
            i, j = k, j + 1
            continue
        # Varias palabras del texto que Whisper unió en una.
        k, acumulado = j, ""
        while k < len(tokens) and len(acumulado) < len(np_):
            acumulado += _normalizar(tokens[k])
            k += 1
        if acumulado == np_ and k > j + 1:
            salida.append(Palabra(" ".join(tokens[j:k]), p.inicio, p.fin))
            i, j = i + 1, k
            continue
        # No coinciden: se buscan más adelante para re-sincronizar.
        adelante = next((m for m in range(j + 1, min(j + 6, len(tokens)))
                         if _normalizar(tokens[m]) == np_), None)
        if adelante is not None:
            if salida:
                salida[-1].texto += " " + " ".join(tokens[j:adelante])
            j = adelante
            continue
        salida.append(p)
        i += 1
        j += 1
    return salida
