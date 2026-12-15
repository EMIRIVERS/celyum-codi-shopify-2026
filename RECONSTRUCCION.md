# Prueba de reconstrucción de los bounties de pey

**8 de diciembre de 2026 · AWS us-east-2**

Con las fuentes actuales de trabajo se regeneraron los tres stacks y se ejecutaron 23 pruebas de infraestructura. Los 122 recursos coinciden con las plantillas de producción en identificador lógico y tipo. Se compararon también las propiedades de cada recurso. El backend se puede reconstruir. Para reconstruir las tiendas públicas completas aún se necesitan archivos y operaciones fuera de CDK.

## Resultados

| Pila | Recursos en la plantilla reconstruida y publicada | Diferencias observadas en las propiedades |
| --- | ---: | --- |
| PeyCodiBackend | 51 en ambas | Cambia la descripción de un secreto y la referencia al paquete de las cuatro Lambdas. Las cuatro funciones desplegadas comparten el mismo paquete. Al comparar su contenido se encontraron exactamente dos archivos distintos, bin/idna.exe y bin/normalizer.exe. Todos los archivos bajo codi/ y el resto de dependencias coinciden byte por byte. |
| PeyCodiDemoStore | 3 en ambas | Coinciden todas las propiedades de los recursos de la plantilla, incluido el arranque de Lightsail. El contenido que se instala posteriormente dentro de WordPress requiere una comprobación aparte. |
| CodiShopify | 68 en ambas | Cambian únicamente dos descripciones de funciones. Coinciden las referencias a los paquetes de Lambda. |

El cotejo se hizo contra las plantillas que devuelve CloudFormation. También se leyó el paquete desplegado de las Lambdas de WooCommerce y se consultaron los plugins activos con WP-CLI. Esta prueba no incluye crear una cuenta AWS desde cero, ejecutar un despliegue nuevo, certificar el estado interno de cada recurso ni realizar un pago. Los requisitos publicados están en [Premios y bounties de pey](https://pey.build/prizes).

## Cómo repetir la prueba sin aprovisionar recursos

Usar Windows con Python 3.11, Node, npm y dos directorios limpios, uno por proyecto. La consulta de producción requiere AWS CLI autenticada con permisos de lectura. La compilación de la extensión requiere Shopify CLI. Partir de las fuentes de trabajo que se entregarán al jurado. Copiar código, manifiestos y archivos de bloqueo. Excluir credenciales, node_modules, entornos virtuales, dist y cdk.out. Las instrucciones siguientes se ejecutan en PowerShell.

**WooCommerce.** En la raíz de la copia de pey-codi-woocommerce:

~~~powershell
python -m venv .venv
$env:PATH = "$PWD\.venv\Scripts;$env:PATH"
python -m pip install -r infra/requirements.txt
python scripts/build_plugin_zip.py
Set-Location infra
npm ci --no-audit --no-fund
.\node_modules\.bin\cdk.cmd synth PeyCodiBackend PeyCodiDemoStore --quiet -c region=us-east-2 -c demo_store=true -c demo_domain=codi-demo.celyum.com
python -m pytest -q tests
~~~

Se obtuvo el ZIP instalable del plugin CoDi y pasaron **15 pruebas**. Empezar sin backend/dist es importante porque el empaquetador reutiliza ese directorio si ya existe.

**Shopify.** En la raíz de la copia de pey-codi-shopify, con la configuración codi-con-pey que corresponde a la app:

~~~powershell
python -m venv .venv
$env:PATH = "$PWD\.venv\Scripts;$env:PATH"
python -m pip install -r infra/requirements.txt pytest
npm ci --no-audit --no-fund
npm run typecheck
shopify app build --config codi-con-pey
$cliente = python -c "import pathlib,tomllib; print(tomllib.loads(pathlib.Path('shopify.app.codi-con-pey.toml').read_text(encoding='utf-8-sig'))['client_id'])"
Set-Location infra
$env:AWS_REGION = 'us-east-2'
$env:AWS_DEFAULT_REGION = 'us-east-2'
npm ci --no-audit --no-fund
.\node_modules\.bin\cdk.cmd synth CodiShopify --quiet -c "shopifyClientId=$cliente"
python -m pytest -q tests
~~~

Pasaron **8 pruebas**, la comprobación TypeScript y la compilación de la extensión codi-pago. En Shopify, pytest se instala aparte de infra/requirements.txt. En ambos proyectos se resolvió aws-cdk-lib 2.278.0. Las dependencias Python incluyen rangos abiertos, por lo que deben fijarse si se desea repetir en otra fecha con exactamente las mismas versiones.

**Comparación con producción.** Usar cloudformation get-template en us-east-2 para cada nombre de pila. Leer Resources de la plantilla devuelta y de infra/cdk.out/<pila>.template.json. Comparar conjuntos de identificadores, Type y todas las Properties. Una coincidencia de plantilla no certifica que las tiendas conserven su configuración interna. Evitar publicar las plantillas completas o respaldos de configuración de las tiendas como evidencia pública.

## Pasos propios de las tiendas

**Celyum Footwear.** CDK define la instancia, su IP y un arranque que instala WooCommerce y Storefront, selecciona MXN y configura las rutas. Para reproducir la tienda que vio el jurado también se requiere:

1. Apuntar el DNS a la instancia y habilitar HTTPS para el dominio de destino.
2. Instalar el ZIP de la pasarela CoDi y los plugins del aparador footwear-store y footwear-coleccion. Los tres se encontraron activos en producción, junto con WooCommerce 11.3.1. El tema activo es Storefront 4.6.2.
3. Importar los productos variables, sus tallas, precios e imágenes. Entregar el catálogo y los medios junto con infra/importar-catalogo.php. El importador actual comprueba el dominio exacto de producción y requiere adaptación explícita para una tienda de ensayo.
4. Vincular el comercio con el backend, configurar la pasarela y registrar el webhook de pey con credenciales de la tienda de ensayo. Conservar los secretos en los sistemas destinados a ello.

**Juliette.** CDK define el backend AWS. Para reproducir la experiencia se necesita además:

1. Tener una app y una tienda Shopify autorizadas. Asignar el identificador de esa app a CDK y guardar su secreto en Secrets Manager.
2. Vincular la URL del backend con la configuración que realmente se publicará y con la extensión. scripts/configurar.mjs modifica shopify.app.toml; revisar también shopify.app.codi-con-pey.toml cuando se use ese perfil.
3. Publicar la versión de la app y de su extensión mediante Shopify, instalarla con los permisos de pedidos, habilitar CoDi como método manual y colocar los bloques de agradecimiento y estado del pedido.
4. Configurar la cuenta de pey y su webhook. Para reproducir la demo visual, publicar los archivos del tema de Juliette y preparar el Ánfora con sus piedras. El cobro separado de un centavo referencia una variante específica de la tienda y necesita el identificador correcto en una tienda nueva.
5. Verificar los recursos compartidos de la guía. Parte de los audios y el enlace de regreso se sirven desde handoff.celyum.com.

## Qué debe incluir la entrega al jurado

La prueba utilizó archivos actuales de trabajo y copias limpias de las dependencias. Un clon de los commits locales bf0ec7d (WooCommerce) y 7e6132b (Shopify) por sí solo no reproduce esas fuentes. En WooCommerce hay cambios sin registrar en los stacks y archivos del aparador fuera de Git. En Shopify, la configuración codi-con-pey está fuera de Git y hay cambios en la extensión. El tema de Juliette además vive en otro repositorio.

Antes de entregar una referencia de Git al jurado, preparar una revisión identificable con los cambios y los activos necesarios, revisar los archivos de configuración para excluir secretos y volver a correr estas instrucciones desde un clon de esa revisión. Si el jurado exige aprovisionamiento integral, falta un ensayo de instalación en destinos nuevos y aislados. La igualdad de recursos observada aquí no acredita ese paso.

**Pregunta para la organización.** «Para los bounties de WordPress y Shopify, desplegamos la infraestructura AWS con CDK. ¿La instalación de los plugins y del catálogo en WordPress, y la publicación de la app, extensión y tema en Shopify, pueden realizarse mediante las herramientas nativas de cada plataforma? ¿O esperan que esos pasos también se inicien desde CDK?»
