"""Charla completa contra el agente, con memoria y SIN el modelo real (ERR-209).

Los arneses anteriores probaban un turno suelto con el estado armado a mano. Las fallas que
A3 vio el 17/11 y el 11/12 aparecen en el turno SIGUIENTE a una pregunta del bot, con el
estado que el propio bot dejó: para verlas hace falta la charla entera.

`Charla` guarda sesión, historial y órdenes en memoria. El «modelo» lo maneja el test: por
defecto capta el dato que se le preguntó y pide el que sigue, como el real; con `senal` se
le hace entender OTRA intención, que fue lo que pasó.
Datos inventados: ninguna clínica, paciente ni propietario es real.
"""
import sys
from contextlib import ExitStack
from unittest.mock import MagicMock, patch

from app import agent, telefono_cliente
from app.detectors import _detect_which_field_is_being_asked
from app.flow import missing_route_field, missing_route_field_question
from app.services import db as db_real

SENALES = ("provides_requested_data", "affirm", "negate", "correction",
           "new_or_unregistered_client", "provides_client_identifier", "same_as_previous",
           "change_client", "new_branch", "another_order", "farewell", "cancel", "off_topic", "unclear")

ANALISIS = {
    "1101": {"code": "1101", "name": "Cuadro Hemático Completo", "price": 16000, "category": "Hematología"},
    "1601": {"code": "1601", "name": "Parcial de Orina", "price": 14000, "category": "Uroanálisis"},
    "1701": {"code": "1701", "name": "Coprológico", "price": 15000, "category": "Parasitología"},
    "1702": {"code": "1702", "name": "Coproscópico", "price": 18000, "category": "Parasitología"},
}
PERFILES = {"658": {"code": "658", "name": "Perfil Senior Felino II", "price": 156500, "species": "Felino"}}
CLIENTE = {"id": "cli-A", "clinic_name": "Veterinaria Prueba", "tax_id": "900111222", "phone": "3001112233",
           "email": "prueba@example.com", "address": "Calle 1 # 2-3", "is_active": True}

_CAMPOS = ("clinic_name", "tax_id", "pickup_address", "requesting_doctor", "patient_name", "species",
           "breed", "sex", "patient_age", "owner_name", "sample_taken_date", "exam_type", "observations",
           "payment_method", "selected_tests", "removed_tests")


def _por_codigo(items):
    nombres = {t["name"].lower(): t for t in ANALISIS.values()}
    out = []
    for item in items or []:
        fila = ANALISIS.get(str(item)) or nombres.get(str(item or "").lower())
        if fila and fila not in out:
            out.append(dict(fila))
    return out


class Charla:
    """Una conversación. `dice(mensaje)` corre un turno de verdad y devuelve la respuesta."""

    def __init__(self, canal: str = "whatsapp", telefono: str = "", clientes=None):
        self.canal, self.telefono = canal, telefono
        self.clientes = list(clientes if clientes is not None else [CLIENTE])
        self.sesion = {"external_chat_id": "w1", "client_id": None, "channel": canal,
                       "phase_current": "fase_0_bienvenida", "intent_current": "unknown",
                       "captured_fields": {}, "status": "in_progress"}
        self.mensajes: list[dict] = []
        self.ordenes: list[dict] = []
        self.pedido: dict | None = None
        self.pedidos_cerrados: list[dict] = []
        self.consultas_al_modelo = 0
        self.telefonos: dict[str, str] = {}  # número guardado → cliente
        self.db = self._base()

    # ── Base en memoria ───────────────────────────────────────────────────────────

    def _base(self) -> MagicMock:
        base = MagicMock()
        base.get_or_create_session.side_effect = lambda *_a, **_k: dict(
            self.sesion, captured_fields=dict(self.sesion["captured_fields"]))
        base.get_recent_messages.side_effect = lambda _c, limit=8: list(self.mensajes[-limit:])
        base.save_message.side_effect = lambda _c, texto, rol: self.mensajes.append({"role": rol, "content": texto})
        base.update_session.side_effect = self._guardar_sesion
        base.last_message_at.return_value = None
        base.link_client_to_session.side_effect = lambda _c, cid: self.sesion.update(client_id=cid)
        base.clear_client_from_session.side_effect = lambda _c: self.sesion.update(client_id=None)
        base.get_client_by_id.side_effect = lambda cid: next((c for c in self.clientes if c["id"] == cid), None)
        base.find_clients_by_tax_id.side_effect = lambda nit: [c for c in self.clientes if c["tax_id"] == str(nit)]
        base.find_client_exact.side_effect = lambda n: next(
            (c for c in self.clientes if c["clinic_name"].lower() == str(n or "").lower()), None)
        base.find_client_matches.side_effect = lambda n, limit=5: [
            c for c in self.clientes if n and str(n).lower() in c["clinic_name"].lower()][:limit]
        base.find_clients_by_professional.return_value = []
        base.list_favorite_profiles.return_value = []
        base.get_client_memory.return_value = None
        base.get_last_order_for_client.side_effect = lambda _c: self.ordenes[-1] if self.ordenes else None
        base.list_catalog_tests.side_effect = lambda *_a, **_k: [dict(t) for t in ANALISIS.values()]
        base.list_catalog_profiles.side_effect = lambda *_a, **_k: [dict(p) for p in PERFILES.values()]
        base.get_tests_by_codes.side_effect = _por_codigo
        base.get_tests_by_codes_or_names.side_effect = _por_codigo
        base.get_catalog_profiles_by_codes.side_effect = lambda codigos, *_a: [
            dict(PERFILES[str(c)]) for c in codigos or [] if str(c) in PERFILES]
        base.find_tests_by_area.return_value = (None, [])
        for nombre in ("list_catalog_profiles_for_species", "list_catalog_profiles_matching_category",
                       "find_catalog_profiles", "list_diagnostic_labels", "get_tests_for_label"):
            getattr(base, nombre).return_value = []
        base.find_catalog_profile.return_value = None
        base.find_diagnostic_label.return_value = None
        base.get_catalog_context.return_value = base.get_individual_tests_context.return_value = None
        base.get_courier_for_client.return_value = {"id": "mot-1", "name": "Motorizado Prueba", "phone": "3000000000"}
        base.get_open_pedido.side_effect = lambda _c: self.pedido
        base.create_pedido.side_effect = self._abrir_pedido
        base.close_pedido.side_effect = self._cerrar_pedido
        base.list_pedido_requests.side_effect = lambda pid: [o for o in self.ordenes if o["pedido_id"] == pid]
        base.create_request.side_effect = self._crear_orden
        base.update_request_analysis.side_effect = self._cambiar_analisis
        return base

    def _guardar_sesion(self, _chat, respuesta):
        self.sesion.update(phase_current=respuesta["phase"], intent_current=respuesta["intent"],
                           captured_fields=dict(respuesta["captured_fields"]),
                           requires_handoff=respuesta["requires_handoff"],
                           handoff_area=respuesta["handoff_area"])

    def _abrir_pedido(self, client_id, _chat, _canal="telegram"):
        self.pedido = {"id": f"ped-{len(self.pedidos_cerrados) + 1}", "pedido_number": "P-1", "client_id": client_id}
        return self.pedido

    def _cerrar_pedido(self, pedido_id, pago=None, **_k):
        self.pedidos_cerrados.append({"id": pedido_id, "pago": pago})
        self.pedido = None

    def _crear_orden(self, _chat, _sesion, respuesta, pedido_id=None, **_k):
        campos = dict(respuesta.get("captured_fields") or {})
        numero = f"A3-2026-{len(self.ordenes) + 1:03d}"
        self.ordenes.append({"id": f"req-{len(self.ordenes) + 1}", "order_number": numero, "pedido_id": pedido_id,
                             "intent": respuesta.get("intent"), **{c: campos.get(c) for c in _CAMPOS}})
        total = sum(t["price"] for t in _por_codigo(campos.get("selected_tests"))) + int(
            campos.get("_selected_profile_price") or 0)
        return {"request_id": self.ordenes[-1]["id"], "order_number": numero,
                # Mismas claves que `db._profile_event_payload`, que es lo que queda en el pedido.
                "event_payload": {"profile": {
                    "base_profile": {"code": campos.get("_selected_profile_code"), "name": campos.get("exam_type")},
                    "added_tests": _por_codigo(campos.get("selected_tests")),
                    "removed_tests": _por_codigo(campos.get("removed_tests")),
                    "extra_profiles": list(campos.get("_extra_profiles") or []),
                    "total_estimated": total}}}

    def _cambiar_analisis(self, request_id, campos):
        orden = next(o for o in self.ordenes if o["id"] == request_id)
        orden.update({c: campos.get(c) for c in ("exam_type", "selected_tests", "removed_tests")},
                     perfil=campos.get("_selected_profile_code"),
                     extras=[p["code"] for p in campos.get("_extra_profiles") or []])
        return db_real._profile_event_payload(campos)

    # ── El «modelo» ───────────────────────────────────────────────────────────────

    def _modelo(self, senal, capta, texto, intencion):
        def generar(session, history, user_message, **_k):
            self.consultas_al_modelo += 1
            previos = session.get("captured_fields") or {}
            campos = {c: previos.get(c) for c in _CAMPOS}
            if capta is None:  # capta bien el dato que se le preguntó, como el modelo real
                pedido = _detect_which_field_is_being_asked(history) or (
                    "sample_taken_date" if "tomaron la muestra" in self.ultimo else None)
                if pedido in _CAMPOS and not campos.get(pedido):
                    campos[pedido] = user_message
            else:
                campos.update(capta)
            estado = dict(previos, **campos)
            if senal == "affirm":
                estado["_address_confirmation_pending"] = False
            falta = missing_route_field(session, estado)
            respuesta = texto if texto is not None else (
                f"Perfecto. {missing_route_field_question(falta)}" if falta else "Perfecto.")
            return {"reply": respuesta, "phase": "fase_2_recogida_datos", "intent": intencion,
                    "service_area": intencion, "requires_handoff": False, "handoff_area": None,
                    "captured_fields": campos, "confidence": 0.9, "message_mode": "flow_progress",
                    "pending_intents": [], "user_intent_signal": senal, "resume_prompt": ""}
        return generar

    # ── Turnos ────────────────────────────────────────────────────────────────────

    def dice(self, mensaje: str, senal: str = "provides_requested_data", capta: dict | None = None,
             texto: str | None = None, intencion: str = "route_scheduling", **kwargs) -> str:
        with ExitStack() as pila:
            vistos = set()
            for nombre, modulo in list(sys.modules.items()):
                if nombre.startswith("app") and hasattr(modulo, "db") and id(modulo) not in vistos:
                    vistos.add(id(modulo))
                    pila.enter_context(patch.object(modulo, "db", self.db))
            pila.enter_context(patch.object(agent.ai, "generate_turn",
                                            side_effect=self._modelo(senal, capta, texto, intencion)))
            pila.enter_context(patch.object(agent.ai, "extract_client_identifier", return_value={}))
            pila.enter_context(patch.object(agent, "ALEGRA_ENABLED", False))
            pila.enter_context(patch.object(agent.pagos, "link_para_pedido", return_value=None))
            pila.enter_context(patch.object(agent, "_sweep_stale_pedidos"))
            telefonos = MagicMock()
            telefonos.cliente_guardado.side_effect = self.telefonos.get
            telefonos.guardar.side_effect = self.telefonos.__setitem__
            telefonos.telefonos_de_clientes.side_effect = lambda: [
                {"id": c["id"], "phone": c.get("phone")} for c in self.clientes]
            pila.enter_context(patch.object(telefono_cliente, "telefonos_db", telefonos))
            return agent.process_turn("w1", mensaje, channel=self.canal, telefono=self.telefono, **kwargs)

    @property
    def datos(self) -> dict:
        return self.sesion["captured_fields"]

    @property
    def ultimo(self) -> str:
        return next((m["content"] for m in reversed(self.mensajes) if m["role"] == "bot"), "")


# ── Atajos para llegar a un punto del flujo ───────────────────────────────────────────


def hasta_la_direccion(**kwargs) -> Charla:
    c = Charla(**kwargs)
    c.dice("Hola")
    c.dice("1")
    c.dice(CLIENTE["tax_id"], "provides_client_identifier")
    return c


def cargar_paciente(c: Charla, nombre: str = "Nube", fecha: str = "Hoy", propietario: str = "Ana Prueba") -> None:
    for respuesta in (nombre, "Felino", "Persa", "Hembra", "5 años", propietario, fecha):
        c.dice(respuesta)


def hasta_la_oferta(**kwargs) -> Charla:
    """Primera orden con el análisis fijado: «¿Agregamos otro análisis a esta orden, o la dejamos así?»."""
    c = hasta_la_direccion(**kwargs)
    c.dice("si", "affirm")
    c.dice("Dra Prueba")
    cargar_paciente(c)
    c.dice("1101", capta={"selected_tests": ["1101"]})
    return c


def hasta_la_observacion(**kwargs) -> Charla:
    c = hasta_la_oferta(**kwargs)
    c.dice("no, la dejamos así", "negate", capta={})
    return c


def hasta_el_resumen(**kwargs) -> Charla:
    c = hasta_la_observacion(**kwargs)
    c.dice("sin observaciones", "negate", capta={"observations": "sin observaciones"})
    return c


def con_una_orden(**kwargs) -> Charla:
    """Orden registrada: «¿Deseas cargar otra orden para otro paciente, o continuamos con el pago?»."""
    c = hasta_el_resumen(**kwargs)
    c.dice("si", "affirm", capta={})
    return c


def hasta_el_pago(**kwargs) -> Charla:
    c = con_una_orden(**kwargs)
    c.dice("no, eso es todo", "farewell", capta={})
    return c


def hasta_la_reoferta(**kwargs) -> Charla:
    c = con_una_orden(**kwargs)
    c.dice("otra orden", "another_order", capta={})
    return c
