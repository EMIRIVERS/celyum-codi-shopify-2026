// Escribe la URL del backend (salida de `cdk deploy`) en shopify.app.toml y en la extensión.
// Uso: node scripts/configurar.mjs [https://xxxx.execute-api.us-east-1.amazonaws.com]
// Sin argumento, la toma de infra/cdk-outputs.json (cdk deploy --outputs-file cdk-outputs.json).
import {readFileSync, writeFileSync, existsSync} from 'node:fs';
import {dirname, join} from 'node:path';
import {fileURLToPath} from 'node:url';

const raiz = join(dirname(fileURLToPath(import.meta.url)), '..');

function urlDelBackend() {
  if (process.argv[2]) return process.argv[2];
  const salidas = join(raiz, 'infra', 'cdk-outputs.json');
  if (!existsSync(salidas)) {
    throw new Error('No existe infra/cdk-outputs.json. Corre cdk deploy con --outputs-file cdk-outputs.json o pasa la URL.');
  }
  const datos = JSON.parse(readFileSync(salidas, 'utf8'));
  const url = datos.CodiShopify?.ApiUrl;
  if (!url) throw new Error('infra/cdk-outputs.json no trae CodiShopify.ApiUrl');
  return url;
}

const base = urlDelBackend().replace(/\/+$/, '');
if (!/^https:\/\/[a-z0-9.-]+(\/[\w-]+)*$/i.test(base)) {
  throw new Error(`URL inválida: ${base}`);
}

const toml = join(raiz, 'shopify.app.toml');
let texto = readFileSync(toml, 'utf8');
texto = texto
  .replace(/https:\/\/[^"\s]+\/app(?=")/g, `${base}/app`)
  .replace(/https:\/\/[^"\s]+\/webhooks\/shopify(?=")/g, `${base}/webhooks/shopify`);
writeFileSync(toml, texto);

const config = join(raiz, 'extensions', 'codi-pago', 'src', 'config.ts');
writeFileSync(
  config,
  `// URL del backend en AWS (salida ApiUrl de \`cdk deploy\`).\n` +
    `// La escribe \`node scripts/configurar.mjs\` después del despliegue; no se edita a mano.\n` +
    `export const BACKEND_URL = '${base}';\n`,
);

console.log(`Listo. Backend: ${base}`);
console.log('  shopify.app.toml -> application_url, redirect_urls y webhooks');
console.log('  extensions/codi-pago/src/config.ts -> BACKEND_URL');
