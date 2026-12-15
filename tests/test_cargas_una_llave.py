"""Cargas masivas con UNA llave por lista y todo lo demás modificable (decisión 022).

Reunión con A3 del 2026-12-11: Johan bajó la lista, borró las columnas que no usaba, cambió un
nombre por código y ninguna de las dos cargas («precios» y «portafolio») lo detectó. «Todos los
campos deberían ser modificables y el único parámetro… para el motorizado sea el ID, para el
portafolio sea el código y para los clientes su cédula»."""
import io
import json
from datetime import datetime
from unittest.mock import patch

import pytest
from openpyxl import Workbook, load_workbook

from app import imports, imports_aplicar, imports_exportar, zone_routing
from app import imports_archivo as archivo
from app.imports_catalogo import aplicar_catalogo, plan_catalogo
from app.main import app

TESTS = [{"code": "1101", "name": "Cuadro Hemático", "price": 14000, "category": "Hematología", "species": "ambos",
          "sample": "Tubo EDTA"},
         {"code": "2434-1", "name": "Parainfluenza", "price": 224000, "category": "Mascolab", "species": "canino",
          "sample": "Hisopo"}]
PERFILES = [{"code": "154-1", "name": "Perfil Felino", "price": 90000, "category": "Perfiles", "species": "felino",
             "description": "ALT, AST"}]
MOTORIZADOS = [{"id": "m1", "numero": 1, "name": "Alexander", "phone": "3101111111", "is_active": True},
               {"id": "m2", "numero": 2, "name": "Cesar", "phone": "3102222222", "is_active": True},
               {"id": "m3", "numero": 3, "name": "Pedro", "phone": "3103333333", "is_active": False}]


def _xlsx(filas) -> bytes:
    libro = Workbook()
    for fila in filas:
        libro.active.append(fila)
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def _filas(filas, tipo):
    encabezados, datos = archivo.leer_tabla(_xlsx(filas), "x.xlsx")
    mapa = archivo.mapa_automatico(encabezados, tipo)
    assert archivo.faltantes(mapa, tipo) == []
    return archivo.filas_con_mapa(datos, mapa)


def _catalogo(*filas):
    return plan_catalogo(_filas(filas, "portafolio"), TESTS, PERFILES)


# ── Portafolio: el código ───────────────────────────────────────────────────────────

def test_el_caso_de_johan_solo_codigo_y_nombre():
    plan = _catalogo(["codigo", "nombre"], ["1101", "Cuadro Hemático Completo"], ["2434-1", "Parainfluenza"],
                     ["154-1", "Perfil Felino Plus"])
    assert [(c["tabla"], c["code"], c["cambios"]) for c in plan["actualizar"]] == [
        ("catalog_tests", "1101", {"name": "Cuadro Hemático Completo"}),
        ("catalog_profiles", "154-1", {"name": "Perfil Felino Plus"})]
    assert plan["iguales"] == 1 and plan["errores"] == [] and plan["crear"] == []


@pytest.mark.parametrize("columna,valor,campo,esperado", [
    ("precio", "$ 15.000", "price", 15000), ("categoria", "Sangre", "category", "Sangre"),
    ("especie", "Gato", "species", "felino"), ("muestra", "Tubo rojo", "sample", "Tubo rojo"),
    ("tipo de muestra", "Tubo rojo", "sample", "Tubo rojo")])
def test_cualquier_otra_columna_tambien_se_cambia(columna, valor, campo, esperado):
    plan = _catalogo(["codigo", columna], ["1101", valor])
    assert plan["errores"] == [] and plan["actualizar"][0]["cambios"] == {campo: esperado}


def test_lo_que_incluye_un_perfil_se_cambia_y_la_muestra_no_aplica():
    plan = _catalogo(["codigo", "incluye", "muestra"], ["154-1", "ALT, AST, T4", "Tubo rojo"])
    assert plan["actualizar"][0]["cambios"] == {"description": "ALT, AST, T4"}
    assert "no guarda muestra" in plan["errores"][0]


def test_una_celda_vacia_no_borra_nada():
    plan = _catalogo(["codigo", "nombre", "precio", "categoria", "muestra"], ["1101", "", "", "", ""])
    assert plan["iguales"] == 1 and plan["actualizar"] == [] and plan["errores"] == []


def test_la_categoria_que_ya_existe_no_se_duplica_por_una_tilde():
    plan = _catalogo(["codigo", "categoria"], ["2434-1", "hematologia"])
    assert plan["actualizar"][0]["cambios"] == {"category": "Hematología"}


def test_un_codigo_que_no_esta_dice_que_le_falta_para_crearse():
    plan = _catalogo(["codigo", "nombre"], ["9999", "Nuevo"])
    assert plan["crear"] == [] and plan["errores"] == [
        "Fila 2: el código 9999 no existe en el catálogo; para crearlo falta el precio y la categoría"]
    plan = _catalogo(["codigo", "nombre", "precio", "categoria", "tipo", "incluye"],
                     ["9999", "Nuevo", 5000, "Perfiles", "perfil", "ALT"])
    assert plan["crear"] == [{"tabla": "catalog_profiles", "code": "9999", "species": "ambos", "name": "Nuevo",
                              "price": 5000, "category": "Perfiles", "description": "ALT"}]


def test_excel_convierte_el_codigo_en_fecha_y_se_lo_devuelve():
    """Al escribir «2434-1», Excel guarda el 1 de enero de 2434. Ninguna carga trae fechas."""
    plan = _catalogo(["codigo", "precio"], [datetime(2434, 1, 1), 230000])
    assert [(c["code"], c["cambios"]) for c in plan["actualizar"]] == [("2434-1", {"price": 230000})]


def test_aplicar_guarda_solo_lo_que_cambia_y_deja_el_antes():
    plan = _catalogo(["codigo", "nombre"], ["1101", "Cuadro Hemático Completo"])
    with patch("app.services.db.get_catalog_item", return_value=TESTS[0]), \
         patch("app.services.db.update_catalog_item", return_value={**TESTS[0], "name": "x"}) as guardar, \
         patch("app.services.db.log_catalog_change"), patch("app.services.audit_db.registrar_lote") as historial:
        assert aplicar_catalogo(plan, "johan") == (0, 1, [])
    guardar.assert_called_once_with("catalog_tests", "1101", {"name": "Cuadro Hemático Completo"})
    assert historial.call_args.args[1][0][2]["name"] == {"antes": "Cuadro Hemático", "despues": "Cuadro Hemático Completo"}


# ── Motorizados: el ID ──────────────────────────────────────────────────────────────

def _moto(*filas, a_cargo=lambda courier_id: False):
    return imports_aplicar.plan_motorizados(_filas(filas, "motorizados"), MOTORIZADOS, a_cargo)


def test_con_el_id_se_cambian_el_nombre_el_telefono_y_si_esta_activo():
    plan = _moto(["id", "nombre", "telefono", "activo"], [1, "Alexander Ruiz", "310 111 1111", "si"],
                 [2, "Cesar", 3109999999, "si"], [3, "Pedro", "3103333333", "si"])
    assert [(c["id"], c["cambios"]) for c in plan["actualizar"]] == [
        ("m1", {"name": "Alexander Ruiz"}), ("m2", {"phone": "3109999999"}), ("m3", {"is_active": True})]
    assert plan["crear"] == [] and plan["errores"] == []


def test_un_id_que_no_existe_avisa_y_el_vacio_agrega_uno_nuevo():
    plan = _moto(["id", "nombre", "telefono"], [99, "Nadie", "3108888888"], [None, "Nuevo", "3107777777"])
    assert plan["crear"] == [{"name": "Nuevo", "phone": "3107777777"}] and plan["actualizar"] == []
    assert "no hay un motorizado con el ID 99" in plan["errores"][0] and "deja el ID vacío" in plan["errores"][0]


def test_sin_id_un_telefono_conocido_no_crea_otro_motorizado():
    plan = _moto(["nombre", "telefono"], ["Alexander Ruiz", "3101111111"])
    assert plan["crear"] == [] and plan["actualizar"] == []
    assert "pon su ID (1)" in plan["errores"][0]


def test_dos_motorizados_no_quedan_con_el_mismo_nombre_ni_telefono():
    plan = _moto(["id", "nombre", "telefono"], [1, "Cesar", "3102222222"])
    assert plan["actualizar"] == [] and len(plan["errores"]) == 2


def test_no_se_desactiva_por_carga_a_quien_tiene_clientes_o_zonas():
    plan = _moto(["id", "activo"], [1, "no"], [2, "no"], a_cargo=lambda courier_id: courier_id == "m1")
    assert [(c["id"], c["cambios"]) for c in plan["actualizar"]] == [("m2", {"is_active": False})]
    assert "trasládalos" in plan["errores"][0]
    with patch("app.imports_aplicar.tiene_a_cargo", return_value=True), \
         patch("app.services.db.update_courier") as guardar, patch("app.services.audit_db.registrar"):
        _, hechos, fallidos = imports_aplicar.aplicar_motorizados(plan)  # y se vuelve a mirar al aplicar
    assert hechos == 0 and fallidos and not guardar.called


def test_identificacion_es_la_cedula_y_no_el_id():
    assert archivo.mapa_automatico(["identificacion", "nombre"], "motorizados") == {"name": 1}


# ── Clientes: el NIT ────────────────────────────────────────────────────────────────

CLIENTES = [{"id": "c1", "clinic_name": "Vet Norte", "tax_id": "900111-1", "phone": "3001112233", "is_active": True},
            {"id": "c2", "clinic_name": "Dra. Ana Ruiz", "tax_id": None, "phone": "3004445566", "is_active": True}]


def _clientes(*filas, coincide=lambda a, b: False, **opciones):
    return imports.plan_clientes(_filas(filas, "clientes"), CLIENTES, coincide, **opciones)


def test_el_nit_no_se_pisa_aunque_el_nombre_sea_el_mismo():
    plan = _clientes(["nombre", "nit"], ["Vet Norte", "900999"])
    assert plan["crear"] == [] and plan["actualizar"] == []
    assert "El NIT no se cambia por carga" in plan["errores"][0]


def test_sin_nit_y_solo_parecido_se_completa_lo_vacio_y_se_avisa():
    """«Parecido» no es la llave: puede ser otro negocio. No se le pisa el teléfono ni el nombre."""
    plan = _clientes(["nombre", "telefono", "correo"], ["Ana Ruiz", "3009998877", "a@a.co"],
                     coincide=lambda a, b: "ana ruiz" in imports.norm(a) and "ana ruiz" in imports.norm(b))
    assert plan["actualizar"][0]["cambios"] == {"email": "a@a.co"}
    assert "Agrega el NIT" in plan["errores"][0]


def test_un_telefono_de_otro_cliente_ni_se_guarda_ni_crea_un_duplicado():
    plan = _clientes(["nombre", "nit", "telefono"], ["Vet Norte", "900111", "3004445566"],
                     ["Vet Nueva", "901000", "3001112233"])
    assert plan["crear"] == [] and plan["actualizar"] == []
    assert len(plan["errores"]) == 2 and all("ya es de" in e for e in plan["errores"])


def test_el_mismo_telefono_con_otro_formato_no_es_un_cambio():
    plan = _clientes(["nit", "telefono", "activo"], ["900111", "+57 300 111 2233", "Sí"])
    assert plan["iguales"] == 1 and plan["actualizar"] == [] and plan["errores"] == []


def test_activo_tambien_se_cambia_por_carga():
    plan = _clientes(["nit", "activo"], ["900111", "no"])
    assert plan["actualizar"][0]["cambios"] == {"is_active": False}
    assert plan["actualizar"][0]["antes"] == {"is_active": True}


# ── Ida y vuelta: lo que se descarga, sin tocarlo, no cambia nada ───────────────────

def _con_base():
    return (patch("app.services.db.list_couriers", return_value=MOTORIZADOS),
            patch("app.services.db.list_active_couriers", return_value=MOTORIZADOS[:2]),
            patch("app.services.db.list_catalog_tests", return_value=TESTS),
            patch("app.services.db.list_catalog_profiles", return_value=PERFILES),
            patch("app.services.db.list_clients_basic", return_value=CLIENTES),
            patch("app.services.maestros_db.asignaciones", return_value={"c1": "m2"}))


@pytest.fixture
def base():
    parches = _con_base()
    for p in parches:
        p.start()
    yield
    for p in parches:
        p.stop()


@pytest.mark.parametrize("tipo,total", [("portafolio", 3), ("motorizados", 3), ("clientes", 2)])
def test_la_lista_descargada_vuelve_a_entrar_sin_cambios_ni_avisos(base, tipo, total):
    from app.dashboard_import import TIPOS, _armar_plan
    encabezados, filas = archivo.leer_tabla(imports_exportar.exportar_xlsx(tipo), f"{tipo}.xlsx")
    mapa = archivo.mapa_automatico(encabezados, tipo)
    assert archivo.detectar_tipo(encabezados, list(TIPOS)) == tipo
    assert set(mapa) == set(archivo.CAMPOS[tipo]), "la lista trae todo lo que se puede cambiar"
    plan = _armar_plan(tipo, archivo.filas_con_mapa(filas, mapa))
    assert (plan["iguales"], plan["actualizar"], plan["crear"], plan["errores"]) == (total, [], [], [])


def test_en_el_excel_la_llave_va_como_texto_y_el_precio_como_numero(base):
    hoja = load_workbook(io.BytesIO(imports_exportar.exportar_xlsx("portafolio")))["Portafolio"]
    codigo = next(c for c in hoja["A"] if c.value == "2434-1")
    assert codigo.data_type == "s" and codigo.number_format == "@"
    assert hoja.column_dimensions["A"].number_format == "@", "también la fila nueva que se escriba debajo"
    assert hoja.cell(codigo.row, 3).value == 224000


def test_un_nombre_que_empieza_con_igual_no_se_vuelve_formula(base):
    with patch("app.services.db.list_couriers", return_value=[{**MOTORIZADOS[0], "name": "=1+1"}]):
        hoja = load_workbook(io.BytesIO(imports_exportar.exportar_xlsx("motorizados")))["Motorizados"]
    assert hoja["B2"].value == "=1+1" and hoja["B2"].data_type == "s"


# ── La pantalla ─────────────────────────────────────────────────────────────────────

@pytest.fixture
def web(base):
    app.config["TESTING"] = True
    c = app.test_client()
    with c.session_transaction() as s:
        s["dashboard_authenticated"] = True
        s["dashboard_username"] = "admin"
    return c


def test_la_pantalla_ofrece_tres_listas_con_su_llave_y_ninguna_casilla(web):
    html = web.get("/cargas").get_data(as_text=True)
    assert all(f"/cargas/exportar/{t}" in html for t in ("portafolio", "clientes", "motorizados"))
    assert "/cargas/exportar/precios" not in html and 'type="checkbox"' not in html
    assert all(f'<span class="status-badge">{llave}</span>' in html for llave in ("Código", "NIT", "ID"))


def test_la_vista_previa_dice_que_dato_cambia_de_que_a_que(web):
    datos = _xlsx([["id", "nombre", "activo"], [1, "Alexander Ruiz", "si"], [3, "Pedro", "si"]])
    html = web.post("/cargas/previsualizar", data={"tipo": "auto", "csv": (io.BytesIO(datos), "m.xlsx")},
                    content_type="multipart/form-data").get_data(as_text=True)
    assert "2 se actualizan," in html
    assert "<td>Alexander</td>" in html and "<td><strong>Alexander Ruiz</strong></td>" in html
    assert "<td>Activo</td>" in html and "<td>no</td>" in html and "<td><strong>sí</strong></td>" in html


def test_una_carga_grande_se_puede_confirmar(web):
    """Flask corta los campos de formulario en 500 KB: con los 888 clientes daba error 413."""
    plan = {"tipo": "portafolio", "actualizar": [], "crear": [], "relleno": "x" * 900_000}
    assert web.post("/cargas/aplicar", data={"plan": json.dumps(plan)}).status_code == 302


# ── Renombrar a un motorizado no deja su zona con alguien que no existe ─────────────

def test_la_zona_sigue_al_motorizado_por_su_id():
    zonas = [{"zone_number": 1, "courier_id": "m1", "courier_name": "Javier"}, {"zone_number": 2, "courier_id": None}]
    renombrados = [{"id": "m1", "name": "Javier Pérez"}, {"id": "m2", "name": "Jeeferson"}]
    assert zone_routing.courier_de_zona(1, renombrados, zonas)["name"] == "Javier Pérez"
    assert zone_routing.courier_de_zona(2, renombrados, zonas)["id"] == "m2", "sin id, el nombre de respaldo"
    assert zone_routing.courier_de_zona(1, renombrados[1:], zonas) is None, "el que está a cargo no está activo"
    assert zone_routing.courier_de_zona(None, renombrados, zonas) is None


def test_en_la_pantalla_de_motorizados_no_aparece_uno_de_mas_al_renombrar():
    from app.dashboard import _build_motorizados_context
    couriers = [{"id": "m1", "numero": 1, "name": "Javier Pérez", "phone": "3101111111", "is_active": True,
                 "chatwoot_conversation_id": "77"}]
    zonas = [{"zone_number": 1, "courier_id": "m1", "courier_name": "Javier", "courier_phone": ""}]
    with patch("app.dashboard.db.list_couriers", return_value=couriers), \
         patch("app.dashboard.db.list_courier_locality_coverage", return_value=[]), \
         patch("app.dashboard.db.list_territorial_zones", return_value=zonas), \
         patch("app.dashboard.db.list_territorial_neighborhoods", return_value=[
             {"locality_code": "suba", "locality_name": "Suba", "zone_number": 1, "courier_name": "Javier", "cantidad_barrios": 5}]), \
         patch("app.dashboard.maestros_db.list_municipios", return_value=[]):
        contexto = _build_motorizados_context([])
    assert [r["name"] for r in contexto["couriers_rows"]] == ["Javier Pérez"]
    assert contexto["couriers_rows"][0]["numero"] == 1
    assert contexto["couriers_rows"][0]["chatwoot_conversation_id"] == "77", "el chat de avisos salía siempre vacío"
    suba = next(r for r in contexto["localities_rows"] if r["locality_name"] == "Suba")
    assert suba["assigned_courier_name"] == "Javier Pérez"
