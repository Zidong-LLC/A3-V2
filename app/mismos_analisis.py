"""«Los mismos análisis»: se copian de la orden anterior del pedido, no de lo que recuerde el modelo.

En la prueba del 16/12 el bot dijo «los mismos: Perfil Prequirúrgico IV y Cortisol en Orina» y
registró solo el perfil: $44.000 que el cliente pidió y nadie cargó (ERR-214). El pedido ya guarda
cada orden con sus códigos (`_pedido_profiles`, lo que después se factura): de ahí se copia.
"""
import re

from app.detectors import _is_same_as_previous
from app.services import db
from app.text import tokenize

_COSA = r"(?:analisis|examen|examenes|prueba|pruebas|perfil|perfiles|estudio|estudios)"
_MISMOS = re.compile(rf"\bmism[oa]s? (?:tipo de )?{_COSA}\b|\b{_COSA} (?:(?:que|sean|son|los|las|de|la) ){{0,3}}(?:mism[oa]s?|igual(?:es)?)\b"
                     rf"|\bigual(?:es)? {_COSA}\b")
_REPITE = re.compile(r"\b(?:mism[oa]s?|igual(?:es)?|siempre|otra|anterior)\b")  # «los mismos», cuando se pregunta el análisis
# Dictando al paciente: «Nala, labradora de 3 años, lo mismo de Greta». «El mismo dueño» no es esto.
_DICTADO = re.compile(r"\b(?:lo mismo|los mismos|las mismas|igual (?:que|a) (?:la|el|lo) anterior)\b"
                      r"(?! (?:(?:de|del|la|el) )?(?:due\w+|propietari\w+|doctor\w*|medic\w+|datos|direcci\w+|veterinari\w+|clinic\w+|raza|edad))")


def los_pide(mensaje: str, prev: dict | None = None) -> bool:
    texto = " ".join(tokenize(mensaje))
    return bool(_MISMOS.search(texto) or _dictado(texto, prev or {}))


def _dictado(texto: str, prev: dict) -> bool:
    """A «¿seguimos con los mismos datos?», «los mismos» confirma médico y dirección, no análisis:
    ahí hace falta que diga de quién («lo mismo de Greta»)."""
    return bool(_DICTADO.search(texto)) and (not prev.get("_stable_confirm_pending") or bool(_nombrada(prev, texto)))


def copiar(campos: dict, prev: dict, mensaje: str, falta: str | None) -> dict:
    """Los campos del análisis de la orden anterior si el cliente pidió «los mismos»; vacío si no.

    Lo que sume, quite o cambie en el mismo mensaje lo aplica después `cambios_analisis`."""
    texto = " ".join(tokenize(mensaje))
    pide = (_MISMOS.search(texto) or (falta == "exam_type" and _is_same_as_previous(mensaje) and _REPITE.search(texto))
            or (not prev.get("exam_type") and _dictado(texto, prev)))
    anterior = _la_orden(prev, texto) if pide else None
    return desde_el_pedido(anterior) if anterior else {}


def desde_el_pedido(anterior: dict) -> dict:
    """Los campos del análisis a partir del `profile` guardado en el pedido; vacío si algo ya no existe."""
    base = anterior.get("base_profile") or {}
    codigos = [str(p["code"]) for p in [base, *(anterior.get("extra_profiles") or [])] if p.get("code")]
    perfiles = {str(p["code"]): p for p in db.get_catalog_profiles_by_codes(codigos)} if codigos else {}
    if set(codigos) - set(perfiles):
        return {}  # A3 lo sacó del catálogo: se pregunta, como siempre
    sueltos = [str(t["code"]) for t in anterior.get("added_tests") or [] if t.get("code")]
    quitados = [str(t["code"]) for t in anterior.get("removed_tests") or [] if t.get("code")]
    if not codigos and not sueltos:
        return {}
    copia = {"exam_type": base.get("name"), "selected_tests": sueltos or None, "removed_tests": quitados or None}
    if codigos:
        principal, *otros = (perfiles[c] for c in codigos)
        copia.update(exam_type=principal["name"], _selected_profile_code=str(principal["code"]),
                     _selected_profile_name=principal["name"], _selected_profile_price=int(principal.get("price") or 0),
                     _selected_profile_description=principal.get("description") or "", _profile_detail_offered=True)
        if otros:
            copia["_extra_profiles"] = [{k: p.get(k) for k in ("code", "name", "price")} for p in otros]
    return copia


def _la_orden(prev: dict, texto: str) -> dict | None:
    """La del paciente que nombró («los mismos análisis de Greta»); si no nombró a nadie, la última."""
    perfiles = prev.get("_pedido_profiles") or []
    return _nombrada(prev, texto) or (perfiles[-1] if perfiles else None)


def _nombrada(prev: dict, texto: str) -> dict | None:
    perfiles, fichas = prev.get("_pedido_profiles") or [], prev.get("_pedido_ordenes") or []
    if len(perfiles) == len(fichas):
        for perfil, ficha in zip(reversed(perfiles), reversed(fichas)):
            nombre = " ".join(tokenize(str(ficha.get("patient_name") or "")))
            if nombre and re.search(rf"\b{re.escape(nombre)}\b", texto):
                return perfil
    return None
