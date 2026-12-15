"""Stack de CoDi para Shopify: HTTP API + Lambdas en Python + DynamoDB + KMS + SQS + alarmas."""

from __future__ import annotations

from aws_cdk import CfnOutput, Duration, RemovalPolicy, Stack
from aws_cdk import aws_apigatewayv2 as apigw
from aws_cdk import aws_apigatewayv2_integrations as integrations
from aws_cdk import aws_cloudwatch as cloudwatch
from aws_cdk import aws_cloudwatch_actions as cw_actions
from aws_cdk import aws_dynamodb as dynamodb
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_kms as kms
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_lambda_event_sources as sources
from aws_cdk import aws_logs as logs
from aws_cdk import aws_secretsmanager as secretsmanager
from aws_cdk import aws_sns as sns
from aws_cdk import aws_sns_subscriptions as subs
from aws_cdk import aws_sqs as sqs
from constructs import Construct

from bundling import backend_code


class CodiShopifyStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, *, shopify_client_id: str,
                 alert_email: str | None = None, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        key = kms.Key(
            self, "TokensKey",
            alias="alias/codi-shopify-tokens",
            description="Cifra tokens de Shopify y credenciales de pey de cada tienda",
            enable_key_rotation=True,
            removal_policy=RemovalPolicy.RETAIN,
        )

        table = dynamodb.Table(
            self, "Table",
            partition_key=dynamodb.Attribute(name="pk", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="sk", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            time_to_live_attribute="expires_at_ttl",
            point_in_time_recovery_specification=dynamodb.PointInTimeRecoverySpecification(
                point_in_time_recovery_enabled=True
            ),
            encryption=dynamodb.TableEncryption.CUSTOMER_MANAGED,
            encryption_key=key,
            removal_policy=RemovalPolicy.RETAIN,
        )
        table.add_global_secondary_index(
            index_name="gsi1",
            partition_key=dynamodb.Attribute(name="gsi1pk", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="gsi1sk", type=dynamodb.AttributeType.STRING),
        )

        app_secret = secretsmanager.Secret(
            self, "ShopifyAppSecret",
            description="Client secret de la app de Shopify: {\"client_secret\": \"...\"}",
            generate_secret_string=secretsmanager.SecretStringGenerator(
                secret_string_template='{"client_secret": "REEMPLAZAR_CON_EL_CLIENT_SECRET"}',
                generate_string_key="sin_uso",
            ),
        )

        dlq = sqs.Queue(
            self, "ChargesDlq",
            retention_period=Duration.days(14),
            encryption=sqs.QueueEncryption.SQS_MANAGED,
            enforce_ssl=True,
        )
        queue = sqs.Queue(
            self, "ChargesQueue",
            visibility_timeout=Duration.seconds(90),
            encryption=sqs.QueueEncryption.SQS_MANAGED,
            enforce_ssl=True,
            dead_letter_queue=sqs.DeadLetterQueue(queue=dlq, max_receive_count=5),
        )

        code = backend_code()
        env = {
            "TABLE_NAME": table.table_name,
            "KMS_KEY_ID": key.key_arn,
            "APP_SECRET_ARN": app_secret.secret_arn,
            "SHOPIFY_CLIENT_ID": shopify_client_id,
            "CHARGE_QUEUE_URL": queue.queue_url,
        }

        def fn(name: str, handler: str, timeout: int, description: str) -> lambda_.Function:
            log_group = logs.LogGroup(
                self, f"{name}Logs",
                retention=logs.RetentionDays.ONE_MONTH,
                removal_policy=RemovalPolicy.DESTROY,
            )
            function = lambda_.Function(
                self, name,
                runtime=lambda_.Runtime.PYTHON_3_12,
                architecture=lambda_.Architecture.ARM_64,
                code=code,
                handler=handler,
                memory_size=256,
                timeout=Duration.seconds(timeout),
                environment=env,
                description=description,
                log_group=log_group,
                tracing=lambda_.Tracing.ACTIVE,
            )
            table.grant_read_write_data(function)
            key.grant_encrypt_decrypt(function)
            app_secret.grant_read(function)
            return function

        shopify_webhooks = fn("ShopifyWebhooksFn", "codi.handlers.shopify_webhooks.handler", 10,
                              "Webhooks de Shopify: pedidos, desinstalación y privacidad")
        pey_webhooks = fn("PeyWebhooksFn", "codi.handlers.pey_webhooks.handler", 20,
                          "Webhooks de pey: pagos CoDi recibidos")
        checkout_api = fn("CheckoutApiFn", "codi.handlers.checkout_api.handler", 20,
                          "API de las extensiones de la página de gracias y del estado del pedido")
        admin = fn("AdminFn", "codi.handlers.admin.handler", 20, "Panel embebido en el admin de Shopify")
        worker = fn("ChargeWorkerFn", "codi.handlers.charge_worker.handler", 60,
                    "Crea el cobro CoDi (QR y push) de cada pedido nuevo")
        reconcile = fn("ReconcileFn", "codi.handlers.reconcile.handler", 240,
                       "Respaldo: consulta a pey los cobros abiertos")

        queue.grant_send_messages(shopify_webhooks)
        worker.add_event_source(sources.SqsEventSource(
            queue, batch_size=5, report_batch_item_failures=True, max_concurrency=10,
        ))

        events.Rule(
            self, "ReconcileSchedule",
            schedule=events.Schedule.rate(Duration.minutes(5)),
            targets=[targets.LambdaFunction(reconcile)],
        )

        api = apigw.HttpApi(
            self, "HttpApi",
            api_name="codi-shopify",
            description="CoDi para Shopify (pey)",
            cors_preflight=apigw.CorsPreflightOptions(
                allow_origins=["*"],
                allow_headers=["Authorization", "Content-Type", "X-Checkout-Token"],
                allow_methods=[apigw.CorsHttpMethod.GET, apigw.CorsHttpMethod.POST,
                               apigw.CorsHttpMethod.OPTIONS],
                max_age=Duration.hours(1),
            ),
        )
        access_logs = logs.LogGroup(self, "ApiAccessLogs", retention=logs.RetentionDays.ONE_MONTH,
                                    removal_policy=RemovalPolicy.DESTROY)
        stage = api.default_stage.node.default_child
        stage.access_log_settings = apigw.CfnStage.AccessLogSettingsProperty(
            destination_arn=access_logs.log_group_arn,
            format=(
                '{"requestId":"$context.requestId","ip":"$context.identity.sourceIp",'
                '"route":"$context.routeKey","status":"$context.status",'
                '"latency":"$context.responseLatency","error":"$context.integrationErrorMessage"}'
            ),
        )
        stage.default_route_settings = apigw.CfnStage.RouteSettingsProperty(
            throttling_burst_limit=200, throttling_rate_limit=100,
        )

        def route(path: str, methods: list, function: lambda_.Function, name: str) -> None:
            api.add_routes(
                path=path,
                methods=methods,
                integration=integrations.HttpLambdaIntegration(name, function),
            )

        route("/webhooks/shopify", [apigw.HttpMethod.POST], shopify_webhooks, "ShopifyWebhooksInt")
        route("/webhooks/pey/{hookId}", [apigw.HttpMethod.POST], pey_webhooks, "PeyWebhooksInt")
        route("/api/checkout/cobro", [apigw.HttpMethod.GET], checkout_api, "CheckoutGetInt")
        route("/api/checkout/cobro/{accion}", [apigw.HttpMethod.POST], checkout_api, "CheckoutPostInt")
        route("/app", [apigw.HttpMethod.GET], admin, "AdminPageInt")
        route("/api/admin/{proxy+}", [apigw.HttpMethod.GET, apigw.HttpMethod.POST], admin, "AdminApiInt")

        # Alarmas
        topic = sns.Topic(self, "AlertsTopic", display_name="Alertas de CoDi para Shopify")
        if alert_email:
            topic.add_subscription(subs.EmailSubscription(alert_email))
        alarm_action = cw_actions.SnsAction(topic)

        for function in (shopify_webhooks, pey_webhooks, checkout_api, admin, worker, reconcile):
            alarm = function.metric_errors(period=Duration.minutes(5)).create_alarm(
                self, f"{function.node.id}Errors",
                threshold=1,
                evaluation_periods=1,
                treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
                alarm_description=f"Errores en {function.node.id}",
            )
            alarm.add_alarm_action(alarm_action)

        dlq_alarm = dlq.metric_approximate_number_of_messages_visible(period=Duration.minutes(5)).create_alarm(
            self, "ChargesDlqAlarm",
            threshold=1,
            evaluation_periods=1,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
            alarm_description="Pedidos CoDi cuyo cobro no se pudo crear tras 5 intentos",
        )
        dlq_alarm.add_alarm_action(alarm_action)

        api_5xx = cloudwatch.Metric(
            namespace="AWS/ApiGateway",
            metric_name="5xx",
            dimensions_map={"ApiId": api.api_id, "Stage": "$default"},
            statistic="Sum",
            period=Duration.minutes(5),
        ).create_alarm(
            self, "Api5xxAlarm",
            threshold=5,
            evaluation_periods=1,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
            alarm_description="Respuestas 5xx del HTTP API",
        )
        api_5xx.add_alarm_action(alarm_action)

        base = api.api_endpoint
        CfnOutput(self, "ApiUrl", value=base)
        CfnOutput(self, "AppUrl", value=f"{base}/app", description="application_url en shopify.app.toml")
        CfnOutput(self, "ShopifyWebhooksUrl", value=f"{base}/webhooks/shopify")
        CfnOutput(self, "AppSecretArn", value=app_secret.secret_arn,
                  description="Aquí va el client secret de Shopify")
        CfnOutput(self, "TableName", value=table.table_name)
        CfnOutput(self, "AlertsTopicArn", value=topic.topic_arn)
