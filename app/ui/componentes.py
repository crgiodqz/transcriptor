"""Piezas de interfaz reutilizables."""
import threading
import traceback
import uuid
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QEasingCurve, QObject, QPropertyAnimation, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QFrame, QGraphicsOpacityEffect, QHBoxLayout,
                               QLabel, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton,
                               QStyledItemDelegate, QStyle, QToolButton, QVBoxLayout, QWidget)

from descargador import extraer_urls

from ..core.audio import EXTENSIONES
from ..core.errores import Cancelado, ErrorAmigable
from ..core.proceso import Fuente
from .tema import C


# --- Trabajo en segundo plano --------------------------------------------------------------

class Trabajador(QObject):
    """Procesa una lista de elementos uno por uno en otro hilo, avisando el progreso.

    Las señales públicas siempre se emiten en el hilo de la ventana, así cualquier
    función conectada puede tocar la interfaz sin riesgo.
    """
    progreso = Signal(str, float, str)          # id, fracción, texto
    listo = Signal(str, object)                 # id, resultado
    fallo = Signal(str, str, str, bool)         # id, mensaje, detalle, sugerir_actualizar
    terminado = Signal(bool)                    # True si se canceló

    _progreso = Signal(str, float, str)
    _listo = Signal(str, object)
    _fallo = Signal(str, str, str, bool)
    _terminado = Signal(bool)

    def __init__(self, elementos: list[tuple[str, object]],
                 funcion: Callable[[object, Callable[[float, str], None], threading.Event], object]):
        super().__init__()
        self.elementos = elementos
        self.funcion = funcion
        self.cancelar = threading.Event()
        self.activo = False
        self._hilo = threading.Thread(target=self._correr, daemon=True)
        self._progreso.connect(self.progreso, Qt.QueuedConnection)
        self._listo.connect(self.listo, Qt.QueuedConnection)
        self._fallo.connect(self.fallo, Qt.QueuedConnection)
        self._terminado.connect(self._fin, Qt.QueuedConnection)

    def iniciar(self):
        self.activo = True
        self._hilo.start()

    def esperar(self, segundos: float = 3):
        self._hilo.join(segundos)

    def _fin(self, cancelado: bool):
        self.activo = False
        self.terminado.emit(cancelado)

    def _correr(self):
        cancelado = False
        for id_, elemento in self.elementos:
            if self.cancelar.is_set():
                cancelado = True
                break
            try:
                resultado = self.funcion(elemento, lambda f, t, i=id_: self._progreso.emit(i, f, t), self.cancelar)
                self._listo.emit(id_, resultado)
            except Cancelado:
                cancelado = True
                break
            except ErrorAmigable as e:
                self._fallo.emit(id_, e.mensaje, e.detalle, e.sugerir_actualizar)
            except Exception as e:  # error inesperado: mensaje general + detalle completo al log
                self._fallo.emit(id_, "Ocurrió un error inesperado.",
                                 f"{type(e).__name__}: {e}\n{traceback.format_exc()}", False)
        self._terminado.emit(cancelado or self.cancelar.is_set())


def en_segundo_plano(padre: QObject, funcion: Callable[[], object], al_terminar: Callable[[object], None],
                     al_fallar: Callable[[str, str], None] | None = None) -> Trabajador:
    """Atajo para una sola tarea (validar la API key, actualizar yt-dlp…)."""
    t = Trabajador([("unico", None)], lambda _e, _a, _c: funcion())
    t.listo.connect(lambda _i, r: al_terminar(r))
    if al_fallar:
        t.fallo.connect(lambda _i, m, d, _s: al_fallar(m, d))
    # Guardar una referencia mientras corre, para que Python no la descarte.
    padre._tareas = [x for x in getattr(padre, "_tareas", []) if x.activo] + [t]
    t.iniciar()
    return t


# --- Piezas visuales ---------------------------------------------------------------------

def etiqueta(texto: str, nombre: str = "etiqueta", ajustar: bool = False) -> QLabel:
    l = QLabel(texto)
    l.setObjectName(nombre)
    l.setWordWrap(ajustar)
    return l


def boton(texto: str, nombre: str | None = None, al_click: Callable | None = None, ayuda: str = "") -> QPushButton:
    b = QPushButton(texto)
    if nombre:
        b.setObjectName(nombre)
    if al_click:
        b.clicked.connect(al_click)
    if ayuda:
        b.setToolTip(ayuda)
    b.setCursor(Qt.PointingHandCursor)
    return b


class Tarjeta(QFrame):
    def __init__(self, titulo: str = "", ayuda: str = ""):
        super().__init__()
        self.setObjectName("tarjeta")
        self.capa = QVBoxLayout(self)
        self.capa.setContentsMargins(20, 18, 20, 20)
        self.capa.setSpacing(10)
        if titulo:
            self.capa.addWidget(etiqueta(titulo, "seccion"))
        if ayuda:
            self.capa.addWidget(etiqueta(ayuda, "ayuda", True))


class Plegable(QWidget):
    """Sección que arranca cerrada y se abre con un clic."""

    def __init__(self, titulo: str, contenido: QWidget, abierto: bool = False):
        super().__init__()
        capa = QVBoxLayout(self)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(6)
        self.boton = QToolButton()
        self.boton.setObjectName("plegable")
        self.boton.setText(titulo)
        self.boton.setCheckable(True)
        self.boton.setChecked(abierto)
        self.boton.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.boton.setArrowType(Qt.DownArrow if abierto else Qt.RightArrow)
        self.boton.setCursor(Qt.PointingHandCursor)
        self.boton.toggled.connect(self._cambiar)
        self.contenido = contenido
        contenido.setVisible(abierto)
        capa.addWidget(self.boton)
        capa.addWidget(contenido)

    def _cambiar(self, abierto: bool):
        self.boton.setArrowType(Qt.DownArrow if abierto else Qt.RightArrow)
        self.contenido.setVisible(abierto)


class Toast(QLabel):
    """Mensajito que aparece abajo y se va solo."""

    def __init__(self, ventana: QWidget):
        super().__init__(ventana)
        self.setObjectName("toast")
        self.hide()
        self._efecto = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._efecto)
        self._anim = QPropertyAnimation(self._efecto, b"opacity", self)
        self._timer = QTimer(self, singleShot=True, timeout=self._ocultar)

    def mostrar(self, texto: str, ms: int = 2600):
        self.setText(texto)
        self.adjustSize()
        p = self.parentWidget()
        self.move((p.width() - self.width()) // 2, p.height() - self.height() - 70)
        self.raise_()
        self.show()
        self._anim.stop()
        self._anim.setDuration(150)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()
        self._timer.start(ms)

    def _ocultar(self):
        self._anim.stop()
        self._anim.setDuration(400)
        self._anim.setStartValue(1.0)
        self._anim.setEndValue(0.0)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.finished.connect(self.hide, Qt.SingleShotConnection)
        self._anim.start()


class Aviso(QFrame):
    """Franja con un mensaje y botones de acción (ej. 'Hay un link en el portapapeles')."""

    def __init__(self, error: bool = False):
        super().__init__()
        self.setObjectName("aviso_error" if error else "aviso")
        self.capa = QHBoxLayout(self)
        self.capa.setContentsMargins(14, 8, 8, 8)
        self.texto = QLabel()
        self.texto.setWordWrap(True)
        self.capa.addWidget(self.texto, 1)
        self.botones: list[QPushButton] = []
        cerrar = boton("✕", "plano", self.hide)
        cerrar.setFixedWidth(30)
        self.capa.addWidget(cerrar)
        self.hide()

    def mostrar(self, texto: str, acciones: list[tuple[str, Callable]] = ()):
        for b in self.botones:
            b.deleteLater()
        self.botones = []
        self.texto.setText(texto)
        for n, (nombre, accion) in enumerate(acciones):
            b = boton(nombre, None, lambda _=False, a=accion: (self.hide(), a()))
            self.capa.insertWidget(1 + n, b)
            self.botones.append(b)
        self.show()


# --- Zona para arrastrar y soltar ----------------------------------------------------------

def _archivos_validos(rutas: list[str]) -> tuple[list[str], list[str]]:
    buenos, malos = [], []
    for r in rutas:
        (buenos if Path(r).suffix.lower() in EXTENSIONES else malos).append(r)
    return buenos, malos


class ZonaArrastre(QFrame):
    archivos = Signal(list)
    textos = Signal(str)

    def __init__(self, titulo: str, detalle: str):
        super().__init__()
        self.setObjectName("zona")
        self.setAcceptDrops(True)
        self.setMinimumHeight(150)
        capa = QVBoxLayout(self)
        capa.setAlignment(Qt.AlignCenter)
        capa.setSpacing(6)
        icono = QLabel("⤓")
        icono.setAlignment(Qt.AlignCenter)
        icono.setStyleSheet(f"font-size: 26pt; color: {C['tenue']};")
        capa.addWidget(icono)
        t = etiqueta(titulo, "zona_titulo")
        t.setAlignment(Qt.AlignCenter)
        capa.addWidget(t)
        d = etiqueta(detalle, "ayuda")
        d.setAlignment(Qt.AlignCenter)
        capa.addWidget(d)
        fila = QHBoxLayout()
        fila.setAlignment(Qt.AlignCenter)
        fila.addWidget(boton("Elegir archivos", None, self._elegir))
        capa.addSpacing(6)
        capa.addLayout(fila)

    def _elegir(self):
        patrones = " ".join(f"*{e}" for e in sorted(EXTENSIONES))
        rutas, _ = QFileDialog.getOpenFileNames(self, "Elegir audios o videos", "",
                                                f"Audio y video ({patrones});;Todos los archivos (*.*)")
        if rutas:
            self.archivos.emit(rutas)

    def _activa(self, si: bool):
        self.setProperty("activa", si)
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() or e.mimeData().hasText():
            e.acceptProposedAction()
            self._activa(True)

    def dragLeaveEvent(self, e):
        self._activa(False)

    def dropEvent(self, e):
        self._activa(False)
        md = e.mimeData()
        locales = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
        if locales:
            self.archivos.emit(locales)
        web = [u.toString() for u in md.urls() if not u.isLocalFile()]
        if web or (md.hasText() and not locales):
            self.textos.emit("\n".join(web) or md.text())
        e.acceptProposedAction()


# --- Cola de archivos y links ---------------------------------------------------------------

ROL_ID = Qt.UserRole + 1
ROL_FUENTE = Qt.UserRole + 2
ROL_PROGRESO = Qt.UserRole + 3   # -1 = sin empezar
ROL_ESTADO = Qt.UserRole + 4     # espera / proceso / ok / error
ROL_DETALLE = Qt.UserRole + 5    # texto de la segunda línea


class DelegadoCola(QStyledItemDelegate):
    """Dibuja cada elemento: número, título, detalle y barra de progreso."""
    ALTO = 62

    def sizeHint(self, opcion, indice):
        return QSize(opcion.rect.width(), self.ALTO)

    def paint(self, p: QPainter, opcion, indice):
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = opcion.rect.adjusted(2, 2, -2, -2)
        if opcion.state & QStyle.State_Selected:
            p.setBrush(QColor(C["panel2"]))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(r, 8, 8)
        estado = indice.data(ROL_ESTADO) or "espera"
        fuente: Fuente = indice.data(ROL_FUENTE)
        # Número de orden
        p.setPen(QColor(C["tenue"]))
        f = QFont(opcion.font)
        f.setPointSizeF(9)
        p.setFont(f)
        p.drawText(QRect(r.left() + 8, r.top(), 24, r.height()), Qt.AlignVCenter, f"{indice.row() + 1}")
        izq = r.left() + 34
        ancho = r.width() - 34 - 96
        # Título
        f.setPointSizeF(10)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.setPen(QColor(C["texto"]))
        icono = "🔗 " if fuente and fuente.es_url else ""
        titulo = QFontMetrics(f).elidedText(icono + (fuente.titulo if fuente else ""), Qt.ElideMiddle, ancho)
        p.drawText(QRect(izq, r.top() + 9, ancho, 20), Qt.AlignLeft | Qt.AlignVCenter, titulo)
        # Detalle
        f.setWeight(QFont.Normal)
        f.setPointSizeF(8.8)
        p.setFont(f)
        colores = {"error": C["error"], "ok": C["ok"]}
        p.setPen(QColor(colores.get(estado, C["suave"])))
        detalle = QFontMetrics(f).elidedText(indice.data(ROL_DETALLE) or "", Qt.ElideRight, ancho)
        p.drawText(QRect(izq, r.top() + 31, ancho, 18), Qt.AlignLeft | Qt.AlignVCenter, detalle)
        # Progreso / estado a la derecha
        derecha = QRect(r.right() - 90, r.top(), 82, r.height())
        prog = indice.data(ROL_PROGRESO)
        if estado == "proceso" and prog is not None and prog >= 0:
            barra = QRect(derecha.left(), derecha.center().y() - 3, derecha.width(), 6)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(C["panel2"]))
            p.drawRoundedRect(barra, 3, 3)
            p.setBrush(QColor(C["acento"]))
            p.drawRoundedRect(QRect(barra.left(), barra.top(), int(barra.width() * prog), 6), 3, 3)
        else:
            marca = {"ok": "✓", "error": "✕", "espera": ""}.get(estado, "")
            p.setPen(QPen(QColor(colores.get(estado, C["tenue"]))))
            f.setPointSizeF(12)
            p.setFont(f)
            p.drawText(derecha, Qt.AlignRight | Qt.AlignVCenter, marca)
        p.restore()


class ColaFuentes(QListWidget):
    cambio = Signal()

    def __init__(self):
        super().__init__()
        self.setItemDelegate(DelegadoCola(self))
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.model().rowsMoved.connect(lambda *_: (self.viewport().update(), self.cambio.emit()))
        self.setMinimumHeight(120)

    def agregar(self, fuente: Fuente, detalle: str = "En espera") -> str:
        id_ = uuid.uuid4().hex
        it = QListWidgetItem()
        it.setData(ROL_ID, id_)
        it.setData(ROL_FUENTE, fuente)
        it.setData(ROL_ESTADO, "espera")
        it.setData(ROL_PROGRESO, -1)
        it.setData(ROL_DETALLE, detalle)
        it.setToolTip(fuente.valor)
        self.addItem(it)
        self.cambio.emit()
        return id_

    def por_id(self, id_: str) -> QListWidgetItem | None:
        for it in self.todos():
            if it.data(ROL_ID) == id_:
                return it
        return None

    def todos(self) -> list[QListWidgetItem]:
        return [self.item(n) for n in range(self.count())]

    def actualizar(self, id_: str, estado: str | None = None, detalle: str | None = None,
                   progreso: float | None = None, fuente: Fuente | None = None):
        it = self.por_id(id_)
        if it is None:
            return
        if estado is not None:
            it.setData(ROL_ESTADO, estado)
        if detalle is not None:
            it.setData(ROL_DETALLE, detalle)
        if progreso is not None:
            it.setData(ROL_PROGRESO, progreso)
        if fuente is not None:
            it.setData(ROL_FUENTE, fuente)

    def quitar_seleccion(self):
        for it in self.selectedItems():
            self.takeItem(self.row(it))
        self.cambio.emit()

    def mover(self, delta: int):
        fila = self.currentRow()
        destino = fila + delta
        if fila < 0 or not 0 <= destino < self.count():
            return
        it = self.takeItem(fila)
        self.insertItem(destino, it)
        self.setCurrentRow(destino)
        self.cambio.emit()

    def bloquear(self, si: bool):
        self.setDragDropMode(QAbstractItemView.NoDragDrop if si else QAbstractItemView.InternalMove)


# --- Entrada completa: zona + links + cola --------------------------------------------------

_ultimo_portapapeles = {"texto": ""}


class PanelEntrada(QWidget):
    """Zona de arrastre, campo de links (con aviso del portapapeles) y la cola ordenable."""
    pedir_info = Signal(list)   # [(id, url)] para buscar título/canal/duración
    cambio = Signal()

    def __init__(self, titulo_zona: str, detalle_zona: str):
        super().__init__()
        capa = QVBoxLayout(self)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(10)

        self.zona = ZonaArrastre(titulo_zona, detalle_zona)
        self.zona.archivos.connect(self.agregar_archivos)
        self.zona.textos.connect(self.agregar_links)
        capa.addWidget(self.zona)

        self.aviso_portapapeles = Aviso()
        capa.addWidget(self.aviso_portapapeles)

        fila = QHBoxLayout()
        self.campo_url = CampoLinks()
        self.campo_url.setPlaceholderText("…o pegá uno o varios links (YouTube, Instagram, TikTok…), uno por línea")
        self.campo_url.enfocado.connect(self.revisar_portapapeles)
        self.campo_url.enviar.connect(self._agregar_desde_campo)
        fila.addWidget(self.campo_url, 1)
        fila.addWidget(boton("Agregar", None, self._agregar_desde_campo), 0, Qt.AlignTop)
        capa.addLayout(fila)

        cab = QHBoxLayout()
        self.titulo_cola = etiqueta("Cola", "etiqueta")
        cab.addWidget(self.titulo_cola)
        cab.addStretch()
        self.botones_cola = [
            boton("↑", "plano", lambda: self.cola.mover(-1), "Subir"),
            boton("↓", "plano", lambda: self.cola.mover(1), "Bajar"),
            boton("Quitar", "plano", lambda: self.cola.quitar_seleccion(), "Quitar lo seleccionado"),
            boton("Vaciar", "plano", self.vaciar),
        ]
        for b in self.botones_cola:
            cab.addWidget(b)
        capa.addLayout(cab)
        self.cola = ColaFuentes()
        self.cola.cambio.connect(self._al_cambiar)
        capa.addWidget(self.cola, 1)
        self._al_cambiar()

    # --- agregar ---
    def agregar_archivos(self, rutas: list[str]):
        buenos, malos = _archivos_validos(rutas)
        for r in buenos:
            self.cola.agregar(Fuente(r), "Archivo local · en espera")
        if malos:
            nombres = ", ".join(Path(m).name for m in malos[:3])
            self.aviso_portapapeles.mostrar(f"No son audio ni video, los dejé afuera: {nombres}")

    def agregar_links(self, texto: str):
        urls = extraer_urls(texto)
        if not urls:
            if texto.strip():
                self.aviso_portapapeles.mostrar("No encontré ningún link válido en lo que pegaste.")
            return
        nuevos = []
        for u in urls:
            id_ = self.cola.agregar(Fuente(u, es_url=True), "Buscando título, canal y duración…")
            nuevos.append((id_, u))
        self.pedir_info.emit(nuevos)

    def _agregar_desde_campo(self):
        texto = self.campo_url.toPlainText()
        if texto.strip():
            self.agregar_links(texto)
            self.campo_url.clear()

    def revisar_portapapeles(self):
        texto = QGuiApplication.clipboard().text() or ""
        urls = extraer_urls(texto)
        if not urls or texto == _ultimo_portapapeles["texto"]:
            return
        _ultimo_portapapeles["texto"] = texto
        cuantos = f"{len(urls)} links" if len(urls) > 1 else urls[0][:70]
        self.aviso_portapapeles.mostrar(f"Hay {'' if len(urls) > 1 else 'un link '}en el portapapeles: {cuantos}",
                                        [("Pegar", lambda: self.agregar_links(texto))])

    def vaciar(self):
        self.cola.clear()
        self.cola.cambio.emit()

    def _al_cambiar(self):
        n = self.cola.count()
        self.titulo_cola.setText(f"Cola · {n} {'elemento' if n == 1 else 'elementos'}" if n else
                                 "Cola vacía — arrastrá archivos o pegá links")
        self.cambio.emit()

    def bloquear(self, si: bool):
        self.cola.bloquear(si)
        self.zona.setEnabled(not si)
        self.campo_url.setEnabled(not si)
        for b in self.botones_cola:
            b.setEnabled(not si)


class CampoLinks(QPlainTextEdit):
    enfocado = Signal()
    enviar = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedHeight(64)
        self.setTabChangesFocus(True)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.enfocado.emit()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and e.modifiers() & Qt.ControlModifier:
            self.enviar.emit()
            return
        super().keyPressEvent(e)
