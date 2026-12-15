"""Autenticación con Shopify: HMAC de webhooks, session tokens (JWT) y token exchange.

- Webhooks: X-Shopify-Hmac-Sha256 = base64(HMAC-SHA256(client_secret, cuerpo crudo)).
- Session tokens (panel embebido y extensiones de checkout): JWT HS256 firmado con el
  client secret; se validan aud, exp, nbf y que dest (e iss si viene) sean la misma tienda.
- Token exchange: cambia el ID token del panel por un token offline que expira (1 h) con
  refresh token (90 días). Shopify exige tokens offline que expiran desde el 1-ene-2027.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import re
import time
from dataclasses import dataclass
from urllib.parse import urlparse

import jwt
import requests

_SHOP_RE = re.compile(r"^[a-z0-9][a-z0-9-]*\.myshopify\.com$")
_LEEWAY_SECONDS = 10
HTTP_TIMEOUT = 10


class SessionTokenError(Exception):
    pass


class TokenExchangeError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def verify_webhook_hmac(raw_body: bytes, header_value: str | None, client_secret: str) -> bool:
    if not header_value:
        return False
    try:
        received = base64.b64decode(header_value, validate=True)
    except (binascii.Error, ValueError):
        return False
    expected = hmac.new(client_secret.encode("utf-8"), raw_body, hashlib.sha256).digest()
    return hmac.compare_digest(expected, received)


def normalize_shop(value: str | None) -> str | None:
    """Devuelve el dominio *.myshopify.com en minúsculas o None si no es una tienda válida."""
    if not value or not isinstance(value, str):
        return None
    raw = value.strip().lower()
    host = urlparse(raw).hostname if "://" in raw else raw.split("/")[0]
    if host and _SHOP_RE.match(host):
        return host
    return None


@dataclass(frozen=True)
class SessionClaims:
    shop: str
    sub: str | None
    raw: dict


def verify_session_token(token: str | None, client_id: str, client_secret: str) -> SessionClaims:
    if not token:
        raise SessionTokenError("Falta el session token")
    try:
        claims = jwt.decode(
            token,
            client_secret,
            algorithms=["HS256"],
            audience=client_id,
            leeway=_LEEWAY_SECONDS,
            options={"require": ["exp", "aud", "dest"]},
        )
    except jwt.PyJWTError as exc:
        raise SessionTokenError(f"Session token inválido: {exc}") from exc

    shop = normalize_shop(claims.get("dest"))
    if not shop:
        raise SessionTokenError("El token no corresponde a una tienda Shopify")
    iss = claims.get("iss")
    if iss is not None and normalize_shop(iss) != shop:
        raise SessionTokenError("iss y dest no coinciden")
    return SessionClaims(shop=shop, sub=claims.get("sub"), raw=claims)


@dataclass(frozen=True)
class OfflineToken:
    access_token: str
    scope: str
    expires_at: int | None
    refresh_token: str | None
    refresh_expires_at: int | None


def _parse_token_response(resp: requests.Response) -> OfflineToken:
    if resp.status_code != 200:
        raise TokenExchangeError(
            f"Shopify respondió {resp.status_code} al pedir el token", resp.status_code
        )
    data = resp.json()
    now = int(time.time())
    expires_in = data.get("expires_in")
    refresh_in = data.get("refresh_token_expires_in")
    return OfflineToken(
        access_token=data["access_token"],
        scope=data.get("scope", ""),
        expires_at=now + int(expires_in) if expires_in else None,
        refresh_token=data.get("refresh_token"),
        refresh_expires_at=now + int(refresh_in) if refresh_in else None,
    )


def exchange_id_token(shop: str, id_token: str, client_id: str, client_secret: str) -> OfflineToken:
    resp = requests.post(
        f"https://{shop}/admin/oauth/access_token",
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
            "subject_token": id_token,
            "subject_token_type": "urn:ietf:params:oauth:token-type:id_token",
            "requested_token_type": "urn:shopify:params:oauth:token-type:offline-access-token",
            "expiring": "1",
        },
        headers={"Accept": "application/json"},
        timeout=HTTP_TIMEOUT,
    )
    return _parse_token_response(resp)


def refresh_offline_token(
    shop: str, refresh_token: str, client_id: str, client_secret: str
) -> OfflineToken:
    resp = requests.post(
        f"https://{shop}/admin/oauth/access_token",
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        },
        headers={"Accept": "application/json"},
        timeout=HTTP_TIMEOUT,
    )
    return _parse_token_response(resp)
