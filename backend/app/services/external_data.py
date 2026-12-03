"""Dis Servisler Katmani: OpenFoodFacts (Barkod/Urun Icerigi) + OpenFDA (Canli Ilac Etiketi)."""
from __future__ import annotations

import time
from typing import Any
import httpx

USER_AGENT = "SafePlateHackathonProva/1.0 (https://github.com/furkan-blt/safeplate-prova)"
_FDA_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_CACHE_TTL_SEC = 1800  # 30 dk bellek onbellegi


async def lookup_barcode_openfoodfacts(barcode: str) -> dict[str, Any]:
    """OpenFoodFacts v2 API uzerinden gercek urun icerik ve besin degerlerini ceker."""
    clean_code = "".join(ch for ch in barcode.strip() if ch.isdigit())
    if len(clean_code) < 8:
        raise ValueError("Geçerli bir barkod numarası girin (en az 8 rakam).")

    url = f"https://world.openfoodfacts.org/api/v2/product/{clean_code}.json"
    headers = {"User-Agent": USER_AGENT}

    async with httpx.AsyncClient(timeout=6.0, headers=headers) as client:
        resp = await client.get(url)

    if resp.status_code == 404:
        return {"found": False, "barcode": clean_code, "message": "Ürün OpenFoodFacts veritabanında bulunamadı."}

    resp.raise_for_status()
    payload = resp.json()
    if payload.get("status") != 1 or not payload.get("product"):
        return {"found": False, "barcode": clean_code, "message": "Ürün kaydı bulunamadı."}

    prod = payload["product"]
    name = (
        prod.get("product_name_tr")
        or prod.get("product_name")
        or prod.get("generic_name")
        or f"Barkodlu Ürün ({clean_code})"
    )
    brands = prod.get("brands") or "Belirtilmemiş"
    ingredients_text = (
        prod.get("ingredients_text_tr")
        or prod.get("ingredients_text")
        or ""
    )

    parsed_ingredients: list[str] = []
    if ingredients_text:
        raw_parts = [p.strip(" .()[]{}") for p in ingredients_text.replace(";", ",").split(",")]
        parsed_ingredients = [p for p in raw_parts if 1 < len(p) <= 60][:14]

    nutr = prod.get("nutriments") or {}
    salt_100g = nutr.get("salt_100g")
    sugars_100g = nutr.get("sugars_100g")
    saturated_fat_100g = nutr.get("saturated-fat_100g")

    # Yuksek tuz / seker / yag otomatik sinyal etiketleri (deterministik kural motoruna yardimci)
    derived_flags: list[str] = []
    if isinstance(salt_100g, (int, float)) and salt_100g >= 1.5:
        derived_flags.append(f"yüksek tuz/salamura ({salt_100g}g/100g)")
    if isinstance(sugars_100g, (int, float)) and sugars_100g >= 22.5:
        derived_flags.append(f"yoğun şeker/şerbet ({sugars_100g}g/100g)")
    if isinstance(saturated_fat_100g, (int, float)) and saturated_fat_100g >= 5.0:
        derived_flags.append(f"tereyağlı/yüksek doymuş yağ ({saturated_fat_100g}g/100g)")

    all_ingredients = parsed_ingredients + derived_flags
    if not all_ingredients:
        all_ingredients = [name]

    return {
        "found": True,
        "barcode": clean_code,
        "product_name": f"{name} ({brands})",
        "ingredients": all_ingredients,
        "nutriscore": (prod.get("nutriscore_grade") or "unknown").upper(),
        "nutriments_100g": {
            "salt_g": salt_100g,
            "sugars_g": sugars_100g,
            "saturated_fat_g": saturated_fat_100g,
            "energy_kcal": nutr.get("energy-kcal_100g"),
        },
        "image_url": prod.get("image_front_small_url"),
        "source_url": f"https://world.openfoodfacts.org/product/{clean_code}",
        "external_provider": "OpenFoodFacts REST API v2 (Canlı)",
    }


async def fetch_openfda_label_note(fda_generic: str) -> dict[str, Any]:
    """OpenFDA Drug Label API uzerinden resmi ilac etkilesim kaydini canli sorgular."""
    now = time.time()
    cached = _FDA_CACHE.get(fda_generic)
    if cached and (now - cached[0]) < _CACHE_TTL_SEC:
        return cached[1]

    url = "https://api.fda.gov/drug/label.json"
    params = {"search": f'openfda.generic_name:"{fda_generic}"', "limit": "1"}

    try:
        async with httpx.AsyncClient(timeout=4.5, headers={"User-Agent": USER_AGENT}) as client:
            resp = await client.get(url, params=params)
        if resp.status_code == 200:
            results = resp.json().get("results") or []
            if results:
                doc = results[0]
                interactions = (
                    doc.get("food_safety_warning")
                    or doc.get("drug_interactions")
                    or doc.get("information_for_patients")
                    or ["Official FDA label retrieved."]
                )
                snippet = str(interactions[0])[:320].strip()
                if len(str(interactions[0])) > 320:
                    snippet += "..."
                data = {
                    "live_verified": True,
                    "provider": "U.S. FDA OpenFDA Drug Label API",
                    "generic_name": fda_generic,
                    "effective_time": doc.get("effective_time", "güncel"),
                    "snippet_en": snippet,
                    "reference_url": f"https://api.fda.gov/drug/label.json?search=openfda.generic_name:%22{fda_generic}%22&limit=1",
                }
                _FDA_CACHE[fda_generic] = (now, data)
                return data
    except Exception:
        pass

    fallback = {
        "live_verified": False,
        "provider": "Yerel Doğrulanmış Prospektüs Yedeği (Çevrimdışı Koruma)",
        "generic_name": fda_generic,
        "effective_time": "2026",
        "snippet_en": "Offline fallback active: refer to local deterministic TİTCK/FDA interaction rules.",
        "reference_url": "https://dailymed.nlm.nih.gov/",
    }
    return fallback
