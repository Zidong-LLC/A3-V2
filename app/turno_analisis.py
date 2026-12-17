"""El turno en que el cliente agrega, quita, cambia o copia análisis de la orden que está cargando.

Decide si el mensaje es eso (y no una pregunta, una observación u otro dato) y qué se contesta. El
cálculo está en `cambios_analisis`; las órdenes ya registradas, en `cambio_registrada`.
"""
import re

from app import mismos_analisis, orden_analisis, sentido_analisis
from app.cambios_analisis import Cambio, Catalogo, calcular
from app.detectors import _es_negacion_pelada, _expresses_order_request, _is_bare_confirmation
from app.flow import ROUTE_REQUIRED_FIELDS, base_route_response, missing_route_field
from app.lectura_catalogo import normalizar
from app.orders import _analysis_settled_response, _menu_for_ambiguous_term, _order_confirmation_response
from app.salidas import pregunta_pendiente
from app.text import as_text_items, money

_PASOS = (None, "exam_type", "observations")
_OTRO_TEMA = ("another_order", "change_client", "new_branch", "new_or_unregistered_client", "cancel",
              "provides_client_identifier")
_NO_ES_EL_MOMENTO = ("_order_registered", "_pedido_offer_pending", "_pedido_awaiting_payment", "_stable_confirm_pending",
                     "_handoff_offer_pending", "_address_confirmation_pending")
_PREGUNTA = re.compile(r"\?|^(?:cuanto|que|cual|tienen|hacen|como|para que)\b"
                       r"|\b(?:quer(?:ia|iamos|emos)|quisier\w+)(?: \w+)? (?:consultar|preguntar|saber)|\b(?:consultar|preguntar|saber)(?:les|te|le)? (?:que|cual|cuanto|si|por)\b|\bme (?:confirm|indic|dic|dig)\w+ (?:que|cual|cuanto)\b")
_PRECIO = re.compile(r"\b(?:cuanto (?:vale|cuesta|sale|es|seria|cobran)|que (?:precio|valor|costo)|precio|valor|cuesta)\b")
_MUESTRA = re.compile(r"\b(?:que|cual|tipo de) (?:\w+ ){0,3}?(?:muestras?|tubos?)\b")
_CONSULTA = re.compile(r"\b(?:cuanto|precio|valor|vale|cuesta|costo|incluye|trae|demora|tarda|tienen|hacen|sirve|diferencia"
                       r"|que es|cual|ayun\w*|tubo|explic\w*|que muestra|tipo de muestra|consultar|preguntar)\b")
_SIN_ESO = re.compile(r"\b(?:sin eso|ningun[oa]?|nada de eso|no lo necesit\w+)\b")
_MARCAS_DE_MENU = ("_test_menu_options", "_profile_menu_options", "_test_menu_adds_to_profile", "_pending_offer_count",
                   "_mixed_request_text", "_awaiting_additional_test", "_correction_pending", "_profile_customizing",
                   "_offering_extra_analysis", "_analysis_inherited", "_diagnostic_label")


def aplicar(session: dict, prev: dict, campos: dict, modelo: dict, senal: str | None, mensaje: str,
            en_ruta: bool = True) -> dict | None:
    """La respuesta del turno, o None si no hay un cambio de análisis que aplicar.

    Con otros datos en el mismo mensaje deja los análisis puestos en `campos` y devuelve
    `{"sigue": True}`: el resto lo completa el recorrido de siempre. Si no hay cambio, la lista
    suelta que devuelva el modelo tampoco mueve lo guardado (la raíz de ERR-215)."""
    if senal == "another_order" and prev.get("patient_name") and campos.get("patient_name") in (None, prev["patient_name"]) \
            and missing_route_field(session, prev) == "exam_type" and mismos_analisis.los_pide(mensaje, prev):
        senal = None  # «la orden de Toto, los mismos de Greta» con la de Toto a medio cargar: es esta, no otra
    otro_momento = not en_ruta or senal in _OTRO_TEMA or any(prev.get(k) for k in _NO_ES_EL_MOMENTO)
    respuesta = _aplicar(session, prev, campos, modelo, mensaje, otro_momento)
    if respuesta is None and en_ruta and not any(prev.get(k) for k in _NO_ES_EL_MOMENTO) and orden_analisis.codigos(prev):
        campos.update({k: prev.get(k) for k in ("exam_type", "selected_tests", "removed_tests")})
    return respuesta


def _aplicar(session, prev, campos, modelo, mensaje, otro_momento) -> dict | None:
    if otro_momento and not mismos_analisis.los_pide(mensaje, prev):
        return None  # «otra orden para Toto, los mismos análisis» sí se copia: la abre el recorrido de siempre
    falta, texto = missing_route_field(session, prev), normalizar(mensaje)
    if falta == "client" or not (falta in _PASOS or mismos_analisis.los_pide(mensaje, prev) or any(modelo.values())):
        return None  # está dando otros datos: no se consulta el catálogo en vano

    copia = mismos_analisis.copiar(campos, prev, mensaje, falta)
    if otro_momento and not copia:
        return None
    orden = {k: v for k, v in (copia or {k: prev.get(k) for k in orden_analisis.CAMPOS}).items() if v not in (None, [], "")}
    if (prev.get("_test_menu_options") or prev.get("_profile_menu_options")) and orden_analisis.codigos(orden) and (
            _SIN_ESO.search(texto) or _es_negacion_pelada(mensaje)):
        return _responder(session, dict(prev), prev, Cambio(orden=orden, intro="Listo, sin eso."), falta)

    if not copia and (_is_bare_confirmation(mensaje) or _es_negacion_pelada(mensaje)):
        return None  # «sí» y «no» no nombran nada: no se lee el catálogo

    cambio = calcular(orden, mensaje, modelo, Catalogo(), campos.get("species") or prev.get("species"), bool(copia),
                      sacando=prev.get("_awaiting_additional_test") == "remove")
    if orden and not copia and _es_consulta(texto, cambio):
        return {"pregunta": _dato_del_catalogo(texto, orden, cambio)}
    if not (cambio.nombro or copia) or not cambio.cambia or not _es_un_cambio(prev, falta, texto, cambio, bool(copia)):
        return None
    if not orden and cambio.entran + len(cambio.desconocidos) + (1 if cambio.entran and cambio.dudas else 0) < 2:
        return None  # un solo análisis en una orden vacía: lo resuelve el paso de siempre
    if cambio.cual_sale:
        return base_route_response(_cual_sale(cambio), {**prev, **cambio.orden, "_awaiting_additional_test": "remove"})
    return _responder(session, campos, prev, cambio, falta, otro_momento)


def _cual_sale(cambio: Cambio) -> str:
    nombres = [f"{f['code']} {f.get('name') or ''}".strip() for f in cambio.cual_sale]
    return f"¿Cuál quito: {' o '.join(nombres)}?"


def _es_un_cambio(prev, falta, texto, cambio, copia) -> bool:
    if copia:
        return True
    if _es_consulta(texto, cambio):
        return False
    if _PREGUNTA.search(texto) and not (_expresses_order_request(texto) or sentido_analisis.hay_verbo(texto)):
        if _CONSULTA.search(texto) or not cambio.coincide_con_el_modelo:
            return False  # «¿cuánto vale el 1701?» pregunta; «¿el 1701 también me lo haces?» pide
    if (sentido_analisis.hay_verbo(texto) or cambio.salen) and falta in _PASOS:
        return True
    if falta == "exam_type" or prev.get("_offering_extra_analysis") or prev.get("_awaiting_additional_test"):
        return True
    # En otro paso («calle 1101», «sospecha de hemoparásitos») solo si el modelo también lo leyó así.
    return falta != "observations" and cambio.coincide_con_el_modelo


def _es_consulta(texto: str, cambio: Cambio) -> bool:
    """«¿Qué muestra necesitan para el T4?», «¿cuánto vale el 1404?»: pregunta, no pide."""
    return bool(cambio.menciones and _PREGUNTA.search(texto) and _CONSULTA.search(texto)) and not (
        cambio.coincide_con_el_modelo or sentido_analisis.hay_orden_de_cambio(texto))


def _dato_del_catalogo(texto: str, orden: dict, cambio: Cambio) -> str | None:
    """El precio o la muestra de lo que preguntó, no de la orden entera. None: lo contesta el modelo."""
    precio = _PRECIO.search(texto)
    pregunta = precio or _MUESTRA.search(texto)
    if not pregunta:
        return None
    tiene = set(orden_analisis.codigos(orden))
    por = ([m for m in cambio.menciones if m.lugar > pregunta.start()]
           or [m for m in cambio.menciones if m.codigo not in tiene] or cambio.menciones)
    if precio:
        return " ".join(f"{m.codigo} {m.fila['name']} vale {money(m.fila.get('price'))}." for m in por)
    if not all(m.fila.get("sample") and "consultar" not in m.fila["sample"] for m in por):
        return None
    return " ".join(f"Para {m.codigo} {m.fila['name']} la muestra es: {m.fila['sample']}." for m in por)


def _trae_otros_datos(prev: dict, campos: dict) -> bool:
    return any(campos.get(k) and campos.get(k) != prev.get(k) for k in ROUTE_REQUIRED_FIELDS if k != "exam_type")


def _responder(session, campos, prev, cambio, falta, sigue=False) -> dict:
    orden, intro, dudas = cambio.orden, cambio.intro, cambio.dudas
    nuevo = dict(campos)
    for clave in (*orden_analisis.CAMPOS, *_MARCAS_DE_MENU):
        nuevo.pop(clave, None)
    nuevo.update({k: orden.get(k) for k in ("exam_type", "selected_tests", "removed_tests")})
    nuevo.update({k: v for k, v in orden.items() if k.startswith("_") and v is not None})
    cola = [t for t in as_text_items(nuevo.pop("_pending_ambiguous_items", None)) if t not in dudas]
    utiles, perdidas = [], []
    for termino in dudas:
        (utiles if _menu_for_ambiguous_term(dict(nuevo), termino) else perdidas).append(termino)
    if perdidas:
        perdido = f"No encontré «{'» ni «'.join(perdidas)}» en el catálogo: dime el nombre completo o el código."
        intro, cambio.aviso = f"{intro} {perdido}", f"{cambio.aviso} {perdido}".strip()
    if utiles or cola:
        nuevo["_pending_ambiguous_items"] = utiles + cola
    if sigue or _trae_otros_datos(prev, campos):
        if not prev.get("_order_registered"):  # si no, son los de la orden que se va a abrir
            campos.clear()
            campos.update(nuevo)
        return {"sigue": True, "analisis": {k: nuevo.get(k) for k in orden_analisis.CAMPOS}, "fijar": not sigue,
                "aviso": cambio.aviso}
    for clave, valor in prev.items():
        if nuevo.get(clave) in (None, "") and clave not in (*orden_analisis.CAMPOS, *_MARCAS_DE_MENU):
            nuevo[clave] = valor
    if not nuevo.get("exam_type") and not nuevo.get("_pending_ambiguous_items"):
        return pregunta_pendiente(session, nuevo, intro + " ")
    ahora = missing_route_field(session, nuevo)
    if (falta is None or prev.get("_correction_pending")) and ahora is None and not nuevo.get("_pending_ambiguous_items"):
        return _order_confirmation_response(nuevo, intro)
    if ahora not in _PASOS:
        return pregunta_pendiente(session, nuevo, intro + " ")
    return _analysis_settled_response(session, nuevo, intro)
