"""Auditoría de seguridad (5-dic-2026): acceso cruzado, webhooks, montos del servidor y límites de tasa.

Cada prueba corresponde a un control del estándar de ciberseguridad de Celyum (CIB-B01 a B18).
"""

import base64
import json
import time
import tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from standardwebhooks.webhooks import Webhook

from codi import aws, charges, store
from codi.handlers import admin, checkout_api, pey_webhooks, shopify_webhooks
from conftest import SHOP
from fakes import CHECKOUT_TOKEN, CUSTOMER_GID, ORDER_GID, ORDER_ID, FakeShopify
from test_handlers import (checkout, estado, http_event, pending, pey, pey_hook, qr_payment, session_token,  # noqa: F401
                           shop, shopify_hook)

OTRA = "otra-tienda.myshopify.com"
OTRO_CLIENTE = "gid://shopify/Customer/999"
RAIZ = Path(__file__).resolve().parents[2]


def instalar_otra_tienda():
    store.put_shop_fields(OTRA, {
        "installed": True,
        "access_token_enc": aws.encrypt("shpat_otra", OTRA),
        "pey_api_key_enc": aws.encrypt("pey_otra", OTRA),
        "pey_webhook_secret_enc": aws.encrypt("whsec_Qm9ycmFkb3JEZVBydWViYTEyMzQ1Njc4", OTRA),
        "hook_id": "hookotra",
        "gateway_name": "CoDi",
    })
    store.put_hook("hookotra", OTRA)


def panel(ruta, metodo="GET", cuerpo=None, token=None, query=None):
    res = admin.handler(http_event(
        ruta, method=metodo, body=json.dumps(cuerpo or {}).encode(),
        headers={"authorization": f"Bearer {token or session_token()}"}, query=query), None)
    return res["statusCode"], json.loads(res["body"])


class TestAccesoCruzadoCheckout:
    """CIB-B01/B03: ningún endpoint de la extensión opera un cobro que no sea del comprador ni de su tienda."""

    def test_token_de_otra_tienda_no_ve_ni_opera_el_cobro(self, pending, pey):
        instalar_otra_tienda()
        token = session_token(sub=CUSTOMER_GID, dest=OTRA)  # mismo cliente y checkout token, otra tienda
        status, data = estado(token=token)
        assert "qr" not in data and data.get("estado") != "PENDIENTE"
        for ruta in ("celular", "link", "nuevo-qr"):
            res = checkout(f"/api/checkout/cobro/{ruta}", "POST", {"pedido": ORDER_GID, "celular": "5598765432"},
                           token=token)
            assert res["statusCode"] in (403, 409), ruta
        assert len(pey.calls("/codi/pn")) == 1  # solo el envío automático de la creación
        assert pey.calls("/payment-link/create") == []
        assert store.get_charge(SHOP, ORDER_ID)["push_count"] == 1

    def test_otro_comprador_no_opera_ningun_endpoint(self, pending, pey):
        token = session_token(sub=OTRO_CLIENTE)
        assert estado(token=token, checkout_token="ctok_ajeno")[0] == 403
        for ruta in ("celular", "link", "nuevo-qr"):
            res = checkout(f"/api/checkout/cobro/{ruta}", "POST", {"pedido": ORDER_GID, "celular": "5598765432"},
                           token=token, checkout_token="ctok_ajeno")
            assert res["statusCode"] == 403, ruta
        assert len(pey.calls("/codi/pn")) == 1

    def test_cliente_ajeno_no_descubre_si_un_pedido_usa_codi(self, shop, http):
        FakeShopify(http, gateway="Transferencia")
        status, _ = estado(token=session_token(sub=OTRO_CLIENTE), checkout_token=None)
        assert status == 403

    def test_el_dueno_del_pedido_si_ve_que_no_aplica(self, shop, http):
        FakeShopify(http, gateway="Transferencia")
        assert estado(token=session_token(sub=CUSTOMER_GID), checkout_token=None) == (200, {"estado": "NO_APLICA"})

    def test_la_pagina_de_exito_no_marca_pagado(self, pending, pey, http):
        shopify = FakeShopify(http)
        store.update_charge(SHOP, ORDER_ID, {"last_checked_at": 0})
        status, data = estado()
        assert (status, data["estado"]) == (200, "PENDIENTE")
        assert shopify.mark_calls == []
        assert store.get_charge(SHOP, ORDER_ID)["status"] == "PENDIENTE"

    def test_el_monto_siempre_es_el_del_servidor(self, pending, pey):
        store.update_charge(SHOP, ORDER_ID, {"push_last_at": 0})
        res = checkout("/api/checkout/cobro/celular", "POST", {
            "pedido": ORDER_GID, "celular": "5598765432", "monto": 1, "montoCentavos": 100, "amount": 0.01})
        assert res["statusCode"] == 200
        ultimo = json.loads(pey.calls("/codi/pn")[-1].request.body)
        assert ultimo["amount"] == 1234.5


class TestAccesoCruzadoPanel:
    """CIB-B01: el panel solo ve y opera cobros de la tienda del session token."""

    def test_otra_tienda_no_lista_ni_consulta_cobros_ajenos(self, pending, pey):
        instalar_otra_tienda()
        token = session_token(dest=OTRA)
        status, data = panel("/api/admin/cobros", token=token)
        assert status == 200 and data["cobros"] == [] and data["resumen"]["total"] == 0
        status, data = panel("/api/admin/cobros/consultar", "POST", {"pedidoId": ORDER_ID}, token=token)
        assert (status, data["resultado"], data["cobro"]) == (200, "SIN_COBRO", None)
        assert pey.calls("/codi/qr") != [] and len(pey.calls("/transaction/codi/qr/" + pending["qr_id"])) == 0

    def test_la_otra_tienda_no_cambia_la_configuracion_de_la_primera(self, shop):
        instalar_otra_tienda()
        antes = store.get_shop(SHOP)["gateway_name"]
        panel("/api/admin/config", "POST", {"metodoPago": "Hackeado"}, token=session_token(dest=OTRA))
        assert store.get_shop(SHOP)["gateway_name"] == antes

    def test_pedido_con_formato_invalido(self, pending):
        for malo in ("1 OR 1=1", "../../PROFILE", "gid://shopify/Order/1", "x" * 80, ""):
            status, data = panel("/api/admin/cobros/consultar", "POST", {"pedidoId": malo})
            assert status == 400, malo

    def test_cursor_de_paginacion_ligado_a_la_tienda(self, pending):
        instalar_otra_tienda()
        # Un cursor con otra forma o de otro tipo de registro se rechaza.
        for malo in ("PROFILE", "CHARGE#abc", "SHOP#otra-tienda.myshopify.com", "CHARGE#1#2"):
            status, _ = panel("/api/admin/cobros", query={"cursor": malo})
            assert status == 400, malo

    def test_sin_permisos_si_shopify_revoco_la_app(self, pending, monkeypatch):
        from codi.shopify_admin import ShopNotAuthorized

        def revocada(shop, order_id):
            raise ShopNotAuthorized(shop)
        monkeypatch.setattr(charges, "reconcile_charge", revocada)
        status, data = panel("/api/admin/cobros/consultar", "POST", {"pedidoId": ORDER_ID})
        assert status == 403 and data["codigo"] == "SIN_PERMISOS"


class TestWebhooksPey:
    def test_evento_viejo_se_rechaza(self, pending, http):
        shopify = FakeShopify(http)
        evento = pey_hook(qr_payment(pending))
        viejo = datetime.now(tz=timezone.utc) - timedelta(minutes=30)
        cuerpo = base64.b64decode(evento["body"])
        evento["headers"]["webhook-timestamp"] = str(int(viejo.timestamp()))
        from conftest import WHSEC
        evento["headers"]["webhook-signature"] = Webhook(WHSEC).sign("msg_1", viejo, cuerpo)
        assert pey_webhooks.handler(evento, None)["statusCode"] == 401
        assert shopify.mark_calls == []
        assert store.get_charge(SHOP, ORDER_ID)["status"] == "PENDIENTE"

    def test_secreto_de_otra_tienda_en_el_hook_de_la_primera(self, pending, http):
        shopify = FakeShopify(http)
        instalar_otra_tienda()
        res = pey_webhooks.handler(
            pey_hook(qr_payment(pending), secret="whsec_Qm9ycmFkb3JEZVBydWViYTEyMzQ1Njc4"), None)
        assert res["statusCode"] == 401
        assert shopify.mark_calls == []

    def test_pago_de_otra_tienda_no_toca_pedidos_de_la_primera(self, pending, http):
        shopify = FakeShopify(http)
        instalar_otra_tienda()
        otra_clave = "whsec_Qm9ycmFkb3JEZVBydWViYTEyMzQ1Njc4"
        res = pey_webhooks.handler(
            pey_hook(qr_payment(pending), secret=otra_clave, hook="hookotra"), None)
        assert res["statusCode"] == 200
        assert json.loads(res["body"])["resultados"] == ["SIN_COBRO"]
        assert shopify.mark_calls == []
        assert store.get_charge(SHOP, ORDER_ID)["status"] == "PENDIENTE"

    def test_el_monto_se_toma_del_pedido_no_de_quien_cobra(self, pending, http):
        shopify = FakeShopify(http)
        pey_webhooks.handler(pey_hook(qr_payment(pending, amount=1.0)), None)
        assert shopify.mark_calls == []
        assert store.get_charge(SHOP, ORDER_ID)["status"] == "REVISAR"


class TestWebhooksShopify:
    TEMAS = ("orders/create", "orders/paid", "orders/cancelled", "app/uninstalled",
             "customers/data_request", "customers/redact", "shop/redact")

    def test_todos_los_temas_exigen_hmac(self, pending):
        for tema in self.TEMAS:
            res = shopify_webhooks.handler(shopify_hook(tema, {"id": int(ORDER_ID)}, secret="secreto_ajeno"), None)
            assert res["statusCode"] == 401, tema
        assert store.get_charge(SHOP, ORDER_ID)["status"] == "PENDIENTE"
        assert store.get_shop(SHOP)["installed"] is True

    def test_privacidad_declarada_en_el_manifiesto(self):
        manifiesto = tomllib.loads((RAIZ / "shopify.app.toml").read_text(encoding="utf8"))
        temas = {t for s in manifiesto["webhooks"]["subscriptions"] for t in s.get("compliance_topics", [])}
        assert temas == {"customers/data_request", "customers/redact", "shop/redact"}

    def test_pago_marcado_en_shopify_dos_veces_es_idempotente(self, pending):
        for _ in range(2):
            shopify_webhooks.handler(shopify_hook("orders/paid", {"id": int(ORDER_ID)}, event_id="evt-paid"), None)
        assert store.get_charge(SHOP, ORDER_ID)["status"] == "PAGADO"


class TestLimitesDeTasa:
    """CIB-B06: creación de cobros y sondeo de estado con límite; excederlo devuelve 429."""

    def test_sondeo_de_estado(self, pending, monkeypatch):
        monkeypatch.setattr(checkout_api, "READ_LIMIT", 3)
        codigos = [estado()[0] for _ in range(5)]
        assert codigos == [200, 200, 200, 429, 429]

    def test_el_limite_cuenta_intentos_con_token_equivocado(self, pending, monkeypatch):
        monkeypatch.setattr(checkout_api, "READ_LIMIT", 3)
        codigos = [estado(checkout_token=f"ctok_adivinado_{i}")[0] for i in range(5)]
        assert codigos == [403, 403, 403, 429, 429]
        assert estado()[0] == 429  # el dueño espera la siguiente ventana

    def test_acciones_de_cobro(self, pending, pey, monkeypatch):
        monkeypatch.setattr(checkout_api, "WRITE_LIMIT", 2)
        codigos = [checkout("/api/checkout/cobro/link", "POST", {"pedido": ORDER_GID})["statusCode"]
                   for _ in range(4)]
        assert codigos[:2] == [200, 200] and codigos[2:] == [429, 429]
        assert len(pey.calls("/payment-link/create")) == 1

    def test_enumeracion_de_pedidos_con_un_mismo_token(self, shop, http, monkeypatch):
        FakeShopify(http)
        monkeypatch.setattr(checkout_api, "BUYER_LIMIT", 3)
        codigos = []
        for i in range(5):
            res = checkout("/api/checkout/cobro", query={"pedido": f"gid://shopify/Order/{ORDER_ID[:-2]}{i:02d}"})
            codigos.append(res["statusCode"])
        assert codigos[-2:] == [429, 429]

    def test_el_limite_se_reinicia_en_la_ventana_siguiente(self, pending, monkeypatch):
        monkeypatch.setattr(checkout_api, "READ_LIMIT", 1)
        assert estado()[0] == 200 and estado()[0] == 429
        real = store.now()
        monkeypatch.setattr(store, "now", lambda: real + 61)
        assert estado()[0] == 200

    def test_panel_consultar_y_guardar(self, pending, pey, http, monkeypatch):
        monkeypatch.setattr(admin, "CONSULTA_LIMIT", 2)
        monkeypatch.setattr(admin, "CONFIG_LIMIT", 2)
        FakeShopify(http)
        consultas = [panel("/api/admin/cobros/consultar", "POST", {"pedidoId": ORDER_ID})[0] for _ in range(3)]
        assert consultas == [200, 200, 429]
        guardados = [panel("/api/admin/config", "POST", {"metodoPago": "CoDi"})[0] for _ in range(3)]
        assert guardados == [200, 200, 429]

    def test_el_limite_de_una_tienda_no_afecta_a_otra(self, pending, monkeypatch):
        instalar_otra_tienda()
        monkeypatch.setattr(admin, "CONFIG_LIMIT", 1)
        assert panel("/api/admin/config", "POST", {"metodoPago": "CoDi"})[0] == 200
        assert panel("/api/admin/config", "POST", {"metodoPago": "CoDi"})[0] == 429
        assert panel("/api/admin/config", "POST", {"metodoPago": "CoDi"}, token=session_token(dest=OTRA))[0] == 200


class TestCabeceras:
    def test_respuestas_con_cabeceras_de_seguridad(self, aws):
        res = admin.handler(http_event("/app", method="GET", query={"shop": SHOP}), None)
        h = res["headers"]
        assert h["X-Content-Type-Options"] == "nosniff"
        assert h["Referrer-Policy"] == "no-referrer"
        assert h["Strict-Transport-Security"].startswith("max-age=")
        csp = h["Content-Security-Policy"]
        assert "frame-ancestors https://admin.shopify.com" in csp and "object-src 'none'" in csp
        assert "base-uri 'none'" in csp
        res = admin.handler(http_event("/api/admin/estado", method="GET"), None)
        assert res["headers"]["X-Content-Type-Options"] == "nosniff"
