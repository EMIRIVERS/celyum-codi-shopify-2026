"""POST /webhooks/shopify: webhooks de Shopify (pedidos, desinstalación y privacidad).

Se verifica el HMAC sobre el cuerpo crudo (401 si no cuadra). La creación del cobro se
manda a SQS para responder a Shopify en menos de 5 segundos.
"""

from __future__ import annotations

import dataclasses
import json
import logging

from .. import aws, charges, privacy, store, web
from ..config import get_settings
from ..shopify_auth import normalize_shop, verify_webhook_hmac

log = logging.getLogger()
log.setLevel(logging.INFO)


def handler(event, context):
    raw = web.raw_body(event)
    hdrs = web.headers(event)
    if not verify_webhook_hmac(raw, hdrs.get("x-shopify-hmac-sha256"), aws.app_credentials().client_secret):
        return web.respond(401, {"error": "HMAC inválido"})

    topic = (hdrs.get("x-shopify-topic") or "").lower()
    shop = normalize_shop(hdrs.get("x-shopify-shop-domain"))
    if not shop:
        return web.respond(400, {"error": "Tienda inválida"})
    event_id = hdrs.get("x-shopify-event-id") or hdrs.get("x-shopify-webhook-id")
    if event_id and store.event_seen("shopify", event_id):
        return web.respond(200, {"ok": True, "duplicado": True})

    try:
        payload = json.loads(raw or b"{}")
    except ValueError:
        return web.respond(400, {"error": "JSON inválido"})

    handle_topic(topic, shop, payload)

    if event_id:
        store.mark_event("shopify", event_id)
    return web.respond(200, {"ok": True})


def handle_topic(topic: str, shop: str, payload: dict) -> None:
    if topic == "orders/create":
        order = charges.order_from_webhook(payload, shop)
        profile = store.get_shop(shop) or {}
        if not profile.get("installed"):
            return
        if not charges.is_codi_order(order, profile.get("gateway_name") or charges.DEFAULT_GATEWAY):
            return
        message = {"shop": shop, "order": dataclasses.asdict(order)}
        aws.client("sqs").send_message(
            QueueUrl=get_settings().charge_queue_url,
            MessageBody=json.dumps(message),
        )
    elif topic == "orders/paid":
        charges.on_order_paid_elsewhere(shop, str(payload.get("id")))
    elif topic == "orders/cancelled":
        charges.on_order_cancelled(shop, str(payload.get("id")))
    elif topic == "app/uninstalled":
        privacy.uninstall(shop)
    elif topic == "shop/redact":
        privacy.redact_shop(shop)
    elif topic == "customers/redact":
        privacy.redact_customer(shop, payload.get("orders_to_redact") or [])
    elif topic == "customers/data_request":
        privacy.customer_data_report(shop, payload.get("orders_requested") or [])
    else:
        log.info("Tema sin manejo: %s", topic)
