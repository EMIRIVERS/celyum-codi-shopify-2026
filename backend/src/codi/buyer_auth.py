"""Quién puede ver y operar el cobro de un pedido desde la extensión.

El session token de Shopify solo prueba que la petición viene de una extensión de ESTA tienda;
no prueba que quien pregunta sea el comprador del pedido. Por eso se exige un vínculo verificable
con el pedido, y si no lo hay se responde 403 (se cierra en falso):

1. Cliente con sesión (estado del pedido en cuentas de cliente, o checkout con sesión): el `sub`
   del session token (gid://shopify/Customer/N) debe ser el cliente del pedido.
2. Invitado (página de gracias sin sesión): la extensión manda el checkout token de SU compra
   (`shopify.checkoutToken`, el mismo valor que `checkout_token` del pedido en el webhook
   orders/create). Guardamos solo un HMAC del servidor sobre tienda + pedido + checkout token y lo
   comparamos en tiempo constante. El checkout token no se guarda ni se registra.
"""

from __future__ import annotations

import hashlib
import hmac

from . import aws


class BuyerForbidden(Exception):
    """Quien pregunta no demostró ser el comprador del pedido."""


def buyer_key_hash(shop: str, order_id: str, checkout_token: str | None) -> str | None:
    if not checkout_token:
        return None
    secret = aws.app_credentials().client_secret.encode("utf-8")
    msg = f"codi-buyer|{shop}|{order_id}|{checkout_token}".encode("utf-8")
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()


def has_proof(sub: str | None, checkout_token: str | None) -> bool:
    return bool(sub) or bool(checkout_token)


def authorize(shop: str, order_id: str, record: dict, sub: str | None,
              checkout_token: str | None) -> None:
    """Lanza BuyerForbidden salvo que `sub` o el checkout token liguen a quien pide con el pedido.

    `record` es el cobro guardado (customer_gid, buyer_key_hash) o un dict equivalente.
    """
    customer_gid = record.get("customer_gid")
    if sub and customer_gid and hmac.compare_digest(str(sub), str(customer_gid)):
        return
    expected = record.get("buyer_key_hash")
    if checkout_token and expected:
        given = buyer_key_hash(shop, order_id, checkout_token) or ""
        if hmac.compare_digest(given, str(expected)):
            return
    raise BuyerForbidden()
