## Juliette · Shopify Bounty

Juliette permite probar CoDi en Shopify sin cambiar el precio del Ánfora. El visitante elige el mármol e inicia un cobro independiente de un centavo. En el checkout selecciona CoDi debajo de PayPal. La integración concilia la confirmación con el pedido de prueba. El cobro no incluye la pieza.

- [Abrir el recorrido](https://handoff.celyum.com/hackaton/shopify)
- [Ver el video](https://handoff.celyum.com/hackaton/videos/Juliette.mp4)

La infraestructura AWS se define con CDK. La activación en la tienda, el dominio y la configuración de cuentas y secretos se documentan por separado en RECONSTRUCCION.md.

[Componentes y trabajo previo](PRIOR_WORK.md) · [Reconstrucción](RECONSTRUCCION.md)

# CoDi para Shopify

App de Shopify que permite a cualquier tienda cobrar con **CoDi** usando el API de **pey**. El cliente
compra como siempre, elige «CoDi» al pagar y, en la página de gracias, recibe la solicitud de pago en
la app de su banco o escanea un código QR. En cuanto paga, el pedido se marca como pagado en Shopify,
con el folio de pey en la nota, sin que el comercio haga nada.

Entrega de Celyum para el bounty de Shopify de pey, Hackatón México 2026.

![Panel del comercio](docs/capturas/panel-cobros.png)

## Qué hace

**Para el comprador** (extensión de checkout en la página de gracias y en el estado del pedido):

- Acción principal: escribir su celular y recibir el cobro en la app de su banco (push CoDi). Si el
  pedido ya trae teléfono, la solicitud se envía sola.
- Código QR grande para pagar desde otro dispositivo, con cuenta regresiva y barra de vigencia.
- Si el código vence, un botón genera uno nuevo. Como respaldo, un link de pago de pey.
- La página se actualiza sola: cuando el dinero llega, aparece «¡Listo! Recibimos tu pago».

**Para el comercio** (panel embebido en el admin de Shopify):

- Pega su API key de pey (se valida contra pey y se guarda cifrada con KMS).
- Ve la dirección de webhook propia de su tienda y guarda el secreto `whsec_` que le da pey.
- Elige el nombre del método de pago y los minutos de vigencia del código.
- Ve sus cobros: cuánto ha cobrado, qué espera pago, qué hay que revisar, con folio y referencia de
  pey en cada pedido pagado.

**En segundo plano:**

- `orders/create` (HMAC verificado) encola el pedido; un worker crea el QR en pey, manda el push si hay
  celular y guarda todo en DynamoDB.
- El webhook de pey (Standard Webhooks sobre el cuerpo crudo) valida monto y referencia y llama a
  `orderMarkAsPaid`, agrega una nota con `transactionId` y `numRef` y la etiqueta «CoDi pagado».
- Un conciliador cada 5 minutos consulta `GET /transaction/codi/qr/{id}` por si un webhook no llegó.
- `orders/cancelled`, `orders/paid`, `app/uninstalled` y los tres webhooks de privacidad.

## Arquitectura

```
Comprador ──> Extensión (Preact + Polaris) ──session token + X-Checkout-Token──┐
Comercio ───> Panel embebido (App Bridge) ──id token──────────────────────────┤
Shopify ────> orders/create, app/uninstalled, privacidad (HMAC) ──────────────┤
pey ────────> /webhooks/pey/{hookId} (Standard Webhooks) ─────────────────────┤
                                                                               v
                                API Gateway HTTP API ──> 6 Lambdas Python 3.12 (arm64)
                                      │                     │
                    SQS + DLQ (creación de cobros)    EventBridge cada 5 min (conciliador)
                                      │
                DynamoDB (una tabla, cifrada con KMS) · KMS (tokens y llaves por tienda)
                Secrets Manager (client secret de la app) · CloudWatch (logs y 8 alarmas → SNS)
```

| Ruta | Lambda | Para qué |
|---|---|---|
| `POST /webhooks/shopify` | `shopify_webhooks` | Pedidos, desinstalación y privacidad |
| `POST /webhooks/pey/{hookId}` | `pey_webhooks` | Pagos recibidos (QR, push y link) |
| `GET /api/checkout/cobro` · `POST /api/checkout/cobro/{accion}` | `checkout_api` | Extensión del comprador |
| `GET /app` · `/api/admin/*` | `admin` | Panel del comercio |
| SQS | `charge_worker` | Crea el cobro en pey con reintentos |
| EventBridge | `reconcile` | Consulta de respaldo a pey |

Todo se despliega con **AWS CDK** (`infra/`). El código del backend está en `backend/src/codi/` y la
extensión en `extensions/codi-pago/`.

### Datos

Una tabla DynamoDB (`pk`/`sk`): perfil de la tienda (API key y secreto de webhook cifrados con KMS,
con la tienda como contexto de cifrado; token offline de Shopify cifrado), cobros por pedido,
referencias de QR/push/link a pedido, pagos por `transactionId` y eventos ya procesados (con TTL).
Los montos se guardan en centavos enteros; nunca hay flotantes en la base.

### Idempotencia y conciliación

- Cada `webhook-id` de pey y cada `X-Shopify-Event-Id` se procesa una sola vez.
- Cada `transactionId` se registra una sola vez: el mismo pago con otro `webhook-id` no marca dos veces.
- Si el monto no coincide con el saldo del pedido, no se marca: queda «Por revisar» con el aviso de
  devolver el pago. Un segundo pago al mismo QR también queda para devolver.
- Si Shopify falla al marcar, se responde 500 para que pey reintente, y el conciliador lo vuelve a
  intentar. Si el pedido ya estaba pagado o cancelado, no se toca.

### Seguridad

- HMAC de Shopify, firma Standard Webhooks de pey y session tokens (HS256 con el client secret,
  verificando `aud`, `dest`, `exp`, `nbf`).
- **El cobro solo lo ve su comprador.** El session token prueba la tienda, no la persona. Por eso la
  API de la extensión exige además uno de dos vínculos: el `sub` del token igual al cliente del pedido
  (cuenta iniciada) o el checkout token de la compra, que el backend liga al pedido con un HMAC al
  recibir `orders/create`. Sin vínculo responde 403. Un invitado nunca dispara la creación del cobro.
- Token exchange con tokens offline que expiran (`expiring=1`) y se renuevan solos.
- Cada tienda usa su propia API key de pey: el dinero nunca pasa por Celyum.
- Ningún secreto vive en el repositorio; el client secret está en Secrets Manager.

## Por qué un método de pago manual

Las apps de pago nativas de Shopify (Payments Apps API) requieren ser socio de pagos aprobado por
Shopify, un proceso que no cabe en el hackatón y que no está abierto a cualquier desarrollador. La
alternativa oficial para métodos locales es el **método de pago manual**: el comercio lo crea en
Configuración → Pagos con el nombre «CoDi», el pedido queda pendiente de pago y la app lo cobra y lo
marca pagado con `orderMarkAsPaid`.

## Supuestos

1. **Una URL de webhook por tienda.** pey permite un webhook por API key, así que cada tienda recibe
   `/webhooks/pey/{hookId}` con su propio secreto.
2. **El pedido trae `checkout_token` en `orders/create`**, igual que `shopify.checkoutToken` en la extensión.
   Con él se liga al invitado de la página de gracias.
3. **Datos protegidos de clientes.** Leer el teléfono y el cliente del pedido requiere que Shopify
   apruebe el acceso a datos protegidos (nivel 2: teléfono). Sin esa aprobación todo funciona, pero
   el push no sale solo: el comprador escribe su celular.
4. **`bankAccountId` se omite**: pey deposita en la cuenta CoDi ligada a la API key del comercio.
5. **La referencia numérica** (`numRef`) son los últimos 7 dígitos del número de pedido.
6. **Solo MXN.** Un pedido en otra moneda no genera cobro.
7. **Link de pago como respaldo**, sin propina y de un solo pago; su monto se compara contra
   `amountBreakdown.base` para no contar la comisión.
8. **App Bridge sin `integrity`**: Shopify exige cargarlo desde su CDN sin versión fija.
9. **El comercio coloca el bloque** en el editor del checkout (página de gracias) y de cuentas de
   cliente (estado del pedido); Shopify no permite insertarlo sin su acción.

## Estructura

```
shopify.app.toml          configuración de la app (CLI de Shopify)
extensions/codi-pago/     extensión de checkout (Preact + componentes web de Polaris)
backend/src/codi/         lógica y Lambdas en Python
backend/tests/            183 pruebas (pytest + moto + responses)
infra/                    CDK en Python (stack CodiShopify) y 8 pruebas del stack
scripts/configurar.mjs    escribe la URL del backend en la app y la extensión
scripts/vista_previa_panel.py   HTML del panel con datos de ejemplo, para capturas
docs/capturas/            panel real (con datos de ejemplo); en docs/maquetas/ las maquetas de la extensión
docs/videos/              recorrido del panel en escritorio y móvil
```

## Desarrollo

```bash
# Backend (Python 3.11 o 3.12)
cd backend && python -m venv .venv && .venv/Scripts/pip install -r requirements-dev.txt
.venv/Scripts/python -m pytest

# Infraestructura (no necesita credenciales para sintetizar)
cd infra && python -m venv .venv && .venv/Scripts/pip install -r requirements.txt pytest && npm install
.venv/Scripts/python -m pytest -q tests
npx cdk synth          # con el venv de infra activo

# Extensión
npm install && npm run typecheck
```

Pasos para desplegar con las cuentas reales: [PENDIENTES-EMI.md](PENDIENTES-EMI.md).
Texto de la entrega y guion del video: [ENTREGA.md](ENTREGA.md).
Componentes de terceros: [PRIOR_WORK.md](PRIOR_WORK.md).
