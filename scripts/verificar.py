"""Verificación local. No ejecuta deploy ni crea pedidos."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

root = Path(__file__).resolve().parents[1]
infra = root / "infra"
shopify = (root / "shopify.app.toml").exists()
env = dict(
    os.environ,
    PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"],
    AWS_EC2_METADATA_DISABLED="true",
    CDK_DISABLE_NOTICES="true",
    AWS_DEFAULT_REGION="us-east-2",
    AWS_REGION="us-east-2",
)
for key in list(env):
    if key.startswith(
        ("AWS_ACCESS_", "AWS_SECRET_", "AWS_SESSION_", "AWS_PROFILE", "CDK_DEFAULT_")
    ):
        env.pop(key)
env.update(AWS_CONFIG_FILE=os.devnull, AWS_SHARED_CREDENTIALS_FILE=os.devnull)


def run(cwd, *cmd):
    subprocess.run(cmd, cwd=cwd, env=env, check=True)


npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
cdk = infra / "node_modules/.bin" / ("cdk.cmd" if os.name == "nt" else "cdk")
if "--solo-paquete" not in sys.argv:
    for folder in ("backend", "infra"):
        run(
            root / folder,
            sys.executable,
            "-m",
            "pytest",
            "-o",
            "addopts=",
            "-q",
            "tests",
        )
flags = (
    ["-c", "shopifyClientId=revision-local"]
    if shopify
    else [
        "-c",
        "region=us-east-2",
        "-c",
        "demo_store=true",
        "-c",
        "demo_domain=example.org",
    ]
)
run(infra, cdk, "synth", "--quiet", *flags)
out = infra / "cdk.out"
stacks = (
    {"CodiShopify": (6, 1)}
    if shopify
    else {"PeyCodiBackend": (4, 3), "PeyCodiDemoStore": (0, 0)}
)
for name, (functions, tables) in stacks.items():
    resources = json.loads(
        (out / (name + ".template.json")).read_text(encoding="utf8")
    )["Resources"]
    types = [v["Type"] for v in resources.values()]
    assert types.count("AWS::DynamoDB::Table") == tables
    assert types.count("AWS::Lambda::Function") == functions
    if functions:
        assert types.count("AWS::ApiGatewayV2::Api") == 1
        assert all(
            v["Properties"]["Runtime"] == "python3.12"
            for v in resources.values()
            if v["Type"] == "AWS::Lambda::Function"
        )
    else:
        assert "AWS::Lightsail::Instance" in types
    print(name, len(resources), "recursos")
with zipfile.ZipFile(out / ("shopify.zip" if shopify else "footwear.zip")) as z:
    assert z.testzip() is None
    if shopify:
        with tempfile.TemporaryDirectory() as tmp:
            z.extractall(tmp)
            p = Path(tmp)
            run(p, "node", "scripts/configurar.mjs", "https://example.org")
            assert "https://example.org/app" in (p / "shopify.app.toml").read_text(
                encoding="utf8"
            )
            assert "https://example.org" in (
                p / "extensions/codi-pago/src/config.ts"
            ).read_text(encoding="utf8")
            run(p, npm, "ci", "--no-audit", "--no-fund")
            run(p, npm, "run", "typecheck")
    else:
        assert len(json.loads(z.read("catalogo/catalog.json"))) == 12
        assert b"https://example.org" in z.read("footwear-coleccion/coleccion.php")
        for f in [
            "instalar.sh",
            "importar-catalogo.php",
            "footwear-coleccion/inicio.js",
            "footwear-store/footwear-store.php",
            "pey-codi-woocommerce/pey-codi-woocommerce.php",
        ]:
            assert f in z.namelist()
        assert not any("probe.php" in f for f in z.namelist())
        run(root, sys.executable, "scripts/build_plugin_zip.py")
print("Verificación local completa")
