"""Empaquetado del backend de Python para Lambda sin Docker.

Instala las dependencias con wheels para Linux (arm64, Python 3.12) y copia el código. Si el
empaquetado local falla, CDK usa la imagen oficial de Lambda en Docker como respaldo.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import jsii
from aws_cdk import BundlingOptions, ILocalBundling
from aws_cdk import aws_lambda as lambda_

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
PYTHON_VERSION = "3.12"
PLATFORM = "manylinux2014_aarch64"


@jsii.implements(ILocalBundling)
class LocalPythonBundling:
    def __init__(self, backend_dir: Path = BACKEND_DIR):
        self.backend_dir = backend_dir

    def try_bundle(self, output_dir: str, *args, **kwargs) -> bool:  # noqa: D401 (firma de jsii)
        out = Path(output_dir)
        try:
            subprocess.run(
                [
                    sys.executable, "-m", "pip", "install",
                    "--quiet", "--disable-pip-version-check",
                    "--requirement", str(self.backend_dir / "requirements.txt"),
                    "--target", str(out),
                    "--platform", PLATFORM,
                    "--implementation", "cp",
                    "--python-version", PYTHON_VERSION,
                    "--only-binary=:all:",
                    "--upgrade",
                ],
                check=True,
            )
            # Lanzadores de consola que pip crea para el sistema local; Lambda no los usa.
            shutil.rmtree(out / "bin", ignore_errors=True)
            shutil.copytree(
                self.backend_dir / "src" / "codi",
                out / "codi",
                dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
            return True
        except (OSError, subprocess.CalledProcessError) as exc:
            print(f"Empaquetado local falló ({exc}); se usará Docker.", file=sys.stderr)
            return False


def backend_code() -> lambda_.Code:
    return lambda_.Code.from_asset(
        str(BACKEND_DIR),
        exclude=[".venv", ".venv/**", "tests", "tests/**", "build", "build/**", "**/__pycache__",
                 ".pytest_cache", ".pytest_cache/**"],
        bundling=BundlingOptions(
            image=lambda_.Runtime.PYTHON_3_12.bundling_image,
            platform="linux/arm64",
            command=[
                "bash", "-c",
                "pip install --no-cache-dir -r requirements.txt -t /asset-output "
                "&& cp -r src/codi /asset-output/codi",
            ],
            local=LocalPythonBundling(),
        ),
    )

