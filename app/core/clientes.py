"""Perfiles de cliente.

Compatibles con la app vieja: cada cliente es `<nombre>.txt` en la carpeta de clientes
(ese texto se manda al modelo como contexto) y `contexto_global.txt` se aplica a todos.
Los datos nuevos (glosario, idioma, notas) van en `<nombre>.json` al lado; si no existe,
el perfil funciona igual que antes.
"""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

GLOBAL = "contexto_global"
MAX_KEYWORDS = 100


@dataclass
class Perfil:
    nombre: str
    contexto: str = ""                       # el .txt de siempre
    glosario: list[str] = field(default_factory=list)  # nombres propios y términos
    idioma: str = ""                         # código ISO: es, en, pt... vacío = automático
    notas: str = ""                          # notas privadas, no se mandan al modelo


def nombre_valido(nombre: str) -> str:
    """Nombre de archivo seguro (como la app vieja: espacios -> _)."""
    nombre = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", nombre.strip()).replace(" ", "_")
    return nombre.strip("._")


class Clientes:
    def __init__(self, carpeta: str | Path):
        self.carpeta = Path(carpeta)

    def listar(self) -> list[str]:
        if not self.carpeta.is_dir():
            return []
        nombres = [p.stem for p in self.carpeta.glob("*.txt") if p.stem != GLOBAL]
        return sorted(nombres, key=str.lower)

    def cargar(self, nombre: str) -> Perfil:
        perfil = Perfil(nombre=nombre)
        txt = self.carpeta / f"{nombre}.txt"
        if txt.exists():
            perfil.contexto = txt.read_text(encoding="utf-8-sig").strip()
        meta = self.carpeta / f"{nombre}.json"
        if meta.exists():
            try:
                d = json.loads(meta.read_text(encoding="utf-8"))
                perfil.glosario = [str(t) for t in d.get("glosario", []) if str(t).strip()]
                perfil.idioma = str(d.get("idioma", ""))
                perfil.notas = str(d.get("notas", ""))
            except (OSError, json.JSONDecodeError):
                pass
        return perfil

    def guardar(self, perfil: Perfil, nombre_anterior: str | None = None) -> None:
        nombre = nombre_valido(perfil.nombre)
        if not nombre or nombre == GLOBAL:
            raise ValueError("Nombre de cliente no válido.")
        perfil.nombre = nombre
        self.carpeta.mkdir(parents=True, exist_ok=True)
        if nombre_anterior and nombre_anterior != nombre:
            if self.existe(nombre):
                raise ValueError(f"Ya existe un cliente llamado «{nombre}».")
            self.borrar(nombre_anterior)
        (self.carpeta / f"{nombre}.txt").write_text(perfil.contexto, encoding="utf-8")
        meta = {"glosario": perfil.glosario, "idioma": perfil.idioma, "notas": perfil.notas}
        (self.carpeta / f"{nombre}.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    def existe(self, nombre: str) -> bool:
        return (self.carpeta / f"{nombre}.txt").exists()

    def duplicar(self, nombre: str) -> str:
        perfil = self.cargar(nombre)
        n = 2
        while self.existe(f"{nombre}_copia{n if n > 2 else ''}"):
            n += 1
        perfil.nombre = f"{nombre}_copia{n if n > 2 else ''}"
        self.guardar(perfil)
        return perfil.nombre

    def borrar(self, nombre: str) -> None:
        for ext in (".txt", ".json"):
            (self.carpeta / f"{nombre}{ext}").unlink(missing_ok=True)

    def contexto_global(self) -> str:
        p = self.carpeta / f"{GLOBAL}.txt"
        return p.read_text(encoding="utf-8-sig").strip() if p.exists() else ""


def limpiar_keywords(terminos: list[str]) -> list[str]:
    """OpenAI exige una línea por término, sin < ni >."""
    vistos, salida = set(), []
    for t in terminos:
        t = re.sub(r"[<>\r\n]", " ", t).strip()
        if t and t.lower() not in vistos:
            vistos.add(t.lower())
            salida.append(t[:100])
    return salida[:MAX_KEYWORDS]


def armar_contexto(perfil: Perfil | None, global_ctx: str = "", extra: str = "",
                   max_caracteres: int | None = None) -> tuple[str, list[str]]:
    """Devuelve (prompt, keywords).

    El glosario va al final del prompt porque whisper-1 solo mira el final del texto.
    """
    partes = [global_ctx.strip()]
    keywords: list[str] = []
    if perfil:
        partes.append(perfil.contexto.strip())
        keywords = limpiar_keywords(perfil.glosario)
    if extra.strip():
        partes.append(extra.strip())
    if keywords:
        partes.append("Nombres y términos: " + ", ".join(keywords) + ".")
    prompt = "\n\n".join(p for p in partes if p)
    if max_caracteres and len(prompt) > max_caracteres:
        prompt = prompt[-max_caracteres:]
        prompt = prompt[prompt.find(" ") + 1:] if " " in prompt else prompt
    return prompt, keywords
