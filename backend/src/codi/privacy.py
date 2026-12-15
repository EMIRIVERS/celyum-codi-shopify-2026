"""Desinstalación y webhooks obligatorios de privacidad de Shopify.

Qué guardamos por pedido: número de pedido, monto, estado del cobro, identificadores de pey y
los últimos 4 dígitos del celular (si el comprador pidió el cobro al celular). No guardamos
nombres, correos ni direcciones.
"""

from __future__ import annotations

import logging

from . import store

log = logging.getLogger(__name__)

SECRET_FIELDS = ["access_token_enc", "refresh_token_enc", "access_expires_at", "refresh_expires_at",
                 "pey_api_key_enc", "pey_webhook_secret_enc"]


def uninstall(shop: str) -> None:
    profile = store.get_shop(shop)
    if not profile:
        return
    if profile.get("hook_id"):
        store.delete_hook(profile["hook_id"])
    store.remove_shop_fields(shop, [f for f in SECRET_FIELDS + ["hook_id"] if f in profile])
    store.put_shop_fields(shop, {"installed": False, "uninstalled_at": store.now()})
    log.info("App desinstalada en %s: credenciales borradas", shop)


def redact_shop(shop: str) -> int:
    """shop/redact: borra todo lo de la tienda (48 h después de desinstalar)."""
    deleted = 0
    for item in list(store.iter_shop_items(shop)):
        if item["sk"].startswith("CHARGE#"):
            for qr_id in item.get("qr_ids") or []:
                store.delete_item(store.ref_pk(shop, "qr", qr_id), "REF")
            for pn_id in item.get("pn_ids") or []:
                store.delete_item(store.ref_pk(shop, "pn", pn_id), "REF")
            if item.get("link_id"):
                store.delete_item(store.ref_pk(shop, "link", item["link_id"]), "REF")
            tx_ids = {p.get("transaction_id") for p in item.get("payments") or []}
            tx_ids.add(item.get("paid_transaction_id"))
            for tx in filter(None, tx_ids):
                store.delete_item(store.payment_pk(shop, tx), "PAYMENT")
        if item["sk"] == "PROFILE" and item.get("hook_id"):
            store.delete_hook(item["hook_id"])
        store.delete_item(item["pk"], item["sk"])
        deleted += 1
    log.info("shop/redact %s: %d registros borrados", shop, deleted)
    return deleted


def redact_customer(shop: str, order_ids: list) -> int:
    """customers/redact: quita los datos del comprador de sus pedidos (se conserva el registro contable)."""
    count = 0
    for oid in order_ids or []:
        ok = store.update_charge(
            shop, str(oid), {"customer_redacted": True}, remove_fields=["phone_hint", "customer_gid", "buyer_key_hash"],
            condition="attribute_exists(pk)",
        )
        count += int(ok)
    log.info("customers/redact %s: %d pedidos anonimizados", shop, count)
    return count


def customer_data_report(shop: str, order_ids: list) -> list[dict]:
    """customers/data_request: resumen de lo que guardamos de esos pedidos (para el comercio)."""
    report = []
    for oid in order_ids or []:
        charge = store.get_charge(shop, str(oid))
        if charge:
            report.append({
                "pedido": charge.get("order_name"),
                "monto_centavos": charge.get("amount_cents"),
                "estado": charge.get("status"),
                "celular_ultimos_4": charge.get("phone_hint"),
            })
    log.info("customers/data_request %s: %d pedidos con datos", shop, len(report))
    return report
