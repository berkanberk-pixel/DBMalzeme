# Aktif publish tools

- `build_aktif_package.py` — önceki Aktif ZIP üzerine kaynak overlay; `Aktif/manifest.json` + `Paketler/<id>/TalepKontrol.zip`
- `Sync-AktifToUnc.ps1` — yerel Aktif ağacını UNC’ye (önce ZIP, sonra manifest)
- `Sync-AktifFromGitHub.ps1` — son `aktif-*` Release’i indirip UNC’ye yazar

Operatör ve secret tablosu: [docs/aktif-publish/README.md](../../docs/aktif-publish/README.md)
