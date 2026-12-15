"""Consumidor de SQS: crea el cobro CoDi (QR y push) de cada pedido nuevo."""

from __future__ import annotations

import json
import logging

from .. import charges
from ..pey import PeyError

log = logging.getLogger()
log.setLevel(logging.INFO)


def _snapshot(data: dict) -> charges.OrderSnapshot:
    data = dict(data, gateways=tuple(data.get("gateways") or ()))
    return charges.OrderSnapshot(**data)


def handler(event, context):
    failures = []
    for record in event.get("Records", []):
        try:
            msg = json.loads(record["body"])
            charge = charges.ensure_charge(msg["shop"], _snapshot(msg["order"]))
            log.info("Cobro %s %s: %s", msg["shop"], msg["order"]["order_id"],
                     charge["status"] if charge else "no aplica")
        except PeyError as exc:
            if exc.retryable:
                log.warning("pey no respondió, se reintenta: %s", exc)
                failures.append({"itemIdentifier": record["messageId"]})
            else:
                log.error("pey rechazó el cobro: %s", exc)
        except charges.ChargeError as exc:
            log.warning("Cobro no creado: %s", exc)
        except Exception:
            log.exception("Error inesperado creando el cobro")
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}
