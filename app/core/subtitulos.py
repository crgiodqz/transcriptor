"""Armado de subtítulos propios a partir de los tiempos de cada palabra.

No usamos el corte que devuelve la API: agrupamos las palabras en bloques que
respeten el máximo de caracteres por línea, de líneas por bloque y de duración.
"""
from dataclasses import dataclass

from .transcriptor import Palabra

FIN_DE_FRASE = (".", "?", "!", "…", "?»", "!»", ".»", '."', '?"', '!"')
PAUSA_CORTE = 0.7      # silencio (s) a partir del cual conviene empezar otro bloque
DURACION_MINIMA = 0.8  # que ningún subtítulo dure menos que esto, si hay lugar
HUECO_MINIMO = 0.04    # separación mínima entre bloques


@dataclass
class Formato:
    max_caracteres: int = 42
    max_lineas: int = 2
    max_duracion: float = 6.0

    @classmethod
    def desde_dict(cls, d: dict) -> "Formato":
        return cls(int(d["max_caracteres"]), int(d["max_lineas"]), float(d["max_duracion"]))


@dataclass
class Bloque:
    inicio: float
    fin: float
    lineas: list[str]


def repartir_lineas(palabras: list[str], max_caracteres: int) -> list[str]:
    """Reparte palabras en líneas sin pasarse del máximo. Si entran en 2 líneas, las equilibra."""
    texto = " ".join(palabras)
    if len(texto) <= max_caracteres:
        return [texto]
    # Intento de 2 líneas equilibradas.
    mejor = None
    for corte in range(1, len(palabras)):
        a, b = " ".join(palabras[:corte]), " ".join(palabras[corte:])
        if len(a) <= max_caracteres and len(b) <= max_caracteres:
            # Preferir cortar después de una coma o punto, y luego la diferencia de largo.
            puntua = 0 if palabras[corte - 1].endswith((",", ".", ";", ":", "?", "!")) else 1
            costo = (puntua, abs(len(a) - len(b)))
            if mejor is None or costo < mejor[0]:
                mejor = (costo, [a, b])
    if mejor:
        return mejor[1]
    # Reparto voraz (o palabras más largas que una línea).
    lineas, actual = [], ""
    for p in palabras:
        if actual and len(actual) + 1 + len(p) > max_caracteres:
            lineas.append(actual)
            actual = p
        else:
            actual = f"{actual} {p}" if actual else p
    if actual:
        lineas.append(actual)
    return lineas


def _entra(palabras: list[str], formato: Formato) -> bool:
    return len(repartir_lineas(palabras, formato.max_caracteres)) <= formato.max_lineas


def resegmentar(palabras: list[Palabra], formato: Formato) -> list[Bloque]:
    bloques: list[Bloque] = []
    grupo: list[Palabra] = []

    def cerrar():
        if grupo:
            bloques.append(Bloque(grupo[0].inicio, grupo[-1].fin,
                                  repartir_lineas([p.texto for p in grupo], formato.max_caracteres)))
            grupo.clear()

    for p in palabras:
        if not p.texto.strip():
            continue
        if grupo:
            anterior = grupo[-1]
            textos = [g.texto for g in grupo] + [p.texto]
            if (not _entra(textos, formato)
                    or p.fin - grupo[0].inicio > formato.max_duracion
                    or p.inicio - anterior.fin >= PAUSA_CORTE
                    or anterior.texto.endswith(FIN_DE_FRASE)):
                # Si el bloque está casi lleno y hay una coma antes, cortar ahí queda más natural.
                coma = max((k for k, g in enumerate(grupo[:-1]) if g.texto.endswith((",", ";", ":"))),
                           default=None)
                if (coma is not None and not anterior.texto.endswith(FIN_DE_FRASE)
                        and p.inicio - anterior.fin < PAUSA_CORTE and coma >= len(grupo) // 2):
                    resto = grupo[coma + 1:]
                    del grupo[coma + 1:]
                    cerrar()
                    grupo.extend(resto)
                    if not _entra([g.texto for g in grupo] + [p.texto], formato) \
                            or p.fin - grupo[0].inicio > formato.max_duracion:
                        cerrar()
                else:
                    cerrar()
        grupo.append(p)
    cerrar()
    return ajustar_tiempos(bloques)


def ajustar_tiempos(bloques: list[Bloque]) -> list[Bloque]:
    """Sin superposiciones, y estirando un poco los subtítulos demasiado cortos."""
    for n, b in enumerate(bloques):
        siguiente = bloques[n + 1].inicio if n + 1 < len(bloques) else None
        if b.fin - b.inicio < DURACION_MINIMA:
            b.fin = b.inicio + DURACION_MINIMA
        if siguiente is not None and b.fin > siguiente - HUECO_MINIMO:
            b.fin = max(b.inicio + 0.1, siguiente - HUECO_MINIMO)
    return bloques


def tiempo_srt(segundos: float) -> str:
    ms = max(0, round(segundos * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def a_srt(bloques: list[Bloque]) -> str:
    salida = []
    for n, b in enumerate(bloques, 1):
        salida.append(f"{n}\n{tiempo_srt(b.inicio)} --> {tiempo_srt(b.fin)}\n" + "\n".join(b.lineas) + "\n")
    return "\n".join(salida)


def desplazar(palabras: list[Palabra], segundos: float) -> list[Palabra]:
    """Corre los tiempos de una parte para ubicarla en el audio completo."""
    return [Palabra(p.texto, p.inicio + segundos, p.fin + segundos) for p in palabras]
