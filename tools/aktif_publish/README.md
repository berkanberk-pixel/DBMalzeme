# Aktif publish tools

- `build_aktif_package.py` — önceki Aktif ZIP üzerine kaynak overlay; `Aktif/manifest.json` + `Paketler/<id>/TalepKontrol.zip`
- `Sync-AktifToUnc.ps1` — yerel Aktif ağacını UNC’ye (önce ZIP, sonra manifest)
- `Sync-AktifFromGitHub.ps1` — GitHub **Latest** `aktif-talep-*` (yoksa newest `published_at`) Release’i indirip UNC’ye yazar; token: `-GitHubToken` / `GH_TOKEN`

Operatör ve secret tablosu: [docs/aktif-publish/README.md](../../docs/aktif-publish/README.md)
