import base64
import hashlib
import hmac
import time

import jwt
import pytest

from codi.shopify_auth import (
    SessionTokenError,
    normalize_shop,
    verify_session_token,
    verify_webhook_hmac,
)

SECRET = "shpss_secreto_de_prueba_0123456789abcdef"
CLIENT_ID = "test-client-id"


def sign(body: bytes, secret: str = SECRET) -> str:
    return base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()


class TestWebhookHmac:
    body = b'{"id":820982911946154508,"name":"#1001"}'

    def test_firma_valida(self):
        assert verify_webhook_hmac(self.body, sign(self.body), SECRET)

    def test_cuerpo_alterado(self):
        assert not verify_webhook_hmac(self.body + b" ", sign(self.body), SECRET)

    def test_secreto_distinto(self):
        assert not verify_webhook_hmac(self.body, sign(self.body, "otro"), SECRET)

    @pytest.mark.parametrize("header", [None, "", "no-es-base64!!"])
    def test_encabezado_ausente_o_roto(self, header):
        assert not verify_webhook_hmac(self.body, header, SECRET)


class TestNormalizeShop:
    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("tienda.myshopify.com", "tienda.myshopify.com"),
            ("https://tienda.myshopify.com", "tienda.myshopify.com"),
            ("https://Tienda-1.myshopify.com/admin", "tienda-1.myshopify.com"),
        ],
    )
    def test_dominios_validos(self, raw, expected):
        assert normalize_shop(raw) == expected

    @pytest.mark.parametrize(
        "raw", ["", "evil.com", "tienda.myshopify.com.evil.com", "-x.myshopify.com", None]
    )
    def test_dominios_invalidos(self, raw):
        assert normalize_shop(raw) is None


def make_token(**overrides):
    now = int(time.time())
    claims = {
        "dest": "tienda.myshopify.com",
        "aud": CLIENT_ID,
        "exp": now + 60,
        "nbf": now - 5,
        "iat": now - 5,
        "jti": "abc",
    }
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, SECRET, algorithm="HS256")


class TestSessionToken:
    def test_token_de_checkout_valido(self):
        claims = verify_session_token(make_token(), CLIENT_ID, SECRET)
        assert claims.shop == "tienda.myshopify.com"

    def test_token_del_admin_con_iss(self):
        token = make_token(
            dest="https://tienda.myshopify.com",
            iss="https://tienda.myshopify.com/admin",
            sub="42",
        )
        claims = verify_session_token(token, CLIENT_ID, SECRET)
        assert claims.shop == "tienda.myshopify.com"
        assert claims.sub == "42"

    def test_iss_de_otra_tienda(self):
        token = make_token(
            dest="https://tienda.myshopify.com", iss="https://otra.myshopify.com/admin"
        )
        with pytest.raises(SessionTokenError):
            verify_session_token(token, CLIENT_ID, SECRET)

    def test_audiencia_incorrecta(self):
        with pytest.raises(SessionTokenError):
            verify_session_token(make_token(aud="otra-app"), CLIENT_ID, SECRET)

    def test_vencido(self):
        now = int(time.time())
        with pytest.raises(SessionTokenError):
            verify_session_token(make_token(exp=now - 120, nbf=now - 300), CLIENT_ID, SECRET)

    def test_firma_con_otro_secreto(self):
        token = jwt.encode(
            {"dest": "tienda.myshopify.com", "aud": CLIENT_ID, "exp": int(time.time()) + 60},
            "otro-secreto-que-no-es-el-de-la-app",
            algorithm="HS256",
        )
        with pytest.raises(SessionTokenError):
            verify_session_token(token, CLIENT_ID, SECRET)

    def test_algoritmo_none_rechazado(self):
        token = jwt.encode(
            {"dest": "tienda.myshopify.com", "aud": CLIENT_ID, "exp": int(time.time()) + 60},
            None,
            algorithm="none",
        )
        with pytest.raises(SessionTokenError):
            verify_session_token(token, CLIENT_ID, SECRET)

    def test_dest_que_no_es_tienda(self):
        with pytest.raises(SessionTokenError):
            verify_session_token(make_token(dest="evil.com"), CLIENT_ID, SECRET)

    def test_sin_token(self):
        with pytest.raises(SessionTokenError):
            verify_session_token("", CLIENT_ID, SECRET)
