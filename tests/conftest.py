import os
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))


@pytest.fixture(autouse=True)
def datos_aislados(tmp_path, monkeypatch):
    """Cada prueba usa su propia carpeta de datos (no toca tus ajustes reales)."""
    monkeypatch.setenv("TRANSCRIPTOR_HOME", str(tmp_path / "datos"))


def generar_audio(ruta: Path, tramos: list[tuple[str, float]]) -> Path:
    """Arma un audio de prueba: ("tono", 2.0) = 2 s de sonido, ("silencio", 1.0) = 1 s de silencio."""
    from app.core.rutas import buscar_herramienta

    ffmpeg = buscar_herramienta("ffmpeg")
    entradas, filtros = [], []
    for n, (tipo, seg) in enumerate(tramos):
        fuente = f"sine=frequency=440:duration={seg}" if tipo == "tono" else f"anullsrc=r=16000:cl=mono:d={seg}"
        entradas += ["-f", "lavfi", "-i", fuente]
        filtros.append(f"[{n}:a]aresample=16000,aformat=channel_layouts=mono[a{n}]")
    concat = ";".join(filtros) + ";" + "".join(f"[a{n}]" for n in range(len(tramos))) + \
        f"concat=n={len(tramos)}:v=0:a=1[out]"
    subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", *entradas,
                    "-filter_complex", concat, "-map", "[out]", str(ruta)], check=True)
    return ruta


@pytest.fixture
def audio_de_prueba():
    return generar_audio


def hay_ffmpeg() -> bool:
    from app.core.rutas import buscar_herramienta
    return bool(buscar_herramienta("ffmpeg") and buscar_herramienta("ffprobe"))


requiere_ffmpeg = pytest.mark.skipif(not hay_ffmpeg(), reason="ffmpeg no está instalado")
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
