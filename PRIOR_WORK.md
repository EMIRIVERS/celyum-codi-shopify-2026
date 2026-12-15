# Trabajo previo y componentes de terceros

La app de CoDi, la extensión y los servicios de conciliación se desarrollaron para el hackatón. Juliette, su tema y el producto Ánfora son previos. Se incluye la guía de integración del tema, sin exportar la tienda ni los datos de clientes. La guía usa narración de ElevenLabs. Se usaron herramientas de IA para desarrollo, pruebas y presentación. Las marcas y los recursos de terceros pertenecen a sus titulares.

## Bibliotecas que corren en producción

| Componente | Versión | Licencia | Uso |
|---|---|---|---|
| `standardwebhooks` (PyPI) | 1.4.2 | MIT | Verificar la firma de los webhooks de pey (SDK oficial recomendado por pey) |
| `PyJWT` | 2.15.1 | MIT | Verificar session tokens de Shopify (HS256) |
| `requests` | 2.34.2 | Apache-2.0 | Llamadas HTTP a pey y a Shopify |
| `boto3` | la del runtime de Lambda | Apache-2.0 | DynamoDB, KMS, Secrets Manager y SQS |
| `@shopify/ui-extensions` | 2026.10.2 | MIT | Tipos y componentes de la extensión de checkout |
| `preact` y `@preact/signals` | 10.x y 2.x | MIT | Render de la extensión (lo que pide Shopify en 2026-10) |
| App Bridge | CDN de Shopify | Términos de Shopify | Panel embebido (`app-bridge.js`: session token, avisos y barra de guardado; la vista es HTML y CSS propios desde el 6-dic) |

## Herramientas de desarrollo y despliegue (no se distribuyen)

| Componente | Versión | Uso |
|---|---|---|
| AWS CDK (`aws-cdk-lib`, `constructs`, CLI `aws-cdk`) | 2.x | Infraestructura como código |
| Shopify CLI | 3.94.1 | Compilar y desplegar la app y la extensión |
| `pytest`, `moto`, `responses` | 8.x, 5.x, 0.25+ | Pruebas del backend con AWS y HTTP simulados |
| TypeScript | 5.9 | Revisión de tipos de la extensión |
| `playwright-core` y `qrcode` (npm) | 1.x | Solo para tomar las capturas de `docs/capturas/`; no están en el repositorio |

## Servicios externos

- **pey** (api.pey.mx): crear QR, push y links de pago; consultar transacciones; webhooks.
- **Shopify Admin GraphQL API 2026-10**: leer pedidos, `orderMarkAsPaid`, `orderUpdate`, `tagsAdd`.
- **AWS**: API Gateway, Lambda, DynamoDB, KMS, Secrets Manager, SQS, EventBridge, CloudWatch y SNS.
