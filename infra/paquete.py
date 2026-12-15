"""Entrega de la app y extensión sin node_modules, sesiones locales ni secretos."""

from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]


def empaquetar(salida: Path, client_id: str):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", client_id):
        raise ValueError("shopifyClientId inválido")
    with ZipFile(salida, "w", ZIP_DEFLATED) as z:
        for name in (
            "package.json",
            "package-lock.json",
            "scripts/configurar.mjs",
            "RECONSTRUCCION.md",
        ):
            z.write(ROOT / name, name)
        config = (ROOT / "shopify.app.toml").read_text(encoding="utf8")
        config = re.sub(
            r'^client_id = ".*"$', f'client_id = "{client_id}"', config, flags=re.M
        )
        z.writestr("shopify.app.toml", config)
        for carpeta in ("extensions/codi-pago", "tema-juliette/assets"):
            for f in sorted((ROOT / carpeta).rglob("*")):
                rel = f.relative_to(ROOT)
                if (
                    f.is_file()
                    and f.suffix
                    in {".toml", ".tsx", ".ts", ".json", ".js", ".mp3", ".svg", ".md"}
                    and not any(
                        x.startswith(".") or x in {"node_modules", "dist"}
                        for x in rel.parts
                    )
                ):
                    z.write(f, rel)
