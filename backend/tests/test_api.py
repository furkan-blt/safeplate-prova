"""Backend birim ve entegrasyon testleri (KVKK riza, EXIF silme, Zero-False-Green, Kural Motoru)."""
from __future__ import annotations

import io
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app

client = TestClient(app)


def _make_jpeg_with_exif() -> bytes:
    img = Image.new("RGB", (400, 300), color=(120, 180, 90))
    exif = img.getexif()
    exif[0x010F] = "TestPhoneBrand"       # Make
    exif[0x0110] = "TestPhone 16 Pro"     # Model
    exif[0x9286] = "GPS:41.0255,28.8897"  # UserComment / Konum izi
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def test_health_and_catalog():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    cat = client.get("/api/catalog")
    assert cat.status_code == 200
    assert len(cat.json()["medications"]) >= 4


def test_kvkk_consent_enforced():
    jpeg = _make_jpeg_with_exif()
    r = client.post(
        "/api/analyze-image",
        data={"consent_given": "false"},
        files={"image": ("meal.jpg", jpeg, "image/jpeg")},
    )
    assert r.status_code == 400
    assert "KVKK" in r.json()["detail"]


def test_exif_stripping_in_memory():
    jpeg = _make_jpeg_with_exif()
    r = client.post(
        "/api/analyze-image",
        data={"consent_given": "true"},
        files={"image": ("meal.jpg", jpeg, "image/jpeg")},
    )
    assert r.status_code == 200
    privacy = r.json()["privacy"]
    assert privacy["exif_stripped"] is True
    assert privacy["exif_tags_removed"] >= 2
    assert privacy["stored_on_disk"] is False


def test_zero_false_green_without_confirmation():
    # Tamamen zararsiz yemek bile kullanici onaylamadiysa GREEN olamaz!
    r = client.post(
        "/api/evaluate",
        json={
            "consent_given": True,
            "medication_ids": ["warfarin"],
            "dish_name_tr": "Izgara Tavuk ve Salatalık",
            "ingredients": ["tavuk göğsü", "salatalık", "zeytinyağı"],
            "confidence": 0.95,
            "user_confirmed": False,
        },
    )
    assert r.status_code == 200
    assert r.json()["decision"]["overall_status"] == "YELLOW"

    # Kullanici onaylayinca GREEN olur
    r_confirmed = client.post(
        "/api/evaluate",
        json={
            "consent_given": True,
            "medication_ids": ["warfarin"],
            "dish_name_tr": "Izgara Tavuk ve Salatalık",
            "ingredients": ["tavuk göğsü", "salatalık", "zeytinyağı"],
            "confidence": 0.95,
            "user_confirmed": True,
        },
    )
    assert r_confirmed.status_code == 200
    assert r_confirmed.json()["decision"]["overall_status"] == "GREEN"


def test_red_and_yellow_drug_food_interactions():
    # Varfarin + Greyfurt Suyu -> RED
    r_red = client.post(
        "/api/evaluate",
        json={
            "consent_given": True,
            "medication_ids": ["warfarin"],
            "dish_name_tr": "Greyfurt Suyu",
            "ingredients": ["taze greyfurt suyu"],
            "confidence": 0.96,
            "user_confirmed": True,
        },
    )
    assert r_red.status_code == 200
    assert r_red.json()["decision"]["overall_status"] == "RED"

    # Varfarin + Ispanakli Borek -> YELLOW (K1 vitamini)
    r_yellow = client.post(
        "/api/evaluate",
        json={
            "consent_given": True,
            "medication_ids": ["warfarin"],
            "dish_name_tr": "Ispanaklı Börek",
            "ingredients": ["ıspanak", "yufka", "beyaz peynir"],
            "confidence": 0.92,
            "user_confirmed": True,
        },
    )
    assert r_yellow.status_code == 200
    assert r_yellow.json()["decision"]["overall_status"] == "YELLOW"
