"""Ajustes de la app, guardados en un JSON dentro de la carpeta de datos."""
import copy
import json
from pathlib import Path

from .rutas import carpeta_datos, escritorio

PRESETS_SUBTITULOS = {
    "Horizontal 16:9": {"max_caracteres": 42, "max_lineas": 2, "max_duracion": 6.0},
    "Vertical 9:16": {"max_caracteres": 22, "max_lineas": 2, "max_duracion": 3.0},
    "Una línea corta": {"max_caracteres": 18, "max_lineas": 1, "max_duracion": 2.0},
}

NAVEGADORES = ["firefox", "chrome", "edge", "brave", "opera", "ninguno"]

DEFAULTS = {
    "carpeta_clientes": str(Path.home() / "Documents" / "clientes"),
    "carpeta_salida": str(escritorio()),
    "encabezado_copia": "Mi cliente mandó estos audios. Actualizá el guion según lo que dice:",
    "navegador_cookies": "firefox",
    "preset_subtitulos": "Horizontal 16:9",
    "formato_subtitulos": dict(PRESETS_SUBTITULOS["Horizontal 16:9"]),
    "presets_propios": {},
    "temperatura": 0.0,
    "modelo_audio": "gpt-transcribe",
    "modelo_subtitulos": "whisper-1",
    "salida_srt": True,
    "salida_txt": False,
    "exportar_palabras_json": False,
    "env_importado": False,
}

# Dónde guardaba la API key la app vieja.
ENV_VIEJO = Path.home() / "Documents" / "AutoSRT" / "ApiOpenAI" / ".env"


class Ajustes:
    def __init__(self, ruta: Path | None = None):
        self.ruta = ruta or (carpeta_datos() / "ajustes.json")
        self.datos = copy.deepcopy(DEFAULTS)
        if self.ruta.exists():
            try:
                guardados = json.loads(self.ruta.read_text(encoding="utf-8"))
                self.datos.update({k: v for k, v in guardados.items() if k in DEFAULTS})
            except (OSError, json.JSONDecodeError):
                pass  # Ajustes dañados: se usan los valores por defecto.

    def __getitem__(self, clave):
        return self.datos[clave]

    def __setitem__(self, clave, valor):
        self.datos[clave] = valor
        self.guardar()

    def guardar(self):
        tmp = self.ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.datos, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.ruta)

    def presets(self) -> dict:
        return {**PRESETS_SUBTITULOS, **self.datos["presets_propios"]}
