"""Pruebas del stack de CDK (sin empaquetar el código ni credenciales de AWS)."""

import sys
from pathlib import Path

import aws_cdk as cdk
from aws_cdk.assertions import Match, Template

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from codi_stack import CodiShopifyStack  # noqa: E402


def template() -> Template:
    app = cdk.App(context={"aws:cdk:bundling-stacks": []})
    stack = CodiShopifyStack(app, "Prueba", shopify_client_id="cid-prueba", alert_email="alertas@ejemplo.com")
    return Template.from_stack(stack)


T = template()


def test_lambdas_en_python():
    fns = T.find_resources("AWS::Lambda::Function")
    assert len(fns) == 6
    for fn in fns.values():
        assert fn["Properties"]["Runtime"] == "python3.12"
        assert fn["Properties"]["Architectures"] == ["arm64"]


def test_http_api_y_rutas():
    T.resource_count_is("AWS::ApiGatewayV2::Api", 1)
    keys = {r["Properties"]["RouteKey"] for r in T.find_resources("AWS::ApiGatewayV2::Route").values()}
    assert keys == {
        "POST /webhooks/shopify",
        "POST /webhooks/pey/{hookId}",
        "GET /api/checkout/cobro",
        "POST /api/checkout/cobro/{accion}",
        "GET /app",
        "GET /api/admin/{proxy+}",
        "POST /api/admin/{proxy+}",
    }


def test_dynamodb_cifrada_con_kms_y_ttl():
    T.has_resource_properties("AWS::DynamoDB::Table", {
        "SSESpecification": Match.object_like({"SSEEnabled": True, "SSEType": "KMS"}),
        "PointInTimeRecoverySpecification": {"PointInTimeRecoveryEnabled": True},
        "TimeToLiveSpecification": {"AttributeName": "expires_at_ttl", "Enabled": True},
        "GlobalSecondaryIndexes": [Match.object_like({"IndexName": "gsi1"})],
    })
    T.has_resource_properties("AWS::KMS::Key", {"EnableKeyRotation": True})


def test_cola_con_dlq_y_alarmas():
    T.resource_count_is("AWS::SQS::Queue", 2)
    T.resource_count_is("AWS::CloudWatch::Alarm", 8)
    T.has_resource_properties("AWS::SNS::Subscription", {"Protocol": "email", "Endpoint": "alertas@ejemplo.com"})


def test_conciliador_cada_5_minutos():
    T.has_resource_properties("AWS::Events::Rule", {"ScheduleExpression": "rate(5 minutes)"})


def test_client_id_en_el_entorno():
    T.has_resource_properties("AWS::Lambda::Function", {
        "Environment": {"Variables": Match.object_like({"SHOPIFY_CLIENT_ID": "cid-prueba"})}
    })


def test_ningun_permiso_comodin_en_iam():
    for pol in T.find_resources("AWS::IAM::Policy").values():
        for st in pol["Properties"]["PolicyDocument"]["Statement"]:
            acciones = [st["Action"]] if isinstance(st["Action"], str) else st["Action"]
            assert "*" not in acciones, st
            assert not any(a.endswith(":*") for a in acciones), st


def test_secreto_de_la_app_en_secrets_manager_y_cola_cifrada():
    T.resource_count_is("AWS::SecretsManager::Secret", 1)
    for cola in T.find_resources("AWS::SQS::Queue").values():
        assert cola["Properties"]["SqsManagedSseEnabled"] is True
