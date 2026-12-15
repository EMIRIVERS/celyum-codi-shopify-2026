"""Cliente del API de pey (https://api.pey.mx), según pey-openapi.json versión 2026-10-20.

Cada tienda usa SU propia API key: el dinero va directo a la cuenta CoDi del comercio.
"""

from __future__ import annotations

import re

import requests

from .config import PEY_BASE_URL
from .money import cents_to_amount

HTTP_TIMEOUT = 8
CONCEPT_MAX = 40
MIN_EXPIRATION = 360
_PHONE_RE = re.compile(r"^[0-9]{10}$")
_NUMREF_RE = re.compile(r"^[0-9]{1,7}$")


class PeyError(Exception):
    def __init__(self, message: str, status: int | None = None, type_: str | None = None,
                 request_id: str | None = None):
        super().__init__(message)
        self.status = status
        self.type = type_
        self.request_id = request_id

    @property
    def retryable(self) -> bool:
        return self.status is None or self.status == 429 or self.status >= 500


def _clean_metadata(metadata: dict | None) -> dict:
    out: dict = {}
    for key, value in (metadata or {}).items():
        if len(out) >= 50:
            break
        if value is None or isinstance(value, (str, int, float, bool)):
            out[str(key)[:40]] = value[:500] if isinstance(value, str) else value
    return out


def _num_ref(value: str) -> str:
    value = str(value)
    if not _NUMREF_RE.match(value):
        raise ValueError("numRef debe tener de 1 a 7 dígitos")
    return value


class PeyClient:
    def __init__(self, api_key: str, base_url: str = PEY_BASE_URL, session: requests.Session | None = None):
        if not api_key:
            raise ValueError("Falta la API key de pey")
        self._base = base_url.rstrip("/")
        self._http = session or requests.Session()
        self._headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _request(self, method: str, path: str, *, json_body=None, params=None, ok=(200, 201)):
        try:
            resp = self._http.request(
                method,
                f"{self._base}{path}",
                json=json_body,
                params=params,
                headers=self._headers,
                timeout=HTTP_TIMEOUT,
            )
        except requests.RequestException as exc:
            raise PeyError(f"No se pudo contactar a pey: {exc}") from exc
        if resp.status_code in ok:
            return resp.json()
        err = {}
        try:
            err = resp.json().get("error") or {}
        except ValueError:
            pass
        raise PeyError(
            err.get("message") or f"pey respondió {resp.status_code}",
            status=resp.status_code,
            type_=err.get("type"),
            request_id=err.get("requestId"),
        )

    # POST /codi/qr -> 201 {id, qrString, qrImage}
    def create_qr(self, *, amount_cents: int, concept: str, expiration: int, num_ref: str,
                  metadata: dict) -> dict:
        if expiration and expiration < MIN_EXPIRATION:
            raise ValueError("La vigencia mínima del QR es de 360 segundos")
        body = {
            "amount": cents_to_amount(amount_cents),
            "concept": concept[:CONCEPT_MAX],
            "expiration": int(expiration),
            "numRef": _num_ref(num_ref),
            "metadata": _clean_metadata(metadata),
        }
        return self._request("POST", "/codi/qr", json_body=body, ok=(201, 200))

    # POST /codi/pn -> 200 {transactionId, codiId}
    def create_push(self, *, amount_cents: int, phone: str, concept: str, num_ref: str,
                    metadata: dict, expiration: int = MIN_EXPIRATION) -> dict:
        if not _PHONE_RE.match(phone or ""):
            raise ValueError("El teléfono debe tener 10 dígitos")
        if amount_cents <= 0:
            raise ValueError("El monto del cobro debe ser mayor a cero")
        body = {
            "amount": cents_to_amount(amount_cents),
            "phoneNumber": phone,
            "concept": concept[:CONCEPT_MAX],
            "expiration": max(int(expiration), MIN_EXPIRATION),
            "numRef": _num_ref(num_ref),
            "metadata": _clean_metadata(metadata),
        }
        return self._request("POST", "/codi/pn", json_body=body, ok=(200, 201))

    # POST /payment-link/create -> 200 {id, url}
    def create_payment_link(self, *, amount_cents: int, success_url: str, back_url: str,
                            client_reference_id: str, metadata: dict) -> dict:
        body = {
            "amount": cents_to_amount(amount_cents),
            "successUrl": success_url,
            "backUrl": back_url,
            "hasTip": False,
            "clientReferenceId": client_reference_id[:255],
            "metadata": _clean_metadata(metadata),
            "isMultiplePayments": False,
        }
        return self._request("POST", "/payment-link/create", json_body=body, ok=(200, 201))

    # GET /transaction/codi/qr/{id} -> {items: [...], nextToken}
    def get_qr_transactions(self, qr_id: str, max_pages: int = 5) -> list[dict]:
        items: list[dict] = []
        params = None
        for _ in range(max_pages):
            page = self._request("GET", f"/transaction/codi/qr/{qr_id}", params=params, ok=(200,))
            items.extend(page.get("items") or [])
            token = page.get("nextToken")
            if not token:
                break
            params = {"nextToken": token}
        return items

    # GET /transaction/api-key (solo lectura: sirve para comprobar que la API key es válida)
    def check_api_key(self) -> None:
        self._request("GET", "/transaction/api-key", ok=(200,))

    # GET /transaction/{id}
    def get_transaction(self, transaction_id: str) -> dict:
        return self._request("GET", f"/transaction/{transaction_id}", ok=(200,))

    # GET /payment-link/{id}
    def get_payment_link(self, link_id: str) -> dict:
        return self._request("GET", f"/payment-link/{link_id}", ok=(200,))
