"""El número de WhatsApp dice qué veterinaria escribe (pedido de A3, reunión del 11/12)."""
from unittest.mock import MagicMock, patch

import pytest

from app import telefono_cliente
from tests import simulador_charla as sim
from tests.simulador_charla import CLIENTE, SENALES, Charla

OTRA = dict(CLIENTE, id="cli-B", clinic_name="Clínica Ejemplo", tax_id="900333444", phone="3009998877",
            address="Carrera 5 # 6-7")


def _al_menu(telefono="+57 300 111 2233", clientes=None, canal="whatsapp"):
    c = Charla(canal=canal, telefono=telefono, clientes=clientes)
    c.dice("Hola")
    return c


@pytest.mark.parametrize("senal", SENALES)
def test_el_numero_de_la_ficha_saltea_el_nit(senal):
    c = _al_menu()
    c.dice("1", senal, capta={}, intencion="unknown")
    assert "encontramos Veterinaria Prueba" in c.ultimo and "Calle 1 # 2-3" in c.ultimo and "NIT" not in c.ultimo
    assert c.sesion["client_id"] == "cli-A"
    c.dice("si", "affirm", capta={})
    assert "médico solicitante" in c.ultimo


def test_tambien_si_lo_pide_con_sus_palabras():
    c = _al_menu()
    c.dice("necesito programar una recogida", capta={})
    assert "encontramos Veterinaria Prueba" in c.ultimo


def test_un_numero_desconocido_pide_el_nit_y_queda_recordado_al_registrar():
    c = _al_menu(telefono="+573205556677")
    c.dice("1", capta={})
    assert c.ultimo.startswith("Claro, con gusto.") and "NIT" in c.ultimo
    c.dice(CLIENTE["tax_id"], "provides_client_identifier")
    assert c.telefonos == {}, "identificarse no alcanza: se recuerda con la primera orden"
    c.dice("si", "affirm")
    c.dice("Dra Prueba")
    sim.cargar_paciente(c)
    c.dice("1101", capta={"selected_tests": ["1101"]})
    for mensaje in ("2", "2"):
        c.dice(mensaje)
    c.dice("si", "affirm", capta={})
    assert len(c.ordenes) == 1 and c.telefonos == {"3205556677": "cli-A"}


def test_manda_la_ultima_veterinaria_que_uso_el_numero():
    c = _al_menu(clientes=[CLIENTE, OTRA])
    c.telefonos["3001112233"] = "cli-B"
    c.dice("1", capta={})
    assert "encontramos Clínica Ejemplo" in c.ultimo


def test_un_numero_de_dos_veterinarias_no_se_adivina():
    c = _al_menu(clientes=[CLIENTE, dict(OTRA, phone=CLIENTE["phone"])])
    c.dice("1", capta={})
    assert "NIT" in c.ultimo and c.sesion["client_id"] is None


def test_fuera_de_whatsapp_no_se_usa_el_numero():
    c = _al_menu(canal="telegram")
    c.dice("1", capta={})
    assert "NIT" in c.ultimo


def test_si_escribe_otra_veterinaria_manda_lo_que_escribe():
    c = _al_menu(clientes=[CLIENTE, OTRA])
    c.dice("programar para la clínica ejemplo", "provides_client_identifier", capta={"clinic_name": "Clínica Ejemplo"})
    assert c.sesion["client_id"] is None and "Clínica Ejemplo" in c.ultimo, "muestra lo que encontró y pregunta"
    c.dice("la 1", capta={})
    assert c.sesion["client_id"] == "cli-B"


def test_para_resultados_el_numero_no_alcanza():
    """Regla del usuario (28/10): los PDF salen solo con nombre y NIT escritos en el chat."""
    c = _al_menu()
    c.dice("2", intencion="results", capta={})
    assert c.sesion["client_id"] is None and "encontramos" not in c.ultimo


def test_si_la_tabla_no_existe_usa_la_ficha_y_si_todo_falla_pide_el_nit():
    tabla = MagicMock()
    tabla.cliente_guardado.side_effect = RuntimeError("sin tabla")
    tabla.telefonos_de_clientes.return_value = [{"id": "cli-A", "phone": "300-111-2233"}]
    base = MagicMock()
    base.get_client_by_id.return_value = CLIENTE
    with patch.object(telefono_cliente, "telefonos_db", tabla), patch.object(telefono_cliente, "db", base):
        assert telefono_cliente.buscar("+573001112233") == CLIENTE
        tabla.telefonos_de_clientes.side_effect = RuntimeError("sin base")
        assert telefono_cliente.buscar("+573001112233") is None
        tabla.guardar.side_effect = RuntimeError("sin tabla")
        telefono_cliente.recordar("+573001112233", "cli-A")


def test_el_menu_de_bienvenida_da_siempre_la_misma_respuesta():
    """28/11: un «1» al menú recibió un mensaje distinto al de siempre."""
    for senal in SENALES:
        c = _al_menu(telefono="")
        c.dice("1", senal, capta={}, texto="(improvisado)", intencion="unknown")
        assert c.ultimo.startswith("Claro, con gusto. ¿Me compartes el NIT"), (senal, c.ultimo)
        c = _al_menu(telefono="")
        c.dice("3", senal, capta={}, texto="(improvisado)", intencion="unknown")
        assert "contabilidad" in c.ultimo and c.sesion["handoff_area"] == "contabilidad", (senal, c.ultimo)
