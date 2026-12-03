"""Gemini Multimodal Gorsel Yemek & Etiket Analiz Katmani (Model-Agnostik Adaptor)."""
from __future__ import annotations

import base64
import os
from typing import List
from google import genai
from pydantic import BaseModel, Field

DEPRECATED_PREFIXES = ("gemini-1.5", "gemini-2.0", "gemini-2.5")
DEFAULT_MODEL = "gemini-4-hydrogen"


class MealVisionSchema(BaseModel):
    is_food_or_label: bool = Field(
        description="Görsel bir yemek, içecek veya gıda etiketi içeriyor mu?"
    )
    dish_name_tr: str = Field(
        description="Yemeğin veya ürünün Türkçe net adı (ör. 'Ispanaklı Börek ve Ayran')."
    )
    detected_ingredients: List[str] = Field(
        description="Görselde seçilebilen veya bu yemekte tipik olarak bulunan Türkçe malzemeler listesi (küçük harf, ör. ['ıspanak', 'yufka', 'beyaz peynir'])."
    )
    hidden_risk_hints_tr: List[str] = Field(
        description=" Kronik hastalar için gizli olabilecek içerik ipuçları (ör. 'salamura tuz', 'tereyağı', 'şerbet', 'nar ekşisi')."
    )
    confidence: float = Field(
        description="Görsel tanıma güven skoru (0.0 ile 1.0 arası)."
    )
    portion_note_tr: str = Field(
        description="Porsiyon büyüklüğü veya belirsizliği hakkında kısa Türkçe gözlem."
    )


def resolve_model_name() -> str:
    configured = (os.getenv("GEMINI_MODEL") or DEFAULT_MODEL).strip()
    if any(configured.startswith(p) for p in DEPRECATED_PREFIXES):
        return DEFAULT_MODEL
    return configured


def analyze_meal_image(
    clean_jpeg_bytes: bytes,
    override_api_key: str | None = None,
) -> dict:
    """
    EXIF'i temizlenmis goruntuyu Gemini Interactions API (gemini-4-hydrogen) ile analiz eder.
    KVKK uyumu icin store=False kullanilir (Google sunucusunda gecmis tutulmaz).
    """
    api_key = (override_api_key or os.getenv("GEMINI_API_KEY") or "").strip()
    model_name = resolve_model_name()

    if not api_key:
        # Anahtar henuz girilmediyse acikca etiketlenmis demo yaniti doner (sahte canli iddiasi yapmaz)
        return {
            "mode": "demo_no_key",
            "model_used": "demo-simulasyon (GEMINI_API_KEY bekleniyor)",
            "is_food_or_label": True,
            "dish_name_tr": "Örnek Tabak: Ispanaklı Börek & Greyfurt Suyu (Demo Modu)",
            "detected_ingredients": [
                "ıspanak",
                "börek yufkası",
                "beyaz peynir",
                "greyfurt suyu",
            ],
            "hidden_risk_hints_tr": [
                "Demo modu aktif: Gerçek fotoğraf analizi için GEMINI_API_KEY girin."
            ],
            "confidence": 0.88,
            "portion_note_tr": "API anahtarı eklendiğinde gerçek görsel porsiyon analizi çalışır.",
        }

    client = genai.Client(api_key=api_key)
    prompt = (
        "Sen klinik beslenme ve Türk mutfağı konusunda uzman bir görsel analiz asistanısın. "
        "Verilen yemek veya gıda ürünü/etiketi fotoğrafını incele. "
        "Yemeğin Türkçe adını, içindeki görünür ve muhtemel gizli malzemeleri (ör. salamura tuz, "
        "tereyağı, şalgam, nar ekşisi, greyfurt, ıspanak, sakatat, şerbet vb.) tek tek Türkçe küçük harfle çıkar. "
        "Eğer görsel bulanıksa veya yemek değilse confidence değerini düşük ver (0.50 altı). "
        "Asla tıbbi tanı koyma; yalnızca nesnel malzeme tespiti yap."
    )

    interaction = client.interactions.create(
        model=model_name,
        input=[
            {"type": "text", "text": prompt},
            {
                "type": "image",
                "data": base64.b64encode(clean_jpeg_bytes).decode("utf-8"),
                "mime_type": "image/jpeg",
            },
        ],
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": MealVisionSchema.model_json_schema(),
        },
        store=False,
    )

    parsed = MealVisionSchema.model_validate_json(interaction.output_text)
    merged_ingredients = list(
        dict.fromkeys(
            [i.strip().lower() for i in (parsed.detected_ingredients + parsed.hidden_risk_hints_tr) if i.strip()]
        )
    )

    return {
        "mode": "live_gemini",
        "model_used": model_name,
        "is_food_or_label": parsed.is_food_or_label,
        "dish_name_tr": parsed.dish_name_tr,
        "detected_ingredients": merged_ingredients,
        "hidden_risk_hints_tr": parsed.hidden_risk_hints_tr,
        "confidence": round(max(0.0, min(1.0, parsed.confidence)), 2),
        "portion_note_tr": parsed.portion_note_tr,
    }
