"""Tema oscuro y sobrio."""

C = {
    "fondo": "#141519",
    "panel": "#1c1d22",
    "panel2": "#24262d",
    "borde": "#2e3038",
    "borde_fuerte": "#3a3d47",
    "texto": "#e7e7ea",
    "suave": "#9a9caa",
    "tenue": "#6c6e7a",
    "acento": "#7aa2ff",
    "acento_hover": "#93b4ff",
    "acento_texto": "#0f1320",
    "ok": "#5fcf8f",
    "error": "#ff7a7a",
    "aviso": "#f2c25c",
}

QSS = f"""
* {{
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 10pt;
    color: {C['texto']};
}}
QMainWindow, QWidget#raiz {{ background: {C['fondo']}; }}
QWidget#pagina {{ background: {C['fondo']}; }}
QToolTip {{ background: {C['panel2']}; color: {C['texto']}; border: 1px solid {C['borde']}; padding: 6px; }}

/* Barra lateral */
QWidget#lateral {{ background: {C['panel']}; border-right: 1px solid {C['borde']}; }}
QLabel#marca {{ font-size: 13pt; font-weight: 600; padding: 4px 6px 18px 6px; }}
QPushButton#nav {{
    text-align: left; padding: 10px 14px; border: none; border-radius: 8px;
    background: transparent; color: {C['suave']}; font-size: 10.5pt;
}}
QPushButton#nav:hover {{ background: {C['panel2']}; color: {C['texto']}; }}
QPushButton#nav:checked {{ background: {C['panel2']}; color: {C['texto']}; font-weight: 600; }}
QLabel#seccion_lateral {{ color: {C['tenue']}; font-size: 8.5pt; padding: 14px 14px 4px 14px; letter-spacing: 1px; }}

/* Títulos */
QLabel#titulo {{ font-size: 17pt; font-weight: 600; }}
QLabel#subtitulo {{ color: {C['suave']}; }}
QLabel#etiqueta {{ color: {C['suave']}; font-size: 9pt; }}
QLabel#ayuda {{ color: {C['tenue']}; font-size: 9pt; }}
QLabel#seccion {{ font-size: 11pt; font-weight: 600; }}

/* Tarjetas */
QFrame#tarjeta {{ background: {C['panel']}; border: 1px solid {C['borde']}; border-radius: 12px; }}

/* Zona de arrastre */
QFrame#zona {{
    background: {C['panel']}; border: 2px dashed {C['borde_fuerte']}; border-radius: 14px;
}}
QFrame#zona[activa="true"] {{ border-color: {C['acento']}; background: #1d2333; }}
QLabel#zona_titulo {{ font-size: 12pt; font-weight: 600; }}

/* Campos */
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: {C['panel2']}; border: 1px solid {C['borde']}; border-radius: 8px;
    padding: 7px 10px; selection-background-color: {C['acento']}; selection-color: {C['acento_texto']};
}}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QComboBox:focus {{ border-color: {C['acento']}; }}
QPlainTextEdit#resultado {{ font-size: 10.5pt; padding: 14px; background: {C['panel']}; }}
QPlainTextEdit#mono {{ font-family: "Cascadia Mono", "Consolas", monospace; font-size: 9.5pt;
    padding: 12px; background: {C['panel']}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{ background: {C['panel2']}; border: 1px solid {C['borde']};
    selection-background-color: {C['borde_fuerte']}; outline: none; padding: 4px; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0; }}

/* Botones */
QPushButton {{
    background: {C['panel2']}; border: 1px solid {C['borde']}; border-radius: 8px; padding: 8px 14px;
}}
QPushButton:hover {{ border-color: {C['borde_fuerte']}; background: #2b2d35; }}
QPushButton:pressed {{ background: {C['borde']}; }}
QPushButton:disabled {{ color: {C['tenue']}; background: {C['panel']}; }}
QPushButton#primario {{
    background: {C['acento']}; color: {C['acento_texto']}; border: none; font-weight: 600; padding: 10px 22px;
}}
QPushButton#primario:hover {{ background: {C['acento_hover']}; }}
QPushButton#primario:disabled {{ background: #3a4560; color: #8090b0; }}
QPushButton#plano {{ background: transparent; border: none; color: {C['suave']}; padding: 6px 8px; }}
QPushButton#plano:hover {{ color: {C['texto']}; }}
QPushButton#peligro:hover {{ border-color: {C['error']}; color: {C['error']}; }}
QToolButton#plegable {{ background: transparent; border: none; color: {C['suave']}; padding: 4px 0; }}
QToolButton#plegable:hover {{ color: {C['texto']}; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid {C['borde_fuerte']};
    background: {C['panel2']}; }}
QCheckBox::indicator:checked {{ background: {C['acento']}; border-color: {C['acento']}; }}

/* Listas */
QListWidget {{ background: {C['panel']}; border: 1px solid {C['borde']}; border-radius: 10px; padding: 4px;
    outline: none; }}
QListWidget::item {{ border-radius: 8px; padding: 8px; }}
QListWidget::item:selected {{ background: {C['panel2']}; color: {C['texto']}; }}
QListWidget::item:hover {{ background: #202229; }}

QProgressBar {{ background: {C['panel2']}; border: none; border-radius: 3px; height: 6px; text-align: center; }}
QProgressBar::chunk {{ background: {C['acento']}; border-radius: 3px; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {C['borde_fuerte']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar:horizontal {{ height: 0; }}

QSlider::groove:horizontal {{ height: 4px; background: {C['panel2']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {C['acento']}; width: 14px; margin: -6px 0; border-radius: 7px; }}

QSplitter::handle {{ background: {C['fondo']}; }}

/* Panel de registro */
QFrame#registro {{ background: {C['panel']}; border-top: 1px solid {C['borde']}; }}
QPlainTextEdit#registro_texto {{ background: {C['panel']}; border: none; font-family: "Cascadia Mono",
    "Consolas", monospace; font-size: 9pt; color: {C['suave']}; }}
QWidget#barra_estado {{ background: {C['panel']}; border-top: 1px solid {C['borde']}; }}
QLabel#estado {{ color: {C['suave']}; font-size: 9pt; }}

/* Avisos */
QFrame#aviso {{ background: #232a3d; border: 1px solid #34406a; border-radius: 10px; }}
QFrame#aviso_error {{ background: #3a2226; border: 1px solid #6a3440; border-radius: 10px; }}
QLabel#toast {{ background: {C['panel2']}; border: 1px solid {C['borde_fuerte']}; border-radius: 10px;
    padding: 10px 18px; }}
"""
