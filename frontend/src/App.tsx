import { useEffect, useState } from 'react'

interface Medication {
  id: string
  name_tr: string
  category_tr: string
}

interface DemoPreset {
  id: string
  label_tr: string
  dish_name_tr: string
  ingredients: string[]
  confidence: number
}

interface PrivacyReport {
  exif_stripped: boolean
  exif_tags_removed: number
  original_kb: number
  clean_kb: number
  dimensions: string
  retention_policy: string
}

interface Finding {
  medication_name_tr: string
  severity: 'RED' | 'YELLOW'
  matched_ingredients: string[]
  title_tr: string
  mechanism_tr: string
  action_tr: string
  source: string
}

interface EvaluationResponse {
  dish_name_tr: string
  decision: {
    overall_status: 'RED' | 'YELLOW' | 'GREEN'
    summary_tr: string
    user_confirmed: boolean
    confidence: number
    findings: Finding[]
    safety_gates: string[]
    compliance_notice: string
  }
  external_fda_references: Array<{
    live_verified: boolean
    provider: string
    generic_name: string
    effective_time: string
    snippet_en: string
    reference_url: string
  }>
}

function resolveApiBase(): string {
  const configured = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim()
  if (configured) return configured.replace(/\/$/, '')
  if (typeof window !== 'undefined') {
    // Telefondan ayni Wi-Fi agindaki bilgisayar IP'sine girildiginde (orn. 192.168.1.x:5173)
    // otomatik olarak ayni IP'nin 8000 portundaki FastAPI'ye baglanir!
    return `${window.location.protocol}//${window.location.hostname}:8000`
  }
  return 'http://localhost:8000'
}

const API_BASE = resolveApiBase()

export default function App() {
  const [backendOk, setBackendOk] = useState<boolean | null>(null)
  const [backendInfo, setBackendInfo] = useState<{ gemini_key_configured: boolean; gemini_model: string } | null>(null)
  const [showKeyPanel, setShowKeyPanel] = useState(false)
  const [sessionApiKey, setSessionApiKey] = useState(() => sessionStorage.getItem('sp_gemini_key') || '')

  const [medications, setMedications] = useState<Medication[]>([])
  const [presets, setPresets] = useState<DemoPreset[]>([])
  const [consentGiven, setConsentGiven] = useState(false)
  const [selectedMeds, setSelectedMeds] = useState<string[]>(['warfarin'])

  const [activeTab, setActiveTab] = useState<'camera' | 'barcode' | 'preset'>('camera')
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const [privacyReport, setPrivacyReport] = useState<PrivacyReport | null>(null)
  const [visionMode, setVisionMode] = useState<string | null>(null)

  const [barcodeInput, setBarcodeInput] = useState('3017620422003')
  const [externalSourceNote, setExternalSourceNote] = useState<string | null>(null)

  const [dishName, setDishName] = useState('')
  const [ingredients, setIngredients] = useState<string[]>([])
  const [confidence, setConfidence] = useState<number>(0.9)
  const [newIngredient, setNewIngredient] = useState('')

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [evaluation, setEvaluation] = useState<EvaluationResponse | null>(null)
  const [disputeSent, setDisputeSent] = useState(false)

  useEffect(() => {
    async function init() {
      try {
        const [healthRes, catRes] = await Promise.all([
          fetch(`${API_BASE}/api/health`),
          fetch(`${API_BASE}/api/catalog`),
        ])
        if (healthRes.ok) {
          const h = await healthRes.json()
          setBackendOk(true)
          setBackendInfo(h)
        } else {
          setBackendOk(false)
        }
        if (catRes.ok) {
          const c = await catRes.json()
          setMedications(c.medications || [])
          setPresets(c.demo_presets || [])
        }
      } catch {
        setBackendOk(false)
      }
    }
    init()
  }, [])

  function toggleMed(id: string) {
    setSelectedMeds((prev) =>
      prev.includes(id) ? (prev.length > 1 ? prev.filter((x) => x !== id) : prev) : [...prev, id],
    )
    setEvaluation(null)
  }

  function saveSessionKey(val: string) {
    setSessionApiKey(val)
    if (val.trim()) {
      sessionStorage.setItem('sp_gemini_key', val.trim())
    } else {
      sessionStorage.removeItem('sp_gemini_key')
    }
  }

  async function handleImageSelected(file: File | undefined) {
    if (!file) return
    if (!consentGiven) {
      setError('Lütfen önce Adım 1’deki KVKK Açık Rıza kutusunu işaretleyin.')
      return
    }
    setError(null)
    setEvaluation(null)
    setExternalSourceNote(null)
    setPreviewUrl(URL.createObjectURL(file))
    setLoading(true)

    try {
      const formData = new FormData()
      formData.append('image', file)
      formData.append('consent_given', 'true')

      const headers: Record<string, string> = {}
      if (sessionApiKey.trim()) {
        headers['X-Gemini-Key'] = sessionApiKey.trim()
      }

      const resp = await fetch(`${API_BASE}/api/analyze-image`, {
        method: 'POST',
        headers,
        body: formData,
      })
      const data = await resp.json()
      if (!resp.ok) {
        throw new Error(data.detail || 'Görsel analizi başarısız oldu.')
      }

      setPrivacyReport(data.privacy)
      setVisionMode(data.vision.model_used)
      setDishName(data.vision.dish_name_tr)
      setIngredients(data.vision.detected_ingredients || [])
      setConfidence(data.vision.confidence ?? 0.85)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sunucu bağlantı hatası.')
    } finally {
      setLoading(false)
    }
  }

  async function handleBarcodeLookup() {
    if (!consentGiven) {
      setError('Lütfen önce Adım 1’deki KVKK Açık Rıza kutusunu işaretleyin.')
      return
    }
    setError(null)
    setEvaluation(null)
    setPrivacyReport(null)
    setPreviewUrl(null)
    setLoading(true)

    try {
      const resp = await fetch(`${API_BASE}/api/barcode/${encodeURIComponent(barcodeInput.trim())}`)
      const data = await resp.json()
      if (!resp.ok) {
        throw new Error(data.detail || 'Barkod sorgusu başarısız.')
      }
      if (!data.found) {
        throw new Error(data.message || 'Bu barkod OpenFoodFacts veritabanında bulunamadı.')
      }
      setDishName(data.product_name)
      setIngredients(data.ingredients || [])
      setConfidence(0.98)
      setVisionMode('OpenFoodFacts Barkod Verisi')
      setExternalSourceNote(`Canlı Dış Veri: ${data.external_provider} · NutriScore: ${data.nutriscore}`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Barkod servis hatası.')
    } finally {
      setLoading(false)
    }
  }

  function handlePresetPick(preset: DemoPreset) {
    if (!consentGiven) {
      setError('Lütfen önce Adım 1’deki KVKK Açık Rıza kutusunu işaretleyin.')
      return
    }
    setError(null)
    setEvaluation(null)
    setPrivacyReport(null)
    setPreviewUrl(null)
    setExternalSourceNote(null)
    setDishName(preset.dish_name_tr)
    setIngredients([...preset.ingredients])
    setConfidence(preset.confidence)
    setVisionMode('Hazır Test Senaryosu')
  }

  function addIngredient() {
    const clean = newIngredient.trim().toLowerCase()
    if (!clean) return
    if (!ingredients.includes(clean)) {
      setIngredients([...ingredients, clean])
    }
    setNewIngredient('')
    setEvaluation(null)
  }

  function removeIngredient(target: string) {
    setIngredients(ingredients.filter((i) => i !== target))
    setEvaluation(null)
  }

  async function runEvaluation(confirmedByUser: boolean) {
    if (!consentGiven) {
      setError('KVKK açık rıza onayı gereklidir.')
      return
    }
    setError(null)
    setDisputeSent(false)
    setLoading(true)

    try {
      const resp = await fetch(`${API_BASE}/api/evaluate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          consent_given: consentGiven,
          medication_ids: selectedMeds,
          dish_name_tr: dishName || 'Seçilen Öğün',
          ingredients,
          confidence,
          user_confirmed: confirmedByUser,
        }),
      })
      const data = await resp.json()
      if (!resp.ok) {
        throw new Error(data.detail || 'Risk hesaplaması başarısız.')
      }
      setEvaluation(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sunucu bağlantı hatası.')
    } finally {
      setLoading(false)
    }
  }

  function wipeAllUserData() {
    sessionStorage.removeItem('sp_gemini_key')
    setSessionApiKey('')
    setPreviewUrl(null)
    setPrivacyReport(null)
    setDishName('')
    setIngredients([])
    setEvaluation(null)
    setExternalSourceNote(null)
    setError(null)
    setConsentGiven(false)
  }

  const hasLiveKey = Boolean(backendInfo?.gemini_key_configured || sessionApiKey.trim())

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-icon">🛡️</span>
          <div>
            <h1>SafePlate</h1>
            <p>İlaç–Gıda Risk & Etiket Doğrulama</p>
          </div>
        </div>
        <button
          type="button"
          className="status-pill"
          onClick={() => setShowKeyPanel((s) => !s)}
          title="API ve sunucu durumunu gör"
        >
          {backendOk === null
            ? '⏳ Bağlanıyor...'
            : backendOk
              ? hasLiveKey
                ? '🟢 Gemini Canlı'
                : '🟡 Anahtar Ekle'
              : '🔴 Backend Kapalı'}
        </button>
      </header>

      {showKeyPanel && (
        <section className="card">
          <h2 className="card-title">
            <span>⚙️ Bağlantı & Hızlı Gemini Anahtarı</span>
            <span className="step-badge">{backendInfo?.gemini_model || 'gemini-4-hydrogen'}</span>
          </h2>
          <p className="small-note" style={{ marginTop: 0 }}>
            Backend adresi: <code>{API_BASE}</code>. Anahtarını kalıcı olarak <code>backend/.env</code> içine
            yazabilir veya anlık mobil test için aşağıya yapıştırabilirsin (yalnızca tarayıcı oturumunda tutulur):
          </p>
          <input
            type="password"
            className="text-input"
            style={{ width: '100%' }}
            placeholder="AIzaSy... (Gemini API Key)"
            value={sessionApiKey}
            onChange={(e) => saveSessionKey(e.target.value)}
          />
        </section>
      )}

      {error && <div className="error-box">⚠️ {error}</div>}

      {/* ADIM 1: KVKK RIZA VE ILAC SECIMI */}
      <section className="card">
        <h2 className="card-title">
          <span>1. Açık Rıza & Kullandığınız İlaç</span>
          <span className="step-badge">KVKK md. 5/6</span>
        </h2>

        <label className="consent-box">
          <input
            type="checkbox"
            checked={consentGiven}
            onChange={(e) => setConsentGiven(e.target.checked)}
          />
          <span>
            <strong>Açık Rıza:</strong> Yüklediğim fotoğrafın EXIF/GPS verilerinin silinerek yalnızca anlık malzeme
            tespiti amacıyla işlenmesini, bu aracın <strong>tıbbi tanı koymadığını</strong> kabul ediyorum.
          </span>
        </label>

        <div className="med-grid">
          {medications.map((m) => {
            const active = selectedMeds.includes(m.id)
            return (
              <button
                key={m.id}
                type="button"
                className={`med-btn ${active ? 'selected' : ''}`}
                onClick={() => toggleMed(m.id)}
              >
                <strong>{active ? '✓ ' : ''}{m.name_tr}</strong>
                <span>{m.category_tr}</span>
              </button>
            )
          })}
        </div>
      </section>

      {/* ADIM 2: FOTO / BARKOD / ORNEK */}
      <section className="card">
        <h2 className="card-title">
          <span>2. Tabağı veya Ürünü Okut</span>
          <span className="step-badge">YZ + Dış Veri</span>
        </h2>

        <div className="tabs">
          <button
            type="button"
            className={`tab-btn ${activeTab === 'camera' ? 'active' : ''}`}
            onClick={() => setActiveTab('camera')}
          >
            📸 Kamera
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === 'barcode' ? 'active' : ''}`}
            onClick={() => setActiveTab('barcode')}
          >
            🏷️ Barkod API
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === 'preset' ? 'active' : ''}`}
            onClick={() => setActiveTab('preset')}
          >
            🍽️ Hazır Tabak
          </button>
        </div>

        {activeTab === 'camera' && (
          <div>
            <label className="camera-btn">
              <span>📷 Kamerayı Aç / Fotoğraf Çek</span>
              <input
                type="file"
                accept="image/*"
                capture="environment"
                style={{ display: 'none' }}
                onChange={(e) => handleImageSelected(e.target.files?.[0])}
              />
            </label>

            <label className="secondary-btn" style={{ display: 'block', textAlign: 'center', marginTop: 8 }}>
              🖼️ Galeriden Görsel Seç
              <input
                type="file"
                accept="image/*"
                style={{ display: 'none' }}
                onChange={(e) => handleImageSelected(e.target.files?.[0])}
              />
            </label>

            {previewUrl && <img src={previewUrl} alt="Seçilen öğün" className="preview-img" />}
            {privacyReport && (
              <div className="privacy-banner">
                🔒 <strong>KVKK EXIF Kalkanı:</strong> {privacyReport.exif_tags_removed} adet kamera/konum meta verisi
                silindi ({privacyReport.original_kb} KB → {privacyReport.clean_kb} KB). Disk kaydı: Yok.
              </div>
            )}
          </div>
        )}

        {activeTab === 'barcode' && (
          <div>
            <p className="small-note" style={{ marginTop: 0 }}>
              OpenFoodFacts REST API üzerinden gerçek zamanlı ürün içeriği ve tuz/şeker analizi çeker:
            </p>
            <div className="input-row">
              <input
                type="text"
                className="text-input"
                value={barcodeInput}
                onChange={(e) => setBarcodeInput(e.target.value)}
                placeholder="Barkod (ör. 3017620422003)"
              />
              <button
                type="button"
                className="secondary-btn"
                style={{ width: 'auto' }}
                disabled={loading}
                onClick={handleBarcodeLookup}
              >
                Sorgula
              </button>
            </div>
            <div className="chips" style={{ marginTop: 8 }}>
              {[
                { code: '3017620422003', label: 'Nutella' },
                { code: '5449000000996', label: 'Coca-Cola' },
                { code: '8000500310427', label: 'Kinder Bueno' },
              ].map((b) => (
                <button
                  key={b.code}
                  type="button"
                  className="status-pill"
                  onClick={() => setBarcodeInput(b.code)}
                >
                  {b.label} ({b.code})
                </button>
              ))}
            </div>
          </div>
        )}

        {activeTab === 'preset' && (
          <div className="preset-list">
            {presets.map((p) => (
              <button key={p.id} type="button" className="preset-btn" onClick={() => handlePresetPick(p)}>
                {p.label_tr}
              </button>
            ))}
          </div>
        )}

        {loading && (
          <p className="small-note" style={{ textAlign: 'center', marginTop: 12 }}>
            ⏳ İşleniyor, lütfen bekleyin...
          </p>
        )}
      </section>

      {/* ADIM 3: INSAN ONAYI (HUMAN IN THE LOOP) */}
      {(dishName || ingredients.length > 0) && (
        <section className="card">
          <h2 className="card-title">
            <span>3. Malzemeleri Doğrula (İnsan Onayı)</span>
            <span className="step-badge">Güven %{Math.round(confidence * 100)}</span>
          </h2>

          <p style={{ margin: '0 0 6px', fontWeight: 700, fontSize: '0.93rem' }}>🍽️ {dishName}</p>
          {visionMode && (
            <p className="small-note" style={{ margin: '0 0 8px' }}>
              🤖 Kaynak: <strong>{visionMode}</strong> (EU AI Act md. 50 — YZ Çıktısı)
            </p>
          )}
          {externalSourceNote && <div className="privacy-banner">{externalSourceNote}</div>}

          <div className="chips">
            {ingredients.map((ing) => (
              <span key={ing} className="chip">
                {ing}
                <button type="button" onClick={() => removeIngredient(ing)} aria-label={`${ing} sil`}>
                  ×
                </button>
              </span>
            ))}
          </div>

          <div className="input-row">
            <input
              type="text"
              className="text-input"
              placeholder="Eksik malzeme ekle (ör. greyfurt, turşu, ıspanak)..."
              value={newIngredient}
              onChange={(e) => setNewIngredient(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && addIngredient()}
            />
            <button type="button" className="secondary-btn" style={{ width: 'auto' }} onClick={addIngredient}>
              + Ekle
            </button>
          </div>

          <button
            type="button"
            className="confirm-btn"
            disabled={loading}
            onClick={() => runEvaluation(true)}
          >
            ✅ Malzemeleri Onaylıyorum · Riski Hesapla
          </button>

          <button
            type="button"
            className="secondary-btn"
            style={{ marginTop: 8 }}
            disabled={loading}
            onClick={() => runEvaluation(false)}
          >
            🧪 Onaysız Test Et ("Asla Yanlış Yeşil Yok" Kalkanını Gör)
          </button>
        </section>
      )}

      {/* ADIM 4: DETERMINISTIK KARAR KARTI */}
      {evaluation && (
        <section className={`result-banner ${evaluation.decision.overall_status}`}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <span style={{ fontSize: 32 }}>
              {evaluation.decision.overall_status === 'RED'
                ? '🔴'
                : evaluation.decision.overall_status === 'YELLOW'
                  ? '🟡'
                  : '🟢'}
            </span>
            <div>
              <h2 style={{ margin: 0, fontSize: '1.05rem' }}>{evaluation.decision.summary_tr}</h2>
              <p className="small-note" style={{ margin: '3px 0 0', color: '#e2e8f0' }}>
                Öğün: {evaluation.dish_name_tr}
              </p>
            </div>
          </div>

          {evaluation.decision.safety_gates.map((gate, i) => (
            <div key={i} className="finding-card">
              🛡️ <strong>Güvenlik Kilidi:</strong> {gate}
            </div>
          ))}

          {evaluation.decision.findings.map((f, idx) => (
            <div key={idx} className="finding-card">
              <strong>
                {f.severity === 'RED' ? '🔴' : '🟡'} {f.medication_name_tr} × [{f.matched_ingredients.join(', ')}]
              </strong>
              <p style={{ margin: '5px 0', fontWeight: 600 }}>{f.title_tr}</p>
              <p style={{ margin: '4px 0', color: '#cbd5e1' }}>{f.mechanism_tr}</p>
              <p style={{ margin: '6px 0 2px', color: '#fde68a' }}>
                <strong>Öneri:</strong> {f.action_tr}
              </p>
              <span className="source-tag">📚 Kaynak: {f.source}</span>
            </div>
          ))}

          {evaluation.external_fda_references.map((fda, idx) => (
            <div key={idx} className="finding-card">
              <strong>🌍 Canlı Dış Servis ({fda.provider})</strong>
              <p className="small-note" style={{ margin: '4px 0' }}>
                Etken Madde: <code>{fda.generic_name}</code> · Güncelleme: {fda.effective_time}
              </p>
              <p className="small-note" style={{ margin: 0 }}>
                {fda.snippet_en}
              </p>
            </div>
          ))}

          <p className="small-note" style={{ marginTop: 12 }}>
            ⚖️ {evaluation.decision.compliance_notice}
          </p>

          <div className="footer-actions">
            <button
              type="button"
              className="secondary-btn"
              onClick={() => setDisputeSent(true)}
            >
              {disputeSent ? '✓ İtiraz Kaydedildi' : '🚩 Sonuca İtiraz Et (KVKK 11/g)'}
            </button>
            <button
              type="button"
              className="secondary-btn"
              onClick={wipeAllUserData}
            >
              🗑️ Verilerimi Sil
            </button>
          </div>
        </section>
      )}
    </div>
  )
}
