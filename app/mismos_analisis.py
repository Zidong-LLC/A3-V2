"""«Los mismos análisis»: se copian de la orden anterior del pedido, no de lo que recuerde el modelo.

En la prueba del 16/12 el bot dijo «los mismos: Perfil Prequirúrgico IV y Cortisol en Orina» y
registró solo el perfil: $44.000 que el cliente pidió y nadie cargó (ERR-214). El pedido ya guarda
cada orden con sus códigos (`_pedido_profiles`, lo que después se factura): de ahí se copia.
"""
import re

from app import catalog
from app.detectors import _is_same_as_previous
from app.services import db
from app.text import tokenize

_COSA = r"(?:analisis|examen|examenes|prueba|pruebas|perfil|perfiles|estudio|estudios)"
_MISMOS = re.compile(rf"\bmism[oa]s? (?:tipo de )?{_COSA}\b|\b{_COSA} (?:(?:que|sean|son|los|las|de|la) ){{0,3}}(?:mism[oa]s?|igual(?:es)?)\b"
                     rf"|\bigual(?:es)? {_COSA}\b")
_REPITE = re.compile(r"\b(?:mism[oa]s?|igual(?:es)?|siempre|otra|anterior)\b")  # «los mismos», cuando se pregunta el análisis
# «los mismos menos el cortisol»: no es una copia, y adivinar qué se saca sería cobrar mal.
_EXCEPCION = re.compile(r"\b(?:menos|excepto|salvo|pero|quit\w*|sac\w*|cambi\w*)\b|\bsin (?!observaci)")


def los_pide(mensaje: str) -> bool:
    return bool(_MISMOS.search(" ".join(tokenize(mensaje))))


def copiar(campos: dict, prev: dict, mensaje: str, falta: str | None) -> dict:
    """Los campos del análisis de la orden anterior si el cliente pidió «los mismos»; vacío si no."""
    texto = " ".join(tokenize(mensaje))
    pide = _MISMOS.search(texto) or (falta == "exam_type" and _is_same_as_previous(mensaje) and _REPITE.search(texto))
    anterior = _la_orden(prev, texto) if pide and not _EXCEPCION.search(texto) else None
    if not anterior:
        return {}
    base = anterior.get("base_profile") or {}
    codigos = [str(p["code"]) for p in [base, *(anterior.get("extra_profiles") or [])] if p.get("code")]
    perfiles = {str(p["code"]): p for p in db.get_catalog_profiles_by_codes(codigos)} if codigos else {}
    if set(codigos) - set(perfiles):
        return {}  # A3 lo sacó del catálogo: se pregunta, como siempre
    sueltos = [str(t["code"]) for t in anterior.get("added_tests") or [] if t.get("code")]
    quitados = [str(t["code"]) for t in anterior.get("removed_tests") or [] if t.get("code")]
    # «los mismos y un coprológico»: lo que nombró después se suma.
    if resto := texto[pide.end():].strip():
        nombrados = catalog.resolve_tests(resto, db.list_catalog_tests(limit=5000),
                                          campos.get("species") or prev.get("species"), collect_partial=True)
        sueltos += [str(t["code"]) for t in nombrados.tests if nombrados.status == catalog.EXACT
                    and str(t["code"]) not in sueltos]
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
    perfiles, fichas = prev.get("_pedido_profiles") or [], prev.get("_pedido_ordenes") or []
    if len(perfiles) == len(fichas):
        for perfil, ficha in zip(reversed(perfiles), reversed(fichas)):
            nombre = " ".join(tokenize(str(ficha.get("patient_name") or "")))
            if nombre and re.search(rf"\b{re.escape(nombre)}\b", texto):
                return perfil
    return perfiles[-1] if perfiles else None
