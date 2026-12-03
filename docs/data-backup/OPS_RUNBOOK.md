# Haftalık veri yedeği — GitHub Release (ops runbook)

Amaç: Talep Kontrol / DBMalzeme **veri klasörlerini** (UNC) haftada bir paketleyip
GitHub **Release asset** olarak saklamak. Büyük CSV/indeks **git history’ye yazılmaz**.

Aktif uygulama ZIP’leri bu akışta değildir; onlar `aktif-*` Release +  
[Aktif OPS_RUNBOOK](../aktif-publish/OPS_RUNBOOK.md).

Cloud agent `\\cedas.com\...` UNC’ye erişemez; bu iş **domain ops PC** + Task Scheduler’dır
(Aktif sync path B ile aynı sınıf makine).

---

## Ne yedeklenir / ne yedeklenmez

| Dahil (varsayılan path set) | Hariç |
|---|---|
| `0-Database` (`shared_record_root`: KAYNAK_VERILERI, KAYNAK_INDEKS, KAYIT) | `9-Uygulama\Aktif` (zaten `aktif-*`) |
| `8-Talep Kontrol\1…6` kaynak klasörleri (*Halit onayı*) | `9-TestSAP` |
| `9-Uygulama\Panel-Yetkileri` (*Halit onayı*) | `*secret*`, PAT, `*.pem`/`*.pfx`, `local_secrets*` |
| | `%LOCALAPPDATA%\TalepKontrol` (makine yerel indeks/jeton) |
| | Parent SAP klasörleri (`1-Ortak…\2-MB51` vb.) — varsayılan **kapalı**, büyük |

Path set dosyası: `tools/data_backup/paths.default.json`  
`needs_halit_confirm: true` olan kökler, `-AllowUnconfirmed` olmadan **atlanır**.

---

## Checklist (Halit)

| # | Adım | Durum |
|---|---|---|
| 1 | Path set’i oku; onaylı kökleri doğrula / `enabled` düzenle | **Halit confirm gerekir** |
| 2 | Fine-grained PAT: repo `DBMalzeme`, **Contents: Read and write** (Release create/upload). Domain PC’de yalnız `GH_TOKEN` — sohbete yapıştırma | |
| 3 | Repo’yu ops PC’ye al: `C:\TalepKontrol-ops` (Aktif sync ile aynı klon olabilir) | |
| 4 | Dry: `PackageOnly` sonra (ağ açıksa) `UploadOnly` / `Full` | |
| 5 | `Register-WeeklyBackupTask.ps1` (Pazar 22:00 varsayılan) | |
| 6 | İlk Release: `https://github.com/berkanberk-pixel/DBMalzeme/releases` → `data-backup-YYYYMMDD` | |

---

## Domain `api.github.com` engeli

CEDAS ağı sık sık `api.github.com` engeller (Aktif in-app pull / REST aynı kısıt).

**Önerilen iki aşama:**

1. **Domain PC (UNC okur):** yalnız paketle  
   ```powershell
   powershell -ExecutionPolicy Bypass -File C:\TalepKontrol-ops\tools\data_backup\Backup-TalepDataToGitHub.ps1 `
     -Mode PackageOnly -AllowUnconfirmed
   ```
   Çıktı: `%TEMP%\talep-data-backup-YYYYMMDD\package\` (`*.zip` + `backup-manifest.json`).

2. **GitHub’a çıkan makine** (ev/VPN/proxy veya `gh` çalışan host):  
   ```powershell
   $env:GH_TOKEN = '<PAT>'   # User env; commit etme
   powershell -ExecutionPolicy Bypass -File C:\TalepKontrol-ops\tools\data_backup\Backup-TalepDataToGitHub.ps1 `
     -Mode UploadOnly -PackageDir 'D:\stage\talep-data-backup-YYYYMMDD\package'
   ```

Paket klasörünü UNC/USB ile taşıyabilirsiniz. `HTTPS_PROXY` kurumsal proxy varsa Full tek makinede de denenebilir.

Betik önce **`gh release create/upload`** dener; yoksa REST (`api.github.com` + `uploads.github.com`).

---

## Tek makinede Full (API açıkken)

```powershell
[Environment]::SetEnvironmentVariable('GH_TOKEN', '<PAT>', 'User')
cd C:\TalepKontrol-ops
git pull
powershell -ExecutionPolicy Bypass -File tools\data_backup\Backup-TalepDataToGitHub.ps1 `
  -Mode Full -AllowUnconfirmed
```

İlk prod koşumundan önce `-AllowUnconfirmed` yerine path set’te onaylı kökleri
`needs_halit_confirm: false` yapın veya yalnız `0-Database` ile sınırlı tutun.

---

## Task Scheduler

```powershell
powershell -ExecutionPolicy Bypass -File C:\TalepKontrol-ops\tools\data_backup\Register-WeeklyBackupTask.ps1 `
  -OpsRepoRoot C:\TalepKontrol-ops `
  -DayOfWeek Sunday -TimeOfDay 22:00 `
  -AllowUnconfirmed   # path set onaylanana kadar; sonra bu bayrağı kaldırıp task’ı yeniden kaydedin
```

Task kullanıcısının ortamında `GH_TOKEN` olmalı. SMB şifresi GitHub’a konmaz.

Kaldırma: `Register-WeeklyBackupTask.ps1 -Unregister`

---

## Retention

Varsayılan: son **8** `data-backup-*` Release; daha eskiler silinir (`-KeepWeeks` / paths JSON).  
`-SkipPrune` ile budama kapalı.

Asset üst sınırı ~1.9 GB (GitHub ~2 GB). Aşılırsa path set’te kökü bölün.

---

## Geri yükleme (özet)

1. İlgili `data-backup-YYYYMMDD` Release’ten ZIP’leri indirin.  
2. `backup-manifest.json` sha256 doğrulayın.  
3. Bakım penceresinde UNC hedeflere açın (önce salt-okunur kopya / yan klasör; canlı `0-Database` üzerine kör yazmayın).  
4. Ortak **yazılabilir** SQLite eklemeyin; mevcut dosya + yerel indeks modelini koruyun.

---

## Bu bulut ajanının yapamadıkları

| Madde | Sonuç |
|---|---|
| UNC `\\cedas.com\...` okuma | İmkânsız |
| Domain Task Scheduler kaydı | Halit ops PC |
| PAT oluşturma / sohbete yazma | Yapılmaz |
| `paths.default.json` canlı onay | **Halit confirm** |
| PR merge | İstenmedi — açık bırakılır |
