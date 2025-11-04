"""Generate optimized catalog assets (WebP thumbs/full) from original images.

- Keeps originals untouched under assets/productos
- Outputs WebP variants under assets/optimized/<slug>/{thumbs,full}
- Updates data/catalog.json to point at the optimized assets and saves a backup
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from PIL import Image, ImageFile, ImageOps

ImageFile.LOAD_TRUNCATED_IMAGES = True

ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = ROOT / "data" / "catalog.json"
ASSETS_ROOT = ROOT / "assets"
ORIGINALS_ROOT = ASSETS_ROOT / "productos"
OUTPUT_ROOT = ASSETS_ROOT / "optimized"

THUMB_VARIANTS: Sequence[Tuple[str, int]] = (("cover.webp", 480), ("cover@2x.webp", 960))
FULL_MAX = 1400
WEBP_OPTIONS = {"format": "WEBP", "quality": 82, "method": 6}
REMOTE_PREFIXES = ("http://", "https://", "data:")


@dataclass
class ProductImages:
    product_id: str
    sources: List[Path]
    remote_sources: List[str]


def slugify(value: str) -> str:
    out: List[str] = []
    for ch in value.lower():
        if ch.isalnum():
            out.append(ch)
        elif ch in (" ", "-", "_"):
            out.append("-")
    slug = "".join(out).strip("-")
    return slug or "producto"


def is_remote(path: str) -> bool:
    return any(path.startswith(prefix) for prefix in REMOTE_PREFIXES)


def collect_sources(product: Dict[str, object], fallback: Optional[Dict[str, object]] = None) -> ProductImages:
    pid = str(product.get("id") or product.get("name") or "producto")
    seen: List[str] = []
    local_paths: List[Path] = []
    remote_paths: List[str] = []

    def handle(entry: object) -> None:
        if not isinstance(entry, str):
            return
        item = entry.strip()
        if not item or item in seen:
            return
        seen.append(item)
        if is_remote(item):
            remote_paths.append(item)
            return
        if item.startswith("assets/optimized/"):
            return
        src_path = ROOT / item
        if not src_path.exists():
            print(f"[WARN] Missing image for {pid}: {item}")
            return
        local_paths.append(src_path)

    handle(product.get("image"))
    items = product.get("images") or []
    if isinstance(items, Iterable):
        for entry in items:
            handle(entry)

    if fallback and not local_paths:
        handle(fallback.get("image"))
        fb_items = fallback.get("images") or []
        if isinstance(fb_items, Iterable):
            for entry in fb_items:
                handle(entry)

    return ProductImages(product_id=pid, sources=local_paths, remote_sources=remote_paths)


def _handle_remove_readonly(func, path, exc):
    try:
        os.chmod(path, 0o700)
        func(path)
    except Exception:
        raise


def ensure_output_root(clean: bool) -> None:
    if clean and OUTPUT_ROOT.exists():
        shutil.rmtree(OUTPUT_ROOT, onerror=_handle_remove_readonly)
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)


def resize_and_save(src: Path, dest: Path, max_dim: int) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as img:
        img.load()
        try:
            img = ImageOps.exif_transpose(img)  # type: ignore[attr-defined]
        except Exception:
            pass
        if img.mode in ("RGBA", "LA"):
            base = img.convert("RGBA")
        else:
            base = img.convert("RGB")
        width, height = base.size
        longest = max(width, height)
        if longest > max_dim:
            scale = max_dim / float(longest)
            new_size = (max(1, int(width * scale)), max(1, int(height * scale)))
            base = base.resize(new_size, Image.Resampling.LANCZOS)
        base.save(dest, **WEBP_OPTIONS)


def process_product(product: Dict[str, object], clean: bool, fallback: Optional[Dict[str, object]] = None) -> None:
    pid = str(product.get("id") or product.get("name") or "producto")
    slug = slugify(pid)
    bundle = collect_sources(product, fallback)

    if not bundle.sources and not bundle.remote_sources:
        return

    output_dir = OUTPUT_ROOT / slug
    if clean and output_dir.exists():
        shutil.rmtree(output_dir)

    optimized_full: List[str] = []
    for idx, src in enumerate(bundle.sources, start=1):
        filename = f"{idx:02d}.webp"
        full_dest = output_dir / "full" / filename
        resize_and_save(src, full_dest, FULL_MAX)
        optimized_full.append(full_dest.relative_to(ROOT).as_posix())

    if optimized_full:
        product["images"] = optimized_full
        # First image is our cover source
        cover_src = bundle.sources[0]
        thumb_dir = output_dir / "thumbs"
        for name, max_dim in THUMB_VARIANTS:
            dest = thumb_dir / name
            resize_and_save(cover_src, dest, max_dim)
        product["image"] = (thumb_dir / THUMB_VARIANTS[0][0]).relative_to(ROOT).as_posix()
        product["image_2x"] = (thumb_dir / THUMB_VARIANTS[1][0]).relative_to(ROOT).as_posix()
    elif bundle.remote_sources:
        # Preserve remote entries; nothing to optimize locally
        product["images"] = bundle.remote_sources
        if bundle.remote_sources:
            product["image"] = bundle.remote_sources[0]
    else:
        # No sources -> leave as-is
        pass


def update_catalog(clean: bool) -> None:
    if not CATALOG_PATH.exists():
        raise FileNotFoundError(f"No catalog found at {CATALOG_PATH}")
    data = json.loads(CATALOG_PATH.read_text(encoding="utf-8-sig"))
    products = data.get("products")
    if not isinstance(products, list):
        raise ValueError("catalog.json does not contain a products list")

    backup_path = CATALOG_PATH.with_suffix(".json.bak")
    source_lookup: Dict[str, Dict[str, object]] = {}
    if backup_path.exists():
        try:
            backup_data = json.loads(backup_path.read_text(encoding="utf-8-sig"))
            src_products = backup_data.get("products")
            if isinstance(src_products, list):
                for entry in src_products:
                    if isinstance(entry, dict) and entry.get("id"):
                        source_lookup[str(entry.get("id"))] = entry
        except Exception:
            source_lookup = {}
    else:
        shutil.copy2(CATALOG_PATH, backup_path)
        for entry in products:
            if isinstance(entry, dict) and entry.get("id"):
                source_lookup[str(entry.get("id"))] = dict(entry)

    ensure_output_root(clean)

    for product in products:
        if isinstance(product, dict):
            fallback = source_lookup.get(str(product.get("id")))
            process_product(product, clean=clean, fallback=fallback)

    CATALOG_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Catalog optimized.")
    print(f"Backup at {backup_path}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Optimize catalog images to WebP variants.")
    parser.add_argument(
        "--no-clean", action="store_true", help="Do not delete existing optimized assets before processing"
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    update_catalog(clean=not args.no_clean)


if __name__ == "__main__":
    main()
