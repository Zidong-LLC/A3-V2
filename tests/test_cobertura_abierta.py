"""Cobertura abierta (decisión 020): ningún cliente queda afuera de la pantalla de Cobertura.

A3 (11/12): «si lo tienen como cliente, sea cual sea la dirección, está bajo su jurisdicción».
Antes 493 de 887 clientes no aparecían. Ahora: lugar nuevo con fila propia (se vuelve municipio
al elegirle motorizado), localidad aproximada por vecinos (solo se muestra) y «Sin zona
reconocida». Además el bot lee la zona «7.0» y la localidad escrita dentro de la ciudad.
"""
from unittest.mock import patch

import pytest

from app import cobertura_abierta as ca, territory, zone_routing
from app.main import app

ZONAS = [{"zone_number": n, "courier_id": f"zona-{n}"} for n in range(1, 9)]


@pytest.mark.parametrize("direccion, esperado", [
    ("Calle 23 # 72-13", (72.0, 23.0)),
    ("Cra 72C # 23-13 sur", (72.3, -23.0)),
    ("CL 40F SUR 74D-16", (74.4, -40.6)),
    ("AK 68 No. 1-20", (68.0, 1.0)),
    ("Vereda El Rosal, finca 3", None),
    ("", None),
])
def test_lee_la_nomenclatura_de_bogota(direccion, esperado):
    p = ca.punto(direccion)
    assert p == esperado if esperado is None else p == pytest.approx(esperado)


@pytest.mark.parametrize("ciudad, es", [
    ("Bogotá, D.C.", True), ("bogota", True), ("", True), (None, True), ("No aplica", True),
    ("Pitalito", False), ("La Mesa", False),
])
def test_que_ciudad_cuenta_como_bogota(ciudad, es):
    assert ca.es_bogota(ciudad) is es


def test_la_localidad_aproximada_necesita_cuatro_de_cinco_vecinos_y_cercania():
    conocidos = [((74, -40), "kennedy"), ((75, -41), "kennedy"), ((73, -39), "kennedy"),
                 ((74, -42), "kennedy"), ((76, -40), "bosa")]
    assert ca.localidad_aproximada((74.5, -40.5), conocidos) == ("kennedy", 0.8)
    assert ca.localidad_aproximada((10, 150), conocidos) == (None, 0.0)  # lejos de todos


def _cli(cid, ciudad, direccion, zona=None):
    return {"id": cid, "clinic_name": f"Vet {cid}", "city": ciudad, "address": direccion, "zone": zona}


KENNEDY = [_cli(f"k{i}", "Timiza, Kennedy", f"CL {40 + i} SUR 74-1{i}") for i in range(5)]


def test_reparte_lugares_nuevos_aproximados_y_sin_zona():
    sin_ubicar = [
        _cli("p1", "Pitalito", "Cra 4 # 5-20"),
        _cli("p2", "PITALITO, HUILA", "Cl 8 # 3-10"),
        _cli("b1", "Bogotá, D.C.", "Cl 42 Sur # 74-50"),
        _cli("b2", "Bogotá, D.C.", "Kilómetro 7"),
        _cli("b3", "", "Cl 170 # 9-20"),
    ]
    r = ca.repartir(sin_ubicar, [(c, "kennedy") for c in KENNEDY])

    assert list(r["nuevos"]) == ["mun_pitalito"]
    assert r["nuevos"]["mun_pitalito"]["name"] == "Pitalito"
    assert [c["id"] for c in r["nuevos"]["mun_pitalito"]["clientes"]] == ["p1", "p2"]
    assert [c["id"] for c in r["aproximados"]["kennedy"]] == ["b1"]
    assert [c["id"] for c in r["sin_zona"]] == ["b2", "b3"]  # ilegible y lejos de todo vecino


def test_la_zona_7_0_es_la_zona_7_y_asigna_su_motorizado():
    assert territory.suggest_zone_for_location(zone="7.0")["zone_number"] == 7
    r = zone_routing.resolve_zone_courier(address="Cra 71 23-65", zone_text="7.0", city="Bogotá, D.C.",
                                          coverage_rows=[], zone_rows=ZONAS)
    assert r["courier_id"] == "zona-7"


@pytest.mark.parametrize("ciudad, localidad", [
    ("Bosa Laureles", "bosa"), ("Roma Kennedy", "kennedy"), ("SM 7 Kennedy Central", "kennedy"),
])
def test_la_localidad_escrita_dentro_de_la_ciudad(ciudad, localidad):
    assert zone_routing.sugerencia_por_ciudad(ciudad).get("locality_code") == localidad


@pytest.mark.parametrize("ciudad", ["Santa Fe de Bogotá", "Subachoque", "Pitalito"])
def test_no_inventa_localidades(ciudad):
    assert zone_routing.sugerencia_por_ciudad(ciudad)["match_type"] == "none"


def _contexto(clientes, cobertura=()):
    from app.dashboard import _build_motorizados_context

    with patch("app.dashboard.db.list_couriers", return_value=[{"id": "m1", "name": "Marlon"}]), \
         patch("app.dashboard.db.list_courier_locality_coverage", return_value=list(cobertura)), \
         patch("app.dashboard.db.list_territorial_zones", return_value=[]), \
         patch("app.dashboard.db.list_territorial_neighborhoods", return_value=[]), \
         patch("app.dashboard.maestros_db.list_municipios", return_value=[]):
        return _build_motorizados_context(clientes)


def test_la_pantalla_muestra_a_todos_los_clientes():
    clientes = KENNEDY + [
        _cli("p1", "Pitalito", "Cra 4 # 5-20"),
        _cli("b1", "Bogotá, D.C.", "Cl 42 Sur # 74-50"),
        _cli("b2", "Bogotá, D.C.", "Kilómetro 7"),
    ]
    contexto = _contexto(clientes)
    filas = {r["locality_code"]: r for r in contexto["localities_rows"]}

    assert filas["kennedy"]["clients_count"] == 5 and filas["kennedy"]["clients_aprox"] == 1
    assert filas["mun_pitalito"]["es_nuevo"] and filas["mun_pitalito"]["clients_count"] == 1
    assert not filas["mun_pitalito"]["is_assigned"]
    assert contexto["cobertura_abierta"] == {"sin_zona": 1, "aproximados": 1}
    assert "p1" in contexto["clientes_ubicados"] and "b1" not in contexto["clientes_ubicados"]
    alerta = next(a for a in contexto["motorizados_alerts"] if a["title"] == "Cobertura pendiente")
    assert "Pitalito (1 cliente)" in alerta["detail"]


def test_el_lugar_nuevo_con_motorizado_muestra_su_motorizado():
    contexto = _contexto([_cli("p1", "Pitalito", "Cra 4 # 5-20")],
                         cobertura=[{"locality_code": "mun_pitalito", "courier_id": "m1"}])
    fila = next(r for r in contexto["localities_rows"] if r["locality_code"] == "mun_pitalito")
    assert fila["is_assigned"] and fila["assigned_courier_name"] == "Marlon"


@pytest.fixture
def client():
    app.config["TESTING"] = True
    c = app.test_client()
    with c.session_transaction() as s:
        s["dashboard_authenticated"] = True
        s["dashboard_role"] = "recepcion"
    return c


def test_elegir_motorizado_a_un_lugar_nuevo_crea_el_municipio(client, monkeypatch):
    creados, asignados = [], []
    monkeypatch.setattr("app.services.maestros_db.list_municipios", lambda: [])
    monkeypatch.setattr("app.services.maestros_db.guardar_municipio",
                        lambda *a: creados.append(a) or {"code": a[0], "name": a[1]})
    monkeypatch.setattr("app.services.db.upsert_courier_locality_coverage", lambda **k: asignados.append(k))
    monkeypatch.setattr("app.services.audit_db.registrar", lambda *a, **k: None)

    r = client.post("/api/dashboard/courier-locality-assignment",
                    json={"locality_code": "mun_pitalito", "locality_name": "Pitalito", "courier_id": "m1"})

    assert r.status_code == 200
    assert creados == [("mun_pitalito", "Pitalito", None, None)]
    assert asignados[0]["locality_code"] == "mun_pitalito" and asignados[0]["courier_id"] == "m1"


@pytest.mark.parametrize("cuerpo", [
    {"locality_code": "mun_pitalito", "locality_name": "Otro lugar", "courier_id": "m1"},  # no coincide
    {"locality_code": "mun_pitalito", "locality_name": "Pitalito", "courier_id": ""},      # sin motorizado
    {"locality_code": "mun_inventado", "courier_id": "m1"},                                # sin nombre
])
def test_no_crea_lugares_sin_nombre_que_coincida_ni_sin_motorizado(client, monkeypatch, cuerpo):
    creados = []
    monkeypatch.setattr("app.services.maestros_db.list_municipios", lambda: [])
    monkeypatch.setattr("app.services.maestros_db.guardar_municipio", lambda *a: creados.append(a))
    r = client.post("/api/dashboard/courier-locality-assignment", json=cuerpo)
    assert r.status_code == 400 and creados == []


def test_sugiere_cuando_el_lugar_nuevo_parece_un_barrio_de_bogota():
    r = ca.repartir([_cli("a", "Américas", "Cl 6 # 72-10"), _cli("p", "Pitalito", "Cra 4 # 5-20")], [])
    assert r["nuevos"]["mun_americas"]["parece_barrio"] == "Américas Central (Kennedy)"
    assert r["nuevos"]["mun_pitalito"]["parece_barrio"] is None
