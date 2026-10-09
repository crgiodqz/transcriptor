from types import SimpleNamespace

from app.core.transcriptor import OpenAITranscriber, Opciones, Palabra, puntuar_palabras


class ClienteFalso:
    """Reemplaza a OpenAI: guarda lo que se le pidió y devuelve una respuesta armada."""

    def __init__(self, respuesta):
        self.pedidos = []
        self.audio = SimpleNamespace(transcriptions=SimpleNamespace(create=self._create))
        self.respuesta = respuesta

    def _create(self, **kwargs):
        kwargs.pop("file")
        self.pedidos.append(kwargs)
        return self.respuesta


def test_gpt_transcribe_usa_keywords_e_idioma(tmp_path):
    audio = tmp_path / "a.mp3"
    audio.write_bytes(b"x")
    cliente = ClienteFalso(SimpleNamespace(text=" Hola Remax "))
    t = OpenAITranscriber("k", "gpt-transcribe", cliente)
    r = t.transcribir(audio, Opciones(prompt="ctx", keywords=["RE/MAX"], idioma="es"))
    assert r.texto == "Hola Remax"
    pedido = cliente.pedidos[0]
    assert pedido["model"] == "gpt-transcribe"
    assert pedido["response_format"] == "json"
    assert pedido["keywords"] == ["RE/MAX"]
    assert pedido["languages"] == ["es"]
    assert "language" not in pedido and "temperature" not in pedido


def test_whisper_pide_palabras(tmp_path):
    audio = tmp_path / "a.mp3"
    audio.write_bytes(b"x")
    words = [SimpleNamespace(word="hola", start=0.0, end=0.4), SimpleNamespace(word="mundo", start=0.5, end=0.9)]
    cliente = ClienteFalso(SimpleNamespace(text="Hola, mundo.", words=words, language="spanish"))
    t = OpenAITranscriber("k", "whisper-1", cliente)
    r = t.transcribir(audio, Opciones(prompt="x" * 2000, keywords=["a"], idioma="es",
                                      temperatura=0.2, con_palabras=True))
    pedido = cliente.pedidos[0]
    assert pedido["response_format"] == "verbose_json"
    assert pedido["timestamp_granularities"] == ["word", "segment"]
    assert pedido["language"] == "es"
    assert pedido["temperature"] == 0.2
    assert "keywords" not in pedido
    assert len(pedido["prompt"]) <= 800
    assert [p.texto for p in r.palabras] == ["Hola,", "mundo."]


def P(*ws):
    return [Palabra(w, n, n + 0.5) for n, w in enumerate(ws)]


def test_puntuar_simple():
    r = puntuar_palabras(P("hola", "qué", "tal"), "¡Hola! ¿Qué tal?")
    assert [p.texto for p in r] == ["¡Hola!", "¿Qué", "tal?"]


def test_puntuar_palabra_partida():
    r = puntuar_palabras(P("bien", "estar", "total"), "Bien-estar total.")
    assert [p.texto for p in r] == ["Bien-estar", "total."]
    assert r[0].inicio == 0 and r[0].fin == 1.5


def test_puntuar_desfasado_no_pierde_palabras():
    r = puntuar_palabras(P("uno", "dos", "tres"), "Uno, eh, dos, tres.")
    assert [p.texto for p in r][-1] == "tres."
    assert "eh," in " ".join(p.texto for p in r)


def test_puntuar_guion_suelto():
    r = puntuar_palabras(P("hola", "chau"), "Hola — chau.")
    assert [p.texto for p in r] == ["Hola —", "chau."]
