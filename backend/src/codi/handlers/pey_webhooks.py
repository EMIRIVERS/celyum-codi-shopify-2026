"""POST /webhooks/pey/{hookId}: webhooks de pey de UNA tienda.

Cada tienda registra en portal.pey.mx su propia URL (con su hookId) y pega aquí el secreto
whsec_. Se verifica la firma Standard Webhooks sobre el cuerpo crudo y se deduplica por
webhook-id; el pago se casa por QR/push/link, monto y numRef antes de marcar el pedido.
"""

from __future__ import annotations

import logging

from .. import aws, charges, store, web
from ..pey_webhook import PeyWebhookError, parse_payment_events, verify_pey_webhook
from ..shopify_admin import ShopifyApiError, ShopNotAuthorized

log = logging.getLogger()
log.setLevel(logging.INFO)


def handler(event, context):
    hook_id = web.path_param(event, "hookId") or ""
    shop = store.get_hook_shop(hook_id) if hook_id else None
    if not shop:
        return web.respond(404, {"error": "Webhook desconocido"})
    profile = store.get_shop(shop) or {}
    secret_enc = profile.get("pey_webhook_secret_enc")
    if not profile.get("installed") or not secret_enc:
        return web.respond(401, {"error": "La tienda no tiene configurado el secreto del webhook"})

    raw = web.raw_body(event)
    hdrs = web.headers(event)
    try:
        payload = verify_pey_webhook(raw, hdrs, aws.decrypt(secret_enc, shop))
    except PeyWebhookError as exc:
        log.warning("Firma de pey inválida para %s: %s", shop, exc)
        return web.respond(401, {"error": "Firma inválida"})

    webhook_id = hdrs.get("webhook-id")
    dedupe_key = f"{shop}#{webhook_id}"
    if store.event_seen("pey", dedupe_key):
        return web.respond(200, {"ok": True, "duplicado": True})

    results = []
    for ev in parse_payment_events(payload):
        try:
            results.append(charges.apply_payment(shop, ev))
        except ShopNotAuthorized:
            # El pago ya quedó registrado (PAGO_RECIBIDO); el reconciliador lo termina
            # cuando el comercio vuelva a abrir la app.
            results.append("PAGO_RECIBIDO")
        except ShopifyApiError as exc:
            log.warning("Shopify falló al marcar pagado, pey reintentará: %s", exc)
            return web.respond(500, {"error": "Reintentar"})

    store.mark_event("pey", dedupe_key)
    log.info("Webhook pey %s %s: %s", shop, payload.get("type"), results)
    return web.respond(200, {"ok": True, "resultados": results})
