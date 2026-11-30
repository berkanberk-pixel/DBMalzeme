# Cursor ↔ Codex — özgün dört turluk tartışma

Araştırma 28 Kasım 2026 tarihinde tamamlandı. Bu kayıt bir öneri arşividir; kullanıcı uygulama onayı değildir.

Aşağıdaki yanıtlar üretildikleri haliyle aktarılmıştır. Son turdaki “depoya yazılmadı” ifadesi o turun üretim anını anlatır; koordinatör daha sonra bu kayıt kopyasını depoya eklemiştir.

## Tur 1 — CURSOR

Cursor tur 1 önerisi — özgün CreatePlan belgesi; metin aktarımı bu belgeden kurtarıldı.

# Talep Kontrol — ortak değerlendirme (Cursor, tur 1)

**Kapsam:** Salt-okunur araştırma. Kod/ayar/belge değiştirilmedi. Kaynak bağlamı HEAD `80456ab…` (2026-11-28); backlog temel `8618f524…` + HIZ-004/005. Ağ üzerinden resmi doküman çekimi bu turda reddedildi — kütüphane sürüm iddiaları **doğrulanmadı** diye işaretlendi; URL’ler birincil kaynak adayıdır.

**Bağlayıcı sınırlar:** [USER_DECISIONS.md](docs/coordination/USER_DECISIONS.md) 24+9; WebView2 ≠ WPF; F-010 keşif formülü açık iş kararı; stok devir/ortalama/kalma günü kapsam dışı; grafik tasarımı kesinleşmez.

---

## Mevcut durum (kanıt)

| Bulgu | Durum | Kanıt |
|---|---|---|
| F-001 | Diff **kodda düzelmiş**; indeks/UI sınırı açık | `source_row_diff.BUSINESS_KEYS['ZMM048']` + `res_item` + occurrence; test `test_zmm048_kalem_keeps_duplicate_items`. `indexed_engine` `CREATE TABLE zmm048` kalem kolonu yok |
| F-002 | **Kodda düzelmiş** | `server._source_update_choice_locked` → `retarget_active_signature`; test `test_retarget_keeps_ready_after_no_row_change` |
| F-003 | **Kısmi** | `DELTA_SOURCES={MB52,ZMM098}`; ZMM048/MB51/KESIF/TANIMLAR tablo reload |
| F-004 | **Açık** | `central_security.role_allowed` her zaman `False`; POST `/api/user-responsibilities` → 403 `AD_ADMIN_REQUIRED` |
| F-008 / Son-2 | **Açık** | `keep`/DEFERRED + silent accept var; açık işte build sabitleme + iş sonu geçiş protokolü yok |
| F-005 | Hedefle farklı | WinForms+WebView2; WPF yok |
| F-006/007/009 | Açık/kısmi | İl zinciri yok; `workOpsProjectLabel` depSelected kullanmıyor; CLEARED HISTORY’de yok |
| F-010 | Açık karar | CURRENT_RULES: Keşif−(MB51+taahhüt) vs FIX13 verilen/kalan; **onaylanmaz** |

---

## (1) F-001 / F-002 / F-004 — seçenek karşılaştırması

### F-001 kalem kimliği (diff sonrası kalan iş)

1. **Önerilen:** İndeks şemasına `res_item` (+ occurrence) ekle; `_insert_z048` ve karar/mutabakat anahtarını aynı kimlikle hizala; diff zaten kalemli kalsın.
   - Uyum: İlk-14 + F-001 kabul. Bakım: orta (şema sürümü). Lisans: yok. Performans: nötr. Geçiş: INDEX_SCHEMA_VERSION + rebuild.
2. Diff’te kalem, UI’da rezervasyon+malzeme toplama (mevcut risk): düşük maliyet, kalem kaybı riski sürer — **red**.
3. ZMM048’i de keyed delta’ya almak: F-003 ile birleşir; şema olmadan erken — **sonra**.

### F-002

Retarget yolu yeterli; ek seçenek gerekmez. Kalan risk: retarget exception yutulursa STALE — kabul testinde assert + audit.

### F-004 sorumluluk yazımı

1. **Önerilen (mevcut yorumla uyumlu):** IT yönetimli **güvenilir koordinatör** (merkezi politika + Windows token kimliği); istemci `role_allowed` bypass edilmez. Yazım yalnız koordinatör onayı veya sunucu tarafı doğrulanmış AD üyeliği ile.
   - Uyum: İlk-17. Bakım: yüksek (IT). Lisans: Windows yerleşik. Performans: düşük etki. Geçiş: Panel/ACL politikası.
2. Yerel SID `CheckTokenMembership` ile `role_allowed` açmak: kodda zaten “istemci güvensiz” gerekçesiyle reddedilmiş; tek başına yetersiz.
3. Soft-coded admin hesabı genişletmek: kırılgan, bypass riski — yalnız geçici teşhis, üretim yolu değil.

**Resmi metot adayları (doğrulanmadı — ağ yok):** Windows `CheckTokenMembership` / erişim belirteci ([learn.microsoft.com](https://learn.microsoft.com/windows/win32/api/securitybaseapi/nf-securitybaseapi-checktokenmembership)); grup SID politikası IT tarafında.

---

## (2) 0-Database merkezi kaynak + satır deltası + Son-2

### Satır deltası

1. **Önerilen:** Mevcut yolu genişlet — ZMM098/MB52 keyed delta doğrulanmış kalsın; ZMM048 şema+kalem sonrası delta adayı; MB51 için anahtarlı ekle + tarih/belge koruma (zaten retained geçmiş); KESIF/TANIMLAR şimdilik tablo reload.
2. Her kaynakta tam reload: basit, yavaş; F-003 hedefini erteleyer — geçici kabul.
3. Parquet/Arrow satır filtresi ile yeniden yazım: mevcut parquet yan ürününü büyütür; ek bağımlılık/ bakım. **PyArrow/Parquet** resmi aday: [arrow.apache.org/docs/python/parquet.html](https://arrow.apache.org/docs/python/parquet.html) — sürüm/uyumluluk **doğrulanmadı**.

Merkezi model korunur: `KAYNAK_VERILERI` + salt-okunur `KAYNAK_INDEKS` + yerel indeks; ortak yazılabilir SQLite yok (`CURRENT_RULES`).

### Son-2 / F-008 iş oturumu

1. **Önerilen:** Üç durum — `ACTIVE_PINNED` (açık iş), `CANDIDATE_READY` (arka plan hazır), `APPLY_AT_END` (fark uyarısı + kullanıcı onayı). Ertele = pin sürer; snooze süresi **kullanıcı kararı** (şimdilik sabit yok).
2. Silent auto-accept’i açık işte de çalıştır: Son-2 ihlali — **red**.
3. Yalnız UI “sonra hatırlat”: motor pin yoksa yarış riski — yetersiz.

---

## (3) Bağımsız web + yerel WPF — ortak iş kuralları

Mevcut: tek Python `server.py` + HTML `app.js` içinde WinForms/WebView2.

| Seçenek | Uyum | Bakım | Lisans | Performans | Geçiş |
|---|---|---|---|---|---|
| **A — Önerilen:** Ortak Python API + sürümlü `CURRENT_RULES`; web=mevcut HTML (Son-8); masaüstü=native WPF HTTP istemci | Son-6/8/9 | Orta | MIT/.NET | İyi (motor aynı) | Aşamalı; WebView2 geçici |
| B — İş motorunu C#’a taşı | Erken risk | Yüksek | .NET | Belirsiz | Büyük yeniden yazım |
| C — WPF içinde WebView2 sürdürme | Hedefe aykırı | Düşük kısa vadede | — | — | F-005 kapanmaz |

**WPF yığını adayları (doğrulanmadı):** .NET 8 WPF ([learn.microsoft.com WPF overview](https://learn.microsoft.com/dotnet/desktop/wpf/overview/?view=netdesktop-8.0)); `CommunityToolkit.Mvvm` ([learn.microsoft.com CommunityToolkit MVVM](https://learn.microsoft.com/dotnet/communitytoolkit/mvvm/)). WinUI 3 alternatif; mevcut kurucu net48 WinForms — WPF .NET 8 geçişi ekstra kurulum maliyeti.

Gereksiz bağımlılık eklenmez: ilk WPF iskeleti Toolkit.Mvvm + HttpClient yeterli; UI framework çoğaltılmaz.

```mermaid
flowchart LR
  subgraph clients [Istemciler]
    WebHTML[Web_HTML_mevcut]
    WpfUI[WPF_yerel]
  end
  Api[Python_API_server]
  Rules[CURRENT_RULES]
  Central[Central_0_Database]
  LocalIdx[Yerel_indeks]
  WebHTML --> Api
  WpfUI --> Api
  Api --> Rules
  Api --> Central
  Api --> LocalIdx
```

---

## (4) İl zinciri, bildirim, kimlik, TESİS/mutabakat yerleşimi

| Alan | Yer | Faz |
|---|---|---|
| İl→ÜY→depo (Son-7, F-006) | Sunucu meta + filtre API; her iki UI aynı sorgu; sorumluluk illeri varsayılan | Veri doğruluğu sonrası / UI öncesi |
| Bildirim + HISTORY (İlk-11, Son-1, F-009) | Kalıcılık/AUDIT sunucu; CLEARED geçmişte; temizleme ≠ silme | Aynı faz |
| Kimlik (İlk-16/17/18) | Windows token → `user_context` + AUDIT; F-004 yazım yolu ayrı | F-004 ile |
| TESİS ekle + MB51 mutabakat (İlk-10/14) | Mevcut API/`mb51_reconciliation`; kalem kimliği F-001 şema ile | Veri fazı + UI taşıma |
| F-007 proje etiketi | `workOpsProjectLabel` depSelected | Küçük düzeltme, UI fazı öncesi |

---

## Önerilen yol (verim sırası)

1. **Veri doğruluğu (P1):** F-004 güvenilir yazım modeli tasarla/uygula (onay sonrası); F-001 indeks `res_item`; F-002 regresyon kilidi; F-008 pin+candidate+apply-at-end; F-003’ü ölçülebilir genişlet (ZMM048 şema sonrası).
2. **API/kurallar dondurma:** OpenAPI benzeri sözleşme + `CURRENT_RULES` sürüm; F-010’u **kullanıcı iş kararına** bırak (A/B fark raporu hazırla, seçme).
3. **UI geçişi:** Web mevcut formatta kalır; WPF ekranları yeniden yazılır (WebView2 geçici). İl zinciri, bildirim, kullanıcı kartı, TESİS/mutabakat native WPF’te API’ye bağlanır.
4. **Kabul / UAT:** Sentetik → temiz ZIP → UNC/AD/çoklu PC (F-012).

**Maliyet (kaba):** Veri fazı en yüksek iş kuralı riskini düşürür; WPF yeniden yazım en büyük takvim kalemi; motoru C#’a taşımak gereksiz maliyet.

---

## Ortak görüşler (tek ajan turu; Codex yanıtı henüz yok)

- Önce kalem/indeks/yetki/iş-pin; sonra WPF.
- Ortak çekirdek = Python API + CURRENT_RULES; iki bağımsız istemci.
- F-010 ve kritik temizleme politikası / snooze süresi kullanıcıya bırakılır.
- WebView2 tamamlanma kanıtı değildir.

## Süren / beklenen anlaşmazlık noktaları

- F-004’te “yerel SID yeter” vs “zorunlu IT koordinatör” — kod yorumu ikincisini savunuyor; güvenlik bypass yok.
- ZMM048 delta zamanlaması (şimdi reload vs şema sonrası delta).
- WPF .NET 8 vs net48 hizası (kurucu).
- Codex turu gelince bu maddeler güncellenmeli.

## Kullanıcı kararları (geliştirme öncesi)

1. F-010 formül seçimi (veya bilinçli “dal formülü kalsın” onayı).
2. Açık CRITICAL bildirim temizleme politikası (Son-1).
3. Son-2 erteleme: süresiz pin mi, kullanıcı seçimli süre mi?
4. F-004 için IT koordinatör / Panel-Yetkileri modeli onayı.
5. Bu planın uygulama onayı.

## Uygulanabilir test planı (onay sonrası)

- **F-001:** kalem 10 qty değişir / 20 sabit → diff `changed=1`; indeks+karar aynı kimlik; ekle/sil/occurrence.
- **F-002:** trailing blank accept → READY + sourceIndexMatch; gerçek değişimde rebuild.
- **F-003:** ZMM098/MB52 tek satır → rowDelta; değişmeyen insert edilmez; ZMM048 reload veya (şema sonrası) delta.
- **F-004:** yetkili POST 200 + geri okuma; yetkisiz 403; bypass yok; `final_record_allowed_here` ayrı.
- **F-008:** pin altında eski build; candidate READY; iş bitince fark uyarısı; iptal/hata.
- **F-006/007/009 + İlk-14/TESİS:** il daraltma; proje etiketi; CLEARED HISTORY; mutabakat miktar farkı; keşif zorunlu proje.
- **F-012:** temiz ZIP hash/start/health/READY; sentetik veri; gerçek yollar/kişisel veri yok.

---

## Bu turda yapılmayanlar

Kod değişikliği, commit, paket kurulumu, ajan otomasyonu, grafik tasarımı, F-010 onayı, geliştirme başlangıcı.


## Tur 2 — CODEX

# Talep Kontrol — Cursor önerisinin bağımsız incelemesi

**Önerim, önce veri doğruluğunu ve güvenilir merkezi yazımı kabul testine bağlamak, ardından mevcut web biçimini koruyarak tamamen yerel WPF ekranlarına geçmek.** Cursor ile bu sırada, ortak iş kurallarının korunmasında ve F-010’un kullanıcıya bırakılmasında aynı görüşteyim. Planın onaya sunulacak halinde üç değişiklik öneriyorum. F-001 ve F-002’yi uçtan uca açık tutalım, satır deltasını okuma ve yazma maliyetleriyle ayrı ölçelim, yeni WPF için .NET 10 LTS’yi değerlendirelim.

İnceleme, paylaşılan `80456ab` kaynak kesitleri ile AGENTS.md, ortak notlar, 24+9 kullanıcı kararı ve backlog kopyasına dayanıyor. Yerel okuma komutu politika nedeniyle engellendi. Canlı HEAD, revizyon günlüğünün tam metni, seçilmiş satırların dışındaki çağrı zincirleri ve test dosyaları bağımsız doğrulanamadı. Eski `8618f524` incelemesindeki 67 koşum daha yeni kod için kabul kanıtı sayılmaz. Bu turda test veya build çalıştırılmadı, depo ve ortam değiştirilmedi. Resmi kaynakların inceleme tarihi **28 Kasım 2026**.

## Katıldığım, itiraz ettiğim ve doğrulayamadığım noktalar

| Konu | Cursor önerisine ilişkin değerlendirme |
|---|---|
| **F-001 — kalem ve mükerrerler** | **Katılıyorum:** `source_row_diff.BUSINESS_KEYS['ZMM048']` artık `res_item` içeriyor. İndekse ve karar akışına taşınması gerekir. **İtirazım:** `map_rows` içindeki `#2`, `#3` dosya sırasına bağlı. Aynı anahtardaki farklı satırlar yer değiştirince sahte değişim oluşabilir. Ayrıca `map_source_info`, aynı rol ve anahtar birden fazla dosyada varsa önceki değerin üzerine yazabilir. Bunlar kaynak koddan çıkan riskler. İndeks şemasında kalem eksikliği ve adı geçen test backlog kaydıyla destekleniyor, bağımsız koşumla doğrulanmadı. |
| **F-002 — indeks tutarlılığı** | **Katılıyorum:** `retarget_active_signature` olağan akış için somut bir düzeltme yolu. **İtirazım:** `server.py:2070–2104` kaynak durumunu önce kaydediyor, retarget başarısız olsa da `ACTIVE` dönebiliyor. `indexed_engine.py:823–847` eşdeğer veri için SQLite ve Parquet kopyalıyor, Parquet istatistiklerini yeniden kurarken satır ve kolon sayılarını sıfırlıyor. Cursor’un önerdiği regresyon testi gerekli. Yayın sırası ve hata davranışı da değişmeli. |
| **F-003 — satır deltası** | **Katılıyorum:** ZMM098 ve MB52 için anahtarlı silme/ekleme yolu kodda var. **İtirazım:** `diff_source_infos` eski ve yeni CSV’leri tarıyor, `_insert_source_delta` aday dosyayı tekrar dolaşıyor, `build_engine` indeks kopyalıyor, türetilmiş nesneleri kaldırıp sonlandırma çalıştırıyor ve etkinse değişen Parquet’i yeniden üretiyor. `rowDelta=true` yalnızca seçilen indeks yazım yolunu gösteriyor. Okunan bayt, ayrıştırılan satır, yazılan satır ve toplam süre ayrı ölçülmeli. |
| **F-004 — sorumluluk yetkisi** | **Katılıyorum:** Güvenilir bir merkezi yazım yetkisi gerekiyor. `central_security.role_allowed` her zaman `False` dönüyor. `save_user_responsibilities` bütün listeyi kaydedip sonra audit çağırıyor. Yetki çözümü, eşzamanlı liste düzenlemelerinde kayıp güncellemeyi ve kayıt/audit arasındaki kesintiyi de kapsamalı. `final_record_allowed_here` ayrı rezervasyon karar akışı. Gerçek AD ve ACL davranışı doğrulanmadı. |
| **F-008 — açık iş** | **Katılıyorum:** Arka planda hazırlama ve iş sonunda geçiş ayrı işlemler olmalı. `build_engine:1044–1050` aktif işaretçiyi değiştirip eski sürümleri son üç derlemeye göre temizliyor. Bu temizlik açık işin tuttuğu sürümü hesaba katmalı. Cursor’un iş sonunda ek onay adımı bir seçenek. Son-2, güvenli geçişi ve fark uyarısını istiyor. |
| **F-005/006/007/009 — arayüz ve akışlar** | Kullanıcı hedefleri açık. Mevcut WebView2 kabuğunu geçiş dönemi olarak ele alma, il zincirini ve bildirim geçmişini iki istemcide ortak kurallarla sunma önerisine katılıyorum. `workOpsProjectLabel`, `HISTORY`, kurucu hedefi ve uçtan uca mutabakat hakkındaki mevcut durum bu turda backlog ve Cursor aktarımıyla sınırlı. |

## Kritik seçimler

| Seçim | Önerilen yön | Alternatif ve maliyeti |
|---|---|---|
| **F-001 satır kimliği** | Doğrulanmış kaynak kalemi varsa tipli bileşik anahtar kullan. Kalem yoksa iş anahtarı altında normalize satır özeti ve tekrar adediyle sıra bağımsız fark al. Bu yöntem adetleri korur. Ayırt edilemeyen satırlar için sahte kalıcı kimlik üretme ve eski kararları yeni satırlara tahminle bağlama. İndeks şeması, API, karar ve arşiv açısından orta geçiş maliyeti var. Mevcut yığın yeterli. | Sıra ekiyle devam etmek daha ucuz ve hızlı uygulanır, fakat sıra değişimiyle kalem eşleştirmesini bozar. Satır özeti tek başına kullanılırsa miktar değişikliği kalıcı kimliği de değiştirir. Satır özeti, kalıcı kaynak kimliği bulunmayan satırlarda fark ve tekrar sayımı için uygun. |
| **F-002 sürüm tutarlılığı** | Fiziksel dosya özeti ile semantik veri özetini ayrı tut. Semantik özet, başlık bazlı kanonik eşlemeyi ve tekrar adetlerini içersin. Şema ve kural sürümü uyumluysa aynı değişmez indeks nesnesini yeni kaynak manifestinden referansla. Kaynak ve indeks eşlemesini tek yayın kaydı olarak görünür kıl. Orta geçiş maliyeti, düşük eşdeğer güncelleme I/O’su. | Mevcut retarget yolunu hata halinde eski yayını koruyacak şekilde güçlendirmek daha kısa geçiş sağlar, kopya ve hash maliyeti sürer. Tam rebuild en kolay karşılaştırma tabanı, eşdeğer dosyada en fazla iş yapan yol. Üçü de mevcut yığınla uygulanabilir. |
| **F-004 yetki ve kayıt** | IT yönetimli bir yazım servisi doğrulanmış Windows kimliğini ve merkezi rol politikasını değerlendirsin. IIS/ASP.NET Core Windows Authentication, kurum içi pilot için aday. Sorumluluk değişikliklerine beklenen kayıt sürümü ve işlem kimliği eklenirse çakışma ve tekrar denemeleri yönetilebilir. Politika ve audit bakım yükü orta-yüksek, çağrı hacmi düşük, ilk geçişte IT işletim sahipliği gerekir. | Sürüm kontrollü ve ACL korumalı yönetici düzenlemesi daha düşük kurulum maliyetli geçici yol. Uygulama içinden yetkili kayıt ve tutarlı audit için ek iş ister. Yerel SID kontrolü düşük maliyetli bir üyelik kontrolü sağlar. Yetki politikasının ve yazımın merkezde doğrulanması gereksinimini karşılamaz. [Microsoft Windows Authentication](https://learn.microsoft.com/en-us/aspnet/core/security/authentication/windowsauth?view=aspnetcore-10.0), [Win32 CheckTokenMembership](https://learn.microsoft.com/en-us/windows/win32/api/securitybaseapi/nf-securitybaseapi-checktokenmembership) |
| **F-003 delta** | Merkezi yayıncı aday CSV’yi bir kez ayrıştırıp saklanan kanonik anahtar ve özetlerle karşılaştırsın. Doğrulanmış ekleme/güncelleme/silme paketini taban ve hedef sürümle üretip yerel SQLite’ta işlem içinde uygulasın. Tam CSV geliyorsa adayın taranması gerekir. Kazanç, eski CSV taramasını, istemci başına tekrarı ve gereksiz indeks yazımını azaltmaktır. İlk pilot ZMM098/MB52. ZMM048 kimlik şemasından sonra. MB51’de daralan tarih aralığı silme kanıtı sayılmamalı. | Tam kaynak yükleme, anahtar belirsizliğinde, aralık eksikliğinde veya taban sürümü uyuşmadığında güvenilir geri dönüş ve ölçüm tabanı. Bölümlenmiş Parquet seçici okumayı iyileştirebilir, ancak bölüm düzeni ve dosya yeniden yazımı bakım/geçiş maliyeti getirir. Önce ölçüm. SQLite kamu malı, Arrow Apache-2.0. [SQLite UPSERT](https://sqlite.org/lang_upsert.html), [SQLite lisansı](https://www.sqlite.org/copyright.html), [Arrow Parquet filtreleri](https://arrow.apache.org/docs/python/parquet/parquet.html), [Arrow proje deposu](https://github.com/apache/arrow) |
| **F-008 geçiş** | Açık iş, veri ve iş kuralı sürümüne sabitlensin. Arka plan yalnızca doğrulanmış aday hazırlasın. Başarılı kayıt veya açıkça kapatma sonunda yeni sürüm iş kapsamına alınsın ve fark gösterilsin. Kaydı etkileyen farklarda yeniden inceleme davranışı kullanıcıyla kararlaştırılsın. Sürüm saklama ve yeniden başlatma yönetimi orta maliyetli, ek kütüphane gerekmiyor. | Her iş sonunda onay daha görünür kontrol sağlar, günlük işlem sürtünmesini artırır. Yalnız arayüz hatırlatması ucuzdur, veri sürümü tutarlılığını sağlayamaz. Sabit erteleme süresi için kullanıcı kararı yok. |

Merkezi modelde `0-Database/KAYNAK_VERILERI` doğrulanmış kaynak kopyasını, `KAYNAK_INDEKS` değişmez indeks paketini barındırır. Yayın kaydı taban sürümü, yeni sürüm, dosya hash’leri ve kuralların sürümünü bağlar. Tek yetkili yayıncı, kesintide önceki tutarlı yayının seçilebilmesini sağlar. İstemciler indeksi yerel diske alır. Ortak SMB dosyasında yazılabilir SQLite kullanımı bu modele uygun değildir. Dosya değişimi ve erişim davranışı gerçek UNC/SMB’de kabul testine girer. [SQLite ağ dosya sistemi değerlendirmesi](https://sqlite.org/whentouse.html)

## Bağımsız web ve tamamen yerel WPF

| Mimari | Uyum, bakım, lisans, performans ve geçiş |
|---|---|
| **A — Önerilen ilk adım** | Mevcut Python iş motorunu ve web biçimini koru. Web ve yerel XAML/WPF ayrı kurulum, başlatma ve sürümleme yoluna sahip olsun. Motorun sürümlü API’si ve ortak kabul örnekleri iki istemciyi aynı davranışa bağlasın. WPF, web arayüzü kapalıyken çalışabilsin. Mevcut motoru tekrar kullanmak geçişi küçültür. Python ve .NET çalışma zamanları paketleme yükü yaratır. Başlatma ve yerel API maliyeti ölçülmeli. |
| **B — Ortak işletilen API** | İki ayrı istemci tek merkezi API sürümüne bağlanır. Politika ve bakım tek yerde toplanır. Ağ gecikmesi ve servis kesintisi iki istemciyi de etkiler. Ortak çalışma zamanı bağımlılığı kullanıcının bağımsızlık beklentisine uyuyorsa değerlendirilmeli. |
| **C — Ortak C# iş kuralı kütüphanesi** | WPF ve web sunucusu aynı kütüphanenin kendi dağıtımını çalıştırır. Masaüstü paketlemesi sadeleşebilir. Mevcut Python davranışını yeniden üretme, veriyi taşıma ve bütün sonuçları karşılaştırma maliyeti yüksek. Performans kazancı doğrulanmadı. |

A seçeneğinde çalışma varsayımım, **iki uygulamanın birbirine ihtiyaç duymadan çalışması ve merkezi veri/yetki servislerini paylaşabilmesi**. WPF paketinde yerel Python motorunun kabul edilebilirliği kullanıcı kararına bağlı. `CURRENT_RULES.json` ve sonuç örnekleri sözleşmeyi besler. F-010 dahil kural davranışını tek başına dosya adı veya sürüm numarası kanıtlamaz. WPF açık kaynak MIT, Python için PSF lisans metni geçerli. Paketle birlikte gelen üçüncü taraf bileşenlerin envanteri henüz doğrulanmadı. [WPF belgeleri](https://learn.microsoft.com/en-us/dotnet/desktop/wpf/overview), [WPF lisansı](https://github.com/dotnet/wpf/blob/main/LICENSE.TXT), [Python lisansları](https://docs.python.org/3/license.html)

**WPF hedefi olarak .NET 10 LTS’yi öneriyorum.** Microsoft takviminde destek 14 Kasım 2028’e kadar sürüyor. Cursor’un önerdiği .NET 8’in desteği 10 Kasım 2026’da bitti. .NET Framework 4.8, desteklenen Windows sürümlerinde geçerli bir uyumluluk seçeneği. Kurucunun hedefi ile uygulamanın hedefi ayrı değerlendirilebilir. Gerçek Windows envanteri, kurucunun paketleme davranışı ve hedef makinelerdeki çalışma zamanı doğrulanmadı. İlk ekranlarda yerleşik WPF binding, komutlar ve `HttpClient` ile başlanabilir. Tekrarlanan görünüm modeli kodu bakım yükü oluşturursa MIT lisanslı `CommunityToolkit.Mvvm` değerlendirilebilir. Toolkit paket sürümü ve proje uyumu doğrulanmadı. [Microsoft .NET destek takvimi](https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core), [.NET Framework destek politikası](https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-framework), [MVVM Toolkit](https://learn.microsoft.com/en-us/dotnet/communitytoolkit/mvvm/), [Toolkit lisansı](https://github.com/CommunityToolkit/dotnet/blob/main/License.md)

## İş akışlarının yerleşimi

- **İl → üretim yeri → depo:** Ortak tanım verisi ve sorgu sözleşmesi üzerinden çalışsın. İl değişince geçersiz alt seçimler temizlensin. Birincil/yedek il ve iş/depo kapsamı, kişisel varsayılanlar ile merkezi yazım yetkisinde ayrı değerlendirilsin. Tablodan depo seçimi ilgili kart ve tabloları yenilesin. TESİS proje etiketi, depo seçiliyken proje adını, depo seçili değilken depo ve sözleşme bağlamını göstersin.
- **Bildirim ve geçmiş:** Olay kimliği, seviye, hedef, derin bağlantı ve audit izi saklansın. Kullanıcının temizleme işlemi görünümü etkilesin ve `CLEARED` geçmişte bulunabilsin. Açık kritiklerin temizleme davranışı kullanıcı kararıdır.
- **Kimlik ve sorumluluklar:** Masaüstünde oturum kimliği, web’de doğrulanmış istek kullanıcısı esas alınsın. Audit, Windows hesabı, istemci/makine bağlamı, oturum zamanı, uygulama sürümü ve mevcutsa IP’yi kaydetsin. Ortak PC’de kullanıcı değişimi test edilsin. Kimlik fallback’i gösterim ve iz kaydı için kullanılabilir. Ayrıcalıklı yazım doğrulanmış kimlik gerektirir.
- **TESİS ve MB51 mutabakatı:** Proje ve zorunlu keşif birlikte doğrulansın. Proje/keşif değişimi bildirim ve audit olayı üretsin. İş eski sürümde sürerken, başarılı kayıt sonrası güncel **doğrulanmış** MB51 ile yapılan mutabakatın veri sürümü ayrıca kaydedilsin. Rezervasyon ve malzeme grubu altında karar kalemleri korunmalı. MB51 hareketini tek kaleme güvenle bağlamak mümkün değilse miktar farkı ve dağılım kullanıcıya gösterilmeli. TESİS dağılımı kullanıcı onayına bağlı kalmalı.

## Aşamalar ve kabul testleri

| Aşama | Geçiş koşulu |
|---|---|
| **1. Veri doğruluğu ve yetki** | F-001 için aynı rezervasyon/malzemede kalem 10 değişir, 20 sabit kalır. Özdeş tekrar adedi, sıra ve başlık değişimi, aynı rollü dosyalar, ekleme/silme ve eski karar kayıtlarının okunması sınanır. F-002’de eşdeğer içerik `READY/sourceIndexMatch` verir, gerçek değişim doğru indekse bağlanır, yayın ortasında kesinti önceki tutarlı sürümü korur. F-004’te yetkili kayıt ve geri okuma, yetkisizde ret, eşzamanlı düzenlemede çakışma ve yeniden denemede tek audit sonucu görülür. |
| **2. Merkezi yayın, delta ve açık iş** | Delta sonucu bağımsız tam yüklemeyle satır, tekrar adedi, toplam ve karar çıktısında eşleşir. Okunan bayt, ayrıştırılan/yazılan satır, indeks/Parquet I/O’su, süre ve bellek ayrı raporlanır. Dar MB51 aralığı geçmişi korur. Taban uyuşmazlığı, bozuk paket, ağ kesintisi ve iki istemci birlikte sınanır. Açık iş, birden fazla yeni sürüm hazırlanırken aynı sürümde kalır. Başarılı kayıt, iptal ve yeniden başlatma için sürüm saklama ve geçiş doğrulanır. |
| **3. Web ve WPF işlev eşliği** | Sürüm sözleşmesine aynı sentetik girdiler verilir ve çıktılar karşılaştırılır. 24+9 gereksinimin her biri, ilişkili ekran ve kabul senaryosuyla izlenir. Kısmi karar, başarılı kayıt sonrası ekran temizliği, dört operasyonun kartları ve Excel/PDF çıktıları, aylık harcama, ayrı ana menüler, logo, il zinciri, `CLEARED` geçmişi, TESİS proje ve miktar farkı akışı kapsanır. Grafik tasarımı açık kalır. Stok devir hızı, ortalama stok ve stokta kalma günü kapsam dışıdır. |
| **4. Windows paket ve kullanıcı kabulü** | F-011 için CRLF bayt ölçümü ve SQLite bağlantı kapanışı sorunları giderilmiş koşumla doğrulanır. Temiz çıkarılmış ZIP üzerinde SHA256, içerik ve build eşleşmesi, syntax, duplicate ID, start/health ve Engine READY kontrol edilir. Ayrı web ve WPF başlatma, kurulum ve canlı UNC/AD/SMB ile çoklu PC kabulü yapılır. Paylaşılan kanıtta sentetik kimlik ve veri kullanılır. |

## Ortak görüş ve kullanıcı kararları

**İki turda örtüşen görüşler** veri doğruluğuyla başlamak, yetkiyi güvenilir merkezi politikaya bağlamak, açık işi veri sürümüne sabitlemek, web biçimini korumak ve masaüstünü yerel WPF olarak yeniden yazmak. Cursor’un bu turdaki değişikliklere yanıtı henüz alınmadı. **Süren ayrılıklar** F-002 retarget yolunun yeterliliği, F-003’te delta kanıtının kapsamı, tek ortak API’nin bağımsızlık açısından yeterliliği ve WPF çalışma zamanı seçimi.

Kullanıcı incelemesinde bağlanması gereken kararlar şunlar.

1. **F-010 formülü.** FIX13’teki *Teslim Edilen − Verilen Malzeme Toplamı* ile daldaki *Keşif − (MB51 fiili + ara/kesin taahhüt)* aynı sentetik veri üzerinde 19 alan ve karar etkileriyle karşılaştırılmalı. Bu plan formül seçmiyor.
2. **Son-2 geçişi.** Güvenli iş sonunda fark uyarısıyla otomatik geçiş mi, kullanıcı onaylı geçiş mi? Kaydı etkileyen farkta yeniden inceleme ve açık taslağın yeniden başlatma sonrası davranışı da bu karara dahil.
3. **Son-1 temizleme.** Açık kritik bildirimler görünür kalacak mı, kullanıcı bunları geçmişe taşıyabilecek mi?
4. **İşletim sınırı.** WPF ile paketlenen yerel Python motoru ve ortak merkezi servislerin kabulü, yetkili yazım servisinin IT sahipliği ve desteklenecek Windows ortamları.
5. **Uygulama onayı.** Ortak plan incelenip kullanıcı açıkça onayladıktan sonra geliştirme başlar.

## Tur 3 — CURSOR

# Cursor tur 3 — Codex eleştirilerine yanıt

Tur 1’deki “F-002 retarget yeterli” ve “WPF için .NET 8” iddialarını Codex kanıtıyla düzeltirim. Sıra aynı: önce veri doğruluğu/yetki, sonra merkezi yayın+delta+açık iş, sonra bağımsız web + yerel WPF. F-010 seçilmez. Kod değiştirilmedi; canlı sayfa çekimi bu turda da yapılamadı — URL’ler birincil kaynak adayı, tarih **28 Kasım 2026**.

---

## Codex maddelerine tek tek yanıt

### F-001 — kalem / occurrence

**Kabul:** Tur 1’de “diff kalemli, kalan iş indeks `res_item`” demek eksikti. `map_rows` occurrence soneki dosya sırasına bağlı (`#2`, `#3`); aynı anahtarda satır yer değişince sahte `changed`/`removed`+`added` üretebilir. `map_source_info` aynı rol+anahtarı birden fazla dosyada son yazanla ezer (`out[prefix+key]=digest`). Kanıt: gömülü `source_row_diff.py` `map_rows` / `map_source_info`.

**Düzeltme:** Önerilen yön Codex ile hizalanır:
1. Doğrulanmış kaynak kalemi varsa tipli bileşik anahtar (`reservation|material|res_item|…`) — indeks, karar, mutabakat aynı kimlik.
2. Kalem yoksa iş anahtarı altında **normalize satır özeti + tekrar adedi** (sıra bağımsız çoklu küme); sahte kalıcı kimlik ve tahminle eski karar bağlama yok.
3. Sıra ekine (`#n`) yalnız geçici teşhis; üretim fark motoru olarak **red**.

Kabul testi genişler: sıra permutasyonu, özdeş mükerrer adedi, aynı rollü iki dosya, ekle/sil, kalem 10 değişir / 20 sabit. Bağımsız koşum bu turda yok; backlog’daki “Düzeltildi” uçtan uca kapanış değildir.

### F-002 — retarget yeterliliği

**Kabul / tur 1 düzeltmesi:** “Retarget yolu yeterli; ek seçenek gerekmez” iddiasını geri alırım. Gömülü `server.py` no-row-change yolunda `SOURCE_ACTIVE_STATE` retarget’ten **önce** yazılıyor; `retarget_active_signature` exception yutulunca yanıt yine `status:'ACTIVE'`. `indexed_engine.retarget_active_signature` Parquet kopyasında `rows`/`columns` sıfırlanıyor. Bu, olağan mutlu yol + `test_retarget_keeps_ready_after_no_row_change` ile çelişmez; hata ve yayın sırası açık kalır.

**Yeni öneri (Codex A):** Fiziksel dosya özeti ≠ semantik veri özeti; semantik özet başlık kanonik eşleme + tekrar adedi; şema/kural uyumluysa aynı değişmez indeks nesnesini yeni manifestden referansla; kaynak↔indeks tek yayın kaydı.

**Kısa köprü (Codex B, onay sonrası ilk yama adayı):** Retarget başarısızsa ACTIVE state geri alınır veya `STALE`/`MATCH_PENDING` döner; sessiz `ACTIVE` yok; Parquet stats eski manifestden taşınır veya yeniden sayılır. Tam rebuild ölçüm tabanı olarak kalır.

### F-003 — delta kanıtı

**Kabul:** `rowDelta=true` yalnız indeks yazım yolunu işaret eder. `diff_source_infos` iki CSV tarar, `_insert_source_delta` adayı yeniden dolaşır, `build_engine` kopya + türetilmiş nesne düşürme + finalize + (etkinse) Parquet yeniler. Kazanç iddiası için ayrı metrik gerekir: okunan bayt, ayrıştırılan satır, yazılan/silinen satır, indeks/Parquet I/O, süre, bellek; sonuç bağımsız tam yüklemeyle satır/adet/karar çıktısında eşleşmeli.

Pilot sırası aynı: ZMM098/MB52 → ZMM048 kimlik şemasından sonra → MB51’de daralan aralık silme kanıtı değil. Parquet bölümleme erken zorunlu bağımlılık değil.

### F-004 — yetki

**Katılım sürer:** IT yönetimli merkezi yazım; istemci `role_allowed` bypass edilmez. `role_allowed` her zaman `False` (gömülü `central_security`).

**Kabul edilen ekler:** `save_user_responsibilities` tüm listeyi yazıp sonra audit ediyor — kayıt/audit kesintisi ve eşzamanlı tam-liste yazımında kayıp güncelleme test kapsamına alınır (beklenen sürüm + işlem kimliği). `final_record_allowed_here` ayrı rezervasyon akışı. Yerel SID tek başına üretim yolu değil. Gerçek AD/ACL doğrulanmadı.

### F-008 — açık iş / temizlik

**Kabul:** `build_engine` aktif pointer sonrası `builds[3:]` siler; pin’li sürüm korunmazsa açık iş bozulur. Pin seti saklama politikasına girmeli.

Durum modeli (`ACTIVE_PINNED` / `CANDIDATE_READY` / iş sonu uygula) durur. Tur 1’deki “her iş sonunda zorunlu ekstra onay” yumuşatılır: Son-2 güvenli geçiş + fark uyarısı ister; **otomatik güvenli uygula mı, ek kullanıcı onayı mı** kullanıcı kararıdır (Codex ile aynı açık madde). Silent auto-accept açık işte hâlâ **red**.

### Mimari A / bağımsızlık

**Netleştirme (Codex):** Bağımsızlık = web ve WPF birbirine ihtiyaç duymadan çalışır; merkezi veri/yetkiyi paylaşabilir. “Tek ortak API” yalnız her iki istemci her zaman aynı ağ servisine zorunluysa Son-9 ile gerilir — kullanıcı işletim sınırı. Önerilen ilk adım: mevcut Python motoru + sürümlü API/`CURRENT_RULES`; WPF yerel HTTP istemci; WebView2 ≠ tamamlanma. Ortak C# kütüphaneye erken taşıma hâlâ yüksek maliyet / ertelemeli.

### WPF çalışma zamanı

**Tur 1 düzeltmesi:** Yeni WPF için **.NET 10 LTS aday** (Codex; [Microsoft .NET destek takvimi](https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core)). .NET 8 LTS bitiş tarihi bu turda sayfa çekimiyle yeniden doğrulanamadı; Codex’in 10 Kasım 2026 iddiası birincil URL adayıdır — **bağımsız teyit edilmedi**. Kurucu `net48` ile uygulama TFM ayrı. İlk ekranlar yerleşik binding/`HttpClient`; Toolkit.Mvvm yalnız tekrarlayan VM maliyeti kanıtlanırsa.

---

## Ortaklaşan görüşler

| Konu | Ortak yön |
|---|---|
| Sıra | Veri doğruluğu + yetki → yayın/delta/açık iş → UI eşliği → ZIP/UNC UAT |
| F-001 | Kalem indekse/karara; kalemsizde sıra bağımsız özet+adet; sahte ID yok |
| F-002 | Retarget mutlu yol + hata/yayın sertleştirme; fiziksel≠semantik |
| F-003 | Pilot + ölçüm; `rowDelta` tek başına yeter kanıt değil |
| F-004 | Merkezi güvenilir yazım; eşzamanlılık + audit atomikliği |
| F-008 | Pin + aday hazırlık + iş sonu geçiş; saklama pin’i korur |
| UI | Web biçimi korunur; masaüstü yerel WPF; WebView2 hedef değil |
| F-010 / grafik / stok metrikleri | Formül açık iş kararı; grafik sonraya; stok devir vb. kapsam dışı |

## Hâlâ ayrışan / kullanıcıya bırakılanlar

1. **F-002 uygulama sırası:** Önce retarget hata yolu (kısa), yoksa doğrudan semantik/fiziksel ayrım (orta) — onay sonrası sprint seçimi; hedef aynı.
2. **Son-2 geçiş UX:** Güvenli otomatik uygula + fark uyarısı mı, ek onay mı?
3. **İşletim:** WPF paketinde yerel Python motoru kabul mü; yoksa zorunlu ortak API mi?
4. **.NET TFM:** .NET 10 LTS (önerilen aday) vs envanter zorlarsa geçici net48/uyumluluk — canlı makine envanteri yok.
5. **F-010, Son-1 kritik temizleme, F-004 IT sahipliği, plan uygulama onayı** — önceki turla aynı; gizlenmez.

---

## Aşamalı test planı (onay sonrası; özet)

1. **Veri/yetki:** F-001 (kalem + sıra + çok dosya); F-002 (eşdeğer READY/match, retarget fail ≠ sahte ACTIVE, kesintide önceki tutarlı yayın); F-004 (yetkili/yetkisiz, çakışma, tek audit).
2. **Yayın/delta/pin:** Delta≡tam yükleme; I/O metrikleri; MB51 aralık; pin’li build silinmez; aday hazırken iş eski sürümde.
3. **Web/WPF eşliği:** Aynı sentetik girdi/çıktı; 24+9 izlenebilir senaryo; CLEARED HISTORY; il zinciri; TESİS/mutabakat kalem koruması.
4. **Paket/UAT:** F-011 fixture/cleanup; temiz ZIP; ayrı başlatma; sentetik UNC/AD/çoklu PC.

**Sonuç:** Codex’in F-001 sıra/çok-dosya, F-002 yayın sırası, F-003 ölçüm, F-004 eşzamanlılık/audit, F-008 saklama ve .NET 10 eleştirileri haklı veya kısmen haklı; tur 1 önerisi buna göre güncellendi. Uygulama yok; kullanıcı ortak planı onaylayana kadar geliştirme başlamaz.

## Tur 4 — CODEX

# Talep Kontrol — ortak değerlendirme ve karar dosyası

**Cursor ve Codex’in ortak önerisi:** Önce kalem kimliğini, kaynak–indeks tutarlılığını ve yetkili merkezi yazımı doğrulayın. Ardından `0-Database` yayınını, satır deltasını ve açık işin veri sürümünü koruyan geçişi tamamlayın. Bu temel kabulden geçince mevcut web biçimini koruyarak tamamen yerel XAML/WPF masaüstü ekranlarına geçin. Web ve masaüstü ayrı kurulabilmeli, başlatılabilmeli ve sürümlenebilmelidir.

**İnceleme temeli, 28 Kasım 2026.** Kullanıcının sağladığı `80456ab` kaynak kesitleri, `AGENTS.md`, `USER_DECISIONS.md` içindeki 24+9 gereksinim, ortak notlar, backlog ve iki ajanın paylaşılan turları incelendi. Yerel okuma politika nedeniyle engellendi. Canlı HEAD, revizyon günlüğünün tam metni ve test dosyaları bağımsız doğrulanmadı. Eski `8618f524` koşumunda 67 testin 64’ü geçti, biri başarısız oldu, biri hata verdi ve biri atlandı. Bu sonuç yeni sürümü kapsamıyor. Bu turda build, test veya kurulum çalıştırılmadı. Karar dosyası burada sunuluyor, depoya yazılmadı.

## 1. Ortak öneri ve dayandığı kanıt

| Bulgu | Mevcut kanıt | Ortak çözüm yönü |
|---|---|---|
| **F-001 · Kalem kaybı** | `source_row_diff.py` içindeki `BUSINESS_KEYS` ZMM048 kalemini içeriyor. `map_rows` tekrarları dosya sırasına bağlı `#n` ile ayırıyor. `map_source_info` aynı rol ve anahtar birden fazla dosyadaysa önceki girdinin üzerine yazabiliyor. Backlog, indeks şemasında kalem kolonunun eksik olduğunu kaydediyor. | Doğrulanmış kaynak kalemini tipli bileşik anahtarla indekse, karara, arşive ve mutabakata taşıyın. Kalem kimliği yoksa kanonik satır özeti ve tekrar adediyle sıra bağımsız fark alın. Ayırt edilemeyen satırları eski kararlara tahminle bağlamayın. |
| **F-002 · Kaynak–indeks tutarlılığı** | `server.py` içindeki `_source_update_choice_locked`, satır farkı yokken kaynak durumunu `retarget_active_signature` öncesinde kaydediyor. Retarget hatasında yanıt yine `ACTIVE` olabiliyor. `indexed_engine.py` eşdeğer kabulde indeks ve Parquet’i kopyalıyor, Parquet satır ve kolon istatistiklerini sıfırlayabiliyor. Cursor, ilk turdaki “retarget yeterli” görüşünü geri çekti. | Fiziksel dosya özeti ile satır içeriğinin semantik özetini ayrı tutun. Şema ve kural uyumu doğrulanınca eşdeğer veri aynı değişmez indeksi referanslayabilsin. Kaynak ve indeks tek tutarlı yayın kaydıyla görünür olsun. Kısa vadeli retarget düzeltmesinde başarısızlık önceki tutarlı yayını korumalı ve sonuç açıkça raporlanmalı. |
| **F-004 · Sorumluluk yetkisi** | `central_security.role_allowed` daima `False`. Backlog, `/api/user-responsibilities` için 403 kaydediyor. `save_user_responsibilities` tüm listeyi yazıp ardından audit çağırıyor. `final_record_allowed_here` ayrı rezervasyon kararı akışı. | IT yönetimli merkezi yazım, doğrulanmış Windows kimliği ve merkezi rol politikası kullansın. Beklenen kayıt sürümü kayıp güncellemeyi, işlem kimliği tekrar denemede çift kayıt oluşmasını önlesin. Sorumluluk değişikliği ve audit birlikte kalıcılaşsın veya kesinti sonrası tutarlı biçimde tamamlanabilsin. |
| **F-003 · Satır deltası** | `DELTA_SOURCES` yalnız ZMM098 ve MB52’yi kapsıyor. `diff_source_infos` eski ve yeni CSV’yi tarıyor, `_insert_source_delta` adayı tekrar dolaşıyor. `build_engine` indeks kopyalıyor ve etkinse değişen Parquet’i yeniden üretiyor. | ZMM098/MB52 pilotunda anahtarlı yazımın doğruluğunu ve toplam maliyeti ölçün. ZMM048’i kalem şemasından sonra ele alın. MB51’de daralan tarih aralığı geçmiş hareketleri silmek için yeterli kanıt sayılmasın. KESIFLER ve TANIMLAR için anahtarlar ve bağımlı toplamlar doğrulanana kadar kaynak tablosu yeniden yükleme yolu kullanılabilir. |
| **F-008 · Açık iş ve veri geçişi** | `server.py` erteleme ve sessiz kabul içeriyor. `build_engine` aktif işaretçiyi yayımlıyor ve son üç derleme dışındakileri temizleyebiliyor. Paylaşılan kesitlerde açık iş için sürüm sabitleme ve bu sürümü koruyan saklama protokolü gösterilmiyor. | Açık işi veri, indeks ve kural sürümüne sabitleyin. Arka plan doğrulanmış adayı hazırlasın. İş başarıyla kaydedildiğinde veya açıkça kapatıldığında belirlenen geçiş kuralını uygulayın ve farkları gösterin. Açık işin referans verdiği sürüm temizlenmeden korunmalı. |

F-001 ve F-002 backlog’da HIZ-004 kapsamında düzeltilmiş görünüyor. Yukarıdaki ek senaryolar ve uçtan uca kabul bu incelemede açık kalıyor. F-003 için `rowDelta=true` seçilen yazım yolunu gösteriyor. Okuma ve toplam süre kazancı henüz ölçülmedi.

## 2. Teknik seçenekler ve geçiş maliyeti

| Seçim | Önerilen yön | Alternatifler ve bedelleri |
|---|---|---|
| **Kalem kimliği** | Kaynak kalemi + sıra bağımsız tekrar sayımı, kalem kararını ve miktarları korur. Mevcut yığın yeterli. İndeks şeması, API ve arşiv uyumluluğu orta geçiş maliyeti getirir. | Sıra eki düşük maliyetlidir, satır sıralamasına bağlı eşleştirme hatası taşır. Yalnız satır özeti hızlı fark sağlar, fakat miktar değiştiğinde kimlik de değişir. |
| **Eşdeğer kaynak yayını** | Semantik özet ve ortak manifest, aynı indeksin tekrar kullanılmasını sağlar. Kopyalama ve hash I/O’sunu düşürmesi beklenir. Manifest ve eski build uyumluluğu orta maliyetlidir. | Retarget hata yolunu güçlendirmek daha küçük bir geçiştir ve mevcut kopya maliyetini taşır. Tam rebuild basit bir doğruluk referansıdır ve eşdeğer dosyada en çok I/O yapan yoldur. Üçü de mevcut yığınla yapılabilir. |
| **Merkezi yayın ve delta** | `0-Database/KAYNAK_VERILERI` doğrulanmış kaynak kopyalarını, `KAYNAK_INDEKS` salt okunur indeks paketlerini tutsun. Tek yetkili yayıncı taban ve hedef sürümü, hash’leri, şemayı ve kuralları bağlasın. Aday CSV’yi bir kez ayrıştırıp saklanan anahtar ve özetlerle karşılaştırsın. İstemciler doğrulanmış ekle/güncelle/sil paketini yerel SQLite’ta işlem içinde uygulasın. Tam CSV tesliminde aday taraması gerekir. | Tam yükleme en düşük bakım maliyetli geri dönüş ve ölçüm tabanıdır. Bölümlenmiş Parquet seçici okuma sağlayabilir, bölümleme ve dosya yeniden yazımı bakım yükü getirir. İlk pilot için ek bağımlılık gerekmiyor. SQLite kamu malı, Arrow Apache-2.0 lisanslıdır. Yazılabilir SQLite yerel diskte kalır. [SQLite kullanım alanları](https://www.sqlite.org/whentouse.html), [UPSERT](https://sqlite.org/lang_upsert.html), [SQLite lisansı](https://www.sqlite.org/copyright.html), [Arrow Parquet](https://arrow.apache.org/docs/python/parquet/parquet.html), [Arrow lisansı](https://github.com/apache/arrow/blob/main/LICENSE.txt) |
| **Sorumluluk yazımı** | Kurum içi pilot için IIS/ASP.NET Core Windows Authentication ve sunucuda yetki denetimi. Windows kimliğiyle uyumlu, işlem hacmi düşük, IT işletim ve politika bakımı orta-yüksek. Kurumsal Windows/IIS dağıtım koşulları doğrulanmalı. | Sürüm kontrollü, ACL korumalı yönetici düzenlemesi düşük kurulum maliyetli geçici seçenek. Uygulama içi kayıt ve audit için ek iş gerekir. Yerel SID kontrolü hızlı ve düşük maliyetlidir, merkezi yazım yetkisini tek başına sağlayamaz. [Microsoft Windows Authentication](https://learn.microsoft.com/en-us/aspnet/core/security/authentication/windowsauth?view=aspnetcore-10.0) |
| **Açık işin sürüm geçişi** | Sürüm sabitleme ve aday hazırlığı iki geçiş seçeneğinde de ortak. Güvenli iş sonunda otomatik geçiş ve fark uyarısı günlük adım sayısını azaltır. Kararı etkileyen farklarda yeniden inceleme kuralı gerekir. | İş sonunda açık onay daha görünür kontrol sağlar ve her geçişe kullanıcı adımı ekler. İki seçenek de aynı sürüm saklama ve hata kurtarma altyapısını kullanır, ek kütüphane gerektirmez. Sabit erteleme süresi belirlenmedi. |

### Bağımsız web ve yerel WPF

| Mimari | Uyum ve maliyet |
|---|---|
| **Mevcut Python motorunu yeniden kullanma · ortak öneri** | Web mevcut biçiminde kalır. WPF, yerel XAML ekranlarıyla sürümlü motor API’sini kullanır ve web arayüzü kapalıyken çalışır. Ortak kural ve sonuç örnekleri iki uygulamayı aynı davranışa bağlar. İş kuralı geçiş maliyeti en düşük seçenek. Python ve .NET birlikte paketlenirse kurucu bakımı, soğuk açılış ve yerel API maliyeti ölçülür. Bu paketleme modeli kullanıcı onayına bağlı. |
| **Her iki uygulamanın bağlandığı merkezi API** | Bakım ve politika tek yerde toplanır. Ağ gecikmesi ve kesinti iki uygulamanın işleyişini etkiler. Zorunlu ortak çalışma zamanı bağımlılığının bağımsızlık hedefiyle uyumu kullanıcı kararına bağlı. |
| **Ortak C# iş kuralı kütüphanesi** | Web sunucusu ve WPF kütüphaneyi kendi dağıtımında çalıştırabilir. Python çalışma zamanı yükü azalabilir. Mevcut davranışları taşıma ve sonuç eşliği kanıtlama maliyeti yüksek. Performans kazancı doğrulanmadı. |

**Çalışma zamanı adayı .NET 10 LTS.** 28 Kasım 2026’da incelenen Microsoft takvimine göre .NET 10 desteği 14 Kasım 2028’e kadar sürüyor ve .NET 8 desteği 10 Kasım 2026’da sona erdi. .NET Framework 4.8, yalnız hedef Windows envanteri gerektirirse uyumluluk seçeneği olarak değerlendirilebilir. Kurucu hedefi ve uygulama hedefi ayrı kararlar. İlk ekranlarda yerleşik WPF binding, komutlar ve `HttpClient` yeterli başlangıç. MIT lisanslı `CommunityToolkit.Mvvm`, tekrar eden görünüm modeli kodu bakım maliyeti yaratırsa değerlendirilebilir. WPF’in MIT ve Python’un PSF lisans kaynakları incelendi. Kurumdaki Windows envanteri, kullanılacak paket sürümleri, dağıtım lisans envanteri ve gerçek performans doğrulanmadı. WebView2 kabuğu geçiş sırasında mevcut işlevleri taşıyabilir. F-005 kabulü yerel WPF ekranlarını gerektirir. [Microsoft .NET destek takvimi](https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core), [.NET Framework ve Windows uyumu](https://learn.microsoft.com/en-us/dotnet/framework/install/versions-and-dependencies), [WPF](https://learn.microsoft.com/en-us/dotnet/desktop/wpf/overview/), [WPF lisansı](https://github.com/dotnet/wpf/blob/main/LICENSE.TXT), [Python lisansı](https://docs.python.org/3/license.html), [MVVM Toolkit](https://learn.microsoft.com/en-us/dotnet/communitytoolkit/mvvm/), [Toolkit lisansı](https://github.com/CommunityToolkit/dotnet/blob/main/License.md)

## 3. Uygulama sırası ve kabul kapıları

1. **Veri doğruluğu ve yetki.** F-001’de aynı rezervasyon ve malzemede kalem 10 değişirken 20 sabit kalsın. İndeks, karar, dışa aktarma ve arşivde iki kalem de korunsun. Sıra değişimi, özdeş tekrar adedi, aynı rollü iki dosya, ekleme/silme ve eski kayıtların okunması sınansın. F-002’de eşdeğer içerik `READY` ve `sourceIndexMatch=true` vermeli. Gerçek değişim doğru indekse bağlanmalı. Retarget ve yayın sırasında kesinti önceki tutarlı sürümü korumalı. F-004’te gerçek Windows/AD bağlamında yetkili yazım ve geri okuma, yetkisiz ret, eşzamanlı düzenleme çakışması ve tekrar denemede tek audit kaydı doğrulanmalı. Rezervasyon karar kaydı ayrı regresyon senaryosu olmalı.
2. **Merkezi yayın, delta ve açık iş.** Delta ile bağımsız tam yükleme satır, tekrar adedi, toplam ve karar çıktısı bakımından eşleşmeli. Okunan bayt, ayrıştırılan ve yazılan satır, indeks/Parquet I/O’su, süre ve bellek ayrı ölçülmeli. Dar MB51 aralığı geçmişi korumalı. Yanlış taban, bozuk aday, ağ kesintisi ve eşzamanlı istemciler önceki tutarlı yayını kullanabilmeli. Bir açık iş birden çok yeni aday hazırlanırken aynı sürümde kalmalı. Başarılı kayıt, iptal ve yeniden başlatma senaryolarında geçiş ve sürüm saklama doğrulanmalı.
3. **İş akışları ve arayüz eşliği.** Aynı sentetik girdilerle web ve WPF iş sonuçları karşılaştırılsın. 24+9 gereksinimin her biri ekran veya API ve kabul senaryosuna bağlansın. Başarılı kayıt sonrası ekran temizliği, kısmi kalem kararı, dört operasyonun yüklenici kartları ve Excel/PDF çıktıları, aylık harcamalar, ayrı ana menüler, canlı arama, depo seçimiyle tam ekran yenileme ve logo kapsansın. Grafik tasarımı sonraya bırakılır. Stok devir hızı, ortalama stok ve stokta kalma günü kapsam dışıdır.
4. **Windows paket ve kullanıcı kabulü.** F-011 için CRLF gerçek bayt sayımı ve SQLite bağlantı kapanışı düzeltilmiş koşumla sınansın. Temiz çıkarılmış ZIP’te SHA256, içerik ve build eşleşmesi, syntax, duplicate ID, start/health ve Engine `READY/sourceIndexMatch` kontrol edilsin. Ayrı web ve WPF başlatma, kurucu ve çoklu PC ile gerçek UNC/SMB/AD testleri yapılsın. Paylaşılan kanıtta sentetik kimlik ve veri kullanılsın. Bulgular doğrulama kanıtıyla kapatılsın ve ilgili commit, build, test ve kalan sınırlar revizyon günlüğüne işlensin.

Üçüncü aşamada aşağıdaki akışlar, ikinci aşamadan gelen sürümlü veri ve ortak kurallara bağlanır.

| Akış | Kabul davranışı |
|---|---|
| **İl → üretim yeri → depo · F-006/F-007** | Üst seçim değişince geçersiz alt seçimler temizlenir. Birincil ve yedek il ile iş türü/depo kapsamı kişisel filtre ve bildirim varsayılanlarına uygulanır. Yazım yetkisi merkezi politikadan gelir. TESİS proje etiketi depo seçiliyken proje adını, depo seçili değilken depo ve sözleşme bağlamını gösterir. |
| **Bildirim ve geçmiş · F-009** | Kritik, İşlem Bekleyen ve Bilgi seviyeleri, filtre, aksiyon ve derin bağlantı çalışır. Temizlenen olay `CLEARED` geçmişinde ve audit izinde bulunabilir. Açık kritiklerin görünürlük davranışı kullanıcı kararına bağlıdır. |
| **Kullanıcı kimliği · İlk-16/17/18** | Masaüstünde Windows oturum kimliği, web’de doğrulanmış istek kullanıcısı esas alınır. Ortak PC’de kullanıcı değişimi sınanır. Audit, kullanıcı, bilgisayar veya doğrulanabilir istemci bağlamı, oturum zamanı, uygulama sürümü ve mümkünse IP’yi tutar. Kimlik fallback’i gösterim ve iz kaydı içindir. Ayrıcalıklı yazım doğrulanmış kimlik gerektirir. |
| **TESİS ve MB51 mutabakatı · İlk-10/14** | Yeni proje için keşif zorunludur. Proje ve keşif değişiklikleri bildirim ve audit üretir. Başarılı karar kaydından sonra güncel doğrulanmış MB51 ile mutabakat yapılır ve kullanılan sürüm kaydedilir. Rezervasyon ve malzeme eşlemesinde ayrı karar kalemleri korunur. Miktar farkı ve onaysız kalem hareketi gösterilir. Belirsiz kalem eşlemesi kullanıcı incelemesine, TESİS dağılımı kullanıcı onayına gider. |

## 4. Açık seçimler ve kullanıcıdan beklenen kararlar

**Kalan teknik ayrım F-002’nin uygulama sırası.** Cursor, retarget hata düzeltmesini ilk yama adayı olarak açık tutuyor. Codex, fiziksel ve semantik sürümü tek tutarlı yayın kaydına bağlamayı kalıcı hedef olarak öne çıkarıyor. Kalıcı hedef ortak. İlk yaklaşım, mevcut kabul yolunda önceki yayını güvenle korumanın maliyeti görüldüğünde seçilebilir. .NET 10 LTS de ortak aday. Kesin hedef, Windows ve kurucu envanterine bağlı.

1. **F-010 · Keşif ve taahhüt formülü.** FIX13’teki *Teslim Edilen − Verilen Malzeme Toplamı* ile daldaki *Keşif − (MB51 fiili + ara/kesin taahhüt)* aynı sentetik veri üzerinde 19 alan ve karar etkileriyle karşılaştırılsın. Formül iş sahibi tarafından seçilmeli ve ayrı kural sürümüyle kaydedilmeli. Bu dosyada iki formülden biri onaylanmadı.
2. **Son-2 · İş sonunda geçiş.** Güvenli otomatik geçiş ve fark uyarısı mı, ek kullanıcı onayı mı? Kararı etkileyen farkta yeniden inceleme, yeniden başlatmada açık taslağın sürümü ve ertelemenin davranışı bu karara dahil.
3. **Son-1 · Açık kritik bildirimler.** Temizleme sonrasında görünür mü kalacak, geçmişe taşınabilecek mi? Audit ve geçmiş kaydı korunur.
4. **İşletim ve yetki sahipliği.** WPF ile paketlenen yerel Python motoru ve ortak merkezi veri/yetki servisleri kabul ediliyor mu? Yetkili yazım ve yayın için IT sahibi ile desteklenecek Windows ortamları belirlenmeli. Zorunlu merkezi API seçeneği bağımsız çalışma beklentisiyle birlikte değerlendirilmeli.
5. **Uygulama onayı.** Kullanıcının bu aşamalı planı ve açık kararların nasıl ele alınacağını inceleyip açıkça onaylaması gerekiyor.

**Geliştirme başlamadı. Kullanıcı onayı bekleniyor.**
