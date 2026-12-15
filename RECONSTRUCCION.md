# Reproducir CoDi para Shopify

## Revisión sin cuenta AWS ni pagos

Se requiere Git, Python 3.11, Node 24 y npm. Ejecuta desde la raíz de un clon limpio. Los comandos descargan dependencias y ejecutan pruebas locales. La verificación desactiva el perfil AWS y no invoca un despliegue.

```sh
python -m venv .venv
# Linux o macOS
. .venv/bin/activate
# En PowerShell usa en su lugar .\.venv\Scripts\Activate.ps1
python -m pip install -c infra/constraints.txt -r infra/requirements.txt -r backend/requirements-dev.txt
npm ci --prefix infra --no-audit --no-fund
python scripts/verificar.py
```

Para repetir solo la síntesis y validación del paquete, usa `python scripts/verificar.py --solo-paquete`. Las plantillas, activos de Lambda y el paquete de tienda quedan en `infra/cdk.out/`. CDK gestiona la infraestructura AWS. El paquete de tienda se instala con las herramientas de la plataforma. Las credenciales, el dominio y las autorizaciones pertenecen al operador. No subas las salidas de una cuenta real al repositorio.

La verificación ejecuta 184 pruebas del backend y ocho de infraestructura. Comprueba seis funciones Python 3.12, HTTP API y una tabla DynamoDB. Extrae `shopify.zip` en un directorio temporal, configura una URL de ejemplo, instala las dependencias de la extensión y ejecuta TypeScript. El tema comercial completo de Juliette y sus datos no forman parte de la app.

## Publicación con cuentas propias

Los siguientes pasos pueden consumir recursos facturables. Requieren una cuenta AWS de destino con CDK bootstrap, credenciales del operador, una app propia de Shopify y una tienda autorizada. Usa una cuenta o región de prueba aislada. No reutilices identificadores de Juliette.

1. Activa el entorno anterior. Define `AWS_DEFAULT_REGION` y `SHOPIFY_CLIENT_ID` para esa app. Ejecuta desde la raíz con una shell POSIX.

```sh
: "${SHOPIFY_CLIENT_ID:?Falta el identificador público de la app}"
: "${AWS_DEFAULT_REGION:?Falta la región}"
cd infra
npx cdk diff CodiShopify -c shopifyClientId="$SHOPIFY_CLIENT_ID"
npx cdk deploy CodiShopify -c shopifyClientId="$SHOPIFY_CLIENT_ID" --outputs-file cdk-outputs.json
cd ..
```

2. En AWS Secrets Manager configura `client_secret` en el JSON de `AppSecretArn`. Conserva los demás campos. No pases el secreto como contexto CDK.
3. Descomprime `infra/cdk.out/shopify.zip` en un directorio vacío. En ese directorio ejecuta `npm ci` y `node scripts/configurar.mjs URL`, sustituyendo URL por el valor HTTPS de `CodiShopify.ApiUrl`. El script escribe la dirección de la app, redirecciones, webhooks y el backend de la extensión.
4. Usa Shopify CLI con la organización correcta. Verifica el identificador, handle y UID de la extensión para la nueva app. Valida con `shopify app config validate`, compila con `shopify app build` y publica con `shopify app deploy`. Revisa la versión y los permisos antes de liberarla. El archivo de referencia alternativo del repositorio no se usa en el paquete.
5. Instala la app desde Shopify. Configura el método manual **CoDi** en la tienda en MXN. Agrega el bloque de pago a Gracias y Estado del pedido. El comercio debe conceder acceso a pedidos. La conciliación solo consulta datos financieros, cancelación y nota. La identificación del comprador en el checkout depende del webhook y de sus permisos.
6. Abre la app, guarda la llave de pey y registra en pey la URL de webhook que muestra la app. Configura el secreto de firma en el panel. El recorrido de Juliette es material adicional para su tema y no reemplaza la extensión.

## Verificación de incidencias

El conciliador de AWS admite una invocación IAM de solo consulta con `{"inspect":{"shop":"tu-tienda.myshopify.com","order_id":"ID_NUMERICO"}}`. Usa un pedido existente vinculado a la app. Contrasta el estado local, estado financiero y saldo. No expone una ruta pública. Si la app indica PAGO_RECIBIDO pero el pedido sigue pendiente, revisa el importe y la moneda antes de reintentar la conciliación desde el panel. Nunca crees un segundo cobro para resolver esa diferencia.

Se probó el backend en la infraestructura existente. Quedan fuera de la prueba local la creación de una cuenta AWS nueva, la autorización de una tienda distinta y los pagos bancarios.
