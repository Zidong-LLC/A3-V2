"""Menos estados y que cambien solos (decisión 024, reunión con A3 del 11/12).

«Es ilógico que haya nueve estados para 300 órdenes que lo hagamos manualmente… programado,
facturado y resultado en línea». Una orden se ve en cuatro etapas en todas las pantallas;
«Facturada» es una marca al lado; «Sin motorizado» se pone y se saca sola.
"""
import time
from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from app import dashboard, estados, pedidos_vista
from app.dashboard_metrics import build_tat_and_trends
from app.portal import client_requests as portal

ORDEN = {"id": "r1", "order_number": "A3-2026-101", "service_area": "route_scheduling",
         "status": "error_pending_assignment", "scheduled_pickup_date": None,
         "pickup_address": "Calle 1", "clients": {"clinic_name": "Vet A"}}


# ── Una sola lista ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("guardado, se_ve", [
    ("received", "Programada"), ("on_route", "Programada"), ("processed", "En laboratorio"),
    ("sent", "Resultado en línea"), ("error_pending_assignment", "Sin motorizado")])
def test_lo_que_guarda_la_base_se_ve_dentro_de_una_etapa(guardado, se_ve):
    assert estados.etiqueta(guardado) == se_ve == estados.ETIQUETAS[estados.visible(guardado)]


def test_filtrar_por_una_etapa_trae_todos_sus_valores_guardados():
    assert estados.valores("assigned") == ["assigned", "received", "on_route"]
    assert estados.valores("in_lab") == ["in_lab", "processed"]
    assert estados.valores("sent") == ["sent"]


# ── «Sin motorizado» se pone y se saca sola ──────────────────────────────────

def test_con_motorizado_queda_programada_y_con_fecha():
    with patch.object(estados.rules, "get_scheduled_pickup_date", return_value=datetime(2026, 12, 16).date()):
        assert estados.segun_motorizado(ORDEN, "m1") == {"status": "assigned", "scheduled_pickup_date": "2026-12-16"}


def test_la_fecha_que_ya_tenia_no_se_cambia():
    assert estados.segun_motorizado({**ORDEN, "scheduled_pickup_date": "2026-12-20"}, "m1") == {"status": "assigned"}


def test_sin_motorizado_avisa_que_falta():
    assert estados.segun_motorizado({**ORDEN, "status": "assigned"}, None) == {"status": "error_pending_assignment"}


@pytest.mark.parametrize("orden", [
    {**ORDEN, "status": "picked_up"}, {**ORDEN, "status": "sent"}, {**ORDEN, "status": "cancelled"},
    {**ORDEN, "service_area": "new_client", "status": "received"}, {}])
def test_lo_ya_recogido_cancelado_o_que_no_es_orden_no_se_mueve(orden):
    assert estados.segun_motorizado(orden, "m1") == {} == estados.segun_motorizado(orden, None)


def _cliente_http(rol="administrador"):
    from app.main import app

    app.config["TESTING"] = True
    c = app.test_client()
    with c.session_transaction() as s:
        s.update({"dashboard_authenticated": True, "dashboard_username": "ana", "dashboard_user_id": None,
                  "dashboard_role": rol, "dashboard_full_name": "Ana", "dashboard_role_checked": time.time() + 3600})
    return c


def _asignar(orden, courier_id):
    with patch.object(dashboard.db, "get_request_with_client", return_value=orden), \
         patch.object(dashboard.db, "update_request") as guardar, \
         patch.object(dashboard.db, "create_request_event") as evento, \
         patch.object(dashboard, "notify_assignment") as aviso:
        r = _cliente_http().post("/api/dashboard/request-operation",
                                 json={"request_id": "r1", "assigned_courier_id": courier_id})
    return r, guardar, [(e.args[1], e.args[2].get("status")) for e in evento.call_args_list], aviso


def test_asignar_desde_pedidos_programa_la_orden_y_avisa_con_la_fecha():
    r, guardar, eventos, aviso = _asignar(dict(ORDEN), "m1")

    cuerpo = r.get_json()
    assert r.status_code == 200 and (cuerpo["status"], cuerpo["status_label"]) == ("assigned", "Programada")
    assert guardar.call_args.args[1] == {"assigned_courier_id": "m1", "status": "assigned",
                                         "scheduled_pickup_date": cuerpo["scheduled_pickup_date"]}
    assert ("dashboard_status_update", "assigned") in eventos  # el cliente lo ve en su historial
    assert aviso.call_args.kwargs["fecha"] == cuerpo["scheduled_pickup_date"] != ""


def test_quitar_el_motorizado_la_deja_sin_motorizado():
    r, guardar, _eventos, aviso = _asignar({**ORDEN, "status": "assigned", "scheduled_pickup_date": "2026-12-20"}, "")

    assert r.get_json()["status_label"] == "Sin motorizado"
    assert guardar.call_args.args[1] == {"assigned_courier_id": None, "status": "error_pending_assignment"}
    aviso.assert_not_called()


def test_cambiar_de_motorizado_no_repite_la_etapa_en_el_historial():
    _r, _guardar, eventos, aviso = _asignar({**ORDEN, "status": "assigned", "scheduled_pickup_date": "2026-12-20"}, "m2")

    assert [tipo for tipo, _ in eventos] == ["dashboard_request_manual_update"]
    assert aviso.call_args.kwargs["fecha"] == "2026-12-20"


def test_si_no_se_puede_leer_la_orden_se_guarda_igual_el_motorizado():
    r, guardar, _eventos, _aviso = _asignar(None, "m1")

    assert r.status_code == 200 and guardar.call_args.args[1] == {"assigned_courier_id": "m1"}


# ── Los números cuentan órdenes, no altas de clientes ────────────────────────

FILAS = [
    {"id": "r1", "service_area": "route_scheduling", "status": "assigned", "assigned_courier_id": "m1"},
    {"id": "r2", "service_area": "route_scheduling", "status": "on_route", "assigned_courier_id": "m1"},
    {"id": "r3", "service_area": "route_scheduling", "status": "processed", "assigned_courier_id": "m1"},
    {"id": "r4", "service_area": "route_scheduling", "status": "sent", "assigned_courier_id": "m1"},
    {"id": "r5", "service_area": "route_scheduling", "status": "error_pending_assignment"},
    {"id": "n1", "service_area": "new_client", "status": "received"},
    {"id": "n2", "service_area": "new_client", "status": "processed"},
]


def test_un_alta_de_cliente_no_cuenta_como_orden():
    assert dict(pedidos_vista.por_etapa(FILAS)) == {"assigned": 2, "in_lab": 1, "sent": 1, "error_pending_assignment": 1}


def test_operacion_muestra_una_tarjeta_por_etapa():
    kpis = dashboard._build_operation_center(FILAS, [], [], {}, [])["kpis"]

    assert [(estados.en_plural(e["etapa"]), e["count"]) for e in kpis["etapas"]] == [
        ("Programadas", 2), ("Recogidas", 0), ("En laboratorio", 1), ("Resultado en línea", 1)]


def test_el_panel_no_pide_motorizado_para_un_alta_de_cliente():
    assert dashboard._build_executive_panel(FILAS, [])["exec_alerts_count"] == 1


def test_el_tiempo_hasta_el_resultado_se_mide_desde_que_llego_al_laboratorio():
    eventos = [{"request_id": "r1", "event_type": "dashboard_status_update", "event_payload": {"status": s},
                "created_at": f"2026-12-14T{h}:00:00+00:00"} for s, h in (("in_lab", "10"), ("processed", "14"), ("sent", "16"))]
    r = build_tat_and_trends([{"id": "r1", "requested_at": "2026-12-14T08:00:00+00:00"}], eventos,
                             now=datetime(2026, 12, 15, tzinfo=timezone.utc))

    assert [(e["label"], e["avg_hours"]) for e in r["exec_tat_stages"]] == [
        ("En laboratorio", 2.0), ("Resultado en línea", 6.0)]


# ── «Facturada» al lado de la etapa, y el selector corto ─────────────────────

def _pedidos(filas, facturas, rol="administrador"):
    from tests.test_dashboard import _base_context

    pedido = {"id": "p1", "pedido_number": "P-2026-001", "status": "facturado", "alegra_invoice_id": "900",
              "created_at": "2026-12-14", "client_name": "Vet A", "orders": [], "orders_count": 1}
    contexto = _base_context(requests=filas, request_status_options=estados.opciones(), emision_activa=False)
    with patch.object(dashboard, "build_dashboard_context", return_value=contexto), \
         patch.object(dashboard.db, "list_pedidos_for_dashboard", return_value=[pedido]), \
         patch.object(dashboard.db, "facturas_de_pedidos", return_value=facturas), \
         patch.object(dashboard.pagos_db, "por_pedidos", return_value={}), \
         patch.object(dashboard.estados_db, "mapa_clientes", return_value={}):
        html = _cliente_http(rol).get("/pedidos").get_data(as_text=True)
    return html.split('data-orden-row="r1"', 1)[1].split("</tr>", 1)[0]


def _fila(**cambios):
    return {"id": "r1", "pedido_id": "p1", "order_number": "A3-2026-101", "patient_name": "Luna", "exam_type": "Hemograma",
            "service_area": "route_scheduling", "status": "processed", "requested_at": "2026-12-14T10:00",
            "clients": {"clinic_name": "Vet A"}, **cambios}


def test_la_fila_dice_facturada_solo_con_la_factura_emitida():
    emitida = {"900": {"status": "open", "number": "FV-123", "is_stamped": True}}
    borrador = {"900": {"status": "draft", "number": None, "is_stamped": False}}

    assert 'title="Factura FV-123 emitida">Facturada<' in _pedidos([_fila()], emitida)
    assert "Facturada" not in _pedidos([_fila()], borrador)


def test_el_pedido_dice_facturado_solo_con_la_factura_emitida():
    """En la base `facturado` quiere decir «ya tiene borrador»: decir «Facturado» ahí confundía."""
    def estado(status, factura):
        pedido = {"id": "p1", "status": status, "alegra_invoice_id": "900"}
        return pedidos_vista.agrupar([pedido], [], facturas={"900": factura})["pedidos"][0]["estado"]

    assert estado("facturado", {"status": "draft"}) == "Factura en borrador" == estado("facturado", {})
    assert estado("facturado", {"status": "open", "number": "FV-1"}) == "Facturado"
    assert estado("cerrado", {}) == "Cerrado sin facturar"


def test_en_muestras_cada_estado_guardado_cae_en_una_opcion_del_selector():
    opciones = {o["value"] for o in dashboard.SAMPLE_STATUS_DROPDOWN}

    assert {dashboard._CARRIL_MUESTRA.get(s, s) for s in dashboard.SAMPLE_STATUS_LABELS} == opciones


def test_el_selector_marca_la_etapa_visible_y_no_repite_nombres():
    fila = _pedidos([_fila()], {})

    assert '<option value="in_lab" selected>En laboratorio</option>' in fila
    assert fila.count("<option value=") - fila.count('<option value="">') == 5
    assert "Sin motorizado</option>" not in fila


def test_una_orden_sin_motorizado_se_ve_asi_hasta_que_se_lo_asignan():
    fila = _pedidos([_fila(status="error_pending_assignment")], {})

    assert '<option value="error_pending_assignment" selected>Sin motorizado</option>' in fila


def test_quien_solo_consulta_ve_el_nombre_de_la_etapa():
    assert ">En laboratorio</span>" in _pedidos([_fila()], {}, rol="procesamiento")


# ── Portal ───────────────────────────────────────────────────────────────────

def test_el_filtro_del_portal_lista_cada_etapa_una_vez():
    nombres = [nombre for _, nombre in portal.REQUEST_STATUS_OPTIONS]

    assert nombres == ["Programada", "Recogida", "En laboratorio", "Resultado en línea",
                       "En asignación de motorizado", "Cancelada"]


def test_el_historial_del_cliente_no_repite_la_misma_etapa():
    """Anarvet valida el informe (`processed`): para la veterinaria sigue «En laboratorio»."""
    linea = portal.build_timeline([
        {"event_type": "dashboard_status_update", "created_at": "2026-12-14T16:00", "event_payload": {"status": "sent"}},
        {"event_type": "dashboard_status_update", "created_at": "2026-12-14T14:00", "event_payload": {"status": "processed"}},
        {"event_type": "dashboard_status_update", "created_at": "2026-12-14T10:00", "event_payload": {"status": "in_lab"}}])

    assert [(e["status_label"], e["created_at"]) for e in linea] == [
        ("Resultado en línea", "2026-12-14T16:00"), ("En laboratorio", "2026-12-14T10:00")]


def test_el_portal_pide_a_la_base_todos_los_valores_de_la_etapa():
    from app.main import app

    app.config["TESTING"] = True
    c = app.test_client()
    with c.session_transaction() as s:
        s.update({"portal_user_id": "u-1", "portal_client_id": "cli-1"})
    with patch.object(portal.portal_db, "list_client_requests", return_value=[]) as leer, \
         patch.object(portal.pagos_db, "por_pedidos", return_value={}):
        html = c.get("/portal/mis/solicitudes?status=in_lab").get_data(as_text=True)
    assert leer.call_args.kwargs["filters"]["status"] == ["in_lab", "processed"]
    assert '<option value="in_lab" selected>En laboratorio</option>' in html
