"""«Marcar cobrado» de contraentrega por administración (decisión 021, 2026-12-11).

El efectivo que cobra el motorizado no quedaba en ningún lado. Ahora quien gestiona Facturación
lo marca en Pedidos (cuánto, quién, cuándo) y, con la factura emitida y la cuenta de efectivo
configurada, el pago entra solo en Alegra. El motorizado no hace nada nuevo («nunca va a
apretar el botón»). Se puede deshacer solo mientras el pago no entró en Alegra.
"""
from unittest.mock import MagicMock, patch

import pytest

from app import pago_alegra, pedidos_vista
from app.main import app

PEDIDO = {"id": "p1", "pedido_number": "P-2026-031", "status": "facturado", "payment_method": "contraentrega",
          "alegra_invoice_id": "8812", "client_id": "c1"}


def _cliente(perfil="administrador"):
    app.config["TESTING"] = True
    c = app.test_client()
    with c.session_transaction() as s:
        s.update({"dashboard_authenticated": True, "dashboard_username": "ana", "dashboard_role": perfil})
    return c


@pytest.fixture
def caja(monkeypatch):
    m = {"pedido": dict(PEDIDO), "marcados": [], "deshechos": [], "historial": [], "alegra": [],
         "marca_ok": True, "deshace_ok": True}
    monkeypatch.setattr("app.dashboard_cobro.db.get_pedido", lambda pid: m["pedido"] if pid == "p1" else None)
    monkeypatch.setattr("app.dashboard_cobro.db.get_pedido_profiles",
                        lambda pid: [{"total_estimated": 70000}, {"total_estimated": 50000}])
    monkeypatch.setattr("app.dashboard_cobro.pagos_db.marcar_cobrado",
                        lambda pid, monto, quien: m["marcados"].append((pid, monto, quien)) or m["marca_ok"])
    monkeypatch.setattr("app.dashboard_cobro.pagos_db.deshacer_cobrado",
                        lambda pid: m["deshechos"].append(pid) or m["deshace_ok"])
    monkeypatch.setattr("app.dashboard_cobro.audit_db.registrar", lambda *a, **k: m["historial"].append(a[:3]))
    monkeypatch.setattr("app.dashboard_cobro.pago_alegra.programar", lambda pid: m["alegra"].append(pid))
    return m


def _marcar(monto=None, perfil="administrador"):
    cuerpo = {"pedido_id": "p1", **({"monto": monto} if monto is not None else {})}
    return _cliente(perfil).post("/api/dashboard/pedido-cobrado", json=cuerpo)


def test_sin_monto_marca_el_total_del_pedido_y_deja_quien(caja):
    r = _marcar()
    assert r.status_code == 200 and r.get_json()["monto"] == 120000
    assert caja["marcados"] == [("p1", 120000, "ana")]
    assert caja["historial"] == [("pedido", "p1", "cobrado")]
    assert caja["alegra"] == ["p1"], "si la factura ya está emitida, el pago entra en Alegra"


@pytest.mark.parametrize("escrito", ["$118.000", "118,000", "118000"])
def test_el_monto_escrito_se_lee_en_pesos(caja, escrito):
    assert _marcar(escrito).status_code == 200 and caja["marcados"][0][1] == 118000


def test_marcan_administracion_y_recepcion(caja):
    assert _marcar(perfil="auxiliar_administrativa").status_code == 200
    assert _marcar(perfil="recepcion").status_code == 200
    for perfil in ("digitacion", "procesamiento"):
        assert _marcar(perfil=perfil).status_code == 403
    assert len(caja["marcados"]) == 2


@pytest.mark.parametrize("cambio, dice", [
    ({"payment_method": "pago_linea"}, "Wompi"),
    ({"status": "abierto"}, "abierto"),
    ({"cobrado_at": "2026-12-11T15:00:00Z"}, "ya está marcado"),
])
def test_no_marca_lo_que_no_corresponde(caja, cambio, dice):
    caja["pedido"].update(cambio)
    r = _marcar()
    assert r.status_code == 409 and dice in r.get_json()["error"] and caja["marcados"] == []


def test_dos_personas_a_la_vez_gana_una(caja):
    caja["marca_ok"] = False
    assert _marcar().status_code == 409 and caja["alegra"] == []


def test_un_pedido_sin_valor_pide_el_monto(caja, monkeypatch):
    monkeypatch.setattr("app.dashboard_cobro.db.get_pedido_profiles", lambda pid: [])
    assert _marcar().status_code == 400 and caja["marcados"] == []


def test_deshacer_mientras_no_entro_en_alegra(caja):
    caja["pedido"].update(cobrado_at="2026-12-11T15:00:00Z", cobrado_monto=120000)
    r = _cliente().post("/api/dashboard/pedido-cobrado-deshacer", json={"pedido_id": "p1"})
    assert r.status_code == 200 and caja["deshechos"] == ["p1"]


def test_recepcion_deshace_y_digitacion_no(caja):
    caja["pedido"].update(cobrado_at="2026-12-11T15:00:00Z", cobrado_monto=120000)
    deshacer = lambda rol: _cliente(rol).post("/api/dashboard/pedido-cobrado-deshacer", json={"pedido_id": "p1"})
    assert deshacer("digitacion").status_code == 403 and caja["deshechos"] == []
    assert deshacer("recepcion").status_code == 200 and caja["deshechos"] == ["p1"]


def test_con_el_pago_en_alegra_ya_no_se_deshace_aca(caja):
    caja["pedido"].update(cobrado_at="2026-12-11T15:00:00Z", cobro_alegra_id="551")
    r = _cliente().post("/api/dashboard/pedido-cobrado-deshacer", json={"pedido_id": "p1"})
    assert r.status_code == 409 and "Alegra" in r.get_json()["error"] and caja["deshechos"] == []


# ── El pago entra en Alegra ─────────────────────────────────────────────────

@pytest.fixture
def alegra_caja(monkeypatch):
    monkeypatch.setattr(pago_alegra, "ALEGRA_ENABLED", True)
    monkeypatch.setattr(pago_alegra, "ALEGRA_CUENTA_WOMPI", "")
    monkeypatch.setattr(pago_alegra, "ALEGRA_CUENTA_EFECTIVO", "2")
    m = {"pedido": {**PEDIDO, "cobrado_at": "2026-12-11T15:00:00Z", "cobrado_monto": 120000, "cobrado_por": "ana"},
         "factura": {"id": "8812", "status": "open", "balance": 120000, "client": {"id": "77"}}, "guardados": []}
    monkeypatch.setattr(pago_alegra.db, "get_pedido", lambda pid: m["pedido"])
    monkeypatch.setattr(pago_alegra.pagos_db, "por_pedidos", lambda ids: {})
    monkeypatch.setattr(pago_alegra.pagos_db, "guardar_cobro_alegra", lambda pid, aid: m["guardados"].append((pid, aid)))
    monkeypatch.setattr(pago_alegra.alegra, "get_invoice", lambda fid: m["factura"])
    m["crear"] = MagicMock(return_value={"id": 551})
    monkeypatch.setattr(pago_alegra.alegra, "create_payment", m["crear"])
    monkeypatch.setattr(pago_alegra.audit_db, "registrar", lambda *a, **k: None)
    return m


def test_el_efectivo_entra_en_la_cuenta_de_caja_y_queda_su_id(alegra_caja):
    assert pago_alegra.registrar("p1") == "registrado"
    cuerpo = alegra_caja["crear"].call_args.args[0]
    assert cuerpo["bankAccount"] == {"id": "2"} and cuerpo["paymentMethod"] == "cash"
    assert cuerpo["invoices"] == [{"id": "8812", "amount": 120000}]
    assert "contraentrega" in cuerpo["observations"] and "ana" in cuerpo["observations"]
    assert alegra_caja["guardados"] == [("p1", "551")]


def test_con_la_factura_en_borrador_espera_a_que_se_emita(alegra_caja):
    alegra_caja["factura"]["status"] = "draft"
    assert pago_alegra.registrar("p1") == "sin_emitir"
    alegra_caja["crear"].assert_not_called()


@pytest.mark.parametrize("cambio", [{"cobro_alegra_id": "551"}, {"cobrado_at": None}])
def test_no_registra_dos_veces_ni_lo_no_cobrado(alegra_caja, cambio):
    alegra_caja["pedido"].update(cambio)
    assert pago_alegra.registrar("p1") == "sin_pago"
    alegra_caja["crear"].assert_not_called()


def test_sin_cuenta_de_efectivo_la_marca_queda_solo_en_la_plataforma(alegra_caja, monkeypatch):
    monkeypatch.setattr(pago_alegra, "ALEGRA_CUENTA_EFECTIVO", "")
    assert pago_alegra.registrar("p1") == "apagado"


# ── Lo que se ve en Pedidos ─────────────────────────────────────────────────

def _vista(cambio):
    return pedidos_vista.agrupar([{**PEDIDO, "created_at": "2026-12-11", **cambio}], [])["pedidos"][0]["cobro"]


def test_el_encabezado_sabe_si_esta_cobrado():
    assert _vista({}) == {"cobrado": False, "monto": 0, "por": "", "cuando": None, "en_alegra": False}
    cobrado = _vista({"cobrado_at": "2026-12-11T15:00:00Z", "cobrado_monto": 120000, "cobrado_por": "ana",
                      "cobro_alegra_id": "551"})
    assert cobrado["cobrado"] and cobrado["monto"] == 120000 and cobrado["en_alegra"]
    assert _vista({"payment_method": "pago_linea"}) is None and _vista({"status": "abierto"}) is None


def _pedidos_html(rol, cambio=None):
    from tests.test_dashboard import _base_context

    pedidos = [{**PEDIDO, "created_at": "2026-12-11", "client_name": "Vet A", "orders": [], "orders_count": 0,
                "entry_channel": "portal", **(cambio or {})}]
    contexto = _base_context(requests=[], couriers_options=[], request_status_options=[])
    with patch("app.dashboard.build_dashboard_context", return_value=contexto), \
         patch("app.dashboard.db.list_pedidos_for_dashboard", return_value=pedidos), \
         patch("app.dashboard.pagos_db.por_pedidos", return_value={}), \
         patch("app.dashboard.db.facturas_de_pedidos", return_value={}), \
         patch("app.dashboard.emision.activa", return_value=False):
        return _cliente(rol).get("/pedidos").get_data(as_text=True)


def test_administracion_y_recepcion_ven_el_boton_y_digitacion_solo_el_estado():
    for rol in ("administrador", "recepcion"):
        html = _pedidos_html(rol)
        assert "Sin cobrar" in html and 'data-cobro-marcar="p1"' in html and 'data-cobro-monto="p1"' in html
    html = _pedidos_html("digitacion")
    assert "Sin cobrar" in html and "data-cobro-marcar=" not in html


def test_un_pedido_cobrado_muestra_cuanto_y_quien():
    html = _pedidos_html("administrador", {"cobrado_at": "2026-12-11T15:00:00Z", "cobrado_monto": 120000,
                                            "cobrado_por": "ana"})
    assert "Cobrado $120.000" in html and 'data-cobro-deshacer="p1"' in html and "data-cobro-marcar=" not in html
