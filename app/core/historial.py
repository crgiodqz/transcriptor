"""Últimas 30 transcripciones, guardadas en la carpeta de datos."""
import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from .rutas import carpeta_datos

MAXIMO = 30


@dataclass
class Entrada:
    texto: str
    origen: list[str]
    cliente: str = ""
    tipo: str = "audio"  # "audio" o "subtitulos"
    archivos: list[str] = field(default_factory=list)
    fecha: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    id: str = field(default_factory=lambda: uuid.uuid4().hex)


class Historial:
    def __init__(self, ruta: Path | None = None):
        self.ruta = ruta or (carpeta_datos() / "historial.json")

    def listar(self) -> list[Entrada]:
        try:
            datos = json.loads(self.ruta.read_text(encoding="utf-8"))
            return [Entrada(**d) for d in datos]
        except (OSError, json.JSONDecodeError, TypeError):
            return []

    def agregar(self, entrada: Entrada) -> None:
        entradas = [entrada, *self.listar()][:MAXIMO]
        tmp = self.ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps([asdict(e) for e in entradas], ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.ruta)

    def borrar_todo(self) -> None:
        self.ruta.unlink(missing_ok=True)
