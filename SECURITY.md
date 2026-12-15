# Seguridad

Reporta vulnerabilidades de forma privada al responsable de Celyum. Evita publicar detalles de pedidos, datos de la tienda o llaves. Incluye la versión, los pasos mínimos y el impacto con datos de prueba.

Qué hace la app por diseño:

- Ningún dato de tarjeta pasa por aquí. El cobro es CoDi (pey) y el pedido se marca pagado solo por webhook
  firmado de pey o por consulta directa a pey.
- Cada endpoint verifica el session token de Shopify y que el recurso sea de esa tienda; la extensión además
  exige ser el comprador del pedido.
- Límite de tasa en consultas y acciones, idempotencia en todos los webhooks y credenciales cifradas con KMS.

## Credenciales

La app toma su secreto de AWS Secrets Manager. Las credenciales por tienda se cifran con KMS y contexto de tienda. No incluyas archivos .env, credenciales CLI ni salidas de despliegue en commits o paquetes de soporte. Consulta [Reconstrucción](RECONSTRUCCION.md) para la configuración de una cuenta independiente.
