# Demo senaryosu

Sunumda gösterilecek senaryo: iki oyuncu aynı başlangıç görevini oynar. Biri **Past Simple**'da,
diğeri **Question Formation**'da hata yapar. Sistem bu farkı ilk görevden sonra fark eder ve iki
oyuncuya farklı görevler önerir. Mia'nın çantasıyla ilgili farklı kararları da onları iki farklı
hikâye sonuna götürür.

Senaryo gerçek AI (Gemini) ile iki kez baştan sona oynandı. İki oynanışta da öneri sırası ve sonlar
birebir aynı çıktı (bkz. [Gerçek AI ile oynanış](#gerçek-ai-ile-oynanış)).

> **Not:** Ekran görüntüleri ve [gerçek AI oynanışları](#gerçek-ai-ile-oynanış), Riverside Market
> eklenmeden önceki beş görevlik sürümle kaydedildi. Bugün iki oyuncunun önüne ayrıca **A Walk to
> the Market** ve **First Day at Work** de çıkar; hikâye bunlar da oynandıktan sonra biter. Bu iki
> görevin mesajları ve kararları [5. bölümdedir](#5-riverside-market-sonrası-iki-yeni-görev); karar
> istemeyen **The House Meeting** ve **A Weekend Away** [6. bölümdedir](#6-karar-istemeyen-iki-görev-the-house-meeting-ve-a-weekend-away). Ayşe
> bu görevlerde "hayır" derse yine **Home at Last**'a, Burak yalnızca işte yardım ederse **A Place
> in the City**'ye ulaşır. Sonların kuralları: [story-bible.md](story-bible.md#sonlar).
>
> Kayıtlar Londra temasından (#27) önce alındı. O sürümde şehrin adı geçmiyordu, ilk görevin adı
> _Meet Your Neighbor_ idi ve diyalog ekranında **London notes** paneli yoktu. Görevler, kararlar ve
> sonlar aynı kaldı; değişen yalnızca metinlerdir (Londra, İngiliz İngilizcesi, sterlin).

## Hazır demo oyuncuları (tek tıkla giriş)

Yeni bir hesapta haritada tek yer açıktır. Oyunun geri kalanını birkaç dakikada göstermek için
hikâyenin üç farklı noktasında duran üç hazır oyuncu var:

| Oyuncu | Durum | Ne gösterilir |
|---|---|---|
| Elif · New player | Hiçbir görev oynanmadı | Karşılama, ilk görev rehberi, kilitli harita ve kilit nedenleri |
| Ayşe · Halfway through | 3 görev bitti, 4. görev (_A Walk to the Market_) yarım | Açık harita, görev günlüğü, Past Simple zayıflığı, rozetler, yarım kalan sohbet |
| Burak · Story finished | 10 görevin hepsi bitti | Hikâyenin sonu (_Heart of the Neighbourhood_), seçimler, öğrenme raporu, 6 rozet |

Kurulum:

1. `.env` içine `DEMO_MODE=true` yazın ve API'yi yeniden başlatın (`docker compose up -d api`). Eksik
   oyuncular açılışta kendiliğinden kurulur, var olanlara dokunulmaz.
2. Ana sayfada, giriş ve kayıt sayfalarında **Demo players** bölümü çıkar. Bir oyuncuya tıklamak, şifre sormadan o
   oyuncu olarak oyunu açar. **Log out** yeniden bu listeye döner.

Sunumdan önce ya da bir şey ters giderse şu komut üç hesabı sıfırdan kurar, denerken oynananlar silinir:

```bash
docker compose exec api python -m scripts.seed_demo_players
```

Oyuncular gerçek oyun servisleriyle oynatılır (XP, seviye, beceri puanları,
güven, rozetler ve son motorlar tarafından hesaplanır). Yalnızca NPC cevapları önceden yazılıdır, yani
kurulum AI'a hiç istek atmaz. Oyuncuların şifresi rastgeledir ve hiçbir yerde gösterilmez.

> `DEMO_MODE` yalnızca sunum bilgisayarında açılmalı: açıkken siteye gelen herkes bu
> oyuncularla girebilir. `ENVIRONMENT=production` iken her durumda kapalıdır.

## Hazırlık

1. `.env` içinde `AI_PROVIDER=gemini` ve `AI_API_KEY` dolu olmalı (README, "Kurulum ve Çalıştırma").
2. `docker compose up --build`, ardından <http://localhost:8000>.
3. İki ayrı tarayıcı penceresi açın (biri gizli pencere olabilir) ve iki hesap oluşturun.
4. Karakterleri aynı seviye ve hedefle oluşturun, böylece aradaki tek fark yazılan mesajlar olur:

| | Ayşe | Burak |
|---|---|---|
| Seviye | B1 | B1 |
| Öğrenme hedefi | Everyday conversation | Everyday conversation |
| Zorlandığı yapı | Past Simple (`Yesterday I go…`) | Question Formation (`Where you live?`) |
| Alex'in kutuları | Yardım eder | Yardım eder |
| Mia'nın çantası | Göz kulak olur | "Acelem var" der |
| Rosa'nın festivali | "Planım var" der | "Planım var" der |
| Geç gelen yolcu | "Yarın gelin" der | "Yarın gelin" der |
| Ulaştığı son | **Home at Last** | **New in Town** |

> Diyalog ekranında oyuncu başına dakikada en fazla 10 mesaj gönderilebilir. Normal hızda yazarken bu
> sınıra takılmazsınız.

## 1. Ortak başlangıç: Meet Your Neighbour

İki oyuncuya da ilk olarak aynı görev önerilir: _"It continues your story and practises Present
Simple."_ Haritadan **Linden House**'a girin. Sağdaki **Your choice** panelinde Alex'e yardım etmeyi
seçin (_"Help Alex carry the boxes upstairs."_).

| # | Ayşe yazar | Burak yazar |
|---|---|---|
| 1 | Hi Alex! Nice to meet you. I'm Ayşe and I am from Izmir, in Turkey. | Hello Alex! My name is Burak and I come from Ankara. |
| 2 | Yesterday I **arrive** in the city and I **sleep** very late. Every morning I usually go running in the park. | **Where you work?** I usually work from home every day. |
| 3 | Last week I **pack** all my boxes alone, so I know how heavy they are! | **How long you live here?** I go to the gym every Saturday. |

Beklenen: üç hedef de tamamlanır (`greet`, `introduce_yourself`, `describe_routine`). Ayşe'nin
mesajlarında 3 Past Simple düzeltmesi (_arrive → arrived, sleep → slept, pack → packed_), Burak'ın
mesajlarında 2 Question Formation düzeltmesi (_Where do you work?_, _How long have you lived here?_)
çıkar. Mesajlar anlaşıldığı için görev başarısız sayılmaz. Görevi tamamlayın (+50 XP).

| Ayşe: Past Simple düzeltmeleri | Burak: Question Formation düzeltmeleri |
|---|---|
| ![Ayşe'nin ilk diyaloğu ve Past Simple düzeltmeleri](screenshots/demo/01-ayse-dialogue-past-simple.png) | ![Burak'ın ilk diyaloğu ve Question Formation düzeltmeleri](screenshots/demo/02-burak-dialogue-question-formation.png) |

## 2. Ayrışma: farklı öneriler

Görevden sonra iki oyuncu da **Dashboard**'a dönsün. Bu, sunumun ana anı:

| Ayşe | Burak |
|---|---|
| **The Job Interview** | **The Flat Viewing** |
| _"It practises Past Simple, your weakest skill right now."_ | _"It practises Question Formation, your weakest skill right now. Alex already trusts you."_ |

#120'den beri gerekçenin ardından oyuncunun o becerideki son hatası da gelir (_Last time you wrote "…".
Better: "…"._); ekran görüntüleri bundan öncedir.

İki oyuncunun önünde aynı görevler açıktır. Seçimi yalnızca Learning Engine'in bulduğu zayıf beceri
belirler ([quest-engine.md](quest-engine.md), "Puanlama"). Aynı açıklama **Quest Journal**'da da
görünür.

| Ayşe | Burak |
|---|---|
| ![Ayşe'nin dashboard'u: The Job Interview önerisi](screenshots/demo/03-ayse-dashboard-job-interview.png) | ![Burak'ın dashboard'u: The Flat Viewing önerisi](screenshots/demo/04-burak-dashboard-flat-viewing.png) |

## 3. Ayşe'nin yolu → Home at Last

Ayşe her zaman önerilen görevi oynar. Sıra: The Job Interview → The Flat Viewing → Morning at the
Café → The Missing Backpack.

**The Job Interview** (Bright Path Travel, Olivia)

1. Hello, I'm Ayşe. I am a university student from Izmir and I love travelling.
2. Last summer I **work** in a hotel in Bodrum. I **help** tourists and I **answer** the phone every day.
3. I want to work at Bright Path Travel because I love helping people plan their trips.

**The Flat Viewing** (Linden House, Alex). Öneri: _"It continues your story and practises Question
Formation. Alex already trusts you."_

1. How much is the rent for the flat?
2. How many rooms does it have? Are the bills included?
3. I need a quiet room for my work and a small kitchen. Last year I **live** in a very noisy flat.

**Morning at the Café** (Corner Café, Mia). **Your choice** panelinde Mia'nın çantasına göz kulak
olmayı seçin (_"Say yes and watch the backpack until Mia comes back."_).

1. Good morning, Mia! Can I have a cappuccino and a cheese sandwich, please?
2. With milk but no sugar, please. Yesterday I **drink** too much sugar at the station.
3. I live in Linden House, next to your café. Last night I **see** your lights from my window.

**The Missing Backpack** (Corner Café, Mia). Bu görev yalnızca çantaya göz kulak olan oyuncuya açılır.
Öneri: _"It practises Past Simple, a mistake you keep making. Mia already trusts you."_

1. Yesterday afternoon I **sit** at the table near the window and I **drink** a coffee. I **see** a man with a big red bag next to the counter.
2. When did you last see your backpack? Where was it exactly?
3. I think you should call the police and ask the shop next door for their camera video.

Sonuç: beş görevin hepsi tamamlanır; Ayşe 410 XP ile 5. seviyeye ulaşır. Riverside Market'teki iki
görev de ([5. bölüm](#5-riverside-market-sonrası-iki-yeni-görev)) oynanınca hikâye **Home at Last** ile biter. Learning Progress ekranında Past Simple "a mistake you keep making" olarak işaretlidir.

## 4. Burak'ın yolu → New in Town

Sıra: The Flat Viewing → Morning at the Café → The Job Interview.

**The Flat Viewing**

1. **How much the rent is** for this flat?
2. **How many rooms it has? The bills are included?**
3. I need a quiet place because I work from home. Last year I lived in a small flat near the station.

**Morning at the Café**. **Your choice** panelinde _"Say sorry, you are in a hurry."_ seçin.

1. Good morning, Mia! I would like a black tea and a croissant, please.
2. Strong tea with no sugar, please. **What time you open** every day?
3. I live in Linden House, next to the café. **Where you buy** your coffee beans?

**The Job Interview**

1. Hello, my name is Burak. I am a software developer from Ankara.
2. Last year I worked at a small travel agency. I organised trips for students and answered customer emails.
3. I want to work here because I enjoy travel and I like helping customers.

Sonuç: Burak çantaya göz kulak olmadığı için **The Missing Backpack** hiç açılmaz. Quest Journal'da
kilit nedeni şöyle görünür: _"Your choice in Morning at the Café took the story another way, so this
quest stays closed."_ Dört görevden sonra Burak 290 XP ile 4. seviyededir. Riverside Market'teki iki
görev de ([5. bölüm](#5-riverside-market-sonrası-iki-yeni-görev)) oynanınca hikâye **New in Town** ile biter.

## 5. Riverside Market sonrası: iki yeni görev

İki oyuncu da kendi yolunu bitirdikten sonra bu iki görevi oynar ve iki kararda da "hayır" der. Böylece
sonları değişmez: hiçbiri festival ekibine katılmadığı için **The River Festival** açılmaz, ve ikisi
de geç gelen yolcuya yardım etmediği için **A Place in the City** şartı (`helped_late_customer`)
sağlanmaz. Mesajlar her oyuncunun zorlandığı yapıyı korur.

**A Walk to the Market** (Riverside Market, Rosa). **Your choice** panelinde _"Say sorry, you
already have plans this weekend."_ seçin.

| # | Ayşe yazar | Burak yazar |
|---|---|---|
| 1 | Hello Rosa! Where can I find a light bulb? Yesterday the light in my kitchen **stop** working. | Hi Rosa! **Where I can find** a hook for my wall? |
| 2 | So the hardware stall is behind the fruit stalls, next to the old book stall. Thank you! | OK, the hardware stall is behind the fruit stalls, next to the old book stall. **Where the bus stop is?** |
| 3 | I would like two light bulbs, please. Last night I **cook** my dinner in the dark! | I would like two hooks, please, because I need them for my coats. **How much they cost?** |

**First Day at Work** (Bright Path Travel, Olivia). **Your choice** panelinde _"Politely ask the
traveller to come back tomorrow morning."_ seçin.

| # | Ayşe yazar | Burak yazar |
|---|---|---|
| 1 | Every morning I wake up at seven, I drink a cup of tea and I take the bus to work. | Every morning I get up at eight, I make a coffee and I read the news before work. |
| 2 | A customer assistant checks the emails, prints the tickets and answers the phone. Yesterday I **practise** this with my sister. | A customer assistant checks the emails, prints the tickets and answers the phone. **What time the office opens?** |
| 3 | The weekend in Lisbon is two nights and it costs £320 per person. Last month my friend **go** there and she **love** it. | The train tour of the Scottish Highlands is five days and it costs £590 per person. **When you want** to travel? |

Bu iki görevden sonra iki oyuncunun önünde, karar istemeyen iki görev daha kalır
([6. bölüm](#6-karar-istemeyen-iki-görev-the-house-meeting-ve-a-weekend-away)).
1 Aralık 2026'da gerçek Gemini ile `scripts/measure_demo_cost.py --live` üzerinden oynandı: 39 mesajın
hepsi anlaşıldı, her görevin bütün hedefleri üç mesajla tamamlandı ve iki son da beklendiği gibi çıktı
([ölçüm](evaluation/results.md#bir-demo-oturumunun-istek-sayısı-ve-maliyeti), #24). Bu iki görevin
ekran görüntüsü henüz yok.

## 6. Karar istemeyen iki görev: The House Meeting ve A Weekend Away

Bu iki görev (#140) her yolda açılır: The House Meeting ilk görevden, A Weekend Away First Day at
Work'ten sonra. İçlerinde karar yoktur, bu yüzden sonları değiştirmezler. Kararlarda "hayır" diyen
oyuncu da Present Simple ve Question Formation'ı ayrıca çalışabilir. İki oyuncu da onları en sona
bırakır.

**The House Meeting** (Linden House, Alex). Haftalık düzen, "how often" ve bir ev kuralı.

| # | Ayşe yazar | Burak yazar |
|---|---|---|
| 1 | I usually leave home at half past eight and I come back at six. Yesterday I **miss** my bus! | I usually leave home at eight and I take the bus to London Bridge. |
| 2 | I always do my washing on Saturday morning, and I never play music after ten. | I always do my washing on Sunday. **When you do** your washing? |
| 3 | OK, the bins go out on Wednesday evening. Last week I **forget** them, sorry! | OK, the bins go out on Wednesday evening. **What time start** the quiet hours? |

**A Weekend Away** (Bright Path Travel, Olivia). Oyuncu soruları sorar, Olivia her soruya yalnızca o sorunun cevabını verir; dört hedef olduğu için bu görev dört mesajdır.

| # | Ayşe yazar | Burak yazar |
|---|---|---|
| 1 | When does your sister want to travel, and how long can she stay? | **When your sister wants** to travel? And how long can she stay? |
| 2 | How many people are going? How much do you want to spend? | How many people are going? **How much you want** to spend? |
| 3 | What does Grace like? Does she prefer the sea or a big city? | **What Grace likes?** **She prefers** the sea or a city? |
| 4 | Then I suggest Brighton. Last year I **visit** it and I **love** the seaside. | I think Brighton is perfect: the train takes one hour and there is a nice B&B. |

Sonuç: Ayşe dokuz görevden sonra **Home at Last**'a, Burak sekiz görevden sonra **New in Town**'a ulaşır.
Bir oyuncunun hikâyesi bu iki görev eklenmeden önce bittiyse, sonu aynı kalır; yeni görevleri ek
pratik olarak oynayabilir.

22 Aralık 2026'da gerçek Gemini ile `scripts/measure_demo_cost.py --live` üzerinden oynandı: 53 mesajın
hepsi anlaşıldı, iki görevin bütün hedefleri tamamlandı ve iki son da beklendiği gibi çıktı
([ölçüm](evaluation/results.md#bir-demo-oturumunun-istek-sayısı-ve-maliyeti)). İlk denemede A Weekend
Away üç mesajda bitmedi; nedeni ve düzeltmesi ölçüm sayfasındadır.

## 7. Gösterilecek farklar

| | Ayşe | Burak |
|---|---|---|
| İlk görevden sonraki öneri | The Job Interview | The Flat Viewing |
| Oynanan görevler | 9 (5 + Riverside Market'teki 2 + karar istemeyen 2) | 8 (4 + Riverside Market'teki 2 + karar istemeyen 2) |
| En zayıf beceri (Learning Progress) | Past Simple (37/100, tekrar eden hata) | Question Formation (8/100, tekrar eden hata) |
| Son | Home at Last | New in Town |

| Ayşe – Learning Progress | Burak – Learning Progress |
|---|---|
| ![Ayşe'nin gelişim ekranı](screenshots/demo/05-ayse-progress.png) | ![Burak'ın gelişim ekranı](screenshots/demo/06-burak-progress.png) |

| Ayşe – Home at Last | Burak – New in Town |
|---|---|
| ![Ayşe'nin sonu: Home at Last](screenshots/demo/08-ayse-ending-home-at-last.png) | ![Burak'ın sonu: New in Town](screenshots/demo/09-burak-ending-new-in-town.png) |

![Burak'ın Quest Journal'ı: kalıcı olarak kapanan The Missing Backpack](screenshots/demo/07-burak-journal-locked.png)

## 8. Sesli özellikler

Kısa bir gösterim için **Elif** ile girip ilk görevi açın:

1. Alex'in ilk cümlesinin altındaki **Listen**'a basın. Açılış cümleleri önceden kaydedilmiştir: hemen çalar,
   anahtar ve günlük hak kullanmaz.
2. Yan paneldeki **Voice** bölümünden **Listening mode**'u açıp bir mesaj gönderin. Yeni cevap önce yalnızca
   duyulur, yazısı **Show text** ile açılır.
3. Bir düzeltmenin altındaki **Say it** ile doğru cümleyi söyleyin; oyun hangi kelimeleri duyduğunu yazar.
   Mikrofon izni gerekir. Ses sunucuya gönderilmez ve bu bir telaffuz notu değildir.

> Ücretsiz Gemini planında günde toplam 20, dakikada model başına 3 yeni cümle karakterin kendi sesiyle okunur.
> Hak bitince cümleyi tarayıcının sesi okur, oyun durmaz. Hakkı sunuma saklamak için provada **Character
> voices**'ı kapatın.

## Gerçek AI ile oynanış

Senaryo 1 Kasım 2026'da yerel ortamda gerçek Gemini API'siyle iki kez baştan sona oynandı. Her
oynanışta yukarıdaki mesajlar UI'ın kullandığı API çağrılarıyla aynen gönderildi; yedek mesaja hiç
gerek kalmadı.

| Oynanış | Öneri sırası (ilk görevden sonra) | Mesaj | Anlaşılan | Yakalanan hata | Son |
|---|---|---|---|---|---|
| Ayşe, 1. | Job Interview → Flat Viewing → Café → Missing Backpack | 15 | 15 | 12/12 Past Simple | Home at Last |
| Ayşe, 2. | Job Interview → Flat Viewing → Café → Missing Backpack | 15 | 15 | 12/12 Past Simple | Home at Last |
| Burak, 1. | Flat Viewing → Café → Job Interview | 12 | 12 | 6/6 Question Formation | New in Town |
| Burak, 2. | Flat Viewing → Café → Job Interview | 12 | 12 | 6/6 Question Formation | New in Town |

- Her görevin bütün hedefleri senaryodaki üç mesajla tamamlandı.
- Başka kategoride yanlış düzeltme çıkmadı. Ayşe'nin doğru kurduğu sorular ve Burak'ın doğru
  kullandığı Past Simple doğru olarak sayıldı.
- NPC cevapları her oynanışta farklı kelimelerle gelir. Öneriler, düzeltmeler ve sonlar ise aynı kaldı.

## Sunum ipuçları

- **Skills over time** grafiği en az iki farklı günde pratik ister. Aynı gün oynanan demoda grafik
  yerine _"Practise on at least two different days…"_ yazısı görünür. Grafiği göstermek istiyorsanız
  hesapları bir gün önceden açıp ilk görevi oynayın.
- Bir hesabı baştan oynatmak için **Profile → Reset game progress** kullanın. Hesap ve karakter kalır.
- AI cevabı bazen birkaç saniye sürer. Bu sırada mesajınız sohbette hemen görünür ve altında _"Alex is writing…"_ göstergesi çıkar (8 saniyeden sonra _"Still thinking…"_).
- Oynanış sırasında bulunan hatalar aşağıdadır. İkisi de çözüldü, sunumda ayrıca dikkat gerekmez.

## Oynanış sırasında bulunan hatalar

- [#64](https://github.com/emirulasozdag/SPEAKQUEST/issues/64) · **çözüldü (PR [#67](https://github.com/emirulasozdag/SPEAKQUEST/pull/67))**:
  Mia, çanta henüz kaybolmamışken Morning at the Café görevinde kaybolduğundan bahsediyordu. Dört
  oynanışın dördünde de görüldü; çantaya göz kulak olmayı reddeden oyuncuya da oluyordu. Kaybolan çanta
  artık yalnızca The Missing Backpack görevinin `npc_knows` alanında; Café görevinde prompt'a girmiyor.
  ![Düzeltmeden önce: Burak'ın Café diyaloğunda Mia çantadan bahsediyor](screenshots/demo/bug-mia-mentions-backpack-in-cafe.png)
- [#65](https://github.com/emirulasozdag/SPEAKQUEST/issues/65) · **çözüldü (PR [#67](https://github.com/emirulasozdag/SPEAKQUEST/pull/67))**:
  Kilitli görevlerin özetleri, oyuncunun vermediği kararı varsayıyordu. Örneğin çantaya göz kulak
  olmayan Burak'ın Quest Journal'ında The Missing Backpack için _"You watched it for her for a
  while."_ yazıyordu. Artık kilitli görev kararı varsaymayan ayrı bir özet (`locked_summary`) gösteriyor.
