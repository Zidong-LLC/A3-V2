"""La pregunta abierta que ve el modelo, la espera corta y las marcas de caché (decisión 028)."""
import time
from unittest.mock import MagicMock, patch

import pytest

from app import espera, pregunta_abierta
from app.services import ai
from app.services.debounce import MessageDebouncer
from tests.test_coherencia_y_salidas import PASOS

# paso → un pedazo de la pregunta que tiene que ver el modelo
PREGUNTAS = {
    "direccion": "dirección de retiro", "medico": "médico", "paciente": "paciente", "especie": "especie",
    "raza": "raza", "sexo": "macho o hembra", "edad": "edad", "propietario": "propietario", "fecha": "muestra",
    "analisis": "análisis", "oferta": "¿Agregamos otro análisis", "observacion": "observaci",
    "resumen": "¿Confirmas estos datos?", "otra_orden": "otra orden", "pago": "pag",
    "reoferta": "orden anterior",
}


@pytest.mark.parametrize("paso", PREGUNTAS)
def test_el_modelo_recibe_la_pregunta_que_esta_abierta(paso):
    c = PASOS[paso][0]()
    bloque = pregunta_abierta.describir(c.sesion, c.datos, c.mensajes)
    assert bloque and PREGUNTAS[paso].lower() in bloque.split("\nCómo leer")[0].lower()


def test_sin_pregunta_no_hay_bloque():
    assert pregunta_abierta.describir({"intent_current": "unknown"}, {}, []) is None


def test_la_pregunta_va_despues_del_historial_y_pegada_al_mensaje():
    cliente = MagicMock()
    cliente.chat.completions.create.side_effect = RuntimeError("no se llama de verdad")
    sesion = {"captured_fields": {}, "phase_current": "fase_2_recogida_datos", "_pregunta_abierta": "PREGUNTA ABIERTA: x"}
    with patch.object(ai, "_client", cliente), pytest.raises(Exception):
        ai.generate_turn(sesion, [{"role": "bot", "content": "¿Cuál es la raza?"}], "Persa")
    mensajes = cliente.chat.completions.create.call_args.kwargs["messages"]
    assert mensajes[-1]["role"] == "user" and "Persa" in str(mensajes[-1]["content"])
    assert mensajes[-2]["content"] == "PREGUNTA ABIERTA: x"


def test_solo_se_marca_el_prompt_fijo_con_los_modelos_que_lo_piden():
    with patch.object(ai, "_CON_MARCAS", True):
        assert ai._fijo("x")["content"][0]["prompt_cache_breakpoint"] == {"mode": "explicit"}
    with patch.object(ai, "_CON_MARCAS", False):
        assert ai._fijo("x")["content"] == "x"


OPCIONES = "¿Agregamos otro análisis?\n\n1. Agregar otro análisis\n2. Dejarla así"


@pytest.mark.parametrize("texto,ultimo,corta", (
    ("2", {"role": "bot", "content": OPCIONES}, True),
    (" 1 ", {"role": "bot", "content": OPCIONES}, True),
    ("3", {"role": "bot", "content": OPCIONES}, False),              # no es una de las opciones
    ("5", {"role": "bot", "content": "¿Qué edad tiene?"}, False),    # puede faltar «años»
    ("1101", {"role": "bot", "content": OPCIONES}, False),
    ("Persa", {"role": "bot", "content": OPCIONES}, False),
    ("2", {"role": "user", "content": OPCIONES}, False),
))
def test_la_espera_es_corta_solo_para_una_opcion_que_el_bot_mostro(texto, ultimo, corta):
    with patch.object(espera, "db", MagicMock(get_recent_messages=MagicMock(return_value=[ultimo]))):
        assert (espera.espera_corta("w1", texto) is not None) is corta


def test_si_la_base_falla_se_espera_lo_de_siempre():
    with patch.object(espera, "db", MagicMock(get_recent_messages=MagicMock(side_effect=RuntimeError))):
        assert espera.espera_corta("w1", "1") is None


def _hasta_que(condicion, tope=3.0):
    fin = time.monotonic() + tope
    while not condicion() and time.monotonic() < fin:
        time.sleep(0.01)
    return condicion()


def test_la_opcion_sale_rapido_y_el_texto_espera():
    got, d = [], MessageDebouncer(window_seconds=30)
    d.submit("c1", "hola", lambda t: got.append(("c1", t)))
    d.submit("c2", "2", lambda t: got.append(("c2", t)), window=0.02)
    assert _hasta_que(lambda: got)
    assert got == [("c2", "2")]


def test_un_numero_que_llega_en_medio_de_una_rafaga_no_la_corta():
    got, d = [], MessageDebouncer(window_seconds=0.3)
    d.submit("c1", "me equivoqué", got.append)
    d.submit("c1", "2", got.append, window=0.01)
    time.sleep(0.1)
    assert got == []
    assert _hasta_que(lambda: got) and got == ["me equivoqué\n2"]


def test_con_un_turno_en_curso_no_se_acorta_y_un_error_lo_libera():
    d = MessageDebouncer(window_seconds=0.4)
    d._en_curso.add("c1")
    got = []
    d.submit("c1", "2", got.append, window=0.01)
    time.sleep(0.1)
    assert got == []
    assert _hasta_que(lambda: got)
    d.submit("c2", "1", lambda _t: 1 / 0, window=0.01)
    assert _hasta_que(lambda: not d._buffers and not d._en_curso)
