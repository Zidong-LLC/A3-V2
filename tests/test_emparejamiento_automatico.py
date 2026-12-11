"""Emparejamiento automático con Anarvet y aviso en la orden (decisión 019, 2026-12-11).

Sin el código de Anarvet emparejado, las órdenes de una veterinaria no pasan solas a «En
laboratorio» ni a «Resultado listo». El botón existía pero nadie lo apretaba: ahora el mismo
criterio corre en cada sync, ANTES del cruce de etapas, y Pedidos avisa en la fila cuando el
cliente sigue sin código.
"""
import time
from unittest.mock import patch

from app import anarvet_automatch, pedidos_vista
from app.services import db

PENDIENTES = [
    {"cod_cliente": "75", "nombre_cliente": "Emergencias Veterinarias Integrales",
     "client_id": None, "match_source": "pending"},
    {"cod_cliente": "572", "nombre_cliente": "Clinica Veterinaria Zoopecas",
     "client_id": None, "match_source": "pending"},
    {"cod_cliente": "900", "nombre_cliente": "Veterinaria Que No Es Cliente",
     "client_id": None, "match_source": "pending"},
]
CLIENTES = [
    {"id": "evi", "clinic_name": "Emergencias Veterinarias Integrales", "is_active": True},
    {"id": "z1", "clinic_name": "Clinica Veterinaria Zoopecas", "is_active": True},
    {"id": "z2", "clinic_name": "Zoopecas SAS", "is_active": True},
]


def test_empareja_solo_lo_inequivoco_y_cuenta_el_resto():
    asignados = []
    with patch.object(db, "list_anarvet_client_map", return_value=list(PENDIENTES)) as mapa, \
         patch.object(db, "list_clients_with_assignment", return_value=list(CLIENTES)), \
         patch.object(db, "assign_anarvet_client", side_effect=lambda *a: asignados.append(a)):
        r = anarvet_automatch.aplicar()

    assert mapa.call_args.kwargs == {"status": "pending"}, "solo mira pendientes: no pisa lo que decidió una persona"
    assert asignados == [("75", "evi", "auto")]
    assert (r["aplicados"], r["ambiguos"], r["sin_candidato"], r["errores"]) == (1, 1, 1, [])


def test_sin_pendientes_no_lee_los_clientes():
    with patch.object(db, "list_anarvet_client_map", return_value=[]), \
         patch.object(db, "list_clients_with_assignment") as clientes:
        r = anarvet_automatch.aplicar()
    clientes.assert_not_called()
    assert r["aplicados"] == 0


def test_una_falla_no_lanza_y_queda_escrita():
    with patch.object(db, "list_anarvet_client_map", side_effect=RuntimeError("timeout")):
        r = anarvet_automatch.aplicar()
    assert r["aplicados"] == 0 and "timeout" in r["error"]


def test_una_fila_que_falla_no_aborta_el_resto():
    def _falla_el_75(cod, cid, src):
        if cod == "75":
            raise RuntimeError("timeout")

    otro = {"cod_cliente": "10", "nombre_cliente": "Animal Pets", "client_id": None, "match_source": "pending"}
    clientes = CLIENTES + [{"id": "ap", "clinic_name": "Animal Pets", "is_active": True}]
    with patch.object(db, "list_anarvet_client_map", return_value=[PENDIENTES[0], otro]), \
         patch.object(db, "list_clients_with_assignment", return_value=clientes), \
         patch.object(db, "assign_anarvet_client", side_effect=_falla_el_75):
        r = anarvet_automatch.aplicar()
    assert r["aplicados"] == 1 and r["errores"] == ["75: timeout"]


def _orden_de_llamadas(monkeypatch):
    """Registra en qué orden corren el emparejamiento y el cruce de etapas."""
    from app import estados_anarvet

    orden = []
    monkeypatch.setattr(anarvet_automatch, "aplicar", lambda: orden.append("emparejar") or {"aplicados": 2})
    monkeypatch.setattr(estados_anarvet, "aplicar", lambda: orden.append("etapas") or {"avanzadas": 0})
    return orden


def test_el_cron_empareja_antes_de_avanzar_las_etapas(monkeypatch):
    from app import platform_api
    from app.main import app

    monkeypatch.setattr(platform_api, "PLATFORM_API_TOKEN", "secreto")
    monkeypatch.setattr("app.config.ANARVET_ENABLED", True, raising=False)
    monkeypatch.setattr("app.facturas_panel.sincronizar_en_segundo_plano", lambda dias: "en curso")
    orden = _orden_de_llamadas(monkeypatch)
    app.config["TESTING"] = True
    with patch("app.anarvet_sync.sync_results", return_value={"synced": 3, "errors": []}):
        resp = app.test_client().post("/api/platform/anarvet/sync", headers={"X-Platform-Token": "secreto"})

    assert resp.status_code == 200
    assert orden == ["emparejar", "etapas"], "lo recién emparejado tiene que avanzar en la misma corrida"
    assert resp.get_json()["emparejamiento"] == {"aplicados": 2}


def test_el_boton_de_sync_tambien_empareja_antes(monkeypatch):
    import app.dashboard as dash

    monkeypatch.setattr(dash, "ANARVET_ENABLED", True)
    monkeypatch.setattr(dash.anarvet_sync, "sync_results", lambda d, h: {"synced": 1, "errors": []})
    orden = _orden_de_llamadas(monkeypatch)
    resp = _sesion("administrador").post("/api/dashboard/anarvet/sync", json={})
    assert resp.status_code == 200 and orden == ["emparejar", "etapas"]


FILAS = [
    {"id": "r1", "client_id": "vet-sin", "status": "picked_up", "service_area": "route_scheduling",
     "order_number": "A3-2026-201", "patient_name": "Kookie", "clients": {"clinic_name": "Varvet"}},
    {"id": "r2", "client_id": "vet-con", "status": "picked_up", "service_area": "route_scheduling",
     "order_number": "A3-2026-202", "patient_name": "Luna", "clients": {"clinic_name": "Vet Emparejada"}},
    {"id": "r3", "client_id": "vet-sin", "status": "sent", "service_area": "route_scheduling",
     "order_number": "A3-2026-203", "patient_name": "Cosmo", "clients": {"clinic_name": "Varvet"}},
]


def test_marca_solo_la_orden_que_espera_al_laboratorio_sin_codigo():
    vista = pedidos_vista.agrupar([], [dict(f) for f in FILAS], emparejados={"vet-con"})
    marcas = {f["id"]: f["sin_anarvet"] for f in vista["sueltas"]}
    assert marcas == {"r1": True, "r2": False, "r3": False}, "la ya enviada no espera nada del laboratorio"


def test_sin_mapa_no_inventa_avisos():
    vista = pedidos_vista.agrupar([], [dict(f) for f in FILAS], emparejados=None)
    assert not any(f.get("sin_anarvet") for f in vista["sueltas"])


def _sesion(rol):
    from app.main import app

    app.config["TESTING"] = True
    c = app.test_client()
    with c.session_transaction() as s:
        s.update({"dashboard_authenticated": True, "dashboard_username": "u", "dashboard_user_id": None,
                  "dashboard_role": rol, "dashboard_full_name": "U", "dashboard_role_checked": time.time() + 3600})
    return c


def test_pedidos_muestra_el_aviso_con_enlace_a_clientes_de_anarvet(monkeypatch):
    import app.dashboard as dash
    from tests.test_dashboard import _base_context

    monkeypatch.setattr(dash, "ANARVET_ENABLED", True)
    contexto = _base_context(requests=[dict(f) for f in FILAS], couriers_options=[],
                             request_status_options=[{"value": "picked_up", "label": "Recogida"}])
    with patch("app.dashboard.build_dashboard_context", return_value=contexto), \
         patch("app.dashboard.db.list_pedidos_for_dashboard", return_value=[]), \
         patch("app.dashboard.estados_db.mapa_clientes", return_value={"vet-con": ["10"]}):
        html = _sesion("administrador").get("/pedidos").get_data(as_text=True)

    assert html.count("Sin código de Anarvet") == 1
    assert 'href="/resultados/anarvet/clientes"' in html
