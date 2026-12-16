"""El dato que da el cliente manda sobre la etiqueta del modelo, y de cualquier paso se puede
salir (decisión 027, ERR-210 a ERR-212).

Charlas enteras con `Charla` (sin el modelo real): el cliente contesta BIEN y el modelo le pone
una etiqueta equivocada. El turno tiene que terminar igual que con la etiqueta correcta.
"""
import itertools

import pytest

from app import salidas
from app.services import ai
from tests import simulador_charla as sim

_PASOS = ("Nube", "Felino", "Persa", "Hembra", "5 años", "Ana Prueba", "Hoy")


def _hasta(n):
    def llegar():
        c = sim.hasta_la_direccion()
        for mensaje, senal in [("si", "affirm"), ("Dra Prueba", "provides_requested_data")][:n]:
            c.dice(mensaje, senal)
        for mensaje in _PASOS[:max(0, n - 2)]:
            c.dice(mensaje)
        return c
    return llegar


DATO = "provides_requested_data"
# paso → (cómo se llega, respuesta natural, señal correcta, lo que capta el modelo)
PASOS = {
    "direccion": (_hasta(0), "si esa esta bien", "affirm", {}),
    "medico": (_hasta(1), "Dr Carlos Rojas", DATO, None),
    "paciente": (_hasta(2), "Toby", DATO, None),
    "especie": (_hasta(3), "Canino", DATO, None),
    "raza": (_hasta(4), "Labrador", DATO, None),
    "sexo": (_hasta(5), "macho", DATO, None),
    "edad": (_hasta(6), "3 años", DATO, None),
    "propietario": (_hasta(7), "Laura Gomez", DATO, None),
    "fecha": (_hasta(8), "ayer", DATO, None),
    "analisis": (_hasta(9), "1101", DATO, {"selected_tests": ["1101"]}),
    "oferta": (sim.hasta_la_oferta, "asi esta bien", "negate", {}),
    "observacion": (sim.hasta_la_observacion, "esta en ayunas", DATO, {"observations": "esta en ayunas"}),
    "resumen": (sim.hasta_el_resumen, "correcto", "affirm", {}),
    "otra_orden": (sim.con_una_orden, "ya no tengo mas", "farewell", {}),
    "pago": (sim.hasta_el_pago, "en efectivo al mensajero", DATO, {"payment_method": "contraentrega"}),
    "reoferta": (sim.hasta_la_reoferta, "si todo igual", "affirm", {}),
}
DATOS_DE_LA_ORDEN = ("medico", "paciente", "especie", "raza", "sexo", "edad", "propietario", "fecha", "analisis")


def _foto(c):
    datos = {k: str(v) for k, v in c.datos.items() if k in sim._CAMPOS and v}
    return c.ultimo, c.sesion["phase_current"], len(c.ordenes), datos


@pytest.mark.parametrize("paso", PASOS)
def test_una_etiqueta_equivocada_no_cambia_el_turno(paso):
    llegar, mensaje, correcta, capta = PASOS[paso]
    bien = llegar()
    bien.dice(mensaje, correcta, capta=capta)
    esperado, distintas = _foto(bien), []
    lecturas = itertools.chain(((s, "route_scheduling") for s in sim.SENALES),
                               ((correcta, i) for i in ("results", "accounting", "new_client", "unknown")))
    for senal, intencion in lecturas:
        c = llegar()
        c.dice(mensaje, senal, capta=capta, intencion=intencion)
        if _foto(c) != esperado:
            distintas.append((senal, intencion, c.ultimo[:90]))
    assert not distintas


@pytest.mark.parametrize("senal", ("cancel", DATO, "unclear"))
@pytest.mark.parametrize("frase", ("cancelar", "cancela la orden", "quiero volver al menú", "salir", "volver atrás",
                                   "me equivoqué", "ya no quiero", "empezar de nuevo"))
@pytest.mark.parametrize("paso", PASOS)
def test_una_salida_nunca_se_guarda_como_dato_ni_registra(paso, frase, senal):
    if paso in ("otra_orden", "pago") and frase == "cancela la orden":
        pytest.skip("con la orden registrada va a operaciones: se prueba aparte")
    c = PASOS[paso][0]()
    ordenes, antes = len(c.ordenes), c.ultimo
    c.dice(frase, senal)
    guardados = [k for k, v in c.datos.items() if k in sim._CAMPOS and str(v).lower() == frase]
    assert not guardados
    assert len(c.ordenes) == ordenes
    assert c.ultimo != antes


@pytest.mark.parametrize("paso", [p for p in DATOS_DE_LA_ORDEN if p not in ("medico", "paciente")])
def test_cancelar_descarta_y_conserva_al_cliente_y_al_medico(paso):
    c = PASOS[paso][0]()
    c.dice("cancelar", "unclear")
    assert "descarto la orden de Nube" in c.ultimo
    assert not c.datos.get("patient_name") and c.datos["requesting_doctor"] == "Dra Prueba"
    assert c.datos["_client_found"]


def test_menu_a_mitad_de_la_orden_y_empezar_otra():
    c = PASOS["sexo"][0]()
    c.dice("menú", "unclear")
    assert "volvemos al menú" in c.ultimo and "no quedó registrada" in c.ultimo
    c.dice("1", "unclear", capta={})
    assert "nombre del paciente" in c.ultimo and not c.datos.get("species")


def test_volver_retrocede_un_paso_y_sigue():
    c = PASOS["raza"][0]()
    c.dice("volver", "unclear")
    assert "«felino»" in c.ultimo and "canino, felino" in c.ultimo
    c.dice("Canino")
    assert c.datos["species"] == "Canino" and "raza" in c.ultimo


def test_volver_desde_la_oferta_cambia_el_analisis():
    c = sim.hasta_la_oferta()
    c.dice("volver", "unclear")
    c.dice("1601", capta={"selected_tests": ["1601"]})
    assert c.datos["selected_tests"] == ["1601"]


@pytest.mark.parametrize("llegar", (sim.hasta_la_oferta, sim.hasta_la_observacion, sim.hasta_el_resumen))
@pytest.mark.parametrize("respuesta,cancela", (("1", True), ("si", True), ("cancelar", True), ("2", False), ("no", False)))
def test_cancelar_con_la_orden_casi_lista_confirma_antes(llegar, respuesta, cancela):
    """En Colombia «cancelar» también es pagar: con la orden casi lista se pregunta."""
    c = llegar()
    pregunta = c.ultimo[-60:]
    c.dice("cancelar", "unclear")
    assert "¿Quieres cancelar esta orden?" in c.ultimo and "\n1. " in c.ultimo
    c.dice(respuesta, "unclear", capta={})
    if cancela:
        assert "descarto la orden" in c.ultimo
    else:
        assert pregunta in c.ultimo and c.datos["patient_name"] == "Nube"


@pytest.mark.parametrize("llegar", (sim.con_una_orden, sim.hasta_el_pago))
def test_cancelar_con_la_orden_registrada_repite_la_pregunta(llegar):
    c = llegar()
    c.dice("cancelar", "cancel", capta={})
    assert "no te entendí bien" in c.ultimo and "\n2. " in c.ultimo and c.pedido


def test_anular_con_la_orden_registrada_sigue_yendo_a_operaciones():
    c = sim.con_una_orden()
    c.dice("anula la orden", "cancel", capta={})
    assert "operaciones" in c.ultimo


def test_cancelar_la_segunda_orden_no_pierde_la_primera():
    c = sim.hasta_la_reoferta()
    c.dice("1")
    c.dice("Toby")
    c.dice("menú", "unclear")
    assert "continuamos con el pago" in c.ultimo
    c.dice("2")
    c.dice("1")
    assert len(c.ordenes) == 1 and c.pedidos_cerrados[0]["pago"] == "contraentrega"


@pytest.mark.parametrize("frase", ("cancelar", "menú", "salir", "volver"))
def test_salir_cuando_se_pide_el_nit_no_busca_una_clinica(frase):
    c = sim.Charla()
    c.dice("Hola")
    c.dice("1")
    c.dice(frase, "unclear", capta={"clinic_name": frase})
    assert "Programar análisis" in c.ultimo and not c.datos.get("clinic_name")


# ── Lo que SÍ pide el cliente sigue funcionando ───────────────────────────────────────

def test_cancelar_dicho_con_el_dato_se_respeta():
    c = PASOS["raza"][0]()
    c.dice("es persa pero mejor cancela esa orden", "cancel", capta={"breed": "persa"})
    assert "descarto la orden de Nube" in c.ultimo


def test_cancelar_sin_respaldo_en_el_mensaje_pregunta_antes_de_borrar():
    c = PASOS["raza"][0]()
    c.dice("mmm espera un momento", "cancel", capta={})
    assert "¿Quieres cancelar esta orden?" in c.ultimo and c.datos["patient_name"] == "Nube"


def test_otra_orden_para_otro_paciente_se_respeta():
    c = sim.hasta_la_observacion()
    c.dice("sin observaciones, y cargame otra orden para otro paciente", "another_order",
           capta={"observations": "sin observaciones"})
    assert len(c.ordenes) == 1


def test_resultados_dicho_con_palabras_se_respeta():
    c = PASOS["raza"][0]()
    c.dice("¿ya están los resultados de la semana pasada?", DATO, capta={}, intencion="results")
    assert c.sesion["intent_current"] == "results"


def test_otro_servicio_por_una_palabra_suelta_se_repregunta_una_vez():
    c = PASOS["raza"][0]()
    c.dice("hmm", "unclear", capta={}, intencion="accounting")
    assert "no te entendí bien" in c.ultimo and "raza" in c.ultimo and not c.ordenes
    c.dice("hmm", "unclear", capta={}, intencion="accounting")
    assert c.sesion["phase_current"] == "fase_7_escalado"


def test_si_ademas_pregunta_algo_no_se_pierde_la_respuesta():
    c = PASOS["raza"][0]()
    c.dice("Persa, ¿hacen descuento a fundaciones?", "cancel", capta={"breed": "Persa"},
           texto="Eso lo revisa administración. ¿El paciente es macho o hembra?")
    assert "administración" in c.ultimo and c.datos["breed"] == "Persa"


@pytest.mark.parametrize("senal", (DATO, "off_topic", "cancel"))
def test_el_dato_que_viene_con_una_pregunta_no_se_pierde(senal):
    """«Persa, ¿a qué hora pasan?» contestaba la hora y volvía a preguntar la raza."""
    c = PASOS["raza"][0]()
    c.dice("Persa, ¿hasta qué hora pasan?", senal, capta={"breed": "Persa"})
    assert c.datos["breed"] == "Persa" and "macho o hembra" in c.ultimo


@pytest.mark.parametrize("senal", (DATO, "correction", "affirm", "unclear"))
def test_corregir_un_dato_desde_el_resumen_vuelve_a_mostrar_el_resumen(senal):
    """Contestaba «¿Qué análisis quieres agregar?», o registraba sin mostrar el cambio."""
    c = sim.hasta_el_resumen()
    c.dice("quiero corregir la raza", "correction", capta={})
    c.dice("Siames", senal, capta={"breed": "Siames"})
    assert "Siames" in c.ultimo and "¿Confirmas estos datos?" in c.ultimo and not c.ordenes
    c.dice("si", "affirm", capta={})
    assert c.ordenes[0]["breed"] == "Siames"


@pytest.mark.parametrize("mensaje", ("no la canceles", "cancela la de Nube y cárgame otra", "cancelamos contraentrega",
                                     "si no me equivoco es persa", "me equivoqué de paciente", "el anterior", "Nube", ""))
def test_no_es_una_salida(mensaje):
    assert salidas.que_pide(mensaje) is None


# ── GPT-6 Luna ────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("esfuerzo,lleva_temperatura", (("none", True), ("low", False)))
def test_el_modelo_recibe_la_temperatura_solo_sin_razonamiento(monkeypatch, esfuerzo, lleva_temperatura):
    """Luna responde 400 a `temperature` si razona, y sin el parámetro razona en «medium»."""
    enviado = {}

    def crear(**kwargs):
        enviado.update(kwargs)
        return type("R", (), {"usage": None, "choices": [
            type("C", (), {"message": type("M", (), {"content": "{}"})})]})

    monkeypatch.setattr(ai, "OPENAI_REASONING_EFFORT", esfuerzo)
    monkeypatch.setattr(ai._client.chat.completions, "create", crear)
    monkeypatch.setattr(ai.system_db, "registrar", lambda *_a, **_k: None)
    ai._completar([], {"type": "json_object"}, 0.3, "prueba")
    assert enviado["reasoning_effort"] == esfuerzo and ("temperature" in enviado) is lleva_temperatura
