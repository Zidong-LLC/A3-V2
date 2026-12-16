"""Elegir un número hace lo que dice esa opción, lea lo que lea el modelo (ERR-207, ERR-209).

El 17/11 y el 11/12 A3 eligió «1. Agregar otro análisis» y el bot registró la orden y pidió el
nombre de otro paciente: el número se convertía en una frase y el modelo tenía que adivinar qué
quería decir. Acá cada opción de cada pregunta se prueba contra las 14 intenciones que el modelo
puede emitir: el resultado tiene que ser siempre el mismo, y al modelo ni se le pregunta.
"""
import pytest

from app import agent, opciones_cerradas
from app.messages import PEDIDO_OFFER_REASK
from tests import simulador_charla as sim
from tests.simulador_charla import SENALES


def _repregunta_del_pedido():
    c = sim.con_una_orden()
    c.dice("si", "affirm", capta={})
    assert PEDIDO_OFFER_REASK in c.ultimo
    return c


def _pide_que_analisis(c):
    assert "¿Qué análisis quieres agregar" in c.ultimo
    assert c.ordenes == [], "la orden no se registra: el cliente quiere agregarle algo"
    assert c.datos["selected_tests"] == ["1101"] and c.datos["patient_name"] == "Nube"


def _pregunta_la_observacion(c):
    assert opciones_cerradas.OBSERVACION_PREGUNTA in c.ultimo
    assert c.ordenes == [] and c.datos["selected_tests"] == ["1101"]


def _pide_el_texto_de_la_observacion(c):
    assert "¿Qué observación" in c.ultimo
    assert not c.datos.get("observations"), "la respuesta «1» no es la observación"
    assert c.ordenes == []


def _muestra_el_resumen(c):
    assert "¿Confirmas estos datos?" in c.ultimo
    assert c.datos["observations"] == "sin observaciones" and c.ordenes == []


def _abre_otra_orden(c):
    assert "creamos otra orden" in c.ultimo and len(c.ordenes) == 1
    assert c.pedido and not c.pedidos_cerrados, "el pedido sigue abierto para colgarle la orden nueva"


def _pide_el_pago(c):
    assert agent.PEDIDO_CLOSING_QUESTION in c.ultimo
    assert len(c.ordenes) == 1 and not c.pedidos_cerrados


def _cierra_con(pago):
    def revisar(c):
        assert "cerramos el pedido" in c.ultimo and len(c.ordenes) == 1
        assert [p["pago"] for p in c.pedidos_cerrados] == [pago]
    return revisar


def _pide(texto, vacio=None):
    def revisar(c):
        assert texto in c.ultimo and len(c.ordenes) == 1
        if vacio:
            assert not c.datos.get(vacio)
    return revisar


# (nombre, cómo se llega, opción, qué tiene que pasar)
CASOS = [
    ("agregar análisis", sim.hasta_la_oferta, "1", _pide_que_analisis),
    ("dejarla así", sim.hasta_la_oferta, "2", _pregunta_la_observacion),
    ("dejar observación", sim.hasta_la_observacion, "1", _pide_el_texto_de_la_observacion),
    ("sin observaciones", sim.hasta_la_observacion, "2", _muestra_el_resumen),
    ("otra orden", sim.con_una_orden, "1", _abre_otra_orden),
    ("continuar con el pago", sim.con_una_orden, "2", _pide_el_pago),
    ("otra orden tras repreguntar", _repregunta_del_pedido, "1", _abre_otra_orden),
    ("pago tras repreguntar", _repregunta_del_pedido, "2", _pide_el_pago),
    ("contraentrega", sim.hasta_el_pago, "1", _cierra_con("contraentrega")),
    ("pago en línea", sim.hasta_el_pago, "2", _cierra_con("pago_linea")),
    ("confirmar heredados", sim.hasta_la_reoferta, "1", _pide("¿Cuál es el nombre del paciente?")),
    ("cambiar dirección", sim.hasta_la_reoferta, "2", _pide("¿Cuál es la dirección de retiro?", "pickup_address")),
    ("cambiar médico", sim.hasta_la_reoferta, "3", _pide("¿Cuál es el médico solicitante?", "requesting_doctor")),
]


@pytest.mark.parametrize("senal", SENALES)
@pytest.mark.parametrize("nombre,llegar,opcion,revisar", CASOS, ids=[c[0] for c in CASOS])
def test_la_opcion_hace_lo_que_dice(nombre, llegar, opcion, revisar, senal):
    c = llegar()
    consultas = c.consultas_al_modelo
    c.dice(opcion, senal, capta={}, texto="(lo que improvise el modelo)")
    revisar(c)
    assert "improvise" not in c.ultimo
    assert c.consultas_al_modelo == consultas, "una opción elegida no se le pregunta al modelo"


@pytest.mark.parametrize("intencion", ["results", "accounting", "unknown", "new_client"])
@pytest.mark.parametrize("nombre,llegar,opcion,revisar", CASOS, ids=[c[0] for c in CASOS])
def test_la_opcion_no_salta_a_otro_servicio(nombre, llegar, opcion, revisar, intencion):
    c = llegar()
    c.dice(opcion, "unclear", capta={}, intencion=intencion)
    revisar(c)


@pytest.mark.parametrize("escrito", [
    "1", " 1. ", "1)", "opción 1", "la 1", "uno", "la uno", "la primera", "primera opción", "1️⃣",
    "Agregar otro análisis", "1. Agregar otro análisis", "agregar otro analisis", "1 por favor",
])
def test_formas_de_escribir_la_misma_opcion(escrito):
    c = sim.hasta_la_oferta()
    c.dice(escrito, "another_order", capta={})
    _pide_que_analisis(c)


@pytest.mark.parametrize("escrito", ["dos", "la segunda", "Dejarla así", "2. dejarla asi", "2 gracias"])
def test_formas_de_escribir_la_segunda(escrito):
    c = sim.hasta_la_oferta()
    c.dice(escrito, "another_order", capta={})
    _pregunta_la_observacion(c)


@pytest.mark.parametrize("llegar,pregunta", [
    (sim.hasta_la_oferta, "¿Agregamos otro análisis"), (sim.hasta_la_observacion, "observación"),
    (sim.con_una_orden, "otra orden"), (sim.hasta_el_pago, "¿Cómo prefieres el pago?"),
])
@pytest.mark.parametrize("numero", ["7", "0", "la 8"])
def test_un_numero_que_no_esta_en_la_lista_repregunta_con_las_opciones(llegar, pregunta, numero):
    """Regla del usuario (29/10): una respuesta corta que no se entiende se repregunta."""
    c = llegar()
    antes, ordenes = dict(c.datos), len(c.ordenes)
    c.dice(numero, "another_order", capta={}, intencion="results")
    assert pregunta in c.ultimo and "\n1. " in c.ultimo and "\n2. " in c.ultimo
    assert len(c.ordenes) == ordenes and not c.pedidos_cerrados
    assert c.datos.get("patient_name") == antes.get("patient_name")
    # La repregunta vuelve a dejar las opciones vivas: la siguiente respuesta se entiende.
    assert c.datos[opciones_cerradas.CLAVE] == antes[opciones_cerradas.CLAVE]


def test_la_observacion_que_escribe_el_cliente_se_guarda_tal_cual():
    c = sim.hasta_la_observacion()
    c.dice("1", "another_order", capta={})
    # El modelo no la captó (o la leyó como otra cosa): igual queda escrita.
    c.dice("Viene en ayunas, muestra refrigerada", "another_order", capta={})
    assert c.datos["observations"] == "Viene en ayunas, muestra refrigerada"
    assert "¿Confirmas estos datos?" in c.ultimo and "Viene en ayunas" in c.ultimo
    assert c.ordenes == []


def test_una_orden_entera_contestando_solo_con_numeros():
    """El camino completo que A3 no pudo terminar, con el modelo equivocándose siempre."""
    c = sim.hasta_la_oferta()
    c.dice("1", "another_order", capta={})
    c.dice("1701", "another_order", capta={})
    assert c.datos["selected_tests"] == ["1101", "1701"]
    c.dice("2", "another_order", capta={})
    c.dice("2", "another_order", capta={})
    assert "¿Confirmas estos datos?" in c.ultimo
    c.dice("si", "affirm", capta={})
    assert [o["selected_tests"] for o in c.ordenes] == [["1101", "1701"]]
    c.dice("1", "cancel", capta={})
    c.dice("1", "another_order", capta={})
    sim.cargar_paciente(c, "Trueno", fecha="Ayer", propietario="Luis Prueba")
    c.dice("1702", capta={"selected_tests": ["1702"]})
    c.dice("2", "correction", capta={})
    c.dice("2", "correction", capta={})
    c.dice("si", "affirm", capta={})
    assert [(o["patient_name"], o["selected_tests"], o["sample_taken_date"]) for o in c.ordenes] == [
        ("Nube", ["1101", "1701"], "Hoy"), ("Trueno", ["1702"], "Ayer")]
    c.dice("2", "another_order", capta={})
    c.dice("2", "another_order", capta={})
    assert [p["pago"] for p in c.pedidos_cerrados] == ["pago_linea"]
