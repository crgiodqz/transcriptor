"""Pantallas secundarias: Clientes, Historial y Ajustes."""
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QInputDialog,
                               QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QScrollArea,
                               QSpinBox, QVBoxLayout, QWidget)

from ..core import credenciales
from ..core.ajustes import NAVEGADORES, PRESETS_SUBTITULOS
from ..core.clientes import Perfil
from ..core.rutas import abrir_en_explorador
from ..core.transcriptor import MODELOS_OPENAI
from .componentes import Plegable, Tarjeta, boton, en_segundo_plano, etiqueta

IDIOMAS = [("Automático", ""), ("Español", "es"), ("Inglés", "en"), ("Portugués", "pt"), ("Italiano", "it"),
           ("Francés", "fr"), ("Alemán", "de")]


def _pagina(titulo: str, subtitulo: str) -> tuple[QWidget, QVBoxLayout]:
    w = QWidget()
    w.setObjectName("pagina")
    capa = QVBoxLayout(w)
    capa.setContentsMargins(32, 28, 32, 24)
    capa.setSpacing(18)
    cab = QVBoxLayout()
    cab.setSpacing(2)
    cab.addWidget(etiqueta(titulo, "titulo"))
    cab.addWidget(etiqueta(subtitulo, "subtitulo"))
    capa.addLayout(cab)
    return w, capa


# =========================================================================================

class PantallaClientes(QWidget):
    def __init__(self, ventana):
        super().__init__()
        self.ventana = ventana
        self.s = ventana.servicios
        self.actual: str | None = None
        pagina, capa = _pagina("Clientes", "El glosario y el contexto de cada cliente ayudan al modelo a escribir "
                                           "bien nombres propios y términos.")
        QVBoxLayout(self).addWidget(pagina)
        self.layout().setContentsMargins(0, 0, 0, 0)

        cuerpo = QHBoxLayout()
        cuerpo.setSpacing(20)
        capa.addLayout(cuerpo, 1)

        izq = QVBoxLayout()
        self.lista = QListWidget()
        self.lista.setFixedWidth(260)
        self.lista.currentItemChanged.connect(self._elegir)
        izq.addWidget(self.lista, 1)
        fila = QHBoxLayout()
        fila.addWidget(boton("Nuevo", None, self.nuevo))
        fila.addWidget(boton("Duplicar", None, self.duplicar))
        fila.addWidget(boton("Borrar", "peligro", self.borrar))
        izq.addLayout(fila)
        izq.addWidget(boton("Contexto global…", "plano", self.editar_global,
                            "Texto que se aplica a todos los clientes (contexto_global.txt)"))
        cuerpo.addLayout(izq)

        self.editor = Tarjeta()
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignTop)
        form.setVerticalSpacing(14)
        form.setHorizontalSpacing(16)
        self.nombre = QLineEdit()
        self.idioma = QComboBox()
        for nombre, codigo in IDIOMAS:
            self.idioma.addItem(nombre, codigo)
        self.glosario = QPlainTextEdit()
        self.glosario.setPlaceholderText("Un término por línea, escrito como debe aparecer:\nAlejandra Gómez\n"
                                         "RE/MAX\nSan Juan de Dios")
        self.contexto = QPlainTextEdit()
        self.contexto.setPlaceholderText("De qué habla este cliente, cómo habla, tono… "
                                         "(es el texto que tenías en el .txt del cliente)")
        self.notas = QPlainTextEdit()
        self.notas.setPlaceholderText("Notas para vos. No se mandan al modelo.")
        self.notas.setFixedHeight(70)
        form.addRow(etiqueta("Nombre"), self.nombre)
        form.addRow(etiqueta("Idioma"), self.idioma)
        form.addRow(etiqueta("Glosario"), self.glosario)
        form.addRow(etiqueta("Contexto"), self.contexto)
        form.addRow(etiqueta("Notas"), self.notas)
        self.editor.capa.addLayout(form, 1)
        pie = QHBoxLayout()
        self.ruta = etiqueta("", "ayuda")
        pie.addWidget(self.ruta, 1)
        pie.addWidget(boton("Guardar", "primario", self.guardar))
        self.editor.capa.addLayout(pie)
        cuerpo.addWidget(self.editor, 1)
        self.cargar()

    def cargar(self, elegir: str | None = None):
        self.lista.blockSignals(True)
        self.lista.clear()
        nombres = self.s.clientes.listar()
        self.lista.addItems(nombres)
        self.lista.blockSignals(False)
        objetivo = elegir or self.actual
        filas = self.lista.findItems(objetivo, Qt.MatchExactly) if objetivo else []
        if filas:
            self.lista.setCurrentItem(filas[0])
        elif nombres:
            self.lista.setCurrentRow(0)
        else:
            self._mostrar(None)
        carpeta = self.s.ajustes["carpeta_clientes"]
        self.ruta.setText(f"Carpeta: {carpeta}")

    def _elegir(self, item, _anterior):
        self._mostrar(self.s.clientes.cargar(item.text()) if item else None)

    def _mostrar(self, p: Perfil | None):
        self.actual = p.nombre if p else None
        self.editor.setEnabled(True)
        self.nombre.setText(p.nombre if p else "")
        self.idioma.setCurrentIndex(max(0, self.idioma.findData(p.idioma if p else "")))
        self.glosario.setPlainText("\n".join(p.glosario) if p else "")
        self.contexto.setPlainText(p.contexto if p else "")
        self.notas.setPlainText(p.notas if p else "")
        if p is None:
            self.nombre.setPlaceholderText("Nombre del cliente nuevo")

    def nuevo(self):
        self.lista.clearSelection()
        self._mostrar(None)
        self.nombre.setFocus()

    def guardar(self):
        perfil = Perfil(nombre=self.nombre.text(), contexto=self.contexto.toPlainText().strip(),
                        glosario=[l.strip() for l in self.glosario.toPlainText().splitlines() if l.strip()],
                        idioma=self.idioma.currentData(), notas=self.notas.toPlainText().strip())
        c = self.s.clientes
        try:
            if not self.actual and c.existe(perfil.nombre.replace(" ", "_")):
                raise ValueError(f"Ya existe un cliente llamado «{perfil.nombre}».")
            c.guardar(perfil, nombre_anterior=self.actual)
        except (ValueError, OSError) as e:
            QMessageBox.warning(self, "No se pudo guardar", str(e))
            return
        self.cargar(perfil.nombre)
        self.s.clientes_cambiaron.emit()
        self.ventana.toast.mostrar(f"Cliente «{perfil.nombre}» guardado")

    def duplicar(self):
        if self.actual:
            nuevo = self.s.clientes.duplicar(self.actual)
            self.cargar(nuevo)
            self.s.clientes_cambiaron.emit()

    def borrar(self):
        if not self.actual:
            return
        r = QMessageBox.question(self, "Borrar cliente", f"¿Borrar el perfil «{self.actual}»? No se puede deshacer.")
        if r == QMessageBox.Yes:
            self.s.clientes.borrar(self.actual)
            self.actual = None
            self.cargar()
            self.s.clientes_cambiaron.emit()

    def editar_global(self):
        c = self.s.clientes
        texto, ok = QInputDialog.getMultiLineText(self, "Contexto global",
                                                  "Se aplica a todas las transcripciones, con o sin cliente:",
                                                  c.contexto_global())
        if ok:
            c.carpeta.mkdir(parents=True, exist_ok=True)
            (c.carpeta / "contexto_global.txt").write_text(texto.strip(), encoding="utf-8")
            self.ventana.toast.mostrar("Contexto global guardado")


# =========================================================================================

class PantallaHistorial(QWidget):
    def __init__(self, ventana):
        super().__init__()
        self.ventana = ventana
        self.s = ventana.servicios
        pagina, capa = _pagina("Historial", "Tus últimas 30 transcripciones. Hacé clic para volver a verlas.")
        QVBoxLayout(self).addWidget(pagina)
        self.layout().setContentsMargins(0, 0, 0, 0)
        cuerpo = QHBoxLayout()
        cuerpo.setSpacing(20)
        capa.addLayout(cuerpo, 1)
        self.lista = QListWidget()
        self.lista.setFixedWidth(340)
        self.lista.currentItemChanged.connect(self._elegir)
        cuerpo.addWidget(self.lista)
        der = QVBoxLayout()
        self.detalle = etiqueta("", "ayuda", True)
        der.addWidget(self.detalle)
        self.texto = QPlainTextEdit()
        self.texto.setObjectName("resultado")
        self.texto.setReadOnly(True)
        der.addWidget(self.texto, 1)
        fila = QHBoxLayout()
        fila.addWidget(boton("Copiar", None, self.copiar))
        fila.addWidget(boton("Copiar con encabezado", None, self.copiar_encabezado))
        self.btn_archivos = boton("Abrir carpeta", None, self.abrir)
        fila.addWidget(self.btn_archivos)
        fila.addStretch()
        fila.addWidget(boton("Borrar historial", "plano", self.borrar_todo))
        der.addLayout(fila)
        cuerpo.addLayout(der, 1)
        self.entradas = []
        self.cargar()

    def cargar(self):
        self.entradas = self.s.historial.listar()
        self.lista.clear()
        for e in self.entradas:
            fecha = datetime.fromisoformat(e.fecha).strftime("%d/%m %H:%M")
            tipo = "Subtítulos" if e.tipo == "subtitulos" else "Audio"
            origen = e.origen[0] if e.origen else ""
            if len(e.origen) > 1:
                origen += f" +{len(e.origen) - 1}"
            it = QListWidgetItem(f"{fecha} · {tipo}{' · ' + e.cliente if e.cliente else ''}\n{origen}")
            self.lista.addItem(it)
        if self.entradas:
            self.lista.setCurrentRow(0)
        else:
            self.texto.setPlainText("")
            self.detalle.setText("Todavía no hay transcripciones.")

    def _actual(self):
        fila = self.lista.currentRow()
        return self.entradas[fila] if 0 <= fila < len(self.entradas) else None

    def _elegir(self, *_):
        e = self._actual()
        if not e:
            return
        self.texto.setPlainText(e.texto)
        self.detalle.setText("Origen: " + " · ".join(e.origen))
        self.btn_archivos.setVisible(bool(e.archivos))

    def copiar(self):
        if e := self._actual():
            QGuiApplication.clipboard().setText(e.texto)
            self.ventana.toast.mostrar("Copiado")

    def copiar_encabezado(self):
        if e := self._actual():
            QGuiApplication.clipboard().setText(f"{self.s.ajustes['encabezado_copia'].strip()}\n\n{e.texto}")
            self.ventana.toast.mostrar("Copiado con encabezado")

    def abrir(self):
        e = self._actual()
        if e and e.archivos:
            existentes = [a for a in e.archivos if Path(a).exists()]
            if existentes:
                abrir_en_explorador(existentes[0], seleccionar=True)
            else:
                self.ventana.toast.mostrar("Los archivos ya no están en esa carpeta")

    def borrar_todo(self):
        if QMessageBox.question(self, "Borrar historial", "¿Borrar todo el historial?") == QMessageBox.Yes:
            self.s.historial.borrar_todo()
            self.cargar()


# =========================================================================================

class PantallaAjustes(QWidget):
    def __init__(self, ventana):
        super().__init__()
        self.ventana = ventana
        self.s = ventana.servicios
        a = self.s.ajustes
        pagina, capa = _pagina("Ajustes", "Se guardan solos al cambiar.")
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setWidget(pagina)
        QVBoxLayout(self).addWidget(scroll)
        self.layout().setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(16)

        # --- API key ---
        t = Tarjeta("API key de OpenAI", "Se guarda en el almacén de credenciales de Windows, no en un archivo.")
        self.estado_key = etiqueta("", "subtitulo")
        t.capa.addWidget(self.estado_key)
        fila = QHBoxLayout()
        self.campo_key = QLineEdit()
        self.campo_key.setEchoMode(QLineEdit.Password)
        self.campo_key.setPlaceholderText("Pegá tu API key (empieza con sk-)")
        fila.addWidget(self.campo_key, 1)
        fila.addWidget(boton("Guardar", "primario", self.guardar_key))
        self.btn_validar = boton("Validar", None, self.validar_key)
        fila.addWidget(self.btn_validar)
        fila.addWidget(boton("Quitar", "peligro", self.quitar_key))
        t.capa.addLayout(fila)
        capa.addWidget(t)
        self._mostrar_key()

        # --- Carpetas ---
        t = Tarjeta("Carpetas")
        self.campo_salida = self._fila_carpeta(t, "Salida por defecto",
                                               "Donde se guardan los subtítulos de links y los .txt",
                                               "carpeta_salida")
        self.campo_clientes = self._fila_carpeta(t, "Clientes", "Donde están los perfiles (.txt)",
                                                 "carpeta_clientes")
        capa.addWidget(t)

        # --- Subtítulos ---
        t = Tarjeta("Formato de subtítulos", "Cómo se arman los bloques del SRT. El formato «Vertical 9:16» usa "
                                             "líneas cortas para reels y shorts.")
        fila = QHBoxLayout()
        fila.addWidget(etiqueta("Formato"))
        self.combo_preset = QComboBox()
        self.combo_preset.currentTextChanged.connect(self._preset)
        fila.addWidget(self.combo_preset, 1)
        fila.addWidget(boton("Guardar como…", None, self.guardar_preset))
        self.btn_borrar_preset = boton("Borrar", "peligro", self.borrar_preset)
        fila.addWidget(self.btn_borrar_preset)
        t.capa.addLayout(fila)
        valores = QHBoxLayout()
        self.sp_chars = QSpinBox(minimum=10, maximum=80, suffix=" caracteres")
        self.sp_lineas = QSpinBox(minimum=1, maximum=3, suffix=" línea(s)")
        self.sp_dur = QDoubleSpinBox(minimum=1.0, maximum=10.0, singleStep=0.5, decimals=1, suffix=" s")
        for titulo, w in (("Máx. por línea", self.sp_chars), ("Líneas por bloque", self.sp_lineas),
                          ("Duración máx.", self.sp_dur)):
            col = QVBoxLayout()
            col.addWidget(etiqueta(titulo))
            col.addWidget(w)
            valores.addLayout(col)
            w.valueChanged.connect(self._formato_editado)
        t.capa.addLayout(valores)
        self.chk_palabras = QCheckBox("Exportar tiempos por palabra (.json)")
        self.chk_palabras.setChecked(bool(a["exportar_palabras_json"]))
        self.chk_palabras.toggled.connect(lambda v: self._guardar("exportar_palabras_json", v))
        t.capa.addWidget(self.chk_palabras)
        t.capa.addWidget(etiqueta("Guarda un archivo .words.json al lado del .srt, con el inicio y el fin de cada "
                                  "palabra, para animar texto en otra herramienta.", "ayuda"))
        capa.addWidget(t)
        self._cargar_presets()

        # --- Encabezado ---
        t = Tarjeta("Copiar con encabezado", "Texto que se pone antes de la transcripción al usar ese botón.")
        self.encabezado = QPlainTextEdit(a["encabezado_copia"])
        self.encabezado.setFixedHeight(80)
        self.encabezado.textChanged.connect(lambda: self._guardar("encabezado_copia",
                                                                  self.encabezado.toPlainText()))
        t.capa.addWidget(self.encabezado)
        capa.addWidget(t)

        # --- Descargas ---
        t = Tarjeta("Descargas de links", "Para contenido que pide sesión (Instagram, videos privados) se usan las "
                                          "cookies del navegador donde tenés la sesión iniciada.")
        fila = QHBoxLayout()
        fila.addWidget(etiqueta("Navegador"))
        self.combo_nav = QComboBox()
        self.combo_nav.addItems([n.capitalize() for n in NAVEGADORES])
        self.combo_nav.setCurrentIndex(max(0, NAVEGADORES.index(a["navegador_cookies"])
                                           if a["navegador_cookies"] in NAVEGADORES else 0))
        self.combo_nav.currentIndexChanged.connect(lambda i: self._guardar("navegador_cookies", NAVEGADORES[i]))
        fila.addWidget(self.combo_nav)
        fila.addStretch()
        self.version_ytdlp = etiqueta("", "ayuda")
        fila.addWidget(self.version_ytdlp)
        self.btn_ytdlp = boton("Actualizar yt-dlp", None, self.ventana.actualizar_ytdlp)
        fila.addWidget(self.btn_ytdlp)
        t.capa.addLayout(fila)
        capa.addWidget(t)
        self.mostrar_version_ytdlp()

        # --- Avanzado ---
        cont = QWidget()
        form = QFormLayout(cont)
        form.setContentsMargins(0, 8, 0, 0)
        form.setVerticalSpacing(12)
        self.sp_temp = QDoubleSpinBox(minimum=0.0, maximum=1.0, singleStep=0.1, decimals=1)
        self.sp_temp.setValue(float(a["temperatura"]))
        self.sp_temp.valueChanged.connect(lambda v: self._guardar("temperatura", round(v, 1)))
        form.addRow(etiqueta("Temperatura"), self.sp_temp)
        form.addRow("", etiqueta("0 = más literal y preciso (recomendado). 1 = más libre.", "ayuda"))
        self.combo_mod_audio = self._combo_modelos(a["modelo_audio"], solo_timestamps=False)
        self.combo_mod_audio.currentIndexChanged.connect(
            lambda _: self._guardar("modelo_audio", self.combo_mod_audio.currentData()))
        form.addRow(etiqueta("Modelo · Audio rápido"), self.combo_mod_audio)
        self.combo_mod_subs = self._combo_modelos(a["modelo_subtitulos"], solo_timestamps=True)
        self.combo_mod_subs.currentIndexChanged.connect(
            lambda _: self._guardar("modelo_subtitulos", self.combo_mod_subs.currentData()))
        form.addRow(etiqueta("Modelo · Subtítulos"), self.combo_mod_subs)
        form.addRow("", etiqueta("Para subtítulos hacen falta tiempos por palabra: hoy solo whisper-1 los da.",
                                 "ayuda"))
        fila = QHBoxLayout()
        fila.addWidget(boton("Abrir archivo de registro", None,
                             lambda: abrir_en_explorador(self.s.ruta_log, seleccionar=True)))
        fila.addStretch()
        form.addRow("", fila)
        t = Tarjeta()
        t.capa.addWidget(Plegable("Avanzado", cont))
        capa.addWidget(t)
        capa.addStretch()

    def showEvent(self, e):
        super().showEvent(e)
        self._cargar_presets()
        self._mostrar_key()

    # --- helpers ---
    def _guardar(self, clave, valor):
        self.s.ajustes[clave] = valor
        self.s.ajustes_cambiaron.emit()

    def _fila_carpeta(self, tarjeta, titulo, ayuda, clave) -> QLineEdit:
        fila = QHBoxLayout()
        caja = QWidget()
        caja.setFixedWidth(300)
        col = QVBoxLayout(caja)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(etiqueta(titulo))
        col.addWidget(etiqueta(ayuda, "ayuda"))
        fila.addWidget(caja)
        campo = QLineEdit(self.s.ajustes[clave])
        campo.setReadOnly(True)
        campo.setMinimumWidth(360)
        fila.addWidget(campo, 2)

        def elegir():
            d = QFileDialog.getExistingDirectory(self, titulo, campo.text())
            if d:
                campo.setText(d)
                self._guardar(clave, d)
                if clave == "carpeta_clientes":
                    self.s.clientes_cambiaron.emit()
        fila.addWidget(boton("Elegir…", None, elegir))
        fila.addWidget(boton("Abrir", "plano", lambda: abrir_en_explorador(campo.text())))
        tarjeta.capa.addLayout(fila)
        return campo

    def _combo_modelos(self, actual, solo_timestamps):
        c = QComboBox()
        for nombre, cap in MODELOS_OPENAI.items():
            if solo_timestamps and not cap["timestamps"]:
                continue
            c.addItem(f"{nombre} — {cap['descripcion']}", nombre)
        c.setCurrentIndex(max(0, c.findData(actual)))
        return c

    # --- API key ---
    def _mostrar_key(self):
        key = self.s.api_key()
        self.estado_key.setText(f"Guardada: {credenciales.ocultar(key)}" if key else "No hay ninguna API key guardada.")

    def guardar_key(self):
        try:
            credenciales.guardar_api_key(self.campo_key.text())
        except Exception as e:
            QMessageBox.warning(self, "API key", getattr(e, "mensaje", str(e)))
            return
        self.campo_key.clear()
        self._mostrar_key()
        self.s.api_key_cambio.emit()
        self.validar_key()

    def validar_key(self):
        key = self.campo_key.text().strip() or self.s.api_key()
        if not key:
            self.estado_key.setText("Primero pegá una API key.")
            return
        self.btn_validar.setEnabled(False)
        self.estado_key.setText("Validando…")

        def ok(_):
            self.btn_validar.setEnabled(True)
            self._mostrar_key()
            self.estado_key.setText(self.estado_key.text() + "  ·  ✓ Funciona")
            self.s.info("API key validada.")

        def mal(mensaje, detalle):
            self.btn_validar.setEnabled(True)
            self.estado_key.setText(f"✕ {mensaje}")
            self.s.error(mensaje, detalle)
        en_segundo_plano(self, lambda: credenciales.validar_api_key(key), ok, mal)

    def quitar_key(self):
        if QMessageBox.question(self, "Quitar API key", "¿Quitar la API key guardada?") == QMessageBox.Yes:
            credenciales.borrar_api_key()
            self._mostrar_key()
            self.s.api_key_cambio.emit()

    # --- presets ---
    def _cargar_presets(self):
        self.combo_preset.blockSignals(True)
        self.combo_preset.clear()
        self.combo_preset.addItems(list(self.s.ajustes.presets()))
        self.combo_preset.setCurrentText(self.s.ajustes["preset_subtitulos"])
        self.combo_preset.blockSignals(False)
        self._mostrar_valores()

    def _mostrar_valores(self):
        f = self.s.ajustes["formato_subtitulos"]
        for w, v in ((self.sp_chars, f["max_caracteres"]), (self.sp_lineas, f["max_lineas"]),
                     (self.sp_dur, f["max_duracion"])):
            w.blockSignals(True)
            w.setValue(v)
            w.blockSignals(False)
        self.btn_borrar_preset.setEnabled(self.combo_preset.currentText() not in PRESETS_SUBTITULOS)

    def _preset(self, nombre):
        presets = self.s.ajustes.presets()
        if nombre in presets:
            self.s.ajustes.datos["preset_subtitulos"] = nombre
            self._guardar("formato_subtitulos", dict(presets[nombre]))
            self._mostrar_valores()

    def _formato_editado(self, *_):
        formato = {"max_caracteres": self.sp_chars.value(), "max_lineas": self.sp_lineas.value(),
                   "max_duracion": round(self.sp_dur.value(), 1)}
        nombre = self.combo_preset.currentText()
        propios = dict(self.s.ajustes["presets_propios"])
        if nombre in propios:  # editar un formato propio lo actualiza
            propios[nombre] = formato
            self.s.ajustes.datos["presets_propios"] = propios
        self._guardar("formato_subtitulos", formato)

    def guardar_preset(self):
        nombre, ok = QInputDialog.getText(self, "Guardar formato", "Nombre del formato:")
        nombre = nombre.strip()
        if not ok or not nombre:
            return
        if nombre in PRESETS_SUBTITULOS:
            QMessageBox.information(self, "Guardar formato", "Ese nombre ya lo usa un formato incluido.")
            return
        propios = dict(self.s.ajustes["presets_propios"])
        propios[nombre] = dict(self.s.ajustes["formato_subtitulos"])
        self.s.ajustes.datos["presets_propios"] = propios
        self.s.ajustes.datos["preset_subtitulos"] = nombre
        self._guardar("presets_propios", propios)
        self._cargar_presets()

    def borrar_preset(self):
        nombre = self.combo_preset.currentText()
        propios = dict(self.s.ajustes["presets_propios"])
        if nombre in propios:
            del propios[nombre]
            self.s.ajustes.datos["preset_subtitulos"] = "Horizontal 16:9"
            self.s.ajustes.datos["formato_subtitulos"] = dict(PRESETS_SUBTITULOS["Horizontal 16:9"])
            self._guardar("presets_propios", propios)
            self._cargar_presets()

    # --- yt-dlp ---
    def mostrar_version_ytdlp(self):
        d = self.s.descargador()
        if d is None:
            self.version_ytdlp.setText("yt-dlp no encontrado")
            return
        en_segundo_plano(self, d.version, lambda v: self.version_ytdlp.setText(f"yt-dlp {v}"))
