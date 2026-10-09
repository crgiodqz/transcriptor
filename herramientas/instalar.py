"""Instala la app ya empaquetada como un programa normal de Windows.

Copia dist/Transcriptor a %LOCALAPPDATA%\\Programs\\Transcriptor (no pide permisos de
administrador) y crea accesos directos en el Escritorio y en el menú Inicio.
Los ajustes, el historial y la API key no se tocan: viven en otro lado.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ORIGEN = RAIZ / "dist" / "Transcriptor"
DESTINO = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Programs" / "Transcriptor"


def carpeta_especial(nombre: str) -> Path:
    """Escritorio o menú Inicio, aunque estén en OneDrive o con otro nombre."""
    r = subprocess.run(["powershell", "-NoProfile", "-Command", f"[Environment]::GetFolderPath('{nombre}')"],
                       capture_output=True, text=True)
    return Path(r.stdout.strip())


def acceso_directo(lnk: Path, exe: Path):
    def q(p):  # comillas simples para PowerShell
        return "'" + str(p).replace("'", "''") + "'"
    comando = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({q(lnk)});"
               f"$s.TargetPath={q(exe)};$s.WorkingDirectory={q(exe.parent)};"
               f"$s.IconLocation={q(exe)};$s.Description='Transcriptor';$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", comando], check=True)


def main():
    if sys.platform != "win32":
        print("La instalación es solo para Windows.")
        return
    exe_origen = ORIGEN / "Transcriptor.exe"
    if not exe_origen.exists():
        print("No encuentro dist\\Transcriptor\\Transcriptor.exe. Primero tiene que terminar el empaquetado.")
        sys.exit(1)
    if DESTINO.exists():
        try:
            shutil.rmtree(DESTINO)
        except PermissionError:
            print("No pude reemplazar la versión instalada: cerrá el Transcriptor y volvé a correr crear_exe.bat.")
            sys.exit(1)
    shutil.copytree(ORIGEN, DESTINO)
    exe = DESTINO / "Transcriptor.exe"
    acceso_directo(carpeta_especial("Desktop") / "Transcriptor.lnk", exe)
    acceso_directo(carpeta_especial("Programs") / "Transcriptor.lnk", exe)
    print(f"  > Instalado en {DESTINO}")
    print("  > Accesos directos creados en el Escritorio y en el menú Inicio.")


if __name__ == "__main__":
    main()
