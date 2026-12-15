"""Webhooks de pey: firma Standard Webhooks y normalización de eventos de pago."""

from __future__ import annotations

from dataclasses import dataclass, field

from standardwebhooks.webhooks import Webhook, WebhookVerificationError

from .money import to_cents


class PeyWebhookError(Exception):
    pass


def verify_pey_webhook(raw_body: bytes, headers: dict, secret: str) -> dict:
    """Verifica la firma sobre el cuerpo CRUDO y devuelve el JSON. Lanza PeyWebhookError."""
    if not secret:
        raise PeyWebhookError("La tienda no ha guardado el secreto del webhook de pey")
    try:
        return Webhook(secret).verify(raw_body, {k.lower(): v for k, v in (headers or {}).items()})
    except WebhookVerificationError as exc:
        raise PeyWebhookError(str(exc)) from exc
    except Exception as exc:  # secreto mal formado, JSON inválido
        raise PeyWebhookError(f"Webhook inválido: {exc}") from exc


@dataclass(frozen=True)
class PaymentEvent:
    kind: str  # "qr" | "pn" | "link"
    transaction_id: str
    amount_cents: int
    num_ref: str | None = None
    qr_id: str | None = None
    link_id: str | None = None
    date_paid: int | None = None
    external: dict = field(default_factory=dict)
    raw_type: str = ""


def _external(meta) -> dict:
    if isinstance(meta, dict):
        ext = meta.get("externalMetadata")
        if isinstance(ext, dict):
            return {str(k): str(v) for k, v in ext.items()}
    return {}


def parse_payment_events(payload: dict) -> list[PaymentEvent]:
    """Convierte un evento de pey en pagos recibidos. Eventos sin pago devuelven []."""
    typ = (payload or {}).get("type", "")
    if typ in ("codi.qr.payment_received", "codi.pn.payment_received"):
        if not payload.get("transactionId") or payload.get("amount") is None:
            return []
        return [
            PaymentEvent(
                kind="qr" if typ.startswith("codi.qr") else "pn",
                transaction_id=str(payload["transactionId"]),
                amount_cents=to_cents(payload["amount"]),
                num_ref=str(payload["numRef"]) if payload.get("numRef") is not None else None,
                qr_id=payload.get("codiQrId"),
                date_paid=payload.get("datePaid"),
                external=_external(payload.get("metadata")),
                raw_type=typ,
            )
        ]
    if typ == "payment_link.status_updated":
        if payload.get("status") != "PAID":
            return []
        events = []
        for tx in payload.get("transactions") or []:
            if not tx.get("transactionId"):
                continue
            breakdown = tx.get("amountBreakdown") or {}
            base = breakdown.get("base", tx.get("amount"))
            if base is None:
                continue
            events.append(
                PaymentEvent(
                    kind="link",
                    transaction_id=str(tx["transactionId"]),
                    amount_cents=to_cents(base),
                    link_id=payload.get("paymentLinkId"),
                    date_paid=tx.get("datePaid"),
                    external=_external(tx.get("metadata")),
                    raw_type=typ,
                )
            )
        return events
    return []
