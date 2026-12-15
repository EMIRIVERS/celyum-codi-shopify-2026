import json
from datetime import datetime, timezone

import pytest
import responses
from standardwebhooks.webhooks import Webhook

from codi.money import cents_to_amount, to_cents
from codi.pey import PeyClient, PeyError
from codi.pey_webhook import PeyWebhookError, parse_payment_events, verify_pey_webhook

WHSEC = "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw"

QR_EVENT = {
    "amount": 150,
    "apiKeyId": "01M3QMMR6X9CBVDY1SF3G8QWNW",
    "bankAccountId": "01JBAVWE4NS5TGXHWGMX3KH23Q",
    "codiQrId": "35a13c183a",
    "concept": "Pedido #1001",
    "datePaid": 1790724818,
    "metadata": {
        "clabe": "000000000000000000",
        "bankCode": 40012,
        "accountType": 40,
        "description": "Pedido #1001",
        "trackingKey": "0192191042",
        "externalMetadata": {"shop": "tienda.myshopify.com", "orderId": "1001"},
    },
    "numRef": "1001",
    "transactionId": "01M3QR8H0RH0XBCKYYD242YXNV",
    "type": "codi.qr.payment_received",
}


class TestMoney:
    @pytest.mark.parametrize(
        "raw,cents",
        [("1234.50", 123450), ("0.01", 1), (150, 15000), (0.1 + 0.2, 30), ("10", 1000)],
    )
    def test_to_cents(self, raw, cents):
        assert to_cents(raw) == cents

    def test_cents_to_amount(self):
        assert cents_to_amount(123450) == 1234.5
        assert cents_to_amount(1) == 0.01


class TestPeyClient:
    @responses.activate
    def test_crear_qr_manda_el_cuerpo_del_openapi(self):
        responses.post(
            "https://api.pey.mx/codi/qr",
            status=201,
            json={"id": "35a13c183a", "qrString": "{\"TYP\":19}", "qrImage": None},
        )
        qr = PeyClient("llave").create_qr(
            amount_cents=123450,
            concept="Pedido #1001 de una tienda con nombre muy largo",
            expiration=1800,
            num_ref="1001",
            metadata={"shop": "tienda.myshopify.com", "orderId": "1001"},
        )
        assert qr == {"id": "35a13c183a", "qrString": "{\"TYP\":19}", "qrImage": None}
        req = responses.calls[0].request
        assert req.headers["Authorization"] == "Bearer llave"
        body = json.loads(req.body)
        assert body == {
            "amount": 1234.5,
            "concept": "Pedido #1001 de una tienda con nombre mu",
            "expiration": 1800,
            "numRef": "1001",
            "metadata": {"shop": "tienda.myshopify.com", "orderId": "1001"},
        }
        assert len(body["concept"]) <= 40

    @responses.activate
    def test_crear_push(self):
        responses.post(
            "https://api.pey.mx/codi/pn",
            status=200,
            json={"transactionId": "01TX", "codiId": "12345678901234567890"},
        )
        res = PeyClient("llave").create_push(
            amount_cents=1, phone="5512345678", concept="Pedido #1", num_ref="1", metadata={}
        )
        assert res["transactionId"] == "01TX"
        body = json.loads(responses.calls[0].request.body)
        assert body["phoneNumber"] == "5512345678"
        assert body["amount"] == 0.01
        assert body["expiration"] == 360

    def test_push_rechaza_telefono_invalido(self):
        with pytest.raises(ValueError):
            PeyClient("llave").create_push(
                amount_cents=100, phone="55-1234", concept="x", num_ref="1", metadata={}
            )

    @responses.activate
    def test_error_400_conserva_tipo_y_mensaje(self):
        responses.post(
            "https://api.pey.mx/codi/qr",
            status=400,
            json={"error": {"message": "amount inválido", "type": "INVALID_AMOUNT", "requestId": "r1"}},
        )
        with pytest.raises(PeyError) as exc:
            PeyClient("llave").create_qr(amount_cents=0, concept="x", expiration=0, num_ref="1", metadata={})
        assert exc.value.status == 400
        assert exc.value.type == "INVALID_AMOUNT"
        assert not exc.value.retryable

    @responses.activate
    def test_429_es_reintentable(self):
        responses.get(
            "https://api.pey.mx/transaction/codi/qr/abc",
            status=429,
            json={"error": {"message": "límite", "type": "CALL_LIMIT_REACHED"}},
        )
        with pytest.raises(PeyError) as exc:
            PeyClient("llave").get_qr_transactions("abc")
        assert exc.value.retryable

    @responses.activate
    def test_transacciones_de_qr_pagina(self):
        responses.get(
            "https://api.pey.mx/transaction/codi/qr/abc",
            json={"items": [{"id": "t1", "status": "PAID", "amount": 1}], "nextToken": "n1"},
        )
        responses.get(
            "https://api.pey.mx/transaction/codi/qr/abc?nextToken=n1",
            json={"items": [{"id": "t2", "status": "PENDING", "amount": 1}], "nextToken": None},
        )
        items = PeyClient("llave").get_qr_transactions("abc")
        assert [i["id"] for i in items] == ["t1", "t2"]

    @responses.activate
    def test_link_de_pago(self):
        responses.post(
            "https://api.pey.mx/payment-link/create",
            status=200,
            json={"id": "01LINK", "url": "https://pey.mx/l/01LINK"},
        )
        res = PeyClient("llave").create_payment_link(
            amount_cents=50000,
            success_url="https://tienda.mx/estado",
            back_url="https://tienda.mx/estado",
            client_reference_id="tienda.myshopify.com:1001",
            metadata={"orderId": "1001"},
        )
        assert res["url"].startswith("https://")
        body = json.loads(responses.calls[0].request.body)
        assert body["amount"] == 500.0
        assert body["hasTip"] is False
        assert body["isMultiplePayments"] is False


def signed_headers(body: bytes, msg_id="msg_1", secret=WHSEC):
    ts = datetime.now(tz=timezone.utc)
    sig = Webhook(secret).sign(msg_id, ts, body)
    return {
        "webhook-id": msg_id,
        "webhook-timestamp": str(int(ts.timestamp())),
        "webhook-signature": sig,
    }


class TestPeyWebhookSignature:
    body = json.dumps(QR_EVENT, separators=(",", ":")).encode()

    def test_firma_valida(self):
        payload = verify_pey_webhook(self.body, signed_headers(self.body), WHSEC)
        assert payload["transactionId"] == QR_EVENT["transactionId"]

    def test_firma_invalida(self):
        headers = signed_headers(self.body)
        headers["webhook-signature"] = "v1,AAAA"
        with pytest.raises(PeyWebhookError):
            verify_pey_webhook(self.body, headers, WHSEC)

    def test_body_reserializado_no_pasa(self):
        headers = signed_headers(self.body)
        reserialized = json.dumps(json.loads(self.body), indent=2).encode()
        with pytest.raises(PeyWebhookError):
            verify_pey_webhook(reserialized, headers, WHSEC)

    def test_faltan_encabezados(self):
        with pytest.raises(PeyWebhookError):
            verify_pey_webhook(self.body, {}, WHSEC)

    def test_secreto_de_otra_tienda(self):
        headers = signed_headers(self.body, secret="whsec_" + "QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVo=")
        with pytest.raises(PeyWebhookError):
            verify_pey_webhook(self.body, headers, WHSEC)

    def test_encabezados_con_mayusculas(self):
        headers = {k.title(): v for k, v in signed_headers(self.body).items()}
        assert verify_pey_webhook(self.body, headers, WHSEC)["type"] == "codi.qr.payment_received"


class TestParseEvents:
    def test_qr(self):
        [ev] = parse_payment_events(QR_EVENT)
        assert ev.kind == "qr"
        assert ev.transaction_id == "01M3QR8H0RH0XBCKYYD242YXNV"
        assert ev.amount_cents == 15000
        assert ev.qr_id == "35a13c183a"
        assert ev.num_ref == "1001"
        assert ev.external == {"shop": "tienda.myshopify.com", "orderId": "1001"}

    def test_push(self):
        payload = dict(QR_EVENT, type="codi.pn.payment_received", amount=100)
        payload.pop("codiQrId")
        [ev] = parse_payment_events(payload)
        assert ev.kind == "pn"
        assert ev.amount_cents == 10000
        assert ev.qr_id is None

    def test_link_pagado_suma_base_sin_comision(self):
        payload = {
            "type": "payment_link.status_updated",
            "paymentLinkId": "01LINK",
            "status": "PAID",
            "clientReferenceId": "tienda.myshopify.com:1001",
            "remainingAmount": 0,
            "transactions": [
                {
                    "transactionId": "01TXA",
                    "paymentMethod": "CARD",
                    "datePaid": 1715000000,
                    "amount": 103.5,
                    "amountBreakdown": {"base": 100, "tip": 0, "fee": 3.5},
                    "metadata": {"externalMetadata": {"orderId": "1001"}},
                }
            ],
        }
        [ev] = parse_payment_events(payload)
        assert ev.kind == "link"
        assert ev.link_id == "01LINK"
        assert ev.transaction_id == "01TXA"
        assert ev.amount_cents == 10000

    def test_link_no_pagado_se_ignora(self):
        payload = {"type": "payment_link.status_updated", "paymentLinkId": "x", "status": "PROCESSING", "transactions": []}
        assert parse_payment_events(payload) == []

    def test_tipo_desconocido(self):
        assert parse_payment_events({"type": "otra.cosa"}) == []
