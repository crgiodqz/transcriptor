import json
import threading
from datetime import date
from pathlib import Path

import pytest

from app.core.errores import Cancelado
from app.core.proceso import (Contexto, Fuente, a_json_palabras, base_salida, estirar_palabras_cortas,
                              guardar_subtitulos, ruta_libre, transcribir_fuente, unir_audios)
from app.core.subtitulos import Formato
from app.core.transcriptor import Opciones, Palabra, Resultado, Transcriber
from tests.conftest import requiere_ffmpeg


class TranscriberFalso(Transcriber):
    """Devuelve una palabra por parte, en el segundo 1 de cada parte."""
    nombre = "falso"
    da_timestamps = True

    def __init__(self):
        self.llamadas = 0

    def transcribir(self, audio, opciones):
        self.llamadas += 1
        n = self.llamadas
        return Resultado(f"parte{n}", [Palabra(f"parte{n}", 1.0, 1.5)])


@requiere_ffmpeg
def test_partes_se_unen_con_tiempos_corridos(tmp_path, audio_de_prueba, monkeypatch):
    from app.core import audio
    monkeypatch.setattr(audio, "DURACION_MAX_PARTE", 12)
    origen = audio_de_prueba(tmp_path / "v.wav", [("tono", 8), ("silencio", 1.5), ("tono", 8)])
    ctx = Contexto(TranscriberFalso(), Opciones(con_palabras=True))
    avisos = []
    r = transcribir_fuente(Fuente(str(origen)), ctx, lambda f, t: avisos.append(f))
    assert r.texto == "parte1 parte2"
    assert r.palabras[0].inicio == 1.0
    assert 9.0 <= r.palabras[1].inicio <= 10.5  # 1 s después del corte en el silencio
    assert avisos[-1] == 1.0 and avisos == sorted(avisos)


@requiere_ffmpeg
def test_cancelar(tmp_path, audio_de_prueba):
    origen = audio_de_prueba(tmp_path / "v.wav", [("tono", 2)])
    ctx = Contexto(TranscriberFalso(), Opciones(), cancelar=threading.Event())
    ctx.cancelar.set()
    with pytest.raises(Cancelado):
        transcribir_fuente(Fuente(str(origen)), ctx, lambda f, t: None)


def test_unir_audios():
    assert unir_audios(["solo"]) == "solo"
    assert unir_audios(["a", "b"]) == "Audio 1\na\n\nAudio 2\nb"


def test_destino_de_subtitulos(tmp_path):
    local = Fuente(str(tmp_path / "Mi video final.mp4"))
    assert base_salida(local, "ale", "C:/x") == tmp_path / "Mi video final"
    url = Fuente("https://youtu.be/a", es_url=True, titulo="¿Cómo vender? | Tips #1")
    assert base_salida(url, "ale remax", str(tmp_path), date(2026, 10, 4)) == \
        tmp_path / "ale_remax_2026-10-04_¿Cómo_vender_Tips_1"


def test_no_pisa_archivos(tmp_path):
    (tmp_path / "v.srt").write_text("viejo")
    assert ruta_libre(tmp_path / "v", ".srt").name == "v (2).srt"


def _resultado_corto():
    return Resultado("Hola mundo.", [Palabra("Hola", 0, 0.4), Palabra("mundo.", 0.5, 1.0)])


def test_json_de_palabras_apagado_por_defecto(tmp_path):
    escritos, _ = guardar_subtitulos(_resultado_corto(), Formato(), tmp_path / "v", srt=True, txt=False)
    assert [p.name for p in escritos] == ["v.srt"]
    assert not list(tmp_path.glob("*.json"))


def test_json_de_palabras_formato(tmp_path):
    escritos, _ = guardar_subtitulos(_resultado_corto(), Formato(), tmp_path / "v", srt=True, txt=False,
                                     palabras_json=True)
    assert [p.name for p in escritos] == ["v.srt", "v.words.json"]
    texto = (tmp_path / "v.words.json").read_text(encoding="utf-8")
    assert json.loads(texto) == [{"id": "w0", "text": "Hola", "start": 0, "end": 0.4},
                                 {"id": "w1", "text": "mundo.", "start": 0.5, "end": 1.0}]
    assert len(texto.splitlines()) == 4  # "[", una línea por palabra, "]"


def test_json_sin_palabras_es_lista_vacia():
    assert json.loads(a_json_palabras([])) == []


def test_estirar_usa_el_silencio_de_al_lado():
    ps = estirar_palabras_cortas([Palabra("baños,", 15.06, 15.06), Palabra("en", 15.58, 15.76)])
    assert (ps[0].inicio, round(ps[0].fin, 3)) == (15.06, 15.16)
    assert (ps[1].inicio, ps[1].fin) == (15.58, 15.76)


def test_estirar_le_saca_tiempo_a_la_vecina_sin_superponer():
    # Caso real de Whisper: "sido" dura 0 s, pegada a "han" y a "estos".
    entrada = [Palabra("han", 5.56, 5.8), Palabra("sido", 5.8, 5.8), Palabra("estos", 5.8, 6.14)]
    ps = estirar_palabras_cortas(entrada)
    assert [p.texto for p in ps] == ["han", "sido", "estos"]
    assert all(p.fin - p.inicio >= 0.1 - 1e-9 for p in ps)
    assert all(a.fin <= b.inicio + 1e-9 for a, b in zip(ps, ps[1:]))
    assert ps[0].inicio == 5.56 and ps[2].fin == 6.14  # el tramo total no cambia
    assert entrada[1].fin == 5.8                        # no modifica la lista original


def test_estirar_varias_seguidas_en_cero():
    ps = estirar_palabras_cortas([Palabra("a", 1.0, 2.0), Palabra("b", 2.0, 2.0), Palabra("c", 2.0, 2.0),
                                  Palabra("d", 2.0, 3.0)])
    assert all(p.fin - p.inicio >= 0.1 - 1e-9 for p in ps)
    assert all(a.fin <= b.inicio + 1e-9 for a, b in zip(ps, ps[1:]))


def test_json_estira_pero_el_srt_no_cambia(tmp_path):
    r = Resultado("han sido estos", [Palabra("han", 5.56, 5.8), Palabra("sido", 5.8, 5.8),
                                     Palabra("estos", 5.8, 6.14)])
    _, sin = guardar_subtitulos(r, Formato(), tmp_path / "a", srt=True, txt=False)
    _, con = guardar_subtitulos(r, Formato(), tmp_path / "b", srt=True, txt=False, palabras_json=True)
    assert sin == con
    sido = json.loads((tmp_path / "b.words.json").read_text(encoding="utf-8"))[1]
    assert sido["end"] - sido["start"] >= 0.1 - 1e-9


def test_json_no_cambia_el_srt(tmp_path):
    _, sin = guardar_subtitulos(_resultado_corto(), Formato(), tmp_path / "a", srt=True, txt=False)
    _, con = guardar_subtitulos(_resultado_corto(), Formato(), tmp_path / "b", srt=True, txt=False,
                                palabras_json=True)
    assert sin == con
    assert (tmp_path / "a.srt").read_bytes() == (tmp_path / "b.srt").read_bytes()


def test_json_lleva_el_mismo_nombre_que_el_srt(tmp_path):
    (tmp_path / "v.srt").write_text("viejo")
    escritos, _ = guardar_subtitulos(_resultado_corto(), Formato(), tmp_path / "v", srt=True, txt=False,
                                     palabras_json=True)
    assert [p.name for p in escritos] == ["v (2).srt", "v (2).words.json"]


def test_json_de_palabras_con_url_va_a_la_carpeta_de_salida(tmp_path):
    url = Fuente("https://youtu.be/a", es_url=True, titulo="Mi video")
    base = base_salida(url, "ale", str(tmp_path / "salida"), date(2026, 10, 4))
    escritos, _ = guardar_subtitulos(_resultado_corto(), Formato(), base, srt=True, txt=False, palabras_json=True)
    assert [p.name for p in escritos] == ["ale_2026-10-04_Mi_video.srt", "ale_2026-10-04_Mi_video.words.json"]
    assert all(p.parent == tmp_path / "salida" for p in escritos)


def test_json_sin_srt_y_con_acentos(tmp_path):
    r = Resultado("¿Cómo estás?", [Palabra("¿Cómo", 0, 0.3), Palabra("estás?", 0.3, 0.7)])
    escritos, _ = guardar_subtitulos(r, Formato(), tmp_path / "v", srt=False, txt=True, palabras_json=True)
    assert [p.name for p in escritos] == ["v.txt", "v.words.json"]
    assert "¿Cómo" in (tmp_path / "v.words.json").read_text(encoding="utf-8")


@requiere_ffmpeg
def test_json_de_palabras_con_partes_no_reinicia_tiempos(tmp_path, audio_de_prueba, monkeypatch):
    from app.core import audio
    monkeypatch.setattr(audio, "DURACION_MAX_PARTE", 12)
    origen = audio_de_prueba(tmp_path / "v.wav", [("tono", 8), ("silencio", 1.5), ("tono", 8)])
    ctx = Contexto(TranscriberFalso(), Opciones(con_palabras=True))
    r = transcribir_fuente(Fuente(str(origen)), ctx, lambda f, t: None)
    guardar_subtitulos(r, Formato(), tmp_path / "salida", srt=True, txt=False, palabras_json=True)
    datos = json.loads((tmp_path / "salida.words.json").read_text(encoding="utf-8"))
    assert [d["text"] for d in datos] == ["parte1", "parte2"]
    assert datos[0]["start"] == 1.0
    assert datos[1]["start"] > 9.0 and datos[1]["start"] > datos[0]["end"]  # la 2.ª parte no vuelve a 1 s


def test_ajuste_nuevo_apagado_por_defecto():
    from app.core.ajustes import Ajustes
    assert Ajustes()["exportar_palabras_json"] is False


def test_guardar_srt_y_txt(tmp_path):
    r = Resultado("Hola mundo.", [Palabra("Hola", 0, 0.4), Palabra("mundo.", 0.5, 1.0)])
    escritos, srt = guardar_subtitulos(r, Formato(), tmp_path / "v", srt=True, txt=True)
    assert [p.name for p in escritos] == ["v.srt", "v.txt"]
    assert "Hola mundo." in srt
    assert (tmp_path / "v.txt").read_text(encoding="utf-8").strip() == "Hola mundo."
