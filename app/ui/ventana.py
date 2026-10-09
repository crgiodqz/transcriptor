"""Ventana principal: barra lateral, pantallas, panel de registro y barra de estado."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication, QTextCharFormat, QColor, QTextCursor
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QMainWindow, QMessageBox,
                               QPlainTextEdit, QPushButton, QSplitter, QStackedWidget, QVBoxLayout, QWidget)

from ..core import credenciales
from ..core.ajustes import ENV_VIEJO
from ..core.rutas import buscar_herramienta
from .componentes import Toast, boton, en_segundo_plano, etiqueta
from .pantallas import PantallaAjustes, PantallaClientes, PantallaHistorial
from .pestanas import PestanaAudio, PestanaSubtitulos
from .servicios import Servicios
from .tema import C


class Ventana(QMainWindow):
    def __init__(self, primer_arranque: bool = True):
        super().__init__()
        self.setWindowTitle("Transcriptor")
        self.resize(1240, 820)
        self.setMinimumSize(980, 640)
        self.servicios = Servicios()

        raiz = QWidget()
        raiz.setObjectName("raiz")
        self.setCentralWidget(raiz)
        capa = QHBoxLayout(raiz)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(0)

        # --- barra lateral ---
        lateral = QWidget()
        lateral.setObjectName("lateral")
        lateral.setFixedWidth(210)
        lat = QVBoxLayout(lateral)
        lat.setContentsMargins(12, 22, 12, 16)
        lat.setSpacing(2)
        lat.addWidget(etiqueta("Transcriptor", "marca"))
        self.grupo = QButtonGroup(self)
        self.pila = QStackedWidget()

        self.audio = PestanaAudio(self)
        self.subtitulos = PestanaSubtitulos(self)
        self.clientes = PantallaClientes(self)
        self.historial = PantallaHistorial(self)
        self.ajustes = PantallaAjustes(self)

        def nav(texto, widget):
            b = QPushButton(texto)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            indice = self.pila.addWidget(widget)
            b.clicked.connect(lambda: self.ir_a(indice))
            self.grupo.addButton(b, indice)
            lat.addWidget(b)

        nav("Audio rápido", self.audio)
        nav("Subtítulos", self.subtitulos)
        lat.addWidget(etiqueta("ORGANIZAR", "seccion_lateral"))
        nav("Clientes", self.clientes)
        nav("Historial", self.historial)
        lat.addStretch()
        nav("Ajustes", self.ajustes)
        capa.addWidget(lateral)

        # --- contenido + registro ---
        derecha = QWidget()
        der = QVBoxLayout(derecha)
        der.setContentsMargins(0, 0, 0, 0)
        der.setSpacing(0)
        self.divisor = QSplitter(Qt.Vertical)
        self.divisor.addWidget(self.pila)
        self.registro = QFrame()
        self.registro.setObjectName("registro")
        reg = QVBoxLayout(self.registro)
        reg.setContentsMargins(16, 8, 16, 8)
        self.texto_registro = QPlainTextEdit()
        self.texto_registro.setObjectName("registro_texto")
        self.texto_registro.setReadOnly(True)
        self.texto_registro.setMaximumBlockCount(2000)
        reg.addWidget(self.texto_registro)
        self.divisor.addWidget(self.registro)
        self.divisor.setCollapsible(0, False)
        self.registro.setVisible(False)
        der.addWidget(self.divisor, 1)

        barra = QWidget()
        barra.setObjectName("barra_estado")
        b = QHBoxLayout(barra)
        b.setContentsMargins(16, 6, 12, 6)
        self.estado = etiqueta("Listo.", "estado")
        b.addWidget(self.estado, 1)
        self.btn_registro = boton("Ver registro", "plano", self.alternar_registro)
        b.addWidget(self.btn_registro)
        der.addWidget(barra)
        capa.addWidget(derecha, 1)

        self.toast = Toast(raiz)
        self.servicios.mensaje_log.connect(self._agregar_registro)
        self.audio.estado.connect(self.estado.setText)
        self.subtitulos.estado.connect(self.estado.setText)

        self.ir_a(0)
        QApplication.instance().applicationStateChanged.connect(self._al_activarse)
        if primer_arranque:
            QTimer.singleShot(300, self._primer_arranque)

    # --- navegación ---
    def ir_a(self, indice: int):
        self.pila.setCurrentIndex(indice)
        self.grupo.button(indice).setChecked(True)
        if indice in (0, 1):
            QTimer.singleShot(0, self._pantalla_actual().entrada.revisar_portapapeles)

    def ir_a_ajustes(self):
        self.ir_a(self.pila.indexOf(self.ajustes))

    def _pantalla_actual(self):
        return self.pila.currentWidget()

    def _al_activarse(self, estado):
        if estado == Qt.ApplicationActive and self.pila.currentIndex() in (0, 1):
            self._pantalla_actual().entrada.revisar_portapapeles()

    def historial_cambio(self):
        self.historial.cargar()

    # --- registro ---
    def alternar_registro(self):
        visible = not self.registro.isVisible()
        self.registro.setVisible(visible)
        self.btn_registro.setText("Ocultar registro" if visible else "Ver registro")
        if visible:
            self.divisor.setSizes([self.height() - 260, 200])

    def _agregar_registro(self, texto: str, nivel: str):
        from datetime import datetime
        formato = QTextCharFormat()
        formato.setForeground(QColor({"error": C["error"], "detalle": C["tenue"]}.get(nivel, C["texto"])))
        cursor = self.texto_registro.textCursor()
        cursor.movePosition(QTextCursor.End)
        prefijo = datetime.now().strftime("%H:%M:%S  ")
        cursor.insertText(prefijo + texto + "\n", formato)
        self.texto_registro.setTextCursor(cursor)
        self.texto_registro.ensureCursorVisible()
        if nivel == "error" and not self.registro.isVisible():
            self.btn_registro.setText("Ver registro •")

    # --- yt-dlp ---
    def actualizar_ytdlp(self):
        self.estado.setText("Actualizando yt-dlp…")
        self.ajustes.btn_ytdlp.setEnabled(False)

        def listo(r):
            ok, mensaje = r
            self.ajustes.btn_ytdlp.setEnabled(True)
            self.estado.setText(mensaje)
            self.toast.mostrar(mensaje, 4000)
            (self.servicios.info if ok else self.servicios.error)(mensaje)
            self.ajustes.mostrar_version_ytdlp()

        def fallo(mensaje, detalle):
            self.ajustes.btn_ytdlp.setEnabled(True)
            self.estado.setText("No se pudo actualizar yt-dlp.")
            self.servicios.error("No se pudo actualizar yt-dlp.", detalle)
        en_segundo_plano(self, self.servicios.actualizar_ytdlp, listo, fallo)

    # --- primer arranque ---
    def _primer_arranque(self):
        s = self.servicios
        faltan = [n for n in ("ffmpeg", "ffprobe") if not buscar_herramienta(n)]
        if faltan:
            QMessageBox.warning(self, "Falta ffmpeg",
                                "No encuentro ffmpeg, que hace falta para preparar el audio.\n\n"
                                "Si estás usando abrir_app.bat, cerrá la app y abrila de nuevo: "
                                "el .bat lo descarga solo.")
        if s.api_key():
            return
        key_vieja = credenciales.leer_env(ENV_VIEJO) if not s.ajustes["env_importado"] else None
        if key_vieja:
            r = QMessageBox.question(
                self, "Importar API key",
                f"Encontré la API key de la app anterior en:\n{ENV_VIEJO}\n\n"
                "¿La importo? Se va a guardar en el almacén de credenciales de Windows.")
            s.ajustes["env_importado"] = True
            if r == QMessageBox.Yes:
                credenciales.guardar_api_key(key_vieja)
                s.info("API key importada desde el .env de la app anterior.")
                self.toast.mostrar("API key importada")
                return
        self.ir_a_ajustes()
        self.toast.mostrar("Para empezar, pegá tu API key de OpenAI", 4000)

    def closeEvent(self, e):
        trabajando = self.audio.trabajando() or self.subtitulos.trabajando()
        if trabajando and QMessageBox.question(self, "Salir", "Hay una transcripción en curso. ¿Salir igual?") \
                != QMessageBox.Yes:
            e.ignore()
            return
        for p in (self.audio, self.subtitulos):
            if p.trabajador:
                p.trabajador.cancelar.set()
        e.accept()
