# DBMalzeme / Talep Kontrol

- `Aktif/`, `Yonetim/`, `Talep_Kontrol.exe` — Windows dağıtım paketi
- `talep_work/` — geliştirme kaynağı (0-Database merkezi kopya + satır farkı hesabı)
- [ChatGPT / Cursor ortak notları](docs/coordination/README.md) — kullanıcı kararları, açık revizyonlar, test kanıtları ve revizyon günlüğü
- [AGENTS.md](AGENTS.md) — geliştirme araçları için başlangıç noktası
- [Aktif otomatik yayın](docs/aktif-publish/README.md) — `main` CI → Release; UNC için self-hosted veya `Sync-AktifFromGitHub.ps1`

Ayrıntı: [geliştirme README'si](talep_work/README.md).

Not: İncelenen kodda değişen kaynak tablosu bütünüyle yeniden indekslenir; gerçek satır delta işleme hedefi F-003 olarak açıktır.
