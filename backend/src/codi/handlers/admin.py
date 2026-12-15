"""Panel embebido en el admin de Shopify (App Bridge + componentes web de Polaris).

  GET  /app                          HTML del panel
  GET  /api/admin/estado             configuración de la tienda (y token exchange si hace falta)
  POST /api/admin/config             guarda API key, secreto del webhook, método y vigencia
  GET  /api/admin/cobros             últimos cobros
  POST /api/admin/cobros/consultar   consulta a pey un cobro pendiente

App Bridge agrega Authorization: Bearer <ID token> a cada fetch del panel.
"""

from __future__ import annotations

import logging
import re
import secrets

from .. import aws, charges, store, web
from ..admin_page import render_admin_page
from ..pey import PeyClient, PeyError
from ..shopify_admin import ShopifyApiError, ShopNotAuthorized, has_usable_token, save_offline_token
from ..shopify_auth import (
    SessionTokenError,
    TokenExchangeError,
    exchange_id_token,
    normalize_shop,
    verify_session_token,
)

log = logging.getLogger()
log.setLevel(logging.INFO)

_WHSEC_RE = re.compile(r"^whsec_[A-Za-z0-9+/=]{16,}$")
_ORDER_ID_RE = re.compile(r"^\d{1,20}$")
_CURSOR_RE = re.compile(r"^CHARGE#\d{1,20}$")

# Límites de tasa por tienda y minuto (CIB-B06): cada uno gasta una llamada a pey.
CONFIG_LIMIT = 10
CONSULTA_LIMIT = 20
PAGE_SIZE = 25
SUMMARY_SIZE = 100  # cobros más recientes que entran en las cifras de arriba


def _base_url(event) -> str:
    domain = (event.get("requestContext") or {}).get("domainName") or ""
    return f"https://{domain}" if domain else ""


def _ensure_installed(shop: str, id_token: str) -> dict:
    profile = store.get_shop(shop)
    if not has_usable_token(profile):
        creds = aws.app_credentials()
        token = exchange_id_token(shop, id_token, creds.client_id, creds.client_secret)
        save_offline_token(shop, token)
        profile = store.get_shop(shop)
    if not profile.get("hook_id"):
        hook_id = secrets.token_urlsafe(18)
        store.put_hook(hook_id, shop)
        store.put_shop_fields(shop, {"hook_id": hook_id})
        profile = store.get_shop(shop)
    return profile


def _status(profile: dict, base_url: str) -> dict:
    return {
        "tienda": profile["shop"],
        "peyConectado": bool(profile.get("pey_api_key_enc")),
        "webhookConectado": bool(profile.get("pey_webhook_secret_enc")),
        "urlWebhook": f"{base_url}/webhooks/pey/{profile['hook_id']}",
        "metodoPago": profile.get("gateway_name") or charges.DEFAULT_GATEWAY,
        "vigenciaMinutos": int(profile.get("qr_minutes") or charges.DEFAULT_QR_MINUTES),
    }


def _save_config(shop: str, body: dict) -> dict:
    fields: dict = {}
    api_key = (body.get("apiKey") or "").strip()
    if api_key:
        try:
            # Llamada de solo lectura para comprobar que la llave sirve. No mueve dinero.
            PeyClient(api_key).check_api_key()
        except PeyError as exc:
            if exc.status in (400, 401, 403):
                raise charges.ChargeError("pey no reconoció esa API key", 400)
            raise charges.ChargeError("No pudimos comprobar la API key con pey; intenta de nuevo", 503)
        fields["pey_api_key_enc"] = aws.encrypt(api_key, shop)
    secret = (body.get("webhookSecret") or "").strip()
    if secret:
        if not _WHSEC_RE.match(secret):
            raise charges.ChargeError("El secreto del webhook empieza con whsec_", 400)
        fields["pey_webhook_secret_enc"] = aws.encrypt(secret, shop)
    gateway = (body.get("metodoPago") or "").strip()
    if gateway:
        fields["gateway_name"] = gateway[:60]
    if body.get("vigenciaMinutos") not in (None, ""):
        try:
            minutes = int(body["vigenciaMinutos"])
        except (TypeError, ValueError):
            raise charges.ChargeError("La vigencia debe ser un número de minutos", 400)
        if not 6 <= minutes <= 1440:
            raise charges.ChargeError("La vigencia va de 6 a 1,440 minutos", 400)
        fields["qr_minutes"] = minutes
    if fields:
        store.put_shop_fields(shop, fields)
    return store.get_shop(shop)


def handler(event, context):
    route = web.path(event).rstrip("/") or "/"
    method = web.method(event)

    if method == "GET" and route in ("/", "/app"):
        shop = normalize_shop(web.query(event, "shop"))
        ancestors = "https://admin.shopify.com" + (f" https://{shop}" if shop else "")
        return web.html(200, render_admin_page(aws.app_credentials().client_id), {
            "Content-Security-Policy": (f"frame-ancestors {ancestors}; base-uri 'none'; "
                                       "object-src 'none'; form-action 'self'"),
        })

    id_token = web.bearer(event)
    try:
        claims = verify_session_token(id_token, aws.app_credentials().client_id,
                                      aws.app_credentials().client_secret)
    except SessionTokenError:
        return web.respond(401, {"error": "Sesión inválida"},
                           extra={"X-Shopify-Retry-Invalid-Session-Request": "1"})
    shop = claims.shop

    try:
        profile = _ensure_installed(shop, id_token)
        if route == "/api/admin/estado" and method == "GET":
            return web.respond(200, _status(profile, _base_url(event)))
        if route == "/api/admin/config" and method == "POST":
            if not store.hit_rate_limit(f"admin-config#{shop}", CONFIG_LIMIT):
                return web.too_many()
            profile = _save_config(shop, web.json_body(event))
            return web.respond(200, _status(profile, _base_url(event)))
        if route == "/api/admin/cobros" and method == "GET":
            cursor = web.query(event, "cursor")
            if cursor and not _CURSOR_RE.match(cursor):
                return web.respond(400, {"error": "Cursor inválido"})
            items, next_cursor = store.list_charges_page(shop, PAGE_SIZE, cursor)
            body = {"cobros": [charges.merchant_view(c) for c in items], "siguiente": next_cursor}
            if not cursor:
                body["resumen"] = charges.merchant_summary(store.list_charges(shop, SUMMARY_SIZE))
            return web.respond(200, body)
        if route == "/api/admin/cobros/consultar" and method == "POST":
            order_id = str(web.json_body(event).get("pedidoId") or "")
            if not _ORDER_ID_RE.match(order_id):
                return web.respond(400, {"error": "Pedido inválido"})
            if not store.hit_rate_limit(f"admin-consulta#{shop}", CONSULTA_LIMIT):
                return web.too_many()
            result = charges.reconcile_charge(shop, order_id)
            charge = store.get_charge(shop, order_id)
            return web.respond(200, {"resultado": result,
                                     "cobro": charges.merchant_view(charge) if charge else None})
        return web.respond(404, {"error": "Ruta desconocida"})
    except TokenExchangeError as exc:
        log.warning("Token exchange falló para %s: %s", shop, exc)
        return web.respond(401, {"error": "No pudimos conectar la tienda. Vuelve a abrir la app."},
                           extra={"X-Shopify-Retry-Invalid-Session-Request": "1"})
    except charges.ChargeError as exc:
        return web.respond(exc.status, {"error": str(exc)})
    except ShopNotAuthorized:
        log.warning("La app perdió acceso a %s", shop)
        return web.respond(403, {"error": "La app perdió el acceso a tu tienda. Ábrela de nuevo desde Shopify.",
                                 "codigo": "SIN_PERMISOS"})
    except (PeyError, ShopifyApiError) as exc:
        log.warning("Error externo en el panel de %s: %s", shop, exc)
        return web.respond(502, {"error": "pey o Shopify no respondieron. Intenta de nuevo."})
