"""Pedido de A3 (2026-11-09): «cuando se actualice información, que también se actualicen
los nombres: es más fácil cargar una base de todos que hacer el cambio a mano».

La carga cruza por NIT, así que con el NIT se puede renombrar. Nació como una casilla aparte y
esa casilla fue el problema: sin marcarla decía «sin cambios» (A3, 25/11 y 11/12). Desde la
decisión 022 el nombre se cambia como cualquier otro dato; lo que protege es que el NIT diga
de QUIÉN es la fila (o el teléfono, entre sedes) y que todo se vea antes de aplicar.
"""
import io
from unittest.mock import patch

from app import imports, imports_aplicar
from app import imports_archivo as archivo
from app.main import app

CLIENTES = [
    {"id": "c1", "clinic_name": "Vet Los Andes", "tax_id": "900100200-1", "phone": "300", "email": None},
    {"id": "s1", "clinic_name": "Club Animals Norte", "tax_id": "900111", "phone": None, "email": None},
    {"id": "s2", "clinic_name": "Club Animals Sur", "tax_id": "900111", "phone": None, "email": None},
    {"id": "c3", "clinic_name": "Dra. Paula Ruiz", "tax_id": None, "phone": "311", "email": None},
]


def _coincide(a, b):
    return imports.norm(a) == imports.norm(b)


def _plan(csv_texto, clientes=CLIENTES, **opciones):
    enc, filas = archivo.leer_tabla(csv_texto.encode("utf-8"), "x.csv")
    filas = archivo.filas_con_mapa(filas, archivo.mapa_automatico(enc, "clientes"))
    return imports.plan_clientes(filas, clientes, _coincide, **opciones)


def test_el_nombre_del_archivo_reemplaza_al_de_la_base():
    plan = _plan("nombre,nit\nClínica Veterinaria Los Andes SAS,900100200\n")
    assert plan["crear"] == [] and plan["errores"] == []
    cambio = plan["actualizar"][0]
    assert cambio["id"] == "c1" and cambio["clinic_name"] == "Vet Los Andes", "la vista previa muestra el nombre actual"
    assert cambio["cambios"] == {"clinic_name": "Clínica Veterinaria Los Andes SAS"}
    assert cambio["antes"] == {"clinic_name": "Vet Los Andes"}


def test_solo_completar_vacios_no_toca_el_nombre_ni_lo_que_ya_esta():
    plan = _plan("nombre,nit,telefono,correo\nClínica Los Andes SAS,900100200-1,301,a@a.co\n", solo_vacios=True)
    assert plan["actualizar"][0]["cambios"] == {"email": "a@a.co"}
    assert plan["distintos"] == 1, "y la pantalla dice que había datos distintos"


def test_el_nombre_y_los_demas_datos_van_en_el_mismo_cambio():
    plan = _plan("nombre,nit,telefono\nClínica Los Andes SAS,900100200-1,301\n")
    assert plan["actualizar"][0]["cambios"] == {"phone": "301", "clinic_name": "Clínica Los Andes SAS"}
    assert plan["actualizar"][0]["antes"] == {"phone": "300", "clinic_name": "Vet Los Andes"}


def test_solo_cambia_mayusculas_o_tildes_tambien_es_un_ajuste_de_nombre():
    plan = _plan("nombre,nit\nVET LOS ANDES,900100200\n")
    assert plan["actualizar"][0]["cambios"] == {"clinic_name": "VET LOS ANDES"}


def test_el_mismo_nombre_no_genera_cambio():
    plan = _plan("nombre,nit\nVet Los Andes,900100200\n")
    assert plan["actualizar"] == [] and plan["iguales"] == 1


def test_una_sede_sin_nada_que_la_identifique_no_se_renombra():
    """Entre sedes del mismo NIT decide el nombre exacto o el teléfono. Sin ninguno, el archivo
    no dice cuál es: se avisa y no se toca."""
    plan = _plan("nombre,nit\nClub Animals Norte,900111\nClub Animals Chapinero,900111\n")
    assert not any("clinic_name" in c["cambios"] for c in plan["actualizar"])
    assert plan["crear"] == [] and "teléfono" in plan["errores"][0]


def test_una_sede_se_renombra_si_el_telefono_dice_cual_es():
    sedes = [{**CLIENTES[1], "phone": "3101112233"}, {**CLIENTES[2], "phone": "573104445566"}]
    plan = _plan("nombre,nit,telefono\nClub Animals Chapinero,900111,310 444 5566\n", clientes=sedes)
    assert [(c["id"], c["cambios"]) for c in plan["actualizar"]] == [("s2", {"clinic_name": "Club Animals Chapinero"})]
    assert plan["errores"] == []


def test_si_el_nombre_es_de_una_sede_y_el_telefono_de_otra_no_se_adivina():
    """Ganaba el nombre: la dirección de una sede terminaba en la otra."""
    sedes = [{**CLIENTES[1], "phone": "3101112233"}, {**CLIENTES[2], "phone": "3104445566"}]
    plan = _plan("nombre,nit,telefono,direccion\nClub Animals Norte,900111,3104445566,Cl 9\n", clientes=sedes)
    assert plan["actualizar"] == [] and plan["crear"] == []
    assert "dos sedes distintas" in plan["errores"][0]


def test_un_nit_repetido_en_el_archivo_no_renombra_y_avisa():
    plan = _plan("nombre,nit\nAndes Sede A,900100200\nAndes Sede B,900100200\n")
    assert not any("clinic_name" in c["cambios"] for c in plan["actualizar"])
    assert any("900100200" in e and "no se cambia el nombre" in e for e in plan["errores"])


def test_quien_cruza_por_nombre_no_tiene_otro_nombre_que_poner():
    plan = _plan("nombre,telefono\nDra. Paula Ruiz,312\n")
    assert plan["actualizar"][0]["cambios"] == {"phone": "312"}


def test_aplicar_renombra_al_cliente_y_a_su_ficha_y_deja_el_antes_en_el_historial():
    plan = {"crear": [], "actualizar": [{"id": "c1", "clinic_name": "Vet Los Andes",
                                         "antes": {"clinic_name": "Vet Los Andes"},
                                         "cambios": {"clinic_name": "  Clínica Los Andes SAS  ", "billing_type": "credit"}}]}
    with patch("app.services.db.update_client_profile", return_value=True) as actualizar, \
         patch("app.services.maestros_db.renombrar_ficha") as ficha, \
         patch("app.services.audit_db.registrar_lote") as historial:
        assert imports_aplicar.aplicar_clientes(plan) == (0, 1, [])
    actualizar.assert_called_once_with("c1", {"clinic_name": "Clínica Los Andes SAS"})
    ficha.assert_called_once_with("Vet Los Andes", "Clínica Los Andes SAS")
    assert historial.call_args.args[1][0][2]["clinic_name"] == {"antes": "Vet Los Andes",
                                                               "despues": "Clínica Los Andes SAS"}


def test_un_nombre_vacio_nunca_pisa_al_que_hay():
    plan = {"crear": [], "actualizar": [{"id": "c1", "clinic_name": "Vet", "cambios": {"clinic_name": "  ", "phone": "1"}}]}
    with patch("app.services.db.update_client_profile", return_value=True) as actualizar, \
         patch("app.services.maestros_db.renombrar_ficha") as ficha, \
         patch("app.services.audit_db.registrar_lote"):
        imports_aplicar.aplicar_clientes(plan)
    actualizar.assert_called_once_with("c1", {"phone": "1"})
    assert not ficha.called


def test_si_la_ficha_no_se_pudo_renombrar_el_cliente_cuenta_y_se_avisa():
    plan = {"crear": [], "actualizar": [{"id": "c1", "clinic_name": "Vet", "cambios": {"clinic_name": "Vet Nueva"}}]}
    with patch("app.services.db.update_client_profile", return_value=True), \
         patch("app.services.maestros_db.renombrar_ficha", side_effect=RuntimeError("x")), \
         patch("app.services.audit_db.registrar_lote"):
        creados, actualizados, fallidos = imports_aplicar.aplicar_clientes(plan)
    assert actualizados == 1 and "ficha" in fallidos[0]


def test_la_ficha_conserva_su_clave_y_cambia_el_nombre_visible(monkeypatch):
    from app.services import maestros_db
    hechos = []

    class _Tabla:
        def update(self, cambios):
            self.cambios = cambios
            return self

        def eq(self, campo, valor):
            hechos.append((self.cambios, campo, valor))
            return self

        def execute(self):
            return None

    monkeypatch.setattr(maestros_db._client, "table", lambda nombre: _Tabla())
    maestros_db.renombrar_ficha("Vet Los Andes", "Clínica Los Andes SAS")
    assert hechos == [({"clinic_name": "Clínica Los Andes SAS"}, "clinic_key", "vet_los_andes"),
                      ({"clinic_name": "Clínica Los Andes SAS"}, "clinic_name", "Vet Los Andes")]
    hechos.clear()
    maestros_db.renombrar_ficha("", "X")
    assert hechos == []


# ── Informe de A3 del 25/11: «le cambié a 11 clientes el nombre, relaciona las filas pero no
#    identifica cambios». La casilla estaba sin marcar y la vista previa no avisaba. ─────────

def _previsualizar(csv_texto):
    app.config["TESTING"] = True
    c = app.test_client()
    with c.session_transaction() as s:
        s["dashboard_authenticated"] = True
        s["dashboard_username"] = "admin"
    with patch("app.dashboard_import.db.list_active_couriers", return_value=[]), \
         patch("app.dashboard_import.db.list_clients_basic", return_value=CLIENTES), \
         patch("app.dashboard_import.maestros_db.asignaciones", return_value={}):
        return c.post("/cargas/previsualizar", data={
            "tipo": "auto", "csv": (io.BytesIO(csv_texto.encode("utf-8")), "clientes.csv")},
            content_type="multipart/form-data").get_data(as_text=True)


def test_la_pantalla_muestra_el_cambio_de_nombre_sin_marcar_nada():
    html = _previsualizar("nombre,nit\nClínica Veterinaria Los Andes SAS,900100200\n")
    assert "1 se actualiza," in html and "Aplicar estos cambios" in html
    assert "<td>Vet Los Andes</td>" in html and "<strong>Clínica Veterinaria Los Andes SAS</strong>" in html
    assert 'name="solo_vacios"' in html, "la única casilla, para el caso contrario"
    assert 'name="renombrar"' not in html and 'name="actualizar"' not in html


def test_si_no_cambia_nada_la_pantalla_lo_dice_con_todas_las_letras():
    html = _previsualizar("nombre,nit\nVet Los Andes,900100200\n")
    assert "No hay nada para cambiar" in html and "es igual a lo que ya está" in html
    assert "Aplicar estos cambios" not in html


def test_una_sede_renombrada_avisa_en_vez_de_saltearse():
    plan = _plan("nombre,nit\nClub Animals Norte Nuevo,900111\n")
    assert not any("clinic_name" in c["cambios"] for c in plan["actualizar"])
    assert "es de 2 sedes" in plan["errores"][0]


def test_el_nombre_exacto_elige_la_sede_aunque_se_parezca_a_otra():
    """«Animal House Bochica» también se parecía a «Animal House Modelia»: no se elegía ninguna."""
    clientes = CLIENTES + [
        {"id": "b1", "clinic_name": "Animal House Bochica", "tax_id": "900693681", "phone": None, "email": None},
        {"id": "b2", "clinic_name": "Animal House Modelia", "tax_id": "900693681", "phone": None, "email": None}]
    enc, filas = archivo.leer_tabla("nombre,nit,telefono\nAnimal House Bochica,900693681,555\n".encode(), "x.csv")
    filas = archivo.filas_con_mapa(filas, archivo.mapa_automatico(enc, "clientes"))
    parecido = lambda a, b: "animal house" in imports.norm(a) and "animal house" in imports.norm(b)  # noqa: E731
    plan = imports.plan_clientes(filas, clientes, parecido)
    assert plan["actualizar"] == [{"id": "b1", "clinic_name": "Animal House Bochica",
                                   "cambios": {"phone": "555"}, "antes": {"phone": None}}]


def test_un_archivo_sin_cambios_no_genera_avisos():
    plan = _plan("nombre,nit\nVet Los Andes,900100200-1\nClub Animals Norte,900111\nClub Animals Sur,900111\n")
    assert plan["errores"] == [] and plan["distintos"] == 0 and plan["iguales"] == 3
