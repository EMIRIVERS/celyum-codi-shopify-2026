"""UX-28: el panel se revisa como producto real (prueba del lunes 9 a.m.), no como presentación."""

import json
import re

from codi import charges, store
from codi.admin_page import render_admin_page
from codi.handlers import admin
from conftest import SHOP
from test_handlers import http_event, pending, pey, session_token, shop  # noqa: F401

HTML = render_admin_page("cid-prueba")
CUERPO = HTML[HTML.index("<body>"):HTML.index("<script>", HTML.index("<body>"))]


def textos():
    """Todo el texto visible que el HTML estático pinta (sin etiquetas)."""
    return [t.strip() for t in re.findall(r">([^<>]+)<", CUERPO) if t.strip()]


class TestPanelEstatico:
    def test_sin_parrafos_ni_textos_largos(self):
        assert "<s-paragraph" not in CUERPO
        assert len([t for t in re.findall(r"<p[ >]", CUERPO)]) <= 4  # solo líneas de estado y ayuda
        largos = [t for t in textos() if len(t) > 48]
        assert largos == []

    def test_encabezados_cortos(self):
        encabezados = re.findall(r"<h[1-3][^>]*>([^<]+)</h[1-3]>", CUERPO)
        assert encabezados
        for h in encabezados:
            assert len(h.split()) <= 4, h

    def test_sin_copy_de_venta_ni_explicaciones(self):
        for frase in ("Tu tienda ya cobra", "Falta poco", "Cómo lo ven", "Aquí puedes", "al instante",
                      "Confirmación automática", "se guarda cifrada"):
            assert frase not in HTML, frase

    def test_estados_vacio_carga_error_y_sin_permisos(self):
        for id_ in ("v-carga", "v-error", "v-permiso", "sin-cobros", "sin-resultados", "aviso"):
            assert f'id="{id_}"' in CUERPO, id_
        assert "SIN_PERMISOS" not in CUERPO and "err.status === 403" in HTML

    def test_cada_bloque_tiene_una_accion(self):
        for id_ in ("btn-actualizar", "btn-reintentar", "btn-reabrir", "btn-configurar", "btn-copiar", "btn-guardar",
                    "btn-limpiar", "f-PAGADO", "f-PENDIENTE", "f-REVISAR", "buscar"):
            assert f'id="{id_}"' in CUERPO, id_
        assert "shopify://admin/orders" in HTML  # vacío: Ver pedidos; filas: Ver pedido

    def test_tabla_paginada_y_con_busqueda(self):
        assert '<table id="tabla"' in CUERPO and 'id="paginas"' in CUERPO
        assert 'id="btn-anterior"' in CUERPO and 'id="btn-siguiente"' in CUERPO
        assert 'id="buscar" type="search"' in CUERPO

    def test_sin_contenido_inyectado_con_innerhtml(self):
        assert "innerHTML" not in HTML  # los datos del comercio se pintan con textContent


class TestLenguajeVisual:
    """Vista propia (6-dic): App Bridge sigue a cargo de sesión, avisos y barra de guardado."""

    def test_app_bridge_sin_polaris_ni_fuentes_externas(self):
        assert "app-bridge.js" in HTML and "polaris.js" not in HTML
        assert "fonts.googleapis" not in HTML and "@import" not in HTML
        assert '<form id="config"' in CUERPO and "data-save-bar" in CUERPO
        assert "shopify?.toast.show" in HTML and "saveBar" in HTML

    def test_campos_con_etiqueta(self):
        for id_ in re.findall(r'<input[^>]* id="([^"]+)"', CUERPO):
            assert f'for="{id_}"' in CUERPO, id_

    def test_modo_oscuro_claro_y_movimiento_reducido(self):
        assert "prefers-color-scheme: light" in HTML and "prefers-reduced-motion: reduce" in HTML
        assert ":focus-visible" in HTML and "min-height: 44px" in HTML


def lista(token=None, query=None):
    res = admin.handler(http_event("/api/admin/cobros", method="GET",
                                   headers={"authorization": f"Bearer {token or session_token()}"}, query=query), None)
    return res["statusCode"], json.loads(res["body"])


def sembrar(n):
    for i in range(n):
        order_id = str(7000100 + i)
        store.acquire_charge_lock(SHOP, order_id, {"shop": SHOP, "order_id": order_id, "order_name": f"#{1100 + i}",
                                                   "amount_cents": 10000 + i, "num_ref": str(1100 + i)})
        store.update_charge(SHOP, order_id, {"status": "PAGADO" if i % 2 == 0 else "PENDIENTE",
                                             "created_at": 1790000000 + i})


class TestApiDelPanel:
    def test_resumen_en_la_primera_pagina(self, shop):
        sembrar(6)
        status, data = lista()
        assert status == 200
        assert data["resumen"] == {"total": 6, "cobradoCentavos": 10000 + 10002 + 10004, "pendientes": 3, "revisar": 0}

    def test_paginas_sin_repetir_ni_perder_cobros(self, shop, monkeypatch):
        monkeypatch.setattr(admin, "PAGE_SIZE", 4)
        sembrar(10)
        vistos, cursor, paginas = [], None, 0
        while True:
            status, data = lista(query={"cursor": cursor} if cursor else None)
            assert status == 200
            assert ("resumen" in data) == (cursor is None)
            vistos += [c["pedidoId"] for c in data["cobros"]]
            paginas += 1
            cursor = data["siguiente"]
            if not cursor:
                break
        assert paginas == 3 and len(vistos) == len(set(vistos)) == 10
        assert vistos == sorted(vistos, reverse=True)

    def test_pagina_exacta_no_inventa_otra(self, shop, monkeypatch):
        monkeypatch.setattr(admin, "PAGE_SIZE", 4)
        sembrar(4)
        assert lista()[1]["siguiente"] is None

    def test_sin_cobros(self, shop):
        status, data = lista()
        assert data["cobros"] == [] and data["siguiente"] is None and data["resumen"]["total"] == 0
