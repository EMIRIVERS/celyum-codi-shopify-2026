"""Tarea programada (cada 5 minutos): respaldo por si un webhook de pey no llega.

Consulta a pey los cobros abiertos de los últimos 3 días y reintenta marcar en Shopify los
pagos que ya llegaron pero no se pudieron registrar.
"""

from __future__ import annotations

import logging

from .. import charges, store
from ..pey import PeyError
from ..shopify_admin import AdminClient, ShopifyApiError, ShopNotAuthorized

log = logging.getLogger()
log.setLevel(logging.INFO)

LOOKBACK_SECONDS = 3 * 24 * 3600
MIN_INTERVAL_SECONDS = 120


def handler(event, context):
    # Invocación directa de operaciones (IAM), sin ruta HTTP ni mutaciones.
    if isinstance(event, dict) and "inspect" in event:
        key = event["inspect"]
        charge = store.get_charge(key["shop"], key["order_id"])
        if not charge:
            return {"found": False}
        order = AdminClient(charge["shop"]).get_balance(charge["order_gid"])
        return {
            "found": bool(order),
            "local": charge["status"],
            "shopify": (order or {}).get("displayFinancialStatus"),
            "balance": ((order or {}).get("totalOutstandingSet") or {}).get("shopMoney"),
            "cancelled": bool((order or {}).get("cancelledAt")),
            "canMarkAsPaid": bool((order or {}).get("canMarkAsPaid")),
        }
    now = store.now()
    summary = {"revisados": 0, "pagados": 0, "errores": 0}
    for charge in store.open_charges(now - LOOKBACK_SECONDS):
        if now - int(charge.get("last_checked_at") or 0) < MIN_INTERVAL_SECONDS:
            continue
        summary["revisados"] += 1
        try:
            result = charges.reconcile_charge(charge["shop"], charge["order_id"])
            if result == "PAGADO":
                summary["pagados"] += 1
        except (PeyError, ShopifyApiError, ShopNotAuthorized, charges.ChargeError) as exc:
            summary["errores"] += 1
            log.warning("No se pudo conciliar %s %s: %s", charge["shop"], charge["order_id"], exc)
    log.info("Conciliación: %s", summary)
    return summary
