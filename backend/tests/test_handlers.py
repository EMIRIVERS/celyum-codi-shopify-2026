import base64
import dataclasses
import hashlib
import hmac
import json
import time
from datetime import datetime, timezone

import boto3
import jwt
import pytest
from standardwebhooks.webhooks import Webhook

from codi import aws as codi_aws
from codi import charges, store
from codi.handlers import admin, charge_worker, checkout_api, pey_webhooks, reconcile, shopify_webhooks
from conftest import CLIENT_ID, CLIENT_SECRET, PEY_KEY, SHOP, WHSEC
from fakes import (CHECKOUT_TOKEN, CUSTOMER_GID, ORDER_GID, ORDER_ID, FakePey, FakeShopify, install_shop,
                   order_payload)


def http_event(path, method="POST", body=b"", headers=None, query=None, path_params=None):
    return {
        "rawPath": path,
        "headers": headers or {},
        "body": base64.b64encode(body).decode(),
        "isBase64Encoded": True,
        "queryStringParameters": query,
        "pathParameters": path_params,
        "requestContext": {"http": {"method": method}, "domainName": "api.ejemplo.test"},
    }


def session_token(sub=None, dest=SHOP):
    now = int(time.time())
    claims = {"dest": dest, "aud": CLIENT_ID, "exp": now + 60, "nbf": now - 1, "iat": now}
    if sub:
        claims["sub"] = sub
    return jwt.encode(claims, CLIENT_SECRET, algorithm="HS256")


def shopify_hook(topic, payload, event_id="evt-1", secret=CLIENT_SECRET):
    body = json.dumps(payload).encode()
    sig = base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()
    return http_event("/webhooks/shopify", body=body, headers={
        "X-Shopify-Topic": topic,
        "X-Shopify-Shop-Domain": SHOP,
        "X-Shopify-Hmac-Sha256": sig,
        "X-Shopify-Event-Id": event_id,
    })


def pey_hook(payload, msg_id="msg_1", secret=WHSEC, hook="hook123"):
    body = json.dumps(payload, separators=(",", ":")).encode()
    ts = datetime.now(tz=timezone.utc)
    return http_event(f"/webhooks/pey/{hook}", body=body, path_params={"hookId": hook}, headers={
        "webhook-id": msg_id,
        "webhook-timestamp": str(int(ts.timestamp())),
        "webhook-signature": Webhook(secret).sign(msg_id, ts, body),
    })


def qr_payment(charge, tx="TX1", amount=1234.5):
    return {
        "type": "codi.qr.payment_received", "amount": amount, "codiQrId": charge["qr_id"],
        "numRef": charge["num_ref"], "transactionId": tx, "datePaid": 1790724818,
        "apiKeyId": "01M3", "bankAccountId": "01JB", "concept": "Pedido #1001",
        "metadata": {"externalMetadata": {"app": "codi-shopify", "shop": SHOP, "orderId": ORDER_ID}},
    }


@pytest.fixture
def shop(aws):
    install_shop()
    return SHOP


@pytest.fixture
def pey(shop, http):
    return FakePey(http)


@pytest.fixture
def pending(pey):
    return charges.ensure_charge(SHOP, charges.order_from_webhook(order_payload(), SHOP))


class TestWebhookPey:
    def test_pago_valido_marca_pagado(self, pending, http):
        shopify = FakeShopify(http)
        res = pey_webhooks.handler(pey_hook(qr_payment(pending)), None)
        assert res["statusCode"] == 200
        assert json.loads(res["body"])["resultados"] == ["PAGADO"]
        assert len(shopify.mark_calls) == 1

    def test_firma_invalida_no_toca_nada(self, pending, http):
        shopify = FakeShopify(http)
        event = pey_hook(qr_payment(pending), secret="whsec_" + base64.b64encode(b"otro-secreto-123").decode())
        res = pey_webhooks.handler(event, None)
        assert res["statusCode"] == 401
        assert shopify.mark_calls == []
        assert store.get_charge(SHOP, ORDER_ID)["status"] == "PENDIENTE"

    def test_webhook_duplicado_por_webhook_id(self, pending, http):
        shopify = FakeShopify(http)
        first = pey_webhooks.handler(pey_hook(qr_payment(pending), msg_id="msg_9"), None)
        second = pey_webhooks.handler(pey_hook(qr_payment(pending), msg_id="msg_9"), None)
        assert first["statusCode"] == second["statusCode"] == 200
        assert json.loads(second["body"])["duplicado"] is True
        assert len(shopify.mark_calls) == 1

    def test_mismo_pago_con_otro_webhook_id(self, pending, http):
        shopify = FakeShopify(http)
        pey_webhooks.handler(pey_hook(qr_payment(pending), msg_id="a"), None)
        res = pey_webhooks.handler(pey_hook(qr_payment(pending), msg_id="b"), None)
        assert json.loads(res["body"])["resultados"] == ["DUPLICADO"]
        assert len(shopify.mark_calls) == 1

    def test_monto_distinto(self, pending, http):
        shopify = FakeShopify(http)
        res = pey_webhooks.handler(pey_hook(qr_payment(pending, amount=1.0)), None)
        assert json.loads(res["body"])["resultados"] == ["MONTO_DISTINTO"]
        assert shopify.mark_calls == []

    def test_hook_desconocido(self, pending):
        assert pey_webhooks.handler(pey_hook(qr_payment(pending), hook="nope"), None)["statusCode"] == 404

    def test_shopify_caido_responde_500_para_reintento(self, pending, http):
        shopify = FakeShopify(http, fail_with=503)
        event = pey_hook(qr_payment(pending), msg_id="m1")
        assert pey_webhooks.handler(event, None)["statusCode"] == 500
        shopify.fail_with = None
        retry = pey_hook(qr_payment(pending), msg_id="m1")
        assert json.loads(pey_webhooks.handler(retry, None)["body"])["resultados"] == ["PAGADO"]


class TestWebhookShopify:
    def test_hmac_invalido(self, shop):
        event = shopify_hook("orders/create", order_payload(), secret="otro-secreto")
        assert shopify_webhooks.handler(event, None)["statusCode"] == 401

    def test_pedido_nuevo_va_a_la_cola_y_el_worker_crea_el_cobro(self, shop, http, aws):
        fake_pey = FakePey(http)
        res = shopify_webhooks.handler(shopify_hook("orders/create", order_payload()), None)
        assert res["statusCode"] == 200
        sqs = boto3.client("sqs")
        msgs = sqs.receive_message(QueueUrl=aws["queue_url"], MaxNumberOfMessages=10)["Messages"]
        assert len(msgs) == 1
        out = charge_worker.handler({"Records": [{"messageId": "1", "body": msgs[0]["Body"]}]}, None)
        assert out == {"batchItemFailures": []}
        assert store.get_charge(SHOP, ORDER_ID)["status"] == "PENDIENTE"
        assert len(fake_pey.calls("/codi/qr")) == 1

    def test_pedido_no_codi_no_se_encola(self, shop, aws):
        payload = order_payload(payment_gateway_names=["Efectivo"])
        shopify_webhooks.handler(shopify_hook("orders/create", payload), None)
        msgs = boto3.client("sqs").receive_message(QueueUrl=aws["queue_url"]).get("Messages", [])
        assert msgs == []

    def test_evento_repetido_se_ignora(self, shop, aws):
        shopify_webhooks.handler(shopify_hook("orders/create", order_payload(), event_id="e1"), None)
        res = shopify_webhooks.handler(shopify_hook("orders/create", order_payload(), event_id="e1"), None)
        assert json.loads(res["body"])["duplicado"] is True
        msgs = boto3.client("sqs").receive_message(QueueUrl=aws["queue_url"], MaxNumberOfMessages=10)["Messages"]
        assert len(msgs) == 1

    def test_worker_reintenta_si_pey_falla(self, pey):
        pey.qr_status = 503
        order = charges.order_from_webhook(order_payload())
        body = json.dumps({"shop": SHOP, "order": dataclasses.asdict(order)})
        out = charge_worker.handler({"Records": [{"messageId": "m1", "body": body}]}, None)
        assert out == {"batchItemFailures": [{"itemIdentifier": "m1"}]}

    def test_desinstalacion_borra_credenciales(self, pending, http):
        res = shopify_webhooks.handler(shopify_hook("app/uninstalled", {"id": 1, "domain": SHOP}), None)
        assert res["statusCode"] == 200
        profile = store.get_shop(SHOP)
        assert profile["installed"] is False
        for field in ("access_token_enc", "refresh_token_enc", "pey_api_key_enc", "pey_webhook_secret_enc"):
            assert field not in profile
        assert store.get_hook_shop("hook123") is None
        assert pey_webhooks.handler(pey_hook(qr_payment(pending)), None)["statusCode"] == 404

    def test_pedido_cancelado(self, pending):
        shopify_webhooks.handler(shopify_hook("orders/cancelled", {"id": int(ORDER_ID)}), None)
        assert store.get_charge(SHOP, ORDER_ID)["status"] == "CANCELADO"

    def test_customers_redact(self, pending):
        payload = {"shop_domain": SHOP, "customer": {"id": 77}, "orders_to_redact": [int(ORDER_ID)]}
        shopify_webhooks.handler(shopify_hook("customers/redact", payload), None)
        charge = store.get_charge(SHOP, ORDER_ID)
        assert "phone_hint" not in charge and "customer_gid" not in charge
        assert charge["amount_cents"] == 123450

    def test_customers_data_request(self, pending):
        payload = {"shop_domain": SHOP, "customer": {"id": 77}, "orders_requested": [int(ORDER_ID)]}
        res = shopify_webhooks.handler(shopify_hook("customers/data_request", payload), None)
        assert res["statusCode"] == 200

    def test_shop_redact_borra_todo(self, pending):
        shopify_webhooks.handler(shopify_hook("shop/redact", {"shop_domain": SHOP}), None)
        assert store.get_shop(SHOP) is None
        assert store.get_charge(SHOP, ORDER_ID) is None
        assert store.get_ref(SHOP, "qr", pending["qr_id"]) is None
        assert store.get_hook_shop("hook123") is None


GUEST = object()


def checkout(path, method="GET", body=None, token=None, query=None, checkout_token=GUEST):
    headers = {"authorization": f"Bearer {token or session_token()}"}
    if checkout_token is GUEST:
        checkout_token = CHECKOUT_TOKEN
    if checkout_token:
        headers["x-checkout-token"] = checkout_token
    return checkout_api.handler(
        http_event(path, method=method, body=json.dumps(body or {}).encode(), headers=headers, query=query), None
    )


def estado(**kwargs):
    res = checkout("/api/checkout/cobro", query={"pedido": ORDER_GID}, **kwargs)
    return res["statusCode"], json.loads(res["body"])


class TestCheckoutApi:
    def test_sin_session_token(self, shop):
        res = checkout_api.handler(http_event("/api/checkout/cobro", method="GET"), None)
        assert res["statusCode"] == 401
        assert res["headers"]["Access-Control-Allow-Origin"] == "*"

    def test_invitado_con_su_checkout_token_ve_el_cobro(self, pending):
        status, data = estado()
        assert status == 200
        assert data["estado"] == "PENDIENTE"
        assert data["qr"] and data["venceEn"] > time.time()

    def test_cliente_con_sesion_ve_su_pedido(self, pending):
        status, data = estado(token=session_token(sub=CUSTOMER_GID), checkout_token=None)
        assert status == 200 and data["estado"] == "PENDIENTE"


class TestCheckoutApiAccesoNegado:
    """Hallazgo IDOR: sin vínculo verificable con el pedido se responde 403 y no se revela nada."""

    def test_sin_sub_ni_secreto(self, pending, http):
        shopify = FakeShopify(http)
        status, data = estado(checkout_token=None)
        assert status == 403
        assert "qr" not in data
        assert shopify.tokens == []

    def test_secreto_incorrecto(self, pending):
        status, data = estado(checkout_token="ctok_de_otra_compra")
        assert status == 403
        assert "qr" not in data

    def test_pedido_de_invitado_sin_secreto_guardado(self, pey):
        payload = order_payload(checkout_token=None, customer=None)
        charges.ensure_charge(SHOP, charges.order_from_webhook(payload, SHOP))
        assert estado()[0] == 403
        assert estado(token=session_token(sub=CUSTOMER_GID), checkout_token=None)[0] == 403

    def test_otro_cliente(self, pending):
        status, _ = estado(token=session_token(sub="gid://shopify/Customer/999"), checkout_token=None)
        assert status == 403

    def test_otro_cliente_con_secreto_incorrecto(self, pending):
        status, _ = estado(token=session_token(sub="gid://shopify/Customer/999"), checkout_token="x")
        assert status == 403

    def test_no_puede_enviar_cobros_ni_pedir_link_ni_qr(self, pending, pey):
        for ruta in ("celular", "link", "nuevo-qr"):
            res = checkout(f"/api/checkout/cobro/{ruta}", "POST",
                           {"pedido": ORDER_GID, "celular": "5598765432"}, checkout_token="malo")
            assert res["statusCode"] == 403, ruta
        assert len(pey.calls("/codi/pn")) == 1  # solo el envío automático al crear el cobro
        assert len(pey.calls("/payment-link/create")) == 0
        res = checkout("/api/checkout/cobro/celular", "POST", {"pedido": ORDER_GID, "celular": "5598765432"},
                       checkout_token=None)
        assert res["statusCode"] == 403

    def test_token_de_otra_tienda(self, pending, http):
        FakeShopify(http)
        status, data = estado(token=session_token(dest="otra-tienda.myshopify.com"))
        assert "qr" not in data


class TestCheckoutApiAntesDelWebhook:
    def test_invitado_espera_al_webhook_sin_crear_nada(self, pey, http):
        FakeShopify(http)
        status, data = estado()
        assert (status, data) == (200, {"estado": "PREPARANDO"})
        assert store.get_charge(SHOP, ORDER_ID) is None
        assert pey.calls("/codi/qr") == []

    def test_cliente_con_sesion_crea_el_cobro_al_momento(self, pey, http):
        FakeShopify(http)
        status, data = estado(token=session_token(sub=CUSTOMER_GID), checkout_token=None)
        assert data["estado"] == "PENDIENTE"
        assert store.get_charge(SHOP, ORDER_ID)["qr_id"]

    def test_otro_cliente_no_puede_crear_el_cobro(self, pey, http):
        FakeShopify(http)
        status, _ = estado(token=session_token(sub="gid://shopify/Customer/999"), checkout_token=None)
        assert status == 403
        assert pey.calls("/codi/qr") == []

    def test_cobro_creado_antes_recibe_el_vinculo_del_webhook(self, pey, http):
        FakeShopify(http)
        estado(token=session_token(sub=CUSTOMER_GID), checkout_token=None)
        assert "buyer_key_hash" not in store.get_charge(SHOP, ORDER_ID)
        charges.ensure_charge(SHOP, charges.order_from_webhook(order_payload(), SHOP))
        assert estado()[0] == 200
        assert len(pey.calls("/codi/qr")) == 1

    def test_pedido_que_no_es_codi(self, shop, http):
        FakeShopify(http, gateway="Transferencia")
        assert estado() == (200, {"estado": "NO_APLICA"})

    def test_pedido_aun_no_existe(self, shop, http):
        shopify = FakeShopify(http)
        shopify.exists = False
        assert estado() == (200, {"estado": "PREPARANDO"})


class TestCheckoutApiAcciones:
    def test_enviar_al_celular(self, pending):
        store.update_charge(SHOP, ORDER_ID, {"push_last_at": 0})
        res = checkout("/api/checkout/cobro/celular", "POST", {"pedido": ORDER_GID, "celular": "55 9876 5432"})
        data = json.loads(res["body"])
        assert res["statusCode"] == 200
        assert data["celular"] == "5432"
        assert data["envios"] == 2

    def test_link_de_pago(self, pending):
        res = checkout("/api/checkout/cobro/link", "POST", {"pedido": ORDER_GID})
        assert json.loads(res["body"])["url"] == "https://pay.pey.mx/LINK1"

    def test_el_secreto_no_se_guarda_en_claro(self, pending):
        assert CHECKOUT_TOKEN not in json.dumps(store.get_charge(SHOP, ORDER_ID))


class TestPanel:
    def test_html_con_app_bridge_y_csp(self, aws):
        res = admin.handler(http_event("/app", method="GET", query={"shop": SHOP}), None)
        assert res["statusCode"] == 200
        assert 'content="test-client-id"' in res["body"]
        assert "app-bridge.js" in res["body"]
        assert f"https://{SHOP}" in res["headers"]["Content-Security-Policy"]

    def test_estado_hace_token_exchange_la_primera_vez(self, aws, http):
        def exchange(request):
            assert "token-exchange" in request.body
            assert "expiring=1" in request.body
            return (200, {}, json.dumps({
                "access_token": "shpat_nuevo", "scope": "read_orders,write_orders", "expires_in": 3600,
                "refresh_token": "shprt_x", "refresh_token_expires_in": 7776000,
            }))
        http.add_callback("POST", f"https://{SHOP}/admin/oauth/access_token", callback=exchange)
        res = admin.handler(http_event("/api/admin/estado", method="GET",
                                       headers={"authorization": f"Bearer {session_token()}"}), None)
        data = json.loads(res["body"])
        assert res["statusCode"] == 200
        assert data["urlWebhook"].startswith("https://api.ejemplo.test/webhooks/pey/")
        assert data["peyConectado"] is False
        hook_id = data["urlWebhook"].rsplit("/", 1)[1]
        assert store.get_hook_shop(hook_id) == SHOP

    def test_guardar_config_valida_la_llave(self, shop, http):
        http.get("https://api.pey.mx/transaction/api-key", json={"items": [], "nextToken": None})
        body = {"apiKey": "llave-nueva", "webhookSecret": WHSEC, "metodoPago": "CoDi", "vigenciaMinutos": 45}
        res = admin.handler(http_event("/api/admin/config", body=json.dumps(body).encode(),
                                       headers={"authorization": f"Bearer {session_token()}"}), None)
        assert res["statusCode"] == 200
        profile = store.get_shop(SHOP)
        assert codi_aws.decrypt(profile["pey_api_key_enc"], SHOP) == "llave-nueva"
        assert profile["qr_minutes"] == 45
        assert "llave-nueva" not in json.dumps(profile)

    def test_llave_rechazada_por_pey(self, shop, http):
        http.get("https://api.pey.mx/transaction/api-key", status=401, json={"message": "Unauthorized"})
        res = admin.handler(http_event("/api/admin/config", body=b'{"apiKey":"mala"}',
                                       headers={"authorization": f"Bearer {session_token()}"}), None)
        assert res["statusCode"] == 400
        assert codi_aws.decrypt(store.get_shop(SHOP)["pey_api_key_enc"], SHOP) == PEY_KEY

    def test_secreto_mal_formado(self, shop):
        res = admin.handler(http_event("/api/admin/config", body=b'{"webhookSecret":"abc"}',
                                       headers={"authorization": f"Bearer {session_token()}"}), None)
        assert res["statusCode"] == 400

    def test_lista_de_cobros(self, pending):
        res = admin.handler(http_event("/api/admin/cobros", method="GET",
                                       headers={"authorization": f"Bearer {session_token()}"}), None)
        [cobro] = json.loads(res["body"])["cobros"]
        assert cobro["estado"] == "PENDIENTE" and cobro["montoCentavos"] == 123450

    def test_sin_sesion(self, aws):
        res = admin.handler(http_event("/api/admin/estado", method="GET"), None)
        assert res["statusCode"] == 401


class TestConciliador:
    def test_marca_pagos_que_no_avisaron(self, pending, pey, http):
        shopify = FakeShopify(http)
        store.update_charge(SHOP, ORDER_ID, {"last_checked_at": 0})
        pey.qr_transactions[pending["qr_id"]] = [
            {"id": "TXR", "status": "PAID", "amount": 1234.5, "datePaid": 1790724818}
        ]
        out = reconcile.handler({}, None)
        assert out == {"revisados": 1, "pagados": 1, "errores": 0}
        assert len(shopify.mark_calls) == 1

    def test_respeta_el_intervalo_minimo(self, pending, pey, http):
        FakeShopify(http)
        store.update_charge(SHOP, ORDER_ID, {"last_checked_at": int(time.time())})
        assert reconcile.handler({}, None)["revisados"] == 0


class TestReinstalacion:
    def test_reinstalar_genera_nueva_url_de_webhook(self, shop, http):
        shopify_webhooks.handler(shopify_hook("app/uninstalled", {"id": 1}), None)
        assert "hook_id" not in store.get_shop(SHOP)

        def exchange(request):
            return (200, {}, json.dumps({"access_token": "shpat_otra_vez", "scope": "read_orders,write_orders",
                                         "expires_in": 3600, "refresh_token": "shprt_y",
                                         "refresh_token_expires_in": 7776000}))
        http.add_callback("POST", f"https://{SHOP}/admin/oauth/access_token", callback=exchange)
        res = admin.handler(http_event("/api/admin/estado", method="GET",
                                       headers={"authorization": f"Bearer {session_token()}"}), None)
        data = json.loads(res["body"])
        hook_id = data["urlWebhook"].rsplit("/", 1)[1]
        assert hook_id != "hook123"
        assert store.get_hook_shop(hook_id) == SHOP
        assert store.get_shop(SHOP)["installed"] is True
        assert data["peyConectado"] is False
