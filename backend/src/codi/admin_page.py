"""HTML del panel embebido: App Bridge desde el CDN de Shopify y la vista con HTML y CSS propios.

Shopify exige cargar app-bridge.js sin versión fija desde su CDN (se actualiza solo), por eso no
lleva atributo integrity. App Bridge pone el session token en cada `fetch` al propio backend, muestra
los avisos (`shopify.toast`) y la barra de guardado del formulario `data-save-bar`.

Lenguaje visual (6-dic): oscuro casi negro con luz arena en diagonal, vidrio, píldoras y cifras grandes;
claro en hueso cálido si el sistema lo pide. Fuentes del sistema: la CSP no se toca y no se agrega ruta.
"""

from __future__ import annotations

import base64
import html
from pathlib import Path

_HEAD = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="shopify-api-key" content="__CLIENT_ID__">
<meta name="color-scheme" content="light">
<title>CoDi con pey</title>
__BRIDGE__
<style>
/* Tokens. Oscuro es el modo del diseño; claro (hueso cálido) solo si el sistema lo pide. */
:root {
  color-scheme: dark;
  --fondo: #0a0908;
  --vidrio: rgb(255 255 255 / 0.07);
  --vidrio-hover: rgb(255 255 255 / 0.11);
  --vidrio-activo: rgb(255 255 255 / 0.16);
  --tinta: #f5f2ed;
  --atenuado: #a8a198;
  --linea: rgb(255 255 255 / 0.09);
  --filo: rgb(255 255 255 / 0.06);
  --acento: #e2c29b;
  --cta: #f5f2ed;
  --sobre-cta: #0a0908;
  --verde: #43cf92;
  --verde-fondo: #11291e;
  --ambar: #ecb35e;
  --ambar-fondo: #2c2213;
  --alerta: #ff8f80;
  --alerta-fondo: #341815;
  --arena-fondo: #2a2219;
  --neutro: #8f887f;
  --neutro-fondo: rgb(255 255 255 / 0.08);
  --luz: rgb(214 162 102 / 0.3);
  --luz-suave: rgb(168 114 66 / 0.18);
  --sombra-barra: 0 12px 32px rgb(0 0 0 / 0.28);
  --salida: cubic-bezier(0.22, 1, 0.36, 1);
  --caja: 24px;
  --boveda: 28px;
  --letra: Montserrat, "SF Pro Display", -apple-system, BlinkMacSystemFont,
    "Segoe UI Variable Display", "Segoe UI", Roboto, system-ui, sans-serif;
}
@media (prefers-color-scheme: light), (prefers-color-scheme: dark) {
  :root {
    color-scheme: light;
    --fondo: #f2eee7;
    --vidrio: rgb(255 255 255 / 0.62);
    --vidrio-hover: rgb(255 255 255 / 0.8);
    --vidrio-activo: #ffffff;
    --tinta: #17140f;
    --atenuado: #5f5950;
    --linea: rgb(23 20 15 / 0.1);
    --filo: rgb(255 255 255 / 0.7);
    --acento: #8a5a2b;
    --cta: #17140f;
    --sobre-cta: #ffffff;
    --verde: #0b7148;
    --verde-fondo: #dcefe4;
    --ambar: #985800;
    --ambar-fondo: #f8ead2;
    --alerta: #b42318;
    --alerta-fondo: #fbe4e1;
    --arena-fondo: #efe2d1;
    --neutro: #6f685f;
    --neutro-fondo: rgb(23 20 15 / 0.07);
    --luz: rgb(201 146 84 / 0.26);
    --luz-suave: rgb(176 120 66 / 0.12);
    --sombra-barra: 0 12px 32px rgb(23 20 15 / 0.12);
  }
}

*, *::before, *::after { box-sizing: border-box; }
html { background: var(--fondo); color: var(--tinta); -webkit-text-size-adjust: 100%; }
body {
  margin: 0;
  font: 15px/1.45 var(--letra);
  font-feature-settings: "cv11";
  -webkit-font-smoothing: antialiased;
  min-height: 100vh;
}
/* Luz arena que entra en diagonal desde arriba a la derecha; fija y fuera del flujo. */
body::before {
  content: "";
  position: fixed;
  inset: -12%;
  z-index: -1;
  pointer-events: none;
  background:
    radial-gradient(75% 55% at 92% -6%, var(--luz), transparent 70%),
    radial-gradient(55% 45% at -8% 8%, var(--luz-suave), transparent 72%),
    linear-gradient(152deg, var(--luz-suave) 0%, transparent 38%),
    var(--fondo);
  animation: derivar 48s ease-in-out infinite alternate;
  will-change: transform;
}
@keyframes derivar {
  from { transform: translate3d(0, 0, 0) scale(1); }
  to { transform: translate3d(-4%, 3%, 0) scale(1.06); }
}
h1, h2, h3 { margin: 0; font-weight: 700; color: var(--tinta); }
h1 { font-size: 30px; line-height: 1.1; letter-spacing: -0.04em; }
h2 { font-size: 20px; line-height: 1.2; letter-spacing: -0.025em; }
h3 { font-size: 17px; line-height: 1.25; letter-spacing: -0.02em; }
p { margin: 0; }
a { color: var(--acento); text-decoration: none; }
button, input { font: inherit; color: inherit; }
:focus-visible { outline: 2px solid var(--acento); outline-offset: 2px; }
.sr {
  position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px;
  overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; border: 0;
}
.atenuado { color: var(--atenuado); }

.pagina { max-width: 1120px; margin: 0 auto; padding: 28px 24px 56px; display: grid; gap: 20px; }
.cabeza { display: flex; align-items: center; justify-content: space-between; gap: 16px; min-height: 48px; }

/* Vidrio: blanco translúcido, desenfoque y un filo de luz arriba. Sin bordes duros. */
.vidrio {
  background: var(--vidrio);
  -webkit-backdrop-filter: blur(24px) saturate(150%);
  backdrop-filter: blur(24px) saturate(150%);
  box-shadow: inset 0 1px 0 var(--filo), 0 0 0 1px var(--linea);
  border-radius: var(--caja);
}

/* Píldoras: la principal clara sobre oscuro (oscura sobre claro); las demás en vidrio. */
.boton {
  display: inline-flex; align-items: center; justify-content: center; gap: 8px;
  min-height: 44px; padding: 0 20px; border: 0; border-radius: 999px; cursor: pointer;
  background: var(--vidrio); box-shadow: inset 0 1px 0 var(--filo), 0 0 0 1px var(--linea);
  color: var(--tinta); font-weight: 600; font-size: 15px; letter-spacing: -0.01em; white-space: nowrap;
  text-decoration: none; transition: transform 120ms var(--salida), background-color 120ms linear;
}
.boton:hover { background: var(--vidrio-hover); }
.boton:active:not(:disabled) { transform: scale(0.98); }
.boton:disabled { opacity: 0.45; cursor: default; }
.boton.cta { background: var(--cta); color: var(--sobre-cta); box-shadow: none; min-height: 48px; padding: 0 24px; }
.boton.cta:hover { background: var(--cta); filter: brightness(0.94); }
.boton.chico { min-height: 44px; padding: 0 16px; font-size: 14px; }
.boton.liga { background: transparent; box-shadow: none; color: var(--acento); padding: 0 12px; }
.boton.liga:hover { background: var(--vidrio); }
.boton svg { width: 18px; height: 18px; flex: none; }
.boton[aria-busy="true"] { pointer-events: none; }
.boton[aria-busy="true"]::before {
  content: ""; width: 18px; height: 18px; flex: none; border-radius: 50%;
  border: 2px solid currentColor; border-right-color: transparent; animation: girar 700ms linear infinite;
}
.boton[aria-busy="true"] svg { display: none; }
@keyframes girar { to { transform: rotate(360deg); } }

/* Estados: píldora teñida con punto de color y texto en tinta. */
.pill {
  display: inline-flex; align-items: center; gap: 7px; padding: 4px 11px 4px 9px; border-radius: 999px;
  font-size: 13px; font-weight: 600; line-height: 18px; white-space: nowrap;
  background: var(--neutro-fondo); color: var(--tinta);
}
.punto { width: 7px; height: 7px; border-radius: 50%; background: var(--neutro); flex: none; }
[data-tono="success"] { --t: var(--verde); --tf: var(--verde-fondo); }
[data-tono="attention"], [data-tono="warning"] { --t: var(--ambar); --tf: var(--ambar-fondo); }
[data-tono="critical"] { --t: var(--alerta); --tf: var(--alerta-fondo); }
[data-tono="info"] { --t: var(--acento); --tf: var(--arena-fondo); }
[data-tono="neutral"] { --t: var(--neutro); --tf: var(--neutro-fondo); }
.pill[data-tono] { background: var(--tf); }
.pill[data-tono] .punto { background: var(--t); }

/* Mosaico circular con ícono del estado. */
.mosaico {
  width: 40px; height: 40px; border-radius: 50%; flex: none; display: grid; place-items: center;
  background: var(--tf, var(--neutro-fondo)); color: var(--t, var(--atenuado));
}
.mosaico svg { width: 20px; height: 20px; }
.mosaico.grande { width: 56px; height: 56px; }
.mosaico.grande svg { width: 26px; height: 26px; }

/* Avisos y estados de página: vidrio con mosaico, título, texto y una acción. */
.aviso {
  display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 16px; padding: 18px 20px;
}
.aviso .texto { display: grid; gap: 2px; min-width: 0; }

/* Cifras: tarjetas que además filtran la tabla. */
.metricas { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.metrica {
  display: grid; gap: 10px; text-align: left; padding: 20px 22px; border: 0; cursor: pointer; min-height: 112px;
  align-content: start; transition: transform 120ms var(--salida), background-color 120ms linear;
}
.metrica:hover { background: var(--vidrio-hover); }
.metrica:active { transform: scale(0.98); }
.metrica[aria-pressed="true"] { background: var(--vidrio-activo); box-shadow: inset 0 0 0 2px var(--acento); }
.metrica .etiqueta { color: var(--atenuado); font-size: 15px; display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.metrica .cifra { font-size: 34px; line-height: 1.05; font-weight: 700; letter-spacing: -0.035em; font-variant-numeric: lining-nums proportional-nums; }
.metrica .cifra.alerta { color: var(--alerta); }
.metrica .marca { width: 20px; height: 20px; color: var(--acento); opacity: 0; transition: opacity 120ms linear; }
.metrica[aria-pressed="true"] .marca { opacity: 1; }

/* Cobros */
.bloque { display: grid; gap: 14px; }
.bloque-cabeza { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.barra { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
.barra .buscar { min-width: 220px; }
.buscar { position: relative; flex: 1; min-width: 0; }
.buscar svg { position: absolute; left: 18px; top: 50%; width: 18px; height: 18px; transform: translateY(-50%); color: var(--atenuado); pointer-events: none; }
.campo {
  width: 100%; min-height: 48px; padding: 0 20px; border: 0; border-radius: 999px;
  background: var(--vidrio); box-shadow: inset 0 1px 0 var(--filo), 0 0 0 1px var(--linea);
  color: var(--tinta); font-size: 15px; -webkit-backdrop-filter: blur(24px); backdrop-filter: blur(24px);
}
.campo::placeholder { color: var(--atenuado); opacity: 1; }
.campo:hover { background: var(--vidrio-hover); }
.campo:focus-visible { outline: 2px solid var(--acento); outline-offset: 2px; }
.campo[readonly] { color: var(--atenuado); text-overflow: ellipsis; }
.buscar .campo { padding-left: 46px; }
input[type="search"]::-webkit-search-cancel-button { filter: grayscale(1); }

.tabla-caja { padding: 6px 8px; overflow: hidden; }
table { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
th {
  text-align: left; font-weight: 500; font-size: 13px; color: var(--atenuado); padding: 12px 14px;
  border-bottom: 1px solid var(--linea); white-space: nowrap;
}
td { padding: 10px 14px; vertical-align: middle; border-bottom: 1px solid var(--linea); }
tbody tr:last-child td { border-bottom: 0; }
.num { text-align: right; }
.c-pedido { display: flex; align-items: center; gap: 12px; min-width: 0; }
.c-pedido strong { font-weight: 700; letter-spacing: -0.015em; font-size: 15px; }
.pedido-nombre { display: flex; align-items: center; gap: 8px; white-space: nowrap; }
.ver svg { width: 16px; height: 16px; margin-right: -4px; }
td.detalle { color: var(--atenuado); font-size: 14px; max-width: 320px; }
td.detalle.critico { color: var(--tinta); }
td.fecha { color: var(--atenuado); font-size: 14px; white-space: nowrap; }
td.monto { font-weight: 700; letter-spacing: -0.01em; white-space: nowrap; }
.acciones { display: flex; align-items: center; justify-content: flex-end; gap: 4px; }
tbody tr { transition: background-color 120ms linear; }
tbody tr:hover { background: rgb(255 255 255 / 0.025); }

.paginas { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 10px 6px 4px; }
.paginas .botones { display: flex; gap: 8px; }

.vacio { display: grid; justify-items: center; gap: 12px; padding: 44px 24px; text-align: center; }

/* Ajustes */
.ajustes { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.tarjeta { padding: 22px; display: grid; gap: 16px; align-content: start; min-width: 0; }
.tarjeta.ancha { grid-column: 1 / -1; }
.tarjeta-cabeza { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.campo-caja { display: grid; gap: 8px; min-width: 0; }
.campo-caja label { font-size: 14px; font-weight: 600; color: var(--tinta); }
.ayuda { font-size: 13px; color: var(--atenuado); padding-left: 20px; }
.con-boton { position: relative; }
.con-boton .campo { padding-right: 56px; }
.ojo {
  position: absolute; right: 2px; top: 2px; width: 44px; height: 44px; border: 0; border-radius: 50%;
  background: transparent; color: var(--atenuado); display: grid; place-items: center; cursor: pointer;
}
.ojo:hover { color: var(--tinta); background: var(--vidrio-hover); }
.ojo svg { width: 20px; height: 20px; }
.ojo[aria-pressed="true"] .abierto, .ojo[aria-pressed="false"] .cerrado { display: none; }
.fila-campo { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 10px; align-items: center; }
.dos { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; align-items: end; }
.sufijo { position: relative; }
.sufijo .campo { padding-right: 56px; }
.sufijo span { position: absolute; right: 20px; top: 50%; transform: translateY(-50%); color: var(--atenuado); pointer-events: none; }
input[type="number"] { -moz-appearance: textfield; }
input[type="number"]::-webkit-inner-spin-button, input[type="number"]::-webkit-outer-spin-button { -webkit-appearance: none; margin: 0; }
.guardar { display: flex; justify-content: flex-end; }

/* Carga: silueta de la página, sin saltos al llegar los datos. */
.silueta { display: grid; gap: 20px; }
.silueta .metricas div { height: 112px; }
.silueta .filas { height: 360px; }
.silueta .vidrio { position: relative; overflow: hidden; }
.silueta .vidrio::after {
  content: ""; position: absolute; inset: 0; transform: translateX(-100%);
  background: linear-gradient(100deg, transparent 20%, var(--filo) 50%, transparent 80%);
  animation: brillo 1.6s var(--salida) infinite;
}
@keyframes brillo { to { transform: translateX(100%); } }

/* Movimiento: solo transform y opacity, 120–600 ms; el fondo es la única deriva lenta.
   Entrar: fundido y subida corta. Escalonado de 40 ms, tope de 8 piezas. */
@keyframes entrada { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }
@keyframes subir { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: none; } }
.entra { animation: entrada 200ms var(--salida) both; }
.metricas > .metrica { animation: subir 320ms var(--salida) both; }
.metricas > .metrica:nth-child(2) { animation-delay: 40ms; }
.metricas > .metrica:nth-child(3) { animation-delay: 80ms; }
tr.fila-entra { animation: subir 320ms var(--salida) both; animation-delay: var(--d, 0ms); }
/* Fila nueva o recién pagada: un destello verde de 600 ms. */
@keyframes destello { 0% { opacity: 0; } 30% { opacity: 1; } 100% { opacity: 0; } }
td { position: relative; }
tr.ilumina > td::before {
  content: ""; position: absolute; inset: 0; pointer-events: none; opacity: 0;
  background: color-mix(in oklab, var(--verde) 16%, transparent);
  animation: destello 600ms ease-out 200ms both;
}

/* Filtros en píldora: el fondo del activo se desliza entre opciones. */
.segmentos {
  position: relative; display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); padding: 4px;
  border-radius: 999px; flex: none;
}
.segmento-fondo {
  position: absolute; top: 4px; bottom: 4px; left: 4px; width: calc((100% - 8px) / 4); border-radius: 999px;
  background: var(--vidrio-activo); box-shadow: inset 0 1px 0 var(--filo), 0 1px 3px rgb(0 0 0 / 0.18);
  transform: translateX(calc(var(--i, 0) * 100%)); transition: transform 280ms var(--salida);
}
.segmento {
  position: relative; min-height: 40px; padding: 0 16px; border: 0; border-radius: 999px; background: transparent;
  color: var(--atenuado); font-weight: 600; font-size: 14px; white-space: nowrap; cursor: pointer;
  transition: transform 120ms var(--salida);
}
.segmento:hover { color: var(--tinta); }
.segmento:active { transform: scale(0.98); }
.segmento[aria-pressed="true"] { color: var(--tinta); }

@media (prefers-color-scheme: light), (prefers-color-scheme: dark) {
  .vidrio, .boton, .campo { box-shadow: inset 0 1px 0 var(--filo), 0 0 0 1px var(--linea), 0 1px 2px rgb(23 20 15 / 0.04); }
  .boton.cta, .boton.liga { box-shadow: none; }
  tbody tr:hover { background: rgb(23 20 15 / 0.025); }
}

/* Móvil: las filas se leen como movimientos (mosaico, pedido y monto arriba; estado y fecha abajo). */
@media (max-width: 1030px) {
  .pagina { padding: 20px 16px 40px; gap: 16px; }
  h1 { font-size: 26px; }
  .metricas { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
  .metricas > :first-child { grid-column: 1 / -1; }
  .metrica { min-height: 96px; padding: 16px 18px; }
  .metrica .cifra { font-size: 30px; }
  .silueta .metricas div { height: 96px; }
  .silueta .metricas div:first-child { grid-column: 1 / -1; }
  .ajustes, .dos { grid-template-columns: minmax(0, 1fr); }
  .tarjeta { padding: 18px; }
  .aviso { grid-template-columns: auto minmax(0, 1fr); }
  .aviso > .boton { grid-column: 1 / -1; }
  .tabla-caja { padding: 4px 4px; }
  .segmentos { width: 100%; }
  .segmento { padding: 0 6px; font-size: 13px; min-height: 40px; }
  .barra .buscar { flex-basis: 100%; min-width: 0; }
  tr.ilumina > td::before { display: none; }
  tbody tr { position: relative; }
  tr.ilumina::before {
    content: ""; position: absolute; inset: 0; pointer-events: none; opacity: 0; border-radius: 16px;
    background: color-mix(in oklab, var(--verde) 16%, transparent);
    animation: destello 600ms ease-out 200ms both;
  }
  thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
  table, tbody { display: block; }
  tbody tr {
    display: grid; grid-template-columns: minmax(0, 1fr) auto; column-gap: 12px; row-gap: 4px;
    grid-template-areas: "pedido monto" "estado fecha" "detalle accion";
    padding: 14px 12px; border-bottom: 1px solid var(--linea);
  }
  tbody tr:last-child { border-bottom: 0; }
  td { display: block; padding: 0; border: 0; min-width: 0; }
  td.c-celda-pedido { grid-area: pedido; }
  td.c-celda-estado { grid-area: estado; padding-left: 52px; }
  td.detalle { grid-area: detalle; padding-left: 52px; max-width: none; }
  td.fecha { grid-area: fecha; text-align: right; align-self: center; }
  td.monto { grid-area: monto; align-self: center; font-size: 16px; }
  td.accion { grid-area: accion; align-self: center; }
  /* Toda la fila abre el pedido (como un movimiento); «Consultar» queda encima. */
  td { position: static; }
  tbody tr { transition: transform 120ms var(--salida), background-color 120ms linear; }
  tbody tr:active { transform: scale(0.98); }
  tbody tr:hover { background: transparent; }
  .boton.ver { position: static; min-height: 0; padding: 0; background: none; }
  .ver .ver-texto { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
  .ver svg { display: none; }
  .ver::after { content: ""; position: absolute; inset: 0; border-radius: 16px; }
  .ver:focus-visible { outline: none; }
  .ver:focus-visible::after { outline: 2px solid var(--acento); outline-offset: -2px; }
  .acciones .boton:not(.ver) { position: relative; z-index: 1; }
  .paginas { padding: 8px 4px 4px; }
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0.01ms !important; animation-iteration-count: 1 !important;
    transition-duration: 0.01ms !important;
  }
  .boton:active:not(:disabled), .metrica:active, .segmento:active, tbody tr:active { transform: none; }
  .silueta .vidrio::after, body::before { animation: none; }
  tr.ilumina > td::before, tr.ilumina::before { display: none; }
}

@font-face {
  font-family: Montserrat;
  src: url(data:font/woff2;base64,__FONT__) format("woff2");
  font-weight: 100 900;
  font-display: swap;
}
:root {
  --caja:22px;--boveda:22px;--fondo:#f4f6fa;--tinta:#101421;--atenuado:#596477;
  --acento:#1755df;--vidrio:white;--linea:#14244812;--panel:white;--relleno:#e9eef6;
  --verde-fondo:#def8ed;--ambar-fondo:#fff3d9;
}
[hidden]{display:none!important}
body {background:var(--fondo);font-family:var(--letra)}
body::before,body::after{display:none}
.pagina{padding:24px clamp(14px,3vw,36px) 52px;gap:22px;max-width:1200px;grid-template-columns:minmax(0,1fr)}
.cabeza,.herramientas,.identidad,#conexion{display:flex;align-items:center;gap:10px}
.identidad{flex-wrap:wrap;gap:8px 18px}
.cabeza{min-height:44px}
h1{font-size:24px;letter-spacing:-.045em}
h2{font-size:21px;font-weight:650;letter-spacing:-.025em}
h3{font-size:16px}
#conexion{gap:7px;font-size:12px;color:var(--atenuado)}
#conexion:before{content:"";width:7px;height:7px;border-radius:50%;background:#bb7512}
#conexion[data-listo=si]:before{background:#168763}
.boton,.campo,.boton.chico{border-radius:9px;min-height:36px;font-size:13px;letter-spacing:0;font-weight:550;padding:0 13px}
.vidrio{border-radius:var(--caja);box-shadow:0 4px 20px #15254904}
.boton,.boton.chico,.campo{border-radius:24px;box-shadow:none;background:var(--panel);min-height:40px}
.boton,.boton.chico{font-weight:600}
.boton:hover{background:var(--relleno)}
#btn-actualizar,.boton.cta{background:#1557ed;color:white}
#btn-actualizar:hover,.boton.cta:hover{background:#1044ca}
#btn-actualizar svg{width:16px;height:16px}
#metricas{grid-template-columns:1.7fr 1fr 1fr;gap:12px}
#metricas .metrica{min-width:0;border-radius:var(--caja);box-shadow:none;background:white;min-height:144px;gap:16px;padding:24px;border:0;justify-content:space-between}
#metricas .metrica:hover{background:#fafcff}
#metricas .metrica[aria-pressed=true]{background:#e5efff;color:#164bbc}
.metrica .etiqueta{font-size:13px;font-weight:550;letter-spacing:-.015em;justify-content:flex-start}
.metrica .marca{margin-left:auto;flex-shrink:0;width:16px}
.indicador{width:30px;height:30px;flex:none;padding:6px;border-radius:50%;background:#e9f1ff;color:#1755df}
.metrica:nth-child(2) .indicador{background:#fff2d8;color:#965800}
.metrica:nth-child(3) .indicador{background:#ffeced;color:#bc303b}
.metrica .cifra{font-size:clamp(30px,3.2vw,40px);letter-spacing:-.055em;font-weight:600;color:inherit;overflow-wrap:anywhere;white-space:normal}
#metricas .metrica:first-child .cifra{font-size:clamp(32px,4.2vw,50px);font-weight:650}
.metrica:focus-visible{outline-offset:-4px}
#cobros{gap:16px}
#cobros:has(#sin-cobros:not([style*="display: none"])) .bloque-cabeza{display:none}
.vacio{gap:10px;padding:clamp(36px,9vw,90px) 22px}
.vacio p{max-width:34ch;line-height:1.55;font-size:14px}
.vacio h3{font-size:21px;letter-spacing:-.04em}
.vacio .boton{margin-top:10px}
.vacio .mosaico{background:var(--relleno);border-radius:16px;margin-bottom:8px}
.barra{justify-content:space-between}
.segmentos{box-shadow:none;background:#e9edf5;border-radius:30px}
.segmento-fondo,.segmento{border-radius:30px}
.segmento-fondo{background:var(--tinta);box-shadow:none}
.segmento[aria-pressed=true]{color:white}
.ajustes .campo{background:var(--fondo);border-radius:14px}
.boton.chico:not(.ver){background:#edf3ff;color:#124ac8}
.boton.chico:not(.ver):hover{background:#dae7ff}

.segmento{min-height:34px;font-size:13px}
.buscar{max-width:350px}
.buscar .campo{min-height:40px;padding-left:40px;font-weight:400;background:var(--panel)}
.tabla-caja{padding:0 10px;background:var(--panel)}
.pill{font-size:12px;font-weight:500;padding:4px 9px;min-height:23px}
.mosaico:not(.grande){width:29px;height:29px;border-radius:50%}
.mosaico:not(.grande) svg{width:16px;height:16px}
td,th{padding:13px 9px;letter-spacing:0}
td{font-size:13px}
th{font-size:12px}
.boton.ver{box-shadow:none;background:transparent;color:var(--acento)}
.ajustes{gap:16px}
.ajustes .campo{min-height:44px;font-size:16px;font-weight:400}
.ajustes .con-boton .campo{padding-right:46px}
@media(max-width:1030px){
 .buscar{max-width:none}
 .pagina{gap:18px}
 #metricas .metrica{min-height:96px;padding:16px}
 #metricas .metrica:first-child{grid-column:auto}
 .segmento,.boton{min-height:40px}
 .barra .buscar .campo{font-size:16px}
}
@media(max-width:720px){
 .pagina{padding:14px 14px 36px;gap:16px}
 .cabeza{gap:6px}
 .identidad{flex-direction:column;align-items:flex-start;gap:5px}
 h1{font-size:19px}
 #conexion{font-size:11px}
 .herramientas{gap:7px}
 #btn-actualizar span{display:none}
 #btn-actualizar,#alternar{padding:0 10px;min-width:40px}
 #metricas{grid-template-columns:1fr 1fr;gap:8px}
 .indicador{width:23px;height:23px;padding:4px}
 .metrica .etiqueta{font-size:12px;gap:5px}
 .metrica .marca{width:12px}
 #metricas .metrica:first-child .cifra{font-size:clamp(32px,9vw,42px)}
 .metrica .cifra{font-size:26px}
 #metricas .metrica:first-child{grid-column:1/-1;min-height:94px}
 #metricas .metrica{min-height:78px;padding:15px;gap:10px}
 #m-cobrado{font-size:32px}
 .segmento{font-size:12px;padding:0 3px}
 .mosaico:not(.grande){display:none}
 .tabla-caja{padding:0 4px}
 .boton.chico{padding:0 9px}
}
@media(max-width:370px){#metricas .metrica{padding:12px}.metrica .etiqueta{font-size:11px}.indicador{width:20px;height:20px;}.segmento{font-size:11px}.segmentos{padding-inline:1px}.pill{font-size:11px}.cabeza h1{font-size:17px}}
@media(max-width:1030px) {
  tbody td {padding:0}
  tbody tr {gap:7px;padding:14px}
  td.c-celda-estado,td.detalle{padding-left:0}
  .mosaico:not(.grande){display:none}
  .boton.chico.ver{min-height:0;padding:0;box-shadow:none}
  .acciones{gap:0}
  .boton.chico:not(.ver){min-height:36px}
  td.fecha,td.detalle{font-size:12px}
}
.buscar svg{z-index:1}

.sello-codi { display:block; flex:none; color:#087957 }
@media (prefers-reduced-motion:no-preference) {
  .sello-codi circle:first-child { animation:codi-pulso .88s ease-out both; transform-origin:center }
  .sello-codi circle+circle { stroke-dasharray:146; animation:codi-trazo .48s cubic-bezier(.2,.65,.25,1) both }
  .sello-codi path { stroke-dasharray:33; animation:codi-trazo .32s .29s ease-out both }
  @keyframes codi-trazo { from { stroke-dashoffset:var(--largo,146) } to { stroke-dashoffset:0 } }
  .sello-codi path { --largo:33 }
  @keyframes codi-pulso { 0% { transform:scale(.6); opacity:0 } 55% { transform:scale(1.05);opacity:.2 } 100% { transform:scale(1);opacity:.1 } }
  @keyframes codi-entra { from { opacity:0; transform:translateY(7px) } to { opacity:1;transform:none } }
}

#confirmacion {
  position:fixed;z-index:20;bottom:20px;left:50%;translate:-50% 0;
  width:min(360px,calc(100% - 28px));pointer-events:none;
}
#confirmacion > div {
  display:flex;align-items:center;gap:12px;padding:16px;
  border-radius:24px;background:white;box-shadow:0 8px 40px #10204826,0 0 0 1px #10204809
}
#confirmacion svg{width:48px;height:48px}
#confirmacion strong{display:block;font-size:14px;letter-spacing:-.02em;color:#096547}
#confirmacion span{font-size:13px;overflow-wrap:anywhere}
@media(prefers-reduced-motion:no-preference){
  #confirmacion > div {animation:codi-entra .28s ease-out both}
}
</style>
</head>
"""

_BRIDGE = '<script src="https://cdn.shopify.com/shopifycloud/app-bridge.js"></script>'

_BODY = """<body>
<main class="pagina">
  <header class="cabeza">
    <div class="identidad"><h1 aria-label="CoDi con pey">CoDi con <svg viewBox="279 550 941 424" aria-hidden="true" fill="currentColor" style="width:2.22em;height:1em;vertical-align:-.29em;margin-left:.03em"><path d="M365.504 599.659C365.498 600.22 366.23 600.441 366.534 599.97C374.958 586.913 386.777 570.054 401.095 562.231C416.017 554.077 433.484 550 453.493 550C476.895 550 498.092 555.946 517.084 567.837C536.077 579.728 551 596.715 561.852 618.798C573.044 640.881 578.64 666.532 578.64 695.75C578.64 724.968 573.044 750.788 561.852 773.212C551 795.295 536.077 812.452 517.084 824.683C498.092 836.574 476.895 842.519 453.493 842.519C433.823 842.519 416.356 838.442 401.095 830.288C386.773 822.463 375.42 812.448 367.033 800.242C366.72 799.785 365.992 800.005 365.992 800.559V971.211C365.992 972.751 364.728 974 363.186 974C316.945 974 279 936.533 279 890.316V556.866C279 555.326 280.25 554.077 281.791 554.077H301.327C323.826 554.077 354.931 571.089 364.595 593.919C365.272 595.518 365.53 597.255 365.512 598.992L365.504 599.659ZM490.122 695.75C490.122 674.006 484.017 657.019 471.808 644.788C459.937 632.218 445.184 625.933 427.548 625.933C410.252 625.933 395.499 632.218 383.289 644.788C371.419 657.359 365.484 674.516 365.484 696.26C365.484 718.003 371.419 735.16 383.289 747.731C395.499 760.301 410.252 766.587 427.548 766.587C444.845 766.587 459.598 760.301 471.808 747.731C484.017 734.821 490.122 717.494 490.122 695.75Z"/><path d="M889.398 691.673C889.398 706.228 876.881 717.154 862.319 717.154H691.597C691.272 717.154 691.016 717.433 691.043 717.757C692.48 735.13 698.06 748.519 707.783 757.923C717.957 767.096 730.336 771.683 744.92 771.683C765.981 771.683 780.816 763.046 789.424 745.773C789.909 744.799 790.893 744.163 791.982 744.163H879.197C881.017 744.163 882.35 745.877 881.854 747.627C876.946 764.933 868.608 780.596 856.84 794.615C844.63 809.564 829.199 821.285 810.546 829.779C791.892 838.272 771.035 842.519 747.972 842.519C720.162 842.519 695.404 836.574 673.698 824.683C651.992 812.792 635.035 795.805 622.825 773.721C610.616 751.638 604.511 725.817 604.511 696.26C604.511 666.702 610.446 640.881 622.317 618.798C634.526 596.715 651.484 579.728 673.189 567.837C694.895 555.946 719.823 550 747.972 550C775.444 550 799.862 555.776 821.229 567.327C842.595 578.878 859.214 595.356 871.084 616.76C883.294 638.163 889.398 663.135 889.398 691.673ZM797.58 668.74C799.122 668.74 800.378 667.491 800.311 665.952C799.71 652.306 794.643 641.344 785.109 633.067C774.935 624.234 762.217 619.817 746.955 619.817C732.371 619.817 719.992 624.064 709.818 632.558C700.664 640.462 694.742 651.457 692.051 665.541C691.731 667.218 693.042 668.74 694.75 668.74H797.58Z"/><path d="M1217.21 554.077C1219.21 554.077 1220.56 556.116 1219.78 557.956L1065.02 922.494C1051.89 953.411 1021.54 973.49 987.941 973.49H954.077C952.052 973.49 950.701 971.403 951.531 969.557L1014.78 828.981C1014.84 828.84 1014.84 828.679 1014.78 828.536L901.025 557.947C900.252 556.109 901.603 554.077 903.598 554.077H938.203C973.271 554.077 1004.62 575.92 1016.76 608.805L1061.66 730.508C1061.84 730.995 1062.53 730.994 1062.71 730.507L1107.2 609.003C1119.28 576.015 1150.68 554.077 1185.83 554.077H1217.21Z"/></svg></h1><span id="conexion" hidden></span></div>
    <div class="herramientas"><button id="alternar" type="button" class="boton" hidden aria-controls="config" aria-expanded="false">Ajustes</button>
    <button type="button" class="boton" id="btn-actualizar" aria-label="Actualizar">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 12a8 8 0 1 1-2.34-5.66"/><path d="M20 4v5h-5"/></svg>
      <span>Actualizar</span>
    </button></div>
  </header>

  <section id="v-carga" class="silueta" role="status" aria-live="polite">
    <span class="sr">Cargando</span>
    <div class="metricas" aria-hidden="true"><div class="vidrio"></div><div class="vidrio"></div><div class="vidrio"></div></div>
    <div class="filas vidrio" aria-hidden="true"></div>
  </section>

  <section id="v-error" class="aviso vidrio entra" role="alert" style="display: none" data-tono="critical">
    <span class="mosaico" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M12 7v6"/><path d="M12 17h.01"/></svg></span>
    <div class="texto">
      <h2>No se pudo cargar</h2>
      <p class="atenuado" id="error-texto"></p>
    </div>
    <button type="button" class="boton" id="btn-reintentar">Reintentar</button>
  </section>

  <section id="v-permiso" class="aviso vidrio entra" role="alert" style="display: none" data-tono="critical">
    <span class="mosaico" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="11" width="14" height="9" rx="2.5"/><path d="M8.5 11V8a3.5 3.5 0 0 1 7 0v3"/></svg></span>
    <div class="texto">
      <h2>Sin acceso</h2>
      <p class="atenuado" id="permiso-texto">Vuelve a abrir la app desde Shopify.</p>
    </div>
    <button type="button" class="boton" id="btn-reabrir">Reintentar</button>
  </section>

  <section id="aviso" class="aviso vidrio entra" style="display: none" data-tono="warning" aria-labelledby="aviso-titulo">
    <span class="mosaico" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 14a4 4 0 0 0 5.66 0l3-3a4 4 0 0 0-5.66-5.66l-1 1"/><path d="M14 10a4 4 0 0 0-5.66 0l-3 3a4 4 0 0 0 5.66 5.66l1-1"/></svg></span>
    <div class="texto">
      <h2 id="aviso-titulo">Falta conectar pey</h2>
    </div>
    <button type="button" class="boton cta" id="btn-configurar">Configurar</button>
  </section>

  <section id="metricas" class="metricas" style="display: none" aria-label="Resumen">
    <button type="button" class="metrica vidrio" id="f-PAGADO" aria-pressed="false">
      <span class="etiqueta"><svg class="indicador" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 6 6 18M6 7v11h11"/></svg><span><span class="sr">Filtrar: </span>Cobrado en MXN</span><svg class="marca" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg></span>
      <span class="cifra" id="m-cobrado">$0.00</span>
    </button>
    <button type="button" class="metrica vidrio" id="f-PENDIENTE" aria-pressed="false">
      <span class="etiqueta"><svg class="indicador" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3a9 9 0 1 0 .01 0M12 7v5l3 2"/></svg><span><span class="sr">Filtrar: </span>Pendientes</span><svg class="marca" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg></span>
      <span class="cifra" id="m-pendientes">0</span>
    </button>
    <button type="button" class="metrica vidrio" id="f-REVISAR" aria-pressed="false">
      <span class="etiqueta"><svg class="indicador" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3a9 9 0 1 0 .01 0M12 7v6m0 3v.1"/></svg><span><span class="sr">Filtrar: </span>Por revisar</span><svg class="marca" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg></span>
      <span class="cifra" id="m-revisar">0</span>
    </button>
  </section>

  <section id="cobros" class="bloque entra" style="display: none" aria-labelledby="cobros-titulo">
    <div class="bloque-cabeza">
      <h2 id="cobros-titulo">Movimientos</h2>
    </div>
    <div class="barra" id="barra">
      <div class="segmentos vidrio" id="segmentos" role="group" aria-label="Filtrar cobros">
        <span class="segmento-fondo" id="segmento-fondo" aria-hidden="true"></span>
        <button type="button" class="segmento" data-filtro="" aria-pressed="true">Todos</button>
        <button type="button" class="segmento" data-filtro="PAGADO" aria-pressed="false">Cobrado</button>
        <button type="button" class="segmento" data-filtro="PENDIENTE" aria-pressed="false">Pendientes</button>
        <button type="button" class="segmento" data-filtro="REVISAR" aria-pressed="false">Por revisar</button>
      </div>
      <div class="buscar">
        <label class="sr" for="buscar">Buscar</label>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/></svg>
        <input class="campo" id="buscar" type="search" placeholder="Buscar pedido o folio" autocomplete="off">
      </div>
      <button type="button" class="boton" id="btn-limpiar" style="display: none">Quitar filtro</button>
    </div>
    <div class="tabla-caja vidrio" id="tabla-caja">
      <table id="tabla" role="table" aria-labelledby="cobros-titulo">
        <thead role="rowgroup">
          <tr role="row">
            <th scope="col" role="columnheader">Pedido</th>
            <th scope="col" role="columnheader">Estado</th>
            <th scope="col" role="columnheader">Detalle</th>
            <th scope="col" role="columnheader">Fecha</th>
            <th scope="col" role="columnheader" class="num">Monto</th>
            <th scope="col" role="columnheader" class="num">Acción</th>
          </tr>
        </thead>
        <tbody id="filas" role="rowgroup"></tbody>
      </table>
      <nav class="paginas" id="paginas" aria-label="Páginas de cobros" style="display: none">
        <span class="atenuado" id="pagina-num">Página 1</span>
        <span class="botones">
          <button type="button" class="boton chico" id="btn-anterior" aria-label="Página anterior">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 6l-6 6 6 6"/></svg>
            Anterior
          </button>
          <button type="button" class="boton chico" id="btn-siguiente" aria-label="Página siguiente">
            Siguiente
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>
          </button>
        </span>
      </nav>
    </div>
    <div id="sin-cobros" class="vacio vidrio">
      <span class="mosaico grande" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3.5h12v17l-3-2-3 2-3-2-3 2z"/><path d="M9 8.5h6M9 12.5h4"/></svg></span>
      <h3>Aún no hay cobros</h3>
      <p class="atenuado">Aquí verás los pedidos que se paguen con CoDi.</p>
      <a class="boton" href="shopify://admin/orders" target="_top">Ver pedidos</a>
    </div>
    <div id="sin-resultados" class="vacio vidrio" style="display: none">
      <span class="mosaico grande" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/></svg></span>
      <h3>Sin resultados</h3>
      <button type="button" class="boton" id="btn-limpiar-vacio">Quitar filtro</button>
    </div>
  </section>

  <form id="config" class="bloque entra" data-save-bar style="display: none" aria-labelledby="ajustes-titulo">
    <h2 id="ajustes-titulo">Ajustes</h2>
    <div class="ajustes">
      <section class="tarjeta vidrio" aria-labelledby="t-cuenta">
        <div class="tarjeta-cabeza">
          <h3 id="t-cuenta">Cuenta de pey</h3>
          <span class="pill" id="b-llave" data-tono="warning"><span class="punto"></span><span>Sin conectar</span></span>
        </div>
        <div class="campo-caja">
          <label for="api-key">API key</label>
          <div class="con-boton">
            <input class="campo" id="api-key" name="apiKey" type="password" autocomplete="off" spellcheck="false" aria-describedby="api-key-ayuda">
            <button type="button" class="ojo" data-campo="api-key" aria-pressed="false" aria-label="Mostrar API key">
              <svg class="abierto" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/></svg>
              <svg class="cerrado" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><path d="M4 20L20 4"/></svg>
            </button>
          </div>
          <p class="ayuda" id="api-key-ayuda">portal.pey.mx, Desarrollador</p>
        </div>
      </section>

      <section class="tarjeta vidrio" aria-labelledby="t-webhook">
        <div class="tarjeta-cabeza">
          <h3 id="t-webhook">Webhook</h3>
          <span class="pill" id="b-webhook" data-tono="warning"><span class="punto"></span><span>Sin conectar</span></span>
        </div>
        <div class="campo-caja">
          <label for="url-webhook">URL para pey</label>
          <div class="fila-campo">
            <input class="campo" id="url-webhook" type="text" readonly spellcheck="false">
            <button type="button" class="boton" id="btn-copiar">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="8.5" y="8.5" width="11" height="11" rx="2.5"/><path d="M15.5 8.5V6a2 2 0 0 0-2-2H6.5a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h2"/></svg>
              Copiar
            </button>
          </div>
        </div>
        <div class="campo-caja">
          <label for="whsec">Secreto (whsec_)</label>
          <div class="con-boton">
            <input class="campo" id="whsec" name="webhookSecret" type="password" autocomplete="off" spellcheck="false">
            <button type="button" class="ojo" data-campo="whsec" aria-pressed="false" aria-label="Mostrar secreto">
              <svg class="abierto" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/></svg>
              <svg class="cerrado" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><path d="M4 20L20 4"/></svg>
            </button>
          </div>
        </div>
      </section>

      <section class="tarjeta vidrio ancha" aria-labelledby="t-metodo">
        <h3 id="t-metodo">Método de pago</h3>
        <div class="dos">
          <div class="campo-caja">
            <label for="metodo">Nombre en Shopify</label>
            <input class="campo" id="metodo" name="metodoPago" type="text" autocomplete="off">
          </div>
          <div class="campo-caja">
            <label for="minutos">Vigencia</label>
            <div class="sufijo">
              <input class="campo" id="minutos" name="vigenciaMinutos" type="number" inputmode="numeric" min="6" max="1440" step="1">
              <span aria-hidden="true">min</span>
            </div>
          </div>
        </div>
        <div class="guardar">
          <button type="submit" class="boton cta" id="btn-guardar">Guardar</button>
        </div>
      </section>
    </div>
  </form>
</main>
<div role="status" aria-atomic="true" id="confirmacion"></div>
<template id="sello"><div><svg class="sello-codi" aria-hidden="true" viewBox="0 0 64 64" width="64" height="64" fill="none">
  <circle cx="32" cy="32" r="30" fill="currentColor" opacity=".1"/>
  <circle cx="32" cy="32" r="23" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" transform="rotate(-90 32 32)"/>
  <path d="M21 32l7 7 15-15" stroke="currentColor" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>
</svg><div><strong></strong><span></span></div></div></template>

<template id="ico-success"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg></template>
<template id="ico-attention"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="7.5"/><path d="M12 8v4.5l2.8 1.8"/></svg></template>
<template id="ico-critical"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M12 6.5v7"/><path d="M12 17.5h.01"/></svg></template>
<template id="ico-info"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14"/><path d="M13 6l6 6-6 6"/></svg></template>
<template id="ico-ir"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg></template>
<template id="ico-neutral"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M7.5 7.5l9 9M16.5 7.5l-9 9"/></svg></template>

<script>
const ESTADOS = {
  PREPARANDO: ["Preparando", "info"],
  PENDIENTE: ["Esperando pago", "attention"],
  PAGO_RECIBIDO: ["Pago recibido", "info"],
  PAGADO: ["Pagado", "success"],
  REVISAR: ["Revisar", "critical"],
  CANCELADO: ["Cancelado", "neutral"],
  ERROR: ["Sin cobro", "warning"],
};
const FILTROS = {
  PAGADO: (c) => c.estado === "PAGADO" || c.estado === "PAGO_RECIBIDO",
  PENDIENTE: (c) => c.estado === "PENDIENTE",
  REVISAR: (c) => c.estado === "REVISAR" || c.requiereDevolucion,
};
const pesos = new Intl.NumberFormat("es-MX", { style: "currency", currency: "MXN" });
const fecha = new Intl.DateTimeFormat("es-MX", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const $ = (id) => document.getElementById(id);
const quieto = matchMedia("(prefers-reduced-motion: reduce)");

// Un solo estado visible a la vez: carga, error, sin permisos o contenido.
const VISTAS = ["v-carga", "v-error", "v-permiso"];
let configurando = false;
function seccion(ajustes) {
  configurando = ajustes;
  $("alternar").setAttribute("aria-expanded", String(ajustes));
  $("alternar").textContent = ajustes ? "Ver cobros" : "Ajustes";
  $("metricas").style.display = !ajustes && $("metricas").dataset.hay ? "" : "none";
  $("cobros").style.display = ajustes ? "none" : "";
  $("config").style.display = ajustes ? "" : "none";
  $("aviso").style.display = !ajustes && $("conexion").dataset.listo === "no" ? "" : "none";
}
$("alternar").addEventListener("click", () => seccion(!configurando));
function mostrar(vista) {
  for (const id of VISTAS) $(id).style.display = id === vista ? "" : "none";
  const contenido = vista === "contenido";
  $("alternar").hidden = $("conexion").hidden = !contenido;
  if (contenido) { seccion(configurando); return; }
  for (const id of ["metricas", "cobros", "config", "aviso"]) $(id).style.display = "none";
}

// Vista: botón ocupado mientras espera al backend.
function ocupado(boton, si) {
  boton.disabled = si;
  if (si) boton.setAttribute("aria-busy", "true"); else boton.removeAttribute("aria-busy");
}

class ErrorApi extends Error {
  constructor(mensaje, status, codigo) { super(mensaje); this.status = status; this.codigo = codigo; }
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ErrorApi(data.error || "Algo salió mal. Intenta de nuevo.", res.status, data.codigo);
  return data;
}

function insignia(el, ok, textoOk) {
  el.dataset.tono = ok ? "success" : "warning";
  el.lastElementChild.textContent = ok ? textoOk : "Sin conectar";
}

function pintarEstado(e) {
  $("url-webhook").value = e.urlWebhook;
  $("metodo").value = e.metodoPago;
  $("minutos").value = String(e.vigenciaMinutos);
  insignia($("b-llave"), e.peyConectado, "Conectada");
  insignia($("b-webhook"), e.webhookConectado, "Activa");
  const listo = e.peyConectado && e.webhookConectado;
  $("conexion").dataset.listo = listo ? "si" : "no";
  $("conexion").textContent = listo ? "Cuenta conectada" : "Configuración pendiente";
  if (listo) $("cobros").after($("config")); else $("aviso").after($("config"));
  const faltan = [!e.peyConectado && "API key", !e.webhookConectado && "webhook"].filter(Boolean);
  $("aviso-titulo").textContent = "Falta conectar: " + faltan.join(" y ");
  $("aviso").style.display = listo ? "none" : "";
}

function celda(contenido, clase) {
  const td = document.createElement("td");
  td.setAttribute("role", "cell");
  if (clase) td.className = clase;
  if (contenido instanceof Node) td.appendChild(contenido); else td.textContent = contenido ?? "";
  return td;
}

function pastilla(texto, tono) {
  const s = document.createElement("span");
  s.className = "pill";
  s.dataset.tono = tono;
  const p = document.createElement("span");
  p.className = "punto";
  p.setAttribute("aria-hidden", "true");
  s.append(p, document.createTextNode(texto));
  return s;
}

function mosaico(tono) {
  const m = document.createElement("span");
  m.className = "mosaico";
  m.dataset.tono = tono;
  m.setAttribute("aria-hidden", "true");
  const ico = $("ico-" + (tono === "warning" ? "critical" : tono)) || $("ico-neutral");
  m.appendChild(ico.content.cloneNode(true));
  return m;
}

function detalleDe(c) {
  if (c.requiereDevolucion) return c.motivo || "Devuelve el pago al cliente";
  if (c.transactionId) return "Folio " + c.transactionId;
  if (c.motivo) return c.motivo;
  return c.estado === "PENDIENTE" ? "Ref. " + c.numRef : "";
}

// Páginas de 25: `paginas` guarda el cursor con el que se pidió cada una.
const estadoLista = { paginas: [null], indice: 0, siguiente: null, filas: [], filtro: null, texto: "" };
// Vista: qué filas entran escalonadas y cuáles se iluminan (nuevas o recién pagadas en la misma página).
const animacion = { entrar: false, iluminar: new Set(), conocidos: null, indice: null };

function visibles() {
  const t = estadoLista.texto.trim().toLowerCase();
  return estadoLista.filas.filter((c) => {
    if (estadoLista.filtro && !FILTROS[estadoLista.filtro](c)) return false;
    if (!t) return true;
    return [c.pedido, c.pedidoId, c.transactionId, c.numRef].some((v) => String(v ?? "").toLowerCase().includes(t));
  });
}

function pintarPaginas() {
  const conPaginas = estadoLista.indice > 0 || Boolean(estadoLista.siguiente);
  $("paginas").style.display = conPaginas ? "" : "none";
  $("btn-anterior").disabled = estadoLista.indice === 0;
  $("btn-siguiente").disabled = !estadoLista.siguiente;
  $("pagina-num").textContent = "Página " + (estadoLista.indice + 1);
}

function pintarFilas() {
  const entrar = animacion.entrar;
  animacion.entrar = false;
  const filas = $("filas");
  filas.replaceChildren();
  const lista = visibles();
  const hay = estadoLista.filas.length > 0 || estadoLista.indice > 0;
  const filtrando = Boolean(estadoLista.filtro || estadoLista.texto.trim());
  $("barra").style.display = hay ? "" : "none";
  $("tabla-caja").style.display = lista.length ? "" : "none";
  $("sin-cobros").style.display = hay ? "none" : "";
  $("sin-resultados").style.display = hay && !lista.length ? "" : "none";
  $("btn-limpiar").style.display = filtrando ? "" : "none";
  for (const id of Object.keys(FILTROS)) {
    $("f-" + id).setAttribute("aria-pressed", String(estadoLista.filtro === id));
  }
  const segmentos = [...document.querySelectorAll(".segmento")];
  segmentos.forEach((b, i) => {
    const activo = (b.dataset.filtro || null) === estadoLista.filtro;
    b.setAttribute("aria-pressed", String(activo));
    if (activo) $("segmento-fondo").style.setProperty("--i", String(i));
  });
  pintarPaginas();
  lista.forEach((c, i) => {
    const tr = document.createElement("tr");
    tr.setAttribute("role", "row");
    if (entrar) {
      tr.className = "fila-entra";
      tr.style.setProperty("--d", Math.min(i, 8) * 40 + "ms");
    }
    if (animacion.iluminar.has(c.pedidoId)) tr.classList.add("ilumina");
    const [texto, tonoEstado] = ESTADOS[c.estado] || [c.estado, "neutral"];
    const tono = c.requiereDevolucion ? "critical" : tonoEstado;

    const pedido = document.createElement("div");
    pedido.className = "c-pedido";
    const nombre = document.createElement("span");
    nombre.className = "pedido-nombre";
    const fuerte = document.createElement("strong");
    fuerte.textContent = c.pedido || c.pedidoId;
    nombre.appendChild(fuerte);
    if (c.prueba) nombre.appendChild(pastilla("Prueba", "neutral"));
    pedido.append(mosaico(tono), nombre);

    const acciones = document.createElement("div");
    acciones.className = "acciones";
    if (c.estado === "PENDIENTE" || c.estado === "PAGO_RECIBIDO") {
      const consulta = document.createElement("button");
      consulta.type = "button";
      consulta.className = "boton chico";
      consulta.textContent = "Consultar";
      consulta.setAttribute("aria-label", "Consultar " + (c.pedido || c.pedidoId));
      consulta.addEventListener("click", () => consultar(c.pedidoId, consulta));
      acciones.appendChild(consulta);
    }
    const ver = document.createElement("a");
    ver.className = "boton chico liga ver";
    ver.href = "shopify://admin/orders/" + encodeURIComponent(c.pedidoId);
    ver.target = "_top";
    const verTexto = document.createElement("span");
    verTexto.className = "ver-texto";
    verTexto.textContent = "Ver pedido";
    ver.append(verTexto, $("ico-ir").content.cloneNode(true));
    ver.setAttribute("aria-label", "Ver pedido " + (c.pedido || c.pedidoId));
    acciones.appendChild(ver);

    tr.append(
      celda(pedido, "c-celda-pedido"),
      celda(pastilla(c.requiereDevolucion ? "Devolver pago" : texto, tono), "c-celda-estado"),
      celda(detalleDe(c), tono === "critical" ? "detalle critico" : "detalle"),
      celda(c.creado ? fecha.format(new Date(c.creado * 1000)) : "", "fecha"),
      celda(pesos.format(c.montoCentavos / 100), "monto num"),
      celda(acciones, "accion"),
    );
    filas.appendChild(tr);
  });
  animacion.iluminar.clear();
}

// Vista: la cifra cuenta desde su valor anterior (0 la primera vez) en 600 ms; sin movimiento, salta.
function contar(el, valor, formato) {
  const desde = Number(el.dataset.valor || 0);
  el.dataset.valor = String(valor);
  cancelAnimationFrame(el._cuadro);
  if (quieto.matches || desde === valor) { el.textContent = formato(valor); return; }
  const inicio = performance.now();
  const paso = (ahora) => {
    const t = Math.min(1, (ahora - inicio) / 600);
    const k = 1 - Math.pow(1 - t, 3);
    el.textContent = formato(t < 1 ? desde + (valor - desde) * k : valor);
    if (t < 1) el._cuadro = requestAnimationFrame(paso);
  };
  el._cuadro = requestAnimationFrame(paso);
}
const entero = (n) => String(Math.round(n));
const dinero = (centavos) => pesos.format(Math.round(centavos) / 100);

function pintarResumen(r) {
  $("metricas").dataset.hay = r && r.total ? "1" : "";
  $("metricas").style.display = !configurando && r && r.total ? "" : "none";
  if (!r) return;
  contar($("m-cobrado"), r.cobradoCentavos, dinero);
  contar($("m-pendientes"), r.pendientes, entero);
  contar($("m-revisar"), r.revisar, entero);
  $("m-revisar").classList.toggle("alerta", r.revisar > 0);
}

/** Solo para un pago ya confirmado. El recibo permanece disponible sin canvas. */
function celebrarCoDi(clave, plural = false) {
  const quieto = window.matchMedia("(prefers-reduced-motion: reduce)");
  if (quieto.matches || document.hidden || document.querySelector("canvas[data-codi-fx]")) return;
  const id = clave && "codi-fx:" + clave;
  try { if (id && sessionStorage.getItem(id)) return; } catch {}
  const canvas = document.createElement("canvas");
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const w = innerWidth, h = innerHeight;
  const dpr = Math.min(devicePixelRatio || 1, 2, Math.sqrt(2200000 / (w*h)));
  canvas.width = w*dpr;
  canvas.height = h*dpr;
  canvas.dataset.codiFx = "";
  canvas.setAttribute("aria-hidden", "true");
  canvas.style.cssText = "position:fixed;inset:0;width:100%;height:100%;z-index:2147483646;pointer-events:auto;opacity:0";
  ctx.scale(dpr,dpr);
  ctx.translate(w/2,h*.44);
  const u = Math.min(w/375,h/590,1.45);
  ctx.scale(u,u);
  const tau = 2*Math.PI;
  const clamp = x => Math.min(1,Math.max(0,x));
  const ease = x => 1-(1-clamp(x))**3;
  const mix = (a,b,t) => a+(b-a)*t;
  function luz(x,y,r,color) {
    const g = ctx.createRadialGradient(x,y,0,x,y,r);
    g.addColorStop(0,color);
    g.addColorStop(1,"transparent");
    ctx.fillStyle=g;
    ctx.fillRect(x-r,y-r,r*2,r*2);
  }
  function arco(r,inicio,fin,color,ancho) {
    ctx.beginPath();
    ctx.arc(0,0,r,inicio,fin);
    ctx.lineWidth=ancho;
    ctx.strokeStyle=color;
    ctx.stroke();
  }
  // Una nube determinista en perspectiva. Los puntos cercanos dejan una estela más larga.
  let seed = 8923;
  const azar = () => (seed=seed*16807%2147483647)/2147483647;
  const puntos = Array.from({length:w<600?210:340},()=>({
    a:azar()*tau, z:azar(), r:48+azar()*132, retardo:azar()*.23,
    color:["#5ffbd6","#adfaff","#fcffff","#76a4ff","#5deadd"][Math.floor(azar()*5)]
  }));
  // Logotipo vectorial de pey.mx/pey-white.svg, con su viewBox original.
  const logoPey = [
    new Path2D("M365.504 599.659C365.498 600.22 366.23 600.441 366.534 599.97C374.958 586.913 386.777 570.054 401.095 562.231C416.017 554.077 433.484 550 453.493 550C476.895 550 498.092 555.946 517.084 567.837C536.077 579.728 551 596.715 561.852 618.798C573.044 640.881 578.64 666.532 578.64 695.75C578.64 724.968 573.044 750.788 561.852 773.212C551 795.295 536.077 812.452 517.084 824.683C498.092 836.574 476.895 842.519 453.493 842.519C433.823 842.519 416.356 838.442 401.095 830.288C386.773 822.463 375.42 812.448 367.033 800.242C366.72 799.785 365.992 800.005 365.992 800.559V971.211C365.992 972.751 364.728 974 363.186 974C316.945 974 279 936.533 279 890.316V556.866C279 555.326 280.25 554.077 281.791 554.077H301.327C323.826 554.077 354.931 571.089 364.595 593.919C365.272 595.518 365.53 597.255 365.512 598.992L365.504 599.659ZM490.122 695.75C490.122 674.006 484.017 657.019 471.808 644.788C459.937 632.218 445.184 625.933 427.548 625.933C410.252 625.933 395.499 632.218 383.289 644.788C371.419 657.359 365.484 674.516 365.484 696.26C365.484 718.003 371.419 735.16 383.289 747.731C395.499 760.301 410.252 766.587 427.548 766.587C444.845 766.587 459.598 760.301 471.808 747.731C484.017 734.821 490.122 717.494 490.122 695.75Z"),
    new Path2D("M889.398 691.673C889.398 706.228 876.881 717.154 862.319 717.154H691.597C691.272 717.154 691.016 717.433 691.043 717.757C692.48 735.13 698.06 748.519 707.783 757.923C717.957 767.096 730.336 771.683 744.92 771.683C765.981 771.683 780.816 763.046 789.424 745.773C789.909 744.799 790.893 744.163 791.982 744.163H879.197C881.017 744.163 882.35 745.877 881.854 747.627C876.946 764.933 868.608 780.596 856.84 794.615C844.63 809.564 829.199 821.285 810.546 829.779C791.892 838.272 771.035 842.519 747.972 842.519C720.162 842.519 695.404 836.574 673.698 824.683C651.992 812.792 635.035 795.805 622.825 773.721C610.616 751.638 604.511 725.817 604.511 696.26C604.511 666.702 610.446 640.881 622.317 618.798C634.526 596.715 651.484 579.728 673.189 567.837C694.895 555.946 719.823 550 747.972 550C775.444 550 799.862 555.776 821.229 567.327C842.595 578.878 859.214 595.356 871.084 616.76C883.294 638.163 889.398 663.135 889.398 691.673ZM797.58 668.74C799.122 668.74 800.378 667.491 800.311 665.952C799.71 652.306 794.643 641.344 785.109 633.067C774.935 624.234 762.217 619.817 746.955 619.817C732.371 619.817 719.992 624.064 709.818 632.558C700.664 640.462 694.742 651.457 692.051 665.541C691.731 667.218 693.042 668.74 694.75 668.74H797.58Z"),
    new Path2D("M1217.21 554.077C1219.21 554.077 1220.56 556.116 1219.78 557.956L1065.02 922.494C1051.89 953.411 1021.54 973.49 987.941 973.49H954.077C952.052 973.49 950.701 971.403 951.531 969.557L1014.78 828.981C1014.84 828.84 1014.84 828.679 1014.78 828.536L901.025 557.947C900.252 556.109 901.603 554.077 903.598 554.077H938.203C973.271 554.077 1004.62 575.92 1016.76 608.805L1061.66 730.508C1061.84 730.995 1062.53 730.994 1062.71 730.507L1107.2 609.003C1119.28 576.015 1150.68 554.077 1185.83 554.077H1217.21Z"),
  ];
  function pintar(t) {
    ctx.globalAlpha=1;
    ctx.fillStyle="#030b14";
    ctx.fillRect(-w/u,-h/u,2*w/u,2*h/u);
    ctx.globalCompositeOperation="lighter";
    luz(0,0,340,"#00333e");
    luz(0,0,140,"#00605c");
    ctx.lineCap="round";
    const salida = ease((t-.24)/.88);
    for (const p of puntos) {
      const f = clamp((t-p.retardo)/1.4);
      const avance = ease((f-.105)/.86);
      const z = 2.6 - avance*(1.17+p.z*1.32);
      const a = p.a + (1-avance)*.76 + t*.055;
      const r = p.r/z;
      const x = Math.cos(a)*r, y = Math.sin(a)*r;
      const largo = 1+Math.min(.37, .042/z * Math.sin(avance*Math.PI)*3);
      const libre = clamp((Math.abs(y-116)-30)/34 + clamp((Math.abs(x)-118)/22));
      ctx.globalAlpha=(.06+.94*libre)*clamp(f*10)*(.23+.77*p.z)*(1-.72*clamp((t-1)/.68));
      ctx.strokeStyle=p.color;
      ctx.lineWidth=Math.min(4,(.34+p.z*.66)/z);
      ctx.beginPath();
      ctx.moveTo(x,y);
      ctx.lineTo(x*largo+.01,y*largo);
      ctx.stroke();
      if(p.z>.86) luz(x,y,5/z,"#14798488");
    }
    ctx.globalAlpha=1;
    const brillo = Math.exp(-(((t-.53)/.16)**2));
    ctx.save();
    ctx.scale(1,.035);
    luz(0,0,180,"rgba(91,255,225,"+brillo*.72+")");
    ctx.restore();
    ctx.save();
    ctx.scale(1,.38);
    ctx.rotate(t*.4);
    for(let i=0;i<3;i++) {
      const a=i*2.1+t*2.25;
      arco(54+salida*82+i*8,a,a+1.5,"#36ead93b",1);
      luz(Math.cos(a+1.5)*(136+i*8),Math.sin(a+1.5)*(136+i*8),7,"#88fff9");
    }
    ctx.restore();
    ctx.globalAlpha=(1-salida)*.65;
    arco(49+salida*142,0,tau,"#88fff9",1);
    ctx.globalAlpha=1;
    ctx.globalCompositeOperation="source-over";
    const k=ease((t-.05)/.54);
    ctx.save();
    ctx.scale(.55+.45*k,.55+.45*k);
    const disco=ctx.createLinearGradient(-32,-56,36,60);
    disco.addColorStop(0,"#3eaea5");disco.addColorStop(.33,"#0b444d");disco.addColorStop(.78,"#072633");disco.addColorStop(1,"#167c75");
    ctx.fillStyle=disco;
    ctx.beginPath();ctx.arc(0,0,56,0,tau);ctx.fill();
    arco(55,0,tau,"#a3ffef55",1);
    ctx.shadowColor="#29ffcf";ctx.shadowBlur=12*dpr;
    arco(55,-Math.PI/2,-Math.PI/2+tau*k,"#7cffe1",2.3);
    ctx.lineJoin="round";
    const trazo = ease((t-.36)/.46);
    if(trazo>0){
      ctx.strokeStyle="#efffff";ctx.lineWidth=6;
      ctx.beginPath();ctx.moveTo(-22,0);
      ctx.lineTo(mix(-22,-6,clamp(trazo*3)),16*clamp(trazo*3));
      if(trazo>1/3)ctx.lineTo(mix(-6,24,(trazo*3-1)/2),mix(16,-15,(trazo*3-1)/2));
      ctx.stroke();
    }
    ctx.restore();
    const texto=ease((t-.49)/.34);
    ctx.globalAlpha=texto;
    ctx.textAlign="center";
    ctx.fillStyle="#f4ffff";
    ctx.font="600 25px Montserrat, system-ui, sans-serif";
    ctx.shadowColor="#03111b";ctx.shadowBlur=12;
    ctx.fillText(plural?"Pagos confirmados":"Pago confirmado",0,113+10*(1-texto),328);
    ctx.font="500 15px Montserrat, system-ui, sans-serif";
    ctx.fillStyle="#a1e6de";
    ctx.save();
    ctx.translate(0,146+10*(1-texto));
    const leyenda="CoDi con";
    const ancho=ctx.measureText(leyenda).width;
    const marca=54;
    const inicioMarca=(ancho+9-marca)/2;
    ctx.textAlign="left";
    ctx.fillText(leyenda,-(ancho+9+marca)/2,0);
    ctx.translate(inicioMarca,-14);
    ctx.scale(marca/941,marca/941);
    ctx.translate(-279,-550);
    ctx.fillStyle="#ffffff";
    for(const parte of logoPey) ctx.fill(parte);
    ctx.restore();
    ctx.shadowBlur=0;
    canvas.style.opacity=String(clamp(t/.14)*clamp((1.98-t)/.39));
  }
  let frame, inicio;
  const fin = () => {
    cancelAnimationFrame(frame);
    clearTimeout(limite);
    canvas.remove();
    for (const evento of eventos) window.removeEventListener(evento,fin);
    quieto.removeEventListener("change",fin);
  };
  function animar(ahora) {
    if(inicio===undefined) {
      inicio=ahora;
      try { if(id) sessionStorage.setItem(id,"1"); } catch {}
    }
    const t=(ahora-inicio)/1000;
    if(t>=1.98){fin();return;}
    pintar(t);
    frame=requestAnimationFrame(animar);
  }
  const eventos=["pointerdown","keydown","wheel","pagehide","orientationchange"];
  for(const evento of eventos) window.addEventListener(evento,fin,{passive:true});
  quieto.addEventListener("change",fin);
  const limite=setTimeout(fin,2400);
  document.body.appendChild(canvas);
  frame=requestAnimationFrame(animar);
  return fin;
}

let cierreConfirmacion;
function avisarPagos(pagos) {
  const aviso = $("confirmacion");
  const tarjeta = $("sello").content.cloneNode(true);
  const uno = pagos.length === 1;
  tarjeta.querySelector("strong").textContent = uno ? "Pago confirmado con CoDi" : pagos.length + " pagos confirmados con CoDi";
  tarjeta.querySelector("span").textContent =
    (uno ? (pagos[0].pedido || pagos[0].pedidoId) + " · " : "") +
    dinero(pagos.reduce((total, c) => total + c.montoCentavos, 0)) + " MXN";
  aviso.replaceChildren(tarjeta);
  celebrarCoDi(null, !uno);
  clearTimeout(cierreConfirmacion);
  cierreConfirmacion = setTimeout(() => aviso.replaceChildren(), 5600);
}

async function cargarPagina(indice) {
  const pagos = [];
  const cursor = estadoLista.paginas[indice];
  const datos = await api("/api/admin/cobros" + (cursor ? "?cursor=" + encodeURIComponent(cursor) : ""));
  // Misma página recargada: se iluminan las filas nuevas y las que pasaron a pagado.
  if (animacion.conocidos && animacion.indice === indice) {
    for (const c of datos.cobros) {
      const antes = animacion.conocidos.get(c.pedidoId);
      if (antes === "PENDIENTE" && FILTROS.PAGADO(c) && !FILTROS.REVISAR(c)) pagos.push(c);
      if (antes === undefined || (antes !== c.estado && c.estado === "PAGADO")) animacion.iluminar.add(c.pedidoId);
    }
  } else {
    animacion.entrar = true;
  }
  animacion.conocidos = new Map(datos.cobros.map((c) => [c.pedidoId, c.estado]));
  animacion.indice = indice;
  estadoLista.indice = indice;
  estadoLista.filas = datos.cobros;
  estadoLista.siguiente = datos.siguiente;
  if (datos.siguiente) estadoLista.paginas[indice + 1] = datos.siguiente;
  if (datos.resumen) pintarResumen(datos.resumen);
  pintarFilas();
  if (pagos.length) avisarPagos(pagos);
  return pagos;
}

function fallo(err) {
  if (err.status === 401 || err.status === 403) {
    $("permiso-texto").textContent = err.status === 403 ? err.message : "Vuelve a abrir la app desde Shopify.";
    mostrar("v-permiso");
  } else {
    $("error-texto").textContent = err.message;
    mostrar("v-error");
  }
}

async function cargar() {
  mostrar("v-carga");
  ocupado($("btn-actualizar"), true);
  animacion.entrar = true;
  try {
    pintarEstado(await api("/api/admin/estado"));
    estadoLista.paginas = [null];
    await cargarPagina(0);
    mostrar("contenido");
  } catch (err) {
    fallo(err);
  } finally {
    ocupado($("btn-actualizar"), false);
  }
}

async function guardar(event) {
  if (event) event.preventDefault();
  const boton = $("btn-guardar");
  ocupado(boton, true);
  try {
    const estado = await api("/api/admin/config", {
      method: "POST",
      body: JSON.stringify({
        apiKey: $("api-key").value || "",
        webhookSecret: $("whsec").value || "",
        metodoPago: $("metodo").value || "",
        vigenciaMinutos: $("minutos").value || "",
      }),
    });
    $("api-key").value = "";
    $("whsec").value = "";
    pintarEstado(estado);
    window.shopify?.saveBar?.hide?.("config");
    window.shopify?.toast.show("Cambios guardados");
  } catch (err) {
    if (err.status === 403) fallo(err);
    window.shopify?.toast.show(err.message, { isError: true });
  } finally {
    ocupado(boton, false);
  }
}

async function consultar(pedidoId, boton) {
  ocupado(boton, true);
  try {
    const r = await api("/api/admin/cobros/consultar", { method: "POST", body: JSON.stringify({ pedidoId }) });
    const pagos = await cargarPagina(estadoLista.indice);
    if (!pagos.some(c => c.pedidoId === pedidoId)) {
      window.shopify?.toast.show(r.resultado === "PAGADO" ? "Pago confirmado" : "Sin pagos nuevos");
    }
  } catch (err) {
    if (err.status === 403) fallo(err);
    window.shopify?.toast.show(err.message, { isError: true });
  } finally {
    ocupado(boton, false);
  }
}

function quitarFiltros() {
  estadoLista.filtro = null;
  estadoLista.texto = "";
  $("buscar").value = "";
  pintarFilas();
}

async function cambiarPagina(indice, boton) {
  ocupado(boton, true);
  try {
    await cargarPagina(indice);
    seccion(false);
    $("cobros").scrollIntoView({ block: "start" });
  } catch (err) {
    fallo(err);
  } finally {
    ocupado(boton, false);
    pintarPaginas();
  }
}

for (const id of Object.keys(FILTROS)) {
  $("f-" + id).addEventListener("click", () => {
    estadoLista.filtro = estadoLista.filtro === id ? null : id;
    animacion.entrar = true;
    pintarFilas();
  });
}
for (const b of document.querySelectorAll(".segmento")) {
  b.addEventListener("click", () => {
    const filtro = b.dataset.filtro || null;
    if (filtro === estadoLista.filtro) return;
    estadoLista.filtro = filtro;
    animacion.entrar = true;
    pintarFilas();
  });
}
for (const ojo of document.querySelectorAll(".ojo")) {
  ojo.addEventListener("click", () => {
    const campo = $(ojo.dataset.campo);
    const ver = campo.type === "password";
    campo.type = ver ? "text" : "password";
    ojo.setAttribute("aria-pressed", String(ver));
  });
}
$("buscar").addEventListener("input", (e) => { estadoLista.texto = e.currentTarget.value || ""; pintarFilas(); });
$("btn-limpiar").addEventListener("click", quitarFiltros);
$("btn-limpiar-vacio").addEventListener("click", quitarFiltros);
$("btn-siguiente").addEventListener("click", (e) => cambiarPagina(estadoLista.indice + 1, e.currentTarget));
$("btn-anterior").addEventListener("click", (e) => cambiarPagina(estadoLista.indice - 1, e.currentTarget));
$("config").addEventListener("submit", guardar);
$("config").addEventListener("reset", () => setTimeout(cargar, 0));
$("btn-actualizar").addEventListener("click", cargar);
$("btn-reintentar").addEventListener("click", cargar);
$("btn-reabrir").addEventListener("click", cargar);
$("btn-configurar").addEventListener("click", () => {
  seccion(true);
  $("api-key").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "center" });
  $("api-key").focus({ preventScroll: true });
});
$("btn-copiar").addEventListener("click", async () => {
  await navigator.clipboard.writeText($("url-webhook").value);
  window.shopify?.toast.show("URL copiada");
});
cargar();
</script>
</body>
</html>
"""


def render_admin_page(client_id: str, *, app_bridge: bool = True, extra_head: str = "") -> str:
    """HTML del panel. `app_bridge=False` y `extra_head` solo se usan para la vista previa local."""
    font = Path(__file__).with_name("montserrat-latin.woff2").read_bytes()
    head = _HEAD.replace("__FONT__", base64.b64encode(font).decode("ascii"))
    head = head.replace("__CLIENT_ID__", html.escape(client_id, quote=True))
    head = head.replace("__BRIDGE__", (_BRIDGE if app_bridge else "") + extra_head)
    return head + _BODY
