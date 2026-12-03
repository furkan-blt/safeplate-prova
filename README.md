# 🛡️ SafePlate Prova — İlaç–Gıda Etkileşim & Etiket Risk Ajanı

> **Hackathon Öncesi Tam Akış Provası:** Ayrık Mimari (FastAPI Backend + React/Vite Mobil-Öncelikli Frontend) · Gemini Multimodal API · Dış Veri Servisleri (OpenFoodFacts + OpenFDA) · Deterministik Kural Motoru (🟢/🟡/🔴) · KVKK & EU AI Act Tasarımdan Uyum (EXIF Silme + Açık Rıza + İnsan Onayı).

> ⚠️ **Yasal Uyarı:** Bu uygulama tıbbi cihaz değildir, tanı veya tedavi önermez. Yalnızca resmi prospektüs ve açık veri kaynaklarına dayalı farkındalık aracıdır.

---

## 🏗️ Ayrık Mimari (Decoupled Stack)

```mermaid
flowchart LR
    Phone["📱 Mobil Tarayıcı (React + Vite)"] -->|"Fotoğraf / Barkod (HTTPS)"| API["⚡ FastAPI Backend"]
    API -->|"1. Bellekte EXIF Silme"| Privacy["🔒 Privacy Katmanı (Pillow)"]
    Privacy -->|"2. Görsel Tanıma (store=False)"| AI["🧠 Gemini 4 Hydrogen API"]
    API -->|"3. Barkod & Etiket"| OFF["🌍 OpenFoodFacts + OpenFDA API"]
    AI -->|"Malzeme Listesi"| HITL["👤 Kullanıcı Onayı (Human-in-the-Loop)"]
    OFF --> HITL
    HITL -->|"Onaylı Malzemeler + İlaç"| Rules["⚖️ Deterministik Kural Motoru"]
    Rules -->|"🟢 / 🟡 / 🔴 + Kaynak Atfı"| Phone
```

## 📂 Klasör Yapısı

- `backend/` — Python FastAPI servisi, Gemini `google-genai` adaptörü, OpenFoodFacts/OpenFDA istemcisi, EXIF temizleyici ve deterministik etkileşim kuralları (`vercel.json` & `Dockerfile` hazır).
- `frontend/` — Mobil öncelikli (tek başparmak ergonomisi) Vite + React + TypeScript web arayüzü.
- `ROLLBACK_REHBERI.md` — Hackathonda agent çıktısını beğenmediğinde saniyeler içinde geri dönme komutları.

## 🚀 Yerelde Çalıştırma

### 1. Backend (Port 8000)
```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env
# .env içine GEMINI_API_KEY değerini yapıştır
.\.venv\Scripts\python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 2. Frontend (Port 5173)
```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev -- --host 0.0.0.0
```
