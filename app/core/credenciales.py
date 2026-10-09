"""API key guardada en el almacén de credenciales de Windows (vía keyring)."""
from pathlib import Path

import keyring
from keyring.errors import KeyringError

from .errores import ErrorAmigable, traducir_error_openai

SERVICIO = "Transcriptor"
USUARIO = "openai_api_key"


def leer_api_key() -> str | None:
    try:
        return keyring.get_password(SERVICIO, USUARIO)
    except KeyringError:
        return None


def guardar_api_key(key: str) -> None:
    key = key.strip()
    if not key:
        raise ErrorAmigable("La API key está vacía.")
    try:
        keyring.set_password(SERVICIO, USUARIO, key)
    except KeyringError as e:
        raise ErrorAmigable("No se pudo guardar la API key en Windows.", str(e))


def borrar_api_key() -> None:
    try:
        keyring.delete_password(SERVICIO, USUARIO)
    except KeyringError:
        pass


def leer_env(ruta: Path) -> str | None:
    """Saca OPENAI_API_KEY de un archivo .env (el de la app vieja)."""
    try:
        for linea in ruta.read_text(encoding="utf-8-sig").splitlines():
            linea = linea.strip()
            if linea.startswith("export "):
                linea = linea[7:]
            if linea.startswith("OPENAI_API_KEY") and "=" in linea:
                valor = linea.split("=", 1)[1].strip().strip('"').strip("'")
                return valor or None
    except OSError:
        return None
    return None


def validar_api_key(key: str) -> None:
    """Hace una consulta mínima a OpenAI. Lanza ErrorAmigable si la key no sirve."""
    import openai

    try:
        openai.OpenAI(api_key=key, timeout=20).models.list()
    except openai.OpenAIError as e:
        raise traducir_error_openai(e)


def ocultar(key: str) -> str:
    return key[:7] + "…" + key[-4:] if len(key) > 14 else "•" * len(key)
