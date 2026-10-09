from app.core.subtitulos import Formato, a_srt, desplazar, repartir_lineas, resegmentar, tiempo_srt
from app.core.transcriptor import Palabra


def palabras_seguidas(texto: str, dur: float = 0.3, hueco: float = 0.05, inicio: float = 0.0):
    salida, t = [], inicio
    for w in texto.split():
        salida.append(Palabra(w, t, t + dur))
        t += dur + hueco
    return salida


def test_tiempo_srt():
    assert tiempo_srt(0) == "00:00:00,000"
    assert tiempo_srt(3661.5) == "01:01:01,500"
    assert tiempo_srt(59.9999) == "00:01:00,000"


def test_linea_corta_queda_en_una():
    assert repartir_lineas(["Hola", "mundo"], 42) == ["Hola mundo"]


def test_dos_lineas_equilibradas():
    lineas = repartir_lineas("esta es una frase bastante larga para una sola línea".split(), 30)
    assert len(lineas) == 2
    assert all(len(l) <= 30 for l in lineas)
    assert abs(len(lineas[0]) - len(lineas[1])) <= 10


def test_prefiere_cortar_en_coma():
    lineas = repartir_lineas("Bueno, lo que te quería contar es esto".split(), 32)
    assert lineas[0] == "Bueno,"


def test_respeta_limites_de_formato():
    texto = ("Hoy vamos a hablar de cómo mejorar las ventas de una inmobiliaria pequeña "
             "usando videos cortos en redes sociales y sin gastar una fortuna en publicidad paga")
    for formato in (Formato(42, 2, 6.0), Formato(22, 2, 3.0), Formato(18, 1, 2.0)):
        bloques = resegmentar(palabras_seguidas(texto), formato)
        for b in bloques:
            assert len(b.lineas) <= formato.max_lineas
            assert all(len(l) <= formato.max_caracteres for l in b.lineas)
            assert b.fin - b.inicio <= formato.max_duracion + 0.01
        # No se pierde ni se repite ninguna palabra.
        assert " ".join(" ".join(b.lineas) for b in bloques).split() == texto.split()


def test_corta_en_fin_de_frase_y_en_pausas():
    pal = palabras_seguidas("Hola a todos. Hoy hablamos")
    bloques = resegmentar(pal, Formato(42, 2, 6.0))
    assert bloques[0].lineas == ["Hola a todos."]
    pausa = palabras_seguidas("uno dos") + palabras_seguidas("tres cuatro", inicio=5.0)
    assert len(resegmentar(pausa, Formato(42, 2, 10.0))) == 2


def test_sin_superposiciones_y_duracion_minima():
    pal = [Palabra("Sí.", 0.0, 0.1), Palabra("No.", 0.5, 0.6), Palabra("Bueno.", 3.0, 3.2)]
    bloques = resegmentar(pal, Formato(42, 2, 6.0))
    for a, b in zip(bloques, bloques[1:]):
        assert a.fin <= b.inicio
    assert bloques[-1].fin - bloques[-1].inicio >= 0.79


def test_srt_bien_formado():
    srt = a_srt(resegmentar(palabras_seguidas("Hola mundo. Chau mundo."), Formato()))
    assert srt.startswith("1\n00:00:00,000 --> ")
    assert "\n\n2\n" in srt


def test_desplazar():
    assert desplazar([Palabra("a", 1, 2)], 600)[0].inicio == 601
