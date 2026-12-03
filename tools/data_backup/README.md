# Weekly data backup → GitHub Release

UNC-centric ops scripts. Packages Talep Kontrol / DBMalzeme **data folders** and uploads
them as Release assets (`data-backup-YYYYMMDD`). Does **not** put large CSV/SQLite into git history.

Aktif uygulama paketleri ayrıdır (`aktif-*` + `Sync-AktifFromGitHub.ps1`).

| Dosya | Rol |
|---|---|
| `paths.default.json` | Yedeklenecek UNC kökleri (Halit onay bayrakları) |
| `Backup-TalepDataToGitHub.ps1` | Paketle + Release yükle (`Full` / `PackageOnly` / `UploadOnly`) |
| `Register-WeeklyBackupTask.ps1` | Task Scheduler (haftalık) |

Operatör runbook: [docs/data-backup/OPS_RUNBOOK.md](../../docs/data-backup/OPS_RUNBOOK.md)
