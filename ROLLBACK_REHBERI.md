# ⏪ Hackathonda Agent İşlemini Geri Alma (Rollback) Cep Rehberi

Agent (Antigravity, Claude Code, Codex) bazen yanlış dosyaları bozabilir veya istediğin tasarımı mahvedebilir. Panik yapmadan saniyeler içinde geri dönmek için şu **4 altın kuralı** uygula:

---

## 1. Kural: Agent'ı Asla `main` Üstünde Çalıştırma (Önleyici Kalkan)
Yeni bir özellik veya riskli bir değişiklik istemeden hemen önce yeni bir dal (branch) aç:
```powershell
git switch -c furkan/ozellik-adi
```
**Beğenmedin mi?** Dalı tamamen terk et, `main` tertemiz kalsın:
```powershell
git switch main
git branch -D furkan/ozellik-adi
```

---

## 2. Kural: Agent'a İş Vermeden Önce "Checkpoint" Al
Çalışan her adımdan sonra küçük bir kayıt noktası oluştur:
```powershell
git add .
git commit -m "checkpoint: kamera ve backend calisiyor"
```

---

## 3. Kural: Agent Bozdu ve Henüz Commit Atmadın (`git restore` + `git clean`)
En sık kullanacağın hayat kurtarıcı! Agent 5 dosyayı değiştirdi, 2 de gereksiz dosya açtı ve ekran bozuldu:
```powershell
# Değişen tüm mevcut dosyaları son sağlam commit haline döndürür:
git restore .

# Agent'ın yeni oluşturduğu gereksiz (untracked) dosyaları siler:
git clean -fd
```
*(Eğer "silmeyeyim ama şimdilik kenara kaldırayım, belki lazım olur" dersen: `git stash push -u -m "agent denemesi"`)*

---

## 4. Kural: Agent Commit Attı (Hatta GitHub'a Pushladı!) (`git revert`)
Yanlışlıkla commit atıldıysa veya PR birleştirildiyse geçmişi bozmadan o commit'in tam tersini uygular:
```powershell
# Son commit'i geri alan yeni ve güvenli bir commit üretir:
git revert HEAD --no-edit
```
*(Sadece kendi bilgisayarındaysan ve henüz pushlamadıysan tamamen silmek için: `git reset --hard HEAD~1`)*

---

## Acil Durum Komutu: "Nereye Gittiğimi Kaybettim!"
Yanlışlıkla `reset` bile yapsan Git hiçbir şeyi hemen silmez:
```powershell
git reflog
# Çıkan listeden sağlam anın kodunu (ör. a1b2c3d) bul ve oraya ışınlan:
git reset --hard a1b2c3d
```
