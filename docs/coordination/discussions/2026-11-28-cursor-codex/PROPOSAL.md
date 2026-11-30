# Talep Kontrol — ortak araştırma sonucu ve onay bekleyen plan

Araştırma: **28 Kasım 2026, 22:50 (Türkiye)** tarihinde tamamlandı. Hazırlanma: **29 Kasım 2026**. Depoda incelemeye sunum: **30 Kasım 2026**.
Durum: **4/4 tur tamamlandı; bu ortak plan için uygulama geliştirme onayı verilmedi.**

> **Tarihsel kaynak sınırı:** Bu tartışma 28 Kasım'daki sabit `80456ab` bağlamına aittir. 30 Kasım'da PR #1 birleştirilmiş, eski Cursor dalı kapatılmış ve `main` daha yeni `a232eca2e7a98e1f760b55a9d92b2a62dd82e118` commit'ine ilerlemiştir. Bu yeni ana dal için kabul testi veya aynı bulguların yeniden üretimi bu araştırmada yapılmadı. İlk adım güncel kodda doğrulamadır; aşağıdaki eski durumlar güncel sürümde açık hata olarak varsayılamaz.

Cursor → Codex → Cursor → Codex oturumları gerçekten çalıştı. İlk Cursor turu özgün bir `CreatePlan` belgesi üretti;
terminal metni boş olduğu için aynı başarıyla biten oturumun plan içeriği kaynak kaydıyla kurtarıldı.
Diğer üç tur normal metin yanıtlarıyla aktarıldı. Tam yanıtlar [tartışma kaydında](TRANSCRIPT.md), zaman ve hash kanıtları [kanıt dosyasında](evidence.json).

## Birlikte ulaşılan yön

1. **Önce veri doğruluğu.** Kalem kimliği indekste, kararda, arşivde ve mutabakatta korunmalı. Sıra değişimi ve çoklu kaynak dosyası yeni fark riskleri olarak sınanmalı.
2. **Sonra güvenli veri sürümü.** Kaynak ve indeks birlikte tutarlı yayımlanmalı. Açık iş mevcut sürümünde kalmalı; arka planda hazırlanan aday iş sonunda belirlenen kuralla uygulanmalı.
3. **Performans ölçülmeli.** `rowDelta=true` tek başına hız kanıtı değildir. Tam yüklemeyle sonuç eşliği ve okuma/ayrıştırma/yazma/I/O/süre/bellek ölçümleri gerekir.
4. **Web ve masaüstü ayrı kalmalı.** Web'in ilk biçimi korunur. Masaüstü tamamen yerel XAML/WPF olur; WebView2, WPF hedefinin tamamlandığı anlamına gelmez.
5. **Çalışan motor önce korunmalı.** Mevcut Python iş motorunun sürümlü bir sözleşmeyle yeniden kullanılması iki ajanın tercihidir. WPF ile yerel motor paketleme modeli henüz kullanıcı kararıdır. İş kurallarının hemen C#'a yeniden yazılması önerilmiyor.

## Tartışmanın öneriyi değiştirdiği noktalar

| İlk görüş | Eleştiri sonrası sonuç |
|---|---|
| F-001 diff kalemli; indeksin kalem kolonu eksik. | Buna ek olarak sıra eki `#n` ve aynı rollü çoklu dosyada üzerine yazma riskleri var. Doğrulanmış kalem kimliği, kalem yoksa sıra bağımsız özet + tekrar adedi önerildi. Bu yeni riskler canlı kabul testiyle sınanmalı. |
| F-002 retarget yolu yeterli olabilir. | Cursor bu görüşü geri çekti. Retarget hatasında sahte ACTIVE dönüşü ve yayın sırası incelenmeli; önceki tutarlı yayın korunmalı. Kalıcı hedef fiziksel/semantik sürüm ayrımı ve tutarlı manifest. |
| Satır deltası performansı çözer. | Delta yazım yolu mevcut olsa da CSV taraması ve indeks/Parquet kopyası sürebilir; uçtan uca ölçüm gerekli. |
| WPF için .NET 8 düşünülebilir. | Codex resmî destek takvimini kontrol etti, Cursor önerisini .NET 10 LTS adayına çevirdi. .NET 8 desteği 10 Kasım 2026'da bitti; .NET 10 desteği 14 Kasım 2028'e kadar sürüyor. [Microsoft destek takvimi](https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core) |

## Kütüphane ve yöntem kararı

- Yeni WPF için **.NET 10 LTS aday**; hedef Windows ve kurucu uyumu uygulamadan önce doğrulanmalı. Paket sürümü henüz sabitlenmedi.
- Önce WPF'in yerleşik binding/komutları ve `HttpClient`; tekrarlanan görünüm modeli kodu gerçekten bakım yükü yaratırsa `CommunityToolkit.Mvvm` değerlendirilebilir. Kütüphane yeni bir zorunluluk değildir. [Microsoft MVVM Toolkit](https://learn.microsoft.com/en-us/dotnet/communitytoolkit/mvvm/)
- SQLite yerel diskte kalır; ortak SMB üzerinde yazılabilir SQLite önerilmiyor. Mevcut SQLite/Arrow yığınıyla önce doğruluk ve ölçüm hedefleniyor; yeni veri işleme kütüphanesi zorunlu tutulmuyor. [SQLite kullanım değerlendirmesi](https://www.sqlite.org/whentouse.html)
- Paketlerin kesin sürümü, tüm dağıtım bağımlılıklarının lisansı, gerçek Windows uyumu ve performansı henüz doğrulanmadı. Grafik tasarımı sonraya bırakılır; kapsam dışı stok metrikleri eklenmez.

## Aşamalı plan

| Aşama | Somut iş | Tamamlanma kanıtı |
|---|---|---|
| **1A — ilk onay önerisi** | F-001 için güncel kodda sıra/tekrar/çok dosya/kalem senaryolarını yeniden üretme; kimlik hattını koruyan dar düzeltme. F-002 için hata ve yayın sırasını güvenli hale getirme. | Aynı rezervasyon/malzemede kalem 10 değişir, 20 sabit kalır; sıra değişimi sahte fark üretmez; retarget hatasında sahte ACTIVE yok; eşdeğer içerikte READY/sourceIndexMatch doğru; eski kayıtlar okunur. |
| **1B — yetki tasarımı** | F-004 mevcut ret davranışını yeniden üretme; IT ile yazım yetkisi, çakışma ve audit sözleşmesini netleştirme. | Yetkili/yetkisiz, eşzamanlı kayıt ve kesinti testleri için onaylı işletim modeli. Rol kontrolünü devre dışı bırakma yok. |
| **2 — sürüm ve delta** | Değişmez kaynak/indeks yayını, açık işe sabit sürüm, hazır aday, iş sonu geçişi; ZMM098/MB52 delta pilotu. | Bağımsız tam yüklemeyle eş sonuç; ayrı I/O/süre/bellek ölçümü; MB51 dar aralığı geçmişi silmez; açık işin kullandığı build temizlenmez. |
| **3 — işlev eşliği** | Bağımsız web + yerel WPF; il→üretim yeri→depo, bildirim geçmişi, TESİS, kalem kararı ve mutabakat. | İlk 24 + son 9 isteğin her biri için ekran/API ve kabul senaryosu; aynı sentetik girdide eş sonuç. |
| **4 — paket ve gerçek ortam** | Temiz ZIP, ayrı başlatma/kurulum, Windows kimliği, kaynak akışı, UNC/AD/SMB ve çoklu PC. | SHA256/içerik/build, syntax/duplicate ID, start/health/READY ve kullanıcı kabul kanıtları. |

**İlk onay kapsamı önerisi 1A'dır.** Bu kapsam keşif formülünü seçmez, yeni sunucu kurmaz, WPF geçişini başlatmaz ve yetki denetimini gevşetmez.
Önce yeni riskler güncel dalda yeniden üretilir; yalnız doğrulanan sorunlar düzeltilir. Bu dar başlangıç önerisi editörün uygulama sırası önerisidir; tüm teknik seçeneklerin kullanıcı tarafından kabul edildiği anlamına gelmez.

## Onaylanmış sayılmayan kararlar

1. **Keşif hesabı:** FIX13'teki Teslim Edilen − Verilen Malzeme Toplamı ile daldaki Keşif − (MB51 fiili + ara/kesin taahhüt) karşılaştırılıp iş sahibi tarafından seçilmeli. F-010 açık kalır.
2. **İş sonunda geçiş:** Güvenli otomatik geçiş + fark uyarısı mı, ayrıca kullanıcı onayı mı? Etkilenen kararın yeniden incelenmesi de belirlenmeli.
3. **Kritik bildirim temizleme:** Açık kritik geçmişe taşınabilir mi, çözülene kadar görünür mü kalmalı? Audit ve geçmiş korunur.
4. **Masaüstü motoru:** Yerel WPF ile mevcut Python motorunu paketleme modeli kabul ediliyor mu?
5. **Yetki işletimi:** Ajanlar IIS/ASP.NET Core merkezi yazım servisini bir seçenek olarak tartıştı. **Bu yeni servis onaylanmış gereksinim değildir.** Depodaki “sunucu yok” kayıtları ve kurumun IT sınırlarıyla ayrıca karşılaştırılmalıdır; varsayılan olarak kurulmaz. Bağımsızlık koşulu ve mevcut ACL tabanlı alternatiflerin sınırları açıklığa kavuşmadan mimari seçilmez.

## Kanıtın sınırı

- İncelenen uygulama bağlamı `80456ab54a32ea3c772998bd1c4c2fd557b23866` commit'inden alınmıştır. Bu commit'in uygulama kaynakları `795adcf` HIZ-005 tabanını korur; sonraki koordinasyon değişiklikleri uygulama kabulü değildir.
- Cursor kodu okudu; bu iki Cursor turunda canlı web çekimi reddedildiğini belirtti. Codex gömülü sabit kaynak bağlamını kullandı; yerel komutlar politika nedeniyle engellendi. Codex resmî web kaynaklarını araştırdı ve ilk öneriye itiraz etti.
- Bu tartışmada Talep Kontrol uygulaması için build, temiz ZIP veya yeni regresyon koşumu yapılmadı. Önceki 67 test ve Cursor'un HIZ kayıtları yeni bağımsız kabul sayılmaz.
- Koordinasyon servisinin **21 testi geçti**. Bu sayı Talep Kontrol işlevlerinin geçtiği anlamına gelmez.
- Araştırma sırasında Talep Kontrol uygulama kaynakları ve dağıtım dosyalarında bu çalışma alanında değişiklik yoktur.

**Uygulama geliştirmesi başlamadı; kullanıcı plan onayı bekleniyor.**
