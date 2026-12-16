"""«Los mismos análisis» copia TODO lo de la orden anterior (ERR-214).

Prueba real del 16/12 por WhatsApp: la primera orden llevaba un perfil y un análisis agregado; a la
segunda, pedida con «quiero hacerle los mismos análisis», le faltó el agregado y se cobró de menos.
"""
import pytest

from app import mismos_analisis
from tests import simulador_charla as sim

DATO = "provides_requested_data"
TOTO = {"patient_name": "Toto", "species": "Canino", "breed": "Salchicha", "sex": "Macho", "patient_age": "2 años"}
PRIMERA = {"codigo": "658", "sueltos": ["1601"], "total": 170500}


def _primera_orden():
    """Perfil 658 + 1601, registrada, y la segunda abierta esperando el paciente."""
    c = sim.hasta_la_direccion()
    c.dice("si", "affirm")
    c.dice("Dr Prueba")
    sim.cargar_paciente(c, nombre="Greta")
    c.dice("658", capta={"exam_type": "658"})
    c.dice("1", "affirm", capta={})
    c.dice("1601", capta={"selected_tests": ["1601"]})
    c.dice("2", "negate", capta={})
    c.dice("2", "negate", capta={})
    c.dice("si", "affirm", capta={})
    return c


def _segunda():
    c = _primera_orden()
    c.dice("1", "another_order", capta={})
    c.dice("1", "affirm", capta={})
    return c


def _lleva(c):
    return {"codigo": c.datos.get("_selected_profile_code"), "sueltos": c.datos.get("selected_tests"),
            "total": sum(p["total_estimated"] for p in c.datos["_pedido_profiles"][-1:])}


# Lo que el modelo alcanzó a captar de los análisis: la copia no depende de eso.
LECTURAS = ({}, {"exam_type": "Perfil Senior Felino II"}, {"exam_type": "los mismos análisis"},
            {"exam_type": "Perfil Senior Felino II", "selected_tests": ["1601"]},
            {"exam_type": "Perfil Senior Felino II y Parcial de Orina"})


@pytest.mark.parametrize("senal", ("another_order", "same_as_previous", DATO))
@pytest.mark.parametrize("capta", LECTURAS)
def test_la_charla_de_la_prueba_registra_los_dos_analisis(capta, senal):
    c = _segunda()
    c.dice("Toto es un perro salchicha macho de 2 años quiero hacerle los mismos análisis", senal, capta={**TOTO, **capta})
    assert "propietario" in c.ultimo
    assert {k: c.datos.get(k) for k in TOTO} == TOTO
    assert _lleva(c)["codigo"] == "658" and c.datos["selected_tests"] == ["1601"]
    c.dice("José")
    c.dice("Ayer")
    c.dice("2", "negate", capta={})
    assert "$170.500" in c.ultimo
    c.dice("si", "affirm", capta={})
    assert len(c.ordenes) == 2 and _lleva(c) == PRIMERA


@pytest.mark.parametrize("mensaje", ("los mismos", "los mismos análisis", "lo mismo", "los mismos análisis de Greta",
                                     "los mismos exámenes por favor"))
@pytest.mark.parametrize("senal", ("same_as_previous", DATO))
def test_los_mismos_cuando_se_pregunta_el_analisis(mensaje, senal):
    c = _segunda()
    sim.cargar_paciente(c, nombre="Toto")
    assert "análisis" in c.ultimo
    c.dice(mensaje, senal, capta={})
    assert c.datos["_selected_profile_code"] == "658" and c.datos["selected_tests"] == ["1601"]


def test_los_mismos_y_otro_mas_suma_el_que_nombro():
    c = _segunda()
    sim.cargar_paciente(c, nombre="Toto")
    c.dice("los mismos análisis y un coprológico", capta={"selected_tests": ["1701"]})
    assert c.datos["_selected_profile_code"] == "658" and sorted(c.datos["selected_tests"]) == ["1601", "1701"]


@pytest.mark.parametrize("capta", ({}, {"exam_type": "Perfil Senior Felino II + Parcial de Orina + Coprológico"}))
@pytest.mark.parametrize("senal", ("another_order", DATO))
def test_todo_junto_con_un_analisis_mas(capta, senal):
    """Con Luna: el agregado se perdía porque un candado no reconocía «mismos exámenes» y lo borraba."""
    c = _segunda()
    c.dice("toto canino salchicha macho 2 años de jose, mismos examenes de la otra y un coprologico", senal,
           capta={**TOTO, "owner_name": "José", **capta})
    assert c.datos["_selected_profile_code"] == "658" and sorted(c.datos["selected_tests"]) == ["1601", "1701"]
    c.dice("ayer")
    assert sorted(c.datos["selected_tests"]) == ["1601", "1701"]


def test_pedida_desde_la_oferta_de_otra_orden():
    c = _primera_orden()
    c.dice("otra orden para Toto, perro salchicha macho de 2 años, los mismos análisis", "another_order", capta=TOTO)
    c.dice("1", "affirm", capta={})
    assert c.datos["patient_name"] == "Toto"
    assert c.datos["_selected_profile_code"] == "658" and c.datos["selected_tests"] == ["1601"]


PEDIDO = {"_pedido_profiles": [{"base_profile": {"code": None}, "added_tests": [{"code": "1101"}]},
                               {"base_profile": {"code": None}, "added_tests": [{"code": "1701"}]}],
          "_pedido_ordenes": [{"patient_name": "Greta"}, {"patient_name": "Toto"}]}


@pytest.mark.parametrize("mensaje,codigo", (("los mismos análisis de Greta", "1101"), ("los mismos análisis", "1701")))
def test_copia_la_orden_del_paciente_que_nombro_o_la_ultima(mensaje, codigo, monkeypatch):
    monkeypatch.setattr(mismos_analisis.db, "list_catalog_tests", lambda **_k: list(sim.ANALISIS.values()))
    assert mismos_analisis.copiar({}, PEDIDO, mensaje, None)["selected_tests"] == [codigo]


@pytest.mark.parametrize("mensaje", ("el mismo propietario y análisis 1101", "el mismo médico", "los mismos menos el cortisol",
                                     "los mismos análisis pero sin el coprológico", "los mismos datos"))
def test_no_copia_si_no_pidio_los_mismos_analisis(mensaje):
    assert mismos_analisis.copiar({}, PEDIDO, mensaje, "patient_name") == {}


def test_sin_orden_anterior_no_inventa_nada():
    assert mismos_analisis.copiar({}, {}, "los mismos análisis", "exam_type") == {}
