"""Cargas masivas por CSV: lectura del archivo y PLAN de lo que se va a hacer.

Lógica pura, sin I/O: recibe los bytes del archivo y los datos actuales, y
devuelve qué se crearía, qué se actualizaría y qué queda igual. Quien escribe en
la base es `app/dashboard_import.py`, y solo después de que una persona vea el
plan y confirme. Ese es el punto: una carga masiva a ciegas puede pisar 300
precios sin que nadie lo note.

Pedido de A3 (llamada 4): precios, clientes y portafolio. Regla desde la reunión del 11/12
(decisión 022): cada lista tiene UNA llave —el NIT en clientes, el código en el portafolio
(`app/imports_catalogo.py`), el ID en motorizados— y todo lo demás es modificable.
"""
import csv
import io
import re

# Encabezado del archivo -> campo nuestro. Mismos alias que usa el script de
# conciliación del padrón, para que A3 pueda mandar el mismo archivo a los dos.
ALIAS = {
    "code": ("codigo", "code", "cod", "codigo analisis", "codigo examen"),
    "name": ("nombre", "analisis", "examen", "perfil", "descripcion", "cliente",
             "veterinaria", "clinica", "razon social", "nombre comercial"),
    "price": ("precio", "valor", "tarifa", "precio venta", "vlr", "vr", "valor unitario", "precio unitario",
              "precio publico", "precio al publico", "pvp", "costo"),
    "kind": ("tipo", "clase"),
    "category": ("categoria", "area", "grupo"),
    "species": ("especie", "especies"),
    "sample": ("muestra", "tipo de muestra"),
    "tax_id": ("nit", "n.i.t.", "n.i.t", "identificacion", "cedula", "documento", "nit/cc", "rut"),
    "phone": ("telefono", "celular", "movil", "telefono 1", "tel", "cel", "whatsapp"),
    "address": ("direccion", "domicilio"),
    # Zona/localidad: con ella el bot asigna motorizado (ERR-193: 571 clientes sin zona).
    "zone": ("zona", "localidad", "barrio", "sector"),
    "city": ("ciudad", "municipio"),
    "email": ("correo", "email", "e-mail", "correo electronico"),
    # Decide a nombre de quién se factura (clients.electronic_invoice, app/billing.py).
    "electronic_invoice": ("factura electronica", "facturacion electronica", "electronica", "factura"),
    "courier": ("motorizado", "mensajero", "domiciliario", "courier"),
    "is_active": ("activo", "activa", "habilitado"),
    # Qué trae un perfil: el bot lo lee al cotizar. Sin esta columna, los perfiles creados por
    # carga quedaban «sin detalle registrado» (154-1, 154-2 y 163, A3, 03/11).
    "description": ("incluye", "que incluye", "contiene", "composicion"),
    "id": ("id", "id motorizado", "codigo motorizado", "codigo"),
}

CAMPOS_CLIENTE = ("tax_id", "phone", "address", "zone", "city", "email", "electronic_invoice", "is_active")
_SI_NO = {"electronic_invoice": "Factura electrónica", "is_active": "Activo"}
_SI = {"si", "sí", "s", "true", "1", "x", "verdadero"}
_NO = {"no", "n", "false", "0", "falso"}


def si_no(valor) -> bool | None:
    """«sí/no» de una celda a booleano. None si no se entiende (se ignora la celda)."""
    limpio = norm(valor)
    return True if limpio in _SI else False if limpio in _NO else None


def _vacio(actual: dict, campo: str) -> bool:
    tiene = actual.get(campo)
    return tiene is None or (isinstance(tiene, str) and not tiene.strip())


def telefono_comparable(valor) -> str:
    """Solo dígitos y sin el 57 de Colombia, o vacío si no alcanza para un teléfono
    («s/tel-123» no identifica a nadie)."""
    digitos = re.sub(r"[^0-9]", "", str(valor or ""))
    if len(digitos) == 12 and digitos.startswith("573"):
        digitos = digitos[2:]
    return digitos if len(digitos) >= 7 else ""


def _igual(campo: str, valor, tiene) -> bool:
    """¿El archivo dice lo mismo que la base? Con otro formato sigue siendo el mismo dato."""
    if isinstance(valor, bool) or isinstance(tiene, bool):
        return valor is tiene
    a, b = " ".join(str(valor or "").split()), " ".join(str(tiene or "").split())
    if campo == "phone":
        return a == b or (telefono_comparable(a) != "" and telefono_comparable(a) == telefono_comparable(b))
    if campo == "tax_id":
        return solo_digitos(a) == solo_digitos(b)
    if campo == "zone":  # la zona «7.0» de la base es la «7» que escribe Excel
        return re.sub(r"\.0$", "", a) == re.sub(r"\.0$", "", b)
    return a == b


PRECIO_MAXIMO = 20_000_000  # el análisis más caro del catálogo vale 1,2 millones
# Especie como la guarda el catálogo: el agente ofrece a cada mascota lo de su especie y
# lo de «ambos». Un «Perro» guardado tal cual dejaba el análisis invisible para todos.
_ESPECIES = {"canino": ("canino", "canina", "caninos", "perro", "perros"),
             "felino": ("felino", "felina", "felinos", "gato", "gatos"),
             "ambos": ("ambos", "ambas", "todos", "todas", "canino y felino", "caninos y felinos",
                       "perro y gato", "perros y gatos")}


def norm(texto) -> str:
    """Minúsculas sin tildes ni dobles espacios, para comparar encabezados."""
    t = str(texto or "").strip().lower()
    for con, sin in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u"), ("ñ", "n")):
        t = t.replace(con, sin)
    return re.sub(r"\s+", " ", t).strip()


def solo_digitos(valor) -> str:
    """NIT comparable: sin puntos, guiones ni dígito de verificación."""
    return re.sub(r"[^0-9]", "", str(valor or "").split("-")[0])


def precio(valor) -> int | None:
    """'$ 85.000' y '85000,00' son el mismo precio. Devuelve None si no es un número."""
    limpio = re.sub(r"[^0-9,.]", "", str(valor or ""))
    if not limpio:
        return None
    # Separador decimal: la última coma o punto seguido de 1-2 dígitos al final.
    limpio = re.sub(r"[.,]\d{1,2}$", "", limpio)
    limpio = re.sub(r"[^0-9]", "", limpio)
    return int(limpio) if limpio else None


def precio_valido(valor) -> int | None:
    """Precio legible y razonable: un cero de más no puede llegar al catálogo."""
    numero = precio(valor)
    return numero if numero is not None and 0 < numero <= PRECIO_MAXIMO else None


def especie(valor) -> str | None:
    """canino, felino o ambos (vacía = ambos). None si no se reconoce."""
    limpio = norm(valor)
    if not limpio:
        return "ambos"
    return next((clave for clave, alias in _ESPECIES.items() if limpio in alias), None)


def leer_csv(data: bytes) -> tuple[list[dict], list[str]]:
    """Filas del archivo mapeadas a nuestros campos, y los encabezados que no se
    reconocieron. Acepta coma o punto y coma, con o sin BOM."""
    texto = data.decode("utf-8-sig", errors="replace")
    muestra = texto[:2048]
    delimitador = ";" if muestra.count(";") > muestra.count(",") else ","
    lector = csv.reader(io.StringIO(texto), delimiter=delimitador)
    filas_brutas = [f for f in lector if any((c or "").strip() for c in f)]
    if not filas_brutas:
        return [], []

    encabezados = filas_brutas[0]
    mapa, ignorados = {}, []
    for indice, bruto in enumerate(encabezados):
        limpio = norm(bruto)
        for campo, alias in ALIAS.items():
            if campo not in mapa and (limpio in alias or any(limpio.startswith(a) for a in alias)):
                mapa[campo] = indice
                break
        else:
            if limpio:
                ignorados.append(bruto)

    filas = []
    for bruta in filas_brutas[1:]:
        fila = {campo: (bruta[i].strip() if i < len(bruta) else "")
                for campo, i in mapa.items()}
        if any(fila.values()):
            filas.append(fila)
    return filas, ignorados


def _reconocer(nombre: str, nit: str, telefono: str, padron: dict, nombre_coincide) -> tuple:
    """De qué cliente habla la fila: (cliente, trato, motivo). El NIT es la llave (decisión 022).

    `trato` dice cuánto se puede tocar: «todo»; «sin_nombre» (una sede reconocida solo por
    parecido: se actualizan sus datos, no su nombre) o «vacios» (parecido y sin NIT: puede ser
    otro negocio, así que solo se completa lo que falta). Con `motivo` la fila no se toca: se le
    dice a la persona qué pasó. Sin cliente ni motivo, es un cliente nuevo."""
    clave, duenio_tel = norm(nombre), padron["telefono"].get(telefono)
    sedes, veces = padron["nit"].get(nit) or [], padron["veces"].get(nit, 0)
    if len(sedes) == 1 and veces == 1:
        return sedes[0], "todo", None

    def exactos(lista):
        return [c for c in lista if clave and norm(c.get("clinic_name")) == clave]

    def parecidos(lista):  # los que ya vienen con su nombre exacto en otra fila no se adivinan
        return [c for c in lista if nombre and norm(c.get("clinic_name")) not in padron["nombres"]
                and nombre_coincide(nombre, c.get("clinic_name"))]

    if sedes:
        # Varias sedes con el mismo NIT, o el NIT en varias filas: decide el nombre exacto y, si
        # cambió, el teléfono (es único por cliente). Así también se puede renombrar una sede.
        exactas, del_telefono = exactos(sedes), next((c for c in sedes if c is duenio_tel), None)
        if len(exactas) == 1 and del_telefono is not None and del_telefono is not exactas[0]:
            return None, "", (f"«{nombre}» y el teléfono {telefono} son de dos sedes distintas del NIT {nit}: no se "
                              f"sabe si hay que cambiar esa o «{del_telefono.get('clinic_name')}». Corrígelo en su ficha")
        if len(exactas) == 1:
            return exactas[0], "todo", None
        if del_telefono is not None:
            return del_telefono, "todo", None
        if len(sedes) == 1:
            return None, "", (f"el NIT {nit} viene {veces} veces en el archivo y «{nombre}» no es "
                              f"«{sedes[0].get('clinic_name')}»: no se cambia el nombre ni sus datos. "
                              "Si es una sede nueva, créala desde Clientes")
        if len(parecidos(sedes)) == 1:
            return parecidos(sedes)[0], "sin_nombre", None
        return None, "", (f"el NIT {nit} es de {len(sedes)} sedes y con «{nombre}» no se sabe cuál es. "
                          "Deja la columna teléfono en el archivo para reconocerla, o cámbiala en su ficha")

    mismos = padron["nombre"].get(clave) or []
    if nit:  # quien ya tiene otro NIT es otro cliente: la llave no se pisa
        con_otro = [c for c in mismos if solo_digitos(c.get("tax_id"))]
        mismos = [c for c in mismos if not solo_digitos(c.get("tax_id"))]
        if con_otro and not mismos:
            return None, "", (f"«{nombre}» ya está registrado con el NIT {con_otro[0].get('tax_id')} y el archivo "
                              f"trae {nit}. El NIT no se cambia por carga: corrígelo en su ficha")
    if len(mismos) == 1:
        return mismos[0], "todo", None
    candidatos = mismos or [c for c in parecidos(padron["clientes"]) if not (nit and solo_digitos(c.get("tax_id")))]
    if len(candidatos) == 1:
        return candidatos[0], "vacios", None
    if candidatos:
        return None, "", f"«{nombre}» coincide con {len(candidatos)} clientes, se deja para revisión manual"
    return None, "", None


def _valores_cliente(fila: dict, numero: int, revisar: list[str]) -> dict:
    """Las celdas con dato, como las guarda la tabla. Una vacía no está: nunca borra."""
    valores = {}
    for campo in CAMPOS_CLIENTE:
        celda = (fila.get(campo) or "").strip()
        valor = si_no(celda) if campo in _SI_NO else celda
        if celda and valor is None:
            revisar.append(f"Fila {numero}: no se entiende «{celda}» en {_SI_NO[campo]} (usa sí o no)")
        elif celda:
            valores[campo] = valor
    return valores


def plan_clientes(filas: list[dict], clientes: list[dict], nombre_coincide, solo_vacios: bool = False,
                  motorizados: dict | None = None, asignaciones: dict | None = None) -> dict:
    """Clientes a crear y datos que cambian en los que ya existen. La llave es el NIT.

    Todo lo que el archivo traiga distinto se cambia —el nombre también— y sale en la vista
    previa con su antes y su después. Con `solo_vacios` (la única casilla de la pantalla) se
    completan los datos que faltan y no se toca ninguno de los que ya están. La columna
    Motorizado asigna por nombre (`motorizados`: nombre normalizado → id)."""
    motorizados, asignaciones = motorizados or {}, asignaciones or {}
    padron: dict = {"clientes": clientes, "nombre": {}, "nit": {}, "telefono": {}, "veces": {},
                    "nombres": {norm(f.get("name")) for f in filas if (f.get("name") or "").strip()}}
    for cliente in clientes:
        if norm(cliente.get("clinic_name")):
            padron["nombre"].setdefault(norm(cliente["clinic_name"]), []).append(cliente)
        if solo_digitos(cliente.get("tax_id")):
            padron["nit"].setdefault(solo_digitos(cliente["tax_id"]), []).append(cliente)
        if telefono_comparable(cliente.get("phone")):
            padron["telefono"].setdefault(telefono_comparable(cliente["phone"]), cliente)
    for fila in filas:
        clave = solo_digitos(fila.get("tax_id"))
        padron["veces"][clave] = padron["veces"].get(clave, 0) + 1

    nuevos, cambian, revisar, vistos, usados, iguales, distintos = [], [], [], set(), set(), 0, 0
    for numero, fila in enumerate(filas, start=2):
        nombre, nit = " ".join((fila.get("name") or "").split())[:180], solo_digitos(fila.get("tax_id"))
        telefono = telefono_comparable(fila.get("phone"))
        if not nombre and not nit:
            revisar.append(f"Fila {numero}: sin nombre ni NIT")
            continue
        # La clave lleva NIT y nombre: las SEDES comparten NIT con otro nombre.
        if (nit, norm(nombre)) in vistos:
            revisar.append(f"Fila {numero}: «{nombre or nit}» viene repetido en el archivo")
            continue
        vistos.add((nit, norm(nombre)))

        actual, trato, motivo = _reconocer(nombre, nit, telefono, padron, nombre_coincide)
        if actual and actual["id"] in usados:
            motivo = f"«{nombre or nit}» es «{actual.get('clinic_name')}», que ya viene en otra fila del archivo"
        if motivo:
            # El correo sí es un dato del NIT (ahí llega la factura electrónica): completa todas
            # las sedes que no lo tengan. Teléfono y dirección son de cada sede: no se reparten.
            correo = (fila.get("email") or "").strip()
            sin_correo = [c for c in padron["nit"].get(nit) or [] if correo and _vacio(c, "email")
                          and c["id"] not in usados]
            cambian += [{"id": c["id"], "clinic_name": c.get("clinic_name"), "cambios": {"email": correo}}
                        for c in sin_correo]
            revisar.append(f"Fila {numero}: {motivo}" + (". Se completa solo el correo" if sin_correo else ""))
            continue

        valores = _valores_cliente(fila, numero, revisar)
        motorizado = (fila.get("courier") or "").strip()
        courier_id = motorizados.get(norm(motorizado)) if motorizado else None
        if motorizado and not courier_id:
            revisar.append(f"Fila {numero}: el motorizado «{motorizado}» no existe; no se asigna")
        duenio = padron["telefono"].get(telefono)
        if duenio is not None and duenio is not actual:
            revisar.append(f"Fila {numero}: el teléfono {valores.pop('phone')} ya es de «{duenio.get('clinic_name')}»; "
                           + ("ese dato no se cambia" if actual else
                              f"«{nombre}» no se crea. Si es el mismo cliente, pon su NIT para actualizarlo"))
            if not actual:
                continue

        if not actual:
            nuevo = {"clinic_name": nombre or f"Sin nombre ({nit})", **valores}
            if telefono:
                padron["telefono"][telefono] = nuevo
            nuevos.append({**nuevo, "courier_id": courier_id} if courier_id else nuevo)
            continue

        usados.add(actual["id"])
        conservar = solo_vacios or trato == "vacios"
        if nombre and trato == "todo":
            valores["clinic_name"] = nombre
        elif nombre and trato == "sin_nombre":
            revisar.append(f"Fila {numero}: «{nombre}» se reconoció por parecido como la sede "
                           f"«{actual.get('clinic_name')}»: se actualizan sus datos, no su nombre")
        difieren = {c: v for c, v in valores.items() if not _igual(c, v, actual.get(c))}
        cambios = {c: v for c, v in difieren.items() if not conservar or _vacio(actual, c)}
        asignado = asignaciones.get(actual["id"])
        if courier_id and asignado != courier_id and not (conservar and asignado):
            cambios["courier_id"] = courier_id
        distintos += bool(set(difieren) - set(cambios))
        if trato == "vacios" and not solo_vacios:
            revisar.append(f"Fila {numero}: «{nombre}» no trae NIT y se parece a «{actual.get('clinic_name')}»: "
                           "solo se completan los datos que falten. Agrega el NIT para actualizarlo")
        if cambios:
            cambian.append({"id": actual["id"], "clinic_name": actual.get("clinic_name"), "cambios": cambios,
                            "antes": {c: actual.get(c) for c in cambios if c != "courier_id"}})
        else:
            iguales += 1
    return {"tipo": "clientes", "crear": nuevos, "actualizar": cambian, "iguales": iguales,
            "errores": revisar, "distintos": distintos}
