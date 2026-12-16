import hmac
import logging
import secrets
import time
from flask import Flask, request, jsonify, abort, session
from werkzeug.middleware.proxy_fix import ProxyFix
from app.config import (
    TELEGRAM_WEBHOOK_SECRET, CHATWOOT_WEBHOOK_SECRET, FLASK_SECRET_KEY, APP_ENV,
    MESSAGE_DEBOUNCE_SECONDS, MESSAGE_DEBOUNCE_MAX_WAIT, PLATFORM_API_TOKEN, ASESOR_ESPERA_MINUTOS,
)
from app.agent import lectura_del_turno, process_turn, retomar_tras_demora
from app.alerts import notify_error
from app.results_delivery import deliver_pending
from app.health import check_all, check_liveness
from app.services import telegram, chatwoot
from app.services.db import get_or_create_session
from app.services import system_db
from app.services.debounce import MessageDebouncer
import app.pricing  # registra el provider de tramos de descuento en rules
from app.platform_api import platform_api
from app.dashboard import dashboard
from app.dashboard_results import dashboard_results
from app.dashboard_client import dashboard_client
from app.dashboard_anarvet import dashboard_anarvet
from app.dashboard_agenda import dashboard_agenda
from app.dashboard_import import dashboard_import
from app.dashboard_users import dashboard_users
from app.dashboard_privacidad import dashboard_privacidad
from app.dashboard_maestros import dashboard_maestros
from app.dashboard_ordenes import dashboard_ordenes
from app.dashboard_cobro import dashboard_cobro
from app.dashboard_sistema import dashboard_sistema
from app.espera import espera_corta
from app import access, asesor, estados, motorizado_chat, privacidad
from app.pagos import pagos_bp
from app.portal import portal_bp
from app.text import money, short_datetime

# Gunicorn solo captura lo que sale por stdout/stderr: sin un handler raíz, los
# `app.logger.info` del webhook no aparecían en los logs de Render.
if not logging.getLogger().handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = Flask(__name__)
app.secret_key = FLASK_SECRET_KEY
# Render atiende detrás de un proxy: sin esto la IP de quien entra (límite de intentos
# de ingreso) sería la del proxy. Se confía en un solo salto, el de Render.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
# La cookie de sesión no viaja en pedidos armados por otro sitio (CSRF) y, fuera de
# desarrollo, solo por HTTPS (auditoría 2026-10-19).
app.config.update(SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_HTTPONLY=True,
                  SESSION_COOKIE_SECURE=APP_ENV != "development",
                  # Tope por pedido (413 si se pasa). Sin él, 8 subidas gigantes SIN sesión
                  # ocupaban los 8 hilos y llenaban el disco (ERR-187). 64 MB alcanza para
                  # la carga de varios PDF de resultados juntos (10 MB cada uno como máximo).
                  MAX_CONTENT_LENGTH=64 * 1024 * 1024,
                  # El plan de una carga masiva vuelve en un campo del formulario: con los 888
                  # clientes pasa los 500 KB que Flask permite por defecto y confirmar daba 413.
                  MAX_FORM_MEMORY_SIZE=4 * 1024 * 1024)
# Formato de dinero colombiano en las plantillas ({{ total | money }} -> $18.000).
# `app.text.money` es una utilidad de formato pura, no lógica de negocio.
app.jinja_env.filters["money"] = money
app.jinja_env.filters["fecha_corta"] = short_datetime
# Etapa de una orden con su nombre, y la que se ve para un valor guardado (decisión 024).
app.jinja_env.filters["etapa"] = estados.etiqueta
app.jinja_env.filters["etapa_visible"] = estados.visible
app.jinja_env.filters["etapa_plural"] = estados.en_plural
app.register_blueprint(platform_api)
app.register_blueprint(dashboard)
app.register_blueprint(dashboard_results)
app.register_blueprint(dashboard_client)
app.register_blueprint(dashboard_anarvet)
app.register_blueprint(dashboard_agenda)
app.register_blueprint(dashboard_import)
app.register_blueprint(dashboard_users)
app.register_blueprint(dashboard_privacidad)
app.register_blueprint(dashboard_maestros)
app.register_blueprint(dashboard_ordenes)
app.register_blueprint(dashboard_cobro)
app.register_blueprint(dashboard_sistema)
app.register_blueprint(pagos_bp)
access.registrar(app)
app.register_blueprint(portal_bp)


@app.errorhandler(Exception)
def _avisar_error_no_manejado(exc):
    """Cualquier error no manejado de la web (dashboard, portal, API) avisa y sigue
    su curso normal: Flask devuelve el 500 como siempre, pero no pasa inadvertido.
    Las respuestas HTTP normales (404, 403, redirects) NO son errores: se dejan pasar."""
    from werkzeug.exceptions import HTTPException

    if isinstance(exc, HTTPException):
        return exc
    notify_error("web", exc, f"{request.method} {request.path}")
    raise exc


@app.before_request
def _csrf_protect():
    if app.config.get("TESTING"):
        return
    if request.method != "POST":
        return
    if request.path.startswith(("/webhooks/", "/chatwoot/")):
        return
    if not request.form:
        return
    token = request.form.get("csrf_token", "")
    if not token or token != session.get("csrf_token"):
        abort(400, "Token CSRF invalido")


@app.context_processor
def _inject_csrf():
    def csrf_token():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(32)
        return session["csrf_token"]
    return {"csrf_token": csrf_token}


@app.after_request
def _security_headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if APP_ENV == "development" and request.path.startswith("/static/"):
        resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return resp

def _como_dict(valor) -> dict:
    """Los webhooks llegan de afuera: lo que no sea un objeto JSON se trata como vacío."""
    return valor if isinstance(valor, dict) else {}


def _secreto_ok(recibido: str, esperado: str) -> bool:
    """Comparación en tiempo constante. Un secreto sin configurar no deja pasar a nadie."""
    return bool(esperado) and hmac.compare_digest(recibido.encode(), esperado.encode())


# Pausa tras el mensaje de progreso para que se sienta humano (segundos)
PROGRESS_PAUSE_SECONDS = 1.5

# Buffer de ráfagas (ERR-065): espera a que el cliente termine de escribir y procesa
# todos sus mensajes juntos. Con MESSAGE_DEBOUNCE_SECONDS=0 queda apagado (tests).
_debouncer = MessageDebouncer(MESSAGE_DEBOUNCE_SECONDS, MESSAGE_DEBOUNCE_MAX_WAIT)


def _make_progress_callback(channel, chat_id: str):
    """Devuelve un callback que envía un mensaje de progreso ('déjame revisar…'),
    activa el indicador de 'escribiendo…' y espera una pausa corta. Cualquier
    error de red se ignora para no interrumpir el turno."""
    def on_progress(message: str) -> None:
        try:
            channel.send_message(chat_id, message)
            channel.send_typing(chat_id)
            time.sleep(PROGRESS_PAUSE_SECONDS)
        except Exception as e:
            app.logger.warning("Fallo enviando mensaje de progreso a %s: %s", chat_id, e)
    return on_progress


@app.route("/webhooks/telegram", methods=["POST"])
def telegram_webhook():
    token = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not _secreto_ok(token, TELEGRAM_WEBHOOK_SECRET):
        abort(403)

    data = _como_dict(request.get_json(force=True, silent=True))
    message = _como_dict(data.get("message") or data.get("edited_message"))
    chat = _como_dict(message.get("chat"))

    # Un payload raro (lista, sin chat, texto que no es texto) se descarta con 200: un 500
    # hace que Telegram reintente el mismo update sin fin y dispara un aviso por cada uno.
    if not isinstance(message.get("text"), str) or chat.get("id") is None:
        return jsonify({"ok": True})

    chat_id = str(chat["id"])
    user_text = message["text"]

    _debouncer.submit(f"telegram:{chat_id}", user_text,
                      lambda combined: _process_telegram(chat_id, combined), espera_corta(chat_id, user_text))
    return jsonify({"ok": True})


def _registrar_turno(canal: str, chat_id: str, inicio: float, ok: bool, respondido: bool) -> None:
    # Métrica del panel de sistema: cuántos turnos, cuánto tardan, cuántos fallan.
    system_db.registrar("turn", "bot", "info" if ok else "error", "turno", details={
        "channel": canal, "ms": int((time.monotonic() - inicio) * 1000), "ok": ok, "respondido": respondido,
        **lectura_del_turno(),
    }, chat_id=chat_id)


def _process_telegram(chat_id: str, user_text: str) -> None:
    inicio = time.monotonic()
    try:
        reply = process_turn(chat_id, user_text, on_progress=_make_progress_callback(telegram, chat_id), channel="telegram")
    except Exception as e:
        app.logger.error("Error processing turn for %s: %s", chat_id, e, exc_info=True)
        # El cliente se quedó sin respuesta: es el fallo que hay que ver enseguida.
        notify_error("turno de Telegram", e, f"chat {chat_id}")
        _registrar_turno("telegram", chat_id, inicio, ok=False, respondido=False)
        return
    _registrar_turno("telegram", chat_id, inicio, ok=True, respondido=bool(reply))

    # reply None: sesión bloqueada (cliente final). No se responde.
    if not reply:
        return

    try:
        telegram.send_message(chat_id, reply)
    except Exception as e:
        app.logger.error("Error sending message to %s: %s", chat_id, e)
        notify_error("envío a Telegram", e, f"chat {chat_id}")

    # Resultados pedidos por chat: el PDF va después del texto (paso 3.4a).
    try:
        deliver_pending(chat_id, channel="telegram")
    except Exception as e:
        app.logger.error("Error entregando resultados a %s: %s", chat_id, e)
        notify_error("entrega de resultados por Telegram", e, f"chat {chat_id}")


@app.route("/chatwoot/webhook", methods=["POST"])
def chatwoot_webhook():
    # Chatwoot no firma los webhooks de agent bot: el secreto viaja en la URL
    # (?token=...) y se configura en el webhook del bot. Tapón #3 de WhatsApp.
    # Sin secreto configurado NO pasa nadie, igual que Telegram: antes quedaba abierto y
    # cualquiera podía inventar mensajes, crear órdenes y gastar tokens (ERR-187).
    if not _secreto_ok(request.args.get("token", ""), CHATWOOT_WEBHOOK_SECRET):
        abort(403)
    data = _como_dict(request.get_json(force=True, silent=True))

    if data.get("event") != "message_created":
        return jsonify({"ok": True})
    if data.get("message_type") != "incoming":
        return jsonify({"ok": True})
    if data.get("private") is True:
        return jsonify({"ok": True})

    content = str(data.get("content") or "").strip()
    conversacion = _como_dict(data.get("conversation"))
    conversation_id = str(conversacion.get("id") or "")
    if not content or not conversation_id:
        return jsonify({"ok": True})

    # El transporte siempre es Chatwoot; el canal de ORIGEN distingue WhatsApp del chat
    # web para que requests.entry_channel no mienta (migración 031). El payload trae el
    # tipo del inbox en conversation.channel (p. ej. "Channel::Whatsapp").
    canal_inbox = str(conversacion.get("channel") or "").lower()
    canal = "whatsapp" if "whatsapp" in canal_inbox else "chatwoot"
    # El número del remitente identifica a quién autorizó el tratamiento de datos.
    telefono = str(_como_dict(data.get("sender")).get("phone_number")
                   or _como_dict(_como_dict(conversacion.get("meta")).get("sender")).get("phone_number") or "")

    # ¿La está atendiendo una persona de A3? Sale del mismo aviso de Chatwoot (app/asesor.py).
    con_asesor = asesor.atendiendo(conversacion)
    demorado = asesor.demorado(conversacion)  # A3, 25/11: si el asesor tarda, el bot retoma

    app.logger.info("chatwoot_webhook: conv=%s canal=%s asesor=%s content=%r",
                    conversation_id, canal, con_asesor, content[:80])
    _debouncer.submit(f"chatwoot:{conversation_id}", content,
                      lambda combined: _process_chatwoot(conversation_id, combined, canal, telefono, con_asesor,
                                                         demorado), espera_corta(conversation_id, content))
    return jsonify({"ok": True})


def _process_chatwoot(conversation_id: str, content: str, canal: str = "chatwoot", telefono: str = "",
                      con_asesor: bool = False, demorado: bool = False) -> None:
    inicio = time.monotonic()
    # Un motorizado (su celular está en la tarjeta) no es cliente: ve y marca sus recogidas,
    # sin autorización de datos ni agente (pedido del usuario, 10/11).
    if motorizado_chat.atender(conversation_id, content, canal, telefono):
        _registrar_turno(canal, conversation_id, inicio, ok=True, respondido=True)
        return
    # Mientras un asesor atiende la conversación el bot no habla: ni autorización de datos ni
    # agente (prueba de A3 del 12/11: el bot contestó encima de la asesora).
    if con_asesor:
        app.logger.info("chatwoot_webhook: conv=%s la atiende un asesor; el bot no responde", conversation_id)
        return
    # Antes de cualquier otra cosa, la autorización de datos (solo WhatsApp).
    if privacidad.atender(conversation_id, content, canal, telefono):
        _registrar_turno(canal, conversation_id, inicio, ok=True, respondido=True)
        return
    # Informe de A3 del 25/11: el cliente lleva más de ASESOR_ESPERA_MINUTOS esperando a un
    # asesor asignado que no contesta → el bot retoma con disculpas y el menú, y le devuelve
    # la conversación al bot en Chatwoot (sin eso, el siguiente mensaje volvería a esperar).
    if demorado:
        try:
            reply = retomar_tras_demora(conversation_id, content, canal)
            chatwoot.send_message(conversation_id, reply)
            chatwoot.liberar_asesor(conversation_id, f"El cliente esperó más de {ASESOR_ESPERA_MINUTOS:g} min "
                                                     "sin respuesta de un asesor: el bot retomó la conversación. "
                                                     "Si quieres seguir atendiéndolo, vuelve a asignártela.")
            _registrar_turno(canal, conversation_id, inicio, ok=True, respondido=True)
        except Exception as e:  # noqa: BLE001
            app.logger.error("Error retomando tras demora %s: %s", conversation_id, e, exc_info=True)
            notify_error("retomar tras demora del asesor", e, f"conversación {conversation_id}")
            _registrar_turno(canal, conversation_id, inicio, ok=False, respondido=False)
        return
    try:
        reply = process_turn(conversation_id, content, on_progress=_make_progress_callback(chatwoot, conversation_id), channel=canal,
                             telefono=telefono)
    except Exception as e:
        app.logger.error("Error en process_turn chatwoot %s: %s", conversation_id, e, exc_info=True)
        notify_error(f"turno de {canal}", e, f"conversación {conversation_id}")
        _registrar_turno(canal, conversation_id, inicio, ok=False, respondido=False)
        return
    _registrar_turno(canal, conversation_id, inicio, ok=True, respondido=bool(reply))

    app.logger.info("chatwoot_webhook: conv=%s reply=%r", conversation_id, (reply or "")[:120])

    # reply None: sesión bloqueada (cliente final). No se responde.
    if not reply:
        return

    try:
        chatwoot.send_message(conversation_id, reply)
        app.logger.info("chatwoot_webhook: mensaje enviado OK conv=%s", conversation_id)
        session = get_or_create_session(conversation_id, channel=canal)
        if session.get("requires_handoff") and session.get("handoff_area"):
            chatwoot.assign_team(conversation_id, session["handoff_area"])
    except Exception as e:
        app.logger.error("Error enviando a chatwoot %s: %s", conversation_id, e, exc_info=True)
        notify_error(f"envío a {canal}", e, f"conversación {conversation_id}")

    # Resultados pedidos por chat: el PDF va después del texto (paso 3.4a). Se pasa el
    # canal DETECTADO (whatsapp|chatwoot) para no pisar el de la sesión; el transporte
    # es Chatwoot en ambos casos.
    try:
        deliver_pending(conversation_id, channel=canal)
    except Exception as e:
        app.logger.error("Error entregando resultados a chatwoot %s: %s", conversation_id, e)
        notify_error(f"entrega de resultados por {canal}", e, f"conversación {conversation_id}")


@app.route("/setup-webhook", methods=["POST"])
def setup_webhook():
    # Reconfigura el webhook de Telegram: exige el MISMO secreto del webhook como
    # autorización — antes cualquiera podía re-apuntar el bot (hueco de la auditoría).
    if not _secreto_ok(request.headers.get("X-Telegram-Bot-Api-Secret-Token", ""), TELEGRAM_WEBHOOK_SECRET):
        abort(403)
    from app.config import TELEGRAM_WEBHOOK_URL
    result = telegram.set_webhook(TELEGRAM_WEBHOOK_URL, TELEGRAM_WEBHOOK_SECRET)
    return jsonify(result)


@app.route("/health", methods=["GET"])
def health():
    """El que mira Render cada pocos segundos: liviano a propósito (ERR-182).
    Solo Supabase — 503 si no responde, que es cuando reiniciar SÍ sirve."""
    payload, status_code = check_liveness()
    return jsonify(payload), status_code


@app.route("/health/detalle", methods=["GET"])
def health_detalle():
    """Salud completa de TODAS las dependencias (Alegra, Anarvet, PDF incluidos).
    Tarda ~3 s: es para mirar a mano o desde un monitor externo, nunca para el
    health check de la plataforma. Abre conexiones a Alegra y Anarvet y muestra sus
    errores: lo ve quien tenga sesión en la plataforma o mande X-Platform-Token."""
    token = request.headers.get("X-Platform-Token", "")
    if not session.get("dashboard_authenticated") and not _secreto_ok(token, PLATFORM_API_TOKEN):
        return jsonify({"error": "unauthorized"}), 401
    payload, status_code = check_all()
    return jsonify(payload), status_code


if __name__ == "__main__":
    app.run(debug=(APP_ENV == "development"), port=5000)
