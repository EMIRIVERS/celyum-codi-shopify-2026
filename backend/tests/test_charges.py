import json
import time

import pytest

from codi import charges, store
from codi.pey import PeyError
from codi.pey_webhook import PaymentEvent
from codi.shopify_admin import ShopifyApiError
from conftest import SHOP
from fakes import ORDER_GID, ORDER_ID, FakePey, FakeShopify, install_shop, order_payload


@pytest.fixture
def shop(aws):
    install_shop()
    return SHOP


def create(payload=None):
    return charges.ensure_charge(SHOP, charges.order_from_webhook(payload or order_payload()))


def qr_event(charge, tx="TX1", amount_cents=None, num_ref=None, qr_id=None):
    return PaymentEvent(
        kind="qr",
        transaction_id=tx,
        amount_cents=amount_cents if amount_cents is not None else charge["amount_cents"],
        num_ref=num_ref or charge["num_ref"],
        qr_id=qr_id or charge["qr_id"],
        date_paid=1790724818,
        external={"shop": SHOP, "orderId": ORDER_ID},
    )


class TestOrderSnapshot:
    def test_desde_webhook(self):
        order = charges.order_from_webhook(order_payload())
        assert order.amount_cents == 123450
        assert order.phone == "5512345678"
        assert order.num_ref == "1001"
        assert charges.is_codi_order(order, "codi")

    def test_metodo_con_acentos_y_mayusculas(self):
        order = charges.order_from_webhook(order_payload(payment_gateway_names=["  CÓDI "]))
        assert charges.is_codi_order(order, "CoDi")

    @pytest.mark.parametrize(
        "raw,expected",
        [("+52 55 1234 5678", "5512345678"), ("+521 55 1234 5678", "5512345678"),
         ("55 1234 5678", "5512345678"), ("+1 415 555 0100", None), ("123", None), (None, None)],
    )
    def test_celular(self, raw, expected):
        assert charges.normalize_phone(raw) == expected


class TestCrearCobro:
    def test_crea_qr_y_manda_push_si_hay_celular(self, shop, http):
        pey = FakePey(http)
        charge = create()
        assert charge["status"] == "PENDIENTE"
        assert charge["qr_id"] == "qr00000001"
        assert charge["qr_expires_at"] > time.time() + 1700
        assert charge["pn_ids"] == ["PNTX1"]
        assert charge["push_count"] == 1
        assert charge["phone_hint"] == "5678"
        qr_body = json.loads(pey.calls("/codi/qr")[0].request.body)
        assert qr_body["amount"] == 1234.5
        assert qr_body["numRef"] == "1001"
        assert qr_body["concept"] == "Pedido #1001"
        assert qr_body["metadata"] == {"app": "codi-shopify", "shop": SHOP, "orderId": ORDER_ID}
        pn_body = json.loads(pey.calls("/codi/pn")[0].request.body)
        assert pn_body["phoneNumber"] == "5512345678"
        assert store.get_ref(SHOP, "qr", "qr00000001") == ORDER_ID
        assert store.get_ref(SHOP, "pn", "PNTX1") == ORDER_ID

    def test_sin_celular_solo_qr(self, shop, http):
        pey = FakePey(http)
        create(order_payload(billing_address={}, customer={}))
        assert len(pey.calls("/codi/pn")) == 0

    def test_pedido_que_no_es_codi(self, shop, http):
        pey = FakePey(http)
        assert create(order_payload(payment_gateway_names=["shopify_payments"])) is None
        assert pey.calls("/codi/qr") == []

    def test_webhook_de_pedido_repetido_crea_un_solo_qr(self, shop, http):
        pey = FakePey(http)
        first = create()
        second = create()
        assert first["qr_id"] == second["qr_id"]
        assert len(pey.calls("/codi/qr")) == 1

    def test_moneda_distinta_a_mxn(self, shop, http):
        pey = FakePey(http)
        charge = create(order_payload(currency="USD"))
        assert charge["status"] == "ERROR"
        assert "MXN" in charge["status_reason"]
        assert pey.calls("/codi/qr") == []

    def test_sin_api_key_de_pey(self, aws, http):
        install_shop(pey_api_key_enc="")
        pey = FakePey(http)
        charge = create()
        assert charge["status"] == "ERROR"
        assert pey.calls("/codi/qr") == []

    def test_pey_caido_se_reintenta(self, shop, http):
        pey = FakePey(http)
        pey.qr_status = 500
        with pytest.raises(PeyError):
            create()
        assert store.get_charge(SHOP, ORDER_ID)["status"] == "ERROR"
        pey.qr_status = 201
        assert create()["status"] == "PENDIENTE"

    def test_pedido_ya_pagado_no_se_cobra(self, shop, http):
        pey = FakePey(http)
        assert create(order_payload(financial_status="paid")) is None
        assert pey.calls("/codi/qr") == []


class TestAplicarPago:
    def test_pago_correcto_marca_pagado_con_nota(self, shop, http):
        FakePey(http)
        shopify = FakeShopify(http, note="Entregar en recepción")
        charge = create()
        assert charges.apply_payment(SHOP, qr_event(charge)) == "PAGADO"
        assert shopify.mark_calls == [
            {"op": "orderMarkAsPaid", "variables": {"input": {"id": ORDER_GID}}}
        ]
        assert "Entregar en recepción" in shopify.order["note"]
        assert "transactionId: TX1" in shopify.order["note"]
        assert "numRef: 1001" in shopify.order["note"]
        saved = store.get_charge(SHOP, ORDER_ID)
        assert saved["status"] == "PAGADO"
        assert saved["paid_transaction_id"] == "TX1"
        assert "gsi1pk" not in saved

    def test_webhook_duplicado_no_marca_dos_veces(self, shop, http):
        FakePey(http)
        shopify = FakeShopify(http)
        charge = create()
        assert charges.apply_payment(SHOP, qr_event(charge)) == "PAGADO"
        assert charges.apply_payment(SHOP, qr_event(charge)) == "DUPLICADO"
        assert len(shopify.mark_calls) == 1

    def test_monto_distinto_no_marca_y_pide_revision(self, shop, http):
        FakePey(http)
        shopify = FakeShopify(http)
        charge = create()
        assert charges.apply_payment(SHOP, qr_event(charge, amount_cents=100)) == "MONTO_DISTINTO"
        assert shopify.mark_calls == []
        saved = store.get_charge(SHOP, ORDER_ID)
        assert saved["status"] == "REVISAR"
        assert saved["needs_refund"] is True
        assert "$1.00 MXN" in saved["status_reason"]

    def test_qr_pagado_dos_veces(self, shop, http):
        FakePey(http)
        shopify = FakeShopify(http)
        charge = create()
        assert charges.apply_payment(SHOP, qr_event(charge, tx="TX1")) == "PAGADO"
        assert charges.apply_payment(SHOP, qr_event(charge, tx="TX2")) == "PAGO_DUPLICADO"
        assert len(shopify.mark_calls) == 1
        saved = store.get_charge(SHOP, ORDER_ID)
        assert saved["status"] == "PAGADO"
        assert saved["paid_transaction_id"] == "TX1"
        assert saved["needs_refund"] is True
        assert [p["result"] for p in saved["payments"]] == ["APLICADO", "PAGO_DUPLICADO"]

    def test_pedido_ya_pagado_en_shopify(self, shop, http):
        FakePey(http)
        charge = create()
        shopify = FakeShopify(http, status="PAID", outstanding="0.0")
        assert charges.apply_payment(SHOP, qr_event(charge)) == "PAGADO"
        assert shopify.mark_calls == []
        saved = store.get_charge(SHOP, ORDER_ID)
        assert saved["status"] == "PAGADO"
        assert saved["status_reason"] == "El pedido ya estaba pagado en Shopify"
        assert "transactionId: TX1" in shopify.order["note"]

    def test_marcado_pagado_a_mano_antes_del_webhook(self, shop, http):
        FakePey(http)
        charge = create()
        charges.on_order_paid_elsewhere(SHOP, ORDER_ID)
        assert store.get_charge(SHOP, ORDER_ID)["status"] == "PAGADO"
        FakeShopify(http, status="PAID", outstanding="0.0")
        assert charges.apply_payment(SHOP, qr_event(charge)) == "PAGADO"
        saved = store.get_charge(SHOP, ORDER_ID)
        assert saved["paid_transaction_id"] == "TX1"
        assert not saved.get("needs_refund")

    def test_saldo_del_pedido_cambio(self, shop, http):
        FakePey(http)
        charge = create()
        shopify = FakeShopify(http, outstanding="1500.00")
        assert charges.apply_payment(SHOP, qr_event(charge)) == "REVISAR"
        assert shopify.mark_calls == []
        assert store.get_charge(SHOP, ORDER_ID)["status"] == "REVISAR"

    def test_qr_de_otro_pedido_no_se_aplica(self, shop, http):
        FakePey(http)
        shopify = FakeShopify(http)
        charge = create()
        assert charges.apply_payment(SHOP, qr_event(charge, qr_id="qr-ajeno")) == "REFERENCIA_DISTINTA"
        assert charges.apply_payment(SHOP, qr_event(charge, tx="TX9", num_ref="999")) == "REFERENCIA_DISTINTA"
        assert shopify.mark_calls == []
        assert store.get_charge(SHOP, ORDER_ID)["status"] == "PENDIENTE"

    def test_numref_con_ceros_a_la_izquierda(self, shop, http):
        FakePey(http)
        FakeShopify(http)
        charge = create()
        assert charges.apply_payment(SHOP, qr_event(charge, num_ref="0001001")) == "PAGADO"

    def test_pago_sin_cobro_conocido(self, shop, http):
        ev = PaymentEvent(kind="qr", transaction_id="TXX", amount_cents=100, qr_id="desconocido")
        assert charges.apply_payment(SHOP, ev) == "SIN_COBRO"

    def test_shopify_caido_se_reintenta_con_el_mismo_evento(self, shop, http):
        FakePey(http)
        charge = create()
        shopify = FakeShopify(http, fail_with=503)
        with pytest.raises(ShopifyApiError):
            charges.apply_payment(SHOP, qr_event(charge))
        assert store.get_charge(SHOP, ORDER_ID)["status"] == "PAGO_RECIBIDO"
        shopify.fail_with = None
        assert charges.apply_payment(SHOP, qr_event(charge)) == "PAGADO"
        assert len(shopify.mark_calls) == 1

    def test_pago_de_pedido_cancelado(self, shop, http):
        FakePey(http)
        shopify = FakeShopify(http)
        charge = create()
        charges.on_order_cancelled(SHOP, ORDER_ID)
        assert charges.apply_payment(SHOP, qr_event(charge)) == "PEDIDO_CANCELADO"
        saved = store.get_charge(SHOP, ORDER_ID)
        assert saved["status"] == "REVISAR"
        assert saved["needs_refund"] is True
        assert shopify.mark_calls == []

    def test_pago_por_push(self, shop, http):
        FakePey(http)
        shopify = FakeShopify(http)
        charge = create()
        ev = PaymentEvent(kind="pn", transaction_id="PNTX1", amount_cents=123450, num_ref="1001")
        assert charges.apply_payment(SHOP, ev) == "PAGADO"
        assert len(shopify.mark_calls) == 1
        assert store.get_charge(SHOP, ORDER_ID)["paid_kind"] == "pn"

    def test_pago_por_link(self, shop, http):
        FakePey(http)
        shopify = FakeShopify(http)
        create()
        assert charges.payment_link(SHOP, ORDER_ID) == "https://pay.pey.mx/LINK1"
        ev = PaymentEvent(kind="link", transaction_id="LTX", amount_cents=123450, link_id="LINK1")
        assert charges.apply_payment(SHOP, ev) == "PAGADO"
        assert len(shopify.mark_calls) == 1


class TestRespaldo:
    def test_consulta_a_pey_si_no_llega_el_webhook(self, shop, http):
        pey = FakePey(http)
        shopify = FakeShopify(http)
        charge = create()
        pey.qr_transactions[charge["qr_id"]] = [
            {"id": "TXPOLL", "status": "PAID", "amount": 1234.5, "datePaid": 1790724818}
        ]
        assert charges.reconcile_charge(SHOP, ORDER_ID) == "PAGADO"
        assert len(shopify.mark_calls) == 1
        assert store.get_charge(SHOP, ORDER_ID)["paid_transaction_id"] == "TXPOLL"

    def test_sin_pagos_sigue_pendiente(self, shop, http):
        FakePey(http)
        FakeShopify(http)
        create()
        assert charges.reconcile_charge(SHOP, ORDER_ID) == "PENDIENTE"

    def test_consulta_reintenta_shopify_pendiente(self, shop, http):
        FakePey(http)
        charge = create()
        shopify = FakeShopify(http, fail_with=500)
        with pytest.raises(ShopifyApiError):
            charges.apply_payment(SHOP, qr_event(charge))
        shopify.fail_with = None
        assert charges.reconcile_charge(SHOP, ORDER_ID) == "PAGADO"

    def test_cobros_abiertos_en_el_indice(self, shop, http):
        FakePey(http)
        create()
        abiertos = store.open_charges(0)
        assert [c["order_id"] for c in abiertos] == [ORDER_ID]


class TestAccionesDelComprador:
    def test_limite_de_envios_al_celular(self, shop, http):
        pey = FakePey(http)
        create()
        store.update_charge(SHOP, ORDER_ID, {"push_last_at": 0})
        charges.send_push(SHOP, ORDER_ID, "5598765432")
        with pytest.raises(charges.ChargeError) as exc:
            charges.send_push(SHOP, ORDER_ID, "5598765432")
        assert exc.value.status == 429
        store.update_charge(SHOP, ORDER_ID, {"push_last_at": 0})
        charges.send_push(SHOP, ORDER_ID, "5598765432")
        store.update_charge(SHOP, ORDER_ID, {"push_last_at": 0})
        with pytest.raises(charges.ChargeError):
            charges.send_push(SHOP, ORDER_ID, "5598765432")
        assert len(pey.calls("/codi/pn")) == 3

    def test_celular_invalido(self, shop, http):
        FakePey(http)
        create()
        with pytest.raises(charges.ChargeError):
            charges.send_push(SHOP, ORDER_ID, "12345")

    def test_nuevo_qr_solo_si_vencio(self, shop, http):
        pey = FakePey(http)
        create()
        charges.renew_qr(SHOP, ORDER_ID)
        assert len(pey.calls("/codi/qr")) == 1
        store.update_charge(SHOP, ORDER_ID, {"qr_expires_at": 1})
        renewed = charges.renew_qr(SHOP, ORDER_ID)
        assert renewed["qr_id"] == "qr00000002"
        assert renewed["qr_ids"] == ["qr00000001", "qr00000002"]

    def test_pago_a_qr_anterior_tambien_cuenta(self, shop, http):
        FakePey(http)
        FakeShopify(http)
        first = create()
        store.update_charge(SHOP, ORDER_ID, {"qr_expires_at": 1})
        charges.renew_qr(SHOP, ORDER_ID)
        assert charges.apply_payment(SHOP, qr_event(first, qr_id="qr00000001")) == "PAGADO"

    def test_vista_del_comprador_sin_datos_personales(self, shop, http):
        FakePey(http)
        view = charges.buyer_view(create())
        assert view["estado"] == "PENDIENTE"
        assert view["celular"] == "5678"
        assert "5512345678" not in json.dumps(view)
        assert view["qr"].startswith("{")


@pytest.mark.parametrize(
    "gid,expected",
    [("gid://shopify/Order/123", "123"), ("gid://shopify/OrderIdentity/456", "456"),
     ("gid://shopify/Customer/1", None), ("123", None), ("", None)],
)
def test_id_del_pedido(gid, expected):
    assert charges.order_id_from_gid(gid) == expected
