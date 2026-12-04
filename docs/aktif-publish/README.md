# Aktif otomatik yayın (GitHub → UNC)

Amaç: `main` birleşince Aktif `TalepKontrol.zip` + `manifest.json` üretmek; istemciler
GitHub indirmeden, mevcut `otomatik_guncelleyici` ile ağ `9-Uygulama\Aktif` üzerinden güncellensin.

## Akış

```
push/merge → main
    → GitHub Actions (ubuntu): build_aktif_package.py
    → Artifact + Release tag aktif-<release_id>
    → (A) self-hosted Windows/cedas runner: Sync-AktifToUnc.ps1
      veya
      (B) domain makinede zamanlanmış: Sync-AktifFromGitHub.ps1
    → UNC ...\9-Uygulama\Aktif\manifest.json + Paketler\<id>\TalepKontrol.zip
    → Kurulu PC açılışta otomatik_guncelleyici kurar
```

github-hosted runner `\\cedas.com\...` UNC yoluna **erişemez**. UNC adımı self-hosted
runner veya dosya sunucusundaki çekme betiği ile yapılır.

## Operatör tek satır (UNC yayın)

**Uygulama içi (tercih, yönetici):** Veri Merkezi → Aktif Paket → GitHub PAT kaydet (DPAPI) →
«Kontrol et / çek». UNC manifest ile GitHub `aktif-*` Release karşılaştırılır
(`published_at` / sha256 / release_id); daha yeni olan UNC’ye yazılır; yerel kurulum
mevcut package-update / banner yolunu kullanır.

**Zamanlanmış betik (alternatif):** Domain’e bağlı, hem GitHub hem UNC gören bir Windows
makinede (repo klonu veya scripts kopyası). Seçim: GitHub **Latest** `aktif-talep-*`
(yoksa newest `published_at`); token yolu aynı kalır (`GH_TOKEN` / `-GitHubToken`).

```powershell
powershell -ExecutionPolicy Bypass -File tools\aktif_publish\Sync-AktifFromGitHub.ps1 -PruneOldPackages
```

Özel repo için: `GITHUB_TOKEN` / `GH_TOKEN` ortam değişkeni (contents:read) veya
`-GitHubToken`. Uygulama içi jeton env’ye yazılmaz (Hermes gibi yerel DPAPI/Secrets).

Yerel klasörden UNC’ye:

```powershell
powershell -File tools\aktif_publish\Sync-AktifToUnc.ps1 -SourceAktif .\Aktif -PruneOldPackages
```

**Halit one-time setup** (Task Scheduler, PAT, optional self-hosted runner, checklist):
[OPS_RUNBOOK.md](./OPS_RUNBOOK.md)

## Secrets / variables

| Ad | Tür | Gerekli mi | Ne için | Kim ayarlar |
|---|---|---|---|---|
| `GITHUB_TOKEN` | Actions built-in | Evet (otomatik) | Release + artifact yazma (`contents: write`) | — |
| `GH_TOKEN` / `GITHUB_TOKEN` | Ops PC ortamı | Private repo’da evet | `Sync-AktifFromGitHub.ps1` Release indirme | Halit (domain PC) |
| `vars.AKTIF_UNC_SELF_HOSTED` | Repository variable | Path A | `'true'` ise `publish-unc` işi çalışır | Halit (admin `gh` / UI) |
| `vars.AKTIF_UNC_ROOT` | Repository variable | Opsiyonel | Boşsa `config.json` → `update_share` | Halit |
| Self-hosted runner labels | Runner | Path A | `self-hosted`, `Windows`, `cedas` | Halit |

SMB kullanıcı/şifre secret’ı **gerekmez** self-hosted/domain makine zaten UNC ACL ile yazıyorsa.
Cloud runner’dan SMB denemeyin. Cloud agent Actions variables/runner token API’sine 403 alır;
repo admin (Halit) ayarlar — ayrıntı runbook’ta.

## Yerel / CI paket üretimi

```bash
python tools/aktif_publish/build_aktif_package.py \
  --build "20261202-v1.0.4-label" \
  --notes "açıklama" \
  --write-source-config
```

Önceki `Aktif/Paketler/talep-*/TalepKontrol.zip` temel alınır; kaynak overlay edilir;
`_runtime_packages` ZIP içinden korunur. `yayin_yonetimi.validate_zip` zorunlu.

## Workflow

Dosya: `.github/workflows/aktif-publish.yml`

- Tetik: `main` push (ilgili path’ler) veya `workflow_dispatch`
- `build`: ubuntu-latest → artifact + `aktif-<release_id>` Release
- `publish-unc`: yalnız self-hosted + `vars.AKTIF_UNC_SELF_HOSTED=true` veya manuel `publish_unc`

## Doğrulama

1. Actions yeşil; Release varlıkları: `manifest.json`, `TalepKontrol.zip`
2. UNC `Aktif\manifest.json` `release_id` / `sha256` Release ile aynı
3. Kurulu PC: uygulamayı kapat → aç → `%LOCALAPPDATA%\TalepKontrol\Guncelleme\son_kurulum.json` sha eşleşir
