"""Vistas cliente del portal: solicitar retiro de muestras, estado e
historial de solicitudes, y perfil de la cuenta (solo lectura).

El client_id sale SIEMPRE de la sesión; nunca de query/form.
"""
from flask import abort, flash, redirect, render_template, request, session, url_for

from app import estados, pedido_directo
from app.portal import portal_bp
from app.portal.auth import client_required
from app.services import db, pagos_db, portal_db
# La traducción de un formulario a campos de orden vive en app/orders.py: el dashboard
# tiene su propio formulario de carga manual (2026-08-25) y ambos deben aplicar la MISMA
# regla de dinero (ERR-097). Se reexportan para no romper los imports existentes.
from app.orders import PAYMENT_METHOD_OPTIONS, resolve_catalog_selection  # noqa: F401

# Las mismas etapas que ve A3 (decisiones 018 y 024, app/estados.py), con un solo cambio de palabras
# para el cliente: «Sin motorizado» le dice poco a la veterinaria.
REQUEST_STATUS_LABELS = {**estados.ETIQUETAS, "error_pending_assignment": "En asignación de motorizado"}
# Para el filtro de la lista: cada etapa una sola vez.
REQUEST_STATUS_OPTIONS = [(clave, REQUEST_STATUS_LABELS[clave]) for clave in estados.VISIBLES]

# Avance de la orden: reemplaza al tracking GPS (sin LiveConnect no hay fuente de
# posición). El cliente ve en qué punto del recorrido está su muestra.
REQUEST_STATUS_FLOW = [(clave, estados.ETIQUETAS[clave]) for clave in estados.RECORRIDO]

# Estados que no avanzan por la línea: se muestran aparte, no como un paso.
REQUEST_STATUS_OFF_FLOW = ("cancelled", "error_pending_assignment")

# El cliente NO ve eventos internos: facturación (alegra_invoiced/alegra_failed)
# ni revisiones de alta de cliente. Lista blanca, no lista negra: un evento nuevo
# es invisible hasta que se decida explícitamente mostrarlo.
CLIENT_VISIBLE_EVENTS = {
    "created": "Solicitud registrada",
    "status_updated": "Actualización de estado",
    # Es el tipo que escriben DE VERDAD los endpoints del dashboard cuando el personal
    # mueve una solicitud o una muestra (`dashboard.py`: request-status y sample-status).
    # Sin él, el cliente veía "Solicitud registrada" y nada más, por más que su muestra
    # hubiera recorrido medio laboratorio.
    "dashboard_status_update": "Actualización de estado",
    "result_published": "Resultado publicado",
}


def build_status_progress(status: str) -> list[dict]:
    """Pasos del recorrido marcando los ya cumplidos según el estado actual."""
    if status in REQUEST_STATUS_OFF_FLOW:
        return []
    status = estados.visible(status)
    keys = [key for key, _ in REQUEST_STATUS_FLOW]
    current = keys.index(status) if status in keys else -1
    return [
        {
            "key": key,
            "label": label,
            "done": index < current,
            "current": index == current,
        }
        for index, (key, label) in enumerate(REQUEST_STATUS_FLOW)
    ]




def build_timeline(events: list[dict]) -> list[dict]:
    """Eventos visibles para el cliente, del más reciente al más antiguo.

    Solo se expone el estado nuevo del payload: el resto del `event_payload`
    lleva datos internos que no deben salir del laboratorio. Dos cambios seguidos que se
    ven como la misma etapa salen una sola vez, con la fecha en que se llegó a ella.
    """
    timeline = []
    for event in events:
        label = CLIENT_VISIBLE_EVENTS.get(event.get("event_type"))
        if not label:
            continue
        payload = event.get("event_payload") or {}
        new_status = payload.get("status") if isinstance(payload, dict) else None
        etapa = REQUEST_STATUS_LABELS.get(new_status, new_status or "")
        if etapa and timeline and timeline[-1]["status_label"] == etapa:
            timeline.pop()
        timeline.append({
            "label": label,
            "created_at": event.get("created_at") or "",
            "status_label": etapa,
        })
    return timeline


def with_result_step(progress: list[dict], request_id: str, client_id: str) -> list[dict]:
    """Marca la línea completa cuando ya se le publicó el informe (decisión 018: antes agregaba un
    paso «Resultado disponible», que sobra desde que el último, «Resultado en línea», es eso).

    Va acá y no dentro de `build_status_progress` a propósito: esa función es pura y su
    contrato está fijado por tests. El recorrido de la muestra (recibida → … → enviada) es
    del laboratorio; que el resultado esté publicado es un hecho aparte, y solo se marca
    cuando existe de verdad — nunca se promete un resultado que el cliente no puede abrir.
    """
    if not progress:
        return progress
    try:
        publicados = portal_db.list_lab_results(
            {"request_id": request_id}, client_id=client_id, only_published=True, limit=1)
    except Exception:
        return progress
    if publicados:
        for paso in progress:
            paso["done"], paso["current"] = True, False
        progress[-1]["done"], progress[-1]["current"] = False, True
    return progress


@portal_bp.get("/mis/solicitudes")
@client_required
def client_requests_page():
    filters = {
        "patient": (request.args.get("patient") or "").strip(),
        "order_number": (request.args.get("order_number") or "").strip(),
        "status": (request.args.get("status") or "").strip(),
        "date_from": (request.args.get("date_from") or "").strip(),
        "date_to": (request.args.get("date_to") or "").strip(),
    }
    # Un estado desconocido devolvería vacío sin explicación: se descarta.
    if filters["status"] not in estados.VISIBLES:
        filters["status"] = ""
    # «Programada» busca también los valores guardados que se ven como esa etapa (decisión 024).
    requests_list = portal_db.list_client_requests(
        session["portal_client_id"],
        filters={**filters, "status": estados.valores(filters["status"]) if filters["status"] else ""},
    )
    try:  # estado del pago en línea de cada orden; si falla, la lista sale igual
        pagos = pagos_db.por_pedidos([r.get("pedido_id") for r in requests_list])
    except Exception:  # noqa: BLE001
        pagos = {}
    return render_template(
        "portal/client_requests.html",
        requests=requests_list,
        filters=filters,
        status_labels=REQUEST_STATUS_LABELS,
        status_options=REQUEST_STATUS_OPTIONS,
        active_tab="solicitudes",
        pagos=pagos,
        pago_nuevo=session.pop("portal_pago", None),
    )


@portal_bp.get("/mis/solicitudes/<uuid:request_id>")
@client_required
def client_request_detail(request_id):
    order = portal_db.get_client_request(str(request_id), session["portal_client_id"])
    if not order:
        abort(404)
    events = db.list_request_events(str(request_id), limit=50)
    return render_template(
        "portal/client_request_detail.html",
        order=order,
        progress=with_result_step(
            build_status_progress(order.get("status")), str(request_id),
            session["portal_client_id"]),
        timeline=build_timeline(events),
        status_labels=REQUEST_STATUS_LABELS,
        active_tab="solicitudes",
        back_url=url_for("portal.client_requests_page"),
    )


@portal_bp.route("/mis/solicitudes/nueva", methods=["GET", "POST"])
@client_required
def client_new_request():
    client = db.get_client_by_id(session["portal_client_id"])
    catalog = {
        "profiles": db.list_catalog_profiles(),
        "tests": db.list_catalog_tests(),
    }
    if request.method == "POST":
        fields = {
            key: (request.form.get(key) or "").strip() or None
            for key in (
                "patient_name", "species", "breed", "sex", "patient_age", "owner_name",
                "sample_taken_date", "pickup_address", "observations", "payment_method",
                "requesting_doctor",
            )
        }
        # El análisis sale del catálogo, no de texto libre (ERR-097).
        selected_test_codes = request.form.getlist("test_codes")
        # Varios perfiles en una misma orden, igual que el formulario del laboratorio: el
        # cliente puede pedir prequirúrgico + hemograma para el mismo paciente (ERR-077).
        selected_profile_codes = [c.strip() for c in request.form.getlist("profile_codes") if c.strip()]
        fields.update(resolve_catalog_selection(selected_profile_codes, selected_test_codes))
        if not fields["patient_name"] or not fields["exam_type"]:
            flash(
                "Indique el paciente y al menos un perfil o análisis del catálogo",
                "error",
            )
            return render_template(
                "portal/client_new_request.html", client=client, form=request.form,
                catalog=catalog, selected_test_codes=selected_test_codes,
                selected_profile_codes=selected_profile_codes,
                payment_options=PAYMENT_METHOD_OPTIONS, active_tab="solicitudes",
            )
        fields["pickup_address"] = fields["pickup_address"] or (client or {}).get("address")
        fields["clinic_name"] = (client or {}).get("clinic_name")
        fields["clinic_phone"] = (client or {}).get("phone")

        # Abre su propio pedido y deja el borrador de factura, como el bot (ERR-194).
        created = pedido_directo.registrar(
            client_id=session["portal_client_id"],
            chat_id=f"portal:{session['portal_client_id']}",
            canal_pedido="portal",
            session={"client_id": session["portal_client_id"], "channel": "portal"},
            fields=fields,
        )
        if not created:
            flash("No se pudo registrar la solicitud, intente de nuevo", "error")
            return redirect(url_for("portal.client_new_request"))

        order_number = created.get("order_number")
        portal_db.insert_notification(
            session["portal_client_id"],
            "request_created",
            f"Solicitud de retiro registrada ({order_number or 'sin número'})",
            f"Paciente {fields['patient_name']} — {fields['exam_type']}",
            request_id=created.get("request_id"),
        )
        if created.get("pago_url"):  # pago en línea: el link queda a la vista y en sus avisos
            portal_db.insert_notification(
                session["portal_client_id"], "request_created",
                f"Paga en línea tu orden {order_number or ''}".strip(), created["pago_url"],
                request_id=created.get("request_id"))
            # Pedido de A3 (25/11): el link salía como texto y había que copiarlo a otra
            # ventana. La lista lo muestra en una ventanita con el botón «Pagar ahora».
            perfil = (created.get("event_payload") or {}).get("profile") or {}
            session["portal_pago"] = {"url": created["pago_url"], "orden": order_number or "",
                                      "total": int(perfil.get("total_estimated") or 0)}
        flash(
            f"Solicitud registrada con número de orden {order_number}"
            if order_number else "Solicitud registrada",
            "ok",
        )
        return redirect(url_for("portal.client_requests_page"))

    return render_template(
        "portal/client_new_request.html", client=client, form={}, catalog=catalog,
        selected_test_codes=[], selected_profile_codes=[],
        payment_options=PAYMENT_METHOD_OPTIONS, active_tab="solicitudes",
    )


@portal_bp.get("/mis/perfil")
@client_required
def client_profile_page():
    client = db.get_client_by_id(session["portal_client_id"])
    return render_template("portal/client_profile.html", client=client, active_tab="perfil")
