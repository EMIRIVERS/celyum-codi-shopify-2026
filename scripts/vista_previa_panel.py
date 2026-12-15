"""Genera HTML del panel con datos de ejemplo (sin App Bridge ni backend) para revisar el diseño.

Uso: backend/.venv/Scripts/python scripts/vista_previa_panel.py <carpeta_de_salida>
Escribe panel, panel-nuevo, panel-vacio, panel-carga, panel-error y panel-sin-permiso (.html).
Solo sirve para capturas; no se despliega.
"""
import sys, json, time
import pathlib
RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "backend" / "src"))
SALIDA = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
from codi.admin_page import render_admin_page
now = int(time.time())
estado_ok = {"urlWebhook": "https://abc123.execute-api.us-east-1.amazonaws.com/webhooks/pey/h_7Kq2mX9", "metodoPago": "CoDi", "vigenciaMinutos": 30, "peyConectado": True, "webhookConectado": True}
estado_nuevo = dict(estado_ok, peyConectado=False, webhookConectado=False)


def cobro(n, monto, estado, hace, folio=None, motivo="", devolver=False, prueba=False):
    return {"pedido": f"#{n}", "pedidoId": str(5551000 + n), "montoCentavos": monto, "estado": estado, "motivo": motivo,
            "creado": now - hace, "pagado": (now - hace + 95) if folio else None, "transactionId": folio,
            "numRef": str(n), "requiereDevolucion": devolver, "prueba": prueba, "pagos": []}


cobros = [
    cobro(1048, 189900, "PENDIENTE", 240),
    cobro(1047, 45050, "PAGADO", 1900, "tx_8f3a21c9"),
    cobro(1046, 1250075, "PAGADO", 7200, "tx_51be07aa"),
    cobro(1045, 99900, "REVISAR", 14400, motivo="Llegó un pago de $900.00 y el pedido es de $999.00", devolver=True),
    cobro(1044, 32850, "PENDIENTE", 19800),
    cobro(1043, 1, "PAGADO", 30000, "tx_0c11d2e4", prueba=True),
    cobro(1042, 214990, "PAGADO", 86400, "tx_9a70be31"),
    cobro(1041, 32000, "CANCELADO", 93600, motivo="Pedido cancelado en Shopify"),
    cobro(1040, 78925, "PAGADO", 126000, "tx_d41e5c02"),
    cobro(1039, 158000, "REVISAR", 172800, motivo="El saldo del pedido cambió a $1,480.00; se recibió $1,580.00"),
    cobro(1038, 61400, "PAGADO", 200000, "tx_6b22f7d8"),
    cobro(1037, 23990, "ERROR", 259200, motivo="Conecta tu cuenta de pey en el panel de la app"),
]
resumen = {"total": len(cobros),
           "cobradoCentavos": sum(c["montoCentavos"] for c in cobros if c["estado"] == "PAGADO"),
           "pendientes": sum(1 for c in cobros if c["estado"] == "PENDIENTE"),
           "revisar": sum(1 for c in cobros if c["estado"] == "REVISAR" or c["requiereDevolucion"])}

VARIANTES = {
    "panel": ("ok", estado_ok, cobros),
    "panel-nuevo": ("ok", estado_nuevo, []),
    "panel-vacio": ("ok", estado_ok, []),
    "panel-carga": ("carga", estado_ok, []),
    "panel-error": ("error", estado_ok, []),
    "panel-sin-permiso": ("permiso", estado_ok, []),
}
for name, (modo, est, cob) in VARIANTES.items():
    stub = """<script>
window.shopify = { toast: { show(t){ console.log("toast", t); } }, saveBar: { hide(){} } };
const DATA = %s, MODO = %s, PAGINA = 8;
const _f = window.fetch.bind(window);
const json = (cuerpo, status = 200) => new Response(JSON.stringify(cuerpo), {status, headers:{"Content-Type":"application/json"}});
window.fetch = async (url, o) => {
  if (!String(url).startsWith("/api/")) return _f(url, o);
  if (MODO === "carga") return new Promise(() => {});
  if (MODO === "error") return json({error: "pey o Shopify no respondieron. Intenta de nuevo."}, 502);
  if (MODO === "permiso") return json({error: "La app perdió el acceso a tu tienda. Ábrela de nuevo desde Shopify.", codigo: "SIN_PERMISOS"}, 403);
  if (url.includes("consultar")) {
    const {pedidoId} = JSON.parse(o.body);
    const c = DATA.cobros.find((x) => x.pedidoId === pedidoId);
    if (c && c.estado === "PENDIENTE") {
      c.estado = "PAGADO"; c.transactionId = "tx_" + pedidoId.slice(-6) + "e1";
      DATA.resumen.cobradoCentavos += c.montoCentavos; DATA.resumen.pendientes -= 1;
      return json({resultado: "PAGADO"});
    }
    return json({resultado: "PENDIENTE"});
  }
  if (!url.includes("cobros")) return json(DATA.estado);
  const cursor = new URL(url, location.href).searchParams.get("cursor");
  const desde = cursor ? DATA.cobros.findIndex((c) => "CHARGE#" + c.pedidoId === cursor) + 1 : 0;
  const pagina = DATA.cobros.slice(desde, desde + PAGINA);
  const hayMas = desde + PAGINA < DATA.cobros.length;
  const cuerpo = {cobros: pagina, siguiente: hayMas ? "CHARGE#" + pagina[pagina.length - 1].pedidoId : null};
  if (!cursor) cuerpo.resumen = DATA.resumen;
  return json(cuerpo);
};
</script>""" % (json.dumps({"estado": est, "cobros": cob, "resumen": dict(resumen) if cob else {"total": 0, "cobradoCentavos": 0, "pendientes": 0, "revisar": 0}}), json.dumps(modo))
    open(SALIDA / (name + ".html"), "w", encoding="utf-8").write(render_admin_page("demo", app_bridge=False, extra_head=stub))
