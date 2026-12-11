"""Avisos al cliente en cada etapa que le importa (decisión 018, 2026-12-11).

A3: «no consta aviso al cambiar el estado de la solicitud». Ahora el cliente se entera cuando
se recoge su muestra y cuando su resultado está publicado: siempre en el portal y, si tiene un
chat confiable con A3, también por ahí. Por WhatsApp, fuera de las 24 horas desde su último
mensaje, solo se puede con una plantilla aprobada por Meta (`muestra_recogida`,
`resultado_disponible`); sin ella el aviso por chat no sale, el del portal sí. Nunca lanza.
"""
import logging

from app.services import chatwoot, chatwoot_plantillas, portal_db, telegram

log = logging.getLogger(__name__)


def por_chat(client_id: str | None, texto: str, plantilla: str, valores: list[str]) -> bool:
    """Le escribe a la veterinaria por su chat confiable. Devuelve si salió."""
    if not client_id:
        return False
    try:
        vinculo = portal_db.chat_for_client(client_id)
        if not vinculo:
            return False
        chat_id, canal = vinculo
        if canal == "telegram":
            telegram.send_message(chat_id, texto)
            return True
        if chatwoot_plantillas.puede_responder(chat_id):
            chatwoot.send_message(chat_id, texto)
            return True
        aprobada = chatwoot_plantillas.plantilla_aprobada(plantilla)
        if not aprobada:
            log.info("avisos: %s sin ventana de 24 h ni plantilla %s; solo el portal", client_id, plantilla)
            return False
        chatwoot_plantillas.enviar(chat_id, texto, plantilla, aprobada["idioma"], valores)
        return True
    except Exception:  # noqa: BLE001 — el aviso nunca frena la etapa
        log.warning("avisos: no se pudo avisar por chat al cliente %s", client_id, exc_info=True)
        return False


def muestra_recogida(orden: dict) -> None:
    """«Recogimos la muestra de Kira (orden A3-2026-050)», en el portal y por chat."""
    client_id = orden.get("client_id")
    paciente = orden.get("patient_name") or "tu paciente"
    numero = orden.get("order_number") or "sin número"
    try:
        portal_db.insert_notification(client_id, "sample_picked_up", f"Muestra recogida: {paciente}",
                                      f"Orden {numero}. Te avisamos cuando el resultado esté listo.",
                                      request_id=orden.get("id"))
    except Exception:  # noqa: BLE001
        log.warning("avisos: no se pudo dejar el aviso de recogida de %s en el portal", numero, exc_info=True)
    por_chat(client_id, f"A3 Laboratorio: recogimos la muestra de {paciente} (orden {numero}). "
                        "Te avisamos por acá cuando esté el resultado.", "muestra_recogida", [paciente, numero])
