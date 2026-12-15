"""Los datos de cada informe salen del propio PDF (pedido de A3, reunión del 11/12): paciente,
propietario y orden se llenan solos en la carga en tanda, y el buscador los encuentra.

El PDF de prueba pone los rótulos y valores en las mismas posiciones que el informe que imprime
Anarvet (medidas en seis informes reales); los datos son inventados.
"""
import io
import re
from datetime import date
from unittest.mock import patch

import pytest

from app import datos_informe, vincular_resultado
from app.services import portal_db
from tests.test_informe_pdf import _pdf_con_texto

CLIENTE = "11111111-1111-1111-1111-111111111111"
RESULTADO = "33333333-3333-3333-3333-333333333333"


def _informe(paciente="Canela", propietario="Marta  Londoño", solicitud="20199999", extra=()) -> bytes:
    """Un informe como el de Anarvet: dos columnas de rótulo y valor, y abajo la tabla."""
    textos = [(54.7, 685.3, "Especie"), (132, 685, "Canino"), (325.4, 686, "Solicitud"), (436.6, 686.4, solicitud),
              (54, 672.6, "Paciente"), (131.3, 673, paciente), (325.4, 674.2, "Medico Veterinario"),
              (436.6, 674.2, "Dra. Prueba"), (54, 660.6, "Raza"), (131.3, 661, "COCKER"),
              (325.4, 647, "Veterinaria"), (436.6, 647.4, "Clinica de Prueba"),
              (53.3, 623, "Propietario"), (131.3, 623.4, propietario), (326.3, 621.6, "Fecha de Ingreso"),
              (436.6, 622, "09/12/2026"), (81, 596, "ANALISIS"), (230, 596, "RESULTADO"), *extra]
    cuerpo = "".join(f"BT /F1 9 Tf {x} {y} Td ({t}) Tj ET\n" for x, y, t in textos if t).encode("cp1252")
    objetos = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
               b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
               b"<</Length %d>>stream\n" % len(cuerpo) + cuerpo + b"\nendstream",
               b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>"]
    salida, posiciones = b"%PDF-1.4\n", []
    for numero, objeto in enumerate(objetos, 1):
        posiciones.append(len(salida))
        salida += b"%d 0 obj\n" % numero + objeto + b"\nendobj\n"
    xref = len(salida)
    salida += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % p for p in posiciones)
    return salida + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % xref


# ── Qué se lee del informe ───────────────────────────────────────────────────

def test_lee_paciente_propietario_solicitud_y_fecha():
    assert datos_informe.del_pdf(_informe()) == {
        "paciente": "Canela", "propietario": "Marta Londoño",  # sin el espacio doble de Anarvet
        "solicitud": "20199999", "ingreso": date(2026, 12, 9)}


@pytest.mark.parametrize("propietario", ["", ". .", ", ,"])
def test_sin_propietario_queda_vacio_y_no_toma_la_otra_columna(propietario):
    datos = datos_informe.del_pdf(_informe(propietario=propietario))
    assert datos["propietario"] is None and datos["paciente"] == "Canela"


def test_un_nombre_largo_no_se_mezcla_con_la_columna_de_al_lado():
    largo = "Rogelio Caicedo Buenaventura MAS-MWLE80NA-0NH"
    assert datos_informe.del_pdf(_informe(paciente=largo))["paciente"] == largo


def test_una_observacion_de_la_tabla_no_es_el_encabezado():
    datos = datos_informe.del_pdf(_informe(propietario="", extra=[(54, 500, "Propietario refiere vomito")]))
    assert datos["propietario"] is None


def test_un_pdf_de_otro_formato_no_se_adivina():
    vacio = {"paciente": None, "propietario": None, "solicitud": None, "ingreso": None}
    assert datos_informe.del_pdf(_pdf_con_texto("Paciente: Luna Propietario: Ana")) == vacio
    assert datos_informe.del_pdf(b"%PDF-1.4 roto") == vacio


@pytest.mark.parametrize("nombre, orden, paciente", [
    ("1109272279 Kookie.pdf", None, "Kookie"), ("1109272279 Kookie (1).pdf", None, "Kookie"),
    ("A3-2026-013 Luna.pdf", "A3-2026-013", "Luna"), ("A3_00042_Rocky.PDF", "A3-00042", "Rocky"),
    ("1109272279.pdf", None, None), (None, None, None)])
def test_respaldo_por_el_nombre_del_archivo(nombre, orden, paciente):
    assert datos_informe.del_archivo(nombre) == {"orden": orden, "paciente": paciente}


def test_la_orden_muestra_los_dos_numeros_para_encontrarla_con_cualquiera():
    assert datos_informe.numero("A3-2026-045", "20199999") == "A3-2026-045 · 20199999"
    assert datos_informe.numero(None, "20199999") == "20199999"
    assert datos_informe.numero("20199999", "20199999") == "20199999"
    assert datos_informe.numero("", None) is None


# ── La carga ─────────────────────────────────────────────────────────────────

def _subir(pdf, nombre="1209272279 Otro.pdf", ordenes=(), **campos):
    """Sube un informe como lo manda la carga en tanda y devuelve (fila guardada, ruta del PDF)."""
    from app.main import app

    app.config["TESTING"] = True
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["dashboard_authenticated"], sess["dashboard_username"] = True, "admin"
    with patch("app.dashboard_results.get_client_by_id", return_value={"id": CLIENTE, "tax_id": "900"}), \
         patch("app.dashboard_results.portal_db.get_request_by_order_number", return_value=None), \
         patch.object(vincular_resultado.estados_db, "ordenes_sin_resultado", return_value=list(ordenes)), \
         patch("app.dashboard_results.storage.upload_result_pdf", return_value="ruta.pdf") as subir, \
         patch("app.dashboard_results.portal_db.insert_lab_result", side_effect=lambda f: {"id": RESULTADO, **f}) as fila:
        respuesta = client.post("/resultados/subir", content_type="multipart/form-data", data={
            "client_id": CLIENTE, "respuesta": "json", "pdf": (io.BytesIO(pdf), nombre), **campos})
    assert respuesta.get_json() == {"subidos": 1, "errores": []}
    return fila.call_args.args[0], subir.call_args.args[1]


def _orden(creada="2026-12-09T15:00:00+00:00", propietario="Marta Londoño", **extra):
    return {"id": "o-45", "order_number": "A3-2026-045", "client_id": CLIENTE, "patient_name": "Canela",
            "owner_name": propietario, "status": "in_lab", "exam_type": "Hemograma", "created_at": creada, **extra}


def test_sin_escribir_nada_quedan_los_tres_datos():
    fila, ruta = _subir(_informe())
    assert (fila["patient_name"], fila["owner_name"], fila["order_number"]) == ("Canela", "Marta Londoño", "20199999")
    assert fila["request_id"] is None and ruta == "20199999"


def test_lo_que_la_persona_escribe_manda():
    fila, _ = _subir(_informe(), patient_name_0="Canela Prieta", owner_name_0="Ana")
    assert (fila["patient_name"], fila["owner_name"]) == ("Canela Prieta", "Ana")


def test_un_pdf_ilegible_toma_el_paciente_del_nombre_del_archivo():
    fila, _ = _subir(b"%PDF-1.4 escaneado", nombre="1209272280 Tomás.pdf")
    assert (fila["patient_name"], fila["owner_name"], fila["order_number"]) == ("Tomás", None, None)


def test_el_informe_de_una_orden_de_la_plataforma_queda_atado_y_con_los_dos_numeros():
    fila, ruta = _subir(_informe(), ordenes=[_orden()])
    assert fila["request_id"] == "o-45" and fila["order_number"] == "A3-2026-045 · 20199999"
    assert fila["exam_name"] == "Hemograma" and ruta == "A3-2026-045"


@pytest.mark.parametrize("orden", [
    _orden(propietario="Pedro Gómez"),            # otra mascota con el mismo nombre
    _orden(creada="2026-12-14T15:00:00+00:00"),   # la orden es posterior a la muestra de este informe
    _orden(creada="2026-11-12T15:00:00+00:00")])  # y esta, de casi un mes antes
def test_no_se_ata_a_la_orden_de_otra_muestra(orden):
    fila, _ = _subir(_informe(), ordenes=[orden])
    assert fila["request_id"] is None and fila["order_number"] == "20199999"


# ── El buscador ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("busca, guardado, encuentra", [
    ("londono", "Marta Londoño", True), ("MARTA LONDOÑO", "Marta  Londoño", True), ("maria", "Ana María", True),
    ("maría", "Maria", True), ("luna (2)", "Luna (2)", True), ("a.b", "axb", False), ("pedro", "Marta", False)])
def test_el_buscador_no_distingue_tildes_mayusculas_ni_espacios_dobles(busca, guardado, encuentra):
    assert bool(re.search(portal_db._patron(busca), guardado, re.IGNORECASE)) is encuentra


def test_la_veterinaria_busca_por_propietario_en_la_lista_y_en_el_zip():
    from app.main import app

    app.config["TESTING"] = True
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["portal_user_id"], sess["portal_client_id"] = "u-1", CLIENTE
    fila = {"id": RESULTADO, "client_id": CLIENTE, "order_number": "20199999", "patient_name": "Canela",
            "owner_name": "Marta Londoño", "published": True, "created_at": "2026-12-09T10:00:00"}
    with patch("app.portal.client_results.portal_db.list_lab_results", return_value=[fila]) as listar, \
         patch("app.portal.client_results.portal_db.count_unread_notifications", return_value=0):
        html = client.get("/portal/mis/resultados?owner=londono").get_data(as_text=True)
    assert listar.call_args.args[0]["owner"] == "londono"
    assert 'name="owner" value="londono"' in html and "Marta Londoño" in html and "20199999" in html
    assert "descargar?patient=&amp;owner=londono" in html  # el ZIP baja lo mismo que se ve
    assert "<th>Análisis</th>" not in html


# ── Los avisos ───────────────────────────────────────────────────────────────

def test_el_aviso_nombra_la_orden_de_la_veterinaria_y_al_propietario():
    from app import dashboard_results as dr
    from app.main import app

    resultado = {"id": RESULTADO, "client_id": CLIENTE, "request_id": "o-45", "patient_name": "Canela",
                 "owner_name": "Marta Londoño", "order_number": "A3-2026-045 · 20199999"}
    with app.test_request_context(), \
         patch.object(dr.portal_db, "publish_lab_result", return_value=resultado), \
         patch.object(dr.estados_db, "orden", return_value=_orden()), patch.object(dr.estados, "avanzar"), \
         patch.object(dr.portal_db, "insert_notification") as portal, \
         patch.object(dr.avisos_cliente, "por_chat") as chat:
        dr._publish_and_notify(resultado)
    assert portal.call_args.args[3] == "Orden A3-2026-045 — Propietario: Marta Londoño"
    assert "el resultado de Canela (orden A3-2026-045)" in chat.call_args.args[1]
