#!/usr/bin/env python3
"""Punto de entrada de CDK.

Contexto:
  shopifyClientId  client_id de la app (de shopify.app.toml). Obligatorio para desplegar.
  alertEmail       correo que recibe las alarmas (opcional).
"""

import os
from pathlib import Path
from paquete import empaquetar

import aws_cdk as cdk

from codi_stack import CodiShopifyStack

app = cdk.App()
client_id = app.node.try_get_context("shopifyClientId") or "REEMPLAZAR_CLIENT_ID"
alert_email = app.node.try_get_context("alertEmail")

CodiShopifyStack(
    app,
    "CodiShopify",
    shopify_client_id=client_id,
    alert_email=alert_email,
    description="CoDi para Shopify: cobros CoDi con pey (HackatÃ³n MÃ©xico 2026)",
    env=cdk.Environment(
        account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
        region=os.environ.get("CDK_DEFAULT_REGION", "us-east-1"),
    ),
)
cdk.Tags.of(app).add("proyecto", "codi-shopify")
assembly = app.synth()
empaquetar(Path(assembly.directory) / "shopify.zip", client_id)
