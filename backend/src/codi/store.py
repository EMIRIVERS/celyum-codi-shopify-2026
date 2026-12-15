"""Acceso a DynamoDB (una sola tabla).

Llaves:
  SHOP#{shop}            / PROFILE            perfil de la tienda (tokens y credenciales cifradas)
  SHOP#{shop}            / CHARGE#{orderId}   cobro CoDi de un pedido
  HOOK#{hookId}          / HOOK               URL del webhook de pey -> tienda
  REF#{shop}#{tipo}#{id} / REF                QR, push o link de pey -> pedido
  PAYMENT#{shop}#{txId}  / PAYMENT            pago recibido (idempotencia de negocio)
  EVENT#{origen}#{id}    / EVENT              webhook ya procesado (dedupe, con TTL)
  RATE#{cubeta}#{ventana}/ RATE               contador del límite de tasa (con TTL)

GSI1 (disperso): gsi1pk = "OPEN" solo mientras el cobro espera pago o confirmación en Shopify.
"""

from __future__ import annotations

import time
from decimal import Decimal

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from .aws import table

OPEN_STATUSES = ("PENDIENTE", "PAGO_RECIBIDO")
EVENT_TTL_SECONDS = 14 * 24 * 3600


def now() -> int:
    return int(time.time())


def _plain(item):
    """Convierte Decimal de DynamoDB a int/float."""
    if isinstance(item, list):
        return [_plain(v) for v in item]
    if isinstance(item, dict):
        return {k: _plain(v) for k, v in item.items()}
    if isinstance(item, Decimal):
        return int(item) if item == item.to_integral_value() else float(item)
    return item


def _is_conditional_failure(exc: ClientError) -> bool:
    return exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException"


# ---------------------------------------------------------------- tiendas

def shop_pk(shop: str) -> str:
    return f"SHOP#{shop}"


def get_shop(shop: str) -> dict | None:
    item = table().get_item(Key={"pk": shop_pk(shop), "sk": "PROFILE"}).get("Item")
    return _plain(item) if item else None


def put_shop_fields(shop: str, fields: dict) -> None:
    """Crea o actualiza campos del perfil de la tienda."""
    fields = dict(fields, shop=shop, updated_at=now())
    names, values, sets = {}, {}, []
    for i, (k, v) in enumerate(fields.items()):
        names[f"#f{i}"] = k
        values[f":v{i}"] = v
        sets.append(f"#f{i} = :v{i}")
    names["#c"] = "created_at"
    values[":now"] = now()
    sets.append("#c = if_not_exists(#c, :now)")
    table().update_item(
        Key={"pk": shop_pk(shop), "sk": "PROFILE"},
        UpdateExpression="SET " + ", ".join(sets),
        ExpressionAttributeNames=names,
        ExpressionAttributeValues=values,
    )


def remove_shop_fields(shop: str, fields: list[str]) -> None:
    if not fields:
        return
    names = {f"#r{i}": f for i, f in enumerate(fields)}
    table().update_item(
        Key={"pk": shop_pk(shop), "sk": "PROFILE"},
        UpdateExpression="REMOVE " + ", ".join(names.keys()) + " SET updated_at = :now",
        ExpressionAttributeNames=names,
        ExpressionAttributeValues={":now": now()},
    )


def put_hook(hook_id: str, shop: str) -> None:
    table().put_item(Item={"pk": f"HOOK#{hook_id}", "sk": "HOOK", "shop": shop, "created_at": now()})


def get_hook_shop(hook_id: str) -> str | None:
    item = table().get_item(Key={"pk": f"HOOK#{hook_id}", "sk": "HOOK"}).get("Item")
    return item["shop"] if item else None


def delete_hook(hook_id: str) -> None:
    table().delete_item(Key={"pk": f"HOOK#{hook_id}", "sk": "HOOK"})


# ---------------------------------------------------------------- cobros

def charge_key(shop: str, order_id: str) -> dict:
    return {"pk": shop_pk(shop), "sk": f"CHARGE#{order_id}"}


def get_charge(shop: str, order_id: str) -> dict | None:
    item = table().get_item(Key=charge_key(shop, order_id), ConsistentRead=True).get("Item")
    return _plain(item) if item else None


def acquire_charge_lock(shop: str, order_id: str, base: dict, stale_after: int = 60) -> bool:
    """Reserva la creación del cobro. True si este proceso debe crear el QR."""
    ts = now()
    item = dict(base, **charge_key(shop, order_id), status="PREPARANDO", created_at=ts, updated_at=ts)
    try:
        table().put_item(
            Item=item,
            ConditionExpression=(
                "attribute_not_exists(pk) OR #s = :error "
                "OR (#s = :prep AND updated_at < :stale)"
            ),
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":error": "ERROR", ":prep": "PREPARANDO", ":stale": ts - stale_after},
        )
        return True
    except ClientError as exc:
        if _is_conditional_failure(exc):
            return False
        raise


def update_charge(shop: str, order_id: str, set_fields: dict | None = None,
                  remove_fields: list[str] | None = None, condition: str | None = None,
                  cond_names: dict | None = None, cond_values: dict | None = None,
                  append_lists: dict | None = None) -> bool:
    """Actualiza un cobro. Devuelve False si la condición no se cumplió."""
    set_fields = dict(set_fields or {}, updated_at=now())
    names = dict(cond_names or {})
    values = dict(cond_values or {})
    sets = []
    for i, (k, v) in enumerate(set_fields.items()):
        names[f"#s{i}"] = k
        values[f":s{i}"] = v
        sets.append(f"#s{i} = :s{i}")
    for i, (k, items) in enumerate((append_lists or {}).items()):
        names[f"#a{i}"] = k
        values[f":a{i}"] = list(items)
        values[":empty"] = []
        sets.append(f"#a{i} = list_append(if_not_exists(#a{i}, :empty), :a{i})")
    expr = "SET " + ", ".join(sets)
    if remove_fields:
        rnames = {f"#r{i}": f for i, f in enumerate(remove_fields)}
        names.update(rnames)
        expr += " REMOVE " + ", ".join(rnames.keys())
    kwargs = dict(
        Key=charge_key(shop, order_id),
        UpdateExpression=expr,
        ExpressionAttributeNames=names,
        ExpressionAttributeValues=values,
    )
    if condition:
        kwargs["ConditionExpression"] = condition
    try:
        table().update_item(**kwargs)
        return True
    except ClientError as exc:
        if _is_conditional_failure(exc):
            return False
        raise


def list_charges(shop: str, limit: int = 50) -> list[dict]:
    res = table().query(
        KeyConditionExpression=Key("pk").eq(shop_pk(shop)) & Key("sk").begins_with("CHARGE#"),
        ScanIndexForward=False,
        Limit=limit,
    )
    items = [_plain(i) for i in res.get("Items", [])]
    items.sort(key=lambda c: c.get("created_at", 0), reverse=True)
    return items


def list_charges_page(shop: str, limit: int = 25, cursor: str | None = None) -> tuple[list[dict], str | None]:
    """Una página de cobros (los más recientes primero). `cursor` es el sk del último cobro ya visto."""
    kwargs = dict(
        KeyConditionExpression=Key("pk").eq(shop_pk(shop)) & Key("sk").begins_with("CHARGE#"),
        ScanIndexForward=False,
        Limit=limit + 1,  # uno de más para saber si hay otra página
    )
    if cursor:
        kwargs["ExclusiveStartKey"] = {"pk": shop_pk(shop), "sk": cursor}
    items = [_plain(i) for i in table().query(**kwargs).get("Items", [])]
    if len(items) > limit:
        return items[:limit], items[limit - 1]["sk"]
    return items, None


def iter_shop_items(shop: str):
    kwargs = {"KeyConditionExpression": Key("pk").eq(shop_pk(shop))}
    while True:
        res = table().query(**kwargs)
        for item in res.get("Items", []):
            yield _plain(item)
        if "LastEvaluatedKey" not in res:
            return
        kwargs["ExclusiveStartKey"] = res["LastEvaluatedKey"]


def open_charges(created_after: int, limit: int = 200) -> list[dict]:
    res = table().query(
        IndexName="gsi1",
        KeyConditionExpression=Key("gsi1pk").eq("OPEN") & Key("gsi1sk").gte(f"{created_after:010d}"),
        Limit=limit,
    )
    return [_plain(i) for i in res.get("Items", [])]


def delete_item(pk: str, sk: str) -> None:
    table().delete_item(Key={"pk": pk, "sk": sk})


# ---------------------------------------------------------------- referencias de pey

def ref_pk(shop: str, kind: str, ref_id: str) -> str:
    return f"REF#{shop}#{kind}#{ref_id}"


def put_ref(shop: str, kind: str, ref_id: str, order_id: str) -> None:
    table().put_item(Item={"pk": ref_pk(shop, kind, ref_id), "sk": "REF", "order_id": order_id})


def get_ref(shop: str, kind: str, ref_id: str) -> str | None:
    item = table().get_item(Key={"pk": ref_pk(shop, kind, ref_id), "sk": "REF"}).get("Item")
    return item["order_id"] if item else None


# ---------------------------------------------------------------- pagos y eventos

def payment_pk(shop: str, transaction_id: str) -> str:
    return f"PAYMENT#{shop}#{transaction_id}"


def put_payment_if_new(shop: str, transaction_id: str, data: dict) -> bool:
    try:
        table().put_item(
            Item=dict(data, pk=payment_pk(shop, transaction_id), sk="PAYMENT", created_at=now()),
            ConditionExpression="attribute_not_exists(pk)",
        )
        return True
    except ClientError as exc:
        if _is_conditional_failure(exc):
            return False
        raise


def get_payment(shop: str, transaction_id: str) -> dict | None:
    item = table().get_item(Key={"pk": payment_pk(shop, transaction_id), "sk": "PAYMENT"}).get("Item")
    return _plain(item) if item else None


def update_payment(shop: str, transaction_id: str, fields: dict) -> None:
    names = {f"#p{i}": k for i, k in enumerate(fields)}
    values = {f":p{i}": v for i, v in enumerate(fields.values())}
    table().update_item(
        Key={"pk": payment_pk(shop, transaction_id), "sk": "PAYMENT"},
        UpdateExpression="SET " + ", ".join(f"#p{i} = :p{i}" for i in range(len(fields))),
        ExpressionAttributeNames=names,
        ExpressionAttributeValues=values,
    )


def event_seen(source: str, event_id: str) -> bool:
    item = table().get_item(Key={"pk": f"EVENT#{source}#{event_id}", "sk": "EVENT"}).get("Item")
    return item is not None


def mark_event(source: str, event_id: str) -> None:
    table().put_item(
        Item={
            "pk": f"EVENT#{source}#{event_id}",
            "sk": "EVENT",
            "created_at": now(),
            "expires_at_ttl": now() + EVENT_TTL_SECONDS,
        }
    )


def open_index_fields(created_at: int, shop: str, order_id: str) -> dict:
    return {"gsi1pk": "OPEN", "gsi1sk": f"{created_at:010d}#{shop}#{order_id}"}



# ---------------------------------------------------------------- límite de tasa

def hit_rate_limit(bucket: str, limit: int, window_seconds: int = 60) -> bool:
    """Cuenta un intento en la ventana actual. False si ya se alcanzó `limit` (ventana fija, atómico)."""
    ts = now()
    window = ts // window_seconds
    try:
        table().update_item(
            Key={"pk": f"RATE#{bucket}#{window}", "sk": "RATE"},
            UpdateExpression="ADD hits :one SET expires_at_ttl = :ttl",
            ConditionExpression="attribute_not_exists(hits) OR hits < :limit",
            ExpressionAttributeValues={":one": 1, ":limit": limit, ":ttl": (window + 2) * window_seconds},
        )
        return True
    except ClientError as exc:
        if _is_conditional_failure(exc):
            return False
        raise
