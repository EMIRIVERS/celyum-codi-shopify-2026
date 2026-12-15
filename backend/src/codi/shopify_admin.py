"""Cliente del Admin GraphQL API de Shopify con tokens offline que expiran.

El token de acceso dura 1 hora; se renueva con el refresh token (90 días) antes de vencer.
Ambos se guardan cifrados con KMS en DynamoDB.
"""

from __future__ import annotations

import requests

from . import aws, store
from .config import SHOPIFY_API_VERSION
from .shopify_auth import OfflineToken, TokenExchangeError, refresh_offline_token

HTTP_TIMEOUT = 10
REFRESH_MARGIN_SECONDS = 300


class ShopNotAuthorized(Exception):
    """La tienda no tiene un token válido: el comercio debe abrir el panel de la app."""


class ShopifyApiError(Exception):
    def __init__(self, message: str, retryable: bool = True):
        super().__init__(message)
        self.retryable = retryable


def save_offline_token(shop: str, token: OfflineToken) -> None:
    fields = {
        "access_token_enc": aws.encrypt(token.access_token, shop),
        "scope": token.scope,
        "installed": True,
    }
    if token.expires_at:
        fields["access_expires_at"] = token.expires_at
    if token.refresh_token:
        fields["refresh_token_enc"] = aws.encrypt(token.refresh_token, shop)
    if token.refresh_expires_at:
        fields["refresh_expires_at"] = token.refresh_expires_at
    store.put_shop_fields(shop, fields)
    if not token.expires_at:
        store.remove_shop_fields(shop, ["access_expires_at", "refresh_token_enc", "refresh_expires_at"])


def has_usable_token(profile: dict | None) -> bool:
    if not profile or not profile.get("installed") or not profile.get("access_token_enc"):
        return False
    if profile.get("refresh_token_enc"):
        return int(profile.get("refresh_expires_at") or 0) > store.now() + 60
    return True


def get_access_token(shop: str, force_refresh: bool = False) -> str:
    profile = store.get_shop(shop)
    if not profile or not profile.get("installed") or not profile.get("access_token_enc"):
        raise ShopNotAuthorized(shop)
    expires_at = profile.get("access_expires_at")
    needs_refresh = force_refresh or (
        expires_at is not None and int(expires_at) - REFRESH_MARGIN_SECONDS <= store.now()
    )
    if not needs_refresh:
        return aws.decrypt(profile["access_token_enc"], shop)
    if not profile.get("refresh_token_enc"):
        if force_refresh:
            raise ShopNotAuthorized(shop)
        return aws.decrypt(profile["access_token_enc"], shop)
    creds = aws.app_credentials()
    try:
        token = refresh_offline_token(
            shop, aws.decrypt(profile["refresh_token_enc"], shop), creds.client_id, creds.client_secret
        )
    except TokenExchangeError as exc:
        if exc.status in (400, 401):
            raise ShopNotAuthorized(shop) from exc
        raise ShopifyApiError(str(exc)) from exc
    except requests.RequestException as exc:
        raise ShopifyApiError(f"No se pudo renovar el token: {exc}") from exc
    save_offline_token(shop, token)
    return token.access_token


ORDER_FIELDS = """
  id
  legacyResourceId
  name
  note
  test
  phone
  cancelledAt
  currencyCode
  displayFinancialStatus
  canMarkAsPaid
  paymentGatewayNames
  statusPageUrl
  customer { id }
  billingAddress { phone }
  shippingAddress { phone }
  totalOutstandingSet { shopMoney { amount currencyCode } }
"""

ORDER_QUERY = "query CodiOrder($id: ID!) { order(id: $id) {" + ORDER_FIELDS + "} }"

# La conciliación requiere read_orders. Nunca consultar aquí la identidad
# del comprador: sin read_customers Shopify rechaza la consulta completa.
BALANCE_QUERY = """
query CodiBalance($id: ID!) {
  order(id: $id) {
    displayFinancialStatus cancelledAt canMarkAsPaid note
    totalOutstandingSet { shopMoney { amount currencyCode } }
  }
}
"""

MARK_AS_PAID = """
mutation CodiMarkAsPaid($input: OrderMarkAsPaidInput!) {
  orderMarkAsPaid(input: $input) {
    order { id displayFinancialStatus }
    userErrors { field message }
  }
}
"""

ADD_NOTE_AND_TAG = """
mutation CodiNote($input: OrderInput!, $id: ID!, $tags: [String!]!) {
  orderUpdate(input: $input) { userErrors { field message } }
  tagsAdd(id: $id, tags: $tags) { userErrors { field message } }
}
"""


class AdminClient:
    def __init__(self, shop: str, session: requests.Session | None = None):
        self.shop = shop
        self._http = session or requests.Session()

    @property
    def url(self) -> str:
        return f"https://{self.shop}/admin/api/{SHOPIFY_API_VERSION}/graphql.json"

    def _post(self, token: str, query: str, variables: dict) -> requests.Response:
        try:
            return self._http.post(
                self.url,
                json={"query": query, "variables": variables},
                headers={"X-Shopify-Access-Token": token, "Content-Type": "application/json"},
                timeout=HTTP_TIMEOUT,
            )
        except requests.RequestException as exc:
            raise ShopifyApiError(f"No se pudo contactar a Shopify: {exc}") from exc

    def graphql(self, query: str, variables: dict | None = None) -> dict:
        variables = variables or {}
        resp = self._post(get_access_token(self.shop), query, variables)
        if resp.status_code == 401:
            resp = self._post(get_access_token(self.shop, force_refresh=True), query, variables)
            if resp.status_code == 401:
                raise ShopNotAuthorized(self.shop)
        if resp.status_code == 402 or resp.status_code == 404:
            raise ShopifyApiError(f"Shopify respondió {resp.status_code}", retryable=False)
        if resp.status_code != 200:
            raise ShopifyApiError(f"Shopify respondió {resp.status_code}")
        body = resp.json()
        if body.get("errors"):
            msg = "; ".join(str(e.get("message", e)) for e in body["errors"])
            throttled = any(
                (e.get("extensions") or {}).get("code") == "THROTTLED" for e in body["errors"]
            )
            raise ShopifyApiError(f"Error de GraphQL: {msg}", retryable=throttled)
        return body.get("data") or {}

    def get_order(self, order_gid: str) -> dict | None:
        return self.graphql(ORDER_QUERY, {"id": order_gid}).get("order")

    def get_balance(self, order_gid: str) -> dict | None:
        return self.graphql(BALANCE_QUERY, {"id": order_gid}).get("order")

    def mark_as_paid(self, order_gid: str) -> list[dict]:
        data = self.graphql(MARK_AS_PAID, {"input": {"id": order_gid}})
        return (data.get("orderMarkAsPaid") or {}).get("userErrors") or []

    def add_note_and_tag(self, order_gid: str, note: str, tag: str) -> list[dict]:
        data = self.graphql(
            ADD_NOTE_AND_TAG,
            {"input": {"id": order_gid, "note": note}, "id": order_gid, "tags": [tag]},
        )
        errors = []
        for key in ("orderUpdate", "tagsAdd"):
            errors.extend((data.get(key) or {}).get("userErrors") or [])
        return errors
