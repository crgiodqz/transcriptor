"""Pestañas de trabajo: Audio rápido y Subtítulos."""
import threading
from datetime import date
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QPlainTextEdit, QSplitter,
                               QVBoxLayout, QWidget)

from ..core.clientes import armar_contexto
from ..core.errores import ErrorAmigable
from ..core.historial import Entrada
from ..core.proceso import Contexto, Fuente, base_salida, guardar_subtitulos, transcribir_fuente, unir_audios
from ..core.rutas import abrir_en_explorador
from ..core.subtitulos import Formato
from ..core.transcriptor import MODELOS_OPENAI, Opciones
from .componentes import (ROL_FUENTE, ROL_ID, ROL_ESTADO, Aviso, PanelEntrada, Plegable, Trabajador, boton,
                          etiqueta)

SIN_CLIENTE = "Sin cliente"


class PestanaTrabajo(QWidget):
    """Lo común: entrada, cliente, cola en segundo plano, cancelar, errores."""
    estado = Signal(str)
    modelo_clave = ""        # clave de ajustes con el modelo de esta pestaña
    con_palabras = False

    def __init__(self, ventana, titulo: str, subtitulo: str, titulo_zona: str, detalle_zona: str):
        super().__init__()
        self.setObjectName("pagina")
        self.ventana = ventana
        self.s = ventana.servicios
        self.trabajador: Trabajador | None = None
        self.buscando_info: list[Trabajador] = []
        self.resultados: dict[str, object] = {}

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(32, 28, 32, 20)
        raiz.setSpacing(18)
        cab = QVBoxLayout()
        cab.setSpacing(2)
        cab.addWidget(etiqueta(titulo, "titulo"))
        cab.addWidget(etiqueta(subtitulo, "subtitulo"))
        raiz.addLayout(cab)

        self.aviso = Aviso(error=True)
        raiz.addWidget(self.aviso)

        self.divisor = QSplitter(Qt.Horizontal)
        self.divisor.setChildrenCollapsible(False)
        self.divisor.setHandleWidth(24)
        raiz.addWidget(self.divisor, 1)

        # Columna izquierda: entrada y opciones
        izq = QWidget()
        self.capa_izq = QVBoxLayout(izq)
        self.capa_izq.setContentsMargins(0, 0, 0, 0)
        self.capa_izq.setSpacing(12)
        self.entrada = PanelEntrada(titulo_zona, detalle_zona)
        self.entrada.pedir_info.connect(self._buscar_info)
        self.entrada.cambio.connect(self._actualizar_botones)
        self.capa_izq.addWidget(self.entrada, 1)

        fila_cliente = QHBoxLayout()
        fila_cliente.addWidget(etiqueta("Cliente"))
        self.combo_cliente = QComboBox()
        self.combo_cliente.setMinimumWidth(200)
        self.combo_cliente.setToolTip("Aplica el glosario y el contexto del cliente")
        fila_cliente.addWidget(self.combo_cliente, 1)
        self.capa_izq.addLayout(fila_cliente)
        self.s.clientes_cambiaron.connect(self.cargar_clientes)
        self.cargar_clientes()

        self.opciones_extra(self.capa_izq)

        acciones = QHBoxLayout()
        self.btn_iniciar = boton("Transcribir", "primario", self.iniciar)
        self.btn_cancelar = boton("Cancelar", None, self.cancelar)
        self.btn_cancelar.setVisible(False)
        acciones.addWidget(self.btn_iniciar, 1)
        acciones.addWidget(self.btn_cancelar)
        self.capa_izq.addLayout(acciones)
        self.divisor.addWidget(izq)

        # Columna derecha: resultado
        der = QWidget()
        self.capa_der = QVBoxLayout(der)
        self.capa_der.setContentsMargins(0, 0, 0, 0)
        self.capa_der.setSpacing(10)
        self.armar_resultado(self.capa_der)
        self.divisor.addWidget(der)
        self.divisor.setSizes([460, 640])
        self._actualizar_botones()

    # --- para completar en cada pestaña ---
    def opciones_extra(self, capa): ...
    def armar_resultado(self, capa): ...
    def procesar(self, fuente: Fuente, opciones: Opciones, modelo: str, avisar, cancelar): ...
    def al_listo(self, id_: str, resultado): ...
    def al_terminar(self, cancelado: bool): ...
    def contexto_extra(self) -> str:
        return ""

    # --- clientes ---
    def cargar_clientes(self):
        actual = self.combo_cliente.currentText()
        self.combo_cliente.clear()
        self.combo_cliente.addItem(SIN_CLIENTE)
        self.combo_cliente.addItems(self.s.clientes.listar())
        indice = self.combo_cliente.findText(actual)
        self.combo_cliente.setCurrentIndex(max(0, indice))

    def cliente(self) -> str:
        c = self.combo_cliente.currentText()
        return "" if c == SIN_CLIENTE else c

    # --- vista previa de links ---
    def _buscar_info(self, pares: list[tuple[str, str]]):
        d = self.s.descargador()
        if d is None:
            for id_, _ in pares:
                self.entrada.cola.actualizar(id_, "error", "No encuentro yt-dlp. Reinstalá la app.")
            return
        t = Trabajador(pares, lambda url, _a, _c: d.info(url))
        t.listo.connect(self._info_lista)
        t.fallo.connect(self._info_fallo)
        t.terminado.connect(lambda _c, t=t: self.buscando_info.remove(t) if t in self.buscando_info else None)
        self.buscando_info.append(t)
        t.iniciar()

    def _info_lista(self, id_, info):
        it = self.entrada.cola.por_id(id_)
        if it is None:
            return
        fuente: Fuente = it.data(ROL_FUENTE)
        fuente.titulo, fuente.canal, fuente.duracion = info.titulo, info.canal, info.duracion_texto
        fuente.usa_cookies = info.usa_cookies
        partes = [x for x in (info.canal, info.duracion_texto, info.sitio) if x and x != "?"]
        self.entrada.cola.actualizar(id_, "espera", " · ".join(partes), fuente=fuente)

    def _info_fallo(self, id_, mensaje, detalle, actualizar):
        self.entrada.cola.actualizar(id_, "error", mensaje)
        self.s.error(mensaje, detalle)
        if actualizar:
            self.ofrecer_actualizar(mensaje)

    def ofrecer_actualizar(self, mensaje: str):
        self.aviso.mostrar(f"{mensaje} Muchas veces se arregla actualizando yt-dlp.",
                           [("Actualizar yt-dlp", self.ventana.actualizar_ytdlp)])

    # --- cola ---
    def pendientes(self) -> list[tuple[str, Fuente]]:
        return [(it.data(ROL_ID), it.data(ROL_FUENTE)) for it in self.entrada.cola.todos()
                if it.data(ROL_ID) not in self.resultados]

    def _actualizar_botones(self):
        trabajando = self.trabajador is not None and self.trabajador.activo
        hay = bool(self.pendientes())
        self.btn_iniciar.setEnabled(hay and not trabajando)
        n = len(self.pendientes())
        self.btn_iniciar.setText("Transcribir" if n <= 1 else f"Transcribir {n}")

    def iniciar(self):
        self.aviso.hide()
        if not self.s.api_key():
            self.aviso.mostrar("Falta cargar tu API key de OpenAI.", [("Ir a Ajustes", self.ventana.ir_a_ajustes)])
            return
        pendientes = self.pendientes()
        if not pendientes:
            return
        modelo = self.s.ajustes[self.modelo_clave]
        if self.con_palabras and not MODELOS_OPENAI.get(modelo, {}).get("timestamps"):
            modelo = "whisper-1"
        try:
            transcriber = self.s.transcriber(modelo)
            perfil = self.s.clientes.cargar(self.cliente()) if self.cliente() else None
            prompt, keywords = armar_contexto(perfil, self.s.clientes.contexto_global(), self.contexto_extra(),
                                              transcriber.max_prompt)
        except ErrorAmigable as e:
            self.aviso.mostrar(e.mensaje)
            return
        opciones = Opciones(prompt=prompt, keywords=keywords, idioma=perfil.idioma if perfil else "",
                            temperatura=float(self.s.ajustes["temperatura"]), con_palabras=self.con_palabras)
        descargador = self.s.descargador()
        self.s.info(f"Inicio: {len(pendientes)} elemento(s) · modelo {modelo}"
                    + (f" · cliente {self.cliente()}" if self.cliente() else ""))
        if keywords:
            self.s.detalle(f"Glosario enviado: {', '.join(keywords)}")

        def trabajo(fuente: Fuente, avisar, cancelar: threading.Event):
            ctx = Contexto(transcriber, opciones, descargador, cancelar, self.s.detalle)
            return self.procesar(fuente, ctx, avisar)

        self.trabajador = Trabajador(pendientes, trabajo)
        self.trabajador.progreso.connect(self._progreso)
        self.trabajador.listo.connect(self._listo)
        self.trabajador.fallo.connect(self._fallo)
        self.trabajador.terminado.connect(self._terminado)
        for id_, _ in pendientes:
            self.entrada.cola.actualizar(id_, "espera", "En espera", -1)
        self.entrada.bloquear(True)
        self.btn_cancelar.setVisible(True)
        self.btn_cancelar.setEnabled(True)
        self._total, self._hechos = len(pendientes), 0
        self.trabajador.iniciar()
        self._actualizar_botones()
        self.estado.emit(f"Procesando 1 de {self._total}…")

    def cancelar(self):
        if self.trabajador:
            self.trabajador.cancelar.set()
            self.btn_cancelar.setEnabled(False)
            self.estado.emit("Cancelando… (termina la parte que se está enviando)")

    def _progreso(self, id_, fraccion, texto):
        self.entrada.cola.actualizar(id_, "proceso", texto, fraccion)

    def _listo(self, id_, resultado):
        self.resultados[id_] = resultado
        self._hechos += 1
        self.entrada.cola.actualizar(id_, "ok", "Listo", 1.0)
        self.al_listo(id_, resultado)
        self._estado_cola()

    def _fallo(self, id_, mensaje, detalle, actualizar):
        self._hechos += 1
        self.entrada.cola.actualizar(id_, "error", mensaje)
        it = self.entrada.cola.por_id(id_)
        self.s.error(f"{it.data(ROL_FUENTE).titulo if it else ''}: {mensaje}", detalle)
        if actualizar:
            self.ofrecer_actualizar(mensaje)
        self._estado_cola()

    def _estado_cola(self):
        if self._hechos < self._total:
            self.estado.emit(f"Procesando {self._hechos + 1} de {self._total}…")

    def _terminado(self, cancelado):
        for it in self.entrada.cola.todos():
            if it.data(ROL_ESTADO) == "proceso":
                self.entrada.cola.actualizar(it.data(ROL_ID), "espera", "Cancelado", -1)
        self.entrada.bloquear(False)
        self.btn_cancelar.setVisible(False)
        self.trabajador = None
        self._actualizar_botones()
        errores = sum(1 for it in self.entrada.cola.todos() if it.data(ROL_ESTADO) == "error")
        if cancelado:
            self.estado.emit("Cancelado.")
            self.s.info("Cancelado por el usuario.")
        else:
            self.estado.emit("Listo." if not errores else f"Listo, con {errores} error(es). Detalle en el registro.")
        self.al_terminar(cancelado)

    def trabajando(self) -> bool:
        return self.trabajador is not None and self.trabajador.activo


# =========================================================================================

class PestanaAudio(PestanaTrabajo):
    modelo_clave = "modelo_audio"

    def __init__(self, ventana):
        super().__init__(ventana, "Audio rápido",
                         "Audios de WhatsApp o videos → texto limpio, listo para pegar.",
                         "Arrastrá audios o videos acá",
                         "Se transcriben en el orden de la cola y se unen en un solo texto.")
        self.entrada.cola.cambio.connect(self._cola_cambio)

    def armar_resultado(self, capa):
        cab = QHBoxLayout()
        cab.addWidget(etiqueta("Texto", "seccion"))
        cab.addStretch()
        self.info_resultado = etiqueta("", "ayuda")
        cab.addWidget(self.info_resultado)
        capa.addLayout(cab)
        self.texto = QPlainTextEdit()
        self.texto.setObjectName("resultado")
        self.texto.setPlaceholderText("Acá aparece el texto. Se copia solo al portapapeles cuando termina.")
        capa.addWidget(self.texto, 1)
        fila = QHBoxLayout()
        self.btn_copiar = boton("Copiar", None, self.copiar)
        self.btn_encabezado = boton("Copiar con encabezado", None, self.copiar_con_encabezado,
                                    "Antepone el texto fijo que configurás en Ajustes")
        self.btn_guardar = boton("Guardar .txt", None, self.guardar)
        for b in (self.btn_copiar, self.btn_encabezado, self.btn_guardar):
            fila.addWidget(b)
        fila.addStretch()
        fila.addWidget(boton("Nuevo", "plano", self.nuevo, "Vaciar la cola y el texto"))
        capa.addLayout(fila)

    def procesar(self, fuente, ctx, avisar):
        return transcribir_fuente(fuente, ctx, avisar).texto

    def _cola_cambio(self):
        # Si cambia el orden o se quita algo, el texto unido se rearma solo.
        if not self.trabajando() and self.resultados:
            self._armar_texto(copiar=False)

    def _armar_texto(self, copiar: bool) -> str:
        textos = []
        for it in self.entrada.cola.todos():
            id_ = it.data(ROL_ID)
            if id_ in self.resultados:
                textos.append(self.resultados[id_] or "(sin voz)")
            elif it.data(ROL_ESTADO) == "error":
                textos.append("[No se pudo transcribir este audio]")
        if not textos:
            return ""
        texto = unir_audios(textos)
        self.texto.setPlainText(texto)
        palabras = len(texto.split())
        self.info_resultado.setText(f"{palabras} palabras")
        if copiar:
            QGuiApplication.clipboard().setText(texto)
            self.ventana.toast.mostrar("Texto copiado al portapapeles")
        return texto

    def al_terminar(self, cancelado):
        if not self.resultados:
            return
        texto = self._armar_texto(copiar=not cancelado)
        if texto and not cancelado:
            fuentes = [it.data(ROL_FUENTE) for it in self.entrada.cola.todos() if it.data(ROL_ID) in self.resultados]
            self.s.historial.agregar(Entrada(texto=texto, origen=[f.titulo for f in fuentes],
                                             cliente=self.cliente(), tipo="audio"))
            self.ventana.historial_cambio()

    def copiar(self):
        if self.texto.toPlainText().strip():
            QGuiApplication.clipboard().setText(self.texto.toPlainText())
            self.ventana.toast.mostrar("Copiado")

    def copiar_con_encabezado(self):
        cuerpo = self.texto.toPlainText().strip()
        if cuerpo:
            QGuiApplication.clipboard().setText(f"{self.s.ajustes['encabezado_copia'].strip()}\n\n{cuerpo}")
            self.ventana.toast.mostrar("Copiado con encabezado")

    def guardar(self):
        if not self.texto.toPlainText().strip():
            return
        nombre = "_".join(x for x in (self.cliente(), date.today().strftime("%Y-%m-%d"), "audios") if x)
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar texto",
                                              str(Path(self.s.ajustes["carpeta_salida"]) / f"{nombre}.txt"),
                                              "Texto (*.txt)")
        if ruta:
            Path(ruta).write_text(self.texto.toPlainText() + "\n", encoding="utf-8")
            self.ventana.toast.mostrar("Guardado")
            self.s.info(f"Guardado: {ruta}")

    def nuevo(self):
        if self.trabajando():
            return
        self.entrada.vaciar()
        self.resultados.clear()
        self.texto.clear()
        self.info_resultado.setText("")


# =========================================================================================

class PestanaSubtitulos(PestanaTrabajo):
    modelo_clave = "modelo_subtitulos"
    con_palabras = True

    def __init__(self, ventana):
        super().__init__(ventana, "Subtítulos",
                         "Sacale el SRT a un video propio o de un link.",
                         "Arrastrá videos o audios acá",
                         "El .srt se guarda al lado del archivo original, con el mismo nombre.")
        self.entrada.cola.currentItemChanged.connect(self._mostrar_seleccion)
        self.s.ajustes_cambiaron.connect(self.cargar_presets)

    def opciones_extra(self, capa):
        self.campo_contexto = QPlainTextEdit()
        self.campo_contexto.setPlaceholderText("Nombres, términos o temas de este video que no están en el perfil "
                                               "del cliente.")
        self.campo_contexto.setFixedHeight(70)
        capa.addWidget(Plegable("Contexto adicional", self.campo_contexto))

        fila = QHBoxLayout()
        fila.addWidget(etiqueta("Formato"))
        self.combo_preset = QComboBox()
        self.combo_preset.setToolTip("Los valores de cada formato se editan en Ajustes")
        self.combo_preset.currentTextChanged.connect(self._preset_elegido)
        fila.addWidget(self.combo_preset, 1)
        fila.addSpacing(12)
        self.chk_srt = QCheckBox(".srt")
        self.chk_txt = QCheckBox(".txt")
        self.chk_palabras = QCheckBox("palabras (.json)")
        self.chk_palabras.setToolTip("Guarda un .words.json con el inicio y el fin de cada palabra, "
                                     "para animar texto en HyperFrames u otra herramienta.")
        self.chk_srt.setChecked(self.s.ajustes["salida_srt"])
        self.chk_txt.setChecked(self.s.ajustes["salida_txt"])
        self.chk_palabras.setChecked(bool(self.s.ajustes["exportar_palabras_json"]))
        for c, clave in ((self.chk_srt, "salida_srt"), (self.chk_txt, "salida_txt"),
                         (self.chk_palabras, "exportar_palabras_json")):
            c.toggled.connect(lambda v, k=clave: self._salida(k, v))
            fila.addWidget(c)
        capa.addLayout(fila)
        self.detalle_formato = etiqueta("", "ayuda")
        capa.addWidget(self.detalle_formato)
        self.cargar_presets()

    def cargar_presets(self):
        self.combo_preset.blockSignals(True)
        self.combo_preset.clear()
        self.combo_preset.addItems(list(self.s.ajustes.presets()))
        self.combo_preset.setCurrentText(self.s.ajustes["preset_subtitulos"])
        self.combo_preset.blockSignals(False)
        self._mostrar_formato()

    def _preset_elegido(self, nombre):
        presets = self.s.ajustes.presets()
        if nombre in presets:
            self.s.ajustes.datos["preset_subtitulos"] = nombre
            self.s.ajustes["formato_subtitulos"] = dict(presets[nombre])
            self._mostrar_formato()

    def _mostrar_formato(self):
        f = self.s.ajustes["formato_subtitulos"]
        self.detalle_formato.setText(f"Hasta {f['max_caracteres']} caracteres por línea · "
                                     f"{f['max_lineas']} línea(s) · {f['max_duracion']:g} s por bloque")

    def _salida(self, clave, valor):
        self.s.ajustes[clave] = valor
        self._actualizar_botones()

    def contexto_extra(self):
        return self.campo_contexto.toPlainText()

    def armar_resultado(self, capa):
        cab = QHBoxLayout()
        cab.addWidget(etiqueta("Vista previa", "seccion"))
        cab.addStretch()
        self.info_resultado = etiqueta("", "ayuda")
        cab.addWidget(self.info_resultado)
        capa.addLayout(cab)
        self.vista = QPlainTextEdit()
        self.vista.setObjectName("mono")
        self.vista.setReadOnly(True)
        self.vista.setPlaceholderText("Acá vas a ver el SRT de lo que selecciones en la cola.")
        capa.addWidget(self.vista, 1)
        fila = QHBoxLayout()
        self.btn_carpeta = boton("Abrir carpeta", None, self.abrir_carpeta)
        self.btn_copiar = boton("Copiar SRT", None, self.copiar)
        fila.addWidget(self.btn_carpeta)
        fila.addWidget(self.btn_copiar)
        fila.addStretch()
        fila.addWidget(boton("Limpiar cola", "plano", self.nuevo))
        capa.addLayout(fila)
        self._seleccion = None

    def _actualizar_botones(self):
        super()._actualizar_botones()
        if hasattr(self, "chk_palabras") and not (self.chk_srt.isChecked() or self.chk_txt.isChecked()
                                                   or self.chk_palabras.isChecked()):
            self.btn_iniciar.setEnabled(False)
            self.btn_iniciar.setText("Elegí qué guardar")

    def procesar(self, fuente, ctx, avisar):
        formato = Formato.desde_dict(self.s.ajustes["formato_subtitulos"])
        resultado = transcribir_fuente(fuente, ctx, avisar)
        base = base_salida(fuente, self._cliente_trabajo, self.s.ajustes["carpeta_salida"])
        archivos, srt = guardar_subtitulos(resultado, formato, base, self._srt, self._txt, self._palabras_json)
        return {"srt": srt, "texto": resultado.texto, "archivos": [str(a) for a in archivos],
                "titulo": fuente.titulo, "es_url": fuente.es_url}

    def iniciar(self):
        # Se toman al empezar (el trabajo corre en otro hilo).
        self._cliente_trabajo = self.cliente()
        self._srt, self._txt = self.chk_srt.isChecked(), self.chk_txt.isChecked()
        self._palabras_json = self.chk_palabras.isChecked()
        super().iniciar()

    def al_listo(self, id_, r):
        for a in r["archivos"]:
            self.s.info(f"Guardado: {a}")
        self.s.historial.agregar(Entrada(texto=r["texto"], origen=[r["titulo"]], cliente=self._cliente_trabajo,
                                         tipo="subtitulos", archivos=r["archivos"]))
        self.ventana.historial_cambio()
        it = self.entrada.cola.por_id(id_)
        if it is not None:
            self.entrada.cola.setCurrentItem(it)
            self._mostrar(id_)

    def al_terminar(self, cancelado):
        if not cancelado and len(self.resultados):
            self.ventana.toast.mostrar("Subtítulos guardados")

    def _mostrar_seleccion(self, actual, _anterior):
        if actual is not None:
            self._mostrar(actual.data(ROL_ID))

    def _mostrar(self, id_):
        r = self.resultados.get(id_)
        self._seleccion = r
        if not r:
            self.vista.clear()
            self.info_resultado.setText("")
            return
        self.vista.setPlainText(r["srt"])
        bloques = r["srt"].count(" --> ")
        self.info_resultado.setText(f"{bloques} bloques · " + ", ".join(Path(a).name for a in r["archivos"]))

    def abrir_carpeta(self):
        if self._seleccion and self._seleccion["archivos"]:
            abrir_en_explorador(self._seleccion["archivos"][0], seleccionar=True)
        else:
            abrir_en_explorador(self.s.ajustes["carpeta_salida"])

    def copiar(self):
        if self._seleccion:
            QGuiApplication.clipboard().setText(self._seleccion["srt"])
            self.ventana.toast.mostrar("SRT copiado")

    def nuevo(self):
        if self.trabajando():
            return
        self.entrada.vaciar()
        self.resultados.clear()
        self.vista.clear()
        self.info_resultado.setText("")
