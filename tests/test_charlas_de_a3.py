"""Las charlas en que A3 se trabó (17/11, 28/11 y 11/12), de punta a punta (ERR-207, ERR-209).

Cada prueba repite los mensajes que escribieron, con pacientes inventados y con el modelo
leyendo mal justo donde se equivocó ese día.
"""
import pytest

from app import agent
from app.messages import PEDIDO_OFFER_REASK
from tests import simulador_charla as sim


def test_ok_a_la_direccion_es_un_si():
    """17/11 11:14: «ok» recibió «Todo bien, gracias…» y la misma pregunta."""
    c = sim.hasta_la_direccion()
    c.dice("ok", "off_topic", capta={})
    assert "médico solicitante" in c.ultimo and "Todo bien" not in c.ultimo


def test_ok_al_resumen_registra_la_orden():
    c = sim.hasta_el_resumen()
    c.dice("ok", "off_topic", capta={})
    assert len(c.ordenes) == 1


def test_el_segundo_paciente_no_hereda_la_fecha():
    """17/11 11:26: el modelo copió «Hoy» de la primera orden y la fecha no se preguntó."""
    c = sim.hasta_la_reoferta()
    c.dice("1")
    for dato in ("Trueno", "Canino", "Criollo", "Macho", "2 años"):
        c.dice(dato)
    c.dice("Luis Prueba", capta={"owner_name": "Luis Prueba", "sample_taken_date": "hoy"})
    assert "tomaron la muestra" in c.ultimo
    assert not c.datos.get("sample_taken_date")


def test_la_observacion_no_la_inventa_el_modelo():
    """17/11 12:48: «Coproscópico» saltó al resumen con «sin observaciones»."""
    c = sim.hasta_la_direccion()
    c.dice("si", "affirm")
    c.dice("Dra Prueba")
    sim.cargar_paciente(c)
    c.dice("Coproscópico", capta={"selected_tests": ["1702"], "observations": "sin observaciones"})
    assert "¿Agregamos otro análisis" in c.ultimo
    assert not c.datos.get("observations") and c.ordenes == []


def test_una_observacion_escrita_fuera_de_turno_se_conserva():
    c = sim.hasta_la_direccion()
    c.dice("si", "affirm")
    c.dice("Dra Prueba, la muestra viene refrigerada",
           capta={"requesting_doctor": "Dra Prueba", "observations": "Muestra refrigerada"})
    assert c.datos["observations"] == "Muestra refrigerada"


@pytest.mark.parametrize("senal", ["provides_requested_data", "negate", "cancel", "unclear", "another_order"])
@pytest.mark.parametrize("mensaje", [
    "No agregar mas ordenes", "no más órdenes", "eso es todo", "continuar con el pago", "pagar",
    "cancelar", "no, ninguna otra orden",
])
def test_se_puede_salir_de_la_orden_recien_abierta(mensaje, senal):
    """17/11 11:29: la orden nueva vacía no tenía salida, el bot pedía siempre el paciente."""
    for llegar in (sim.hasta_la_reoferta, _con_la_orden_vacia):
        c = llegar()
        c.dice(mensaje, senal, capta={"patient_name": mensaje} if senal == "provides_requested_data" else {})
        assert agent.PEDIDO_CLOSING_QUESTION in c.ultimo, c.ultimo
        assert len(c.ordenes) == 1
        c.dice("1", "unclear", capta={})
        assert [p["pago"] for p in c.pedidos_cerrados] == ["contraentrega"] and len(c.ordenes) == 1


def _con_la_orden_vacia():
    c = sim.hasta_la_reoferta()
    c.dice("1")
    assert "nombre del paciente" in c.ultimo
    return c


def test_un_no_pelado_al_paciente_repregunta_y_las_dos_opciones_sirven():
    for opcion, esperado in (("1", "creamos otra orden"), ("2", agent.PEDIDO_CLOSING_QUESTION)):
        c = _con_la_orden_vacia()
        c.dice("no", "negate", capta={})
        assert PEDIDO_OFFER_REASK in c.ultimo
        c.dice(opcion, "unclear", capta={})
        assert esperado in c.ultimo and len(c.ordenes) == 1


def test_contraentrega_con_la_orden_vacia_cierra_el_pedido():
    c = _con_la_orden_vacia()
    c.dice("contraentrega", "provides_requested_data", capta={})
    assert [p["pago"] for p in c.pedidos_cerrados] == ["contraentrega"] and len(c.ordenes) == 1


@pytest.mark.parametrize("nombre", ["Trueno", "Max", "Ninguno Pérez"])
def test_el_nombre_del_paciente_sigue_entrando(nombre):
    c = _con_la_orden_vacia()
    c.dice(nombre)
    assert c.datos["patient_name"] == nombre


@pytest.mark.parametrize("intencion", ["results", "accounting", "unknown"])
def test_un_numero_suelto_no_cambia_de_servicio(intencion):
    """17/11 11:32: «2» en medio de la orden saltó a consultar resultados."""
    c = _con_la_orden_vacia()
    c.dice("2", "provides_requested_data", capta={}, intencion=intencion)
    assert "nombre del paciente" in c.ultimo and c.sesion["intent_current"] == "route_scheduling"


def test_cancelar_la_unica_orden_y_despedirse():
    c = sim.hasta_la_oferta()
    c.dice("mejor esa no, borrala", "cancel", capta={})
    assert "no queda registrada" in c.ultimo
    c.dice("eso es todo", "farewell", capta={})
    assert agent.FAREWELL_REPLY in c.ultimo and c.ordenes == []


def test_la_reoferta_solo_ofrece_cambiar_lo_que_muestra():
    """17/11 12:50, 28/11 y reunión del 11/12 (10:46): «me preguntaba si quería cambiar el análisis»."""
    c = sim.hasta_la_reoferta()
    assert "(dirección o médico)" in c.ultimo and "análisis" not in c.ultimo.lower()


@pytest.mark.parametrize("mensaje", [
    "quiero agregar otro análisis", "agregar un examen más", "falta otro análisis",
])
def test_pedir_otro_analisis_en_el_resumen_no_registra_la_orden(mensaje):
    c = sim.hasta_el_resumen()
    c.dice(mensaje, "another_order", capta={})
    assert c.ordenes == []


@pytest.mark.parametrize("mensaje", ["otra orden para otro paciente", "tengo otro paciente", "nueva orden"])
def test_pedir_otra_orden_con_palabras_sigue_registrando_la_actual(mensaje):
    """ERR-117 (decisión del usuario, 15/08) no cambia."""
    c = sim.hasta_la_oferta()
    c.dice(mensaje, "another_order", capta={})
    assert len(c.ordenes) == 1 and c.ordenes[0]["patient_name"] == "Nube"


def test_saludar_no_cuenta_como_nit_equivocado():
    """17/11 12:11: «Hola» recibió «Ese dato no coincide con el registro»."""
    from unittest.mock import patch

    from app.enforcers import resultados
    campos = {resultados.PIDE_KEY: "nit"}
    with patch.object(resultados, "db") as base:
        base.get_client_by_id.return_value = sim.CLIENTE
        base.get_recent_messages.return_value = []
        texto = resultados._verificar({"client_id": "cli-A"}, campos, "Hola")
    assert "¿me confirmas el NIT?" in texto and "no coincide" not in texto
    assert not campos.get(resultados.INTENTOS_KEY)


@pytest.mark.parametrize("texto,numero", [
    ("el resultado de la A3-2026-045", "A3-2026-045"), ("a3 2026 45", "A3-2026-045"),
    ("A3-00042 porfa", "A3-00042"), ("hola", None),
])
def test_el_numero_de_orden_se_lee_entero(texto, numero):
    from app.results_lookup import order_number_in
    assert order_number_in(texto) == numero


def test_queda_registrado_como_se_entendio_cada_turno():
    c = sim.hasta_la_oferta()
    c.dice("1", "another_order", capta={})
    assert agent.lectura_del_turno() == {
        "fase": "fase_2_recogida_datos", "intencion": "route_scheduling", "senal": "affirm", "opcion_elegida": True}
