"""Entorno común de pruebas: AWS simulado con moto y llamadas HTTP simuladas con responses."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import boto3
import pytest
import responses
from moto import mock_aws

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

CLIENT_ID = "test-client-id"
CLIENT_SECRET = "shpss_secreto_de_prueba_0123456789abcdef"
SHOP = "tienda-prueba.myshopify.com"
PEY_KEY = "pey_api_key_de_ejemplo"
WHSEC = "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw"

os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")


@pytest.fixture
def aws(monkeypatch):
    with mock_aws():
        from codi import aws as codi_aws

        ddb = boto3.client("dynamodb")
        ddb.create_table(
            TableName="codi-test",
            BillingMode="PAY_PER_REQUEST",
            AttributeDefinitions=[
                {"AttributeName": "pk", "AttributeType": "S"},
                {"AttributeName": "sk", "AttributeType": "S"},
                {"AttributeName": "gsi1pk", "AttributeType": "S"},
                {"AttributeName": "gsi1sk", "AttributeType": "S"},
            ],
            KeySchema=[
                {"AttributeName": "pk", "KeyType": "HASH"},
                {"AttributeName": "sk", "KeyType": "RANGE"},
            ],
            GlobalSecondaryIndexes=[
                {
                    "IndexName": "gsi1",
                    "KeySchema": [
                        {"AttributeName": "gsi1pk", "KeyType": "HASH"},
                        {"AttributeName": "gsi1sk", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                }
            ],
        )
        key_id = boto3.client("kms").create_key()["KeyMetadata"]["KeyId"]
        secret_arn = boto3.client("secretsmanager").create_secret(
            Name="codi-test-app", SecretString=json.dumps({"client_secret": CLIENT_SECRET})
        )["ARN"]
        queue_url = boto3.client("sqs").create_queue(QueueName="codi-test-cobros")["QueueUrl"]

        monkeypatch.setenv("TABLE_NAME", "codi-test")
        monkeypatch.setenv("KMS_KEY_ID", key_id)
        monkeypatch.setenv("APP_SECRET_ARN", secret_arn)
        monkeypatch.setenv("SHOPIFY_CLIENT_ID", CLIENT_ID)
        monkeypatch.setenv("PUBLIC_BASE_URL", "https://api.ejemplo.test")
        monkeypatch.setenv("CHARGE_QUEUE_URL", queue_url)
        codi_aws.reset_caches()
        yield {"queue_url": queue_url}
        codi_aws.reset_caches()


@pytest.fixture
def http():
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        yield rsps
