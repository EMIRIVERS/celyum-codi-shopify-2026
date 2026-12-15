"""API de la extensión de la página de gracias y del estado del pedido.

Autenticación en dos capas (ver buyer_auth.py):
  1. Session token de la extensión (JWT HS256 con el client secret): prueba la tienda.
  2. Vínculo con el pedido: `sub` del token = cliente del pedido, o el checkout token del
     comprador en el encabezado X-Checkout-Token. Sin ninguno de los dos: 403.

  GET  /api/checkout/cobro?pedido=gid://shopify/Order/123
  POST /api/checkout/cobro/celular   {"pedido": "...", "celular": "5512345678"}
  POST /api/checkout/cobro/link      {"pedido": "..."}
  POST /api/checkout/cobro/nuevo-qr  {"pedido": "..."}
"""

from __future__ import annotations

import hashlib
import logging

from .. import aws, buyer_auth, charges, store, web
from ..pey import PeyError
from ..shopify_admin import AdminClient, ShopifyApiError, ShopNotAuthorized
from ..shopify_auth import SessionTokenError, verify_session_token

log = logging.getLogger()
log.setLevel(logging.INFO)

RECHECK_SECONDS = 20
# Límites de tasa por minuto (CIB-B06). La extensión sondea cada 3 s: 20 consultas por minuto.
READ_LIMIT = 60    # consultas de estado por pedido
WRITE_LIMIT = 12   # acciones (celular, link, QR nuevo) por pedido, aciertos o no
BUYER_LIMIT = 150  # todas las consultas de un mismo comprador: frena la enumeración de pedidos
FORBIDDEN = "No pudimos confirmar que este pedido sea tuyo"


def _ok(body: dict, status: int = 200) -> dict:
    return web.respond(status, body, cors=True)


def _error(message: str, status: int) -> dict:
    return web.respond(status, {"error": message}, cors=True)


def _order_from_shopify(shop: str, order_id: str) -> charges.OrderSnapshot | None:
    try:
        node = AdminClient(shop).get_order(charges.order_gid(order_id))
    except (ShopNotAuthorized, ShopifyApiError) as exc:
        log.info("No se pudo consultar el pedido %s: %s", order_id, exc)
        return None
    return charges.order_from_graphql(node) if node else None


def _load(shop: str, order_id: str, sub: str | None, checkout_token: str | None):
    """Devuelve (cobro, estado_especial). Lanza BuyerForbidden si quien pide no es el comprador."""
    charge = store.get_charge(shop, order_id)
    if charge and charge["status"] != "ERROR":
        buyer_auth.authorize(shop, order_id, charge, sub, checkout_token)
        return charge, None

    # Aún no hay cobro (el webhook tarda unos segundos) o falló al crearse.
    if charge:
        buyer_auth.authorize(shop, order_id, charge, sub, checkout_token)
    order = _order_from_shopify(shop, order_id)
    if not order:
        return charge, "PREPARANDO"
    if sub:
        # Con sesión se verifica antes de decir nada del pedido (ni siquiera si usa CoDi).
        buyer_auth.authorize(shop, order_id, {"customer_gid": order.customer_gid}, sub, None)
    profile = store.get_shop(shop) or {}
    if not charges.is_codi_order(order, profile.get("gateway_name") or charges.DEFAULT_GATEWAY):
        return None, "NO_APLICA"
    if not charge and not sub:
        # Un invitado solo se puede verificar con lo que trae el webhook: se espera.
        return None, "PREPARANDO"
    try:
        charge = charges.ensure_charge(shop, order)
    except PeyError as exc:
        log.warning("pey no generó el QR todavía: %s", exc)
        return store.get_charge(shop, order_id), "PREPARANDO"
    return charge, None


def handler(event, context):
    if web.method(event) == "OPTIONS":
        return _ok({})
    creds = aws.app_credentials()
    try:
        claims = verify_session_token(web.bearer(event), creds.client_id, creds.client_secret)
    except SessionTokenError:
        return _error("Sesión inválida", 401)
    shop, sub = claims.shop, claims.sub
    checkout_token = (web.headers(event).get("x-checkout-token") or "").strip() or None
    if not buyer_auth.has_proof(sub, checkout_token):
        return _error(FORBIDDEN, 403)

    route = web.path(event).rstrip("/")
    is_get = web.method(event) == "GET"
    body = {} if is_get else web.json_body(event)
    order_id = charges.order_id_from_gid(web.query(event, "pedido") or body.get("pedido") or "")
    if not order_id:
        return _error("Pedido inválido", 400)

    # Límites antes de autorizar: también cuentan los intentos con un checkout token equivocado.
    buyer = sub or hashlib.sha256((checkout_token or "").encode("utf-8")).hexdigest()[:32]
    kind = "r" if is_get else "w"
    order_limit = READ_LIMIT if is_get else WRITE_LIMIT
    allowed = (store.hit_rate_limit(f"co-comprador#{shop}#{buyer}", BUYER_LIMIT)
               and store.hit_rate_limit(f"co-{kind}#{shop}#{order_id}", order_limit))
    if not allowed:
        log.warning("Límite de tasa en %s pedido %s", shop, order_id)
        return web.too_many(cors=True)

    try:
        charge, special = _load(shop, order_id, sub, checkout_token)
        if route.endswith("/api/checkout/cobro") and is_get:
            if special and not charge:
                return _ok({"estado": special})
            if charge["status"] in ("PENDIENTE", "PAGO_RECIBIDO") and \
                    store.now() - int(charge.get("last_checked_at") or 0) > RECHECK_SECONDS:
                try:
                    charges.reconcile_charge(shop, order_id)
                except (PeyError, ShopifyApiError, ShopNotAuthorized, charges.ChargeError) as exc:
                    log.info("Consulta de respaldo falló: %s", exc)
                charge = store.get_charge(shop, order_id)
            return _ok(charges.buyer_view(charge))

        if is_get:
            return _error("Ruta desconocida", 404)
        if not charge:
            return _error("El cobro aún se está preparando", 409)
        if route.endswith("/celular"):
            charge = charges.send_push(shop, order_id, str(body.get("celular") or ""))
            return _ok(charges.buyer_view(charge))
        if route.endswith("/link"):
            return _ok({"url": charges.payment_link(shop, order_id)})
        if route.endswith("/nuevo-qr"):
            return _ok(charges.buyer_view(charges.renew_qr(shop, order_id)))
        return _error("Ruta desconocida", 404)
    except buyer_auth.BuyerForbidden:
        log.warning("Acceso negado al cobro %s de %s", order_id, shop)
        return _error(FORBIDDEN, 403)
    except charges.ChargeError as exc:
        return _error(str(exc), exc.status)
    except PeyError as exc:
        log.warning("pey: %s (%s)", exc, exc.type)
        if exc.status == 400:
            return _error("Tu banco no aceptó la solicitud. Revisa el número o usa el código QR.", 400)
        return _error("El servicio de pagos no respondió. Intenta de nuevo en un momento.", 503)
    except ValueError as exc:
        return _error(str(exc), 400)
