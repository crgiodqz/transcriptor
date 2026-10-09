import sys
import textwrap

import pytest

from descargador import Descargador, ErrorDescarga, extraer_urls, traducir_error


@pytest.mark.parametrize("error, esperado", [
    ("ERROR: [youtube] abc: Private video. Sign in if you've been granted access", "privado"),
    ("ERROR: [Instagram] xyz: Requested content is not available, rate-limit reached or login required. "
     "Use --cookies", "Instagram pide iniciar sesión"),
    ("ERROR: Unsupported URL: https://example.com/hola", "no es válido"),
    ("ERROR: [youtube] abc: Video unavailable", "no existe"),
    ("ERROR: [youtube] abc: Sign in to confirm you're not a bot", "robot"),
    ("ERROR: [youtube] abc: nsig extraction failed: Some formats may be missing", "actualizarse"),
    ("ERROR: Unable to download webpage: <urlopen error [Errno 11001] getaddrinfo failed>", "conexión"),
    ("ERROR: [youtube] x: Unable to download API page: ('Unable to connect to proxy', OSError('Tunnel "
     "connection failed: 403 Forbidden')); please report this issue on https://github.com/yt-dlp", "conexión"),
    ("ERROR: could not find firefox cookies database in C:\\...", "cookies"),
])
def test_errores_en_lenguaje_claro(error, esperado):
    assert esperado in traducir_error(error).mensaje


def test_error_desconocido_sugiere_actualizar():
    e = traducir_error("ERROR: algo rarísimo")
    assert e.sugerir_actualizar and e.detalle


def test_extraer_varias_urls():
    texto = "https://youtu.be/abc\n\n  https://www.instagram.com/reel/xyz/ \nhttps://youtu.be/abc\nhola"
    assert extraer_urls(texto) == ["https://youtu.be/abc", "https://www.instagram.com/reel/xyz/"]


# yt-dlp falso: pide sesión si no se le pasan cookies, y "descarga" un archivo.
FALSO = textwrap.dedent('''
    import json, sys, pathlib
    args = sys.argv[1:]
    if "--cookies-from-browser" not in args:
        print("ERROR: [Instagram] x: login required. Use --cookies", file=sys.stderr); sys.exit(1)
    if "-J" in args:
        print(json.dumps({"title": "Mi reel", "uploader": "cuenta", "duration": 75,
                          "extractor_key": "Instagram", "webpage_url": args[-1]}))
    else:
        salida = args[args.index("-o") + 1].replace("%(ext)s", "m4a")
        print("PROGRESO  50.0%"); print("PROGRESO 100.0%")
        pathlib.Path(salida).write_bytes(b"audio")
''')


@pytest.fixture
def ytdlp_falso(tmp_path):
    script = tmp_path / "ytdlp_falso.py"
    script.write_text(FALSO, encoding="utf-8")
    return [sys.executable, str(script)]


def test_reintenta_con_cookies_de_firefox(ytdlp_falso):
    log = []
    d = Descargador(ytdlp_falso, navegador_cookies="firefox", registrar=log.append)
    info = d.info("https://www.instagram.com/reel/xyz/")
    assert (info.titulo, info.canal, info.duracion_texto) == ("Mi reel", "cuenta", "1:15")
    assert info.usa_cookies
    assert any("reintento con cookies" in l for l in log)


def test_sin_navegador_muestra_el_error(ytdlp_falso):
    d = Descargador(ytdlp_falso, navegador_cookies="ninguno")
    with pytest.raises(ErrorDescarga) as e:
        d.info("https://www.instagram.com/reel/xyz/")
    assert "Instagram" in e.value.mensaje


def test_descarga_con_progreso(ytdlp_falso, tmp_path):
    progreso = []
    d = Descargador(ytdlp_falso, navegador_cookies="firefox")
    ruta = d.descargar_audio("https://x.com/v", tmp_path / "dl", progreso.append, usa_cookies=True)
    assert ruta.name == "descarga.m4a"
    assert progreso == [0.5, 1.0]


def test_link_invalido():
    with pytest.raises(ErrorDescarga):
        Descargador(["no-importa"]).info("esto no es un link")
