"""Deterministik Ilac-Gida Etkilesim Kural Motoru ('Asla Yanlis Yesil Yok' Ilkesi)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

RULES_PATH = Path(__file__).resolve().parents[2] / "data" / "interaction_rules.json"


def _tr_lower(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower().strip()


def load_catalog() -> dict[str, Any]:
    with RULES_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def evaluate_interactions(
    medication_ids: list[str],
    ingredients: list[str],
    confidence: float = 1.0,
    user_confirmed: bool = False,
) -> dict[str, Any]:
    """
    Secilen ilac(lar) ile onaylanan malzeme listesini deterministik tabloyla karsilastirir.
    Tasarim Ilkesi (Zero False Green):
      - Kullanici malzeme listesini onaylamadiysa (user_confirmed=False) en fazla YELLOW doner.
      - Gorsel tanima guveni < 0.75 ise ve kullanici onaylamadiysa YELLOW doner.
      - Malzeme listesi bossa YELLOW doner.
    """
    catalog = load_catalog()
    meds_by_id = {m["id"]: m for m in catalog["medications"]}
    selected_meds = [meds_by_id[m_id] for m_id in medication_ids if m_id in meds_by_id]

    if not selected_meds:
        raise ValueError("En az bir geçerli ilaç grubu seçilmelidir.")

    norm_ingredients = [_tr_lower(item) for item in ingredients if item.strip()]
    findings: list[dict[str, Any]] = []

    for med in selected_meds:
        for rule in med["rules"]:
            matched_terms: list[str] = []
            for ing in norm_ingredients:
                for kw in rule["keywords"]:
                    norm_kw = _tr_lower(kw)
                    if norm_kw in ing or ing in norm_kw:
                        matched_terms.append(ing)
            if matched_terms:
                unique_matches = list(dict.fromkeys(matched_terms))
                findings.append(
                    {
                        "medication_id": med["id"],
                        "medication_name_tr": med["name_tr"],
                        "severity": rule["severity"],
                        "matched_ingredients": unique_matches,
                        "title_tr": rule["title_tr"],
                        "mechanism_tr": rule["mechanism_tr"],
                        "action_tr": rule["action_tr"],
                        "source": rule["source"],
                    }
                )

    has_red = any(f["severity"] == "RED" for f in findings)
    has_yellow = any(f["severity"] == "YELLOW" for f in findings)

    safety_gates_triggered: list[str] = []
    if not norm_ingredients:
        safety_gates_triggered.append("Malzeme listesi boş olduğu için güvenli (yeşil) onayı verilmedi.")
    if not user_confirmed:
        safety_gates_triggered.append(
            "İnsan onayı (Human-in-the-Loop) henüz tamamlanmadı — 'Asla Yanlış Yeşil Yok' ilkesi gereği en az SARI gösterilir."
        )
    if confidence < 0.75 and not user_confirmed:
        safety_gates_triggered.append(
            f"Görsel tanıma güven skoru düşük (%{int(confidence * 100)} < %75). Lütfen malzemeleri elle doğrulayın."
        )

    if has_red:
        overall_status = "RED"
        summary_tr = "Yüksek Riskli İlaç–Gıda Etkileşimi Tespit Edildi!"
    elif has_yellow or safety_gates_triggered:
        overall_status = "YELLOW"
        summary_tr = (
            "Dikkat / Porsiyon Kontrolü veya Kullanıcı Onayı Gerekiyor"
            if has_yellow
            else " Bilinen Doğrudan Çakışma Yok — Yeşil Onay İçin Malzemeleri Doğrulayın"
        )
    else:
        overall_status = "GREEN"
        summary_tr = "Doğrulanan Malzemelerde Bilinen Kritik Etkileşim Bulunmadı"

    return {
        "overall_status": overall_status,
        "summary_tr": summary_tr,
        "user_confirmed": user_confirmed,
        "confidence": confidence,
        "checked_medications": [
            {"id": m["id"], "name_tr": m["name_tr"], "fda_generic": m["fda_generic"]}
            for m in selected_meds
        ],
        "checked_ingredients": norm_ingredients,
        "findings": findings,
        "safety_gates": safety_gates_triggered,
        "compliance_notice": (
            "EU AI Act md. 50 & KVKK Uyarısı: Görsel malzeme tespiti yapay zekâ desteklidir; "
            "risk rengi deterministik kural tablosundan üretilmiştir. Tıbbi tanı/tedavi tavsiyesi değildir."
        ),
    }
