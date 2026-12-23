# Story Bible

Bu doküman SpeakQuest'in hikâyesini, karakterlerini, görevlerini ve sonlarını anlatır. Oyunun
içindeki metinler İngilizcedir; açıklamalar Türkçedir.

Hikâyenin makine tarafından okunan hali `src/api/app/content/` altındaki JSON dosyalarıdır. Bu
doküman ile dosyalar her zaman aynı şeyi söylemelidir: bir görevi, kararı ya da sonu değiştiren
PR ikisini birlikte günceller. Dosyaların doğruluğunu `tests/test_content_files.py` kontrol eder.

## Dünya

Oyuncu **Londra**'ya yeni taşınmıştır (#27). Hikâye Güneydoğu Londra'da, Thames nehrine yakın tek bir
mahallede, **Linden Street**'te geçer: dairelere bölünmüş eski bir Viktorya dönemi evi, köşedeki kafe,
London Bridge istasyonunun yakınındaki bir seyahat acentesi ve Thames kıyısındaki açık pazar.

Mekân, işletme ve karakter adları hayalîdir; Londra'nın gerçek semtleri, nehri ve ulaşımı (Tube,
otobüs, King's Cross) yalnızca arka plandır. Böylece gerçek bir işletmeyi oyunda konuşturmayız.
NPC'ler İngiliz İngilizcesi konuşur ve fiyatlar sterlindir (£). Oyuncunun Amerikan İngilizcesi
(`apartment`, `color`) hata sayılmaz; prompt bunu açıkça söyler. Her görevde oyuncunun diyalog
ekranında gördüğü kısa **London notes** vardır (aşağıda "Londra notları").
Ton sıcak ve günlüktür; büyük maceralar değil, yeni bir şehirde yer edinmenin küçük anları
anlatılır. Oyuncunun İngilizcesi hikâyeyi ilerletir: anlaşılır konuşmak yeterlidir, kusursuz
dil bilgisi gerekmez.

## Mekânlar

| Slug | Ad | Açıklama |
|---|---|---|
| `apartment` | Linden House | Oyuncunun yeni evi. Linden Street'te dört daireye bölünmüş eski bir Viktorya dönemi evi; merdivenleri gıcırdar, herkes birbirini tanır. |
| `cafe` | Corner Café | Evin köşesindeki küçük kafe. Sekiz buçukta hep bir kuyruk (queue) olur; müdavimler Mia'yı ismiyle tanır. |
| `office` | Bright Path Travel | London Bridge istasyonunun yakınında bir seyahat acentesi. Yeni bir müşteri asistanı arıyorlar. |
| `market` | Riverside Market | Linden Street'e birkaç dakika yürüme mesafesinde, Thames'in güney kıyısında açık pazar. Meyve, çiçek, eski kitap ve sokak yemeği; cumartesileri bütün mahalle buradadır. |

## Karakterler (NPC)

Her NPC'nin `knows` listesi, AI'ın o karakter adına bilebileceği şeylerdir. AI bunların dışında
oyun durumu uyduramaz (yeni mekân, görev, ödül).

`knows` NPC'nin **her** görevinde prompt'a girer. Bu yüzden belli bir görevde olan bir hikâye olayı
(kaybolan çanta, boşalan daire) NPC'nin `knows` listesine değil, o görevin `npc_knows` alanına
yazılır. Yoksa NPC olayı daha olmadan, önceki görevlerde anlatır (#64).

### Alex · komşu (`apartment`)

- **Kişilik:** Arkadaş canlısı, biraz utangaç. Evden çalışan bir grafik tasarımcı, bitkileri
  seviyor ve sürekli mobilya taşıyor.
- **Konuşma tarzı:** Rahat ve gündelik İngiliz İngilizcesi. Kısa cümleler, "oh", "you know",
  "cheers"; basit kelimeler ve samimi takip soruları.
- **Bildikleri:** Dört yıldır Linden House'da yaşıyor. Otobüs durağı evin önünde, en yakın Tube
  istasyonu on dakika yürüme mesafesinde.
- **Yalnızca The Flat Viewing'de bildikleri:** Üst kattaki daire (4B) boşaldı: kira ayda £1,350,
  faturalar ve council tax ayrı, iki oda ve küçük bir balkon. Ev sahibi Mr. Patel, Alex'e güvenip daireyi
  göstermesine izin veriyor.

### Mia · kafe sahibi (`cafe`)

- **Kişilik:** Neşeli, sıcak ve konuşkan. Her müdavimin siparişini hatırlar, mahalle
  haberlerini paylaşmayı sever.
- **Konuşma tarzı:** Parlak ve davetkâr İngiliz İngilizcesi. Kafe kelimeleri kullanır (flat white,
  builder's tea, oat milk, to take away, bacon sandwich) ve müşteriye siparişini nasıl sevdiğini sorar.
- **Bildikleri:** Menü (kahve, çay, sıcak çikolata, kruvasan, tost, bacon sandwich, günün çorbası).
- **Yalnızca The Missing Backpack'te bildikleri:** Mavi sırt çantası (içinde not defteri ve
  anahtarları) dün öğleden sonra tezgâhın arkasından kayboldu. Saat üç civarında çok benzer mavi
  çantası olan bir kurye geldi; bunu yalnızca oyuncu dünle ilgili doğru sorular sorarsa hatırlar.

### Olivia · işe alım müdürü (`office`)

- **Kişilik:** Profesyonel, sakin ve cesaret verici. İnsanları sınamak değil anlamak ister;
  açık iletişime kusursuz dil bilgisinden daha çok değer verir.
- **Konuşma tarzı:** Kibar ve net İngiliz İngilizcesi. Her seferinde tek soru sorar, çoğunlukla geçmiş deneyim
  hakkında; cevap için zaman tanır.
- **Bildikleri:** İş, ön büroda müşteri asistanlığı: soruları cevaplamak, seyahat
  rezervasyonu yapmak, ziyaretçilere yardım etmek. Daha önce herhangi bir işte insanlarla
  çalışmış, güler yüzlü birini arıyor. Ofis London Bridge istasyonuna beş dakika yürüme mesafesinde.
- **Yalnızca First Day at Work'te bildikleri:** Oyuncu mülakattan sonra işi aldı ve bugün ilk günü.
  Ön büro dokuzda açılır, altıda kapanır; asistan her sabah e-postaları kontrol eder, günün
  biletlerini basar ve telefona bakar. Bu ayın en popüler turları: Lizbon'da hafta sonu (iki gece,
  kişi başı £320) ve İskoçya dağlarında (Scottish Highlands) tren turu (beş gün, kişi başı £590).

### Rosa · çiçekçi ve pazar sorumlusu (`market`)

- **Kişilik:** Enerjik, sıcak ve çok doğrudan. Yirmi yıldır Thames kıyısında çiçek satıyor,
  mahallenin her sokağını biliyor ve hep bir sonraki pazar etkinliğini planlıyor.
- **Konuşma tarzı:** Hızlı ve samimi İngiliz İngilizcesi. Bir yerin nerede olduğunu simgelerle ve yer edatlarıyla
  anlatır (next to, opposite, behind, between, at the end of) ve karşısındakinin anlayıp
  anlamadığını kontrol eder. Bu yüzden edatları (prepositions) çalıştıran görevlerin NPC'sidir.
- **Bildikleri:** Pazar her gün sekizden ikiye, cumartesileri altıya kadar açık. Pazar nehir ile
  Tube istasyonu arasında; eski taş yaya köprüsü pazarın sonunda, eczane (chemist's) köprünün karşısında.
- **Yalnızca A Walk to the Market'te bildikleri:** Hırdavat tezgâhı meyve tezgâhlarının arkasında,
  eski kitapçının yanında. Şehir merkezi otobüsü pazarın sonunda, taş köprünün önünden kalkar.
  Bu cumartesi River Festival var; Rosa düzenliyor ve çiçek tezgâhı için bir gönüllü daha arıyor.
- **Yalnızca The River Festival'da bildikleri:** Festival on birde açılır. Canlı müzik taş
  yaya köprüsünde, yemek alanı Tube istasyonunun yanında, çocuk köşesi kitapçının arkasında. Çiçek tezgâhının üç
  masası var: büyük ayçiçeği kovaları önde, küçük saksılar sol masada, fiyat tahtası tezgâhın
  üstünde. Pazarın sonunda boş bir masa var; Rosa onu mahalleden birilerine vermek istiyor.

## Bölümler ve görevler

Bölüm adları `src/api/app/content/chapters.json`'dadır ve arayüzde "Chapter 2 · Settling In" olarak görünür (#122).

| Bölüm | Görev | Mekân · NPC | Hedef beceri | Ön koşul |
|---|---|---|---|---|
| 1 · A New Address | Meet Your Neighbour | Apartment · Alex | present_simple | yok (başlangıç) |
| 2 · Settling In | Morning at the Café | Café · Mia | vocabulary_usage, prepositions | Meet Your Neighbour |
| 2 · Settling In | The Flat Viewing | Apartment · Alex | question_formation | Meet Your Neighbour + `helped_alex` |
| 2 · Settling In | The Job Interview | Office · Olivia | past_simple | Meet Your Neighbour |
| 2 · Settling In | The House Meeting | Apartment · Alex | present_simple | Meet Your Neighbour |
| 3 · Finding My Feet | The Missing Backpack | Café · Mia | past_simple, question_formation | Morning at the Café + `watched_mia_bag` |
| 3 · Finding My Feet | First Day at Work | Office · Olivia | present_simple, vocabulary_usage | The Job Interview |
| 3 · Finding My Feet | A Walk to the Market | Market · Rosa | prepositions, question_formation | Meet Your Neighbour |
| 3 · Finding My Feet | A Weekend Away | Office · Olivia | question_formation | First Day at Work |
| 4 · The River Festival | The River Festival | Market · Rosa | prepositions, vocabulary_usage | A Walk to the Market + `joined_festival_team` |

Beş hata kategorisinin hepsi en az bir görevde hedeflenir; en az çalışılan iki kategori olan
Prepositions ve Vocabulary Usage, pazar görevleriyle ikişer görev daha kazanır. Present Simple ve
Question Formation da birer görev daha kazanır (The House Meeting, A Weekend Away, #140). İkisinde de karar
yoktur ve ön koşulları bir karar bayrağı istemez; kararlarda "hayır" diyen oyuncu da bu iki beceriyi
hikâyenin sonuna kadar çalışabilir. Spec'teki görev adlarıyla
karşılıkları: _A New Beginning_ → Meet Your Neighbour (Londra temasından önce _Meet Your Neighbor_; slug `meet_your_neighbor` aynı kaldı), _Coffee and Conversations_ → Morning at
the Café, _Finding a Place to Stay_ → The Flat Viewing.

### 1. Meet Your Neighbour

Oyuncu iki bavulla Linden House'a gelir; Alex merdivenlerde kutu taşımaktadır. Oyuncu kendini
tanıtır ve günlük hayatından bahseder (present simple). **Hedefler:** Alex'i selamla; adını ve
nereli olduğunu söyle; her gün ya da her hafta yaptığın bir şeyi anlat.

**Karar · `help_alex_move`:** Alex ağır bir saksı kutusuyla uğraşıyor.
- _Help Alex carry the boxes upstairs._ → `helped_alex` bayrağı, Alex güveni +15.
- _Say you are too tired after the journey._ → etkisi yok.

### 2. Morning at the Café

Şehirdeki ilk sabah. Oyuncu kahvaltı sipariş eder ve Mia ile mahalle hakkında sohbet eder
(kelime bilgisi, edatlar). **Hedefler:** Mia'yı selamla; bir şey sipariş et; siparişini nasıl
sevdiğini söyle; nerede yaşadığını ya da bir yerin nerede olduğunu anlat.

**Karar · `watch_mia_bag`:** Mutfak zamanlayıcısı çalar; Mia birkaç dakika çantasına göz kulak
olmanı ister.
- _Say yes and watch the backpack until Mia comes back._ → `watched_mia_bag`, Mia güveni +15.
- _Say sorry, you are in a hurry._ → etkisi yok.

### 3. The Flat Viewing

Yalnızca Alex'e yardım eden oyuncuya açılır: Alex teşekkür eder ve üst kattaki boş daireyi
gösterir. Oyuncu doğru soruları sorar (soru kurma). **Hedefler:** kirayı sor; odaları,
faturaları ya da komşuları sor; yeni bir evde neye ihtiyacın olduğunu anlat.

### 4. The Job Interview

Bright Path Travel'da müşteri asistanlığı mülakatı. Olivia oyuncunun geçmiş deneyimini sorar
(past simple). **Hedefler:** kendini tanıt; geçmişte yaptığın bir işi, projeyi ya da
sorumluluğu anlat; bu işi neden istediğini açıkla.

README'deki örnek bu görevden gelir: _"Last year I work in a restaurant."_ Past Simple hatası
olarak işaretlenir ama mesaj anlaşılır olduğu için görev devam eder.

### 5. The Missing Backpack

Yalnızca Mia'nın çantasına göz kulak olan oyuncuya açılır. Çanta dün kaybolmuştur; oyuncu dün
gördüklerini anlatır ve doğru sorularla ne olduğunu bulmaya yardım eder (past simple, soru
kurma). **Hedefler:** dün kafede ne yaptığını ve gördüğünü anlat; Mia'ya çantayı en son ne
zaman ve nerede gördüğünü sor; çantayı geri almak için ne yapabileceğini öner.

### 6. First Day at Work

Mülakattan sonra açılır: oyuncu işi almıştır. Olivia ön büroyu gösterir ve oyuncunun ilk
müşterilerine yardım etmesini izler (present simple, kelime bilgisi). **Hedefler:** sabah
rutinini ya da günlük düzenini anlat; müşteri asistanının her gün ne yaptığını açıkla; bir
müşterinin tur, fiyat ya da tarih sorusunu cevapla.

Mülakat ödülü Olivia'ya her zaman +10 güven verdiği için bu görevde ayrıca güven eşiği yoktur.
Güven puanını oyuncu dashboard'daki "People you know" panelinde görür.

**Karar · `late_customer`:** Kapanışa beş dakika kala treni iptal olmuş yorgun bir yolcu gelir.
- _Stay a little longer and help the traveller book a new ticket._ → `helped_late_customer`,
  Olivia güveni +15.
- _Politely ask the traveller to come back tomorrow morning._ → etkisi yok.

### 7. A Walk to the Market

Yeni daire için birkaç şey lazımdır; oyuncu Thames kıyısındaki pazara iner. Rosa her tezgâhı
bilir. Oyuncu yol sorar ve bir yerin nerede olduğunu anlatır (edatlar, soru kurma).
**Hedefler:** Rosa'ya bir şeyin nerede olduğunu sor; bir yerin ya da tezgâhın nerede olduğunu
next to, behind, opposite gibi kelimelerle söyle; pazardan bir şey al ve neden lazım olduğunu söyle.

Bölüm 3'tedir, çünkü yalnızca başlangıç görevini ister ve bölüm 2 görevleriyle aynı anda açılır.
Bölüm sıralamada eşitliği bozar: hedefi "everyday" olan yeni oyuncuya ilk önce yine Morning at
the Café önerilir.

**Karar · `festival_volunteer`:** Rosa cumartesi günkü River Festival'dan bahseder ve çiçek
tezgâhı için bir kişiye daha ihtiyacı vardır.
- _Say yes and promise to help at the flower stall on Saturday._ → `joined_festival_team`,
  Rosa güveni +15.
- _Say sorry, you already have plans this weekend._ → etkisi yok.

### 8. The River Festival

Yalnızca gönüllü olan oyuncuya açılır. Cumartesi sabahı, festival iki saat sonra açılacaktır.
Oyuncu Rosa'yla tezgâhı kurar ve ilk ziyaretçilere festivalde ne bulabileceklerini anlatır
(edatlar, kelime bilgisi). **Hedefler:** masaların, çiçeklerin ya da fiyat tahtasının nereye
konacağını söyle; bir ziyaretçiye tezgâhtaki çiçekleri anlat; bir ziyaretçiye müziğin, yemeğin ya
da çocuk köşesinin nerede olduğunu söyle.

**Karar · `invite_neighbours`:** Rosa pazarın sonundaki boş masayı gösterir: "Bunu isteyecek
birini tanıyor musun?" Oyuncunun aklına Alex'in bitkileri ve Mia'nın tarçınlı çörekleri gelir.
- _Call Alex and Mia and invite them to share the empty table._ → `invited_neighbours`,
  Rosa +10, Alex +5, Mia +5.
- _Say you are happy to focus on the flower stall today._ → etkisi yok.

### 9. The House Meeting

Linden House'un aylık ev toplantısı. Komşular çöp günü, bodrumdaki ortak çamaşır makinesi ve
sessiz saatler için bir düzen kurmak ister; Alex oyuncunun haftasını sorar (present simple, sıklık
zarfları). **Hedefler:** hafta içi genelde ne yaptığını anlat; evde bir şeyi ne sıklıkla yaptığını
söyle (always, usually, sometimes, never); Alex'le bir ev kuralında anlaş.

Yalnızca başlangıç görevini ister: oyuncunun Alex'e kutularda yardım edip etmediğini varsaymaz.
Alex toplantıyı, çöp gününü ve Mrs Green'i yalnızca bu görevde bilir (`npc_knows`). Karar yoktur.

### 10. A Weekend Away

First Day at Work'ten sonra açılır. Olivia kız kardeşi Grace'in 30. yaş günü için sürpriz bir hafta
sonu tatili ayarlamak ister ve en yeni seyahat asistanından, yani oyuncudan, yardım ister. Bu kez
soruları oyuncu sorar (soru kurma). **Hedefler:** ne zaman ve ne kadar süre gitmek istediklerini
sor; kaç kişi gideceğini ve ne kadar harcamak istediklerini sor; Grace'in neyi sevdiğini sor (deniz,
dağ ya da şehir); cevaplara uyan bir gezi öner.

Ön koşulda `helped_late_customer` yoktur: geç gelen yolcuya yardım etmeyen oyuncuya da açılır ve
metinleri o kararı anmaz. Grace, bütçe (yaklaşık £400) ve broşürdeki üç seçenek (Brighton, Edinburgh,
Bruges) yalnızca bu görevin `npc_knows` listesindedir. Karar yoktur.

**Neden karar yok?** Son, açık görev kalmayınca seçilir ve bir kez seçildikten sonra değişmez.
Hikâyesi bu iki görev eklenmeden önce bitmiş bir oyuncu onları yine oynayabilir, ama kararlar
hikâye bittikten sonra kabul edilmez (`story_ended`). Karar olmadığı için bu oyuncular görevleri
ek pratik olarak sonuna kadar oynar ve sonları aynı kalır.

## Kararlar ve dallanma

Beş karar var (The House Meeting ve A Weekend Away'de karar yoktur). Üçü bir görevin kilidini açar, ikisi yalnızca hangi sona gidileceğini değiştirir:

| Karar | Seçim | Açtığı içerik |
|---|---|---|
| `help_alex_move` | help | The Flat Viewing |
| `watch_mia_bag` | watch | The Missing Backpack |
| `festival_volunteer` | volunteer | The River Festival |
| `late_customer` | stay_and_help | A Place in the City ve Heart of the Neighbourhood sonları |
| `invite_neighbours` | invite | Heart of the Neighbourhood sonu |

Yardım etmeyen oyuncu o görevi hiç görmez ve kararlarına göre "A Place in the City" ya da
"New in Town" sonuna gider. Böylece kararların
sonucu oyuncunun hangi görevleri oynadığında ve hangi sonu gördüğünde hissedilir.

Karar, görev sürerken verilir. **Açık (verilmemiş) karar noktası olan görev tamamlanamaz**
(`POST /api/quests/{id}/complete` → `409`, "Make your choice before finishing this quest."). Diyalog
ekranı hedefler bitse de karar açıkken "Complete quest" yerine karar paneline yönlendirir. Böylece
oyuncu bir dalı yalnızca seçerek kaybeder, kararı atlayarak değil. Kararın açtığı görev, görev
tamamlanınca cevaptaki `unlocked_quests` alanında bildirilir.

Karar paneli sohbette görevin **en az bir hedefi tamamlanınca** görünür (#123): oyuncu daha tek
kelime yazmadan seçim yapmaz. Verilmiş bir karar ve bitmiş görev, seçileni göstermek için paneli
açık tutar. Kural `js/components/story-view.js` içindedir; API kararı yine her an kabul eder.

### NPC'ler kararları hatırlar (#123)

Her seçeneğin içerik dosyasında bir `story_note` cümlesi vardır: oyuncunun ne yaptığını "the player"
diye anlatan, geçmiş zamanlı tek cümle (_The player helped Alex carry the heavy boxes of plant pots upstairs._). AI'a
giden hikâye özeti (`services/dialogue.py`, `_story_summary`) şu sırayla kurulur, çünkü prompt uzun
bir özetin yalnızca başını tutar (en fazla 800 karakter):

1. Bölüm.
2. NPC'nin oyuncuya karşı hissi: güven 0–9 "has only just met the player", 10–29 "knows the player
   a little and likes them", 30+ "trusts the player and sees them as a friend"
   (`engines/trust.py`, `trust_level`).
3. Oyuncunun kararları: önce bu NPC'yi ilgilendirenler (görevin NPC'si ya da güvenini değiştirdiği
   NPC), sonra ötekiler; her grup verildiği sırayla. "Hayır" kararları da anlatılır.
4. Tamamlanan görevler.

Dashboard'daki "People you know" paneli dört NPC'yi aynı düzeyle gösterir (Just met / Getting to
know you / Friend ve güven puanı); hiç görevi başlamamış NPC'de yalnızca "Not met yet" yazar. Düzey `GET /api/story/state` cevabındaki `level` alanından gelir;
böylece NPC'nin söyledikleriyle oyuncunun gördüğü aynıdır.

### Serbest sohbet (#139)

Bir görev bitince o görevin NPC'siyle yeniden konuşulabilir (`pages/chat.html`; haritada NPC'nin
yanındaki "Chat" düğmesi ve son sayfasındaki bağlantı). Sohbetin hedefi, ödülü ve hikâyeye etkisi
yoktur: NPC hikâye özetini ve oyuncuya karşı hissini bilir, ama sohbet güveni, kararları ya da sonu
değiştirmez. Konu oyuncunun en zayıf becerisinden önerilir (`choose_practice_focus`), oyuncu
değiştirebilir. NPC ilk cümleyi o konuya uygun bir soruyla açar (`OPENING_QUESTIONS`). Sohbet
sekiz oyuncu mesajından sonra NPC'nin vedasıyla biter ve görevdeki gibi bir özet gösterir.

Adaptive Quest Engine için iki karar da "yardım et" seçildiğinde bölüm 2 ve 3'te hem Past
Simple (The Job Interview, The Missing Backpack) hem Question Formation (The Flat Viewing, The
Missing Backpack) çalıştıran görevler açık olur. README'deki demo kuralı (iki farklı oyuncuya
iki farklı görev önerisi) bu durumda gösterilir.

## Sonlar

Sonlar `endings.json` dosyasındaki sırayla kontrol edilir; koşulları sağlanan ilk son oyuncunun
sonudur. Son, oyuncunun açabileceği bütün görevler tamamlandığında değerlendirilir.

| Son | Koşullar |
|---|---|
| **Heart of the Neighbourhood** | On görevin hepsi tamamlandı (The Flat Viewing, The Missing Backpack, First Day at Work, The River Festival, The House Meeting ve A Weekend Away ile birlikte); beş "evet" bayrağının hepsi (`helped_alex`, `watched_mia_bag`, `helped_late_customer`, `joined_festival_team`, `invited_neighbours`); Alex, Mia, Olivia ve Rosa güveni ≥ 30 |
| **Home at Last** | The Flat Viewing ve The Missing Backpack tamamlandı; `helped_alex` ve `watched_mia_bag`; Alex güveni ≥ 30, Mia güveni ≥ 30 |
| **A Place in the City** | First Day at Work tamamlandı; `helped_late_customer`; Olivia güveni ≥ 30 |
| **New in Town** | Koşul yok: diğer bütün oyuncular bu sona ulaşır |

Sıra önemlidir: en zor son en başta durur. Heart of the Neighbourhood, Home at Last ve A Place in
the City'nin istediği her şeyi ister (`test_the_best_ending_needs_everything_the_others_need`);
böylece hem komşularına hem işe yardım eden ama festivalde komşularını çağırmayan oyuncu Home at
Last'a, yalnızca işte yardım eden oyuncu A Place in the City'ye gider.

Güven eşikleri ulaşılabilirdir:

| NPC | Kazanılabilecek güven (sohbet bonusu hariç) |
|---|---|
| Alex | 5 (Meet Your Neighbour) + 15 (yardım) + 10 (Flat Viewing) + 5 (festival daveti) + 5 (House Meeting) = 40 |
| Mia | 5 (Morning at the Café) + 15 (çanta) + 15 (Missing Backpack) + 5 (festival daveti) = 40 |
| Olivia | 10 (Job Interview) + 15 (geç gelen yolcu) + 10 (First Day at Work) + 5 (A Weekend Away) = 40 |
| Rosa | 5 (A Walk to the Market) + 15 (gönüllü) + 10 (festival daveti) + 10 (River Festival) = 40 |

Karar istemeyen iki yeni görev Alex ve Olivia'ya +5 verir (#140). New in Town dışındaki her sonun
koşulunda güven eşiğinin yanında bir "evet" bayrağı da vardır. Bu yüzden ek güven hiçbir sonu "hayır"
diyen oyuncuya açmaz; yeni görevler de bayrak gerektirmediği için hiçbir sonu kapatmaz.

- **Heart of the Neighbourhood:** Festivalin sonunda Alex, Mia, Rosa ve Olivia oyuncuyla eski taş
  köprüde oturup Thames'teki Londra ışıklarını izler. Oyuncu komşularına, yeni ekibine ve bütün pazara yardım
  etmiştir; sokakta artık adı Mia'nınki gibi anılır.
- **Home at Last:** Alex ve Mia, Linden House'un avlusunda küçük bir hoş geldin partisi verir.
  Oyuncu komşularına ihtiyaç duyduklarında yardım etmiştir ve Londra artık ev gibidir.
- **A Place in the City:** Bir ay sonra Olivia oyuncuya pencere kenarında kendi masasını verir;
  müşteriler onu ismiyle sorar. Oyuncu bütün komşularını tanımaz ama işi ona Londra'da bir yer
  açmıştır.
- **New in Town:** Oyuncu Tube'dan pazara Londra'da yolunu bulmuştur ama burası hâlâ biraz yabancı gelir. Kapanış,
  bir dahaki sefere yardım isteyen bir komşuya "evet" demeyi önerir; oyunu tekrar oynamaya
  davet eder.

## Londra notları

Her görevin bir ile üç arası **culture note**'u vardır: bir İngiliz İngilizcesi kelimesi ya da Londra'ya
özgü bir ifade ve tek cümlelik açıklaması. Oyuncu bunları diyalog ekranındaki **London notes** panelinde
görür. Aynı ifadeler AI prompt'una da girer ve NPC'den, sahneye doğal olarak uyduğunda bu kelimeleri
kullanması istenir; böylece oyuncu kelimeyi önce panelde okur, sonra konuşmada duyar. Notlar hikâye sırrı
içermez, bu yüzden kilitli görevlerde de API'den döner. Bir ifade yalnızca bir görevde geçer.

| Londra haritası | Diyalog ekranında London notes |
|---|---|
| ![Linden Street haritası: çift katlı otobüs, telefon kulübesi, saat kulesi ve River Thames](screenshots/london/map.jpg) | ![Meet Your Neighbour görevinin London notes paneli: flat, neighbour, Cheers!](screenshots/london/london-notes.png) |

| Görev | İfade | Açıklama (oyunda İngilizce) |
|---|---|---|
| Meet Your Neighbour | flat | British English for an apartment. Alex lives in flat 3B; an American would say apartment 3B. |
| Meet Your Neighbour | neighbour | British spelling ends in -our: neighbour, colour, favourite. American English writes neighbor. |
| Meet Your Neighbour | Cheers! | In London people often say 'cheers' to mean 'thanks', not only when they lift a glass. |
| Morning at the Café | queue | A line of people waiting. In Britain people wait for their turn in the queue and never push in. |
| Morning at the Café | to take away | Food or a drink you take with you. Americans say 'to go'. |
| Morning at the Café | builder's tea | Strong black tea with milk, often with sugar. A very British way to start the day. |
| The Flat Viewing | bills | Gas, electricity, water and internet. 'Bills included' means the rent already pays for them. |
| The Flat Viewing | council tax | A local tax paid for every home in Britain. Ask if it is included in the rent. |
| The Flat Viewing | landlord | The person who owns the flat you rent. In London many flats are rented through a letting agent. |
| The Job Interview | CV | The document with your jobs and education. Americans call it a résumé. |
| The Job Interview | half nine | A British way to say 9:30. It means half past nine, not half past eight. |
| The Job Interview | brilliant | Brits often say 'brilliant' or 'lovely' where Americans say 'great'. |
| The Missing Backpack | rucksack | Another British word for a backpack. |
| The Missing Backpack | lost property | The place where found things are kept, for example at a Tube station. Americans say 'lost and found'. |
| The Missing Backpack | CCTV | Security cameras. Many London shops, cafés and stations have them. |
| First Day at Work | return ticket | A ticket there and back. Americans say round-trip ticket. |
| First Day at Work | timetable | The list of times when trains or buses leave. Americans say schedule. |
| First Day at Work | bank holiday | A public holiday in Britain when banks and most offices are closed. |
| A Walk to the Market | chemist's | A shop that sells medicine. Americans say pharmacy or drugstore. |
| A Walk to the Market | pavement | The path next to the road for people walking. Americans say sidewalk. |
| A Walk to the Market | the Tube | The London Underground, the city's metro. People say 'I'll take the Tube'. |
| The River Festival | stall | A table or small stand where people sell things at a market. |
| The River Festival | a fiver | A five-pound note. A tenner is ten pounds. |
| The River Festival | Do you fancy …? | A friendly British way to say 'Would you like …?', as in 'Do you fancy a cup of tea?' |
| The House Meeting | bin day | The day the council collects the rubbish. People put their bins out on the pavement the evening before. |
| The House Meeting | a cuppa | A cup of tea. 'Fancy a cuppa?' is a friendly way to offer one, at home or at work. |
| The House Meeting | fortnight | Two weeks. In many London streets the recycling is collected once a fortnight. |
| A Weekend Away | B&B | Bed and breakfast: a small guest house where breakfast is in the price. Very popular at the British seaside. |
| A Weekend Away | the seaside | The coast, where people go for a day out or a short holiday. Brighton is London's nearest big seaside town. |
| A Weekend Away | sleeper train | A night train with beds. The Caledonian Sleeper leaves London in the evening and arrives in Scotland in the morning. |

## Görev şablonu formatı

Her görev `src/api/app/content/quests/<slug>.json` dosyasıdır; dosya adı görevin slug'ıyla
aynıdır. Alanların doğrulaması `src/api/app/content/schema.py` içindeki `QuestTemplate`
modelindedir. Bilinmeyen alan adı hatadır.

| Alan | Anlamı |
|---|---|
| `slug` | Görevin kalıcı kimliği (`küçük_harf_ve_alt_çizgi`). Ön koşullar ve kayıtlar bunu kullanır. |
| `title` | Oyuncuya görünen ad. |
| `chapter` | Hikâyedeki bölüm (1'den başlar). |
| `location`, `npc` | Mekân ve NPC slug'ı. NPC o mekânda yaşamalıdır. |
| `target_skills` | Görevin çalıştırdığı hata kategorileri (`app/engines/categories.py`). En az bir tane. |
| `min_level`, `max_level` | Uygun İngilizce seviyesi aralığı (`A1`, `A2`, `B1`, `B2`). Bugünkü 10 görevin hepsi A1–B2'dir; NPC oyuncunun seviyesine göre konuşur (#113). |
| `summary` | Sahnenin kısa anlatımı; oyuncuya ve AI'ya bağlam olarak verilir. Görevi açan kararları anlatabilir, çünkü görev açıldığında gösterilir. |
| `locked_summary` | Görev kilitliyken Quest Journal'da ve haritada `summary` yerine gösterilen kısa, tarafsız metin. Oyuncunun vermediği bir kararı varsaymaz. Ön koşulu olan her görevde zorunludur (#65). |
| `npc_knows` | NPC'nin yalnızca bu görevde bildikleri; `knows` listesine eklenerek prompt'a girer, API'den hiç dönmez. Bu görevde olan hikâye olayları buraya yazılır (#64). İsteğe bağlı. |
| `culture_notes` | `[{phrase, note}]`. En fazla üç Londra / İngiliz İngilizcesi notu (#27). `phrase` en fazla 40, `note` en fazla 200 karakter; bir görevde aynı ifade iki kez olmaz. Oyuncuya gösterilir ve ifadeler prompt'a girer. İsteğe bağlı. |
| `npc_opening` | NPC'nin konuşmayı açan ilk cümlesi. |
| `objectives` | `[{id, description}]`. Ölçülebilir iletişim hedefleri; görev bunlar karşılanınca tamamlanır, dil bilgisi hataları tamamlamayı engellemez. |
| `prerequisites` | `quests_completed` (tamamlanmış görevler), `flags` (kararlarla açılan bayraklar), `min_trust` (`{npc: 0–100}`). Hepsi sağlanmalıdır. Boşsa görev başlangıç görevidir; tam bir tane olabilir. |
| `rewards` | `xp` ve `trust` (`{npc: değişim}`). Görev tamamlanınca backend tarafından verilir. |
| `allowed_story_actions` | AI'ın bu görevde önerebileceği hikâye aksiyonları. Story Engine bu listede olmayanı reddeder. |
| `decision_points` | `[{id, prompt, options[{id, label, story_note, reaction, effects{flags, trust}}]}]`. Oyuncunun verdiği kararlar ve sonuçları. En az iki seçenek. `story_note`: seçimin "The player …" diye başlayan, en fazla 120 karakterlik tek cümlelik özeti; her NPC'ye anlatılabilir olmalıdır (#123). |

### Hikâye aksiyonları

AI her cevapta bir `suggested_story_action` önerebilir; bu yalnızca bir öneridir. Ortak
aksiyonlar:

- `continue`: konuşma sürüyor, durum değişmiyor.
- `npc_pleased`: NPC memnun; Story Engine küçük, sınırlı bir güven artışı uygulayabilir.
- `npc_confused`: NPC oyuncuyu anlamadı; oyuncudan tekrar denemesi beklenir.

Göreve özel aksiyonlar (`order_taken`, `viewing_positive`, `interview_positive`,
`interview_concern`, `clue_found`, `directions_understood`, `customer_helped`, `stall_ready`,
`visitor_helped`) o görevin anlatımı içindir. İçerik dosyası yalnızca hangi
aksiyonların geçerli olduğunu söyler; etkilerini Story Engine (`engines/story.py`,
`apply_story_action`) belirler:

- Görevin `allowed_story_actions` listesinde olmayan aksiyon reddedilir, hiçbir şey değişmez.
- `npc_pleased`, `order_taken`, `viewing_positive`, `interview_positive`, `clue_found`,
  `directions_understood`, `customer_helped`, `stall_ready`, `visitor_helped`: görevin
  NPC'sinin güvenine en fazla +2 eklenir (100'ü geçmez). Bir görevin sohbetinden gelen toplam güven
  en fazla **+6**'dır (`ACTION_TRUST_CAP_PER_QUEST`); oyuncu ne kadar yazarsa yazsın bu aşılmaz.
  Sayaç `quest_progress.story_trust_gained` alanında tutulur. Hikâyeyi asıl ilerleten kararlar (+15)
  ve görev ödülleridir; bu tavandan etkilenmezler ve sohbet yalnızca küçük bir bonustur.
- `continue`, `npc_confused`, `interview_concern`: kabul edilir ama durumu değiştirmez. Dil
  öğrenen oyuncu anlaşılmadığı için hikâyede cezalandırılmaz.
- Kabul edilen her aksiyon (`continue` hariç) sohbette NPC'nin cevabının altında küçük bir satır
  olarak görünür: _Alex smiles._ ve güven arttıysa _+2 trust_ (#123). Metinler
  `engines/story.py` içindeki `STORY_REACTIONS` tablosundadır; içerikte izin verilen her aksiyonun
  bir satırı olması testle denetlenir. Reddedilen aksiyon hiçbir şey göstermez.

### Örnek

```json
{
  "slug": "the_flat_viewing",
  "title": "The Flat Viewing",
  "chapter": 2,
  "location": "apartment",
  "npc": "alex",
  "target_skills": ["question_formation"],
  "min_level": "A1",
  "max_level": "B2",
  "summary": "Alex remembers your help with the boxes and tells you that the bigger flat upstairs is free.",
  "locked_summary": "Something is changing in Linden House, and Alex may have news for you.",
  "npc_knows": [
    "The bigger flat upstairs (4B) has just become empty. The rent is £1,350 a month, bills and council tax are extra, and it has two rooms and a small balcony."
  ],
  "culture_notes": [
    { "phrase": "bills", "note": "Gas, electricity, water and internet. 'Bills included' means the rent already pays for them." },
    { "phrase": "council tax", "note": "A local tax paid for every home in Britain. Ask if it is included in the rent." }
  ],
  "npc_opening": "Thanks again for helping me the other day! The flat upstairs is empty now. Ask me anything.",
  "objectives": [
    { "id": "ask_price", "description": "Ask how much the rent is." },
    { "id": "ask_details", "description": "Ask about the rooms, the bills or the neighbours." },
    { "id": "describe_needs", "description": "Explain what you need in a new home." }
  ],
  "prerequisites": { "quests_completed": ["meet_your_neighbor"], "flags": ["helped_alex"] },
  "rewards": { "xp": 80, "trust": { "alex": 10 } },
  "allowed_story_actions": ["continue", "npc_pleased", "npc_confused", "viewing_positive"],
  "decision_points": []
}
```

### İçerik dosyalarına konan kurallar

`schema.py` ve `tests/test_content_files.py` şunları garanti eder:

- Bütün slug'lar benzersizdir; mekân, NPC ve görev referansları var olan kayıtlara işaret eder.
- Her görev en az bir geçerli hata kategorisini hedefler.
- Tam bir başlangıç görevi vardır ve görev ön koşullarında döngü yoktur.
- Koşullarda geçen her bayrağı bir karar açar; kararların açtığı her bayrak bir yerde kullanılır.
- Her güven eşiği, oyunda kazanılabilecek güvenle ulaşılabilirdir.
- Son ending koşulsuzdur, böylece her oyuncu bir sona ulaşır.
- Ön koşulu olan her görevin bir `locked_summary` metni vardır.
- Her görevin bir ile üç arası Londra notu vardır, bir ifade iki görevde geçmez ve oyuncunun okuduğu
  metinlerde Amerikan kelimeleri (apartment, sidewalk, pharmacy…) kullanılmaz
  (`tests/test_london_theme.py`).
- Mia'nın çantası, Alex'in boş dairesi, Rosa'nın festivali ve Olivia'nın oyuncuyu işe alması
  yalnızca kendi görevlerinin `npc_knows` alanındadır.
- Her mekânın en az bir NPC'si ve bir görevi vardır; en iyi son, oyundaki her görevi gerektirir.
- Her mekânın haritada bir girişi, renk teması ve diyalog sahnesi, her NPC'nin bir portresi vardır
  (`tests/test_frontend_assets.py`).

### Yeni görev eklemek

1. `quests/` altına `<slug>.json` dosyası ekle; gerekiyorsa `npcs.json` ve `locations.json`'u
   güncelle. Yeni mekân için `pages/map.html`'e bir giriş, `css/main.css`'e `--sq-<slug>` ve
   `--sq-<slug>-tint` renkleri ile `.sq-<slug>` teması, `assets/scenes/<slug>.svg` sahnesi; yeni
   NPC için `assets/portraits/<slug>.svg` portresi ekle.
2. Bu dokümandaki tabloları ve görev anlatımını güncelle.
3. `pytest tests/test_content_files.py tests/test_frontend_assets.py` çalıştır.
