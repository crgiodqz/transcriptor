"""Punto de entrada: python -m app"""
import sys
import traceback


def main():
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication, QMessageBox

    from .core.rutas import RECURSOS
    from .ui.servicios import log
    from .ui.tema import QSS
    from .ui.ventana import Ventana

    app = QApplication(sys.argv)
    app.setApplicationName("Transcriptor")
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    icono = RECURSOS / "recursos" / "icono.ico"
    if icono.exists():
        app.setWindowIcon(QIcon(str(icono)))

    def error_no_previsto(tipo, valor, tb):
        detalle = "".join(traceback.format_exception(tipo, valor, tb))
        log.error("Error no previsto:\n" + detalle)
        QMessageBox.critical(None, "Error", "Ocurrió un error inesperado. El detalle quedó en el registro.\n\n"
                                            f"{valor}")
    sys.excepthook = error_no_previsto

    ventana = Ventana()
    ventana.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
