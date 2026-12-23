# Tasarım Sistemi

SpeakQuest bir yönetim paneli gibi değil, illüstrasyonlu bir macera oyunu gibi görünmelidir. Bu doküman
ortak görsel dili anlatır. Token'lar `src/frontend/css/main.css` içindeki `:root` bloğundadır; bileşenler
ham renk ve ölçü yerine bu token'ları kullanır. Yeni bir renk veya ölçü gerekiyorsa önce token eklenir.

## Token'lar

| Grup | Token'lar | Not |
|---|---|---|
| Metin ve yüzey | `--sq-ink`, `--sq-ink-soft`, `--sq-muted`, `--sq-paper`, `--sq-surface`, `--sq-line` | Ana metin `--sq-ink`, ikincil metin `--sq-ink-soft` |
| Koyu zemin | `--sq-on-dark`, `--sq-on-dark-soft` | Header ve hero üzerindeki metin |
| Mekân renkleri | `--sq-cafe`, `--sq-apartment`, `--sq-office`, `--sq-market` ve her biri için `-tint` | Renk çizgi, nokta, buton içindir; `-tint` arka plandır |
| Geri bildirim | `--sq-error`, `--sq-fix`, `--sq-ok` ve koyu zemin sürümleri (`-on-dark`) | Yanlış kelime üstü çizili kırmızı, doğrusu kalın yeşil |
| Yalnızca şekil | `--sq-locked`, `--sq-park` | Kontrastı metin için yeterli değildir, metinde kullanılmaz |
| Tipografi | `--sq-font-display` (Young Serif), `--sq-font-body` (Atkinson Hyperlegible), `--sq-text-sm/base/lg` | Gövde fontu okunabilirlik için seçildi |
| Boşluk | `--sq-space-1` … `--sq-space-6` (0.25rem → 3rem) | |
| Köşe | `--sq-radius-sm/md/lg/pill` | Paneller `md`, konuşma balonları `lg` |
| Gölge | `--sq-shadow-sm`, `--sq-shadow-md` | Paneller `sm`, sahnedeki isim kartı `md` |
| Hareket | `--sq-transition` | `prefers-reduced-motion` açıkken tüm geçişler kapanır |

Bootstrap değişkenleri (`--bs-primary`, `--bs-body-color` …) aynı token'lara bağlanır, böylece Bootstrap
bileşenleri de aynı paleti kullanır.

## Mekân temaları

Bir öğeye `sq-cafe`, `sq-apartment`, `sq-office` veya `sq-market` sınıfı verilince `--sq-line-color` ve `--sq-tint`
o mekâna göre ayarlanır. Paneldeki istasyon noktası, portre çerçevesi, sahne arka planı ve haritadaki etiket
çerçevesi bu iki değişkeni okur.

| Mekân | İçerikteki adı | Renk | NPC |
|---|---|---|---|
| `apartment` | Linden House | yeşil | Alex |
| `cafe` | Corner Café | amber | Mia |
| `office` | Bright Path Travel | mavi | Olivia |
| `market` | Riverside Market | gül (`#b8396b`, beyaz üzerinde 5.5:1) | Rosa |

## İllüstrasyonlar

Tüm görseller `src/frontend/assets/` altındaki elle yazılmış SVG'lerdir; telifli oyun görseli kullanılmaz.

- `logo.svg`: konuşma balonu içinde yıldız.
- `portraits/{mia,alex,olivia,rosa}.svg` ve `avatars/avatar-{1,2,3}.svg`: aynı çizim dili. Daire içinde düz
  şekiller, kontur yok, mekân `-tint` rengiyle arka plan.
- `scenes/{cafe,apartment,office,market}.svg`: diyalog ekranı ve landing kartları için 800×240 sahne arka planları.
- Şehir haritası `pages/map.html` içinde satır içi SVG'dir, böylece CSS ve JS mekânlara erişebilir. Telefonda yazılar okunur boyda kalır; harita kendi çerçevesinde (`.sq-map-scroll`) yana kayar ve gidilecek yerden başlar.
  Harita 800×600'dür: üstte Linden Street ve şehir merkezi, altta Thames kıyısındaki pazar ve eski
  taş köprü (`--sq-stone`). Londra teması (#27) için haritada süs öğeleri vardır: kırmızı çift katlı
  otobüs, kırmızı telefon kulübesi, uzakta bir saat kulesi ve nehrin üzerinde "River Thames" yazısı
  (`.sq-map-label`). Süs öğeleri `<g class="sq-map-detail" aria-hidden="true">` içindedir, ekran okuyucu
  onları atlar; haritanın `<title>` metni Londra'yı söyler.
- **London notes:** Diyalog ekranının yan panelindeki `.sq-culture` bölümü. Görevin notları `<dl>`
  listesidir: ifade kalın (`dt`), açıklaması altta daha küçük ve `--sq-ink-soft` renginde (`dd`).
  Görevin notu yoksa panel gizli kalır.

`<img>` ile yüklenen SVG'ler CSS değişkenlerini okuyamaz. Bu yüzden renkleri dosyaya yazılıdır ve
token'larla aynı değerleri kullanır. Bir token değişirse bu dosyalar da güncellenir.

## Bileşenler

- **Seri ve rozetler (#93):** Dashboard'daki `.sq-badges` ızgarası, her rozet bir `.sq-badge` kartıdır:
  solda simge (emoji, `aria-hidden`), sağda ad, açıklama ve durum ("Earned …" ya da "Not earned yet:
  2 of 10"). Kazanılan rozetin çerçevesi `--sq-fix` rengindedir; kilitli rozetin yalnızca simgesi
  griye döner, metin tam kontrastta kalır. Seri `.sq-streak-count` ile büyük yazılır. Diyalog ekranında
  yeni rozet `showToast()` bildirimiyle duyurulur (`js/components/badges.js`).

- **Haftalık hedef (#141):** Serinin altındaki `.sq-week`, hedef seçilmediyse gizlidir. Yedi gün bir
  `<ol class="sq-week-days">` listesidir: pratik yapılan gün damgalı (`.is-practised`), bugün çerçevelidir
  (`.is-today`). Pratik yapılmayan gün boş bir daire olarak kalır; kırmızı ya da çarpı kullanılmaz. Her günün
  durumu `visually-hidden` metinle de yazılır. Hedef tamamlanınca cümle `.is-reached` ile vurgulanır; kısa
  animasyon yalnızca `prefers-reduced-motion: no-preference` iken çalışır.

- **Şehir haritası:** Her mekân bir `<a class="sq-place sq-<slug>" data-location="<slug>">` öğesidir: bir
  bina (`.sq-building`) ve bir etiket (`.sq-place-label`). Etiketin ikinci satırı (`data-place-status`)
  durumu metinle de söyler. Durum yalnızca renkle anlatılmaz.
  - Açık: varsayılan görünüm, üzerine gelince bina hafifçe yükselir.
  - Kilitli: `is-locked`. Bina gri ve soluk, etiket çerçevesi kesikli, durum metni "Locked".
  - Aktif görev: `is-active`. Etiket mekân rengiyle dolu ve çerçevesi kalın.

  Sınıfları ve durum metnini `js/pages/map.js` (`drawMap()`) API'den gelen görev durumlarına göre koyar.
- **Diyalog sahnesi:** `.sq-scene` (mekân arka planı) ve `.sq-scene-npc` (portre, ad, rol). İsim kartı düz
  beyaz zemin üzerindedir, böylece metnin kontrastı illüstrasyona bağlı kalmaz.
- **Konuşma balonları:** `.sq-bubble-npc` (soldaki küçük portre `.sq-bubble-row` ile) ve
  `.sq-bubble-player`. Düzeltmeler `.sq-wrong` / `.sq-right` ile gösterilir.
- **Mesaj notları (#120):** `.sq-turn-feedback` içinde AI'ın cümlesi `.sq-feedback`, iyi kullanılan beceriler
  `.sq-well-used`, yeniden yazılan düzeltilmiş cümlenin işareti `.sq-practice-note`. Açıklamalar
  `components/explanation.js` ile yazılır; her biri kendi dilini taşır (#133): Türkçe için `lang="tr"` ve
  "Açıklama:", İngilizce için `lang="en"` ve "Explanation:" etiketi.
- **Cümle yardımı (#137):** her NPC cümlesinin altındaki `.sq-line-tools` satırında **Listen** ve **Help**
  yan yanadır. **Help** (`aria-expanded`, `aria-controls`) iki seçeneği açar: "Say it more simply" ve
  "Türkçesi". Cevap `.sq-line-help-text` olarak cümlenin altına yazılır; Türkçesi `lang="tr"` taşır. Bir
  seçenek kullanılınca düğmesi kapanır, cevap sayfa yenilenince geri gelir. AI yoksa `.sq-line-help-note`
  sakin bir not gösterir ve oyun sürer (`components/line-help.js`).
- **Dinleme modu (#138):** yeni NPC cümlesinin yazısı (`.sq-npc-line`) gizli gelir, yerinde `.sq-listen-first`
  notu durur. **Show text** düğmesi **Listen** ile **Help** arasındadır; basılınca yazı açılır, düğme kalkar ve
  odak cümleye geçer (`components/conversation.js`).
- **Dinleyip yazma (#187):** sol sayfada seviye seçimi, sağda cümle kartı; telefonda "How it works" en alta iner
  (`.sq-book-talk`). Sonuçta kaçan kelime `.sq-heard-word` kutusu içinde, yanlış ya da fazla yazılan kelime üstü
  çizilidir; yani durum yalnızca renkle anlatılmaz. Ekran okuyucu her kelimenin durumunu yazıyla okur ("missing:
  the"). Kontrolden sonra odak sonuca, **Next sentence**'tan sonra cevap kutusuna geçer.
- **Okuma köşesi (#188):** solda metin, sağda soru (`.sq-reading`); geniş ekranda soru uzun metnin yanında görünür
  kalır, telefonda metnin altına iner. Zor kelime noktalı çizgili bir düğmedir (`.sq-gloss`); tanımı paragrafın
  altında açılır (`.sq-gloss-note`), aynı anda bir tane, Escape kapatır. Kanıt cümlesi `<mark class="sq-evidence">`
  ile işaretlenir ve sonuçta yazıyla da durur, yani yalnızca renkle anlatılmaz. Kontrolden sonra odak sonuca, **Next
  question**'dan sonra soruya, **Show it in the text**'ten sonra işaretli cümleye geçer. **Ask the AI
  teacher**'ın sonucu da soru sonucuyla aynı kutudadır (`.sq-review-result`) ve odağı alır.
- **Ses düğmeleri (#138):** cümle okunurken **Listen** düğmesi **Stop** olur (`listenButton()`). Karakterin sesi
  sunucudan gelirken düğmede "Loading…" yazar, basınca vazgeçilir (`components/character-voice.js`). **Speak**
  açıkken cevap kutusu `.is-dictated` çerçevesini alır ve sözler konuşurken kutuya yazılır; altındaki
  `.sq-voice-status` satırı sözlerin nerede olduğunu ve henüz gönderilmediğini söyler.
- **Doğru cümleyi söyleme (#138):** `.sq-margin-note` içindeki `.sq-say-it`, **Listen** ve **Say it**
  düğmelerini taşır. Duyulmayan kelime `.sq-say-missed` ile kesik çizgiyle işaretlenir; kırmızı kullanılmaz,
  çünkü tarayıcı yanlış duymuş olabilir. Ekran okuyucu için kelimenin yanında "(not heard)" yazar.
- **Alıştırma atölyesi (#177):** soru kartı `.sq-practice-card`; sol kenarı dolma kalem mavisidir, çünkü kırmızı
  yalnızca düzeltmeler içindir. Boşluk `.sq-gap` ile çizgi olarak görünür, ekran okuyucuya "(gap)" der; yanlış
  kelimeler `.sq-pencil` ile işaretlidir.
  - Beceri, seviye ve seçenekler `.sq-pick` satırlarıdır: içinde gerçek bir radyo düğmesi vardır, satırın tamamı
    basılabilir. Seçilemeyen satır kesik çerçevelidir ve nedenini yazar.
  - Kelime sıralamada iki sıra düğme vardır: `.sq-word-line` (cümle) ve `.sq-word-bank` (kelimeler). Kullanılan
    kelimenin sıradaki yeri boş kalır, öteki kelimeler sırasını korur. Odak sıradaki boş kelimeye, hepsi bitince
    **Check**'e geçer; her adım `role="status"` ile okunur.
  - Eşleştirmede (#185) `.sq-match-lines` satırları, `.sq-word-bank` kalan eşleri taşır. Basılan eş, mavi
    çerçeveli satıra (`aria-current`) gider ve sıradaki boş satır işaretlenir; bir satıra basmak onu işaretler,
    eşi varsa geri verir. Sürükleme yoktur. Telefonda eşin yeri satırın altına iner. Sonuçta `.sq-pairs` her
    çifti ✓ ya da ✗ ile, ekran okuyucuya "Right" ya da "Not right" diyerek gösterir.
  - Cevabın sonucu ve kelimelerin yeri, sayfada hep duran gizli `#practice-news` alanından okunur; odak da sonuca
    geçer. İstek sürerken bütün içerik `inert` olur, sonra odak yeni ekranın cevap alanına ya da başlığına gider.
  - `.sq-round-steps` turun sorularını ✓, ✗ ya da numarayla gösterir; durum gizli metinle de yazılır.
  - Telefonda tur sürerken tanıtım metinleri gizlenir, soru ekranda kalır.
- **Alıştırma geçmişi (#186):** grafik düz SVG'dir (`.sq-chart`) ve bir seferde tek beceriyi, o becerinin
  Progress'teki rengiyle (`.sq-series-n`) çizer. Seviyenin değiştiği turda `.sq-chart-level` kesik çizgisi ve
  seviyenin adı durur; adlar birbirine değecekse yazılmaz. Farenin ya da parmağın altındaki tur
  `.sq-chart-readout` satırında yazıyla okunur.
  - Grafik ekran okuyucudan gizlidir; aynı sayılar altındaki "Show the numbers in a table" tablosundadır ve onu
    herkes açabilir. Geniş tablo `.sq-table-scroll` içinde kayar, sayfa kaymaz.
  - Eski turun sorularında durum renkle birlikte yazıyla da söylenir: "Right", "Not right", "Not answered".
- **Beceri adları:** tek kaynak backend'deki `SKILL_LABELS` (`engines/categories.py`); sayfalar
  `components/skills.js` içindeki `skillLabel()` ile yazar, ikisinin aynı kaldığını bir test denetler.
- **Dil geri bildirimi:** `.sq-turn-feedback` içindeki `.sq-correction-badge` butonu düzeltmeleri açıp
  kapatır. Konuşmadaki ilk düzeltme açık, sonrakiler kapalı başlar (#120); `aria-expanded` ve `aria-controls` ile durumunu duyurur.
- **Yazdırma:** `@media print` kuralları `main.css` sonundadır. Çıktıda görünmemesi gereken öğeye
  `.sq-no-print` verilir (navbar, footer, düğmeler); paneller gölgesiz, beyaz zeminli ve sayfa sonunda
  bölünmez (`break-inside: avoid`), linkler düz metindir.
- **Avatar ve portre:** `.sq-avatar`, `.sq-portrait`, küçük sürümü `.sq-portrait-sm`.

## Bütün sitede tek dil (#118, #122)

Her sayfa aynı fontları (Atkinson Hyperlegible, Young Serif, Kalam), `main.css`'i ve `notebook.css`'i yükler.
Ortak kurallar `main.css`'te:

- **Zemin ve kâğıt:** sayfa zemini masa rengidir (`--sq-desk`); `.sq-panel` defter kâğıdıdır (`--sq-page`, sayfa kenarı, hafif gölge).
- **Başlıklar:** `h1`–`h3` ve `--sq-font-display` Young Serif'tir; tarayıcının sahte kalın üretmesi kapalıdır (`font-synthesis: none`). Rakamlar büyük rakamdır (`lining-nums`); yoksa 0, "o" gibi görünür.
- **Düğmeler:** birincil eylem mürekkep laciverti (`.btn-primary`); diğerleri lacivert çerçeveli (`.btn-outline-primary`) ya da daha hafif (`.btn-outline-secondary`); kırmızı (`.btn-danger`, `.btn-outline-danger`) yalnızca silme ve sıfırlama içindir.
- **Bağlantılar:** dolma kalem mavisi (`--sq-pen`, masada 8:1).
- **Odak halkası:** sayfada dolma kalem mavisi, lacivert üst menüde amber; ikisi de 3:1'in üzerinde.
- **Seçenekler:** boş seçenek yuvarlağı, onay kutusu ve anahtar beyaz zeminli ve `--sq-ink-soft` kenarlıdır (kenar en az 3:1); seçilince mürekkep laciverti olur.
- **Notlar (callout):** öneri, kilit nedeni, karar notu, gizlilik uyarısı, "sıradaki pratik" ve son kutusu tek görünümdedir: soldan renkli kenar, fosforlu kalem zemini; kilitli görev kesik kenar, son yeşil.
- **Üst menü:** logo giriş yapmış oyuncuyu oyuna götürür; kendi menü öğesi olmayan sayfa ait olduğu öğeyi seçili gösterir (diyalog → City map, rapor → Progress, son → Quest journal, seviye testi → Profile); serbest sohbetin kendi öğesi vardır (**Chat**, #184); "Skip to content" bağlantısı vardır; sunucu durumu yalnızca bir sorun varken görünür.

**Sayfa türleri:**

| Tür | Sayfalar | Bileşen |
|---|---|---|
| Tek kâğıt | giriş, kayıt, karakter, seviye testi, gizlilik, 404, rapor, boş sayfalar | `.sq-sheet` (+ `.sq-sheet-wide`, `.sq-sheet-text`, `.sq-sheet-full`), başlık `.sq-chapter-title` |
| Açık defter | dashboard, diyalog, günlük, ilerleme, profil, son | `.sq-book` (iki eşit sayfa: `.sq-book-even`) |
| Katlanmış harita | harita | `.sq-fold-map`, mekânlar `.sq-panel` kartpostal |
| Tanıtım | `index.html` | sol: başlık ve iki düğme; sağ: oyunun gerçek bir sayfası (kırmızı kalemle); altında üç adım ve dört mekân kartpostalı |

**Defterin sayfaları (#122):**

- **Dashboard (#184):** solda oyuncu, sıradaki adım ve bugün yapılacaklar (tekrar kartları, seri ve haftalık hedef); sağda biten son beş görev, tanıdıklar ve rozetler. Sıradaki adımın başlığı oyuncunun durumunu söyler: aktif görev varken "Active quest", öneri varken "Next quest", hikâye bitince "Your story" (sona, serbest sohbete ve tekrar kartlarına yönlendirir).
- **Günlük:** hikâyenin içindekiler sayfası. Solda "Up next" (aktif ya da önerilen görev, hikâye bittiyse son), verilen kararlar ("Your choices"; karar yoksa görünmez) ve bölüm listesi ("Chapter 2 · Settling In · 1 of 3 done"). Bölüm listesi geniş ekranda kaydırırken görünür kalır (`.sq-journal-contents`); sağda bölüm bölüm görevler, her biri durumuyla.
- **Diyalog (#184):** solda sahne, hedefler ve karar; sağda konuşma ve hemen altında cevap kutusu; solun devamında London notes ve ses ayarları (`.sq-book-talk`, `.sq-book-extras`). Telefonda sıra hedefler, konuşma, cevap kutusu, sonra kelimeler ve sestir. Yeni cevap gelince cevap kutusu da ekrana gelir (`showLatest()`).
- **Bildirimler (#184):** kısa bildirimler sağ üstte çıkar; altta cevap kutusunu kapatıyorlardı.
- **İlerleme:** solda beceriler ve "Practise next", sağda kırmızı kalemli hatalar, altında tam genişlikte grafik kâğıdı.
- **Alıştırma (#177):** solda turun durumu ve kısa kurallar, sağda seçim, soru ya da turun sonucu.
- **Profil:** defterin iç kapağı; solda karakter, sağda hesap.
- **Rapor:** antetli tek kâğıt, yazdırınca da aynı görünür.
- **Son:** defterin son sayfası, oyunun en büyük anı. Solda "The end", büyük başlık, süs ve sonun metni; altında üç sayı pasaport damgası gibi basılır. Sağda kararlar hikâyeden geçen bir çizgi üzerinde noktalarla sıralanır, en altta el yazısıyla kapanış notu. Sayfa bir kez yavaşça açılır, damgalar sırayla basılır; `prefers-reduced-motion` açıkken hareket yoktur.

| Günlük | İlerleme | Son |
|---|---|---|
| ![Günlük: bölüm bölüm görevler](screenshots/notebook-pages/journal.png) | ![İlerleme: beceriler ve hatalar](screenshots/notebook-pages/progress.png) | ![Son: defterin son sayfası](screenshots/notebook-pages/ending.png) |
| **Profil** | **Rapor** | **Dashboard** |
| ![Profil: defterin iç kapağı](screenshots/notebook-pages/profile.png) | ![Rapor: antetli tek kâğıt](screenshots/notebook-pages/report.png) | ![Dashboard: bölüm adıyla aktif görev](screenshots/notebook-pages/dashboard.png) |

**Bölüm adları (#122):** tek kaynak `src/api/app/content/chapters.json`. İçerik denetimi bölümlerin 1'den başlayıp boşluksuz sıralandığını ve her görevin adı olan bir bölümde olduğunu kontrol eder. API görevlerde, mekân görevlerinde ve hikâye durumunda `chapter_title` döner. Arayüz `chapterName()` ile "Chapter 2 · Settling In" yazar (`js/components/quests.js`): diyalogda, dashboard'daki görev kartında ve günlükte.

**Yükleniyor ve boş (#122):** her sayfada aynı.

- Yükleniyor: `<p class="sq-loading" role="status">Loading your quests…</p>`. El yazısıyla metin ve önünde mürekkep noktaları; hareket azaltılınca noktalar durur.
- Liste ya da bölüm içinde boş: `emptyNote(text, tag)` (`js/components/page-state.js`), görünümü `.sq-empty`, solda ince çizgi ve el yazısı.
- Gösterecek bir şey olmayan sayfa: `<section class="sq-sheet sq-empty-page">`, bir başlık, bir cümle ve devam etme yolu.

### Eylem sözlüğü (#122)

Her eylemin tek adı vardır; adlar `js/components/actions.js` içindeki `ACTION`'dan gelir. `tests/actions.test.mjs` eski adların hiçbir sayfaya geri dönmediğini denetler.

| Eylem | Ad | Nerede |
|---|---|---|
| Açık bir görevi başlatmak | **Start quest** | dashboard (önerilen görev), harita, günlük; başka görev sürerken yerine önce onu bitirmeyi söyleyen bir not çıkar |
| Aktif görevin konuşmasına dönmek | **Continue quest** | dashboard, günlük, harita, sohbet, hatırlatma notu |
| Hedefler bitti, karar kaldı | **Make your choice** | diyalog |
| Görevi bitirmek | **Complete quest** | diyalog |
| Bir hatanın geçtiği konuşmayı okumak | **View conversation** | bütün hatalarım |
| Bir beceriyi alıştırmalarla çalışmak | **Practise with exercises** | ilerleme |
| Son cevabı yanlış olan soruları çalışmak | **Practise my mistakes** | alıştırma geçmişi |
| Haritaya gitmek | **Open the city map** | dashboard, diyalog, ilerleme, profil, hatırlatma notu |
| Günlüğe gitmek | **Open the quest journal** | dashboard, son |
| Dashboard'a dönmek | **Back to dashboard** | diyalog, kutlama penceresi, son |
| Hikâyenin sonunu görmek | **See how your story ended** | dashboard, günlük, diyalog, kutlama penceresi |
| Hikâye bitince serbest sohbete geçmek | **Chat with the people you met** | dashboard, son |

Artık kullanılmayan adlar: "Continue adventure", "Open conversation", "Continue conversation", "Continue", "Find it on the city map", "Back to map". Üst menüdeki "City map", "Quest journal" gibi öğeler eylem değil sayfa adıdır.

## Londra defteri

Oyunun ana ekranları (dashboard, harita, diyalog) oyuncunun Londra'ya taşınırken tuttuğu bir **defter**
gibi görünür. Her görev bir bölümdür, diyalog defterin bir sayfasıdır ve dil düzeltmeleri öğretmenin
**kırmızı kalemle** oyuncunun kendi kelimelerinin üstüne yazdığı notlardır. Tek gösterişli öğe bu kırmızı
kalemdir; çevresindeki her şey sakin kalır.

Bir sayfa `<body class="sq-notebook">` ile ve `main.css`'ten sonra `css/notebook.css` yükleyerek bu dili
kullanır. Fontlar: başlıklarda **Young Serif**, öğretmen notlarında ve ipuçlarında **Kalam** (yalnızca kısa
metinler), gövdede yine Atkinson Hyperlegible.

| Token | Değer | Kullanım |
|---|---|---|
| `--sq-desk` | `#e8ecdf` | Defterin durduğu masa (sayfa zemini) |
| `--sq-page`, `--sq-page-edge` | `#fcfbf6`, `#d5dbc8` | Defter sayfası ve kenarı |
| `--sq-rule` | `#cdd7e6` | Defter çizgileri, hedef listesi ayraçları |
| `--sq-pencil` | `#c8102e` | **Yalnızca düzeltmeler** (sayfada 5.7:1) |
| `--sq-highlight`, `--sq-highlight-soft` | `#f2d64b`, `#faf0b8` | Yalnızca zemin: ipucu, yeni tamamlanan hedef, çevrilmiş kelime kartı |
| `--sq-pen` | `#24408e` | Oyuncunun yazdıkları (sayfada 9.2:1) |
| `--sq-font-book`, `--sq-font-hand` | Young Serif, Kalam | Başlıklar; öğretmenin el yazısı |

| Ekran | Defterdeki karşılığı |
|---|---|
| Diyalog | Açık defter: solda sahne fotoğrafı, bölüm başlığı, hedefler, London notes kartları; sağda sohbet ve çizgili cevap kâğıdı |
| Dashboard | İlk sayfa: oyuncunun fotoğrafı ve seviyesi, kurdele ayraçlı aktif bölüm; sağda içindekiler (tamamlanan görevler) ve pasaport damgası rozetler |
| Harita | Katlanmış kâğıt harita; mekânlar kartpostal, seçilen mekân fiş kartı. Hatırlatma, deftere yapıştırılmış sarı not |

**Öğretici bileşenler** (`js/components/notebook.js`, testleri `tests/notebook.test.mjs`):

- **Kırmızı kalem:** yanlış ifadenin altı her zaman dalgalı kırmızı çizgilidir. "N corrections" açılınca
  üstü çizilir ve doğrusu el yazısıyla üstüne yazılır; kenar notu kuralı gösterir. Her görevin
  konuşmasındaki ilk düzeltme açık, sonrakiler kapalı başlar (#32, #120), ekran okuyucu düzeltmeyi listeden bir kez okur (üstteki yazı `aria-hidden`).
- **Write it correctly:** düzeltilmiş cümlenin tamamını cevap kutusuna koyar; oyuncu doğrusunu bir kez de yazar.
- **Cevap taslağı** (`js/components/draft.js`, testleri `tests/draft.test.mjs`): kutudaki metin oyuncu ve
  görev ya da serbest sohbet başına yalnızca tarayıcıda (`localStorage`) saklanır ve sayfa açılınca geri gelir; "Write it
  correctly" cümlesi de saklandığı için pratik sayılmaya devam eder (#130). Mesaj gönderilince, görev
  ya da sohbet bitince, **Log out**, oyun sıfırlama ve hesap silmede silinir; oturum kendiliğinden düşerse kalır.
  Karakter oluşturma formu da aynı yerde saklanır, böylece seviye testine gidip dönünce dolu kalır; karakter
  oluşunca ya da **Log out** ile silinir.
- **Görev başlatma** (`js/components/quest-start.js`): harita, dashboard ve görev sonu penceresi görevi buradan
  başlatır. Açık bir serbest sohbet varsa önce sorulur; ilk düğme sohbeti korur (**Keep the chat**).
- **Stuck? Get a hint:** sıradaki hedefi ve görevin hedef becerilerine uygun cümle başlangıçlarını gösterir.
- **Kelime kartları:** London notes çevrilebilir kartlardır; arka yüzde ifade ve anlamı birliktedir.
- **Hedef tiki:** mesajın yeni tamamladığı hedef bir kez kalemle işaretlenir ve fosforlu kalemle boyanır.

Hareket yalnızca oyuncunun bir eylemine cevaptır (tik, kart çevirme, düzeltmeyi açma) ve
`prefers-reduced-motion` açıkken kapanır.

| Diyalog | Dashboard | Harita |
|---|---|---|
| ![Londra defteri: diyalog](screenshots/notebook/dialogue.png) | ![Londra defteri: dashboard](screenshots/notebook/dashboard.png) | ![Londra defteri: harita](screenshots/notebook/map.png) |

## Erişilebilirlik

- Metin renk çiftleri WCAG AA'yı (normal metin için 4.5:1) karşılar. En düşük metin çifti `--sq-error`
  beyaz üzerinde 5.1:1'dir. Odak halkası (`--sq-pen`, lacivert üst menüde `--sq-cafe`) metin dışı öğeler için gereken 3:1'i karşılar.
  Bootstrap'ın buton ve form alanlarındaki kendi mavi odak gölgesi kapatılır; her öğede aynı halka görünür.
- Bootstrap linkleri ve `.text-secondary` rengi `-rgb` değişkenlerinden okur (`--bs-link-color-rgb`,
  `--bs-secondary-rgb`). Bunlar `:root` içinde token renklerine bağlıdır; yalnızca `--bs-link-color`
  değiştirmek yetmez.
- Formlarda hata metni alanın altındadır (`aria-describedby`, `aria-invalid`) ve gönderimde odak ilk
  hatalı alana gider, böylece ekran okuyucu mesajı okur.
- Dekoratif görseller `alt=""` taşır. Anlam taşıyan bilgi (NPC adı, durum) her zaman metin olarak da vardır.
- `prefers-reduced-motion: reduce` açıkken geçişler ve haritadaki yükselme efekti kapanır.
