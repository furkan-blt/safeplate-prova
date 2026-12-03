"""KVKK md. 4/12 & EU AI Act uyum katmani: Bellekte EXIF (GPS, cihaz) temizleme."""
from __future__ import annotations

import io
from PIL import Image, ImageOps


def strip_exif_and_optimize(image_bytes: bytes, max_dim: int = 1280) -> tuple[bytes, dict]:
    """
    Fotograftaki tum EXIF (GPS koordinati, telefon modeli, seri no, cekim saati)
    verilerini diske hic yazmadan RAM uzerinde sifirlar ve boyutu optimize eder.
    """
    original_kb = round(len(image_bytes) / 1024, 1)

    with Image.open(io.BytesIO(image_bytes)) as img:
        exif_data = img.getexif()
        exif_tags_removed = len(exif_data) if exif_data else 0

        # Telefon kameralarindaki dikey/yatay EXIF yonlendirmesini piksele uygula, sonra EXIF'i at
        oriented = ImageOps.exif_transpose(img)
        rgb_img = oriented.convert("RGB")
        rgb_img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

        clean_buffer = io.BytesIO()
        # Yeni buffer'a exif parametresi gondermeden kaydet -> %100 temiz pikseller
        rgb_img.save(clean_buffer, format="JPEG", quality=85, optimize=True)
        clean_bytes = clean_buffer.getvalue()
        width, height = rgb_img.size

    clean_kb = round(len(clean_bytes) / 1024, 1)
    privacy_report = {
        "exif_stripped": True,
        "exif_tags_removed": exif_tags_removed,
        "original_kb": original_kb,
        "clean_kb": clean_kb,
        "dimensions": f"{width}x{height}",
        "stored_on_disk": False,
        "retention_policy": "0 saniye (yalnizca RAM'de anlik isleme, sunucuda saklanmaz)",
    }
    return clean_bytes, privacy_report
