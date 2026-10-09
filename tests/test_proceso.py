import threading
from datetime import date
from pathlib import Path

import pytest

from app.core.errores import Cancelado
from app.core.proceso import (Contexto, Fuente, base_salida, guardar_subtitulos, ruta_libre,
                              transcribir_fuente, unir_audios)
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


def test_guardar_srt_y_txt(tmp_path):
    r = Resultado("Hola mundo.", [Palabra("Hola", 0, 0.4), Palabra("mundo.", 0.5, 1.0)])
    escritos, srt = guardar_subtitulos(r, Formato(), tmp_path / "v", srt=True, txt=True)
    assert [p.name for p in escritos] == ["v.srt", "v.txt"]
    assert "Hola mundo." in srt
    assert (tmp_path / "v.txt").read_text(encoding="utf-8").strip() == "Hola mundo."
