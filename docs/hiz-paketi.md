# Sunucusuz hız paketi

Kilitler: sunucu yok · ortak klasör sakla/oku · ortak yazılabilir SQLite yok · progressive boot.

## Hedef

Ortak alanda salt-okunur yayın + istemci yerel indeks; değişmeyen kaynakta rebuild yok; UI UNC ile kilitlenmesin.

## Sıra

1. **Pending SHA seyrek** — ✅ `talep-b50be49287f96c01` (mtime/size; ≥8MiB örneklem; accept tam SHA).
2. **Bildirim MB51 cache** — ✅ `talep-57b6e79bb0bddc68` (TTL + scan/item digest; her tick full değil).
3. **Book → grid/API** — ✅ `talep-ce0206fea6b49158` (ZMM048/MB52/ZMM098 IndexedDB book kaldır; indeks+`/api/grid`).
4. **Incremental + async force** — ✅ `talep-cdf67c833a014401` (F-001 kalem; F-002 retarget; F-003 ZMM098/MB52 delta; forceScan async).
5. **Merkez salt-okunur snapshot seed** — ✅ `talep-f02c99deb4b4f0d0` (`0-Database/KAYNAK_INDEKS` → yerel Index hızlı boot).
6. **Harici HTTP API kaynak adapter** — ✅ `talep-c653279608e7a671` (istemci `http_sources` → inbox/override → ACTIVE/`KAYNAK_VERILERI`; ayrı uygulama sunucusu yok).
7. **ZMM048 kalemli keyed delta** — ✅ HIZ-006 / `cursor/zmm048-keyed-delta-a823` (şema v8 `res_item`; F-003 accept yolu full reload yok; KESIF/TANIMLAR hâlâ reload).

## Ölçü

Açılış usable süre · Yenile UI kilit süresi · MB51 lazy ilk görünüm · Ctrl+Q `sourceAccess` false olmaması · ZMM048 accept `rowDelta` (tek kalem).

## Dışı

Ortak yazılabilir SQLite · ayrı API sunucusu (istemci HTTP adapter hariç) · Tesis otomatik COMMITTED · sessiz F-010 / MB51 iş kuralı değişimi.
