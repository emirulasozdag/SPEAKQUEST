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
| Tipografi | `--sq-font-display` (Bricolage Grotesque), `--sq-font-body` (Atkinson Hyperlegible), `--sq-text-sm/base/lg` | Gövde fontu okunabilirlik için seçildi |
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
- Şehir haritası `pages/map.html` içinde satır içi SVG'dir, böylece CSS ve JS mekânlara erişebilir.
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
  `.sq-well-used`, yeniden yazılan düzeltilmiş cümlenin işareti `.sq-practice-note`. Türkçe açıklamalar
  `components/explanation.js` ile yazılır: `lang="tr"` ve "Açıklama:" etiketi.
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
- **Başlıklar:** `h1`–`h3` ve `--sq-font-display` Young Serif'tir; tarayıcının sahte kalın üretmesi kapalıdır (`font-synthesis: none`).
- **Düğmeler:** birincil eylem mürekkep laciverti (`.btn-primary`); diğerleri lacivert çerçeveli (`.btn-outline-primary`) ya da daha hafif (`.btn-outline-secondary`); kırmızı (`.btn-danger`, `.btn-outline-danger`) yalnızca silme ve sıfırlama içindir.
- **Bağlantılar:** dolma kalem mavisi (`--sq-pen`, masada 8:1).
- **Odak halkası:** sayfada dolma kalem mavisi, lacivert üst menüde amber; ikisi de 3:1'in üzerinde.
- **Notlar (callout):** öneri, kilit nedeni, karar notu, gizlilik uyarısı, "sıradaki pratik" ve son kutusu tek görünümdedir: soldan renkli kenar, fosforlu kalem zemini; kilitli görev kesik kenar, son yeşil.
- **Üst menü:** logo giriş yapmış oyuncuyu oyuna götürür; kendi menü öğesi olmayan sayfa ait olduğu öğeyi seçili gösterir (diyalog → City map, rapor → Progress, son → Quest journal, seviye testi → Profile); "Skip to content" bağlantısı vardır; sunucu durumu yalnızca bir sorun varken görünür.

**Sayfa türleri:**

| Tür | Sayfalar | Bileşen |
|---|---|---|
| Tek kâğıt | giriş, kayıt, karakter, seviye testi, gizlilik, 404 | `.sq-sheet` (+ `.sq-sheet-wide`, `.sq-sheet-text`), başlık `.sq-chapter-title` |
| Açık defter | dashboard, diyalog | `.sq-book` |
| Tam sayfa | harita, günlük, ilerleme, rapor, son, profil | `.sq-panel` kâğıtları |
| Tanıtım | `index.html` | sol: başlık ve iki düğme; sağ: oyunun gerçek bir sayfası (kırmızı kalemle); altında üç adım ve dört mekân kartpostalı |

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
  görev başına yalnızca tarayıcıda (`localStorage`) saklanır ve sayfa açılınca geri gelir; "Write it
  correctly" cümlesi de saklandığı için pratik sayılmaya devam eder (#130). Mesaj gönderilince, görev
  bitince, **Log out**, oyun sıfırlama ve hesap silmede silinir; oturum kendiliğinden düşerse kalır.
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
  beyaz üzerinde 5.1:1'dir. Odak halkası (`--sq-cafe`) metin dışı öğeler için gereken 3:1'i karşılar.
  Bootstrap'ın buton ve form alanlarındaki kendi mavi odak gölgesi kapatılır; her öğede aynı halka görünür.
- Bootstrap linkleri ve `.text-secondary` rengi `-rgb` değişkenlerinden okur (`--bs-link-color-rgb`,
  `--bs-secondary-rgb`). Bunlar `:root` içinde token renklerine bağlıdır; yalnızca `--bs-link-color`
  değiştirmek yetmez.
- Formlarda hata metni alanın altındadır (`aria-describedby`, `aria-invalid`) ve gönderimde odak ilk
  hatalı alana gider, böylece ekran okuyucu mesajı okur.
- Dekoratif görseller `alt=""` taşır. Anlam taşıyan bilgi (NPC adı, durum) her zaman metin olarak da vardır.
- `prefers-reduced-motion: reduce` açıkken geçişler ve haritadaki yükselme efekti kapanır.
