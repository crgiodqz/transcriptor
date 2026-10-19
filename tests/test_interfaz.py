"""Prueba de punta a punta de la interfaz, con un transcriptor falso (no gasta crédito de OpenAI)."""
import os

import pytest

pytest.importorskip("PySide6.QtWidgets")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop, QTimer  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.core.transcriptor import Palabra, Resultado, Transcriber  # noqa: E402
from tests.conftest import requiere_ffmpeg  # noqa: E402


class Falso(Transcriber):
    nombre = "falso"
    da_timestamps = True
    max_prompt = 800

    def __init__(self):
        self.opciones = []

    def transcribir(self, audio, opciones):
        self.opciones.append(opciones)
        n = len(self.opciones)
        return Resultado(f"Texto número {n}.", [Palabra("Texto", 0.1, 0.4), Palabra("número", 0.5, 0.9),
                                                 Palabra(f"{n}.", 1.0, 1.3)])


# Una sola QApplication para toda la corrida, guardada a nivel de módulo: si Python
# la descarta antes que las ventanas, el proceso se cae al salir.
APP = QApplication.instance() or QApplication([])


@pytest.fixture
def ventana(monkeypatch):
    app = APP
    from app.ui.ventana import Ventana
    v = Ventana(primer_arranque=False)
    falso = Falso()
    monkeypatch.setattr(v.servicios, "api_key", lambda: "sk-test")
    monkeypatch.setattr(v.servicios, "transcriber", lambda modelo: falso)
    v.falso = falso
    yield v
    # Cerrar y destruir la ventana ahora, mientras Qt sigue vivo (si no, Python se cae al salir).
    v.close()
    v.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


def esperar(condicion, segundos=30):
    loop = QEventLoop()
    timer = QTimer()
    timer.timeout.connect(lambda: loop.quit() if condicion() else None)
    timer.start(50)
    QTimer.singleShot(int(segundos * 1000), loop.quit)
    loop.exec()
    timer.stop()
    assert condicion(), "se agotó el tiempo de espera"


@requiere_ffmpeg
def test_audio_rapido_une_y_copia(ventana, tmp_path, audio_de_prueba):
    a = audio_de_prueba(tmp_path / "PTT-1.wav", [("tono", 1)])
    b = audio_de_prueba(tmp_path / "PTT-2.wav", [("tono", 1)])
    # Cliente con glosario
    from app.core.clientes import Clientes, Perfil
    ventana.servicios.ajustes["carpeta_clientes"] = str(tmp_path / "clientes")
    Clientes(tmp_path / "clientes").guardar(Perfil("ale", "Inmobiliaria.", ["RE/MAX"], "es"))
    ventana.servicios.clientes_cambiaron.emit()
    p = ventana.audio
    p.combo_cliente.setCurrentText("ale")
    p.entrada.agregar_archivos([str(a), str(b), str(tmp_path / "notas.docx")])
    assert p.entrada.cola.count() == 2  # el .docx queda afuera
    p.entrada.cola.setCurrentRow(1)
    p.entrada.cola.mover(-1)  # el 2 pasa a ser el primero
    p.iniciar()
    esperar(lambda: not p.trabajando())
    texto = p.texto.toPlainText()
    assert texto.startswith("Audio 1\nTexto número 1.") and "Audio 2\nTexto número 2." in texto
    assert QGuiApplication.clipboard().text() == texto
    assert ventana.falso.opciones[0].keywords == ["RE/MAX"]
    assert ventana.falso.opciones[0].idioma == "es"
    assert ventana.servicios.historial.listar()[0].origen == ["PTT-2.wav", "PTT-1.wav"]
    p.copiar_con_encabezado()
    assert QGuiApplication.clipboard().text().startswith("Mi cliente mandó")


@requiere_ffmpeg
def test_subtitulos_guarda_al_lado_del_video(ventana, tmp_path, audio_de_prueba):
    video = audio_de_prueba(tmp_path / "Mi video.wav", [("tono", 2)])
    p = ventana.subtitulos
    p.chk_txt.setChecked(True)
    p.entrada.agregar_archivos([str(video)])
    p.iniciar()
    esperar(lambda: not p.trabajando())
    srt = (tmp_path / "Mi video.srt").read_text(encoding="utf-8")
    assert srt.startswith("1\n00:00:00,100 --> ") and "Texto número 1." in srt
    assert (tmp_path / "Mi video.txt").exists()
    assert "Texto número 1." in p.vista.toPlainText()


@requiere_ffmpeg
def test_subtitulos_json_de_palabras_desde_la_pestana(ventana, tmp_path, audio_de_prueba):
    import json
    video = audio_de_prueba(tmp_path / "Con json.wav", [("tono", 2)])
    p = ventana.subtitulos
    assert not p.chk_palabras.isChecked()                 # apagado por defecto
    p.chk_palabras.setChecked(True)                       # lo enciende el usuario
    assert ventana.servicios.ajustes["exportar_palabras_json"] is True
    p.entrada.agregar_archivos([str(video)])
    p.iniciar()
    esperar(lambda: not p.trabajando())
    datos = json.loads((tmp_path / "Con json.words.json").read_text(encoding="utf-8"))
    assert [d["text"] for d in datos] == ["Texto", "número", "1."]
    assert datos[0] == {"id": "w0", "text": "Texto", "start": 0.1, "end": 0.4}


@requiere_ffmpeg
def test_subtitulos_solo_json(ventana, tmp_path, audio_de_prueba):
    video = audio_de_prueba(tmp_path / "Solo json.wav", [("tono", 2)])
    p = ventana.subtitulos
    p.entrada.agregar_archivos([str(video)])
    p.chk_srt.setChecked(False)
    p.chk_txt.setChecked(False)
    assert not p.btn_iniciar.isEnabled()                  # sin nada elegido no arranca
    p.chk_palabras.setChecked(True)
    assert p.btn_iniciar.isEnabled()
    p.iniciar()
    esperar(lambda: not p.trabajando())
    assert (tmp_path / "Solo json.words.json").exists()
    assert not (tmp_path / "Solo json.srt").exists()


@requiere_ffmpeg
def test_subtitulos_sin_json_si_la_opcion_esta_apagada(ventana, tmp_path, audio_de_prueba):
    video = audio_de_prueba(tmp_path / "Sin json.wav", [("tono", 2)])
    p = ventana.subtitulos
    p.entrada.agregar_archivos([str(video)])
    p.iniciar()
    esperar(lambda: not p.trabajando())
    assert (tmp_path / "Sin json.srt").exists()
    assert not list(tmp_path.glob("*.json"))


@requiere_ffmpeg
def test_error_se_muestra_claro(ventana, tmp_path):
    roto = tmp_path / "roto.mp3"
    roto.write_bytes(b"nada")
    p = ventana.audio
    p.entrada.agregar_archivos([str(roto)])
    p.iniciar()
    esperar(lambda: not p.trabajando())
    from app.ui.componentes import ROL_DETALLE, ROL_ESTADO
    it = p.entrada.cola.item(0)
    assert it.data(ROL_ESTADO) == "error"
    assert "roto.mp3" in it.data(ROL_DETALLE)
    assert "error" in ventana.estado.text().lower()


def test_sin_api_key_avisa(ventana, monkeypatch, tmp_path):
    monkeypatch.setattr(ventana.servicios, "api_key", lambda: None)
    p = ventana.audio
    (tmp_path / "a.mp3").write_bytes(b"x")
    p.entrada.agregar_archivos([str(tmp_path / "a.mp3")])
    p.iniciar()
    assert p.aviso.isVisible() or not p.aviso.isHidden()
    assert "API key" in p.aviso.texto.text()
