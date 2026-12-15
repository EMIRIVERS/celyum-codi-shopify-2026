"""Dobles de prueba: Shopify Admin GraphQL y pey simulados con `responses`."""

from __future__ import annotations

import json
import re

import responses

from conftest import PEY_KEY, SHOP, WHSEC

GRAPHQL_URL = f"https://{SHOP}/admin/api/2026-10/graphql.json"
ORDER_ID = "5551001"
ORDER_GID = f"gid://shopify/Order/{ORDER_ID}"
CHECKOUT_TOKEN = "ctok_del_comprador_9f2c1e"
CUSTOMER_GID = "gid://shopify/Customer/77"


def order_payload(**overrides) -> dict:
    payload = {
        "id": int(ORDER_ID),
        "admin_graphql_api_id": ORDER_GID,
        "name": "#1001",
        "order_number": 1001,
        "total_outstanding": "1234.50",
        "total_price": "1234.50",
        "currency": "MXN",
        "payment_gateway_names": ["CoDi"],
        "financial_status": "pending",
        "cancelled_at": None,
        "phone": None,
        "billing_address": {"phone": "+52 55 1234 5678"},
        "customer": {"admin_graphql_api_id": "gid://shopify/Customer/77"},
        "order_status_url": f"https://{SHOP}/123/orders/abc/authenticate?key=xyz",
        "test": False,
        "checkout_token": CHECKOUT_TOKEN,
    }
    payload.update(overrides)
    return payload


def install_shop(**extra):
    from codi import aws, store

    fields = {
        "installed": True,
        "access_token_enc": aws.encrypt("shpat_token_de_prueba", SHOP),
        "pey_api_key_enc": aws.encrypt(PEY_KEY, SHOP),
        "pey_webhook_secret_enc": aws.encrypt(WHSEC, SHOP),
        "hook_id": "hook123",
        "gateway_name": "CoDi",
        "qr_minutes": 30,
    }
    fields.update(extra)
    store.put_shop_fields(SHOP, fields)
    store.put_hook("hook123", SHOP)


class FakePey:
    """Registra respuestas de pey y cuenta las llamadas por ruta."""

    def __init__(self, rsps: responses.RequestsMock):
        self.rsps = rsps
        self.qr_counter = 0
        self.pn_counter = 0
        self.qr_status = 201
        self.qr_transactions: dict[str, list] = {}
        rsps.add_callback(responses.POST, "https://api.pey.mx/codi/qr", callback=self._qr)
        rsps.add_callback(responses.POST, "https://api.pey.mx/codi/pn", callback=self._pn)
        rsps.add_callback(
            responses.POST, "https://api.pey.mx/payment-link/create", callback=self._link
        )
        rsps.add_callback(
            responses.GET,
            re.compile(r"https://api\.pey\.mx/transaction/codi/qr/[^/?]+"),
            callback=self._qr_tx,
        )
        self.transactions: dict[str, dict] = {}
        rsps.add_callback(
            responses.GET,
            re.compile(r"https://api\.pey\.mx/transaction/[A-Za-z0-9]+$"),
            callback=self._tx,
        )

    def calls(self, path: str) -> list:
        return [c for c in self.rsps.calls if c.request.url.split("?")[0].endswith(path)]

    def _qr(self, request):
        assert request.headers["Authorization"] == f"Bearer {PEY_KEY}"
        if self.qr_status != 201:
            return (self.qr_status, {}, json.dumps({"error": {"message": "falla", "type": "INTERNAL_SERVER_ERROR"}}))
        self.qr_counter += 1
        qr_id = f"qr{self.qr_counter:08d}"
        return (201, {}, json.dumps({"id": qr_id, "qrString": f'{{"TYP":19,"id":"{qr_id}"}}', "qrImage": None}))

    def _pn(self, request):
        self.pn_counter += 1
        return (200, {}, json.dumps({"transactionId": f"PNTX{self.pn_counter}", "codiId": "1" * 20}))

    def _link(self, request):
        return (200, {}, json.dumps({"id": "LINK1", "url": "https://pay.pey.mx/LINK1"}))

    def _tx(self, request):
        tx_id = request.url.rsplit("/", 1)[1]
        tx = self.transactions.get(tx_id, {"id": tx_id, "status": "PENDING", "amount": 0})
        return (200, {}, json.dumps(tx))

    def _qr_tx(self, request):
        qr_id = request.url.split("?")[0].rsplit("/", 1)[1]
        return (200, {}, json.dumps({"items": self.qr_transactions.get(qr_id, []), "nextToken": None}))


class FakeShopify:
    """Admin GraphQL simulado con un pedido en memoria."""

    def __init__(self, rsps: responses.RequestsMock, outstanding="1234.50", status="PENDING",
                 note=None, cancelled=False, fail_with: int | None = None, gateway="CoDi"):
        self.order = {
            "id": ORDER_GID,
            "legacyResourceId": ORDER_ID,
            "name": "#1001",
            "note": note,
            "test": False,
            "phone": None,
            "cancelledAt": "2026-12-06T10:00:00Z" if cancelled else None,
            "currencyCode": "MXN",
            "displayFinancialStatus": status,
            "canMarkAsPaid": status != "PAID",
            "paymentGatewayNames": [gateway],
            "statusPageUrl": f"https://{SHOP}/123/orders/abc/authenticate?key=xyz",
            "customer": {"id": "gid://shopify/Customer/77"},
            "billingAddress": {"phone": "5512345678"},
            "shippingAddress": None,
            "totalOutstandingSet": {"shopMoney": {"amount": outstanding, "currencyCode": "MXN"}},
        }
        self.exists = True
        self.fail_with = fail_with
        self.mutations: list[dict] = []
        self.tokens: list[str] = []
        rsps.add_callback(responses.POST, GRAPHQL_URL, callback=self._graphql)

    def _graphql(self, request):
        self.tokens.append(request.headers.get("X-Shopify-Access-Token"))
        if self.fail_with:
            return (self.fail_with, {}, "{}")
        body = json.loads(request.body)
        query, variables = body["query"], body.get("variables") or {}
        if "CodiBalance" in query:
            assert not any(field in query for field in ("customer", "phone", "Address"))
        if "orderMarkAsPaid" in query:
            self.mutations.append({"op": "orderMarkAsPaid", "variables": variables})
            if self.order["displayFinancialStatus"] == "PAID":
                errors = [{"field": ["id"], "message": "Order cannot be marked as paid."}]
            else:
                errors = []
                self.order["displayFinancialStatus"] = "PAID"
                self.order["canMarkAsPaid"] = False
                self.order["totalOutstandingSet"]["shopMoney"]["amount"] = "0.0"
            return (200, {}, json.dumps({"data": {"orderMarkAsPaid": {"order": {"id": ORDER_GID}, "userErrors": errors}}}))
        if "orderUpdate" in query:
            self.mutations.append({"op": "orderUpdate", "variables": variables})
            self.order["note"] = variables["input"]["note"]
            return (200, {}, json.dumps({"data": {"orderUpdate": {"userErrors": []}, "tagsAdd": {"userErrors": []}}}))
        if "order(id:" in query:
            return (200, {}, json.dumps({"data": {"order": self.order if self.exists else None}}))
        return (400, {}, json.dumps({"errors": [{"message": "consulta inesperada"}]}))

    @property
    def mark_calls(self) -> list:
        return [m for m in self.mutations if m["op"] == "orderMarkAsPaid"]
