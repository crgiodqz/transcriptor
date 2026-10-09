"""Deja todo listo para usar o empaquetar la app (lo llaman los .bat).

- Instala/actualiza las librerías de Python solo si cambió la lista.
- Descarga ffmpeg, ffprobe y yt-dlp (.exe) a la carpeta bin/ si faltan.
"""
import hashlib
import io
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
BIN = RAIZ / "bin"
FFMPEG_ZIP = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
YTDLP_EXE = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe"


def paso(texto):
    print(f"  > {texto}", flush=True)


def instalar_librerias(archivo: str):
    req = RAIZ / archivo
    marca = Path(sys.prefix) / f".{archivo}.hash"
    contenido = req.read_bytes()
    if archivo != "requirements.txt":
        contenido += (RAIZ / "requirements.txt").read_bytes()
    huella = hashlib.sha256(contenido).hexdigest()
    if marca.exists() and marca.read_text() == huella:
        return
    paso("Instalando librerías (solo la primera vez o cuando cambian). Son unos 300 MB: "
         "puede tardar varios minutos según tu internet…")
    # Sin -q para que se vea el avance; --no-cache-dir evita los avisos de caché dañada de pip.
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                           "--no-cache-dir", "--progress-bar", "on", "-r", str(req)])
    marca.write_text(huella)


def descargar(url: str, descripcion: str) -> bytes:
    paso(f"Descargando {descripcion}…")
    with urllib.request.urlopen(url, timeout=120) as r:
        total = int(r.headers.get("Content-Length") or 0)
        datos = io.BytesIO()
        while bloque := r.read(1 << 20):
            datos.write(bloque)
            if total:
                print(f"\r    {datos.tell() * 100 // total}%", end="", flush=True)
        print()
        return datos.getvalue()


def binarios():
    if sys.platform != "win32":
        return  # en Linux/Mac se usan los del sistema
    BIN.mkdir(exist_ok=True)
    if not (BIN / "ffmpeg.exe").exists() or not (BIN / "ffprobe.exe").exists():
        with zipfile.ZipFile(io.BytesIO(descargar(FFMPEG_ZIP, "ffmpeg (unos 100 MB)"))) as z:
            for nombre in z.namelist():
                if nombre.endswith(("/bin/ffmpeg.exe", "/bin/ffprobe.exe")):
                    (BIN / Path(nombre).name).write_bytes(z.read(nombre))
    if not (BIN / "yt-dlp.exe").exists():
        (BIN / "yt-dlp.exe").write_bytes(descargar(YTDLP_EXE, "yt-dlp"))


def main():
    if sys.version_info < (3, 10):
        print("Hace falta Python 3.10 o más nuevo. Bajalo de python.org (marcá 'Add Python to PATH').")
        sys.exit(1)
    try:
        instalar_librerias(sys.argv[1] if len(sys.argv) > 1 else "requirements.txt")
        binarios()
    except Exception as e:  # noqa: BLE001
        print(f"\nNo se pudo preparar la app: {e}\nRevisá tu conexión a internet y probá de nuevo.")
        sys.exit(1)


if __name__ == "__main__":
    main()
