"""Etapas automáticas (decisión 018, 2026-12-11; desde la 024 se ven cuatro).

A3: «no tiene mucha utilidad cambiar el estado de la orden manualmente donde hay 9 posibles
estados, con más de 250 órdenes al día». Ahora: Programada → Recogida → En laboratorio →
Resultado en línea, movidas por el mensajero, Anarvet y la carga del PDF. Qué se ve en cada
pantalla lo prueba tests/test_cuatro_etapas.py.
"""
from unittest.mock import MagicMock, patch

import pytest

from app import avisos_cliente, estados, estados_anarvet as ea, pago_alegra, vincular_resultado

CLI, OTRO = "cli-1", "cli-2"
MAPA = {CLI: ["909"], OTRO: ["593"]}


def _orden(i="o1", paciente="Kira", cliente=CLI, estado="assigned", dueño="Ana Pérez", creada="2026-12-09T15:00:00+00:00"):
    return {"id": i, "order_number": f"A3-2026-{i}", "client_id": cliente, "patient_name": paciente,
            "owner_name": dueño, "status": estado, "created_at": creada}


def _informe(codigo="20107519", mascota="KIRA", cod="909", fecha="2026-12-10", analitos=10, validados=10, dueño="Ana  Perez"):
    return {"codigo": codigo, "fecha_solicitud": fecha, "cod_cliente": cod, "mascota": mascota,
            "nombre_propietario": dueño, "analitos": analitos, "analitos_validados": validados}


# ── estados: una sola lista y solo hacia adelante ────────────────────────────

def test_las_cuatro_etapas_con_sus_nombres():
    assert [estados.ETIQUETAS[e] for e in estados.RECORRIDO] == [
        "Programada", "Recogida", "En laboratorio", "Resultado en línea"]


@pytest.mark.parametrize("actual, nuevo, esperado", [
    ("assigned", "picked_up", True), ("picked_up", "in_lab", True), ("in_lab", "picked_up", False),
    ("sent", "processed", False), ("cancelled", "sent", False), ("on_route", "picked_up", True),
    ("received", "in_lab", True), ("assigned", "assigned", False)])
def test_solo_avanza(actual, nuevo, esperado):
    assert estados.es_avance(actual, nuevo) is esperado


def test_el_selector_trae_las_cuatro_etapas_y_cancelada():
    assert [o["label"] for o in estados.opciones()] == [
        "Programada", "Recogida", "En laboratorio", "Resultado en línea", "Cancelada"]


def test_avanzar_deja_historial_y_avisa_al_recoger():
    with patch.object(estados.db, "update_request") as act, patch.object(estados.db, "create_request_event") as ev, \
         patch("app.avisos_cliente.muestra_recogida") as aviso:
        assert estados.avanzar(_orden(), "in_lab", "Anarvet", {"anarvet_codigo": "1"}) is True
    act.assert_called_once_with("o1", {"status": "in_lab"})
    assert ev.call_args.args[2]["status_label"] == "En laboratorio" and ev.call_args.args[2]["updated_by"] == "Anarvet"
    aviso.assert_called_once()  # pasó por «Recogida» aunque saltó directo a «En laboratorio»


def test_avanzar_dentro_del_laboratorio_no_repite_el_aviso_de_recogida():
    with patch.object(estados.db, "update_request"), patch.object(estados.db, "create_request_event"), \
         patch("app.avisos_cliente.muestra_recogida") as aviso:
        estados.avanzar(_orden(estado="in_lab"), "processed", "Anarvet")
    aviso.assert_not_called()


def test_retroceder_no_toca_nada():
    with patch.object(estados.db, "update_request") as act:
        assert estados.avanzar(_orden(estado="processed"), "in_lab", "Anarvet") is False
    act.assert_not_called()


# ── Anarvet → etapas ─────────────────────────────────────────────────────────

def test_cruza_por_veterinaria_paciente_y_fecha_sin_tildes_ni_mayusculas():
    pares = ea.cruzar([_orden(paciente="Kíra ")], [_informe()], MAPA)
    assert [(o["id"], i["codigo"]) for o, i in pares] == [("o1", "20107519")]


@pytest.mark.parametrize("informe", [
    _informe(cod="593"),                      # otra veterinaria
    _informe(mascota="Luna"),                 # otro paciente
    _informe(fecha="2026-12-25"),             # fuera de los 10 días
    _informe(fecha="2026-12-01"),             # antes de la orden
    _informe(dueño="Carlos Gómez"),           # otro propietario
])
def test_no_cruza_lo_que_no_es(informe):
    assert ea.cruzar([_orden()], [informe], MAPA) == []


def test_una_solicitud_que_calza_con_dos_ordenes_no_mueve_ninguna():
    ordenes = [_orden("o1"), _orden("o2")]
    assert ea.cruzar(ordenes, [_informe()], MAPA) == []


def test_validado_completo_se_guarda_aparte_aunque_se_vea_igual():
    assert ea.etapa(_informe(analitos=10, validados=10)) == "processed"
    assert ea.etapa(_informe(analitos=10, validados=7)) == "in_lab"


def test_aplicar_avanza_con_la_etapa_de_anarvet():
    with patch.object(ea.estados_db, "ordenes_abiertas", return_value=[_orden()]), \
         patch.object(ea.estados_db, "mapa_clientes", return_value=MAPA), \
         patch.object(ea.estados_db, "informes_anarvet", return_value=[_informe(validados=4)]) as leer, \
         patch.object(ea.estados, "avanzar", return_value=True) as avanzar:
        r = ea.aplicar()
    assert r == {"ordenes": 1, "cruzadas": 1, "avanzadas": 1}
    assert leer.call_args.args[0] == ["909"]
    assert avanzar.call_args.args[1] == "in_lab" and avanzar.call_args.args[2] == "Anarvet"


def test_aplicar_nunca_lanza():
    with patch.object(ea.estados_db, "ordenes_abiertas", side_effect=RuntimeError("base caída")):
        assert "error" in ea.aplicar()


# ── El PDF se ata solo a su orden ────────────────────────────────────────────

@pytest.mark.parametrize("texto, esperado", [("1109272279 Kookie", "kookie"), ("Kíra", "kira"), ("123", "")])
def test_paciente_sin_el_numero_de_anarvet(texto, esperado):
    assert vincular_resultado.paciente_de(texto) == esperado


def test_ata_la_unica_orden_de_ese_paciente():
    ordenes = [_orden("o1", "Kookie"), _orden("o2", "Luna")]
    with patch.object(vincular_resultado.estados_db, "ordenes_sin_resultado", return_value=ordenes):
        assert vincular_resultado.orden_para(CLI, "1109272279 Kookie")["id"] == "o1"


def test_con_dos_ordenes_del_mismo_paciente_gana_la_que_tiene_resultado_listo():
    ordenes = [_orden("o1", "Kookie", estado="assigned"), _orden("o2", "Kookie", estado="processed")]
    with patch.object(vincular_resultado.estados_db, "ordenes_sin_resultado", return_value=ordenes):
        assert vincular_resultado.orden_para(CLI, "Kookie")["id"] == "o2"


def test_si_sigue_la_duda_no_se_ata():
    ordenes = [_orden("o1", "Kookie"), _orden("o2", "Kookie")]
    with patch.object(vincular_resultado.estados_db, "ordenes_sin_resultado", return_value=ordenes):
        assert vincular_resultado.orden_para(CLI, "Kookie") is None


def test_publicar_un_resultado_atado_pasa_la_orden_a_resultado_enviado():
    from app import dashboard_results as dr
    from app.main import app

    with app.test_request_context(), \
         patch.object(dr.portal_db, "publish_lab_result", return_value={"id": "r1"}), \
         patch.object(dr.portal_db, "insert_notification"), \
         patch.object(dr.estados_db, "orden", return_value=_orden(estado="processed")), \
         patch.object(dr.estados, "avanzar") as avanzar, \
         patch.object(dr.avisos_cliente, "por_chat"):
        dr._publish_and_notify({"id": "r1", "client_id": CLI, "request_id": "o1", "patient_name": "Kira"})
    assert avanzar.call_args.args[1] == "sent"


# ── Avisos al cliente ────────────────────────────────────────────────────────

@pytest.fixture
def chat():
    with patch.object(avisos_cliente.portal_db, "chat_for_client", return_value=("55", "whatsapp")), \
         patch.object(avisos_cliente, "chatwoot") as cw, patch.object(avisos_cliente, "telegram") as tg, \
         patch.object(avisos_cliente, "chatwoot_plantillas") as pl:
        yield {"cw": cw, "tg": tg, "pl": pl}


def test_dentro_de_las_24_horas_va_un_mensaje_normal(chat):
    chat["pl"].puede_responder.return_value = True
    assert avisos_cliente.por_chat(CLI, "hola", "muestra_recogida", ["Kira", "A3-1"]) is True
    chat["cw"].send_message.assert_called_once_with("55", "hola")


def test_fuera_de_las_24_horas_va_la_plantilla(chat):
    chat["pl"].puede_responder.return_value = False
    chat["pl"].plantilla_aprobada.return_value = {"inbox_id": 1, "idioma": "es"}
    assert avisos_cliente.por_chat(CLI, "hola", "muestra_recogida", ["Kira", "A3-1"]) is True
    chat["pl"].enviar.assert_called_once_with("55", "hola", "muestra_recogida", "es", ["Kira", "A3-1"])


def test_sin_plantilla_aprobada_solo_queda_el_portal(chat):
    chat["pl"].puede_responder.return_value = False
    chat["pl"].plantilla_aprobada.return_value = None
    assert avisos_cliente.por_chat(CLI, "hola", "muestra_recogida", []) is False
    chat["cw"].send_message.assert_not_called()


def test_el_aviso_de_recogida_va_al_portal_y_al_chat():
    with patch.object(avisos_cliente.portal_db, "insert_notification") as portal, \
         patch.object(avisos_cliente, "por_chat") as por_chat:
        avisos_cliente.muestra_recogida(_orden())
    assert portal.call_args.args[1] == "sample_picked_up" and "Kira" in portal.call_args.args[2]
    assert por_chat.call_args.args[2] == "muestra_recogida" and por_chat.call_args.args[3] == ["Kira", "A3-2026-o1"]


# ── Pago de Wompi en Alegra ──────────────────────────────────────────────────

@pytest.fixture
def alegra_mundo(monkeypatch):
    monkeypatch.setattr(pago_alegra, "ALEGRA_ENABLED", True)
    monkeypatch.setattr(pago_alegra, "ALEGRA_CUENTA_WOMPI", "3")
    m = {"factura": {"id": "900", "status": "open", "balance": 12000, "client": {"id": "77"}},
         "pago": {"status": "approved", "amount_in_cents": 1200000}}
    monkeypatch.setattr(pago_alegra.db, "get_pedido", lambda pid: {"id": pid, "pedido_number": "P-1", "alegra_invoice_id": "900"})
    monkeypatch.setattr(pago_alegra.pagos_db, "por_pedidos", lambda ids: {"p1": m["pago"]})
    monkeypatch.setattr(pago_alegra.alegra, "get_invoice", lambda fid: m["factura"])
    m["crear"] = MagicMock()
    monkeypatch.setattr(pago_alegra.alegra, "create_payment", m["crear"])
    monkeypatch.setattr(pago_alegra.audit_db, "registrar", lambda *a, **k: None)
    return m


def test_registra_el_pago_contra_la_factura_emitida(alegra_mundo):
    assert pago_alegra.registrar("p1") == "registrado"
    cuerpo = alegra_mundo["crear"].call_args.args[0]
    assert cuerpo["bankAccount"] == {"id": "3"} and cuerpo["paymentMethod"] == "transfer"
    assert cuerpo["client"] == {"id": "77"} and cuerpo["invoices"] == [{"id": "900", "amount": 12000.0}]


@pytest.mark.parametrize("cambio, esperado", [
    ({"factura": {"id": "900", "status": "draft", "balance": 12000}}, "sin_emitir"),
    ({"factura": {"id": "900", "status": "open", "balance": 0}}, "ya_pagada"),
    ({"pago": {"status": "pending", "amount_in_cents": 1200000}}, "sin_pago"),
])
def test_no_registra_lo_que_no_corresponde(alegra_mundo, cambio, esperado):
    alegra_mundo.update(cambio)
    assert pago_alegra.registrar("p1") == esperado
    alegra_mundo["crear"].assert_not_called()


def test_sin_cuenta_esta_apagado(alegra_mundo, monkeypatch):
    monkeypatch.setattr(pago_alegra, "ALEGRA_CUENTA_WOMPI", "")
    assert pago_alegra.registrar("p1") == "apagado"


def test_si_alegra_falla_avisa_y_no_lanza(alegra_mundo, monkeypatch):
    alegra_mundo["crear"].side_effect = RuntimeError("Alegra caída")
    monkeypatch.setattr(pago_alegra, "notify_error", lambda *a: None)
    assert pago_alegra.registrar("p1") == "error"
