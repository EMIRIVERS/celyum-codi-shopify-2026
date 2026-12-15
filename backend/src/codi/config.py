"""Configuración leída del entorno de la Lambda (la pone el stack de CDK)."""

from __future__ import annotations

import os
from dataclasses import dataclass

# pey solo tiene producción. No hay modo simulador en este backend.
PEY_BASE_URL = "https://api.pey.mx"

# Versión estable vigente del Admin GraphQL API (oct-2026).
SHOPIFY_API_VERSION = "2026-10"

APP_TAG = "codi-shopify"


@dataclass(frozen=True)
class Settings:
    table_name: str
    kms_key_id: str
    app_secret_arn: str
    shopify_client_id: str
    public_base_url: str
    charge_queue_url: str

    @property
    def pey_webhook_base(self) -> str:
        return f"{self.public_base_url.rstrip('/')}/webhooks/pey"


def get_settings() -> Settings:
    return Settings(
        table_name=os.environ["TABLE_NAME"],
        kms_key_id=os.environ["KMS_KEY_ID"],
        app_secret_arn=os.environ["APP_SECRET_ARN"],
        shopify_client_id=os.environ["SHOPIFY_CLIENT_ID"],
        public_base_url=os.environ.get("PUBLIC_BASE_URL", ""),
        charge_queue_url=os.environ.get("CHARGE_QUEUE_URL", ""),
    )
