import logging
import re
import difflib
import unicodedata
from datetime import datetime, timedelta, timezone
from supabase import create_client, Client
from app.config import APP_TIMEZONE, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY
from app.rules import (
    INTENT_TO_SERVICE_AREA, calculate_custom_profile_total,
    calculate_profile_adjusted_total, get_scheduled_pickup_date,
)
# El catálogo que se inyecta al modelo debe traer el precio en el MISMO formato que usa el
# flujo determinístico: si acá dijera "$14,000 COP", el modelo imitaría ese formato al
# escribir texto libre y el precio saldría distinto según quién lo redacte.
from app.text import money
from app import zone_routing

_client: Client = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)

# El SDK crea UNA conexión HTTP/2 multiplexada y este cliente es global: compartida entre
# los threads del bot y del dashboard, bajo concurrencia httpx sync la corta a mitad de
# request ("Server disconnected" — lo vio TestSprite, el estrés de carga y el login del
# portal, ERR-176). HTTP/1.1 con pool: una conexión por request concurrente, sin estado
# compartido frágil. Se conservan base_url, headers (apikey) y timeout del SDK.
import httpx as _httpx

_vieja = _client.postgrest.session
_client.postgrest.session = _httpx.Client(
    base_url=_vieja.base_url,
    headers=_vieja.headers,
    timeout=_vieja.timeout,
    follow_redirects=True,
    http2=False,
    limits=_httpx.Limits(max_connections=30, max_keepalive_connections=10),
)

# Storage (los PDF de resultados) traía el MISMO HTTP/2 compartido y quedó afuera del
# arreglo de ERR-176: con varios chats pidiendo resultados y descargas del portal a la vez,
# el corte a mitad de request dejaba al cliente sin su PDF (ERR-187). Se intercepta la
# fábrica y no la instancia porque supabase-py puede volver a crear el cliente de Storage.
_crear_storage = _client._init_storage_client


def _storage_http1(*args, **kwargs):
    from storage3.utils import SyncClient as _StorageHttp

    storage = _crear_storage(*args, **kwargs)
    vieja = storage.session
    storage.session = storage._client = _StorageHttp(
        base_url=vieja.base_url, headers=vieja.headers, timeout=vieja.timeout,
        follow_redirects=True, http2=False,
        limits=_httpx.Limits(max_connections=10, max_keepalive_connections=5),
    )
    return storage


_client._init_storage_client = _storage_http1

logger = logging.getLogger(__name__)


def ping() -> bool:
    """Consulta trivial para saber si Supabase responde (usada por /health)."""
    _client.table("clients").select("id").limit(1).execute()
    return True


# ── Session ───────────────────────────────────────────────────────────────────

def get_or_create_session(chat_id: str, channel: str = "telegram") -> dict:
    result = _client.table("telegram_sessions").select("*").eq("external_chat_id", chat_id).execute()
    if result.data:
        session = result.data[0]
        if channel and session.get("channel") != channel:
            _client.table("telegram_sessions").update({"channel": channel}).eq("external_chat_id", chat_id).execute()
            session["channel"] = channel
        return session
    new_session = {
        "channel":        channel,
        "external_chat_id": chat_id,
        "client_id":      None,
        "phase_current":  "fase_0_bienvenida",
        "intent_current": "unknown",
        "captured_fields": {},
        "status":         "in_progress",
    }
    _client.table("telegram_sessions").insert(new_session).execute()
    return new_session


_VALID_HANDOFF_AREAS = {"contabilidad", "operaciones", "tecnico"}


def update_session(chat_id: str, ai_response: dict) -> None:
    update_data = {
        "phase_current":    ai_response["phase"],
        "intent_current":   ai_response["intent"],
        "service_area":     ai_response["service_area"],
        "captured_fields":  ai_response["captured_fields"],
        "requires_handoff": ai_response["requires_handoff"],
        "last_bot_message": ai_response["reply"],
        "ai_confidence":    ai_response.get("confidence"),
    }
    handoff = ai_response["handoff_area"]
    if handoff is not None and handoff in _VALID_HANDOFF_AREAS:
        update_data["handoff_area"] = handoff
    _client.table("telegram_sessions").update(update_data).eq("external_chat_id", chat_id).execute()


def clear_pending_result_delivery(chat_id: str) -> None:
    """Baja la marca de PDFs por entregar (paso 3.4a). Se limpia apenas se intenta
    el envío, para que un fallo no reenvíe el mismo archivo en cada turno."""
    result = _client.table("telegram_sessions").select("captured_fields").eq("external_chat_id", chat_id).execute()
    if not result.data:
        return
    fields = result.data[0].get("captured_fields") or {}
    if "_deliver_results" not in fields:
        return
    fields.pop("_deliver_results")
    _client.table("telegram_sessions").update({"captured_fields": fields}).eq("external_chat_id", chat_id).execute()


PEDIDO_SESSION_KEYS = ("_pedido_id", "_pedido_profiles", "_pedido_ordenes",
                       "_pedido_awaiting_payment", "_pedido_offer_pending")


def limpiar_pedido_de_sesion(chat_id: str) -> bool:
    """Saca de la sesión los datos del pedido (perfiles acumulados, fichas, marcas) cuando
    el pedido se cerró por inactividad: el pedido siguiente del mismo chat arranca limpio.
    Devuelve si había algo que limpiar."""
    result = _client.table("telegram_sessions").select("captured_fields").eq("external_chat_id", chat_id).execute()
    if not result.data:
        return False
    fields = result.data[0].get("captured_fields") or {}
    if not any(k in fields for k in PEDIDO_SESSION_KEYS):
        return False
    for clave in PEDIDO_SESSION_KEYS:
        fields.pop(clave, None)
    _client.table("telegram_sessions").update({"captured_fields": fields}).eq("external_chat_id", chat_id).execute()
    return True


def link_client_to_session(chat_id: str, client_id: str) -> None:
    _client.table("telegram_sessions").update({"client_id": client_id}).eq("external_chat_id", chat_id).execute()


def clear_client_from_session(chat_id: str) -> None:
    _client.table("telegram_sessions").update({"client_id": None}).eq("external_chat_id", chat_id).execute()


# ── Messages ──────────────────────────────────────────────────────────────────

def last_message_at(chat_id: str) -> str | None:
    """Fecha (ISO, UTC) del último mensaje guardado de la conversación, o None si no hay."""
    result = (
        _client.table("conversation_messages")
        .select("created_at")
        .eq("external_chat_id", chat_id)
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )
    return result.data[0]["created_at"] if result.data else None


def get_recent_messages(chat_id: str, limit: int = 8) -> list[dict]:
    result = (
        _client.table("conversation_messages")
        .select("role, content")
        .eq("external_chat_id", chat_id)
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    return list(reversed(result.data))


def save_message(chat_id: str, content: str, role: str) -> None:
    _client.table("conversation_messages").insert({
        "external_chat_id": chat_id,
        "role": role,
        "content": content,
    }).execute()


# ── Client identification ─────────────────────────────────────────────────────

def _normalize_nit(nit: str) -> str:
    return re.sub(r"[^0-9]", "", nit or "")


def _normalize_tax_id_compact(tax_id: str) -> str:
    return re.sub(r"[^0-9A-Za-z]", "", tax_id or "").upper()


def _normalize_lookup_key(value: str | None) -> str:
    text = (value or "").strip().lower()
    text = text.translate(str.maketrans("áéíóúüñ", "aeiouun"))
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


_ROMAN_TO_ARABIC = {
    "i": "1",
    "ii": "2",
    "iii": "3",
    "iv": "4",
    "v": "5",
    "vi": "6",
    "vii": "7",
    "viii": "8",
    "ix": "9",
    "x": "10",
    "xi": "11",
    "xii": "12",
}
_ARABIC_TO_ROMAN = {value: key for key, value in _ROMAN_TO_ARABIC.items()}


def _profile_lookup_variants(value: str | None) -> set[str]:
    key = _normalize_lookup_key(value)
    if not key:
        return set()

    parts = key.split("_")
    variants = {
        key,
        "_".join(_ROMAN_TO_ARABIC.get(part, part) for part in parts),
        "_".join(_ARABIC_TO_ROMAN.get(part, part) for part in parts),
    }
    for variant in list(variants):
        if variant.startswith("perfil_"):
            variants.add(variant.removeprefix("perfil_"))
        else:
            variants.add(f"perfil_{variant}")
    return {variant for variant in variants if variant}


def _catalog_profile_matches(value: str | None, row: dict) -> bool:
    lookups = _profile_lookup_variants(value)
    targets = _profile_lookup_variants(row.get("code")) | _profile_lookup_variants(row.get("name"))
    for lookup in lookups:
        for target in targets:
            if lookup == target or (len(lookup) >= 3 and lookup in target):
                return True
    return False


def _compact_lookup_key(value: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", _normalize_lookup_key(value))


def _name_matches(query: str | None, candidate: str | None) -> bool:
    query_key = _compact_lookup_key(query)
    candidate_key = _compact_lookup_key(candidate)
    if not query_key or not candidate_key:
        return False
    if query_key == candidate_key:
        return True
    return (
        len(query_key) >= 5 and query_key in candidate_key
    ) or (
        len(candidate_key) >= 5 and candidate_key in query_key
    )


# Alias público para consumidores fuera de services (portal): misma regla de
# coincidencia de nombre que usa la identificación del agente.
client_name_matches = _name_matches


def _nit_candidates(tax_id: str) -> list[str]:
    raw = (tax_id or "").strip()
    clean = _normalize_nit(raw)
    compact = _normalize_tax_id_compact(raw)

    candidates: list[str] = []

    def add(value: str) -> None:
        if value and value not in candidates:
            candidates.append(value)

    add(raw)
    add(raw.upper())
    add(clean)

    if raw.endswith(".0"):
        add(_normalize_nit(raw[:-2]))

    # Espejo del caso anterior (QA de cobertura 2026-08-16): 16 filas reales quedaron con el
    # NIT guardado como '789838306.0' (artefacto de importación desde Excel). El cliente
    # escribe su NIT limpio — hay que probar también la variante con la mugre.
    if clean.isdigit():
        add(f"{clean}.0")

    if len(compact) > 1 and compact[:-1].isdigit():
        base = compact[:-1]
        dv = compact[-1]
        add(base)
        add(f"{base}-{dv}")

    if len(clean) > 1:
        base = clean[:-1]
        dv = clean[-1]
        add(base)
        add(f"{base}-{dv}")

    return candidates


def _nit_base_candidates(tax_id: str) -> list[str]:
    bases: list[str] = []
    for candidate in _nit_candidates(tax_id):
        base = candidate.split("-", 1)[0]
        clean = _normalize_nit(base)
        if len(clean) >= 5 and clean not in bases:
            bases.append(clean)
    return bases


def _fetch_all_active_clients(select_fields: str = "*") -> list[dict]:
    PAGE = 1000
    all_rows: list[dict] = []
    offset = 0
    while True:
        result = (
            _client.table("clients")
            .select(select_fields)
            .eq("is_active", True)
            .order("id")  # sin orden fijo, las páginas podían pisarse o saltear clientes
            .range(offset, offset + PAGE - 1)
            .execute()
        )
        batch = result.data or []
        all_rows.extend(batch)
        if len(batch) < PAGE:
            break
        offset += PAGE
    return all_rows


def identify_client(name: str = None, tax_id: str = None) -> dict | None:
    if tax_id:
        for nit in _nit_candidates(tax_id):
            result = _client.table("clients").select("*").eq("tax_id", nit).eq("is_active", True).execute()
            if result.data:
                return result.data[0]
        for base in _nit_base_candidates(tax_id):
            result = _client.table("clients").select("*").ilike("tax_id", f"{base}-%").eq("is_active", True).execute()
            if result.data:
                return result.data[0]
    if name:
        result = (
            _client.table("clients")
            .select("*")
            .ilike("clinic_name", f"%{name}%")
            .eq("is_active", True)
            .execute()
        )
        if result.data:
            return result.data[0]
        for client in _fetch_all_active_clients():
            if _name_matches(name, client.get("clinic_name")):
                return client
    return None


def find_clients_by_tax_id(tax_id: str | None = None) -> list[dict]:
    """Todas las filas activas (sedes) que comparten un mismo NIT. Permite
    ofrecer el desglose de sucursales cuando un cliente tiene varias sedes."""
    if not tax_id:
        return []

    select_fields = "id, clinic_name, tax_id, phone, address, zone, email"
    matches: list[dict] = []
    seen: set[str] = set()

    def add_rows(rows: list[dict]) -> None:
        for row in rows or []:
            client_id = row.get("id")
            if client_id and client_id not in seen:
                matches.append(row)
                seen.add(client_id)

    for nit in _nit_candidates(tax_id):
        result = _client.table("clients").select(select_fields).eq("tax_id", nit).eq("is_active", True).execute()
        add_rows(result.data)
    for base in _nit_base_candidates(tax_id):
        result = _client.table("clients").select(select_fields).ilike("tax_id", f"{base}-%").eq("is_active", True).execute()
        add_rows(result.data)

    return matches


def _name_match_score(q_tokens: list[str], q_compact: str, candidate: str | None) -> float:
    """Puntúa cuán parecido es un nombre al texto buscado.
    Devuelve 0 si no es relevante; valores mayores = mejor coincidencia.
    Considera relevante un nombre que contiene TODAS las palabras del texto
    (en cualquier orden) o el texto pegado como subcadena."""
    c = _normalize_lookup_key(candidate)
    if not c or not q_tokens:
        return 0.0
    c_tokens = [t for t in c.split("_") if t]
    c_compact = c.replace("_", "")

    # Una palabra de la búsqueda se considera cubierta si coincide exacta, por prefijo,
    # o es MUY similar (tolerancia a errores de tipeo): difflib ratio alto en palabras de
    # 4+ letras (ej. "planett" ~ "planet", "bioanimall" ~ "bioanimal"). El umbral alto
    # (0.85) y el mínimo de 4 letras evitan falsos positivos.
    def _qt_covered(qt: str) -> bool:
        return any(
            qt == ct
            or (len(qt) >= 3 and ct.startswith(qt))
            or (len(qt) >= 4 and len(ct) >= 4 and difflib.SequenceMatcher(None, qt, ct).ratio() >= 0.85)
            for ct in c_tokens
        )

    covered = sum(1 for qt in q_tokens if _qt_covered(qt))
    coverage = covered / len(q_tokens)
    compact_hit = len(q_compact) >= 4 and q_compact in c_compact

    # Relevante solo si están todas las palabras, o el texto aparece pegado.
    if coverage < 1.0 and not compact_hit:
        return 0.0

    ratio = difflib.SequenceMatcher(None, q_compact, c_compact).ratio()
    return coverage + (0.5 if compact_hit else 0.0) + ratio * 0.5


_CLIENT_QUERY_STOPWORDS = frozenset({
    "soy", "somos", "de", "del", "la", "el", "los", "las", "mi", "es", "una", "un",
    "veterinaria", "clinica", "consultorio", "hospital", "centro", "vet",
    # "Animal Pets, registrada" / "somos Animal Pets, ya registrados" (Ronda 3,
    # bloque_partido): las muletillas dejaban el lookup en [] porque el score exige
    # TODAS las palabras en el nombre del candidato.
    "registrada", "registrado", "registradas", "registrados", "registro",
    "ya", "estamos", "aca", "acá", "aqui", "aquí",
})


def find_client_matches(name: str | None = None, limit: int = 5) -> list[dict]:
    """Coincidencias de clientes ordenadas por similitud al texto buscado.
    La más parecida queda primera (tolera errores de escritura y palabras sueltas
    como 'animal vet' -> 'Animal's Vet House Centenario')."""
    if not name:
        return []
    q = _normalize_lookup_key(name)
    q_tokens_all = [t for t in q.split("_") if t]
    # Filtrar muletillas para que "somos la veterinaria adryvete" matchee "Adryvete".
    # Si al filtrar queda vacío, conservar los originales (no perder la consulta).
    q_tokens = [t for t in q_tokens_all if t not in _CLIENT_QUERY_STOPWORDS] or q_tokens_all
    q_compact = "".join(q_tokens)
    if not q_tokens:
        return []

    # NOMBRE COMPLETO exacto gana siempre (QA de cobertura 2026-08-16, ERR-122): hay clínicas
    # cuyo nombre entero es de palabras genéricas ('Clinica Mascotas Veterinaria') — el
    # puntaje difuso rankeaba a OTRAS por encima y la clínica escribiendo su propio nombre
    # exacto ni aparecía entre las opciones.
    q_compact_all = "".join(q_tokens_all)

    scored: list[tuple[float, str, dict]] = []
    for c in _fetch_all_active_clients("id, clinic_name, tax_id, phone, address, zone, email"):
        if q_compact_all and _compact_lookup_key(c.get("clinic_name")) == q_compact_all:
            score = float("inf")
        else:
            score = _name_match_score(q_tokens, q_compact, c.get("clinic_name"))
        if score > 0:
            scored.append((score, c.get("clinic_name") or "", c))

    scored.sort(key=lambda item: (-item[0], item[1]))
    return [c for _, _, c in scored[:limit]]


def find_client_exact(name: str | None = None) -> dict | None:
    """Coincidencia EXACTA por nombre (normalizado, ignorando acentos/espacios/símbolos).
    Se usa en el segundo intento de identificación: si el cliente dice que ninguna de las
    coincidencias parciales es la suya, solo se identifica si el nombre que da coincide
    exactamente con un cliente registrado; si no, se trata como posible cliente nuevo."""
    if not name:
        return None
    key = _compact_lookup_key(name)
    if not key:
        return None
    for c in _fetch_all_active_clients("id, clinic_name, tax_id, phone, address, zone, email"):
        if _compact_lookup_key(c.get("clinic_name")) == key:
            return c
    return None


def get_client_by_id(client_id: str) -> dict | None:
    result = _client.table("clients").select("*").eq("id", client_id).eq("is_active", True).execute()
    if result.data:
        return result.data[0]
    return None


def find_client_for_dashboard(tax_id: str | None = None, phone: str | None = None, clinic_name: str | None = None) -> dict | None:
    if tax_id:
        for nit in _nit_candidates(tax_id):
            result = _client.table("clients").select("*").eq("tax_id", nit).execute()
            if result.data:
                return result.data[0]
    if phone:
        result = _client.table("clients").select("*").eq("phone", phone).execute()
        if result.data:
            return result.data[0]
    if clinic_name:
        result = _client.table("clients").select("*").ilike("clinic_name", f"%{clinic_name}%").execute()
        if result.data:
            return result.data[0]
    return None


def create_pending_client_review(client_payload: dict, review_payload: dict, channel: str = "manual") -> dict:
    phone = client_payload.get("phone")
    existing = _client.table("clients").select("id").eq("phone", phone).execute().data if phone else []
    if existing:
        client = existing[0]
    else:
        result = _client.table("clients").insert(client_payload).execute()
        client = result.data[0]
    now = datetime.now(timezone.utc).isoformat()
    request_data = {
        "client_id": client["id"],
        "entry_channel": channel,
        "service_area": "new_client",
        "intent": "new_client",
        "priority": "normal",
        "status": "received",
        "requested_at": now,
        "fallback_reason": "pending_client_review",
    }
    request_result = _client.table("requests").insert(request_data).execute()
    request_row = request_result.data[0]
    _client.table("request_events").insert({
        "request_id": request_row["id"],
        "event_type": "client_review_submitted",
        "event_payload": review_payload,
    }).execute()
    return {"client_id": client["id"], "request_id": request_row["id"]}


def list_pending_client_reviews(limit: int = 300) -> list[dict]:
    result = (
        _client.table("requests")
        .select("id, client_id, status, requested_at, fallback_reason, clients(id, clinic_name, tax_id, phone, address, zone, billing_type)")
        .eq("service_area", "new_client")
        .eq("fallback_reason", "pending_client_review")
        .order("requested_at", desc=True)
        .limit(limit)
        .execute()
    )
    rows = result.data or []
    if not rows:
        return rows
    # Una sola consulta para los eventos de todas las filas (antes, una por fila): ordenados
    # del más nuevo al más viejo, el primero que aparece de cada solicitud es el vigente.
    eventos = (
        _client.table("request_events")
        .select("request_id, event_payload, created_at")
        .in_("request_id", [row["id"] for row in rows])
        .eq("event_type", "client_review_submitted")
        .order("created_at", desc=True)
        .execute()
    ).data or []
    ultimo = {}
    for evento in eventos:
        ultimo.setdefault(evento.get("request_id"), evento.get("event_payload") or {})
    for row in rows:
        row["review_payload"] = ultimo.get(row["id"], {})
    return rows


def approve_pending_client(request_id: str) -> bool:
    request_result = _client.table("requests").select("id, client_id").eq("id", request_id).execute()
    if not request_result.data:
        return False
    client_id = request_result.data[0].get("client_id")
    if not client_id:
        return False
    event_result = (
        _client.table("request_events")
        .select("event_payload")
        .eq("request_id", request_id)
        .eq("event_type", "client_review_submitted")
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )
    review_payload = (event_result.data or [{}])[0].get("event_payload") or {}
    courier_id = review_payload.get("courier_id")
    _client.table("clients").update({"is_active": True}).eq("id", client_id).execute()
    if courier_id:
        _client.table("client_courier_assignment").insert({
            "client_id": client_id,
            "courier_id": courier_id,
            "assigned_by": "dashboard_review",
        }).execute()
    _client.table("requests").update({"status": "processed", "fallback_reason": "client_review_approved"}).eq("id", request_id).execute()
    _client.table("request_events").insert({
        "request_id": request_id,
        "event_type": "client_review_approved",
        "event_payload": {"source": "dashboard"},
    }).execute()
    return True


def reject_pending_client(request_id: str, reason: str) -> bool:
    request_result = _client.table("requests").select("id").eq("id", request_id).execute()
    if not request_result.data:
        return False
    _client.table("requests").update({"status": "cancelled", "fallback_reason": "client_review_rejected"}).eq("id", request_id).execute()
    _client.table("request_events").insert({
        "request_id": request_id,
        "event_type": "client_review_rejected",
        "event_payload": {"source": "dashboard", "reason": reason},
    }).execute()
    return True


def delete_client_completely(client_id: str, clinic_key: str | None = None) -> bool:
    client_result = _client.table("clients").select("id, clinic_name").eq("id", client_id).execute()
    if not client_result.data:
        return False

    client = client_result.data[0]
    request_rows = _client.table("requests").select("id").eq("client_id", client_id).execute().data or []
    sample_rows = _client.table("lab_samples").select("id").eq("client_id", client_id).execute().data or []
    request_ids = [row["id"] for row in request_rows if row.get("id")]
    sample_ids = [row["id"] for row in sample_rows if row.get("id")]
    clinic_keys = []
    for raw_key in (clinic_key, client.get("clinic_name")):
        normalized = _normalize_lookup_key(raw_key)
        if normalized and normalized not in clinic_keys:
            clinic_keys.append(normalized)

    if request_ids:
        _client.table("request_events").delete().in_("request_id", request_ids).execute()
    if sample_ids:
        _client.table("lab_sample_events").delete().in_("sample_id", sample_ids).execute()
    _client.table("lab_samples").delete().eq("client_id", client_id).execute()
    _client.table("requests").delete().eq("client_id", client_id).execute()
    _client.table("client_courier_assignment").delete().eq("client_id", client_id).execute()
    _client.table("telegram_sessions").delete().eq("client_id", client_id).execute()
    for key in clinic_keys:
        _client.table("clients_a3_sample_events").delete().eq("clinic_key", key).execute()
        _client.table("clients_a3_knowledge").delete().eq("clinic_key", key).execute()
    delete_result = _client.table("clients").delete().eq("id", client_id).execute()
    return bool(delete_result.data)


def get_catalog_context(species: str | None = None) -> str:
    """Catálogo de PERFILES que se le inyecta al modelo. Va COMPLETO, sin filtrar por especie
    (decisión 012).

    El filtro dejaba al modelo sin ver 73 perfiles según la especie del paciente, y entonces
    respondía de buena fe que no existían: con un paciente felino, "tenés el 653?" recibía
    "no lo tengo identificado en el catálogo" aunque el 653 esté en la base. La regla del
    negocio es que **nada que esté en la base puede negarse**. El `species` de cada ítem es
    una etiqueta informativa; el modelo la usa para avisar, no para esconder.

    Costo medido: el contexto pasa de ~3.600 a ~4.900 tokens por turno. El parámetro se
    conserva por compatibilidad con los call sites.
    """
    query = _client.table("catalog_profiles").select("code, name, category, description, price").eq("is_active", True)
    rows = query.order("code").execute().data
    if not rows:
        return ""

    from collections import defaultdict
    by_cat: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        description = r.get("description") or "sin detalle"
        by_cat[r["category"]].append(f"{r['code']}-{r['name']}: {description} {money(r['price'])}")

    label = f" ({species})" if species else ""
    lines = [f"Catálogo A3{label}:"]
    for cat, items in by_cat.items():
        lines.append(f"[{cat}] " + ", ".join(items))
    return "\n".join(lines)


def list_catalog_breeds() -> list[dict]:
    """Catálogo completo de razas (breed_key, name, species). Lo cachea `app/breeds.py`."""
    result = (
        _client.table("catalog_breeds")
        .select("breed_key, name, species")
        .eq("is_active", True)
        .limit(5000)
        .execute()
    )
    return result.data or []


def _numero_suelto(lookup: str) -> bool:
    """Un «7» no nombra nada del catálogo: los códigos tienen 3 cifras o más. Coincidía con un
    pedazo de nombre («Infecciosas Felina VII») y sumaba a la orden un perfil de $93.000 que el
    cliente no pidió (ERR-213)."""
    return lookup.isdigit() and len(lookup) < 3


def find_catalog_profile(value: str | None, species: str | None = None) -> dict | None:
    """Perfil por NOMBRE. Igual que por código, no filtra por especie (decisión 012):
    nombrar un perfil es pedirlo, no pedir una sugerencia."""
    lookup = _normalize_lookup_key(value)
    if not lookup or _numero_suelto(lookup):
        return None

    query = (
        _client.table("catalog_profiles")
        .select("code, name, category, species, description, price")
        .eq("is_active", True)
        .limit(5000)
    )

    rows = query.execute().data or []
    # NOMBRE EXACTO primero (QA de cobertura 2026-08-15, clase ERR-041): con el match difuso
    # a secas, 'Perfil Prequirúrgico I' devolvía el X de $90.000, 'Perfil General' devolvía
    # 'Panel Generales de Salud', y los numerales romanos I/II/III colisionaban entre sí.
    # Si el cliente dijo el nombre COMPLETO de un perfil que existe, ese gana siempre.
    for row in rows:
        if _normalize_lookup_key(row.get("name")) == lookup:
            return row
    for row in rows:
        if _catalog_profile_matches(value, row):
            return row
    return None


def find_catalog_profiles(value: str | None, species: str | None = None, limit: int = 20) -> list[dict]:
    """Búsqueda de perfiles por nombre/categoría. Sin filtro de especie (decisión 012)."""
    lookup = _normalize_lookup_key(value)
    if not lookup or _numero_suelto(lookup):
        return []

    query = (
        _client.table("catalog_profiles")
        .select("code, name, category, species, description, price")
        .eq("is_active", True)
        .limit(5000)
    )

    rows = query.execute().data or []
    matches = []
    for row in rows:
        category_key = _normalize_lookup_key(row.get("category"))
        if _catalog_profile_matches(value, row) or lookup == category_key or lookup in category_key:
            matches.append(row)
            if len(matches) >= limit:
                break
    return matches


def get_catalog_profiles_by_codes(codes: list[str], species: str | None = None) -> list[dict]:
    """Perfiles por CÓDIGO. NO filtra por especie a propósito (decisión 012).

    Un código es una petición explícita del cliente, no una sugerencia nuestra. El filtro
    hacía que el bot respondiera "no encuentro el Perfil 653 en el catálogo" a un cliente que
    pedía el 653 para un gato — el 653 existe (Perfil Senior Canino III) y A3 confirmó que en
    su operación un perfil de una especie se pide para otra sin problema. Quien decide es el
    veterinario; el `species` del catálogo queda como ETIQUETA informativa, no como veto.
    El parámetro se conserva para no romper los ~10 call sites.
    """
    clean_codes = [str(code).strip() for code in codes if str(code or "").strip()]
    if not clean_codes:
        return []

    query = (
        _client.table("catalog_profiles")
        .select("code, name, category, species, description, price")
        .in_("code", clean_codes)
        .eq("is_active", True)
    )

    rows = query.execute().data or []
    by_code = {str(row.get("code")): row for row in rows}
    return [by_code[code] for code in clean_codes if code in by_code]


def get_individual_tests_context(species: str | None = None) -> str:
    """Catálogo de ANÁLISIS sueltos para el contexto del modelo. Completo, sin filtrar por
    especie: mismo motivo que `get_catalog_context` (decisión 012).

    Verificado antes del cambio: con un paciente felino, "tenes el 1503?" respondía "No lo
    tengo identificado en el catálogo" — el 1503 es T4 Total Canino y está en la base. Eran
    52 análisis invisibles según la especie."""
    query = _client.table("catalog_tests").select("code, name, category, price").eq("is_active", True)
    rows = query.order("code").execute().data
    if not rows:
        return ""

    from collections import defaultdict
    by_cat: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        by_cat[r["category"]].append(f"{r['code']}-{r['name']} {money(r['price'])}")

    label = f" ({species})" if species else ""
    lines = [f"Análisis individuales A3{label}:"]
    for cat, items in by_cat.items():
        lines.append(f"[{cat}] " + ", ".join(items))
    return "\n".join(lines)


def get_tests_by_codes(codes: list[str]) -> list[dict]:
    if not codes:
        return []
    result = (
        _client.table("catalog_tests")
        .select("code, name, price, category")
        .in_("code", codes)
        .eq("is_active", True)
        .execute()
    )
    return result.data or []


def get_tests_by_codes_or_names(items: list[str]) -> list[dict]:
    if not items:
        return []

    result = (
        _client.table("catalog_tests")
        .select("code, name, price, category")
        .eq("is_active", True)
        .limit(5000)
        .execute()
    )
    rows = result.data or []
    matched = []
    seen = set()
    for raw_item in items:
        lookup = _normalize_lookup_key(raw_item)
        if not lookup or _numero_suelto(lookup):
            continue
        for row in rows:
            code_key = _normalize_lookup_key(row.get("code"))
            name_key = _normalize_lookup_key(row.get("name"))
            if lookup == code_key or lookup == name_key or _tokens_contained(lookup, name_key):
                code = row.get("code")
                if code and code not in seen:
                    matched.append(row)
                    seen.add(code)
                break
    return matched


def _tokens_contained(needle_key: str, haystack_key: str) -> bool:
    """`needle_key` aparece como secuencia CONTIGUA de palabras completas dentro de
    `haystack_key` (ambos ya normalizados con '_' entre tokens). Reemplaza el viejo match
    por subcadena (`needle in haystack`), que producía falsos positivos absurdos al agregar
    análisis: '3' caía dentro de 't3_total', 'pt' dentro de nombres arbitrarios, etc. Con
    límite de palabra, un fragmento suelto ya no resuelve a un test que el cliente no pidió."""
    needle = [t for t in needle_key.split("_") if t]
    hay = [t for t in haystack_key.split("_") if t]
    if not needle or len(needle) > len(hay):
        return False
    for i in range(len(hay) - len(needle) + 1):
        if hay[i:i + len(needle)] == needle:
            return True
    return False


def find_tests_by_area(value: str | None, species: str | None = None, limit: int = 15) -> tuple[str | None, list[dict]]:
    """Análisis individuales que corresponden a un área o tipo de muestra descrito
    por el usuario (ej. "orina" → categoría Uroanálisis / sample "Orina Fresca").
    Devuelve (nombre del área, tests). Permite ofrecer opciones cuando el cliente
    pide por área y no por nombre/código exacto de un perfil."""
    key = _normalize_lookup_key(value)
    # Palabras estructurales y genéricos fuera: el "con" de 'vamos CON el 152...' no
    # identifica un área aunque aparezca en la muestra 'Tubo Tapa Azul CON 3/4 de sangre',
    # ni "medio" identifica Microbiología (vocabulario único en app.catalog; ERR-063/064).
    from app.catalog import STRUCTURAL_TOKENS, GENERIC_DESCRIPTORS
    stop = STRUCTURAL_TOKENS | GENERIC_DESCRIPTORS
    q_tokens = {t for t in key.split("_") if len(t) >= 3 and t not in stop}
    if not q_tokens:
        return None, []

    query = _client.table("catalog_tests").select("code, name, category, sample, price").eq("is_active", True).limit(5000)
    species_key = (species or "").strip().lower()
    if species_key in ("canino", "felino"):
        query = query.in_("species", [species_key, "ambos"])
    try:
        rows = query.execute().data or []
    except Exception:
        return None, []

    # 1) Coincidencia por categoría (más precisa): devuelve toda esa categoría.
    cat_hits: dict[str, list[dict]] = {}
    for row in rows:
        cat_tokens = set(_normalize_lookup_key(row.get("category")).split("_"))
        if q_tokens & cat_tokens:
            cat_hits.setdefault(row.get("category") or "", []).append(row)
    if cat_hits:
        best = max(cat_hits, key=lambda c: len(cat_hits[c]))
        return best, cat_hits[best][:limit]

    # 2) Coincidencia por tipo de muestra (ej. "orina" → "Orina Fresca"). Se excluyen las
    #    muestras ULTRA-genéricas ('sangre', 'suero', 'plasma'): casi todo análisis es de
    #    sangre, así que no identifican un área — 'análisis de sangre' no es "Coagulación".
    from collections import Counter
    _GENERIC_SAMPLE = {"sangre", "sanguineo", "sanguinea", "sanguineos", "suero", "plasma"}
    sample_q = q_tokens - _GENERIC_SAMPLE
    if sample_q:
        sample_hits = [
            row for row in rows
            if sample_q & set(_normalize_lookup_key(row.get("sample")).split("_"))
        ]
        if sample_hits:
            area = Counter(r.get("category") for r in sample_hits).most_common(1)[0][0]
            return area, sample_hits[:limit]

    return None, []


def list_diagnostic_labels(limit: int = 200) -> list[str]:
    """Etiquetas diagnósticas distintas disponibles (CARDIACO, SENIOR CANINO, ...).
    Defensivo: si la tabla aún no existe (migración 012 sin aplicar), devuelve []."""
    try:
        result = _client.table("diagnostic_label_tests").select("label").limit(5000).execute()
    except Exception:
        return []
    seen: list[str] = []
    for row in result.data or []:
        label = row.get("label")
        if label and label not in seen:
            seen.append(label)
    return sorted(seen)[:limit]


def _label_prefix_overlap(q_tokens: list[str], l_tokens: list[str], min_root: int = 5) -> bool:
    """Dos grupos de tokens comparten raíz morfológica si algún par tiene un prefijo
    común de al menos `min_root` caracteres (ej. 'dermatitis' y 'dermatologico' → 'dermat').
    Esto detecta variantes morfológicas sin necesitar listas de sinónimos."""
    for qt in q_tokens:
        for lt in l_tokens:
            if qt == lt:
                return True
            n = min(len(qt), len(lt))
            if n >= min_root:
                shared = sum(1 for a, b in zip(qt, lt) if a == b)
                # El prefijo compartido debe ser consecutivo desde el inicio
                prefix_len = 0
                for a, b in zip(qt, lt):
                    if a == b:
                        prefix_len += 1
                    else:
                        break
                if prefix_len >= min_root:
                    return True
    return False


def find_diagnostic_label(query: str | None, species: str | None = None) -> str | None:
    """Encuentra la etiqueta diagnóstica que mejor corresponde al texto del usuario.

    Tres niveles de coincidencia, del más al menos estricto:
    1. Exacta: el texto normalizado es idéntico a la clave de la etiqueta.
    2. Contenida: la etiqueta completa aparece como subcadena del texto.
    3. Raíz morfológica: algún token del texto y algún token de la etiqueta
       comparten un prefijo de ≥5 caracteres (ej. 'hepatico' ~ 'hepatico_canino',
       'dermatitis' ~ 'dermatologico', 'parasitos' ~ 'parasitologico').
       Cuando varios candidatos coinciden por raíz, se prefiere el que incluye
       la especie ya conocida; si hay empate, se devuelve el más corto/general.
    """
    key = _normalize_lookup_key(query)
    if not key:
        return None
    labels = list_diagnostic_labels()
    label_keys = {label: _normalize_lookup_key(label) for label in labels}

    # 1. Exacta
    for label, lk in label_keys.items():
        if lk == key:
            return label

    # 2. Etiqueta completa contenida en el texto
    for label, lk in label_keys.items():
        if lk and lk in key:
            return label

    # 3. Raíz morfológica compartida (tokens significativos ≥ 4 chars)
    q_tokens = [t for t in key.split("_") if len(t) >= 4]
    if not q_tokens:
        return None
    candidates: list[tuple[str, str]] = []
    for label, lk in label_keys.items():
        l_tokens = [t for t in lk.split("_") if len(t) >= 4]
        if _label_prefix_overlap(q_tokens, l_tokens):
            candidates.append((label, lk))
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0][0]
    # Desambiguar por especie cuando hay variantes canino/felino
    if species:
        species_key = _normalize_lookup_key(species)
        for label, lk in candidates:
            if species_key in lk:
                return label
    # Sin especie: devolver el más corto (más general)
    candidates.sort(key=lambda x: len(x[1]))
    return candidates[0][0]


def get_tests_for_label(label: str | None) -> list[dict]:
    """Pruebas (code, name, price, category) que conforman una etiqueta diagnóstica."""
    if not label:
        return []
    try:
        rows = (
            _client.table("diagnostic_label_tests")
            .select("test_code")
            .eq("label", label)
            .execute()
            .data
            or []
        )
    except Exception:
        return []
    codes = [r["test_code"] for r in rows if r.get("test_code")]
    return get_tests_by_codes(codes)


def list_catalog_tests(limit: int = 500) -> list[dict]:
    result = (
        _client.table("catalog_tests")
        .select("code, name, category, species, sample, price, is_active")
        .eq("is_active", True)
        .order("code")
        .limit(limit)
        .execute()
    )
    return result.data or []


def list_catalog_profiles(limit: int = 500) -> list[dict]:
    result = (
        _client.table("catalog_profiles")
        .select("code, name, category, species, description, price, is_active")
        .eq("is_active", True)
        .order("code")
        .limit(limit)
        .execute()
    )
    return result.data or []


def list_catalog_profiles_for_species(species: str | None = None, limit: int = 6) -> list[dict]:
    """Perfiles del catálogo aplicables a una especie, para recomendar cuando el
    cliente no sabe qué pedir. Prioriza los perfiles propios de la especie sobre los
    genéricos ('ambos'). Defensivo: si falla la consulta devuelve lista vacía."""
    try:
        query = (
            _client.table("catalog_profiles")
            .select("code, name, category, species, description, price")
            .eq("is_active", True)
            .order("code")
            .limit(5000)
        )
        species_key = (species or "").strip().lower()
        if species_key in ("canino", "felino"):
            query = query.in_("species", [species_key, "ambos"])
        rows = query.execute().data or []
    except Exception:
        return []
    rows.sort(key=lambda r: 0 if (r.get("species") or "").strip().lower() == (species or "").strip().lower() else 1)
    return rows[:limit]


def _normalize_for_category_match(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", (text or "").lower())
    return "".join(c for c in decomposed if c.isalnum())


def filter_profiles_by_category_mention(rows: list[dict], text: str) -> list[dict]:
    """Perfiles cuya categoría aparece nombrada en el texto (sin tildes ni espacios:
    'pre quirúrgico' matchea la categoría 'Prequirúrgico'). Pura, sin I/O."""
    normalized_text = _normalize_for_category_match(text)
    if not normalized_text:
        return []
    matched = []
    for row in rows:
        category = _normalize_for_category_match(row.get("category") or "")
        # Categorías muy cortas quedan fuera: riesgo de matchear dentro de otra palabra.
        if len(category) >= 5 and category in normalized_text:
            matched.append(row)
    matched.sort(key=lambda r: (len(str(r.get("code") or "")), str(r.get("code") or "")))
    return matched


def list_catalog_profiles_matching_category(text: str, species: str | None = None,
                                            limit: int = 12) -> list[dict]:
    """Perfiles armados del catálogo cuya CATEGORÍA está nombrada en el texto del
    cliente (ej. 'prequirúrgico' -> perfiles 152-162). Defensivo: [] si falla."""
    try:
        query = (
            _client.table("catalog_profiles")
            .select("code, name, category, species, description, price")
            .eq("is_active", True)
            .limit(5000)
        )
        rows = query.execute().data or []
    except Exception:
        return []
    matched = filter_profiles_by_category_mention(rows, text)
    # Nombrar una categoría ("prequirúrgico") también es explícito, así que no se esconde
    # nada por especie (decisión 012). Pero los del paciente van PRIMERO: el menú sigue
    # siendo útil y los de otra especie quedan al final, disponibles si los pide.
    # El sort es estable, así que dentro de cada grupo se conserva el orden por código.
    species_key = (species or "").strip().lower()
    if species_key:
        matched.sort(key=lambda r: 0 if str(r.get("species") or "ambos").lower()
                     in (species_key, "ambos") else 1)
    return matched[:limit]


def list_conversation_messages(limit: int = 500) -> list[dict]:
    result = (
        _client.table("conversation_messages")
        .select("id, external_chat_id, role, content, created_at")
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    return result.data or []


def _paginado(armar, limit: int) -> list[dict]:
    """Hasta `limit` filas, de a 1000: es el tope por request de Supabase y un `.limit()`
    mayor se corta ahí en silencio. `armar()` devuelve la consulta (ordenada) sin rango."""
    PAGE = 1000
    filas: list[dict] = []
    while len(filas) < limit:
        lote = armar().range(len(filas), min(len(filas) + PAGE, limit) - 1).execute().data or []
        filas.extend(lote)
        if len(lote) < PAGE:
            break
    return filas


def fetch_rows(table: str, select: str = "*", limit: int = 500, order: str | None = None) -> list[dict]:
    """Con `order`, las `limit` MÁS NUEVAS, devueltas en orden cronológico (quien las recorre
    asume que el último evento pisa a los anteriores). Sin orden, pasadas las 1000 filas el
    panel se quedaba con las más viejas y perdía las de los pedidos en curso (auditoría
    2026-10-19)."""
    def armar():
        consulta = _client.table(table).select(select)
        return consulta.order(order, desc=True) if order else consulta
    filas = _paginado(armar, limit)
    return filas[::-1] if order else filas


def insert_rows(table: str, rows: list[dict]) -> list[dict]:
    result = _client.table(table).insert(rows).execute()
    return result.data or []


def update_rows(table: str, filters: dict, payload: dict) -> list[dict]:
    query = _client.table(table).update(payload)
    for field, value in filters.items():
        query = query.eq(field, value)
    result = query.execute()
    return result.data or []


def list_column_prefs(user_key: str) -> list[dict]:
    result = (
        _client.table("dashboard_column_prefs")
        .select("table_id, prefs")
        .eq("user_key", user_key)
        .execute()
    )
    return result.data or []


def upsert_column_prefs(user_key: str, table_id: str, prefs: dict) -> None:
    _client.table("dashboard_column_prefs").upsert({
        "user_key": user_key,
        "table_id": table_id,
        "prefs": prefs,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }, on_conflict="user_key,table_id").execute()


# --------------------------- Cache de facturas (Alegra) ---------------------------

_INVOICE_ORDER_FIELDS = {
    "invoice_date", "number", "client_name", "total", "tax", "subtotal", "status", "synced_at",
}


_INVOICE_LIST_COLUMNS = ("alegra_invoice_id, number, client_nit, client_name, document_type, number_template, "
                         "status, subtotal, tax, total, balance, total_paid, is_stamped, invoice_date, due_date, "
                         "request_id, origin, synced_at")


def upsert_invoices_cache(rows: list[dict]) -> int:
    """Inserta/actualiza filas de facturas en el cache (clave alegra_invoice_id)."""
    if not rows:
        return 0
    _client.table("invoices_cache").upsert(rows, on_conflict="alegra_invoice_id").execute()
    return len(rows)


def _sin_tildes(texto) -> str:
    """Minúsculas y sin acentos, para comparar nombres como los escribe una persona."""
    plano = unicodedata.normalize("NFD", str(texto or ""))
    return "".join(c for c in plano if unicodedata.category(c) != "Mn").lower()


def _limpiar_like(texto: str) -> str:
    """Quita los comodines que escriba el usuario, para que `%` no traiga todo."""
    return re.sub(r"[%_]", " ", str(texto or "")).strip()


def clientes_del_cache_que_coinciden(palabras: list[str], tope: int = 60) -> list[str]:
    """Nombres de cliente del cache que contienen TODAS las palabras, sin mirar tildes.

    Se resuelve acá y no con `ilike` porque en la base conviven «Clinica» y «Clínica» y
    PostgREST no expone `unaccent`: comparar en Python es exacto. Son ~116 nombres
    distintos en 1.200 facturas, así que el filtro después va por lista de nombres.
    """
    if not palabras:
        return []
    filas = list_all_cached_invoices("client_name")
    buscadas = [_sin_tildes(p) for p in palabras]
    nombres = {
        fila.get("client_name") or ""
        for fila in filas
        if all(b in _sin_tildes(fila.get("client_name")) for b in buscadas)
    }
    nombres.discard("")
    return sorted(nombres)[:tope]


def list_cached_invoices(
    filters: dict | None = None,
    page: int = 1,
    per_page: int = 50,
    order_field: str = "invoice_date",
    order_desc: bool = True,
) -> tuple[list[dict], int]:
    """Lista facturas del cache con filtros, orden y paginación del lado servidor.
    Devuelve (filas, total). Sin la columna `raw` (el JSON completo de Alegra): con 100
    filas por página pesaba varios cientos de KB; el detalle la lee `get_cached_invoice`."""
    f = filters or {}
    query = _client.table("invoices_cache").select(_INVOICE_LIST_COLUMNS, count="exact")
    if f.get("status"):
        query = query.eq("status", f["status"])
    if f.get("document_type"):
        query = query.eq("document_type", f["document_type"])
    if f.get("client_nit"):
        # Sin el dígito de verificación ni puntos: en el cache el NIT viene pelado y
        # escribirlo como figura en la factura («32180929-1») no encontraba nada.
        nit = re.sub(r"[^0-9]", "", str(f["client_nit"]).split("-", 1)[0]) or f["client_nit"]
        query = query.ilike("client_nit", f"%{nit}%")
    if f.get("number"):
        query = query.ilike("number", f"%{f['number']}%")
    if f.get("date_from"):
        query = query.gte("invoice_date", f["date_from"])
    if f.get("date_to"):
        query = query.lte("invoice_date", f["date_to"])
    if f.get("total_min") is not None:
        query = query.gte("total", f["total_min"])
    if f.get("total_max") is not None:
        query = query.lte("total", f["total_max"])
    if f.get("search"):
        palabras = [p for p in re.split(r"[\s,]+", _limpiar_like(f["search"])) if p]
        if palabras:
            # El nombre se resuelve por lista de clientes (comparación sin tildes en
            # Python, exacta); el número y el NIT siguen por `ilike`, que ahí alcanza.
            condiciones = []
            crudo = " ".join(palabras)
            if len(palabras) == 1:
                condiciones.append(f"number.ilike.%{crudo}%")
                digitos = re.sub(r"[^0-9]", "", crudo)
                if digitos:
                    condiciones.append(f"client_nit.ilike.%{digitos}%")
            nombres = clientes_del_cache_que_coinciden(palabras)
            if nombres:
                lista = ",".join('"' + n.replace('"', "") + '"' for n in nombres)
                condiciones.append(f"client_name.in.({lista})")
            if condiciones:
                query = query.or_(",".join(condiciones))
            else:
                # Nada puede coincidir: se fuerza el vacío en vez de devolver todo.
                query = query.eq("alegra_invoice_id", "__sin_coincidencias__")
    field = order_field if order_field in _INVOICE_ORDER_FIELDS else "invoice_date"
    # Desempate por la clave: hay días con 125 facturas y, ordenando solo por fecha, una
    # factura podía salir en dos páginas o en ninguna (ERR-187).
    query = query.order(field, desc=order_desc).order("alegra_invoice_id")
    start = max(page - 1, 0) * per_page
    query = query.range(start, start + per_page - 1)
    result = query.execute()
    return result.data or [], (result.count or 0)


def list_all_cached_invoices(columns: str = "*", limit: int = 10000, desde: str | None = None) -> list[dict]:
    """Lee el cache completo (acotado) para métricas y exportación.

    Pagina de a 1000 porque ese es el tope por request de Supabase: con `.limit(10000)`
    a secas devolvía 1000 de 1200 facturas y las métricas del panel salían por debajo
    de la realidad, sin ningún error visible (mismo problema que en
    `list_a3_knowledge_index`). Ordenado de la más nueva a la más vieja (si el tope corta,
    corta lo viejo) y con desempate por id para que las páginas no se pisen."""
    PAGE = 1000
    rows: list[dict] = []
    while len(rows) < limit:
        query = _client.table("invoices_cache").select(columns)
        if desde:
            query = query.gte("invoice_date", desde)
        batch = (
            query.order("invoice_date", desc=True).order("alegra_invoice_id")
            .range(len(rows), min(len(rows) + PAGE, limit) - 1)
            .execute()
            .data
        ) or []
        rows.extend(batch)
        if len(batch) < PAGE:
            break
    return rows


def facturas_de_pedidos(invoice_ids: list) -> dict:
    """{id de Alegra: {status, number, is_stamped}} para el encabezado de cada pedido."""
    ids = [str(i) for i in invoice_ids if i]
    if not ids:
        return {}
    filas = (_client.table("invoices_cache").select("alegra_invoice_id, status, number, is_stamped")
             .in_("alegra_invoice_id", ids).execute()).data or []
    return {str(f["alegra_invoice_id"]): f for f in filas}


def get_cached_invoice(invoice_id: str) -> dict | None:
    """Devuelve una factura del cache por su id de Alegra, o None."""
    result = _client.table("invoices_cache").select("*").eq("alegra_invoice_id", invoice_id).limit(1).execute()
    rows = result.data or []
    return rows[0] if rows else None


# ------------------------------------ Cartera ------------------------------------
# Lo pagado y lo que falta cobrar, para el dashboard de A3 y para el portal del cliente.
# Se lee del cache (`invoices_cache`), que se refresca desde Alegra; los pagos siempre se
# gestionan en Alegra y escalan a contabilidad — acá es solo lectura.

_CARTERA_COLUMNAS = (
    "alegra_invoice_id, number, client_nit, client_name, status, total, balance, "
    "total_paid, invoice_date, due_date"
)


def _nit_cartera(client_nit: str) -> list[str]:
    """NITs exactos con los que buscar la cartera de UN cliente en invoices_cache (que guarda
    solo dígitos, sin DV). Antes se buscaba como subcadena (`ilike %base%`) y un cliente con
    NIT corto veía facturas de decenas de NITs ajenos en su portal (auditoría 2026-10-19)."""
    texto = str(client_nit or "").strip()
    nit = re.sub(r"[^0-9]", "", texto.split("-", 1)[0])
    return [nit] if len(nit) >= 5 else []


def list_cartera(client_nit: str | None = None, solo_pendientes: bool = False,
                 limit: int = 5000) -> list[dict]:
    """Facturas para la vista de cartera, de la más reciente a la más vieja.

    `client_nit` acota al cliente (portal); sin él trae todo (dashboard). Los borradores
    y las anuladas se excluyen: no son deuda ni cobro real."""
    rows: list[dict] = []
    desde = 0
    PAGE = 1000
    while len(rows) < limit:
        query = _client.table("invoices_cache").select(_CARTERA_COLUMNAS)
        if client_nit:
            candidatos = _nit_cartera(client_nit)
            if not candidatos:
                return []  # NIT ilegible o corto: mejor nada que facturas ajenas
            query = query.in_("client_nit", candidatos)
        if solo_pendientes:
            query = query.gt("balance", 0)
        lote = (
            query.not_.in_("status", ["draft", "void", "cancelled", "canceled"])
            .order("due_date", desc=True)
            .range(desde, min(desde + PAGE, limit) - 1)
            .execute()
            .data
        ) or []
        rows.extend(lote)
        if len(lote) < PAGE:
            break
        desde += PAGE
    return rows


def cartera_totales(rows: list[dict], hoy: str | None = None) -> dict:
    """Resume una lista de facturas: facturado, cobrado, por cobrar y vencido.

    Vencido = con saldo y fecha de vencimiento ya pasada. Es lo que A3 tiene que salir a
    cobrar, y lo que el cliente ve como deuda vencida en su portal."""
    referencia = hoy or datetime.now(APP_TIMEZONE).date().isoformat()
    facturado = sum(int(r.get("total") or 0) for r in rows)
    cobrado = sum(int(r.get("total_paid") or 0) for r in rows)
    por_cobrar = sum(int(r.get("balance") or 0) for r in rows)
    vencido = sum(
        int(r.get("balance") or 0)
        for r in rows
        if int(r.get("balance") or 0) > 0 and (r.get("due_date") or "9999") < referencia
    )
    pendientes = [r for r in rows if int(r.get("balance") or 0) > 0]
    return {
        "facturado": facturado,
        "cobrado": cobrado,
        "por_cobrar": por_cobrar,
        "vencido": vencido,
        "facturas": len(rows),
        "facturas_pendientes": len(pendientes),
        "facturas_vencidas": sum(1 for r in pendientes if (r.get("due_date") or "9999") < referencia),
    }


def cartera_por_cliente(rows: list[dict], hoy: str | None = None) -> list[dict]:
    """Agrupa la cartera por cliente, ordenando por lo que más se debe."""
    referencia = hoy or datetime.now(APP_TIMEZONE).date().isoformat()
    por_nit: dict[str, dict] = {}
    for r in rows:
        nit = str(r.get("client_nit") or "-")
        item = por_nit.setdefault(nit, {
            "client_nit": nit,
            "client_name": r.get("client_name") or "Cliente sin nombre",
            "facturado": 0, "cobrado": 0, "por_cobrar": 0, "vencido": 0,
            "facturas": 0, "pendientes": 0, "vence_primero": None,
        })
        saldo = int(r.get("balance") or 0)
        item["facturado"] += int(r.get("total") or 0)
        item["cobrado"] += int(r.get("total_paid") or 0)
        item["por_cobrar"] += saldo
        item["facturas"] += 1
        if saldo > 0:
            item["pendientes"] += 1
            vence = r.get("due_date") or ""
            if vence and (item["vence_primero"] is None or vence < item["vence_primero"]):
                item["vence_primero"] = vence
            if vence and vence < referencia:
                item["vencido"] += saldo
    return sorted(por_nit.values(), key=lambda x: x["por_cobrar"], reverse=True)


# --------------------------- Espejo Anarvet (resultados) ---------------------------

def upsert_anarvet_results(rows: list[dict]) -> int:
    """Inserta/actualiza filas del espejo de resultados (clave dedup_key)."""
    if not rows:
        return 0
    _client.table("anarvet_results").upsert(rows, on_conflict="dedup_key").execute()
    return len(rows)


def estado_anarvet_results(keys: list[str]) -> dict[str, tuple]:
    """Lo que el espejo YA tiene de cada clave: {dedup_key: (resultado, fec_val)}.

    El sync compara contra esto para no reescribir lo que no cambió: un upsert de
    11.700 analitos por hora, casi todos iguales, dejaba ~140.000 filas muertas por día
    y disparaba el refresco completo de la vista (ERR-196, caída del 29/10)."""
    estado: dict[str, tuple] = {}
    for i in range(0, len(keys), 200):
        result = (_client.table("anarvet_results").select("dedup_key, resultado, fec_val")
                  .in_("dedup_key", keys[i:i + 200]).execute())
        for r in result.data or []:
            estado[r["dedup_key"]] = (r.get("resultado"), r.get("fec_val"))
    return estado


def register_anarvet_client_codes(codes: dict[str, str | None]) -> int:
    """Registra cod_cliente nuevos como 'pending' SIN pisar mapeos existentes
    (ignore_duplicates: un código ya mapeado no vuelve a pending). codes es
    {cod_cliente: nombre_cliente}."""
    if not codes:
        return 0
    rows = [{"cod_cliente": cod, "nombre_cliente": nombre} for cod, nombre in codes.items()]
    _client.table("anarvet_client_map").upsert(
        rows, on_conflict="cod_cliente", ignore_duplicates=True
    ).execute()
    return len(rows)


def list_anarvet_client_map(status: str | None = None) -> list[dict]:
    """Lista el mapeo cod_cliente Anarvet → clients, opcionalmente por estado
    (pending | auto | manual | none)."""
    query = _client.table("anarvet_client_map").select("*").order("cod_cliente")
    if status:
        query = query.eq("match_source", status)
    result = query.execute()
    return result.data or []


def assign_anarvet_client(cod_cliente: str, client_id: str | None, source: str) -> None:
    """Asigna un cod_cliente de Anarvet a un client_id nuestro (source: auto|manual),
    o lo marca sin correspondencia con client_id=None y source='none'."""
    _client.table("anarvet_client_map").update({
        "client_id": client_id,
        "match_source": source,
        "matched_at": datetime.now(timezone.utc).isoformat(),
    }).eq("cod_cliente", cod_cliente).execute()


def list_anarvet_informes(
    filters: dict | None = None, page: int = 1, per_page: int = 50
) -> tuple[list[dict], int]:
    """Lista informes (vista anarvet_informes: un paciente en una fecha) con
    filtros y paginación del lado servidor. Devuelve (filas, total)."""
    try:
        return _listar_informes(_TABLA_INFORMES["nombre"], filters, page, per_page)
    except Exception as exc:  # noqa: BLE001
        if "PGRST103" in str(exc) and page > 1:
            # Página más allá de la última (un enlace viejo): vacía, con el total real.
            return [], _listar_informes(_TABLA_INFORMES["nombre"], filters, 1, 1)[1]
        if _TABLA_INFORMES["nombre"] == "anarvet_informes" or "PGRST205" not in str(exc):
            raise
        # Migración 037 todavía sin aplicar: la vista de siempre (lenta, pero existe).
        _TABLA_INFORMES["nombre"] = "anarvet_informes"
        return _listar_informes("anarvet_informes", filters, page, per_page)


# Los informes se leen de la vista MATERIALIZADA (migración 037): la vista común reagrupa
# los ~270.000 analitos (7.800 informes) en cada consulta y Postgres la corta a los 8 s (ERR-187).
_TABLA_INFORMES = {"nombre": "anarvet_informes_mat"}


def refrescar_anarvet_informes() -> None:
    """Recalcula la vista materializada; la llama el sync al terminar."""
    _client.rpc("refrescar_anarvet_informes").execute()


def _listar_informes(tabla: str, filters: dict | None, page: int, per_page: int) -> tuple[list[dict], int]:
    f = filters or {}
    query = _client.table(tabla).select("*", count="exact")
    if f.get("cod_cliente"):
        query = query.eq("cod_cliente", f["cod_cliente"])
    if f.get("date_from"):
        query = query.gte("fecha_solicitud", f["date_from"])
    if f.get("date_to"):
        query = query.lte("fecha_solicitud", f["date_to"])
    if f.get("search"):
        term = str(f["search"]).replace(",", " ").strip()
        if term:
            query = query.or_(
                f"mascota.ilike.%{term}%,nombre_propietario.ilike.%{term}%,"
                f"nombre_cliente.ilike.%{term}%,codigo.ilike.%{term}%"
            )
    query = query.order("fecha_solicitud", desc=True).order("codigo")
    start = max(page - 1, 0) * per_page
    query = query.range(start, start + per_page - 1)
    result = query.execute()
    return result.data or [], (result.count or 0)


def max_anarvet_fecha_solicitud() -> str | None:
    """Última `fecha_solicitud` que hay en el espejo, o None si está vacío.

    Es el punto de partida del sync incremental: hasta acá ya se trajo todo.
    """
    result = (
        _client.table("anarvet_results")
        .select("fecha_solicitud")
        .order("fecha_solicitud", desc=True)
        .limit(1)
        .execute()
    )
    filas = result.data or []
    return filas[0].get("fecha_solicitud") if filas else None


def count_anarvet_informes_por_cliente() -> dict[str, int]:
    """Cuántos informes tiene cada `cod_cliente` de Anarvet.

    Sirve para priorizar el mapeo pendiente: resolver el código con 65 informes rinde
    más que uno con 1. PostgREST no expone `GROUP BY`: lo agrupa una función de la base.
    """
    # Agrupado en la base (migración 037). Paginar la vista dejó de servir: con ~7.800
    # informes cada página la recalcula y desde la décima Postgres la corta por statement
    # timeout — la pantalla respondía 500 (ERR-187). Si la función todavía no existe, el
    # error sube y la pantalla se muestra sin los conteos.
    filas = _client.rpc("anarvet_informes_por_cliente").execute().data or []
    return {str(f.get("cod_cliente") or ""): int(f.get("informes") or 0) for f in filas}


def get_anarvet_informe(codigo: str, fecha_solicitud: str) -> list[dict]:
    """Analitos de un informe (paciente + fecha), ordenados por examen y analito."""
    result = (
        _client.table("anarvet_results")
        .select("*")
        .eq("codigo", codigo)
        .eq("fecha_solicitud", fecha_solicitud)
        .order("examen_cod")
        .order("analito_cod")
        .execute()
    )
    return result.data or []


def list_custom_profiles(client_id: str | None = None, limit: int = 100) -> list[dict]:
    query = _client.table("client_custom_profiles").select("*, clients(clinic_name)").order("created_at", desc=True).limit(limit)
    if client_id:
        query = query.eq("client_id", client_id)
    result = query.execute()
    rows = result.data or []
    for row in rows:
        client = row.get("clients") if isinstance(row.get("clients"), dict) else {}
        row["client_name"] = client.get("clinic_name") or "Cliente"
    return rows


def save_custom_profile(payload: dict) -> dict:
    """Guarda un perfil personalizado armado a mano en el dashboard.

    Entra al MISMO circuito que los que registra el agente: con su `items_signature` y su
    `usage_count`. Sin eso, el perfil guardado desde la plataforma quedaba fuera de
    `list_favorite_profiles` (que ordena por usos) y, cuando la clínica volvía a pedir lo
    mismo por el chat, `record_custom_profile_use` no lo reconocía y creaba una fila
    duplicada. El sentido de guardarlo es que el agente se lo reofrezca a esa veterinaria.
    """
    datos = dict(payload or {})
    items = datos.get("items_json") or []
    firma = _items_signature(items)
    datos.setdefault("items_signature", firma)
    datos.setdefault("usage_count", 1)
    datos.setdefault("last_used_at", datetime.now(timezone.utc).isoformat())

    # Si esa clínica ya tiene el mismo conjunto de análisis, se renombra en vez de duplicar.
    if datos.get("client_id") and firma:
        existente = (
            _client.table("client_custom_profiles")
            .select("id")
            .eq("client_id", datos["client_id"])
            .eq("items_signature", firma)
            .limit(1)
            .execute()
        ).data or []
        if existente:
            actualizado = (
                _client.table("client_custom_profiles")
                .update({"name": datos.get("name") or "Perfil personalizado",
                         "last_used_at": datos["last_used_at"]})
                .eq("id", existente[0]["id"])
                .execute()
            )
            return (actualizado.data or [{}])[0]

    result = _client.table("client_custom_profiles").insert(datos).execute()
    return (result.data or [{}])[0]


def update_catalog_item(tabla: str, code: str, cambios: dict) -> dict | None:
    """Edita un ítem del catálogo (precio y/o etiqueta de especie) desde el dashboard.

    Hasta ahora el catálogo era de SOLO LECTURA: cambiar un precio exigía SQL a mano. A3 lo
    pidió el 07/04 (es el pendiente más antiguo) y la etiqueta de especie el 28/07 — sin ella
    no pueden marcar qué perfiles son exclusivos, que es lo que hace útil la decisión 012.

    `tabla` se valida contra una lista blanca: viene de la request y nunca puede componer el
    nombre libremente. Devuelve la fila actualizada o None si no existe.
    """
    if tabla not in ("catalog_tests", "catalog_profiles"):
        raise ValueError(f"tabla de catálogo no permitida: {tabla!r}")
    code = str(code or "").strip()
    if not code or not cambios:
        return None
    result = _client.table(tabla).update(cambios).eq("code", code).execute()
    return (result.data or [None])[0]


def log_catalog_change(tabla: str, code: str, antes: dict, despues: dict, por: str | None) -> None:
    """Registra un cambio de catálogo. Editar un precio mueve plata: tiene que rastrearse.

    No se usa `request_events` porque su `request_id` es NOT NULL y un cambio de catálogo no
    pertenece a ninguna orden (verificado contra la base). Nunca lanza: la auditoría es
    complementaria y el cambio ya se aplicó."""
    try:
        _client.table("catalog_audit").insert({
            "source_table": tabla,
            "code": str(code),
            "before_json": antes or {},
            "after_json": despues or {},
            "changed_by": por or "operator",
        }).execute()
    except Exception:
        return


def get_catalog_item(tabla: str, code: str) -> dict | None:
    """Fila actual de un ítem del catálogo. Se usa para registrar el valor ANTERIOR en la
    auditoría de un cambio de precio."""
    if tabla not in ("catalog_tests", "catalog_profiles"):
        raise ValueError(f"tabla de catálogo no permitida: {tabla!r}")
    result = _client.table(tabla).select("*").eq("code", str(code or "").strip()).limit(1).execute()
    return (result.data or [None])[0]


def list_discount_tiers() -> list[dict]:
    """Tramos del descuento por volumen (tabla discount_tiers), ordenados por
    mínimo de pruebas. Vacío si la migración 021 no corrió — app/pricing.py
    cae al fallback de config.DISCOUNT_TIERS."""
    result = (
        _client.table("discount_tiers")
        .select("min_tests, pct")
        .order("min_tests")
        .execute()
    )
    return result.data or []


def replace_discount_tiers(tiers: list[dict], updated_by: str | None) -> list[dict]:
    """Reemplaza TODOS los tramos (son ~14 filas: delete-all + insert es más
    simple y atómico a nivel de resultado que un diff fila a fila)."""
    _client.table("discount_tiers").delete().neq("min_tests", -1).execute()
    payload = [
        {"min_tests": int(t["min_tests"]), "pct": float(t["pct"]), "updated_by": updated_by or "operator"}
        for t in tiers
    ]
    result = _client.table("discount_tiers").insert(payload).execute()
    return result.data or []


def update_custom_profile(profile_id: str, payload: dict) -> dict | None:
    """Edita un perfil guardado. Por ahora solo el nombre: los items y el cliente se
    definen al crearlo desde el builder, y cambiarlos por acá dejaria la cotizacion
    fuera de sincronia con lo que se guardo."""
    nombre = str((payload or {}).get("name") or "").strip()
    if not profile_id or not nombre:
        return None
    result = _client.table("client_custom_profiles").update({"name": nombre}).eq("id", profile_id).execute()
    return (result.data or [None])[0]


def delete_custom_profile(profile_id: str) -> bool:
    result = _client.table("client_custom_profiles").delete().eq("id", profile_id).execute()
    return bool(result.data)


# ── Perfiles favoritos por clínica (decisión 012 / pedido de A3 del 06/05) ──────
# El agente registra qué pide cada clínica y se lo reofrece la próxima vez. Todas estas
# funciones son DEFENSIVAS: corren dentro del cierre de una orden y de la identificación del
# cliente, así que un fallo no puede tumbar el turno.

def _items_signature(items: list[dict]) -> str:
    """Huella del conjunto de análisis, independiente del orden en que los pidió.
    Permite reconocer que la clínica volvió a pedir LO MISMO y sumar al contador en vez de
    duplicar la fila (`save_custom_profile` es un INSERT puro)."""
    codigos = sorted({str(i.get("code") or "").strip() for i in (items or []) if i.get("code")})
    return "|".join(codigos)


def record_custom_profile_use(client_id: str | None, items: list[dict], name: str) -> None:
    """Suma un uso al favorito de esta clínica, o lo crea si es la primera vez."""
    firma = _items_signature(items)
    if not client_id or not firma:
        return
    now = datetime.now(timezone.utc).isoformat()
    try:
        existente = (
            _client.table("client_custom_profiles")
            .select("id, usage_count")
            .eq("client_id", client_id)
            .eq("items_signature", firma)
            .limit(1)
            .execute()
        ).data or []
        if existente:
            fila = existente[0]
            _client.table("client_custom_profiles").update({
                "usage_count": int(fila.get("usage_count") or 1) + 1,
                "last_used_at": now,
            }).eq("id", fila["id"]).execute()
            return
        _client.table("client_custom_profiles").insert({
            "client_id": client_id,
            "name": name,
            "items_json": items,
            "items_signature": firma,
            "usage_count": 1,
            "last_used_at": now,
            "created_by": "agente",
        }).execute()
    except Exception:
        # Puede faltar la migración 019 (columnas nuevas) o caerse la red: registrar el
        # favorito es un extra, nunca puede romper el cierre de una orden.
        return


def list_favorite_profiles(client_id: str | None, limit: int = 3) -> list[dict]:
    """Los que esta clínica más pide, primero. Vacío si no hay o si algo falla."""
    if not client_id:
        return []
    try:
        result = (
            _client.table("client_custom_profiles")
            .select("id, name, items_json, usage_count")
            .eq("client_id", client_id)
            .order("usage_count", desc=True)
            .order("last_used_at", desc=True)
            .limit(limit)
            .execute()
        )
        return result.data or []
    except Exception:
        return []


def update_request(request_id: str, payload: dict) -> bool:
    result = _client.table("requests").update(payload).eq("id", request_id).execute()
    return bool(result.data)


def create_request_event(request_id: str, event_type: str, event_payload: dict) -> None:
    _client.table("request_events").insert({
        "request_id": request_id,
        "event_type": event_type,
        "event_payload": event_payload,
    }).execute()


def _as_catalog_item_list(value) -> list[str]:
    if isinstance(value, list):
        raw_items = value
    elif isinstance(value, str):
        raw_items = [value]
    else:
        return []
    return [str(item).strip() for item in raw_items if str(item or "").strip()]


def _as_int(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _catalog_description_items(description: str | None) -> list[str]:
    items = []
    current = []
    depth = 0
    for char in description or "":
        if char == "(":
            depth += 1
        elif char == ")" and depth > 0:
            depth -= 1

        if char == "," and depth == 0:
            item = "".join(current).strip()
            if item:
                items.append(item)
            current = []
        else:
            current.append(char)

    item = "".join(current).strip()
    if item:
        items.append(item)
    return items


def _event_test_rows(items: list[str]) -> list[dict]:
    rows = get_tests_by_codes_or_names(items)
    return [
        {
            "code": row.get("code"),
            "name": row.get("name"),
            "price": _as_int(row.get("price")),
        }
        for row in rows
    ]


def _profile_event_payload(fields: dict) -> dict | None:
    code = fields.get("_selected_profile_code")
    name = fields.get("_selected_profile_name") or fields.get("exam_type")
    added_items = _as_catalog_item_list(fields.get("selected_tests"))
    # Con análisis sueltos guardados el payload SALE aunque exam_type haya quedado vacío
    # (Ronda 4, consulta_primero: la orden se registró con el 1101 en selected_tests pero
    # sin exam_type → payload None → pedido cerrado "sin especificar" y SIN factura).
    # El dinero sigue a lo que quedó guardado, no a un campo de display.
    if not code and not name and not added_items:
        return None
    if not name and added_items:
        name = f"Perfil personalizado ({len(added_items)} análisis)"

    base_price = _as_int(fields.get("_selected_profile_price"))
    added_tests = _event_test_rows(added_items)
    removed_tests = _event_test_rows(_as_catalog_item_list(fields.get("removed_tests")))
    # Perfiles ADICIONALES de la misma orden (ERR-077 en el chat, y desde 2026-08-28 también
    # en la carga manual). El resumen que ve el cliente ya los sumaba, pero el payload que se
    # persiste —el que después factura `build_invoice_lines`— los ignoraba: una orden con tres
    # perfiles se facturaba con uno solo.
    extra_profiles = [
        {"code": str(p.get("code") or ""), "name": p.get("name") or "", "price": _as_int(p.get("price"))}
        for p in (fields.get("_extra_profiles") or [])
    ]
    if not code and not base_price and added_tests:
        # Perfil PERSONALIZADO (solo pruebas sueltas): el total persistido debe ser el
        # cotizado en el chat, que incluye el descuento por volumen (2026-07-16: la orden
        # quedaba registrada por $48.000 cuando al cliente se le cotizó $41.280).
        custom = calculate_custom_profile_total(added_tests)
        totals = {
            "base": 0,
            "added": custom["subtotal"],
            "removed": 0,
            "subtotal": custom["subtotal"],
            "volume_discount": custom["discount"],
            "total": custom["total"],
        }
    else:
        # Mismo criterio que el resumen del chat (orders.py): los perfiles adicionales
        # entran como agregados, para que el total persistido sea el que se cotizó.
        totals = calculate_profile_adjusted_total(
            base_price,
            [test["price"] for test in added_tests] + [p["price"] for p in extra_profiles],
            [test["price"] for test in removed_tests],
        )

    return {
        "base_profile": {
            "code": code,
            "name": name,
            "price": base_price,
        },
        "included_tests": _catalog_description_items(fields.get("_selected_profile_description")),
        "extra_profiles": extra_profiles,
        "added_tests": added_tests,
        "removed_tests": removed_tests,
        "total_estimated": totals["total"],
        "price_adjustment": totals,
    }


def _service_order_event_payload(fields: dict, requested_at: datetime) -> dict:
    return {
        "date": requested_at.date().isoformat(),
        "requesting_doctor": fields.get("requesting_doctor"),
        "clinic_name": fields.get("clinic_name") or fields.get("_client_display_name"),
        "clinic_phone": fields.get("_client_phone") or fields.get("clinic_phone"),
        "pickup_address": fields.get("pickup_address"),
        "patient": {
            "name": fields.get("patient_name"),
            "species": fields.get("species"),
            "breed": fields.get("breed"),
            "sex": fields.get("sex"),
            "age": fields.get("patient_age"),
            "owner_name": fields.get("owner_name"),
        },
        # Cuándo tomó la muestra la veterinaria, según la declaró el cliente. Vive en el
        # payload del evento y no como columna: mismo criterio que el resto de la orden de
        # servicio (decisión 006), así no hace falta migrar `requests`.
        "sample_taken_date": fields.get("sample_taken_date"),
        "exam_type": fields.get("exam_type"),
        "observations": fields.get("observations"),
        "payment_method": fields.get("payment_method"),
    }


def get_courier_for_client(client_id: str) -> dict | None:
    result = (
        _client.table("client_courier_assignment")
        .select("courier_id, couriers(id, name, phone, availability)")
        .eq("client_id", client_id)
        .execute()
    )
    if result.data:
        return result.data[0].get("couriers")
    return None


def _auto_assign_courier(client_id: str) -> dict | None:
    """Asignación automática por zona cuando el cliente no tiene motorizado en
    client_courier_assignment. Resuelve la zona desde address/zone del cliente
    (cascada determinista, sin geocoding) y PERSISTE el resultado con
    assigned_by='auto_zone': las órdenes siguientes salen de la tabla, igual
    que una asignación manual (invariante: motorizado determinista por tabla).
    Nunca lanza — cualquier fallo devuelve None y la orden escala como hoy."""
    try:
        client = get_client_by_id(client_id)
        if not client:
            return None
        from app.services import maestros_db  # import local: maestros_db importa este módulo
        try:
            municipios = maestros_db.list_municipios(solo_activos=True)
        except Exception:  # sin la tabla 034, la cascada de Bogotá sigue igual que antes
            municipios = []
        resolved = zone_routing.resolve_zone_courier(
            address=client.get("address"),
            zone_text=client.get("zone"),
            coverage_rows=list_courier_locality_coverage(),
            zone_rows=list_territorial_zones(),
            city=client.get("city"),
            municipios=municipios,
        )
        if not resolved:
            return None
        upsert_client_assignment(client_id, resolved["courier_id"], assigned_by="auto_zone")
        return get_courier_for_client(client_id)
    except Exception as exc:
        logger.warning("auto-asignación por zona falló para %s: %s", client_id, exc)
        return None


def list_active_couriers(limit: int = 500) -> list[dict]:
    result = (
        _client.table("couriers")
        .select("id, name, phone, availability, is_active, color, chatwoot_conversation_id")
        .eq("is_active", True)
        .order("name")
        .limit(limit)
        .execute()
    )
    return result.data or []


# Lo unico que la plataforma puede tocar de un motorizado. La request nunca compone
# el payload libremente: el id, las fechas y cualquier columna nueva quedan afuera.
def get_request_with_client(request_id: str) -> dict | None:
    """La orden con su cliente, para armar el aviso al motorizado reasignado."""
    result = (_client.table("requests")
              .select("order_number, status, service_area, pickup_address, scheduled_pickup_date, clients(clinic_name)")
              .eq("id", request_id).limit(1).execute())
    return result.data[0] if result.data else None


def get_courier(courier_id: str) -> dict | None:
    result = _client.table("couriers").select("*").eq("id", courier_id).limit(1).execute()
    return result.data[0] if result.data else None


# chatwoot_conversation_id: el vinculo para avisarle al motorizado (migracion 032).
CAMPOS_COURIER = ("name", "phone", "availability", "color", "is_active",
                  "chatwoot_conversation_id")


def update_courier(courier_id: str, payload: dict) -> bool:
    """Edita un motorizado. Solo pasan los campos de `CAMPOS_COURIER`."""
    cambios = {k: v for k, v in (payload or {}).items() if k in CAMPOS_COURIER}
    if not courier_id or not cambios:
        return False
    result = _client.table("couriers").update(cambios).eq("id", courier_id).execute()
    return bool(result.data)


def create_courier(payload: dict) -> dict | None:
    """Alta de un motorizado. Nace activo; sin nombre no se crea."""
    datos = {k: v for k, v in (payload or {}).items() if k in CAMPOS_COURIER}
    nombre = str(datos.get("name") or "").strip()
    if not nombre:
        return None
    datos["name"] = nombre
    datos.setdefault("availability", "available")
    datos["is_active"] = True
    result = _client.table("couriers").insert(datos).execute()
    return (result.data or [None])[0]


def list_couriers(limit: int = 500) -> list[dict]:
    """Todos los motorizados, activos e inactivos, para la pantalla del equipo.
    `list_active_couriers` sigue sirviendo a las asignaciones, que solo ven activos.
    Con `*` también viene `numero` (el ID corto, migración 044) si ya está aplicada."""
    result = (
        _client.table("couriers")
        .select("*")
        .order("is_active", desc=True)
        .order("name")
        .limit(limit)
        .execute()
    )
    return result.data or []


def list_courier_locality_coverage(limit: int = 500) -> list[dict]:
    result = (
        _client.table("courier_locality_coverage")
        .select("locality_code, locality_name, courier_id, assigned_by, assigned_at, couriers(id, name, phone, availability)")
        .limit(limit)
        .execute()
    )
    return result.data or []


def list_territorial_zones(limit: int = 100) -> list[dict]:
    result = (
        _client.table("territorial_zones")
        .select("*")
        .order("zone_number")
        .limit(limit)
        .execute()
    )
    return result.data or []


def list_territorial_neighborhoods(limit: int = 3000) -> list[dict]:
    # Paginado: son 1.649 barrios y un `.limit(3000)` a secas devolvía 1000 (ERR-187).
    return _paginado(lambda: _client.table("territorial_neighborhoods")
                     .select("locality_code, locality_name, zone_number, courier_name, cantidad_barrios")
                     .order("id"), limit)


def upsert_courier_locality_coverage(
    *,
    locality_code: str,
    locality_name: str,
    courier_id: str,
    assigned_by: str,
) -> None:
    _client.table("courier_locality_coverage").upsert({
        "locality_code": locality_code,
        "locality_name": locality_name,
        "courier_id": courier_id,
        "assigned_by": assigned_by,
    }, on_conflict="locality_code").execute()


def delete_courier_locality_coverage(locality_code: str) -> bool:
    result = _client.table("courier_locality_coverage").delete().eq("locality_code", locality_code).execute()
    return bool(result.data)


def upsert_client_assignment(client_id: str, courier_id: str | None, assigned_by: str) -> None:
    if courier_id:
        _client.table("client_courier_assignment").upsert({
            "client_id": client_id,
            "courier_id": courier_id,
            "assigned_by": assigned_by,
        }, on_conflict="client_id").execute()
    else:
        _client.table("client_courier_assignment").delete().eq("client_id", client_id).execute()


def list_clients_basic(limit: int = 5000) -> list[dict]:
    """Padrón liviano para cruzar contra una lista externa: solo los campos que la
    carga masiva compara y completa. Pagina de a 1000 (tope por request)."""
    PAGE = 1000
    rows: list[dict] = []
    while len(rows) < limit:
        batch = (
            _client.table("clients")
            .select("id, clinic_name, tax_id, phone, address, zone, city, email, electronic_invoice, is_active")
            .order("clinic_name")
            .range(len(rows), min(len(rows) + PAGE, limit) - 1)
            .execute()
            .data
        ) or []
        rows.extend(batch)
        if len(batch) < PAGE:
            break
    return rows


def create_client(payload: dict) -> dict | None:
    """Alta directa de un cliente. La usa la carga masiva por CSV: es una carga
    administrativa del personal con una lista de A3, no una solicitud del chat
    (esa sigue pasando por `create_pending_client_review`)."""
    payload = {k: v for k, v in (payload or {}).items() if v not in (None, "")}
    if not payload.get("clinic_name"):
        return None
    payload.setdefault("is_active", True)
    # billing_type es NOT NULL sin default en la tabla: sin esto, TODA alta por CSV
    # reventaba con 23502. "cash" es como opera casi todo el padrón (991 de 992).
    payload.setdefault("billing_type", "cash")
    # address también es NOT NULL sin default: una lista sin dirección (nombre y NIT)
    # reventaba cada alta con 23502. Vacía se completa después (ficha o carga).
    payload.setdefault("address", "")
    result = _client.table("clients").insert(payload).execute()
    return (result.data or [None])[0]


def create_catalog_item(tabla: str, payload: dict) -> dict | None:
    """Alta de un análisis o perfil. `tabla` va contra lista blanca, igual que en
    update_catalog_item: el nombre nunca se compone con datos de la request."""
    if tabla not in ("catalog_tests", "catalog_profiles"):
        raise ValueError(f"tabla de catálogo no permitida: {tabla!r}")
    payload = {k: v for k, v in (payload or {}).items() if v not in (None, "")}
    if not payload.get("code") or not payload.get("name"):
        return None
    result = _client.table(tabla).insert(payload).execute()
    return (result.data or [None])[0]


def update_client_profile(client_id: str, payload: dict) -> bool:
    result = _client.table("clients").update(payload).eq("id", client_id).execute()
    return bool(result.data)


def list_a3_knowledge_index(limit: int = 20000, columns: str = "*") -> list[dict]:
    """Fichas de knowledge, paginando de a 1000 (tope por request de Supabase).

    Con `.limit(5000)` a secas devolvía 1000 de 1427 y al dashboard le faltaban 427 fichas
    (correo, nombre comercial, régimen) sin ningún error visible.
    """
    PAGE = 1000
    rows: list[dict] = []
    while len(rows) < limit:
        batch = (
            _client.table("clients_a3_knowledge")
            .select(columns)
            .range(len(rows), min(len(rows) + PAGE, limit) - 1)
            .execute()
            .data
        ) or []
        rows.extend(batch)
        if len(batch) < PAGE:
            break
    return rows


def find_clients_by_professional(name: str | None, limit: int = 5) -> list[dict]:
    """Clientes donde trabaja el médico buscado, para identificar por el nombre del veterinario.

    El agente identifica CLIENTES (clínicas) contra `clients`, así que un veterinario que dice
    su propio nombre no se encontraba nunca aunque estuviera cargado: vive en
    `clients_a3_professionals`. Devuelve las clínicas del médico que SÍ son clientes activos,
    con la misma forma que `find_client_matches` para reusar el menú de selección.
    """
    query = _normalize_lookup_key(name)
    if not query or len(query) < 4:
        return []
    q_tokens = [t for t in query.split("_") if t and t not in _CLIENT_QUERY_STOPWORDS]
    if not q_tokens:
        return []
    q_compact = "".join(q_tokens)

    scored: list[tuple[float, str]] = []
    for row in list_client_professionals():
        score = _name_match_score(q_tokens, q_compact, row.get("professional_name"))
        if score:
            scored.append((score, _normalize_lookup_key(row.get("clinic_key"))))
    if not scored:
        return []

    best_by_clinic: dict[str, float] = {}
    for score, clinic_key in scored:
        if clinic_key and score > best_by_clinic.get(clinic_key, 0.0):
            best_by_clinic[clinic_key] = score

    clients_by_key = {
        _normalize_lookup_key(c["clinic_name"]): c
        for c in _fetch_all_active_clients("id, clinic_name, tax_id, phone, address, zone, email")
    }
    matches = [
        (score, clients_by_key[clinic_key])
        for clinic_key, score in best_by_clinic.items()
        if clinic_key in clients_by_key
    ]
    matches.sort(key=lambda pair: (-pair[0], pair[1]["clinic_name"]))
    return [client for _score, client in matches[:limit]]


def list_client_professionals(limit: int = 20000) -> list[dict]:
    """Médicos por clínica (clinic_key → profesional), paginando de a 1000.

    Supabase corta cada request en 1000 filas: con `.limit(5000)` a secas devolvía 1000 de
    1554 y los médicos del último tramo no se encontraban nunca (ni en la identificación por
    nombre del veterinario, ni en la ficha del dashboard).
    """
    PAGE = 1000
    rows: list[dict] = []
    while len(rows) < limit:
        batch = (
            _client.table("clients_a3_professionals")
            .select("clinic_key, professional_name, professional_card")
            .order("professional_name")
            .range(len(rows), min(len(rows) + PAGE, limit) - 1)
            .execute()
            .data
        ) or []
        rows.extend(batch)
        if len(batch) < PAGE:
            break
    return rows


def upsert_client_profile(payload: dict) -> None:
    _client.table("clients_a3_knowledge").upsert(payload, on_conflict="clinic_key").execute()


def list_clients_with_assignment(limit: int = 5000) -> list[dict]:
    """Todos los clientes con su motorizado, paginando de a 1000 (tope por request de Supabase).

    Antes traía solo `limit=500` de 804 clientes: el dashboard no mostraba a los 304 que caían
    después de la "L" por orden alfabético, y con ellos quedaban invisibles altas pendientes
    que recepción no podía aprobar.
    """
    PAGE = 1000
    rows: list[dict] = []
    while len(rows) < limit:
        batch = (
            _client.table("clients")
            .select(
                "id, clinic_name, tax_id, phone, address, zone, city, billing_type, is_active, email, "
                "electronic_invoice, invoice_note, "
                "client_courier_assignment(courier_id, couriers(id, name, phone, availability, is_active))"
            )
            .order("clinic_name")
            .range(len(rows), min(len(rows) + PAGE, limit) - 1)
            .execute()
            .data
        ) or []
        rows.extend(batch)
        if len(batch) < PAGE:
            break
    return rows


def list_requests(limit: int = 500, status: str | None = None) -> list[dict]:
    query = (
        _client.table("requests")
        .select("*, clients(clinic_name), couriers(name)")
        .order("requested_at", desc=True)
        .limit(limit)
    )
    if status:
        query = query.eq("status", status)
    result = query.execute()
    return result.data or []


def list_pickups_between(date_from: str, date_to: str, limit: int = 1000) -> list[dict]:
    """Recogidas programadas entre dos fechas (inclusive), para la agenda de
    motorizados. Excluye las canceladas: ocupan lugar en la semana y no se recogen."""
    result = (
        _client.table("requests")
        .select("id, order_number, status, priority, pickup_address, patient_name, exam_type, "
                "scheduled_pickup_date, assigned_courier_id, client_id, "
                "clients(clinic_name, phone), couriers(name)")
        .gte("scheduled_pickup_date", date_from)
        .lte("scheduled_pickup_date", date_to)
        .neq("status", "cancelled")
        .order("scheduled_pickup_date")
        .limit(limit)
        .execute()
    )
    return result.data or []


def list_sessions(limit: int = 500) -> list[dict]:
    result = (
        _client.table("telegram_sessions")
        .select(
            "external_chat_id, client_id, phase_current, intent_current, requires_handoff, "
            "handoff_area, captured_fields, updated_at, clients(clinic_name, phone)"
        )
        .order("updated_at", desc=True)
        .limit(limit)
        .execute()
    )
    return result.data or []


def list_request_events(request_id: str, limit: int = 20) -> list[dict]:
    result = (
        _client.table("request_events")
        .select("id, request_id, event_type, event_payload, created_at")
        .eq("request_id", request_id)
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    return result.data or []


def update_request_status(
    request_id: str,
    status: str,
    assigned_courier_id: str | None = None,
    fallback_reason: str | None = None,
) -> dict | None:
    payload: dict = {"status": status}
    if assigned_courier_id is not None:
        payload["assigned_courier_id"] = assigned_courier_id
    if fallback_reason is not None:
        payload["fallback_reason"] = fallback_reason

    result = (
        _client.table("requests")
        .update(payload)
        .eq("id", request_id)
        .execute()
    )
    if not result.data:
        return None

    updated = result.data[0]
    _client.table("request_events").insert({
        "request_id": request_id,
        "event_type": "status_updated",
        "event_payload": {
            "source": "platform_api",
            "status": updated.get("status"),
            "assigned_courier_id": updated.get("assigned_courier_id"),
            "fallback_reason": updated.get("fallback_reason"),
        },
    }).execute()
    return updated


# ── Requests ──────────────────────────────────────────────────────────────────

# La columna requests.entry_channel tiene un CHECK constraint (requests_entry_channel_check)
# que hoy solo admite "telegram". El cliente entra por Telegram aunque el agente opere vía
# Chatwoot, así que el valor en la columna se mantiene dentro de lo permitido y el canal real
# del agente se preserva en el event_payload (source). Sin esto, cerrar una orden por Chatwoot
# lanzaba APIError 23514 y el turno final no respondía. La migración 031 amplió el CHECK:
# la columna ya distingue chatwoot y whatsapp (tapón #1 para conectar el número de A3).
# Un canal desconocido sigue cayendo a "telegram" para no romper el insert.
# Los mismos que admite el CHECK de requests.entry_channel (migración 031). Sin «portal»
# acá, las órdenes del portal quedaban registradas como si vinieran por Telegram.
_ALLOWED_ENTRY_CHANNELS = {"telegram", "chatwoot", "whatsapp", "portal"}


def create_request(chat_id: str, session: dict, ai_response: dict,
                   pedido_id: str | None = None, columnas: dict | None = None,
                   avisar_motorizado: bool = True) -> str | None:
    """Crea la orden. `pedido_id` la asocia a un pedido (decisión 011); si es None la orden
    queda suelta y se comporta exactamente como antes — así entran las del portal y las
    históricas.

    `columnas` pisa lo calculado (estado, motorizado, fecha) y `avisar_motorizado=False`
    calla el aviso: es la carga manual de una recogida que YA se hizo (`app/orden_manual.py`).
    El chat y el portal no los usan."""
    intent = ai_response["intent"]
    fields = ai_response.get("captured_fields", {})
    client_id = session.get("client_id")
    now = datetime.now(timezone.utc)
    source_channel = session.get("channel") or "telegram"
    entry_channel = source_channel if source_channel in _ALLOWED_ENTRY_CHANNELS else "telegram"

    request_data = {
        "client_id":           client_id,
        "entry_channel":       entry_channel,
        "service_area":        INTENT_TO_SERVICE_AREA.get(intent, "unknown"),
        "intent":              intent,
        "priority":            "normal",
        "status":              "received",
        "exam_type":           fields.get("exam_type"),
        "patient_name":        fields.get("patient_name"),
        "species":             fields.get("species"),
        "patient_age":         fields.get("patient_age"),
        "owner_name":          fields.get("owner_name"),
        "pickup_address":      fields.get("pickup_address"),
        "requested_at":        now.isoformat(),
        "fallback_reason":     None,
        "assigned_courier_id": None,
        "scheduled_pickup_date": None,
    }

    if intent == "route_scheduling" and client_id:
        courier = get_courier_for_client(client_id) or _auto_assign_courier(client_id)
        if courier:
            request_data["assigned_courier_id"] = courier["id"]
            request_data["status"] = "assigned"
            request_data["scheduled_pickup_date"] = get_scheduled_pickup_date(now).isoformat()
        else:
            request_data["status"] = "error_pending_assignment"
            request_data["fallback_reason"] = "no_courier_assigned"

    elif intent in ("accounting", "new_client"):
        request_data["status"] = "received"
        request_data["fallback_reason"] = ai_response.get("handoff_area")

    if pedido_id:
        request_data["pedido_id"] = pedido_id
    if columnas:
        request_data.update(columnas)

    result = _client.table("requests").insert(request_data).execute()
    if not result.data:
        return None

    request_id = result.data[0]["id"]
    if pedido_id:
        touch_pedido(pedido_id)
    order_number = result.data[0].get("order_number")  # generado por la BB (None si falta la migración)

    # Aviso al motorizado por Chatwoot (decision 2026-08-31; pedido de A3 en llamadas 1-4).
    # Va DESPUES del insert para llevar el numero de orden real. Nunca frena la orden.
    if avisar_motorizado and request_data.get("assigned_courier_id"):
        from app.courier_notify import notify_assignment
        notify_assignment(request_data["assigned_courier_id"],
                          order_number=order_number or "",
                          clinic=fields.get("clinic_name") or "",
                          address=request_data.get("pickup_address") or "",
                          fecha=request_data.get("scheduled_pickup_date") or "")
    event_payload = {
        "source":   source_channel,
        "chat_id":  chat_id,
        "intent":   intent,
        "priority": "normal",
        "payment_method": fields.get("payment_method"),
    }
    if intent == "route_scheduling":
        event_payload["service_order"] = _service_order_event_payload(fields, now)
    profile_payload = _profile_event_payload(fields)
    if profile_payload:
        event_payload["profile"] = profile_payload

    _client.table("request_events").insert({
        "request_id":     request_id,
        "event_type":     "created",
        "event_payload":  event_payload,
    }).execute()

    # Se devuelve el event_payload (con `profile` y `service_order`) para que la capa de
    # facturación (app/billing.py) arme las líneas sin reconstruir la lógica de catálogo.
    return {"request_id": request_id, "order_number": order_number, "event_payload": event_payload}


_REQUEST_UPDATABLE_COLUMNS = frozenset({
    "exam_type", "patient_name", "species", "patient_age", "owner_name", "pickup_address",
})


def update_request_order_fields(request_id: str, cambios: dict) -> None:
    """Corrección POST-CIERRE de una orden ya registrada (guiones M/M2, 2026-08-24).
    Actualiza solo columnas reales de `requests`; TODO cambio (columna o no, ej. el
    médico que vive en el event_payload) queda auditado con un evento `corrected`."""
    if not cambios:
        return
    columnas = {k: v for k, v in cambios.items() if k in _REQUEST_UPDATABLE_COLUMNS}
    if columnas:
        _client.table("requests").update(columnas).eq("id", request_id).execute()
    _client.table("request_events").insert({
        "request_id": request_id,
        "event_type": "corrected",
        "event_payload": {"changes": cambios},
    }).execute()


def update_request_analysis(request_id: str, campos: dict) -> dict | None:
    """Cambia los análisis de una orden registrada (decisión 029): lo que se factura (`profile` del
    evento `created`), el rótulo de la orden y el rastro en un evento `corrected`. Devuelve el
    `profile` nuevo, o None si la orden ya no se puede tocar."""
    from app.services import ordenes_db
    atada, evento = ordenes_db.ataduras(request_id), ordenes_db.evento_creacion(request_id)
    perfil = _profile_event_payload(campos)
    if not evento or not perfil or atada["muestras"] or atada["resultados"]:
        return None
    anterior = (evento.get("event_payload") or {}).get("profile")
    ordenes_db.guardar_perfil(request_id, evento, perfil, campos.get("exam_type") or perfil["base_profile"]["name"])
    _client.table("request_events").insert({
        "request_id": request_id, "event_type": "corrected",
        "event_payload": {"changes": {"profile": {"antes": anterior, "ahora": perfil}}},
    }).execute()
    return perfil


# ── Pedidos (decisión 011) ──────────────────────────────────────────────────────
# El PEDIDO agrupa las órdenes de una sesión de carga y es la unidad que se factura: una
# forma de pago y una factura para todas sus órdenes. Estas funciones son la capa de datos;
# el flujo conversacional las usa en una etapa posterior. Con `pedido_id` NULL una orden se
# comporta exactamente como antes, así que nada de esto altera el comportamiento actual.

def create_pedido(client_id: str | None, chat_id: str, entry_channel: str = "telegram") -> dict | None:
    """Abre un pedido. Devuelve {id, pedido_number} o None si la inserción falla."""
    result = _client.table("pedidos").insert({
        "client_id":        client_id,
        "external_chat_id": chat_id,
        "entry_channel":    entry_channel,
        "status":           "abierto",
    }).execute()
    if not result.data:
        return None
    row = result.data[0]
    return {"id": row["id"], "pedido_number": row.get("pedido_number")}


def get_open_pedido(chat_id: str) -> dict | None:
    """Pedido abierto de un chat, si lo hay. Un chat tiene a lo sumo uno."""
    if not chat_id:
        return None
    result = (
        _client.table("pedidos")
        .select("*")
        .eq("external_chat_id", chat_id)
        .eq("status", "abierto")
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )
    return result.data[0] if result.data else None


def touch_pedido(pedido_id: str) -> None:
    """Marca actividad en el pedido. Es la base del cierre por inactividad: sin esto, un
    pedido con órdenes agregadas parecería abandonado desde su creación."""
    if not pedido_id:
        return
    _client.table("pedidos").update(
        {"updated_at": datetime.now(timezone.utc).isoformat()}
    ).eq("id", pedido_id).execute()


def close_pedido(pedido_id: str, payment_method: str | None = None) -> dict | None:
    """Cierra el pedido: ya no admite más órdenes. La factura se emite aparte, y recién
    cuando se emite el estado pasa a 'facturado' (ver mark_pedido_invoiced)."""
    if not pedido_id:
        return None
    now = datetime.now(timezone.utc).isoformat()
    payload = {"status": "cerrado", "closed_at": now, "updated_at": now}
    if payment_method:
        payload["payment_method"] = payment_method
    result = _client.table("pedidos").update(payload).eq("id", pedido_id).execute()
    return result.data[0] if result.data else None


def mark_pedido_invoiced(pedido_id: str, alegra_invoice_id: str | None) -> None:
    """Deja el id de la factura en el pedido. Separado de close_pedido a propósito: un
    pedido puede quedar cerrado y sin facturar si Alegra falla, y eso tiene que verse."""
    if not pedido_id:
        return
    _client.table("pedidos").update({
        "status":            "facturado",
        "alegra_invoice_id": alegra_invoice_id,
        "updated_at":        datetime.now(timezone.utc).isoformat(),
    }).eq("id", pedido_id).execute()


def list_pedidos_for_dashboard(limit: int = 60) -> list[dict]:
    """Pedidos con el nombre del cliente y sus órdenes, para la plataforma.

    Hasta ahora el pedido solo existía dentro del agente: el dashboard no lo conocía. Eso
    dejaba sin respaldo humano al barrido automático — un pedido abandonado sin tráfico
    posterior quedaba abierto e invisible. Los `abierto` van primero porque son los que
    alguien tiene que mirar."""
    try:
        pedidos = (
            _client.table("pedidos")
            .select("*, clients(clinic_name)")
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
        ).data or []
    except Exception:
        return []
    if not pedidos:
        return []

    ids = [p["id"] for p in pedidos]
    try:
        ordenes = (
            _client.table("requests")
            .select("id, pedido_id, order_number, patient_name, species, exam_type, status")
            .in_("pedido_id", ids)
            .order("requested_at")
            .execute()
        ).data or []
    except Exception:
        ordenes = []

    por_pedido: dict[str, list[dict]] = {}
    for orden in ordenes:
        por_pedido.setdefault(orden.get("pedido_id"), []).append(orden)

    for pedido in pedidos:
        cliente = pedido.get("clients") if isinstance(pedido.get("clients"), dict) else {}
        pedido["client_name"] = cliente.get("clinic_name") or "Cliente"
        pedido["orders"] = por_pedido.get(pedido["id"], [])
        pedido["orders_count"] = len(pedido["orders"])
    pedidos.sort(key=lambda p: (p.get("status") != "abierto", p.get("created_at") or ""), reverse=False)
    return pedidos


def get_pedido_profiles(pedido_id: str, con_request_id: bool = False) -> list:
    """Los `profile` de cada orden del pedido, reconstruidos desde `request_events`.

    El agente los lleva en la sesión (`_pedido_profiles`) mientras la conversación está viva,
    pero el dashboard no tiene ese estado: para facturar un pedido a mano hay que releerlos
    del evento `created`, donde quedaron ya resueltos contra el catálogo.

    Con `con_request_id=True` devuelve `(request_id, profile)` para poder poner el paciente
    de CADA orden en su línea de la factura."""
    ordenes = list_pedido_requests(pedido_id)
    if not ordenes:
        return []
    try:
        eventos = (
            _client.table("request_events")
            .select("request_id, event_type, event_payload")
            .in_("request_id", [o["id"] for o in ordenes])
            .eq("event_type", "created")
            .execute()
        ).data or []
    except Exception:
        return []
    perfiles = []
    for evento in eventos:
        perfil = (evento.get("event_payload") or {}).get("profile")
        if perfil:
            perfiles.append((evento.get("request_id"), perfil) if con_request_id else perfil)
    return perfiles


def get_pedido(pedido_id: str) -> dict | None:
    if not pedido_id:
        return None
    try:
        result = _client.table("pedidos").select("*").eq("id", pedido_id).limit(1).execute()
        return (result.data or [None])[0]
    except Exception:
        return None


def list_stale_pedidos(horas: int = 1, limit: int = 20) -> list[dict]:
    """Pedidos ABIERTOS sin actividad hace más de `horas`.

    El cliente que carga órdenes y se va sin cerrar deja el pedido abierto y sin facturar.
    Decisión del usuario (2026-08-12): pasada una hora se cierra y se factura como si hubiera
    terminado, y se avisa a operaciones. `touch_pedido` mantiene `updated_at` al día, así que
    un pedido con órdenes agregadas no se considera abandonado desde que nació."""
    corte = (datetime.now(timezone.utc) - timedelta(hours=horas)).isoformat()
    try:
        result = (
            _client.table("pedidos")
            .select("*")
            .eq("status", "abierto")
            .lt("updated_at", corte)
            .order("updated_at")
            .limit(limit)
            .execute()
        )
        return result.data or []
    except Exception:
        return []


def list_pedido_requests(pedido_id: str) -> list[dict]:
    """Órdenes del pedido, en orden de carga. Es lo que se factura junto."""
    if not pedido_id:
        return []
    result = (
        _client.table("requests")
        .select("*")
        .eq("pedido_id", pedido_id)
        .order("requested_at")
        .execute()
    )
    return result.data or []


def get_last_order_for_client(client_id: str) -> dict | None:
    """Última solicitud del cliente, para devolver su número de orden por chat."""
    if not client_id:
        return None
    result = (
        _client.table("requests")
        .select("*")
        .eq("client_id", client_id)
        .order("requested_at", desc=True)
        .limit(1)
        .execute()
    )
    return result.data[0] if result.data else None


def search_clients_for_dashboard(term: str, limit: int = 12) -> list[dict]:
    """Busca clientes por nombre o NIT para el autocompletar de la ficha del dashboard.

    Una sola consulta con `or_`: el usuario escribe «alpes» o «900482» y la ficha aparece.
    Los activos primero, porque son los que se usan a diario.
    """
    from app.client_filters import normalizar

    termino = normalizar(term)
    if len(termino) < 2:
        return []
    # Misma regla que la tabla de Clientes: TODAS las palabras, en cualquier orden, sin
    # tildes, sobre la lista COMPLETA. Antes se consultaba solo la palabra más larga, se
    # cortaba en 60 por orden alfabético y recién después se afinaba: «Veterinaria Soacha»
    # no aparecía ni escrito exacto (205 de 861 clientes), y «canon» no encontraba «Cañon»
    # (ERR-189). Son ~900 filas de 4 columnas: una consulta, sin estado que invalidar.
    # Un NIT escrito con puntos o guion («1.002.646.570») se compara solo con sus dígitos.
    palabras = [re.sub(r"[^0-9]", "", p) if re.fullmatch(r"[0-9.\-]+", p) else p for p in termino.split()]
    filas = _paginado(lambda: _client.table("clients")
                      .select("id, clinic_name, tax_id, zone, is_active").order("id"), 5000)

    def texto(fila: dict) -> str:
        nit = str(fila.get("tax_id") or "")
        return normalizar(f"{fila.get('clinic_name') or ''} {nit} {re.sub(r'[^0-9]', '', nit)}")

    hits = [f for f in filas if all(p in texto(f) for p in palabras)]

    def palabras_enteras(fila: dict) -> bool:
        # «cotas» está DENTRO de cada «Mascotas»: primero quien la tiene como palabra entera.
        return set(palabras) <= set(re.split(r"[^a-z0-9]+", texto(fila)))

    # Activos primero; dentro de cada grupo, el nombre idéntico, el que tiene las palabras
    # enteras y el que empieza igual, así el buscado nunca queda afuera de las sugerencias.
    hits.sort(key=lambda f: (not f.get("is_active"), normalizar(f.get("clinic_name")) != termino,
                             not palabras_enteras(f),
                             not normalizar(f.get("clinic_name")).startswith(termino),
                             normalizar(f.get("clinic_name"))))
    return hits[:limit]
