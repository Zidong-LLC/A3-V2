"""Los análisis que tiene una orden, y cómo se suman y se quitan (ERR-215).

Una sola forma de mirar y de escribir lo que se cobra: perfil principal, perfiles adicionales y
análisis sueltos. Trabaja sobre los campos de la sesión y no sabe nada de mensajes ni de frases.
"""
from app.lectura_catalogo import leer, plano
from app.services import db
from app.text import as_text_items

CAMPOS = ("exam_type", "selected_tests", "removed_tests", "_selected_profile_code", "_selected_profile_name",
          "_selected_profile_price", "_selected_profile_description", "_profile_detail_offered", "_extra_profiles")
LO_QUE_SE_COBRA = ("_selected_profile_code", "_extra_profiles", "selected_tests", "removed_tests")


def sembrar(campos: dict) -> None:
    """Deja en `selected_tests` el análisis único que solo estaba escrito en `exam_type`."""
    if campos.get("_selected_profile_code") or as_text_items(campos.get("selected_tests")) or not campos.get("exam_type"):
        return
    filas = db.get_tests_by_codes_or_names([campos["exam_type"]])
    if not filas:
        filas = [m.fila for m in leer(campos["exam_type"], db.list_catalog_tests(limit=5000), []).menciones]
    if filas:
        campos["selected_tests"] = [str(f["code"]) for f in filas]


def perfiles(campos: dict) -> list[dict]:
    base = [{"code": str(campos["_selected_profile_code"]), "name": campos.get("_selected_profile_name"),
             "price": campos.get("_selected_profile_price")}] if campos.get("_selected_profile_code") else []
    return base + list(campos.get("_extra_profiles") or [])


def codigos(campos: dict) -> list[str]:
    return [str(p["code"]) for p in perfiles(campos)] + as_text_items(campos.get("selected_tests"))


def incluidos(campos: dict, tests: list[dict]) -> dict[str, dict]:
    """Los análisis del catálogo que los perfiles de la orden traen adentro, según su descripción."""
    partes = [campos.get("_selected_profile_description") or ""]
    if extras := [str(p["code"]) for p in campos.get("_extra_profiles") or []]:
        partes += [p.get("description") or "" for p in db.get_catalog_profiles_by_codes(extras)]
    # Se lee como a un cliente: «BUN/UREA» es el 1321 aunque se llame Nitrógeno Ureico.
    leido = leer(", ".join(partes), tests, [])
    trae = leido.codigos()
    for termino, _ in leido.opciones:  # «Colesterol», y hay tres: el básico es el de nombre más corto
        palabras = set(plano(termino).split())
        varios = [t for t in tests if palabras <= set(plano(t.get("name")).split())]
        trae |= {str(min(varios, key=lambda t: len(t["name"]))["code"])} if varios else set()
    return {str(t["code"]): t for t in tests if str(t["code"]) in trae}


def _poner_perfil_principal(campos: dict, perfil: dict | None) -> None:
    campos["removed_tests"] = None
    if not perfil:
        for clave in CAMPOS[3:8]:
            campos.pop(clave, None)
        return
    campos.update(_selected_profile_code=str(perfil["code"]), _selected_profile_name=perfil.get("name"),
                  _selected_profile_price=int(perfil.get("price") or 0),
                  _selected_profile_description=perfil.get("description") or "", _profile_detail_offered=True)


def quitar(campos: dict, codigo: str) -> None:
    sueltos, extras = as_text_items(campos.get("selected_tests")), list(campos.get("_extra_profiles") or [])
    if codigo in sueltos:
        campos["selected_tests"] = [c for c in sueltos if c != codigo]
    elif codigo in [str(p["code"]) for p in extras]:
        campos["_extra_profiles"] = [p for p in extras if str(p["code"]) != codigo]
    elif codigo == str(campos.get("_selected_profile_code") or ""):
        siguiente = extras.pop(0) if extras else None
        if siguiente:  # el adicional no guarda su contenido: se trae del catálogo
            siguiente = (db.get_catalog_profiles_by_codes([str(siguiente["code"])]) or [siguiente])[0]
        _poner_perfil_principal(campos, siguiente)
        campos["_extra_profiles"] = extras
    elif codigo not in (restados := as_text_items(campos.get("removed_tests"))):
        campos["removed_tests"] = restados + [codigo]


def poner(campos: dict, fila: dict, es_perfil: bool) -> bool:
    """Suma el análisis o perfil. False si ya estaba."""
    codigo = str(fila["code"])
    if codigo in (restados := as_text_items(campos.get("removed_tests"))):
        campos["removed_tests"] = [c for c in restados if c != codigo]  # vuelve a entrar en el perfil
        return True
    if codigo in codigos(campos):
        return False
    if not es_perfil:
        campos["selected_tests"] = as_text_items(campos.get("selected_tests")) + [codigo]
    elif campos.get("_selected_profile_code"):
        campos["_extra_profiles"] = list(campos.get("_extra_profiles") or []) + [
            {"code": codigo, "name": fila.get("name"), "price": int(fila.get("price") or 0)}]
    else:
        _poner_perfil_principal(campos, fila)
    return True


def rotular(campos: dict, filas: dict[str, dict]) -> None:
    """`exam_type` es el rótulo de lo que hay: el perfil, el análisis único o cuántos son."""
    sueltos = as_text_items(campos.get("selected_tests"))
    campos["selected_tests"], campos["removed_tests"] = sueltos or None, campos.get("removed_tests") or None
    if not campos.get("_extra_profiles"):
        campos.pop("_extra_profiles", None)
    if campos.get("_selected_profile_code"):
        campos["exam_type"] = campos.get("_selected_profile_name")
    elif len(sueltos) == 1:
        campos["exam_type"] = f"{sueltos[0]} {(filas.get(sueltos[0]) or {}).get('name') or ''}".strip()
    else:
        campos["exam_type"] = f"Perfil personalizado ({len(sueltos)} análisis)" if sueltos else None
