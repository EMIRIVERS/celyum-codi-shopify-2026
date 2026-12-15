"""Maquetas fieles de la extensión «Pago con CoDi» (página de gracias).

La extensión solo se renderiza dentro de Shopify. Esta maqueta usa los MISMOS textos
(extensions/codi-pago/locales/es.default.json), el mismo orden y las mismas piezas que
CodiPago.tsx (section, heading, text, phone-field, button, details/summary, qr-code, progress,
banner, spinner) y reproduce su aspecto con CSS. Solo sirve para revisar el diseño.

Uso: PYTHONPATH=<ruta a segno> python scripts/maquetas_extension.py <carpeta_de_salida>
Después captura cada HTML con un navegador (ver docs/AUDITORIA-DISENO.md).
"""
import html, json, pathlib, sys

import segno

RAIZ = pathlib.Path(__file__).resolve().parent.parent
T = json.loads((RAIZ / "extensions/codi-pago/locales/es.default.json").read_text(encoding="utf8"))
SALIDA = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")


def t(k, **r):
    s = T[k]
    for a, b in r.items():
        s = s.replace("{{%s}}" % a, str(b))
    return html.escape(s)


QR = segno.make("0002010102122632...CoDi-1042", error="m").svg_inline(scale=8, border=0, dark="#000", light="#fff")
QR = QR.replace("<svg ", '<svg role="img" aria-label="%s" ' % t("qrEtiqueta", pedido="#1042"), 1)

CSS = """
*{box-sizing:border-box}body{margin:0;font:14px/1.45 -apple-system,'Segoe UI',Inter,system-ui,sans-serif;color:#303030;background:#fafafa}
.pagina{display:grid;grid-template-columns:minmax(0,1fr) 380px;min-height:100vh}
.pagina.m{grid-template-columns:minmax(0,1fr);width:390px;overflow:hidden}.sec,.stack,.ban>div{min-width:0}
.izq{padding:32px 48px 48px 15%;background:#fff}.m .izq{padding:16px}
.der{background:#f5f5f5;border-left:1px solid #e3e3e3;padding:32px 40px}.m .der{display:none}
.marca{font-size:22px;font-weight:600;margin-bottom:24px}
.conf{display:flex;gap:12px;align-items:center;margin-bottom:20px}
.conf .ok{width:44px;height:44px;border:2px solid #303030;border-radius:50%;display:grid;place-items:center;font-size:20px}
.conf small{color:#616161;display:block}.conf b{font-size:20px}
.sec{border:1px solid #cdcdcd;border-radius:8px;padding:16px;display:grid;gap:12px}
.sec>h2{margin:0;font-size:16px;font-weight:650}
.stack{display:grid;gap:12px}.gap0{gap:0}.sub{color:#616161}.peq{font-size:12px}
.monto{font-size:20px;font-weight:700;margin:0}
.btn{display:flex;align-items:center;justify-content:center;min-height:44px;padding:0 16px;border-radius:8px;font-weight:600;border:1px solid #cdcdcd;background:#fff;color:#303030;width:100%}
.btn.p{background:#303030;border-color:#303030;color:#fff}
.campo{border:1px solid #8a8a8a;border-radius:8px;padding:6px 12px;min-height:48px}.campo.err{border-color:#d72c0d;box-shadow:inset 0 0 0 1px #d72c0d}
.campo label{display:block;font-size:12px;color:#616161}.campo span{font-size:15px}
.errtxt{color:#d72c0d;font-size:13px;margin-top:-6px}
.ban{display:flex;gap:10px;border-radius:8px;padding:12px;background:#eaf4ff;border:1px solid #a4d0ff}
.ban.w{background:#fff5ea;border-color:#ffc58b}.ban.s{background:#f0fcf3;border-color:#a3e7b9}.ban.c{background:#fff4f4;border-color:#fdb5ab}
.ban i{font-style:normal;font-size:18px;line-height:1.2}.ban b{display:block;margin-bottom:2px}
.det summary{list-style:none;cursor:pointer;display:flex;justify-content:space-between;align-items:center;min-height:44px;font-weight:600;border-top:1px solid #e3e3e3;padding-top:4px}
.det summary::-webkit-details-marker{display:none}.det summary:after{content:'\\2304';font-size:20px;color:#616161}
.det[open] summary:after{content:'\\2303'}
.qrbox{border:1px solid #cdcdcd;border-radius:12px;padding:16px;max-width:260px;width:100%;background:#fff}.qrbox svg{display:block;width:100%;height:auto}
.prog{height:6px;border-radius:3px;background:#e3e3e3;overflow:hidden}.prog div{height:100%;background:#303030}
.estado{display:flex;gap:8px;align-items:center;color:#616161;font-size:12px}
.sp{width:14px;height:14px;border:2px solid #cdcdcd;border-top-color:#303030;border-radius:50%;flex:none}
.res{display:grid;grid-template-columns:48px 1fr auto;gap:12px;align-items:center}.res .im{width:48px;height:48px;border-radius:8px;background:#e3e3e3}
.tot{display:flex;justify-content:space-between;font-weight:700;font-size:17px;margin-top:20px;border-top:1px solid #dcdcdc;padding-top:16px}
"""


def banner(tono, titulo, cuerpo, extra=""):
    ic = {"": "ⓘ", "w": "⚠", "s": "✓", "c": "⛔"}[tono]
    return f'<div class="ban {tono}" role="status"><i>{ic}</i><div class="stack" style="gap:8px"><div><b>{titulo}</b>{cuerpo}</div>{extra}</div></div>'


def cabecera(vence=True):
    sub = t("pedidoVence", pedido="#1042", tiempo="23:24") if vence else t("pedidoRef", pedido="#1042")
    return f'<div class="stack gap0"><p class="monto">$1,899.00</p><span class="sub">{sub}</span></div>'


ESTADO = f'<div class="estado"><span class="sp"></span><span>{t("esperando")}</span></div>'


def detalles(abierto, con_link=True):
    link = f'<div class="btn">{t("linkBoton")}</div>' if con_link else ""
    return (
        f'<details class="det" {"open" if abierto else ""}><summary>{t("qrTitulo")}</summary><div class="stack" style="padding-top:8px">'
        f'<span class="sub">{t("instrucciones")}</span><div class="qrbox">{QR}</div>'
        f'<div class="prog"><div style="width:78%"></div></div>{link}</div></details>'
    )


def campo(valor="", error=None):
    err = " err" if error else ""
    et = f'<div class="errtxt">{html.escape(error)}</div>' if error else ""
    return f'<div class="campo{err}"><label>{t("celularCampo")}</label><span>{valor or "&nbsp;"}</span></div>{et}'


def bloque(nombre):
    if nombre == "pendiente":
        c = cabecera() + f'<div class="stack">{campo("55 1234 5678")}<div class="btn p">{t("celularBoton")}</div>{detalles(False)}</div>' + ESTADO
    elif nombre == "qr":
        c = cabecera() + f'<div class="stack">{campo()}<div class="btn p">{t("celularBoton")}</div>{detalles(True)}</div>' + ESTADO
    elif nombre == "error-celular":
        c = cabecera() + f'<div class="stack">{campo("55 123", T["celularInvalido"])}<div class="btn p">{t("celularBoton")}</div>{detalles(False)}</div>' + ESTADO
    elif nombre == "enviado":
        c = cabecera() + '<div class="stack">' + banner("", t("celularEnviadoTitulo"), t("celularEnviado", digitos="5678"), f'<div class="btn">{t("otroNumero")}</div>') + detalles(False) + "</div>" + ESTADO
    elif nombre == "vencido":
        c = cabecera(False) + banner("w", t("vencidoTitulo"), "", f'<div class="btn p">{t("nuevoCodigo")}</div>')
    elif nombre == "pagado":
        return f'<div class="sec" style="padding:0;border:0">{banner("s", t("pagadoEnVivoTitulo"), t("pagadoTexto", pedido="#1042", monto="$1,899.00"))}</div>'
    elif nombre == "error":
        return f'<div class="sec" style="padding:0;border:0">{banner("w", t("sinConexionTitulo"), t("sinConexionTexto"), "<div class=btn>" + t("reintentar") + "</div>")}</div>'
    return f'<div class="sec"><h2>{t("titulo")}</h2>{c}</div>'


def pagina(nombre, movil):
    resumen = ('<div class="res"><div class="im"></div><div><b>Lámpara de mármol</b><div class="sub">Cantidad 1</div></div><b>$1,899.00</b></div>'
               '<div class="tot"><span>Total</span><span>$1,899.00 MXN</span></div>')
    return (f'<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>{CSS}</style>'
            f'<div class="pagina {"m" if movil else ""}"><div class="izq"><div class="marca">Casa Norte</div>'
            f'<div class="conf"><div class="ok">✓</div><div><small>Confirmación #1042</small><b>¡Gracias, Ana!</b></div></div>{bloque(nombre)}</div>'
            f'<div class="der">{resumen}</div></div></html>')


for n in ("pendiente", "qr", "error-celular", "enviado", "vencido", "pagado", "error"):
    for movil in (False, True):
        (SALIDA / f"{n}-{'movil' if movil else 'escritorio'}.html").write_text(pagina(n, movil), encoding="utf8")
