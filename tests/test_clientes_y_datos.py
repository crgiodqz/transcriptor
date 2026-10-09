from app.core.ajustes import Ajustes
from app.core.clientes import Clientes, Perfil, armar_contexto, limpiar_keywords
from app.core.credenciales import leer_env
from app.core.historial import MAXIMO, Entrada, Historial


def test_lee_perfiles_de_la_app_vieja(tmp_path):
    (tmp_path / "ale_remax.txt").write_text("Inmobiliaria RE/MAX. Nombres: Alejandra.", encoding="utf-8")
    (tmp_path / "contexto_global.txt").write_text("Español rioplatense.", encoding="utf-8")
    c = Clientes(tmp_path)
    assert c.listar() == ["ale_remax"]
    perfil = c.cargar("ale_remax")
    assert perfil.contexto.startswith("Inmobiliaria")
    assert perfil.glosario == [] and perfil.idioma == ""
    prompt, kw = armar_contexto(perfil, c.contexto_global())
    assert prompt.startswith("Español rioplatense.")
    assert kw == []


def test_guardar_renombrar_duplicar_borrar(tmp_path):
    c = Clientes(tmp_path)
    c.guardar(Perfil("Juan Pérez", "ctx", ["Firu", "Sarid"], "es", "paga tarde"))
    assert c.listar() == ["Juan_Pérez"]
    copia = c.duplicar("Juan_Pérez")
    assert c.cargar(copia).glosario == ["Firu", "Sarid"]
    p = c.cargar("Juan_Pérez")
    p.nombre = "Juan"
    c.guardar(p, nombre_anterior="Juan_Pérez")
    assert set(c.listar()) == {"Juan", copia}
    c.borrar("Juan")
    assert c.listar() == [copia]
    # El .txt sigue siendo legible por la app vieja.
    assert (tmp_path / f"{copia}.txt").read_text(encoding="utf-8") == "ctx"


def test_glosario_al_final_del_prompt(tmp_path):
    perfil = Perfil("x", "contexto largo " * 100, ["Firu", "Sarid"])
    prompt, kw = armar_contexto(perfil, extra="video de mascotas", max_caracteres=200)
    assert len(prompt) <= 200
    assert prompt.endswith("Nombres y términos: Firu, Sarid.")
    assert kw == ["Firu", "Sarid"]


def test_limpiar_keywords():
    assert limpiar_keywords(["<b>Hola</b>", "hola", " ", "Dos\nlíneas"]) == ["b Hola /b", "hola", "Dos líneas"]


def test_ajustes_persisten(tmp_path):
    a = Ajustes(tmp_path / "a.json")
    a["navegador_cookies"] = "chrome"
    assert Ajustes(tmp_path / "a.json")["navegador_cookies"] == "chrome"
    assert "Vertical 9:16" in a.presets()


def test_ajustes_danados_no_rompen(tmp_path):
    (tmp_path / "a.json").write_text("{roto", encoding="utf-8")
    assert Ajustes(tmp_path / "a.json")["modelo_audio"] == "gpt-transcribe"


def test_leer_env_viejo(tmp_path):
    env = tmp_path / ".env"
    env.write_text('# comentario\nOPENAI_API_KEY="sk-abc123"\n', encoding="utf-8")
    assert leer_env(env) == "sk-abc123"
    assert leer_env(tmp_path / "no_existe") is None


def test_historial_guarda_las_ultimas_30(tmp_path):
    h = Historial(tmp_path / "h.json")
    for n in range(MAXIMO + 5):
        h.agregar(Entrada(texto=f"t{n}", origen=["a.opus"]))
    entradas = h.listar()
    assert len(entradas) == MAXIMO
    assert entradas[0].texto == f"t{MAXIMO + 4}"
