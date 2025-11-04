"""Proof upload/compression helpers."""

from __future__ import annotations

import io
import os
from pathlib import Path
from typing import Any, Tuple

from flask import current_app

try:  # Optional dependency
    from PIL import Image, ImageFile, ImageOps, UnidentifiedImageError  # type: ignore
except Exception:  # pragma: no cover - dependency optional at runtime
    Image = None  # type: ignore
    ImageOps = None  # type: ignore
    ImageFile = None  # type: ignore
    UnidentifiedImageError = Exception  # type: ignore
else:  # pragma: no cover - only runs when pillow available
    try:
        ImageFile.LOAD_TRUNCATED_IMAGES = True  # type: ignore[attr-defined]
    except Exception:
        pass

if "Image" in globals() and Image is not None:  # pragma: no cover - depends on pillow
    _Resampling = getattr(Image, "Resampling", Image)
    PROOF_RESAMPLE = getattr(_Resampling, "LANCZOS", getattr(Image, "LANCZOS", None))
else:
    PROOF_RESAMPLE = None


class ProofError(ValueError):
    pass


def _resample_choice() -> int:
    if PROOF_RESAMPLE is not None:
        return PROOF_RESAMPLE
    if Image is not None:
        return getattr(Image, "LANCZOS", getattr(Image, "BICUBIC", getattr(Image, "NEAREST", 1)))
    return 1


def _upload_dir() -> Path:
    directory = Path(current_app.config["UPLOAD_DIR"])
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def compress_proof_image(data: bytes) -> Tuple[bytes, str]:
    if Image is None:
        raise ProofError("pil_not_available")
    try:
        with Image.open(io.BytesIO(data)) as img:  # type: ignore[attr-defined]
            if ImageOps is not None:
                try:
                    img = ImageOps.exif_transpose(img)  # type: ignore[arg-type]
                except Exception:
                    pass
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGB")
            elif img.mode == "RGBA":
                img = img.convert("RGB")
            width, height = img.size
            longest = max(width, height)
            max_dim = int(current_app.config.get("PROOF_MAX_DIM", 1600))
            if max_dim and longest > max_dim:
                scale = max_dim / float(longest)
                new_size = (max(1, int(width * scale)), max(1, int(height * scale)))
                img = img.resize(new_size, _resample_choice())
            output = io.BytesIO()
            quality = int(current_app.config.get("PROOF_WEBP_QUALITY", 82))
            img.save(output, format="WEBP", quality=quality, method=6)
            return output.getvalue(), ".webp"
    except (UnidentifiedImageError, OSError) as exc:  # type: ignore[arg-type]
        raise ProofError("proof_invalid") from exc


def store_proof_upload(file_storage: Any) -> str:
    filename_hint = str(getattr(file_storage, "filename", "") or "")
    mimetype = (getattr(file_storage, "mimetype", "") or "").lower()
    if mimetype and not mimetype.startswith("image/"):
        raise ProofError("proof_not_image")
    try:
        file_storage.stream.seek(0)  # type: ignore[attr-defined]
    except Exception:
        pass
    raw = file_storage.read()  # type: ignore[attr-defined]
    if not raw:
        raise ProofError("proof_empty")
    max_bytes = int(current_app.config.get("PROOF_MAX_BYTES", 4 * 1024 * 1024))
    if len(raw) > max_bytes:
        raise ProofError("proof_too_large")
    ext = "".join(Path(filename_hint).suffixes)[:10] or ".jpg"
    payload = raw
    if Image is not None:
        payload, ext = compress_proof_image(raw)
    filename = f"trf_{os.urandom(4).hex()}{ext}"
    destination = _upload_dir() / filename
    destination.write_bytes(payload)
    return f"/uploads/proofs/{filename}"

