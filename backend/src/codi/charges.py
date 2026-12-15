"""Lógica de cobros CoDi: crear el cobro de un pedido, casar pagos de pey y marcar pagado en Shopify.

Estados del cobro:
  PREPARANDO     se está creando el QR en pey
  PENDIENTE      QR listo, esperando el pago
  PAGO_RECIBIDO  pey confirmó el pago; falta marcar el pedido en Shopify (se reintenta)
  PAGADO         pedido marcado como pagado en Shopify
  REVISAR        algo no cuadra (monto distinto, pedido cambiado o cancelado): lo revisa el comercio
  CANCELADO      el pedido se canceló antes de pagarse
  ERROR          no se pudo crear el cobro (p. ej. falta la API key de pey)
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone

from . import aws, buyer_auth, store
from .config import APP_TAG
from .money import format_mxn, to_cents
from .pey import PeyClient, PeyError
from .pey_webhook import PaymentEvent, parse_payment_events
from .shopify_admin import AdminClient, ShopifyApiError, ShopNotAuthorized

log = logging.getLogger(__name__)

DEFAULT_GATEWAY = "CoDi"
DEFAULT_QR_MINUTES = 30
MAX_PUSHES = 3
PUSH_COOLDOWN_SECONDS = 60
PAID_TAG = "CoDi pagado"


class ChargeError(Exception):
    """Error que se puede mostrar al comprador o al comercio (mensaje en español)."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


# ---------------------------------------------------------------- pedidos

@dataclass(frozen=True)
class OrderSnapshot:
    order_id: str  # id numérico (legacy) como texto
    order_gid: str
    name: str
    amount_cents: int  # saldo pendiente en la moneda de la tienda
    currency: str
    gateways: tuple[str, ...]
    financial_status: str  # en minúsculas: pending, paid, ...
    cancelled: bool
    phone: str | None
    status_url: str | None
    customer_gid: str | None
    test: bool
    # HMAC del checkout token del comprador (ver buyer_auth.py); solo llega por el webhook.
    buyer_key_hash: str | None = None

    @property
    def num_ref(self) -> str:
        digits = re.sub(r"\D", "", self.name) or self.order_id
        ref = str(int(digits[-7:]))
        return ref if ref != "0" else "1"


def normalize_phone(value: str | None) -> str | None:
    """Devuelve 10 dígitos de un celular mexicano o None."""
    if not value:
        return None
    digits = re.sub(r"\D", "", str(value))
    if len(digits) == 10:
        return digits
    if len(digits) == 12 and digits.startswith("52"):
        return digits[2:]
    if len(digits) == 13 and digits.startswith("521"):
        return digits[3:]
    return None


def _first_phone(*values) -> str | None:
    for v in values:
        phone = normalize_phone(v)
        if phone:
            return phone
    return None


def order_from_webhook(payload: dict, shop: str | None = None) -> OrderSnapshot:
    """Pedido del webhook orders/create. Con `shop`, liga el pedido al checkout token del comprador."""
    customer = payload.get("customer") or {}
    outstanding = payload.get("total_outstanding")
    if outstanding is None:
        outstanding = payload.get("current_total_price", payload.get("total_price", "0"))
    return OrderSnapshot(
        order_id=str(payload["id"]),
        order_gid=payload.get("admin_graphql_api_id") or f"gid://shopify/Order/{payload['id']}",
        name=payload.get("name") or f"#{payload.get('order_number', payload['id'])}",
        amount_cents=to_cents(outstanding),
        currency=(payload.get("currency") or "").upper(),
        gateways=tuple(payload.get("payment_gateway_names") or ()),
        financial_status=(payload.get("financial_status") or "").lower(),
        cancelled=bool(payload.get("cancelled_at")),
        phone=_first_phone(
            payload.get("phone"),
            (payload.get("billing_address") or {}).get("phone"),
            (payload.get("shipping_address") or {}).get("phone"),
            customer.get("phone"),
        ),
        status_url=payload.get("order_status_url"),
        customer_gid=customer.get("admin_graphql_api_id"),
        test=bool(payload.get("test")),
        buyer_key_hash=(
            buyer_auth.buyer_key_hash(shop, str(payload["id"]), payload.get("checkout_token"))
            if shop else None
        ),
    )


def order_from_graphql(node: dict) -> OrderSnapshot:
    money = ((node.get("totalOutstandingSet") or {}).get("shopMoney")) or {}
    return OrderSnapshot(
        order_id=str(node["legacyResourceId"]),
        order_gid=node["id"],
        name=node.get("name") or "",
        amount_cents=to_cents(money.get("amount", "0")),
        currency=(money.get("currencyCode") or node.get("currencyCode") or "").upper(),
        gateways=tuple(node.get("paymentGatewayNames") or ()),
        financial_status=(node.get("displayFinancialStatus") or "").lower(),
        cancelled=bool(node.get("cancelledAt")),
        phone=_first_phone(
            node.get("phone"),
            (node.get("billingAddress") or {}).get("phone"),
            (node.get("shippingAddress") or {}).get("phone"),
        ),
        status_url=node.get("statusPageUrl"),
        customer_gid=(node.get("customer") or {}).get("id"),
        test=bool(node.get("test")),
    )


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in text if not unicodedata.combining(c)).casefold().strip()


def is_codi_order(order: OrderSnapshot, gateway_name: str) -> bool:
    wanted = _fold(gateway_name or DEFAULT_GATEWAY)
    return any(_fold(g) == wanted for g in order.gateways)


def order_id_from_gid(gid: str) -> str | None:
    """Acepta gid://shopify/Order/123 (y OrderIdentity, por compatibilidad) y devuelve "123"."""
    m = re.fullmatch(r"gid://shopify/(?:Order|OrderIdentity)/(\d+)", (gid or "").strip())
    return m.group(1) if m else None


def order_gid(order_id: str) -> str:
    return f"gid://shopify/Order/{order_id}"


# ---------------------------------------------------------------- credenciales de la tienda

def shop_profile(shop: str) -> dict:
    profile = store.get_shop(shop)
    if not profile or not profile.get("installed"):
        raise ChargeError("La tienda no tiene la app instalada", 404)
    return profile


def pey_client_for(shop: str, profile: dict | None = None) -> PeyClient:
    profile = profile or shop_profile(shop)
    if not profile.get("pey_api_key_enc"):
        raise ChargeError("La tienda aún no conecta su cuenta de pey", 409)
    return PeyClient(aws.decrypt(profile["pey_api_key_enc"], shop))


def _qr_seconds(profile: dict) -> int:
    minutes = int(profile.get("qr_minutes") or DEFAULT_QR_MINUTES)
    return max(6, min(minutes, 24 * 60)) * 60


def _concept(order: OrderSnapshot | dict) -> str:
    name = order.name if isinstance(order, OrderSnapshot) else order.get("order_name", "")
    return f"Pedido {name}"[:40]


def _metadata(shop: str, order_id: str) -> dict:
    return {"app": APP_TAG, "shop": shop, "orderId": order_id}


# ---------------------------------------------------------------- crear cobro

def ensure_charge(shop: str, order: OrderSnapshot) -> dict | None:
    """Crea (una sola vez) el cobro CoDi de un pedido. None si el pedido no se paga con CoDi."""
    profile = shop_profile(shop)
    if not is_codi_order(order, profile.get("gateway_name") or DEFAULT_GATEWAY):
        return None

    existing = store.get_charge(shop, order.order_id)
    if existing and order.buyer_key_hash and not existing.get("buyer_key_hash"):
        # El cobro se creó antes de que llegara el webhook: se agrega el vínculo con el comprador.
        store.update_charge(shop, order.order_id, {"buyer_key_hash": order.buyer_key_hash})
        existing = store.get_charge(shop, order.order_id)
    if existing and existing["status"] not in ("ERROR",):
        return existing

    if order.cancelled:
        return existing
    if order.financial_status in ("paid", "partially_refunded", "refunded", "voided"):
        return existing

    base = {
        "shop": shop,
        "order_id": order.order_id,
        "order_gid": order.order_gid,
        "order_name": order.name,
        "amount_cents": order.amount_cents,
        "currency": order.currency,
        "num_ref": order.num_ref,
        "status_url": order.status_url or "",
        "test": order.test,
        "push_count": 0,
    }
    if order.customer_gid:
        base["customer_gid"] = order.customer_gid
    buyer_hash = order.buyer_key_hash or (existing or {}).get("buyer_key_hash")
    if buyer_hash:
        base["buyer_key_hash"] = buyer_hash
    if order.phone:
        base["phone_hint"] = order.phone[-4:]

    if not store.acquire_charge_lock(shop, order.order_id, base):
        return store.get_charge(shop, order.order_id)

    def fail(reason: str) -> dict:
        store.update_charge(shop, order.order_id, {"status": "ERROR", "status_reason": reason},
                            remove_fields=["gsi1pk", "gsi1sk"])
        return store.get_charge(shop, order.order_id)

    if order.currency != "MXN":
        return fail("CoDi solo cobra en pesos mexicanos (MXN)")
    if order.amount_cents <= 0:
        return fail("El pedido no tiene saldo por cobrar")
    if not profile.get("pey_api_key_enc"):
        return fail("Conecta tu cuenta de pey en el panel de la app")

    client = pey_client_for(shop, profile)
    expiration = _qr_seconds(profile)
    try:
        qr = client.create_qr(
            amount_cents=order.amount_cents,
            concept=_concept(order),
            expiration=expiration,
            num_ref=order.num_ref,
            metadata=_metadata(shop, order.order_id),
        )
    except PeyError as exc:
        log.warning("pey rechazó el QR de %s %s: %s", shop, order.order_id, exc)
        charge = fail(f"pey no generó el QR: {exc}")
        if exc.retryable:
            raise
        return charge

    created_at = store.now()
    store.put_ref(shop, "qr", qr["id"], order.order_id)
    store.update_charge(
        shop,
        order.order_id,
        dict(
            {
                "status": "PENDIENTE",
                "status_reason": "",
                "qr_id": qr["id"],
                "qr_string": qr["qrString"],
                "qr_expires_at": created_at + expiration,
                "qr_seconds": expiration,
                "created_at": created_at,
            },
            **store.open_index_fields(created_at, shop, order.order_id),
        ),
        append_lists={"qr_ids": [qr["id"]]},
    )

    if order.phone:
        try:
            send_push(shop, order.order_id, order.phone, automatic=True)
        except (ChargeError, PeyError) as exc:
            log.info("No se envió el cobro al celular de %s: %s", order.order_id, exc)
    return store.get_charge(shop, order.order_id)


# ---------------------------------------------------------------- acciones del comprador

def _require_payable(charge: dict | None) -> dict:
    if not charge:
        raise ChargeError("No encontramos el cobro de este pedido", 404)
    if charge["status"] != "PENDIENTE":
        raise ChargeError("Este pedido ya no tiene un cobro pendiente", 409)
    return charge


def send_push(shop: str, order_id: str, phone: str, automatic: bool = False) -> dict:
    phone = normalize_phone(phone)
    if not phone:
        raise ChargeError("Escribe un celular de 10 dígitos")
    charge = _require_payable(store.get_charge(shop, order_id))
    now = store.now()
    count = int(charge.get("push_count") or 0)
    if count >= MAX_PUSHES:
        raise ChargeError("Ya enviamos el cobro varias veces. Usa el código QR o el link de pago.", 429)
    if not automatic and now - int(charge.get("push_last_at") or 0) < PUSH_COOLDOWN_SECONDS:
        raise ChargeError("Espera un minuto antes de pedir otro envío", 429)
    # Reserva el envío antes de llamar a pey (evita dobles envíos por clics repetidos).
    reserved = store.update_charge(
        shop, order_id, {"push_count": count + 1, "push_last_at": now},
        condition="#pc = :count AND #st = :pend",
        cond_names={"#pc": "push_count", "#st": "status"},
        cond_values={":count": count, ":pend": "PENDIENTE"},
    )
    if not reserved:
        raise ChargeError("Ya estamos enviando el cobro, revisa tu celular", 409)
    profile = shop_profile(shop)
    remaining = max(int(charge.get("qr_expires_at") or 0) - now, 0)
    res = pey_client_for(shop, profile).create_push(
        amount_cents=int(charge["amount_cents"]),
        phone=phone,
        concept=_concept(charge),
        num_ref=charge["num_ref"],
        metadata=_metadata(shop, order_id),
        expiration=max(remaining, 360),
    )
    tx_id = res.get("transactionId")
    if tx_id:
        store.put_ref(shop, "pn", tx_id, order_id)
    store.update_charge(
        shop, order_id, {"phone_hint": phone[-4:]},
        append_lists={"pn_ids": [tx_id] if tx_id else []},
    )
    return store.get_charge(shop, order_id)


def payment_link(shop: str, order_id: str) -> str:
    charge = _require_payable(store.get_charge(shop, order_id))
    if charge.get("link_url"):
        return charge["link_url"]
    status_url = charge.get("status_url") or ""
    if not status_url.startswith("https://"):
        raise ChargeError("Este pedido no tiene página de estado para regresar", 409)
    res = pey_client_for(shop).create_payment_link(
        amount_cents=int(charge["amount_cents"]),
        success_url=status_url,
        back_url=status_url,
        client_reference_id=f"{shop}:{order_id}",
        metadata=_metadata(shop, order_id),
    )
    store.put_ref(shop, "link", res["id"], order_id)
    store.update_charge(shop, order_id, {"link_id": res["id"], "link_url": res["url"]})
    return res["url"]


def renew_qr(shop: str, order_id: str) -> dict:
    charge = _require_payable(store.get_charge(shop, order_id))
    now = store.now()
    if int(charge.get("qr_expires_at") or 0) > now + 30:
        return charge
    profile = shop_profile(shop)
    expiration = _qr_seconds(profile)
    qr = pey_client_for(shop, profile).create_qr(
        amount_cents=int(charge["amount_cents"]),
        concept=_concept(charge),
        expiration=expiration,
        num_ref=charge["num_ref"],
        metadata=_metadata(shop, order_id),
    )
    store.put_ref(shop, "qr", qr["id"], order_id)
    store.update_charge(
        shop, order_id,
        {"qr_id": qr["id"], "qr_string": qr["qrString"], "qr_expires_at": now + expiration,
         "qr_seconds": expiration},
        append_lists={"qr_ids": [qr["id"]]},
    )
    return store.get_charge(shop, order_id)


# ---------------------------------------------------------------- pagos recibidos

def _resolve_charge(shop: str, ev: PaymentEvent) -> dict | None:
    ext = ev.external or {}
    if ext.get("shop") == shop and ext.get("orderId"):
        charge = store.get_charge(shop, ext["orderId"])
        if charge:
            return charge
    ref_kind, ref_id = {
        "qr": ("qr", ev.qr_id),
        "pn": ("pn", ev.transaction_id),
        "link": ("link", ev.link_id),
    }[ev.kind]
    if ref_id:
        order_id = store.get_ref(shop, ref_kind, ref_id)
        if order_id:
            return store.get_charge(shop, order_id)
    return None


def _reference_matches(charge: dict, ev: PaymentEvent) -> bool:
    if ev.kind == "qr":
        if ev.qr_id not in (charge.get("qr_ids") or []):
            return False
    elif ev.kind == "pn":
        if ev.transaction_id not in (charge.get("pn_ids") or []) and not (
            ev.external.get("orderId") == charge["order_id"]
        ):
            return False
    elif ev.kind == "link":
        if not ev.link_id or ev.link_id != charge.get("link_id"):
            return False
    if ev.kind in ("qr", "pn") and ev.num_ref is not None and             _digits(ev.num_ref) != _digits(charge["num_ref"]):
        return False
    return True


def _digits(value) -> str:
    """numRef sin ceros a la izquierda ("0001001" == "1001")."""
    return str(value).strip().lstrip("0") or "0"


def _record(shop: str, charge: dict, ev: PaymentEvent, result: str) -> None:
    store.update_charge(
        shop,
        charge["order_id"],
        {},
        append_lists={
            "payments": [
                {
                    "transaction_id": ev.transaction_id,
                    "kind": ev.kind,
                    "amount_cents": ev.amount_cents,
                    "result": result,
                    "at": store.now(),
                }
            ]
        },
    )


def _to_review(shop: str, order_id: str, reason: str, needs_refund: bool = False) -> None:
    fields = {"status": "REVISAR", "status_reason": reason}
    if needs_refund:
        fields["needs_refund"] = True
    store.update_charge(shop, order_id, fields, remove_fields=["gsi1pk", "gsi1sk"],
                        condition="#st <> :paid", cond_names={"#st": "status"},
                        cond_values={":paid": "PAGADO"})


def apply_payment(shop: str, ev: PaymentEvent) -> str:
    """Aplica un pago confirmado por pey. Idempotente por transactionId. Devuelve el resultado."""
    charge = _resolve_charge(shop, ev)
    if not charge:
        log.info("Pago %s sin cobro asociado en %s", ev.transaction_id, shop)
        return "SIN_COBRO"
    order_id = charge["order_id"]

    if not _reference_matches(charge, ev):
        if store.put_payment_if_new(shop, ev.transaction_id, {"order_id": order_id, "result": "REFERENCIA_DISTINTA"}):
            _record(shop, charge, ev, "REFERENCIA_DISTINTA")
        return "REFERENCIA_DISTINTA"

    is_new = store.put_payment_if_new(
        shop,
        ev.transaction_id,
        {"order_id": order_id, "kind": ev.kind, "amount_cents": ev.amount_cents, "result": "RECIBIDO"},
    )
    if not is_new:
        # Reintento: si este mismo pago quedó a medias en Shopify, se termina aquí.
        if charge["status"] == "PAGO_RECIBIDO" and charge.get("paid_transaction_id") == ev.transaction_id:
            return finalize_in_shopify(shop, order_id)
        return "DUPLICADO"

    if ev.amount_cents != int(charge["amount_cents"]):
        _record(shop, charge, ev, "MONTO_DISTINTO")
        store.update_payment(shop, ev.transaction_id, {"result": "MONTO_DISTINTO"})
        _to_review(
            shop, order_id,
            f"Llegó un pago de {format_mxn(ev.amount_cents)} y el pedido es de {format_mxn(int(charge['amount_cents']))}",
            needs_refund=True,
        )
        return "MONTO_DISTINTO"

    if charge.get("paid_transaction_id"):
        _record(shop, charge, ev, "PAGO_DUPLICADO")
        store.update_payment(shop, ev.transaction_id, {"result": "PAGO_DUPLICADO"})
        store.update_charge(shop, order_id, {"needs_refund": True,
                                             "status_reason": "Se recibió un segundo pago: devuélvelo al cliente"})
        return "PAGO_DUPLICADO"

    if charge["status"] == "CANCELADO":
        _record(shop, charge, ev, "PEDIDO_CANCELADO")
        store.update_payment(shop, ev.transaction_id, {"result": "PEDIDO_CANCELADO"})
        _to_review(shop, order_id, "Se pagó un pedido cancelado: devuelve el dinero o reactiva el pedido",
                   needs_refund=True)
        return "PEDIDO_CANCELADO"

    created_at = int(charge.get("created_at") or store.now())
    claimed = store.update_charge(
        shop,
        order_id,
        dict(
            {
                "status": "PAGO_RECIBIDO",
                "status_reason": "",
                "paid_transaction_id": ev.transaction_id,
                "paid_kind": ev.kind,
                "paid_num_ref": ev.num_ref or charge["num_ref"],
                "paid_at": int(ev.date_paid or store.now()),
            },
            **store.open_index_fields(created_at, shop, order_id),
        ),
        condition="attribute_not_exists(paid_transaction_id) AND #st <> :cancel",
        cond_names={"#st": "status"},
        cond_values={":cancel": "CANCELADO"},
    )
    if not claimed:
        _record(shop, charge, ev, "PAGO_DUPLICADO")
        store.update_payment(shop, ev.transaction_id, {"result": "PAGO_DUPLICADO"})
        store.update_charge(shop, order_id, {"needs_refund": True})
        return "PAGO_DUPLICADO"
    _record(shop, charge, ev, "APLICADO")
    return finalize_in_shopify(shop, order_id)


def _note_line(charge: dict) -> str:
    when = datetime.fromtimestamp(int(charge.get("paid_at") or store.now()), tz=timezone.utc)
    return (
        f"Pagado con CoDi (pey) el {when:%Y-%m-%d %H:%M} UTC. "
        f"transactionId: {charge['paid_transaction_id']} · numRef: {charge.get('paid_num_ref') or charge['num_ref']}"
    )


def finalize_in_shopify(shop: str, order_id: str) -> str:
    """Marca el pedido como pagado con orderMarkAsPaid. Lanza ShopifyApiError si conviene reintentar."""
    charge = store.get_charge(shop, order_id)
    if not charge or charge["status"] != "PAGO_RECIBIDO":
        return charge["status"] if charge else "SIN_COBRO"
    admin = AdminClient(shop)
    try:
        order = admin.get_balance(charge["order_gid"])
    except ShopNotAuthorized:
        store.update_charge(shop, order_id, {"status_reason": "Abre la app en Shopify para reconectarla"})
        raise
    if not order:
        _to_review(shop, order_id, "El pedido ya no existe en Shopify", needs_refund=True)
        return "REVISAR"

    status = (order.get("displayFinancialStatus") or "").upper()
    note_line = _note_line(charge)
    if status == "PAID":
        result, reason = "PAGADO", "El pedido ya estaba pagado en Shopify"
    elif order.get("cancelledAt"):
        _to_review(shop, order_id, "El pedido se canceló en Shopify después del pago", needs_refund=True)
        return "REVISAR"
    else:
        outstanding = to_cents(((order.get("totalOutstandingSet") or {}).get("shopMoney") or {}).get("amount", "0"))
        if outstanding != int(charge["amount_cents"]):
            _to_review(
                shop, order_id,
                f"El saldo del pedido cambió a {format_mxn(outstanding)}; se recibió {format_mxn(int(charge['amount_cents']))}",
            )
            return "REVISAR"
        if not order.get("canMarkAsPaid"):
            _to_review(shop, order_id, "Shopify no permite marcar este pedido como pagado")
            return "REVISAR"
        errors = admin.mark_as_paid(charge["order_gid"])
        if errors:
            _to_review(shop, order_id, "Shopify rechazó marcarlo pagado: " + "; ".join(e.get("message", "") for e in errors))
            return "REVISAR"
        result, reason = "PAGADO", ""

    existing_note = order.get("note") or ""
    if charge["paid_transaction_id"] not in existing_note:
        new_note = f"{existing_note}\n{note_line}".strip()
        try:
            errs = admin.add_note_and_tag(charge["order_gid"], new_note, PAID_TAG)
            if errs:
                log.warning("No se pudo anotar el pedido %s: %s", order_id, errs)
        except ShopifyApiError as exc:
            log.warning("No se pudo anotar el pedido %s: %s", order_id, exc)

    store.update_charge(shop, order_id, {"status": result, "status_reason": reason},
                        remove_fields=["gsi1pk", "gsi1sk"])
    return result


# ---------------------------------------------------------------- respaldo: consultar a pey

def reconcile_charge(shop: str, order_id: str) -> str:
    """Consulta a pey por si el webhook no llegó. Seguro de repetir."""
    charge = store.get_charge(shop, order_id)
    if not charge:
        return "SIN_COBRO"
    store.update_charge(shop, order_id, {"last_checked_at": store.now()})
    if charge["status"] == "PAGO_RECIBIDO":
        return finalize_in_shopify(shop, order_id)
    if charge["status"] != "PENDIENTE":
        return charge["status"]

    client = pey_client_for(shop)
    events: list[PaymentEvent] = []
    for qr_id in charge.get("qr_ids") or []:
        for tx in client.get_qr_transactions(qr_id):
            if tx.get("status") == "PAID" and tx.get("id") and tx.get("amount") is not None:
                events.append(PaymentEvent(
                    kind="qr", transaction_id=tx["id"], amount_cents=to_cents(tx["amount"]),
                    qr_id=qr_id, num_ref=None, date_paid=tx.get("datePaid"),
                ))
    for tx_id in charge.get("pn_ids") or []:
        try:
            tx = client.get_transaction(tx_id)
        except PeyError as exc:
            if exc.status == 404:
                continue
            raise
        if tx.get("status") == "PAID" and tx.get("amount") is not None:
            events.append(PaymentEvent(
                kind="pn", transaction_id=tx.get("id") or tx_id, amount_cents=to_cents(tx["amount"]),
                num_ref=None, date_paid=tx.get("datePaid"),
            ))
    if charge.get("link_id"):
        link = client.get_payment_link(charge["link_id"])
        events.extend(parse_payment_events(dict(link, type="payment_link.status_updated",
                                                paymentLinkId=charge["link_id"])))

    result = "PENDIENTE"
    for ev in events:
        outcome = apply_payment(shop, ev)
        if outcome in ("PAGADO", "REVISAR", "MONTO_DISTINTO", "PAGO_RECIBIDO"):
            result = outcome
    return result


# ---------------------------------------------------------------- eventos de Shopify sobre el pedido

def on_order_cancelled(shop: str, order_id: str) -> None:
    store.update_charge(
        shop, order_id, {"status": "CANCELADO", "status_reason": "Pedido cancelado en Shopify"},
        remove_fields=["gsi1pk", "gsi1sk"],
        condition="attribute_exists(pk) AND #st IN (:p, :e, :pr)",
        cond_names={"#st": "status"},
        cond_values={":p": "PENDIENTE", ":e": "ERROR", ":pr": "PREPARANDO"},
    )


def on_order_paid_elsewhere(shop: str, order_id: str) -> None:
    store.update_charge(
        shop, order_id, {"status": "PAGADO", "status_reason": "Marcado como pagado en Shopify"},
        remove_fields=["gsi1pk", "gsi1sk"],
        condition="attribute_exists(pk) AND #st = :p",
        cond_names={"#st": "status"},
        cond_values={":p": "PENDIENTE"},
    )


# ---------------------------------------------------------------- vistas

BUYER_STATUS = {
    "PREPARANDO": "PREPARANDO",
    "PENDIENTE": "PENDIENTE",
    "PAGO_RECIBIDO": "PAGADO",
    "PAGADO": "PAGADO",
    "REVISAR": "EN_REVISION",
    "CANCELADO": "CANCELADO",
    "ERROR": "NO_DISPONIBLE",
}


def buyer_view(charge: dict | None) -> dict:
    """Lo que ve el comprador. Sin datos personales salvo los últimos 4 dígitos del celular."""
    if not charge:
        return {"estado": "PREPARANDO"}
    status = BUYER_STATUS.get(charge["status"], "NO_DISPONIBLE")
    view = {
        "estado": status,
        "pedido": charge.get("order_name"),
        "montoCentavos": int(charge["amount_cents"]),
        "moneda": charge.get("currency", "MXN"),
        "ahora": store.now(),
    }
    if status == "PENDIENTE":
        view.update(
            {
                "qr": charge.get("qr_string"),
                "venceEn": int(charge.get("qr_expires_at") or 0),
                "vigencia": int(charge.get("qr_seconds") or DEFAULT_QR_MINUTES * 60),
                "envios": int(charge.get("push_count") or 0),
                "enviosMaximos": MAX_PUSHES,
                "celular": charge.get("phone_hint"),
                "link": charge.get("link_url"),
                "puedeUsarLink": bool((charge.get("status_url") or "").startswith("https://")),
            }
        )
    return view


def merchant_view(charge: dict) -> dict:
    return {
        "pedido": charge.get("order_name"),
        "pedidoId": charge.get("order_id"),
        "montoCentavos": int(charge.get("amount_cents") or 0),
        "estado": charge.get("status"),
        "motivo": charge.get("status_reason") or "",
        "creado": int(charge.get("created_at") or 0),
        "pagado": int(charge.get("paid_at") or 0) or None,
        "transactionId": charge.get("paid_transaction_id"),
        "numRef": charge.get("paid_num_ref") or charge.get("num_ref"),
        "requiereDevolucion": bool(charge.get("needs_refund")),
        "prueba": bool(charge.get("test")),
        "pagos": charge.get("payments") or [],
    }


def merchant_summary(items: list[dict]) -> dict:
    """Cifras de arriba del panel sobre los cobros más recientes."""
    return {
        "total": len(items),
        "cobradoCentavos": sum(int(c.get("amount_cents") or 0) for c in items
                               if c.get("status") in ("PAGADO", "PAGO_RECIBIDO")),
        "pendientes": sum(1 for c in items if c.get("status") == "PENDIENTE"),
        "revisar": sum(1 for c in items if c.get("status") == "REVISAR" or c.get("needs_refund")),
    }
