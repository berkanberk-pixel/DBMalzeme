# Revizyon günlüğü

## KAYNAK-SAGLIGI-CHROME-001 — 2026-12-11 — Global kaynak sağlığı strip kalksın (DTK-79)

- Halit: «Kaynak sağlığı · teşhis · güncellik tüm sayfalarda geliyor gelmesin» → plan `docs/kaynak-sagligi-chrome-plan.md` **Uygula**; Halit **merge** (#58, #56+#57 main sonrası rebase).
- Global `<details id="dataHealthDetails">` chrome kaldırıldı; kaynak sağlığı / güncellik yalnız Veri Merkezi `health` / `freshness` sekmelerinde.
- `#sourceAccessBanner` daraltıldı: yalnız kritik salt-okunur erişim (24s güncellik satırları global değil).
- Keep/accept/inspect modal + DC `dcHealthBody` / `dcFreshnessBody` korundu. Ops sekmeleri / MB51 stall (#56/#57) dokunulmadı.
- Test: `test_halit_ux_ops.HalitUxOpsTests.test_source_health_global_strip_removed`.
- PR: [#58](https://github.com/berkanberk-pixel/DBMalzeme/pull/58).

## MB51-STALL-001 — 2026-12-11 — Cold MB51 post-insert stall (DTK-76)

- Halit onay: diag `docs/diag-mb51-index-stall.md` → **Uygula**; Halit **merge** (#57, #56 sonrası rebase).
- Kök: insert bitmiş (`MB51 indeks · N`); progress’siz `_retain_mb51_history` (full-reload/schema) veya UNC `_estimate_row_total`.
- Kod: cold/full-reload’da retain **atla**; incremental retain öncesi progress + `ix_mb51_retain_key`; estimate heartbeat + 8s bütçe/heuristik; MONITOR soft = `usable||building`.
- Dosyalar: `indexed_engine.py`, `app.js`. Test: `test_mb51_history_retain`, `test_tani_live_loading`, `test_monitor_kesif_ops`.
- Ops sekmeleri ayrı (#56). F-010 / ortak yazılabilir SQLite dokunulmadı.

## OPS-SEKME-001 — 2026-12-11 — Ops yatay rapor sekmeleri kaldırma (DTK-77)

- Halit: plan `docs/ops-sekme-kaldir-plan.md` → **Uygula** (S1, chrome kalsın; Ket/Bakım/Tesis/Led).
- Sağ `.work-report26-tabs` dört view’da `hidden`; `data-report-tab` düğmeleri DOM’da (sol menü `openOpsReportTab` click).
- CSS: gizli şerit + notch `margin-top` düzeltmesi (`:has(.work-report26-tabs[hidden])`).
- Metin: «Sol menüden rapor…»; yardım adımları güncellendi. F-010 / Tesis ekstra paneller / `tesisHistory` / `finalRecord` dokunulmadı.
- Test: `test_menu_ia_restructure.MenuIaRestructureTests.test_ops_report_tabs_hidden_sidebar_owns_page`.
- PR: [#56](https://github.com/berkanberk-pixel/DBMalzeme/pull/56) merged.

## SIFIRDAN-0DB-001 — 2026-12-11 — Sıfırdan 0-DB seed / Excel fark kilidi (DTK-74)

- Halit: «Sıfırdan yüklemede ilk verileri 0-Database’den alsın; farklılıklar varsa Excel’den.» Plan `docs/sifirdan-yukle-0db-excel-plan.md` → **Uygula**; async forceScan+accept kalsın.
- Davranış zaten hizalı → ürün mantığı değişmedi; test/doküman kilidi + seed-fail (Ctrl+Q: `seededFromCentral=0` + cold MB51) sözleşmesi.
- Kod yorumu: `central_index_snapshot.py`, `server._initial_engine_prepare`. Test: `test_sifirdan_0db_excel_lock.py`.
- Dump kök nedeni (neden seed fail) ayrı worker (DTK-75); bu PR yalnız kilit + fail yolu yansıtması.
- F-010 / progressive / ortak yazılabilir SQLite dokunulmadı.
- Test: `python3 -m unittest discover -s talep_work/tests -p 'test_sifirdan_0db_excel_lock.py'` → 8 OK.

## MENU-IA-OPS-001 — 2026-12-11 — Ket/Bakım/Tesis/Led alt menü veri yükleme (DTK-72)

- Halit: #53 sonrası Ket/Bakım/Tesis/Led altında sayfa/veri yok; önceki gibi listelensin; veri duruyor; rapor sekmeleri kalsın; `finalRecord` korunsun.
- Kök neden: M2 alt menüleri `q28-virtual` düğmeleri (`data-view` + `data-report-tab`); orijinal `ops*` nav `replaceChildren` ile DOM’dan düşüyor. `navTo` ilk `.nav-item[data-view=ops*]` olarak virtual’ı tıklıyor → `initNav`/`loadWorkOperations` çalışmıyor (öz yineleme riski).
- Düzeltme: kullanılmayan ops orijinallerini `#q28-nav-stash`’e al; `navTo`/`navNode` yalnız `q28-menu-original` / non-virtual; ardından rapor sekmesi. Veri/API/formül değişmez.
- Test: `test_menu_ia_restructure` (+ ops stash/navNode). PR: `cursor/ops-submenu-load-fix-e383` (merge yok).

## MENU-IA-001 — 2026-12-11 — Menü yeniden yapılandırma (Halit Uygula)

- Halit: plan `docs/menu-restructure-plan.md` + deltalar — **Uygula**.
- Nav (FIX28Q tek kaynak): Rezervasyon kontrol; Ket/Bakım/Tesis/Led + rapor sekmeleri (Fark Listesi yok); Tesis + Kontrol Geçmişi; Raporlar grubu yok; Yönetim Raporları → Veri Merkezi; SAP Verileri; Ayarlar → Yardım üstü; `finalRecord` korunur.
- FIX28J `initNav28J` no-op (finalRecord token test için kalır).
- Rol: `navDataCenter` / `navManagement` responsibility alanları + DC kullanıcı formu checkbox MVP; designated admin her ikisini görür.
- Test: `talep_work/tests/test_menu_ia_restructure.py` (+ `test_final_record_hydrate` menü literal).
- PR branch: `cursor/menu-ia-restructure-88fd` (merge yok).

## F010-MB51-SCOPE-001 — 2026-12-11 — MB51-öncelikli kapsam (ZMM048 gap / DTK-67)

- Halit onayı: Tesis hariç MB51 fiili kesin otorite; ZMM048 sürekli düşer — keşif düşümü ZMM048’e tam bazlanmamalı. Önceki «ZMM048 geri getir / iki bacak temizle» tavsiyesi iptal.
- Toast `5100141033: … tek bir kaynak-hedef depo ve birim doğrulanamadı`: ZMM048 0 + STOCK_LEDGER tek bacak 311’de fail-closed ürün boşluğuydu.
- Kod: `mb51_reconciliation` — ZMM048 yokken merdiven COMMITTED Kaynak/Hedef → `scope_from_stock_legs` (2 bacak) → tek bacak hedef inbound (`SINGLE_LEG_TARGET_RECEIPT` / `_count_single_leg_target_receipt`); kaynak MB51’den uydurulmaz. `capacity_source_facts` isteğe bağlı `sourceUY/sourceDY` hint.
- F-010 formülü aynı: `Kalan = Keşif − doğrulanmış MB51 fiili (− bekleyen onay evaluate’de)`.
- Test: `tests.test_depo_birim_dogrulama` (tek bacak 311, hint, COMMITTED, UOM fail-closed + 2 bacak/3+ regresyon) + `tests.test_kesif_mb51_remaining` OK.
- Plan: store `docs/mb51-primary-scope-zmm048-gap.md`. PR branch: `cursor/mb51-primary-scope-zmm048-c69b` (merge yok).

## HIZ-006 — 2026-12-11 — ZMM048 kalemli keyed row delta (F-003)

- Kullanıcı isteği (DTK-69): hız paketi sonrası dilim; doğruluk/istikrar; progressive; F-010/MB51 kuralı sessiz değişmesin; #50/#51 dokunulmasın.
- Önceki: ZMM048 diff kalemli (F-001) fakat indeks şemasında kalem yok → accept tam `DELETE FROM zmm048` + full reload.
- Yeni: `INDEX_SCHEMA_VERSION=8` + `zmm048.res_item`; `DELTA_SOURCES` + ZMM048; keyed DELETE+INSERT (`rowDelta`); açık rezervasyon `removedKeys` silinir (MB51 geçmiş koruması yok); schema mismatch → full rebuild; occurrence `#n` → reload fallback; grid/decision `itemNo`.
- Dosyalar: `source_row_diff.py`, `indexed_engine.py`, `test_source_row_diff.py`, `test_incremental_row_delta.py`, `test_book_grid_api.py`, backlog/log, `docs/hiz-paketi.md`.
- Test: `python3 -m unittest discover -s talep_work/tests` → 224 OK (sentetik). F-010 suite dokunulmadı.
- Kilitler: ortak yazılabilir SQLite yok; sunucu yok; KESIF/TANIMLAR hâlâ tablo reload; merkez snapshot şema 8 için yeniden publish gerekir.
- PR branch: `cursor/zmm048-keyed-delta-a823` (merge yok).

## BOOT-CAND-001 — 2026-12-11 — Progressive boot «ağ adayı eksik» false positive

- Halit / DTK-68: «Merkezi kayıt · … ağ adayı eksik: ZMM048, MB51, MB52, ZMM098, TANIMLAR, KESIFLER» — progressive/light boot `_candidate_sources={}` iken UI bu uyarıyı tüm kaynaklar için basıyordu; merkez ACTIVE/usable indeks varken ürün hatası.
- Kod: `source_access_state` light/async + `candidateScanPending` iken «ağ adayı eksik» notu yok; light TTL refresh önceki managed aday haritasını korur (`_active_only_light_snapshot(previous_candidates=…)`).
- Test: `SourceAccessStateTests` (light/async), `test_light_snapshot_preserves_prior_candidates`, `test_light_cache_refresh_keeps_prior_candidates` — OK.
- PR branch: `cursor/merkezi-kayit-ag-adayi-c6a8` (merge yok). Gerçek UNC `external_root` yanlışsa managed scan sonrası kısmi eksik notu ayrı kalır.

## SPLASH-YAW-002 — 2026-12-08 — Softer Y-yaw ±3.5° / 4.0s

- Halit: yaw yönü OK; motion **daha yumuşak / smooth / hafif** — amp ~±3–4°, gentler period; early presence korunur.
- Yer: `Update-SplashBrandRock` — `$yawDeg=3.5*$wave`, `$period=4.0`, `$focal=$hw*3.2`; single-piece; keyed; no İletim.
- Test: `test_native_splash_logo_rock_motion` (±3.5° / 4.0s; not ±5.5° / 3.0s).
- PR branch: `cursor/splash-first-restore-94ff` (#49 draft; merge yok).

## SPLASH-YAW-001 — 2026-12-08 — Single-piece Y-axis yaw ±5.5°

- Halit / DTK-63: **ONE** logo piece; motion = rotation about **vertical (Y)** ±5.5° (default; not mid-split / opposing pulse).
- Yer: `Update-SplashBrandRock` — perspective `DrawImage` parallelogram (`$yawDeg=5.5*$wave`, `$focal=$hw*2.6`); keyed splash; no İletim.
- Test: `test_native_splash_logo_rock_motion` (`$yawDeg` + `$destPts`; no `$pulseL`/`$midSrc`).
- PR branch: `cursor/splash-first-restore-94ff` (#49 draft; merge yok).

## SPLASH-INOUT-002 — 2026-12-08 — Opposing L/R içe–dışa (ters yönde)

- Halit / DTK-63: Sol ve sağ **birlikte** uniform scale olmasın; **ters yönde** — left `$pulseL=1±0.09·sin`, right `$pulseR=1∓0.09·sin` (3.0s).
- Yer: `Update-SplashBrandRock` — brand mid-split `DrawImage` halves about vertical midline.
- Test: `test_native_splash_logo_rock_motion` (`$pulseL`/`$pulseR`; no uniform `$pulse=`).
- PR branch: `cursor/splash-first-restore-94ff` (#49 draft; merge yok).

## SPLASH-INOUT-001 — 2026-12-08 — Halit A: keyed splash + içe–dışa scale pulse

- Halit / DTK-63: **A** true-first brand splash; motion **içe–dışa** (scale toward/away), not L/R ±5.5° tilt; **no** HTML «İletim Direkleri» stage.
- Yer: `talep_work/Talep Kontrol/START_GUI.ps1` — keyed `$splash.BackColor=$script:splashKey`; first pass used uniform `$pulse` (superseded by SPLASH-INOUT-002).
- Test: `test_boot_handoff.test_native_splash_logo_rock_motion` (pulse + keyed; no RotateTransform / İletim).
- PR branch: `cursor/splash-first-restore-94ff` (#49 draft; merge yok — görsel onay).

## SPLASH-AKTIF-001 — 2026-12-08 — Splash first rock + İletim Direkleri Aktif sync

- Halit / DTK-63: Splash animasyonlarını **ilk hale** (belirgin tek eksen ±5.5° / 3.0s / saf sin) + yalnız «İletim Direkleri» arka planına çevir.
- Kaynak (`talep_work/.../START_GUI.ps1`): PR #48 / SPLASH-BG-001 ile zaten doğruydu; multi-axis / 20 stil yok; motion değişmedi.
- Sapma: repo `Aktif/` hâlâ Dec-1 `talep-b3073d428a6f2434` (rock/İletim yok, GIF logo). Yeni paket `talep-d99733afbddeeba3` kaynak overlay ile senkronlandı.
- Test: `test_boot_handoff.test_native_splash_logo_rock_motion` + `test_native_splash_loader_dots_compact` OK.
- PR branch: `cursor/splash-first-restore-94ff` (merge yok).

## SPLASH-BG-001 — 2026-12-04 — İletim Direkleri splash background + first rock

- Halit / DTK-62 follow-up: İlk tek eksen logo rock kalsın; ayrıca HTML `Talep_Kontrol_20_Acilis_Modeli.html` içinden yalnız **«İletim Direkleri»** (`iletim-direkleri` / `transmissionTowers`) splash arka plan / açılış animasyonu olsun (20 stil random yok).
- Yer: `talep_work/Talep Kontrol/START_GUI.ps1` — `Update-SplashIletimDirekleri` (arkada) + `Update-SplashBrandRock` (önceki ±5.5° / 3.0s / saf sin / TranslateTransform).
- Animasyon: HTML ile aynı 1.6s progress (ease phase); tamamlanınca donar. 960×540 tasarım alanı panoya ölçeklenir. PixelFormat parenthesized; compact dots aynı.
- Test: `test_boot_handoff.test_native_splash_logo_rock_motion` (rock + İletim Direkleri kilitleri; multi-axis/20-stil yok).
- PR branch: `cursor/splash-first-version-3a8d` (#48; merge yok).

## SPLASH-LOGO-004 — 2026-12-04 — Splash first single-axis rock (revert #47)

- Halit / DTK-62: Multi-axis + 20 HTML açılış stili (#47 / SPLASH-STYLE-001) istenmiyor; Halit’in beğendiği **ilk belirgin tek eksen rock** geri gelsin (soft ±2.6° / 3.4s öncesi).
- Yer: `talep_work/Talep Kontrol/START_GUI.ps1` — `Update-SplashBrandRock` (SPLASH-LOGO-003 ile aynı).
- Geri alınan: `splashOpeningStyles` (20 stil) / `Get-Random` / `Get-SplashProjectedPoint` / `Add-SplashStyleAccent` / yaw-pitch-roll şerit `DrawImage`.
- Korunan: period `3.0s`; açı `±5.5°`; sway `10.0px` float `TranslateTransform`; saf `sin`; pad `0.90`; PixelFormat parenthesized `Format32bppArgb` (#42); compact dots (#40 / SPLASH-DOTS-001).
- Test: `test_boot_handoff.test_native_splash_logo_rock_motion` + `test_native_splash_loader_dots_compact`.
- PR branch: `cursor/splash-first-version-3a8d` (merge yok).

## SPLASH-STYLE-001 — 2026-12-04 — Splash multi-axis + random HTML opening styles

- Halit / DTK-61: Logo hareketi HTML modeldeki gibi **çok eksenli / derin** (tek eksen rock değil); `Talep_Kontrol_20_Acilis_Modeli.html` içindeki 20 açılış stilinden her açılışta **random** biri.
- Yer: `talep_work/Talep Kontrol/START_GUI.ps1` — `splashOpeningStyles` + `Get-SplashProjectedPoint` + `Add-SplashStyleAccent` + `Update-SplashBrandRock`.
- Logo: yaw/pitch/roll + perspektif şerit `DrawImage` (CSS `rotateY/X/Z` hissi; GDI+). Stil aksanları hafif cyan/azure çizimler (tam Canvas port değil).
- Random: `$script:splashOpeningStyles | Get-Random` bir kez / launch; log `Splash opening style: <id>`.
- PixelFormat (#42 / SPLASH-PF-001) parenthesized `New-Object … Format32bppArgb` korunur. Noktalar (SPLASH-DOTS-001) aynı.
- Test: `test_boot_handoff.test_native_splash_logo_rock_motion` (20 stil + multi-axis + enum kilidi).
- PR branch: `cursor/splash-multi-axis-styles-055f` (merge yok).

## UPD-CHECK-001 — 2026-12-04 — Uygulama güncellemeleri kontrol et (UNC+GitHub)

- Halit / DTK-60: Veri Merkezi → Aktif Paket içinde açık «Uygulama güncellemeleri kontrol et» düğmesi.
- Yer: `index.html` / `app.js` (Aktif Paket, GitHub jeton kartının üstünde); `server.uygulama_guncelleme_kontrol`; `github_aktif_pull.is_dns_or_name_resolution_error`.
- Davranış: UNC `Aktif/manifest.json` ↔ yerel `son_kurulum` **ve** GitHub Latest `aktif-*`. Daha yeni kaynak (published_utc / sha / release_id) tercih; GitHub yeniyse UNC’ye çek → mevcut package-update / «Güncelle & yeniden başlat» / AUTO_BASLAT. DNS 11001 soft: UNC↔yerel sürer. Mevcut «Kontrol et / çek» korunur. Ayrı Yönetim menüsü / yeni sunucu yok.
- Ekran düzeltmesi: yerel < ağ (ör. adee… < a5a…) ve GH eski (cbc…) iken «Kontrol et/çek» GitHub→UNC yazmaz (doğru); kontrol düğmesi **UNC→yerel** (`unc_yerel_yeni` + canApply + AUTO_BASLAT paneli). GH kartı `lastSyncedReleaseId` ile canlı Latest’i karıştırmaz.
- Test: `tests/test_uygulama_guncelleme_kontrol.py` (UI route, DNS soft+UNC yeni, GitHub yeni→çek, UNC>yerel apply, admin gate).
- PR branch: `cursor/uygulama-guncelleme-kontrol-011d` (merge yok).

## SPLASH-LOGO-003 — 2026-12-04 — Splash logo rock prominent (smoothed)

- Halit / DTK-59: Soft ±2.6° / 3.4s (SPLASH-LOGO-002 / #43) final istenmiyor; ilk paylaşılan **belirgin** rock (±5.5°, ~2.9–3.2s) geri gelsin ama akıcı kalsın.
- Yer: `talep_work/Talep Kontrol/START_GUI.ps1` — `Update-SplashBrandRock`.
- Parametre: period `3.4→3.0s`; açı `±2.6°→±5.5°`; sway `3.5→10.0px` float `TranslateTransform` (Left jitter yok); wave saf `sin` (3. harmonic yok); pad `0.94→0.90`. Timer 40ms.
- PixelFormat (#42 / SPLASH-PF-001) parenthesized `New-Object … Format32bppArgb` korunur.
- Noktalar (SPLASH-DOTS-001) aynı.
- Test: `test_boot_handoff.test_native_splash_logo_rock_motion` (yeni sabitler + enum kilidi).
- PR branch: `cursor/splash-logo-rock-prominent-5863` (merge yok).

## AKTIF-SYNC-001 — 2026-12-04 — Sync-AktifFromGitHub Latest seçimi

- Halit / DTK-58: Ops `Sync-AktifFromGitHub.ps1` `aktif-talep-cbc75bb5c4893c9f` seçti; GitHub Latest `aktif-talep-0843406c36951923` idi.
- Kök: `/releases?per_page=20` sırasının ilk `aktif-*` satırı alınmıştı; API sırası Latest/`published_at` değil (cbc75bb listede 0843406’dan önce).
- Düzeltme (yalnız Sync script + mevcut token yolu): (1) `GET /releases/latest` + `aktif-talep-*` / non-draft / non-prerelease; (2) yedek: non-draft `aktif-talep-*` içinde newest `published_at`. UTF-8 konsol çıktısı.
- Kapsam dışı: uygulama içi auto-pull, CI→UNC, daha geniş GitHub entegrasyonu yok.
- Doğrulama: canlı API — Latest=`0843406…`; eski first-pick=`cbc75bb…`; yeni mantık Latest ile eşleşir.
- PR branch: `cursor/fix-aktif-sync-latest-6eaf` (merge yok).

## SPLASH-LOGO-002 — 2026-12-04 — Splash logo rock soft/smooth

- Halit / DTK-57: Splash logo rock eski sürüme yakın hafif brand rock; mevcut ±5.5° / 10px + 3. harmonic sert/kırık hissediyordu. Daha akıcı ve canlı olsun.
- Yer: `talep_work/Talep Kontrol/START_GUI.ps1` — `Update-SplashBrandRock`.
- Parametre: period `2.9→3.4s`; açı `±5.5°→±2.6°`; sway `10px Left→3.5px` float `TranslateTransform`; wave saf `sin` (3. harmonic kaldırıldı); pad `0.90→0.94`. Timer 40ms korunur.
- PixelFormat (#42 / SPLASH-PF-001) parenthesized `New-Object … Format32bppArgb` dokunulmaz.
- Noktalar (SPLASH-DOTS-001) aynı.
- Test: `test_boot_handoff.test_native_splash_logo_rock_motion` (yeni sabitler + enum kilidi).
- PR branch: `cursor/splash-logo-rock-soft-04ae` (merge yok).

## SPLASH-PF-001 — 2026-12-04 — Splash PixelFormat enum (START_GUI crash)

- Halit / DTK-56: Release `talep-c1409f6afdd1bb06` açılışında `Talep Kontrol açılamadı` — `Bitmap` argüman 2'ye `"[Drawing.Imaging.PixelFormat]::Format32bppArgb"` stringi gidiyordu.
- Kök: `New-Object Drawing.Bitmap $w,$h,[Drawing.Imaging.PixelFormat]::Format32bppArgb` (parensiz) PowerShell'de enum ifadesini stringleştirir.
- Düzeltme: `New-Object Drawing.Bitmap(..., [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)` — `brandMaster` + `brandRockBitmap` (rock animasyonu aynı).
- Test: `test_boot_handoff.test_native_splash_logo_rock_motion` (ctor/enum kilidi).
- PR branch: `cursor/splash-pixelformat-fix-4e63` (merge yok).

## DEPO-BIRIM-003 — 2026-12-03 — Kaynak-hedef depo/birim (5100135843)

- Halit / DTK-53: Kontrol Et toast `…5100135843: Rezervasyon/malzeme için tek bir kaynak-hedef depo ve birim doğrulanamadı` (istemci `talep-d989929f5be9476c` = #28/#30 sonrası).
- Yol: `runCheck` → capacity → F-010 `depot_discovery_issued` → `scope_from_reservation` / `UNIQUE_STOCK_LEGS`.
- Kalan kök: (1) aynı rezervasyonda çok hedefli ZMM048 satırları keşif hedefi tekilken global `len(scopes)!=1`; (2) depo rotası tekilken çelişen dolu birimler (AD vs M) + 3+ MB51 bacağı (401 gürültü) → stock_legs kurtaramıyordu.
- Düzeltme: `scope_from_reservation(target_uy/dy, preferred_uom)`; master/preferred ile birim çözümleme; `_zmm048_source_hint` + stock_legs hint; reconcile referansında hedef filtresi; `scope_in_legs` ile gürültü bacağı.
- Test: `tests.test_depo_birim_dogrulama` (+ keşif/MB51). Gerçekten farklı kaynak depolar / master’a uymayan birim çelişkisi fail-closed.
- PR branch: `cursor/depo-birim-5100135843-0cc1`.

## F003-MB51-001 — 2026-12-03 — MB51 anahtarlı satır deltası

- Halit / DTK-55: MB51 INDEX rebuild her değişimde `DELETE`+tam reload olmamalı; ZMM098/MB52 gibi satır deltası.
- Kod: `DELTA_SOURCES` ← `MB51`; `build_engine` rowDelta yolu; `_delete_keyed_rows` / `_insert_mb51_delta`.
- Geçmiş: `removedKeys` silinmez (tarih filtresi daralması); yalnız `changed` sil+yaz, `added` ekle. Tablo-reload yolunda `_retain_mb51_history` aynı.
- Fallback: `deltaKeysCapped` (>50k) → `supportsRowDelta=false` → kaynak tablosu reload.
- Anahtar: `material_doc|doc_year|doc_item|movement|plant|storage` (`BUSINESS_KEYS` / `CURRENT_RULES` MalzemeBelgesi hedefiyle uyumlu bileşik).
- Test: `test_incremental_row_delta.test_mb51_row_delta_updates_changed_keeps_history`; `test_source_row_diff.test_mb51_supports_row_delta_keys` (9 OK).
- PR branch: `cursor/mb51-index-incremental-b4cc` (merge yok).

## SPLASH-DOTS-001 — 2026-12-03 — Native splash loader dots küçült

- Halit / DTK-51: Açılış splash üç cyan nokta daha küçük / daha az belirgin olsun; logo rock (#36 / SPLASH-LOGO-001) kalsın.
- Yer: `talep_work/Talep Kontrol/START_GUI.ps1` (WinForms Label+Timer; HTML `#loadingScreen` değil).
- Değişiklik: font nabzı 22–34pt → 11–15pt; kutu/aralık 52 → 26/28; dikey lift 7px → 3px. Softstep brightness + 40ms timer korunur; `Update-SplashBrandRock` dokunulmaz.
- Test: `test_boot_handoff.test_native_splash_loader_dots_compact` + mevcut `test_native_splash_logo_rock_motion`.
- PR branch: `cursor/splash-dots-kucult-7edb`.

## OPS-BACKUP-001 — 2026-12-03 — Haftalık GitHub veri yedeği (Release asset)

- Halit / DTK-52: Tüm Talep Kontrol / DBMalzeme verisinin haftada bir GitHub’a yedeklenmesi.
- Tercih: UNC-centric ops; büyük veri git history’ye yazılmaz; Aktif paketleri ayrı `aktif-*`.
- Ekleme: `tools/data_backup/` (`Backup-TalepDataToGitHub.ps1`, `Register-WeeklyBackupTask.ps1`, `paths.default.json`) + `docs/data-backup/OPS_RUNBOOK.md`.
- Tag: `data-backup-YYYYMMDD`; secret/PAT/`9-Uygulama\Aktif` hariç; `api.github.com` engeli için PackageOnly → UploadOnly.
- Path set’te `needs_halit_confirm` kökler var — canlı UNC listesi Halit onayı ister.
- Uygulama kodu / iş kuralı değişmedi. PR merge yok (açık bırakılır).
- PR branch: `cursor/haftalik-github-yedek-7dcb`.

## REF-TEDAS-002 — 2026-12-03 — Teknik Referanslar uygulama içi panel

- Halit / DTK-50: Yardım → Teknik Referanslar kartları harici tarayıcı yerine **uygulama içi** açılmalı; UI Talep Kontrol chrome ile uyumlu.
- UI: `#techRefsViewer` (nav rengi chrome + iframe); buton metni «Uygulamada Aç»; «Harici tarayıcıda» kopyası kaldırıldı; «Klasörü Aç» isteğe bağlı kaldı.
- Sunucu: `GET /api/tech-refs/handbook/...` UNC el kitabı proxy (path-safe); `open_tech_ref` şartname/handbook-index varsayılan `mode=in-app` + `embedUrl` (harici açmaz).
- Host: `START_GUI.ps1` `FrameNavigationStarting` → `AdditionalAllowedFrameAncestors` (TEDAŞ `X-Frame-Options: SAMEORIGIN` için localhost ancestor).
- Help: `help-content.json` / `help-ui.js` adımlar güncellendi. Test: `tests.test_tech_refs`.
- PR branch: `cursor/tech-refs-in-app-5adf` (merge yok).

## SPLASH-LOGO-001 — 2026-12-03 — Native splash logo rock (sağa sola)

- Halit / DTK-49 clarification: splash motion isteği üç nokta (#34) değil; logo/banner panelinin «sağa sola dönen» rock hareketi daha akıcı ve belirgin olsun.
- Yer: `talep_work/Talep Kontrol/START_GUI.ps1` — `Update-SplashBrandRock` (GDI+ `RotateTransform` + soft sway, 40ms timer, ~2.9s cycle, ±5.5° + 3rd harmonic). Brand kaynak: `talep-kontrol-banner.png`; nokta animasyonuna dokunulmadı.
- Asset: `assets/brand/talep-kontrol-acilis.gif` aynı parametrelerle yenilendi (72×40ms, ~1.0MB).
- Test: `test_boot_handoff.test_native_splash_logo_rock_motion`. WinForms canlı koşum bu ortamda yok; preview agent store `media/splash-logo-rock-preview.{png,gif}`.
- PR branch: `cursor/splash-logo-rock-motion-9ebb` (merge yok).

## REF-TEDAS-001 — 2026-12-03 — Yardım Teknik Referanslar (TEDAŞ + el kitabı)

- Halit / DTK-48: «TEDAŞ el kitabı merge et» — onaylı dilim: Yardım → Teknik Referanslar.
- UI: `techRefsView` (şartname harici link + UNC el kitabı aç); menü FIX28Q/UX28J; `help-content.json` konu + tip.
- Sunucu: `GET /api/tech-refs`, `POST /api/tech-refs/open`; varsayılan UNC `8-Talep Kontrol\10-Referans\Elektrik-Dagitim-Teknik-El-Kitabi`.
- Tarama: `10-referans` `revision_runtime` blocked; `NON_SOURCE_APP_FOLDERS`; Aktif ZIP / karar motoruna bağlanmaz.
- Ops şablon: `templates/referans/SURUM.example.txt`. Test: `tests.test_tech_refs`.
- PR branch: `cursor/tedas-teknik-referanslar-c072`.

## SPLASH-ANIM-001 — 2026-12-03 — Native splash loader motion

- Halit / DTK-47: Açılış splash’ındaki üç küçük cyan nokta daha akıcı ve belirgin olsun («Talep Kontrol hazırlanıyor» altı).
- Yer: `talep_work/Talep Kontrol/START_GUI.ps1` (WinForms Label+Timer; HTML `#loadingScreen` değil).
- Değişiklik: noktalar ~13pt→22–34pt (kutu/aralık 52); 40ms timer; time-based 2.6s smoothstep; brightness + vertical lift + cached font size pulse; brand cyan `0,205,234`; glow/mor yok.
- Test: `test_boot_handoff` splash gate + `test_app_icon_assets` START_GUI ikon OK. WinForms canlı koşum bu ortamda yok; preview `media/splash-loader-preview.png` (agent store).
- PR branch: `cursor/splash-loader-motion-7301` (merge yok).

## UX-SESSION-001 — 2026-12-03 — Header «Sorumlu iller» açılışta

- Halit / DTK-46 / İlk-18: Açılışta kullanıcı chip «Sorumlu iller: —» kalıyor; chip tıklanınca (Veri Merkezi → Kullanıcı) doluyor.
- Kök: `loadUserContext` yalnız chip/DC users/retry yollarında; `boot()` çağırmıyordu. `renderSessionUser` → `#sessionUserScope`.
- Düzeltme: `boot()` içinde `signalUiShellReady()` sonrası `loadUserContext(true)` (kaynak yüküyle paralel; chip tıklaması gerekmez).
- Test: `tests.test_boot_handoff.test_boot_hydrates_session_user_scope_without_chip_click`.
- PR branch: `cursor/kullanici-sorumlu-iller-startup-c0d1`.

## UI-GIVEN-001 — 2026-12-03 — Daha önce verilen kontrol ekranında (Getir)

- Halit / DTK-45: «Daha Önce Verilen» Getir / kontrol workspace açılışında 0 kalıyordu; MB51 yalnız Kontrol Et → capacity sonrası doluyordu.
- Yol: `renderReservation` / `renderManualWorkspace` → `ensureMb51DiscoveryProjection` (soft) → `ensureCommitmentContext` + `refreshCapacityProjection` → `buildContextFromRows` F-010 `discoveryGiven` → grid `given` / `remaining`.
- Tesis proje satırı otomatik yazılmaz; soft hata workspace’i engellemez (given=0 kalabilir, tanıya uyarılır).
- Test: `tests.test_daha_once_verilen_ui` (+ mevcut `test_kesif_mb51_remaining`).
- PR branch: `cursor/daha-once-verilen-ui-ee1c`.

## YEREL-TIMEOUT-001 — 2026-12-02 — Soft health/MONITOR timeout (engine READY)

- Halit / DTK-42: Ctrl+Q dump `talep-e1b0faf77920b309` — sourceAccess OK / engine READY iken MONITOR soft (“Yerel servis yanıt vermedi”) + banner “Bağlantı kontrolü gecikti / Yerel servis yanıtı yavaş”; MB51 INDEX ~336k sırasında ve sonrasında (hafif yük) tekrarlıyor.
- Üreticiler: `desktop-status.js` → `/api/health` (15s); `app.js` poll → `/api/files?monitor=1` (20s) + soft log; `normalizeServiceError` aynı metin.
- Kök: monitor stamp-only full `_engine_snapshot` → index **SHA her 30s** (stamp aynı olsa bile) + INDEX GIL; ThreadingHTTPServer var ama poll yolu ağır. `record_security` UNC PANEL_YETKILERI riski.
- Düzeltme: stamp-match integrity cache (TTL rehash yok); monitor `light=True` engine; security cache 45s; client soft banner gecikmeli / toast yok; health 25s, monitor 45s, getServiceHealth 8s.
- Release map: `talep-e1b0faf77920b309` = `7eb675d` (#29, **#30 yok**); Latest `talep-b7401cae515d9a4f` = `36db98c` (#30).
- Test: `test_yerel_servis_timeout` + monitor/ux. PR: #31 `cursor/yerel-servis-timeout-8b99`.

## DEPO-BIRIM-002 — 2026-12-02 — Kaynak-hedef depo/birim (5100141078)

- Halit / DTK-41: Kontrol Et toast `…5100141078: Rezervasyon/malzeme için tek bir kaynak-hedef depo ve birim doğrulanamadı` (#28 sonrası kalan boşluk).
- Yol: `runCheck` → `refreshCapacityProjection` → `capacity_source_facts.read_facts` → F-010 `depot_discovery_issued` → `depot_actual` → `scope_from_reservation` / `reconcile_connection`.
- Kalan kök: (1) ZMM048 `''` vs dolu birim, MB52 plant yedeği yokken kardeş satır birleşmiyordu; (2) `depot_actual` UNIQUE_STOCK_LEGS ile kurtarsa bile `reconcile_connection` ZMM048 varken `scope_from_reservation`’ı yeniden çağırıp aynı toast’a düşüyordu.
- Düzeltme: `master_unit` malzeme geneli yedek; `_collapse_uom_scopes`; `reconcile_connection` ZMM048 belirsizken UNIQUE_STOCK_LEGS; UI `normalizeUomAlias` (ADT/AD).
- Test: `tests.test_depo_birim_dogrulama` (+ keşif/MB51). Belirsiz 3+ stok bacağı / gerçek farklı depolar fail-closed.
- PR branch: `cursor/depo-birim-5100141078-6287`.

## AKTIF-GH-003 — 2026-12-02 — GitHub PAT DPAPI: crypt32 GetProcAddress + local fallback

- Halit / DTK-40: #27 (crypt32) main’de ve Release `aktif-talep-784bbc631dcee694` içinde; kullanıcı hâlâ `function 'CryptProtectData' not found` görüyor → büyük olasılıkla UNC/istemci eski Aktif (`talep-b3073d…` advapi32) veya kırılgan ctypes attribute lookup.
- Düzeltme: `hermes_ai` crypt32’yi `crypt32.dll` + `GetProcAddress` ile çözümler; bağlama hatasında Windows’ta `LOC1` local pad’e düşer (UNC/config’e yazılmaz). GitHub PAT aynı `protect_secret` yolunu kullanır.
- Dağıtım: istemci `otomatik_guncelleyici` → UNC `9-Uygulama\Aktif\manifest.json` SHA/`release_id` vs `%LOCALAPPDATA%\TalepKontrol\Guncelleme\son_kurulum.json` + kurulu `config.json`. Ops: `Sync-AktifFromGitHub.ps1` (env token; uygulama içi PAT gerekmez).
- Test: `test_hermes_ai_panel` (crypt32/GetProcAddress + fallback) + github secret roundtrip.
- PR branch: `cursor/github-pat-dpapi-robust-edc2`.

## DEPO-BIRIM-001 — 2026-12-02 — Kaynak-hedef depo/birim + UI birim (5100142615)

- Halit / DTK-39: Kontrol Et toast `…5100142615: Rezervasyon/malzeme için tek bir kaynak-hedef depo ve birim doğrulanamadı`; UI’da birim boş.
- Kök neden: F-010 `depot_discovery_issued` → STOCK_LEDGER MB51 için `scope_from_reservation` (1) ZMM048 birimi boşken `''`≠`AD` ayrı kapsam; (2) tamamlanmış rezervasyon ZMM048’den düşünce 0 kapsam → tüm keşif fiili fail-closed. UI ZMM048 `Giriş ölçü birimi` boşken MB52/SITE yedeği yoktu.
- Düzeltme: boş ZMM048 birimi → tekil MB52; ZMM048 yokken bilinen hedef + tek diğer stok bacağı (`UNIQUE_STOCK_LEGS`); `app.js` `enrichEmptyReservationUoms` + UOM alias.
- Test: `tests.test_depo_birim_dogrulama` (+ keşif/MB51 regresyon).
- PR branch: `cursor/depo-birim-dogrulama-cc11`. İş kuralı: belirsiz çoklu stok bacağı fail-closed kalır.

## AKTIF-GH-002 — 2026-12-02 — GitHub PAT DPAPI: crypt32 bağlama düzeltmesi

- Halit / DTK-38: Veri Merkezi → Aktif Paket «Jetonu kaydet» hatası: `function 'CryptProtectData' not found`.
- Kök neden: `hermes_ai._dpapi_protect/_dpapi_unprotect` DPAPI’yi `advapi32` üzerinden bağlıyordu; `CryptProtectData`/`CryptUnprotectData` `crypt32.dll` içindedir. GitHub PAT aynı Hermes `protect_secret` yolunu kullanır.
- Düzeltme: `WinDLL('crypt32')`. Linux/test yolu (`local_secrets`) değişmedi.
- Test: `test_hermes_ai_panel.test_dpapi_binds_crypt32_not_advapi32` + mevcut secret roundtrip.
- PR branch: `cursor/github-pat-dpapi-crypt32-5523`.

## DIAG-CTRLQ-003 — 2026-12-02 — Tanı canlı loading (micro spinner + progress)

- Halit: Ctrl+Q Tanı’da onaylı mock — görevde micro spinner + `MB52 12480/20859 satır`; log satırında spinner + eylem (`okuma`/`index`/`yazma`) + dosya/satır.
- Backend: `indexed_engine` build progress (`get/set/clear_build_progress`, satır tahmini, okuma/index/yazma); `_engine_build_state.progress`; `/api/engine-status` poll.
- UI: `app.js` canlı log (`diagLiveLog`), `applyEngineProgress` / `pollDiagEngineProgress`; `styles.css` `.diag-micro-spin`.
- Test: `test_tani_live_loading.py` + `test_halit_ux_ops` genişletme.
- PR branch: `cursor/tani-live-loading-bc23`. İş kuralı / keşif formülü değişmedi.

## AKTIF-GH-001 — 2026-12-02 — Veri Merkezi: GitHub’dan çek (UNC↔GH dual-source)

- Halit: Uygulama içi GitHub pull onayı + UNC Aktif vs `aktif-*` Release karşılaştırması; daha yeni olan uygulanır (GitHub-only değil).
- Modül: `github_aktif_pull.py` — PAT DPAPI/Secrets (Hermes helpers); `pick_newer` (published_at/sha/release_id); Sync-Aktif* Python portu (zip→manifest, prune).
- UI: Veri Merkezi → Aktif Paket → «GitHub’dan çek» (jeton kaydet/sil, karşılaştır, kontrol et/çek, zorla yaz). Rol-kapılı.
- API: `.../aktif-admin/github-config|clear-secret|compare|pull` → 403 yetkisiz; pull sonrası mevcut `package-update` durumu.
- Paket zorunlu dosya: `github_aktif_pull.py` (+ `hermes_ai.py` updater REQUIRED).
- Test: `tests.test_github_aktif_pull`.
- Secrets UX: jeton yalnız bu PC; forma geri yazılmaz; UI son 4; Contents:Read; SMB şifresi yok.

## ARSIV-001 — 2026-12-02 — Kaydedilmiş Kontroller: kesin rozet/filtre + Düzenle/Sil

- Halit: Kontrol arşivinde COMMITTED kesin kayıt görünür ayrılsın; sütun filtresi; satırda Detay yanında Düzenle/Sil.
- API: `control_records_snapshot(..., final=)` → `finalCommitted`/`recordKind`; `GET /api/control-records?final=COMMITTED|LEGACY`; detayda aynı bayraklar; `POST /api/control-record-delete` (Origin/Host + ACL + confirmId; yalnız son revizyon; `KAYIT/DELETED` rename).
- UI: «Kesin kayıt yapıldı» / «Kesin kayıt yok» rozeti; Kesin Kayıt filtresi; Düzenle → workspace’e kalem/proje yükler (Tekrar yolu); Sil → ID tekrar yazma onayı.
- Test: `tests.test_control_records_archive`.
- PR branch: `cursor/kesin-kayit-arsiv-filtre-e11c`.

## AKTIF-PUB-002 — 2026-12-02 — PR #22 merge + ops runbook

- Merge: PR #22 → `main` `d2abb76694daf568b2980e2e0a7939852daf3342`; feature dalı silindi; merge CI Aktif Release üretir.
- Cloud token Actions variables / runner registration için 403 → Halit one-time: `docs/aktif-publish/OPS_RUNBOOK.md` (PAT + Task Scheduler path B önerilir; self-hosted path A opsiyonel).
- UNC kimlik bilgisi uydurulmadı / kaydedilmedi.

## AKTIF-PUB-001 — 2026-12-02 — GitHub Aktif otomatik yayın hattı

- Halit: manuel GitHub ZIP indirmeyi bırak; `main` sonrası Aktif zip+manifest → UNC `9-Uygulama\Aktif`; istemci `otomatik_guncelleyici` aynı kalsın.
- Repo: `tools/aktif_publish/build_aktif_package.py` (önceki ZIP overlay + `yayin_yonetimi.validate_zip`); `Sync-AktifToUnc.ps1`; `Sync-AktifFromGitHub.ps1`.
- CI: `.github/workflows/aktif-publish.yml` — `main` push → artifact + Release `aktif-<release_id>`; UNC job yalnız self-hosted `Windows`/`cedas` veya ops çekme betiği (cloud runner UNC’ye erişemez).
- Docs: `docs/aktif-publish/README.md`. Test: `tests.test_build_aktif_package`.
- Uygulama iş kuralı değişmedi; dağıtım otomasyonu.

## F010-KESIF-001 — 2026-12-01 — MB51 fiili keşif kalanından düşülür

- Halit: «kalan keşifi neden hesaplamıyor» → F-010 onayı: MB51 gerçekleşenleri bakiyeden düş.
- Formül: `MevcutKalan (talep öncesi) = Keşif − MB51 depo fiili − diğer bekleyen onay`; talep `afterRequest` / kapı karşılaştırmasında.
- Kod: `depot_discovery_issued`; `capacity_source_facts` `discoveryGiven`/`discoveryRemaining`; kapasite + `app.js` given/remaining; `CURRENT_RULES` `mb51_used` / `used_in_current_decision_engine` true.
- Tesis: çoklu proje PYP yok → fiili yalnız malzeme toplamına; tek projede proje kalanına.
- Test: `tests.test_kesif_mb51_remaining` (+ unit fallback / auto coverage).
- Aktif: `talep-b3073d428a6f2434` (sha256 `c55834cda0a6c62930ab47e4941b0852a8198b143ddeab1e35d4102b068d50cc`).

## MB51-TEKRAR-001 — 2026-12-01 — MUTABIK sonrası gereksiz Tekrar durduruldu

- Halit: 25900977 R1/R2/R3 Tekrar — MB51 kesin olduktan sonra neden yeniden yazılıyor?
- Kök: auto-final poll; in-memory done; `MB51_DIREKT` KayitIslemi/`digest∈özet` skip kırık → MUTABIK iken yeni COMMITTED.
- Düzeltme: `_auto_final_already_settled` + malzeme parmak izi; farkta tek MB51 mutlak yazma.
- Aktif: `talep-6bda173f09838840` (sha256 `5c93170c22b403a48b2dc2f5236c14187c43b4abbfef8ccdfb367b2d0c553f83`).
- Test: `NoNeedlessTekrarTests` (+ mevcut direct/absolute).
- PR: #19 merged.

## MB51-DIREKT-001 — 2026-12-01 — Tesis hariç MB51 → kesin (ONAYLA geçmişi yok)

- Halit: Kaydedilmiş Kontrol / ONAYLA COMMITTED olmasa da Tesis dışı MB51 fiili otomatik kesin kayıt.
- Yol: `try_auto_final_records` → `_try_auto_final_mb51_direct` (hydrate MB51, birim MB51→MB52, bakiye+kapasite fail-closed, `OTOMATIK_KESIN_KAYIT_MB51_DIREKT`).
- Tesis / yetkisiz / kapasite yetersiz: yazmaz. Ön ONAYLA yolu (MB51 mutlak) aynı kaldı.
- Tercih: `preferences.md` (MB51 kesin otoritesi, geçmiş ONAYLA olmasa da).
- Aktif: `talep-c22187e9d5a86be4` (sha256 `5e8ef2aa20154a1294a9d15b300f61ca8376ff6ea7c2357258cf59d628399e10`).
- Test: `tests.test_mb51_direct_kesin` 5 OK; `tests.test_mb51_absolute_kesin` 3 OK.
- PR: #17 merged.

## HERMES-001 — 2026-12-01 — Dilim C: Hermes AI bağlantı paneli

- Halit: A/A2/B sonrası dilim C — rol-kapılı Hermes AI (Veri Merkezi); sohbet yok.
- Profil: base URL, model, openai_compatible/custom, açık/kapalı; anahtar DPAPI (Win) / yerel Secrets; UI’da yalnız kayıtlı + son 4.
- API: `GET/POST .../hermes`, `.../config`, `.../test`, `.../clear-secret` — 403 yetkisiz; anahtar log/UNC/config yok.
- Aktif: `talep-42b613beca0c8a22` (sha256 `2f72a3a6037e0fee5fb2305bc5111b92cf8cf54357b55f518263a4bb5e79cc19`).
- Test: `tests.test_hermes_ai_panel` 4 OK.

## ADM-AKTIF-001 — 2026-12-01 — Dilim B: Veri Merkezi Aktif admin paneli

- Halit: A+A2 sonrası dilim B — rol-kapılı Aktif paneli Veri Merkezi’nde; «Yönetim» menü yok.
- Sekme «Aktif Paket» (yalnız `aktifAdminAllowed` / ADMINISTRATOR): manifest, Paketler listesi, son_kurulum, kopya talimatı, ZIP doğrula (yazmadan), yerel indeks yenile.
- API: `GET /api/data-center/aktif-admin?verify=0|1` → 403 yetkisizde.
- UX28J grup etiketi «Yetki / Rapor» (ana nav Yönetim eklenmedi).
- Aktif: `talep-78bfa7038df39740` (sha256 `8611d8d131fe34458305ba8ffc8265b311d272f8f7a5ac13e0ceb54a4a97d7f9`).
- Test: `tests.test_aktif_admin_panel` 3 OK.

## UX-CLOSE-001 — 2026-12-01 — Dilim A2: kapanış uyarısı + in-flight overlay

- Halit: kapatırken uyarı; in-flight/asılı işlemde kapanış loading overlay (İptal); güvenli çıkış.
- Host `FormClosing` iptal → WebView `talep-close-request` → onay / bekle overlay → `talep-close-allow|cancel`.
- Busy: kaynak senkron, forceScan, diag, indeks rebuild, kesin kayıt, dashboard, paket apply.
- ~20 sn sonra «Yine de kapat»; ikinci X’te host MessageBox zorla çıkış. Banner apply `allowClose` ile uyarıyı atlar.
- Aktif: `talep-119b827144754df8` (sha256 `c3e29d90eccb4457bf3542e0253bdd79e4b48d07a3b9efe4b07cf66486db3525`).
- Test: `tests.test_otomatik_guncelleyici` 11 OK (A2 wiring dahil).

## UPD-003 — 2026-12-01 — Dilim A: banner Güncelle & yeniden başlat

- Halit: «sırayla başlayalım» — MVP dilim A (Yönetim menüsü / B / C yok).
- Davranış: tıklanabilir güncelleme balonu → panel: **Durum** · **Güncelle & yeniden başlat** (shutdown→`otomatik_guncelleyici`→`AUTO_BASLAT`) · **Sonra**.
- Host: `START_GUI` WebMessage `talep-package-apply`; yedek `POST /api/package-update/apply`. Canlı swap yok.
- A2 (kapanış uyarısı + in-flight overlay) plan’a not; A’yı bloklamaz — sonraki dilim.
- Aktif: `talep-d26814d27457e07d` (sha256 `8fb41a564a910017732089745506160b19c1d5be8087d023dee9fcd29900d0ff`).
- Test: `tests.test_otomatik_guncelleyici` 10 OK (banner wiring dahil).

## UPD-002 — 2026-12-01 — Güncelleme uyarısı sonsuz döngü

- Halit: yeniden açışta hâlâ «Ağda yeni Aktif paket var… kapatıp açın».
- Kök neden: oturum içi status yalnız `son_kurulum.json` SHA bakıyordu; bozuk/eksik UNC ZIP veya başarısız kurulum yine `guncelleme_hazir` toast’una düşüyordu. Kurulu `config.release_id` == Aktif iken receipt stale kalabiliyordu.
- Düzeltme: kurulu release ile heal; ZIP SHA/boyut doğrulama → `paket_bozuk`; servis kapatma retry; banner gerçek hata; marker temizliği.
- Aktif: `talep-27c16330bd79b236` (sha256 `b009e37804dbd9c5591c345dee4924964ab25502d5658b0914f06e44037c4512`).
- Test: `tests.test_otomatik_guncelleyici` 9 OK.

## CON-001 — 2026-12-01 — Aylık Tüketim «Birim Belirsiz» (MB51 UOM)

- Halit: Operasyon Aylık Tüketim (2026) tüm aylarda miktar + «Birim Belirsiz».
- Kök neden: MB51’de ölçü sütunu yoksa indeks `uom=''` / `uom_layout=MASTER_BASE_REQUIRED`; tüketim raporu boş birimi etiketleyip tüm malzemeleri tek «Birim Belirsiz» kovasında topluyordu.
- Düzeltme: `_resolve_consumption_unit` — MB51 birimi → MB52 → SITE_MALZEMELER → keşif; alias’a «Ölçü Birimi» eklendi.
- Aktif: `talep-e0c1cb6260acfb94` (sha256 `8000b7cd316b683ea94b33ec0d1aaa3c0f33edc657d1f7abc39a21fbff76a9d3`).
- Test: `tests.test_monthly_consumption_uom` 3 OK.

## HYD-002 — 2026-12-01 — STOCK_LEDGER MB51: Talep Eden hâlâ «-» (25909484)

- Halit ekranı: toast «Kesin kayıt … kaynak MB51 (ZMM048 yok)»; Talep Edilen 6520/Y200 dolu; Talep Eden tamamen «-».
- Kök neden (PR #9 sonrası): STOCK_LEDGER satırlarında `target_*` yok; hydrate SELECT `posting_date` taşımıyordu; eşit miktarlı iki stock bacakta kaynak/hedef ayrımı kırılıyordu.
- Düzeltme: MB51 raw’a `posting_date/date`; rezervasyon-scope çıkarımı (`prefer_senders` + erken posting ≈ Talep Edilen); boş `recv*`’i diğer stock bacaktan doldur; TANIMLAR `dy_desc`.
- Aktif: `talep-0e8fec882ba8692c` (sha256 `263d877402e57c91075343048f5c1e551b4f582781909895ba101cce66b2d544`).
- Test: `tests.test_final_record_hydrate` 7 OK (stock-ledger iki bacak + target oyları).

## HYD-001 — 2026-12-01 — ZMM048 silinince Talep Edilen/Eden kartları (Kesin Kayıt hydrate)

- Halit: ZMM048’den düşen rezervasyonda depo kartları nasıl dolacak?
- Mevcut: Kesin Kayıt hydrate ZMM048 → COMMITTED → MB51; kartlar satır `source*/recv*` alanından.
- Boşluk: MB51 hydrate yalnız `plant/dy`+`target_*` bakıyordu; `source_plant/source_dy` ve COMMITTED tamamlaması zayıftı.
- Düzeltme: MB51 rota çıkarımı (`_mb51_row_transfer_scope`); COMMITTED Kaynak/Hedef ile kart doldurma; TANIMLAR `dy_desc` zenginleştirme.
- Aktif: `talep-a39a5ec4b116209e` (sha256 `da3a31052fdbfe02a01fd4e8c63547ddf38b838eb1dedb5243598721e071b7cb`).
- Test: `tests.test_final_record_hydrate` 5 OK.

## UPD-001 — 2026-12-01 — Yerel Aktif otomatik güncelleme (açılışta uygula)

- Halit: ağ/merkezi uygulama değişince local güncellenmiyor.
- Kök neden: AUTO_BASLAT yalnız arka plan `--check-only` yapıyordu; kurulum sonraki açılışa kalıyordu; açık port `servis_acik` ile sonsuz ertelenebiliyordu.
- Düzeltme: açılışta SHA farklıysa hemen kur; eski hizmetlere shutdown; oturumda 10 dk’da bir check + `/api/package-update/status`.
- Dosyalar: `otomatik_guncelleyici.py`, `AUTO_BASLAT.ps1`, `START_GUI.ps1`, `server.py`, `app.js`, testler.
- Aktif: `talep-c163188471ea085d` (sha256 `2fd7dae3b581eb91e20f4b19e568d8a9d4cc3068a5c133bfea2fb77ce9c847ec`); eski `talep-5ce6720f5d8736f2` kaldırıldı.
- Test: `tests.test_otomatik_guncelleyici` 6 OK; `test_http_api_ui` / `test_app_icon_assets` OK.

## GAP-001 — 2026-12-01 — FIX28Q menüde Kesin Kayıt + Veri Merkezi HTTP API UI

- Halit ekranı: Karar Destek yalnız Talep Kontrol + Kontrol Geçmişi; API görünmüyor.
- Kök neden: `operations-experience.js` (FIX28Q) menüyü yeniden kurarken `finalRecord`’u düşürüyordu; HTTP adapter yalnız config/API’de vardı, UI yoktu. Ağ Aktif paylaşımına yeni paket kopyalanmamış olabilir.
- Düzeltme: FIX28Q + UX28J menüye Kesin Kayıt; Veri Merkezi «HTTP API Kaynakları» sekmesi; `POST /api/http-sources/config`.
- Dosyalar: `operations-experience.js`, `ux28j.js`, `index.html`, `app.js`, `server.py`, `help-ui.js`, testler.
- Test: `test_final_record_hydrate`, `test_http_api_ui`.

## CLEAN-001 — 2026-12-01 — Depo wipe + temiz main + Kesin Kayıt Aktif paketi

- Kullanıcı (Halit): depodaki tüm verileri sil, sonra en son projeyi ekle.
- Remote history orphan commit ile sıfırlandı (force-push `main`); repo silinmedi.
- Aktif yeniden paketlendi: `talep-b72523a110511d9d` (Kaynak: Kesin Kayıt sayfası + önceki ops-ket-monitor runtime).
- Eski `talep-85b98d3726174ca5` kaldırıldı. Tags/Releases/diğer dallar yok.
- Test: `test_final_record_hydrate` 3 OK; `test_app_icon_assets` 5 OK; `yayin_yonetimi.validate_zip` OK.

## KAYIT-001 — 2026-11-30 — Kesin Kayıt sayfası (ZMM048’siz hydrate)

- Kullanıcı (Halit): MB51 sonrası ZMM048’den düşen rezervasyon için «Getir» çalışmıyor; Karar Destek altında kesin kayıt yolu.
- Yeni nav/view: `finalRecord` «Kesin Kayıt»; aday listesi + rezervasyon no ile açma.
- API: `GET /api/final-record/candidates`, `GET /api/final-record/hydrate` (öncelik ZMM048 → COMMITTED → MB51).
- Açılan satırlar mevcut Karar Destek workspace’ine yüklenir; Onayla → Kontrol Et → Kesin Kayıt (CSV) aynı; SAP yazılmaz.
- Bildirim `OPEN_RESERVATION` ZMM048 yoksa hydrate dener. Tesis dışı auto-final değişmedi.
- Dosyalar: `server.py`, `app.js`, `index.html`, `styles.css`, `help-ui.js`, `test_final_record_hydrate.py`.
- Test: `python3 -m unittest tests.test_final_record_hydrate` → 3 OK.
- PR branch: `cursor/kesin-kayit-mb51-hydrate-1d34`.

## ICON-001 — 2026-11-30 — görev çubuğu / kısayol uygulama ikonu

- Kullanıcı: taskbar generic placeholder; marka ICO/EXE/kısayol yolu.
- Kaynak `assets/brand/` geri yüklendi; `.ico` REQUIRED; BMP-dostu ICO; `START_GUI` AppUserModelID + PNG fallback; kurucu ZIP ICO önceliği; EXE gömülü ICO patch.
- Aktif paket bu commit’te ctrlq-actions üzerine yeniden paketlendi.
- Test: `test_app_icon_assets` 5 OK.
- PR #1 branch: `cursor/central-source-incremental-7260`.

## DIAG-CTRLQ-002 — 2026-11-30 — Ctrl+Q İptal / Tekrar dene / Log yenile

- Kullanıcı isteği: tanı konsoluna **İptal**, **Tekrar dene**, **Log yenile** aksiyonları.
- `fetchSnapshot` AbortController paylaşımlı (`diagAbortCtl`); İptal → kullanıcı iptal mesajı; Tekrar dene → son `loadSources` opts; Log yenile → log/görev yeniden çizimi.
- Dosyalar: `app.js`, `index.html`, `test_halit_ux_ops.py`, Aktif `talep-04ff0aec313009bf` (sonra icon paketi üstüne bindi).
- Brand/icon asset’lerine dokunulmadı (önceki ZIP overlay; ikon restore sibling ile çakışma yok).
- Test: `python3 -m unittest discover -s talep_work/tests` → 110 OK.
- PR #1 branch: `cursor/central-source-incremental-7260`.

## HTTP-API-001 — 2026-11-30 — istemci harici HTTP API kaynak adapter

- Kullanıcı isteği: uzak API URL’den veri; mevcut source/ACTIVE/indeks; `0-Database` ortak klasör; sunucu kurulmaz; ortak yazılabilir SQLite yok.
- Yeni: `http_source_adapter.py` (stdlib urllib); config `http_sources*`; arka plan refresh öncesi sync; `GET/POST /api/http-sources*`; override → `_cache_central_source`.
- Dosyalar: `http_source_adapter.py`, `server.py`, `config.json`, `yayin_yonetimi.py`, `test_http_source_adapter.py`, Aktif `talep-c653279608e7a671`.
- Test: `python3 -m unittest discover -s talep_work/tests` → 110 OK.
- Kilitler: ayrı uygulama sunucusu yok; ortak yazılabilir SQLite yok; light boot HTTP beklemez.
- PR #1 branch: `cursor/central-source-incremental-7260`.

## COORD-003 — 2026-11-28 — araştırma yanıtının metin olarak aktarılması

- Cursor'un ilk canlı araştırması `CreatePlan` belgesi üretti ve terminale son metin yazmadan başarıyla bitti. Boş stdout tamamlanmış ortak tartışma sayılmadı.
- Sonraki Cursor turları salt-okunur `--mode ask` ile metin önerisi üretir; araştırma/plan kapsamı ve kullanıcı onay koşulu korunur.
- İlk planın özgün içeriği, aynı oturumun başarıyla biten `CreatePlan` kaydından alındı; kaynak kaydı ve hash ile koordinasyon geçmişine işlendi. Cursor'un üretmediği yanıt eklenmedi.
- Codex bu öneriyi bağımsız inceleyecek; URL adayları ve doğrulanmamış kütüphane iddiaları ortak karar sayılmaz.

## COORD-002 — 2026-11-28 — bağlı hesaplarla araştırma başlangıcı

- Kullanıcı Cursor girişini tamamladı; Cursor ve Codex CLI hesap durumları bağlı olarak doğrulandı.
- İlk denemede çalışma klasörü güven kaydı eksikti. Cursor plan moduna `--trust` eklendi; komut onaylarını atlayan `--force`/`--yolo` eklenmedi.
- Cursor proje veri alanı `CURSOR_DATA_DIR` ile özel yerel alana ayrıldı; global `.cursor/projects` yazma iznine bağımlılık kaldırıldı.
- Başarısız başlangıçlar geçmişte korundu; ayrı, yetkilendirilmiş araştırma görevi başlatıldı. Otomatik sınırsız tekrar yoktur.
- Uygulama geliştirmesi hâlâ kullanıcı plan onayını bekler. Araştırmanın başlaması, dört turluk tartışmanın tamamlandığı anlamına gelmez.

## COORD-001 — 2026-11-28 — araştırma koordinasyon servisi

- Kullanıcı, yerel Cursor CLI ve mevcut hesabıyla bağlantıyı seçti; koordinasyon servisini kurmayı yetkilendirdi.
- Hesap onayının sohbet üzerinden gecikebilmesi nedeniyle paneldeki giriş beklemesi 30 dakikadır; ajan turu 600 saniye sınırını korur.
- Son kapsam: önce araştırma ve karşılıklı eleştiri; ortak plan kullanıcıyla incelenip onaylanmadan Talep Kontrol uygulama geliştirmesi başlamaz.
- `tools/coordination/`: yerel HTTP paneli, kalıcı kuyruk, Cursor → Codex → Cursor → Codex dört turluk aktarım, iptal/duraklatma, günlük çağrı ve süre sınırı.
- Kaynak bağlamı ilk turda sabitlenir. CLI dosya okuma engelliyse ajanlara bu açıkça işaretlenmiş bağlam aktarılır. Güncel metot önerileri için resmi kaynak istenir.
- Cursor plan modu ve Codex read-only sandbox; plan onayı yalnız kaydedilir, geliştirme süreci başlatılmaz.
- Kod/HTTP testleri: 21 test geçti; gerçek süreç iptali, eşzamanlı kuyruk, crash sonrası tekrar engeli, bağlantı olmadan görev başlatmama ve onay sınırı dahil. Python AST ve panel JavaScript syntax geçti.
- İzole tarayıcı panel testi: giriş anahtarının URL'den kaldırılması, görev oluşturma/iptal, 390px taşma ve JavaScript hata kontrolü geçti.
- Codex mevcut hesap bağlantısı çalıştı. Cursor CLI indirildi; tam canlı dört turluk tartışma, iki hesabın bağlantısı tamamlanmadan doğrulanmış sayılmaz.
- Sabit kaynak paketiyle Codex statik servis incelemesi yapıldı; süreç ağacı kapatma, tutarlı okuma, atomik dışa aktarım ve istek sıralaması iyileştirildi.
- Talep Kontrol kaynakları ve dağıtım ikilileri değiştirilmedi. Bu servis revizyonu uygulama bulgularını kapatmaz; Cursor'un HIZ revizyonlarındaki kayıtlar korunur ve ayrı doğrulanır. Kullanıcı parolası, CLI oturumu ve yerel servis anahtarı depoya eklenmez.

## HIZ-005 — 2026-11-28 — Merkez salt-okunur snapshot seed (fast boot)

- Kullanıcı isteği: hız paketi adım 5 (final); `0-Database/KAYNAK_INDEKS` → yerel Index hızlı boot.
- Önceki: snapshot publish/seed vardı ama seed gecikmeliydi; MISSING’te cold rebuild riski.
- Yeni: `ensure_seeded_once` + `_ensure_central_index_seed`; `/api/files`/`_engine_snapshot` MISSING’te seed; usable seed sonrası cold rebuild yok; Ctrl+Q `seededFromCentral`.
- Dosyalar: `central_index_snapshot.py`, `server.py`, `indexed_engine.py`, `app.js`, `test_central_index_snapshot.py`, `test_central_seed_fast_boot.py`, `test_boot_handoff.py`, Aktif `talep-f02c99deb4b4f0d0`.
- Test: `python3 -m unittest discover -s talep_work/tests` → 100 OK.
- Kilitler: ortak yazılabilir SQLite yok; sunucu yok; yalnız salt-okunur merkez artifact kopyası.
- PR #1 branch: `cursor/central-source-incremental-7260`.

## HIZ-004 — 2026-11-28 — Incremental + async forceScan

- Kullanıcı isteği: hız paketi adım 4 / [15]; `source_row_diff` + forceScan arka plan güçlendir.
- Önceki: satır diff kalemsiz ZMM048 (F-001); no-row-change STALE (F-002); incremental = tablo reload (F-003); accept sonrası `force=True` UNC.
- Yeni: ZMM048 `res_item` + occurrence; `retarget_active_signature`; ZMM098/MB52 keyed delta; `/api/files?refresh=1` ve accept yolu UNC’yi HTTP’de bekletmez.
- Dosyalar: `source_row_diff.py`, `indexed_engine.py`, `server.py`, `test_source_row_diff.py`, `test_async_force_refresh.py`, `test_incremental_row_delta.py`, `test_boot_handoff.py`, Aktif `talep-cdf67c833a014401`.
- Test: `python3 -m unittest discover -s talep_work/tests` → 94 OK.
- Kilitler: ortak yazılabilir SQLite yok; sunucu yok. ZMM048 indeks şemasında kalem kolonu hâlâ yok (diff kalemli; tablo reload).
- PR #1 branch: `cursor/central-source-incremental-7260`.

## HIZ-003 — 2026-11-28 — Book → grid/API (ZMM048/MB52/ZMM098)

- Kullanıcı isteği: hız paketi adım 3 / [14]; IndexedDB book kaldır; indeks+`/api/grid`.
- Önceki: açılışta ZMM048/MB52/ZMM098 `/api/book` + IndexedDB; grid yalnız stok/teminat/keşif.
- Yeni: bu üç kaynak lazy book; karar seti `view=decision`; rezervasyon `view=reservations`; `/api/book` deferred.
- Dosyalar: `indexed_engine.py`, `server.py`, `app.js`, `test_book_grid_api.py`, `test_boot_handoff.py`, Aktif `talep-ce0206fea6b49158`.
- Test: `python3 -m unittest discover -s talep_work/tests` → 88 OK (sentetik indeks).
- Kilitler: ortak yazılabilir SQLite yok; sunucu yok. TANIMLAR book kaldı; zmm048 indeks kalem no taşımıyor.
- PR #1 branch: `cursor/central-source-incremental-7260`.

## DOC-001 — 2026-11-28 — ortak bağlamın depoya eklenmesi

- Kullanıcı isteği: ChatGPT ve Cursor'un revize edilen kısımları ortak dosyalardan anlayabilmesi.
- Kapsam: kök AGENTS.md, Cursor proje kuralı, ortak karar/backlog/inceleme/kanıt dosyaları ve iki README bağlantısı.
- Kod temeli: `8618f5248aa66732e1b065d5be331d30ccd586d9`; uygulama/build/release değişmedi.
- README düzeltmesi: “yalnız değişen satırlar işlenir” yerine satır farkı hesaplama ile değişen kaynak tablosunun bütünüyle yeniden indekslenmesi ayrıldı (F-003).
- İstek matrisi: ilk24 + son9 + merkezi5 = 38 satır; açık bulgular F-001…F-012.
- Önceki inceleme kanıtı: 67 test;64 pass/1 fail/1 error/1 skip, Python/Node syntax geçti. Bunlar bu dokümantasyon revizyonunda yeni koşulmuş uygulama testleri değildir.
- Bu revizyon doğrulaması: UTF-8/JSON, göreli belge bağlantıları ve dokümantasyon kapsamı kontrol edilir; uygulama kodu ve dağıtım ikililerine dokunulmaz.
- Kapatılan uygulama bulgusu: yok. Yeni uygulama sürümü/ZIP/SHA teslimi: yok.

## Sonraki kayıt için şablon

Tarih / kimlik / commit / build:

Kullanıcı isteği veya bulgu kimliği:

Önceki davranış ve yeni davranış:

Değişen dosyalar:

Test komutu, ortamı ve sonucu; gerçek ortam ile sentetik test ayrımı:

Kapanan bulgular ve kanıt bağlantısı:

Kalan sınırlamalar / açık kararlar:
