# Seguridad

Reporte de vulnerabilidades: correo PENDIENTE (lo define Emi antes de publicar la app). Mientras tanto,
avisa directo al responsable del proyecto en Celyum. No abras un issue público con datos de una tienda.

Qué hace la app por diseño:

- Ningún dato de tarjeta pasa por aquí. El cobro es CoDi (pey) y el pedido se marca pagado solo por webhook
  firmado de pey o por consulta directa a pey.
- Cada endpoint verifica el session token de Shopify y que el recurso sea de esa tienda; la extensión además
  exige ser el comprador del pedido.
- Límite de tasa en consultas y acciones, idempotencia en todos los webhooks y credenciales cifradas con KMS.

Inventario de secretos: `docs/secretos.md`. Auditoría: `docs/AUDITORIA-DISENO.md`.
