"""Utilidades para eventos de API Gateway HTTP API (payload 2.0)."""

from __future__ import annotations

import base64
import json

CORS_HEADERS = {
    # Las extensiones de checkout corren en un Web Worker con origen nulo.
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Authorization, Content-Type, X-Checkout-Token",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
}


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
}


def raw_body(event: dict) -> bytes:
    body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        return base64.b64decode(body)
    return body.encode("utf-8")


def headers(event: dict) -> dict:
    return {str(k).lower(): v for k, v in (event.get("headers") or {}).items()}


def method(event: dict) -> str:
    return ((event.get("requestContext") or {}).get("http") or {}).get("method", "GET").upper()


def path(event: dict) -> str:
    return event.get("rawPath") or "/"


def query(event: dict, name: str) -> str | None:
    return (event.get("queryStringParameters") or {}).get(name)


def path_param(event: dict, name: str) -> str | None:
    return (event.get("pathParameters") or {}).get(name)


def json_body(event: dict) -> dict:
    try:
        data = json.loads(raw_body(event) or b"{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def bearer(event: dict) -> str | None:
    auth = headers(event).get("authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip() or None
    return None


def respond(status: int, body: dict | None = None, *, cors: bool = False, extra: dict | None = None) -> dict:
    hdrs = {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store", **SECURITY_HEADERS}
    if cors:
        hdrs.update(CORS_HEADERS)
    if extra:
        hdrs.update(extra)
    return {
        "statusCode": status,
        "headers": hdrs,
        "body": json.dumps(body if body is not None else {}, ensure_ascii=False),
    }


def html(status: int, content: str, extra: dict | None = None) -> dict:
    hdrs = {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", **SECURITY_HEADERS}
    if extra:
        hdrs.update(extra)
    return {"statusCode": status, "headers": hdrs, "body": content}


def too_many(*, cors: bool = False, seconds: int = 60) -> dict:
    return respond(429, {"error": "Demasiados intentos. Espera un momento e intenta de nuevo."},
                   cors=cors, extra={"Retry-After": str(seconds)})
