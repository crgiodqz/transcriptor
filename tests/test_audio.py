from app.core import audio
from tests.conftest import requiere_ffmpeg

SALIDA_FFMPEG = """
[silencedetect @ 0x1] silence_start: 2.01
[silencedetect @ 0x1] silence_end: 3.5 | silence_duration: 1.49
[silencedetect @ 0x1] silence_start: -0.002
[silencedetect @ 0x1] silence_end: 0.4 | silence_duration: 0.4
"""


def test_parsear_silencios():
    assert audio.parsear_silencios(SALIDA_FFMPEG) == [(2.01, 3.5), (0.0, 0.4)]


def test_sin_cortes_si_es_corto():
    assert audio.planear_cortes(100, [(50, 51)], maximo=1200) == []


def test_corta_en_el_silencio_mas_largo():
    silencios = [(700, 700.5), (900, 902), (1150, 1150.4)]
    assert audio.planear_cortes(2000, silencios, maximo=1200) == [901.0]


def test_cada_parte_respeta_el_maximo():
    silencios = [(t, t + 0.5) for t in range(10, 5000, 37)]
    cortes = audio.planear_cortes(5000, silencios, maximo=1200)
    bordes = [0, *cortes, 5000]
    assert all(0 < b - a <= 1200 for a, b in zip(bordes, bordes[1:]))
    # Todos los cortes caen dentro de un silencio.
    assert all(any(i <= c <= f for i, f in silencios) for c in cortes)


def test_sin_silencios_corta_en_el_maximo():
    assert audio.planear_cortes(2500, [], maximo=1200) == [1200, 2400]


@requiere_ffmpeg
def test_prepara_mono_y_corta_en_silencios(tmp_path, audio_de_prueba):
    origen = audio_de_prueba(tmp_path / "nota.wav", [
        ("tono", 8), ("silencio", 1.5), ("tono", 8), ("silencio", 1.5), ("tono", 8)])
    partes = audio.preparar_y_cortar(origen, tmp_path, maximo=12)
    assert len(partes) == 3
    # Los cortes caen en los silencios (8-9.5 s y 17.5-19 s).
    assert 8 <= partes[0].fin <= 9.5
    assert 17.5 <= partes[1].fin <= 19
    assert abs(partes[-1].fin - 27) < 0.2
    # Las partes juntas duran lo mismo que el original.
    total = sum(audio.duracion(p.ruta) for p in partes)
    assert abs(total - 27) < 0.3


@requiere_ffmpeg
def test_extrae_audio_de_formatos_whatsapp(tmp_path, audio_de_prueba):
    wav = audio_de_prueba(tmp_path / "a.wav", [("tono", 2)])
    opus = tmp_path / "PTT-20260101-WA0001.opus"
    import subprocess
    from app.core.rutas import buscar_herramienta
    subprocess.run([buscar_herramienta("ffmpeg"), "-y", "-loglevel", "error", "-i", str(wav),
                    "-c:a", "libopus", str(opus)], check=True)
    carpeta = tmp_path / "trabajo"
    carpeta.mkdir()
    partes = audio.preparar_y_cortar(opus, carpeta)
    assert len(partes) == 1 and partes[0].ruta.suffix == ".mp3"


@requiere_ffmpeg
def test_archivo_roto_da_error_claro(tmp_path):
    roto = tmp_path / "roto.m4a"
    roto.write_bytes(b"esto no es audio")
    import pytest
    from app.core.errores import ErrorAmigable
    with pytest.raises(ErrorAmigable) as e:
        audio.preparar_y_cortar(roto, tmp_path)
    assert "roto.m4a" in e.value.mensaje
