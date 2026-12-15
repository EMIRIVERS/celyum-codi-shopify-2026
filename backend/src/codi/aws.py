"""Clientes de AWS perezosos y credenciales de la app de Shopify."""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from functools import lru_cache

import boto3

from .config import get_settings


@lru_cache(maxsize=None)
def client(name: str):
    return boto3.client(name)


@lru_cache(maxsize=None)
def table():
    return boto3.resource("dynamodb").Table(get_settings().table_name)


@dataclass(frozen=True)
class AppCredentials:
    client_id: str
    client_secret: str


@lru_cache(maxsize=1)
def app_credentials() -> AppCredentials:
    """Lee el secreto de la app (client secret de Shopify) de Secrets Manager.

    El secreto es JSON: {"client_secret": "..."}. El client_id viene en el entorno.
    """
    settings = get_settings()
    raw = client("secretsmanager").get_secret_value(SecretId=settings.app_secret_arn)["SecretString"]
    data = json.loads(raw)
    secret = data.get("client_secret", "")
    if not secret or secret.startswith("REEMPLAZAR"):
        raise RuntimeError("El secreto de la app de Shopify no está configurado en Secrets Manager")
    return AppCredentials(client_id=settings.shopify_client_id, client_secret=secret)


def encrypt(plaintext: str, shop: str) -> str:
    """Cifra un valor con la llave KMS del stack, ligado a la tienda (encryption context)."""
    res = client("kms").encrypt(
        KeyId=get_settings().kms_key_id,
        Plaintext=plaintext.encode("utf-8"),
        EncryptionContext={"shop": shop},
    )
    return base64.b64encode(res["CiphertextBlob"]).decode("ascii")


def decrypt(ciphertext: str, shop: str) -> str:
    res = client("kms").decrypt(
        CiphertextBlob=base64.b64decode(ciphertext),
        EncryptionContext={"shop": shop},
    )
    return res["Plaintext"].decode("utf-8")


def reset_caches() -> None:
    """Solo para pruebas: olvida clientes y secretos en caché."""
    client.cache_clear()
    table.cache_clear()
    app_credentials.cache_clear()
