"""SafePlate Prova — FastAPI Ana Uygulama Cekirdegi."""
from __future__ import annotations

import os
from typing import List, Optional
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.services.ai_analyzer import analyze_meal_image, resolve_model_name
from app.services.external_data import fetch_openfda_label_note, lookup_barcode_openfoodfacts
from app.services.privacy import strip_exif_and_optimize
from app.services.rule_engine import evaluate_interactions, load_catalog

load_dotenv()

app = FastAPI(
    title="SafePlate Prova API",
    version="1.0.0",
    description="İlaç-gıda etkileşimi ve etiket risk analizi için ayrık FastAPI servisi.",
)

raw_origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
allowed_origins = [o.strip() for o in raw_origins.split(",") if o.strip()]

# Mobil yerel Wi-Fi IP'leri, Cloudflare/ngrok HTTPS tunelleri ve Vercel deploy domainleri icin esnek CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=r"^(https://.*\.(vercel\.app|trycloudflare\.com|ngrok-free\.app)|http://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+|172\.(1[6-9]|2\d|3[0-1])\.\d+\.\d+)(:\d+)?)$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class EvaluateRequest(BaseModel):
    consent_given: bool = Field(description="KVKK md. 5 açık rıza onayı")
    medication_ids: List[str] = Field(min_length=1)
    dish_name_tr: str = Field(default="Kullanıcı Seçimi Öğün")
    ingredients: List[str] = Field(default_factory=list)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    user_confirmed: bool = Field(default=False)


@app.get("/")
@app.get("/api/health")
async def health_check() -> dict:
    catalog = load_catalog()
    has_key = bool((os.getenv("GEMINI_API_KEY") or "").strip())
    return {
        "status": "ok",
        "service": "safeplate-prova-backend",
        "gemini_key_configured": has_key,
        "gemini_model": resolve_model_name(),
        "medications_count": len(catalog["medications"]),
    }


@app.get("/api/catalog")
async def get_catalog() -> dict:
    catalog = load_catalog()
    return {
        "medications": [
            {
                "id": m["id"],
                "name_tr": m["name_tr"],
                "category_tr": m["category_tr"],
            }
            for m in catalog["medications"]
        ],
        "demo_presets": catalog["demo_presets"],
    }


@app.get("/api/barcode/{barcode}")
async def get_product_by_barcode(barcode: str) -> dict:
    try:
        result = await lookup_barcode_openfoodfacts(barcode)
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"OpenFoodFacts dış servis bağlantı hatası: {exc}",
        ) from exc


@app.post("/api/analyze-image")
async def analyze_image_endpoint(
    image: UploadFile = File(...),
    consent_given: bool = Form(...),
    x_gemini_key: Optional[str] = Header(default=None),
) -> dict:
    if not consent_given:
        raise HTTPException(
            status_code=400,
            detail="KVKK açık rıza onayı verilmeden sağlık/beslenme görseli işlenemez.",
        )

    raw_bytes = await image.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Boş görüntü dosyası gönderildi.")
    if len(raw_bytes) > 15 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Görüntü boyutu 15 MB sınırını aşıyor.")

    try:
        clean_bytes, privacy_report = strip_exif_and_optimize(raw_bytes)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Geçersiz görüntü formatı: {exc}") from exc

    try:
        vision_result = analyze_meal_image(clean_bytes, override_api_key=x_gemini_key)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Gemini API çağrısı başarısız: {exc}") from exc

    return {
        "privacy": privacy_report,
        "vision": vision_result,
    }


@app.post("/api/evaluate")
async def evaluate_endpoint(payload: EvaluateRequest) -> dict:
    if not payload.consent_given:
        raise HTTPException(
            status_code=400,
            detail="KVKK açık rıza onayı verilmeden etkileşim analizi yapılamaz.",
        )

    try:
        decision = evaluate_interactions(
            medication_ids=payload.medication_ids,
            ingredients=payload.ingredients,
            confidence=payload.confidence,
            user_confirmed=payload.user_confirmed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Canli OpenFDA prospektus referanslarini paralel veya sirali ekle
    fda_notes = []
    for med in decision["checked_medications"]:
        note = await fetch_openfda_label_note(med["fda_generic"])
        fda_notes.append(note)

    return {
        "dish_name_tr": payload.dish_name_tr,
        "decision": decision,
        "external_fda_references": fda_notes,
    }
