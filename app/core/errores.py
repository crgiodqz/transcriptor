"""Errores con un mensaje claro para mostrar en pantalla y el detalle técnico para el log."""


class ErrorAmigable(Exception):
    def __init__(self, mensaje: str, detalle: str = "", sugerir_actualizar: bool = False):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.detalle = detalle
        self.sugerir_actualizar = sugerir_actualizar


class Cancelado(Exception):
    """El usuario apretó Cancelar."""


def traducir_error_openai(e: Exception) -> ErrorAmigable:
    """Convierte errores de la librería de OpenAI en mensajes entendibles."""
    import openai

    detalle = f"{type(e).__name__}: {e}"
    texto = str(e).lower()
    if isinstance(e, openai.AuthenticationError):
        return ErrorAmigable("La API key no es válida. Revisala en Ajustes.", detalle)
    if isinstance(e, openai.PermissionDeniedError):
        return ErrorAmigable("Tu cuenta de OpenAI no tiene permiso para usar este modelo.", detalle)
    if isinstance(e, openai.RateLimitError):
        if "quota" in texto or "billing" in texto:
            return ErrorAmigable("Tu cuenta de OpenAI se quedó sin saldo. Cargá crédito en platform.openai.com.", detalle)
        return ErrorAmigable("OpenAI está recibiendo demasiados pedidos. Esperá un minuto y probá de nuevo.", detalle)
    if isinstance(e, openai.APITimeoutError):
        return ErrorAmigable("OpenAI tardó demasiado en responder. Probá de nuevo.", detalle)
    if isinstance(e, openai.APIConnectionError):
        return ErrorAmigable("No hay conexión con OpenAI. Revisá tu internet.", detalle)
    if isinstance(e, openai.BadRequestError):
        if "keyword" in texto:
            return ErrorAmigable("OpenAI rechazó el glosario del cliente. Revisá que no tenga signos < o >.", detalle)
        if "too large" in texto or "maximum" in texto or "duration" in texto:
            return ErrorAmigable("El audio es demasiado largo para OpenAI incluso cortado en partes.", detalle)
        return ErrorAmigable("OpenAI rechazó el audio. Puede estar dañado o vacío.", detalle)
    if isinstance(e, openai.InternalServerError):
        return ErrorAmigable("OpenAI tuvo un error de su lado. Probá de nuevo en unos minutos.", detalle)
    return ErrorAmigable("Algo falló al hablar con OpenAI.", detalle)
