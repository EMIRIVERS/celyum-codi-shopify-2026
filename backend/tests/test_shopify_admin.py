import json
import time
from urllib.parse import parse_qs

import pytest

from codi import aws as codi_aws, store
from codi.shopify_admin import AdminClient, ShopNotAuthorized, get_access_token
from conftest import SHOP
from fakes import FakeShopify, ORDER_GID, install_shop

TOKEN_URL = f"https://{SHOP}/admin/oauth/access_token"


def refresh_response(http, status=200):
    def cb(request):
        params = parse_qs(request.body)
        assert params["grant_type"] == ["refresh_token"]
        assert params["refresh_token"] == ["shprt_viejo"]
        if status != 200:
            return (status, {}, json.dumps({"error": "invalid_grant"}))
        return (200, {}, json.dumps({
            "access_token": "shpat_nuevo", "scope": "read_orders,write_orders",
            "expires_in": 3600, "refresh_token": "shprt_nuevo", "refresh_token_expires_in": 7776000,
        }))
    http.add_callback("POST", TOKEN_URL, callback=cb)


def test_token_vigente_no_se_renueva(aws, http):
    install_shop(access_expires_at=int(time.time()) + 3000)
    assert get_access_token(SHOP) == "shpat_token_de_prueba"


def test_token_por_vencer_se_renueva_y_se_guarda_cifrado(aws, http):
    install_shop(
        access_expires_at=int(time.time()) + 60,
        refresh_token_enc=codi_aws.encrypt("shprt_viejo", SHOP),
        refresh_expires_at=int(time.time()) + 86400,
    )
    refresh_response(http)
    assert get_access_token(SHOP) == "shpat_nuevo"
    profile = store.get_shop(SHOP)
    assert "shpat_nuevo" not in json.dumps(profile)
    assert codi_aws.decrypt(profile["refresh_token_enc"], SHOP) == "shprt_nuevo"
    assert profile["access_expires_at"] > time.time() + 3000


def test_refresh_rechazado_pide_reabrir_la_app(aws, http):
    install_shop(
        access_expires_at=int(time.time()) - 10,
        refresh_token_enc=codi_aws.encrypt("shprt_viejo", SHOP),
        refresh_expires_at=int(time.time()) + 86400,
    )
    refresh_response(http, status=400)
    with pytest.raises(ShopNotAuthorized):
        get_access_token(SHOP)


def test_tienda_desinstalada(aws):
    install_shop(installed=False)
    with pytest.raises(ShopNotAuthorized):
        get_access_token(SHOP)


def test_graphql_usa_version_vigente_y_token(aws, http):
    install_shop()
    shopify = FakeShopify(http)
    order = AdminClient(SHOP).get_order(ORDER_GID)
    assert order["legacyResourceId"] == "5551001"
    assert shopify.tokens == ["shpat_token_de_prueba"]


def test_401_renueva_una_vez(aws, http):
    install_shop(
        access_expires_at=int(time.time()) + 3000,
        refresh_token_enc=codi_aws.encrypt("shprt_viejo", SHOP),
        refresh_expires_at=int(time.time()) + 86400,
    )
    refresh_response(http)
    shopify = FakeShopify(http, fail_with=401)
    with pytest.raises(ShopNotAuthorized):
        AdminClient(SHOP).get_order(ORDER_GID)
    assert shopify.tokens == ["shpat_token_de_prueba", "shpat_nuevo"]


def test_inspeccion_solo_lectura_sin_datos_del_cliente(aws, http, monkeypatch):
    from codi.handlers import reconcile
    from fakes import ORDER_ID

    install_shop()
    shopify = FakeShopify(http)
    charge = {"shop": SHOP, "order_gid": ORDER_GID, "status": "PAGO_RECIBIDO"}
    monkeypatch.setattr(store, "get_charge", lambda *args: charge)
    result = reconcile.handler({"inspect": {"shop": SHOP, "order_id": ORDER_ID}}, None)
    assert result["shopify"] == shopify.order["displayFinancialStatus"]
    assert result["local"] == "PAGO_RECIBIDO"
    assert "note" not in result
    assert not shopify.mutations
    assert "CodiBalance" in http.calls[-1].request.body.decode()
