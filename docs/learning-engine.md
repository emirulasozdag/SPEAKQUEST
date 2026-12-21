# Learning Engine

Learning Engine oyuncunun hangi dil becerisinde zorlandığını **açıklanabilir bir kuralla** hesaplar
ve bir sonraki öğrenme hedefini seçer (#16). Kod `src/api/app/engines/learning.py` içindedir. Saf
Python'dur, yapay zekâya bağlı değildir. Yapay zekâ yalnızca hataları **tespit eder**, onların ne
anlama geldiğine bu motor karar verir. Tüm eşikler dosyanın başında tek bir yerde sabit olarak
tanımlıdır; bu belgedeki sayılar oradan gelir.

## Girdi: öğrenme fırsatları

Her oyuncu mesajı, dokunduğu her kategori için bir **fırsat** üretir (`skill_observations`):

- Mesajda o kategoride hata varsa sonuç `incorrect`,
- yapay zekâ kategoriyi doğru kullanılmış olarak bildirdiyse `correct`,
- kategoriye hiç dokunmayan mesaj o kategori için fırsat değildir. Geçmiş zaman içermeyen bir cümle
  Past Simple puanını değiştirmez.

Aynı mesajda aynı kategoride hem hata hem doğru kullanım varsa sonuç `incorrect` olur. Bir mesaj
bir kategori için tek fırsattır.

**Anlaşılmayan mesaj fırsat üretmez** (#125). `communication_success` false ise oyuncunun ne demek
istediği bilinmiyordur ve yapay zekânın "düzeltmesi" bir tahmindir (*Because maybe yes the train* →
*I came by train*). Bu mesaj için ne hata ne de beceri fırsatı kaydedilir ve düzeltme gösterilmez;
puanlar, tekrar eden hatalar ve öğrenme hedefi değişmez. Mesaj yine saklanır ve "son 10 mesaj"
penceresinde sayılır. Kural `services/dialogue.learnable_analysis()` içindedir. #125 öncesinde
yazılmış kayıtlar olduğu gibi kalır.

**Pratik mesajı da fırsat üretmez** (#120). Oyuncu "Write it correctly" ile kutuya konan düzeltilmiş
cümleyi yeniden gönderirse mesaj `practice` olarak işaretlenir: cümle oyunun düzeltmesidir, oyuncunun
bilgisinin kanıtı değildir. Beceri fırsatı yazılmaz ve mesaj "son 10 mesaj" penceresine girmez.
Cümlenin kelimelerinin en az %80'i kutuda kaldıysa ve mesajın yarıdan fazlası bu kelimelerse mesaj
pratiktir (`notebook.js`, `isPractice()`); yani birkaç kelime eklemek onu puana saydırmaz. Oyuncu kendi
cümlesini yazarsa ya da düzeltilmiş cümleye daha uzun bir metin eklerse normal mesajdır.

Kategoriler: `present_simple`, `past_simple`, `question_formation`, `prepositions`,
`vocabulary_usage`.

## Beceri puanı (0–100)

Bir kategorideki fırsatların **ağırlıklı doğru oranıdır**. Son mesajlar daha ağırdır:

```
en yeni fırsatın ağırlığı = 1
her eski fırsatın ağırlığı = bir yenisinin ağırlığı × 0,85      (SCORE_DECAY)

önsel = 2 fırsat ağırlığında başlangıç puanı, en eski fırsattan da önce durur
        ve aynı şekilde söner                        (PRIOR_WEIGHT)

başlangıç puanı = seviye testinin sonucu, test yoksa 50            (PRIOR_SCORE)

puan = 100 × (doğru fırsatların ağırlık toplamı + önsel × başlangıç puanı / 100)
           / (tüm fırsatların ağırlık toplamı + önsel)
```

Neden böyle:

- **Son mesajlar daha ağır:** beşinci en yeni fırsat, en yeninin yaklaşık yarısı kadar sayılır.
  Oyuncu geliştikçe eski hataları puanı aşağı çekmeyi bırakır.
- **Önsel:** hiç pratik yapılmamış beceri "kötü" değil, "bilinmiyor"dur; 50'den başlar. Tek bir
  mesaj puanı oynatır ama bir anda 0'a ya da 100'e götürmez.
- **Önsel de söner:** yeterli pratikle puan gerçekten 0'a ya da 100'e ulaşabilir.

Örnek puanlar (başlangıç 50; D = doğru, H = hata, eskiden yeniye):

| Geçmiş | Puan |
|---|---|
| (fırsat yok) | 50 |
| D | 69 |
| H | 31 |
| D D D | 84 |
| H H H | 16 |
| H H D | 42 |
| D D H | 58 |
| 5 × H, sonra 5 × D (gelişen) | 68 |
| 5 × D, sonra 5 × H (gerileyen) | 32 |
| 8 × D, sonra 1 × H | 78 |
| 10 × D | 97 |

Aynı 5 doğru ve 5 hata, sıraya göre 68 ya da 32 verir: puan oyuncunun **şimdiki** durumunu gösterir.

**Durum bantları:** fırsat yoksa `not_practised`; 50'nin altı `weak` (WEAK_BELOW); 50–74 `developing`;
75 ve üstü `strong` (STRONG_FROM). `score_bands()` bu sınırları API'ye verir; ilerleme sayfası bantları
oradan açıklar (#120).

### Seviye testinden başlangıç puanı (#120)

Seviye testi ([placement-test.md](placement-test.md)) her beceri için iki soru sorar. Sonuç, becerinin
başlangıç puanı olur (PLACEMENT_START_SCORES):

| Doğru | Başlangıç puanı |
|---|---|
| 0 / 2 | 30 |
| 1 / 2 | 50 |
| 2 / 2 | 70 |

- İki soru zayıf bir kanıttır: puan ortaya yakın kalır, test tek başına bir beceriyi `strong` yapmaz ve
  başlangıç puanı pratikle birlikte söner.
- Sonuç yalnızca **henüz pratik yapılmamış** becerilere işlenir. Oyuncunun kendi cümleleri iki sorudan
  daha iyi bir kanıttır ve test tekrarlanarak puan yükseltilemez. O ana kadar en son test geçerlidir.
- Durum ilk mesaja kadar `not_practised` kalır; testte zayıf çıkan beceri, pratik
  yapılmamış beceriler arasında hedef sıralamasında önce gelir. Oyuncunun kendi mesajlarında görülen bir
  zayıflığın önüne ise geçmez: sıralamada en az 50 sayılır. Böylece diyalog odağı gerçek hatalarda kalır.
- Son ekranındaki "en çok gelişen beceri" her becerinin kendi başlangıcından yükselişine bakar.

## Tekrar eden hata

Bir kategori, oyuncunun **son 10 mesajının** (REPEAT_WINDOW_MESSAGES) **en az 3'ünde**
(REPEAT_MIN_MISTAKES) o kategoride hata varsa tekrar eden hatadır.

- "Son 10 mesaj" oyuncunun tüm görevlerdeki kendi mesajlarıdır; hiçbir beceriye dokunmayan sohbet
  mesajları da sayılır. Böylece pencere oyuncunun gerçekten yazdığı şeyi izler.
- Bir mesaj, içinde o kategoriden kaç hata olursa olsun **bir kez** sayılır. Tek uzun bir cümledeki
  üç hata "tekrar" değildir.
- Eski hatalar pencereden çıkınca `repeated` kendiliğinden kalkar; geçmiş kayıtlar silinmez.

## Öğrenme hedefi seçimi

`choose_learning_target(puanlar, seviye)` bir sonraki görevin çalıştıracağı beceriyi seçer.
`rank_learning_targets()` beş kategorinin tam sırasını verir; ilk eleman hedeftir. Sıralama
**deterministiktir**, aynı girdi her zaman aynı sırayı verir:

1. **Tekrar eden hatalar önce gelir.** Birden fazlaysa son 10 mesajda daha çok hatası olan önce.
2. **Sonra en düşük puan.** Ancak oyuncunun son 3 mesajında (RECENT_PRACTICE_MESSAGES) çalışılmış
   bir beceri sıralamada **15 puan yüksek** sayılır (RECENT_PRACTICE_PENALTY). Böylece az önce
   çalışılan ve yalnızca biraz zayıf olan beceri yerine başka bir beceri gelir (çeşitlilik), ama
   açıkça zayıf bir beceri hedefte kalır.
   - Örnek: bir doğru ve az önce bir hata → 48 + 15 = 63, hiç çalışılmamış becerinin 50'sinin
     üstünde: hedef başka beceri olur.
   - Örnek: art arda dört hata → 12 + 15 = 27: hedef yine bu beceridir.
   - Hiç çalışılmamış beceri sıralamada en az 50 sayılır; eşitlikte seviye testi sonucu düşük olan
     önce gelir (#120).
3. **Eşitlikte seviyenin sırası** (LEVEL_ORDER). Yeni oyuncu da buna göre başlar:
   - A1: Present Simple → Vocabulary Usage → Question Formation → Prepositions → Past Simple
   - A2: Present Simple → Vocabulary Usage → Question Formation → Prepositions → Past Simple
   - B1: Past Simple → Question Formation → Prepositions → Present Simple → Vocabulary Usage
   - B2: Vocabulary Usage → Prepositions → Past Simple → Question Formation → Present Simple

   A1 sırası A2 ile aynıdır: başlangıçta en çok geniş zaman ve temel kelime gerekir. B2'de temel zamanlar
   çoğunlukla oturmuştur; hatalar daha çok kelime seçiminde ve edatlarda kalır, bu yüzden onlar önce gelir.

Hedefin gerekçesi (`reason`) şunlardan biridir ve oyuncuya kısa bir cümleyle gösterilir:

| reason | Ne zaman |
|---|---|
| `repeated_mistake` | Kategori tekrar eden hata |
| `not_practised` | Kategoride hiç fırsat yok |
| `weakest_skill` | Pratik yapılmış ve puanı 75'in altında |
| `review` | Pratik yapılmış ve güçlü (75+); tüm beceriler güçlüyken tekrar |

`repeated_mistake` ve `weakest_skill` gerekçelerine oyuncunun o becerideki **son hatası** eklenir (#120):
_Last time you wrote "in Monday". Better: "on Monday"._ 120 karakterden uzun hatalar örnek olarak
gösterilmez (EXAMPLE_MAX_CHARS). Aynı cümle görev önerisinde de kullanılır (`example_sentence()`).

## Diyaloğun odağı (kişiselleştirme)

Learning Engine, her diyalog turunda NPC'nin oyuncuya hangi yapıyı kullandırması gerektiğini de
seçer (#20). `choose_practice_focus(puanlar, seviye, sahne_becerileri)`:

1. Öğrenme hedefi oyuncunun **kendi hatalarına dayanıyorsa** (`repeated_mistake` ya da
   `weakest_skill`) odak bu beceridir.
2. Böyle bir kanıt yoksa (yeni oyuncu ya da bütün beceriler güçlü) odak, görevin yazıldığı ilk
   beceridir (`target_skills[0]`, gerekçe `scene`). Örneğin İş Görüşmesi'nde Past Simple: sahne en
   doğal fırsatları o yapı için verir.

Odak prompt'a "PRACTICE FOCUS" bölümü olarak girer
([prompts.py](../src/api/app/services/ai/prompts.py)). NPC'den yalnızca **ne soracağını**
değiştirmesi istenir: oyuncunun cevabında bu yapıyı kullanması gereken, sahneye ve karaktere uygun
sorular. Örnekler: Past Simple için *What did you do yesterday?*, edatlar için *Where exactly did you
leave it?*, soru kurma için oyuncuyu soru sormaya davet etmek. NPC dil bilgisinin adını söylemez ve
cevabında oyuncuyu düzeltmez. Analiz kuralları odaktan bağımsızdır, yani odak becerisinde daha çok
hata aranmaz; böylece kişiselleştirme ölçülen hata oranlarını şişirmez.

Hata sayısı her mesajdan sonra yeniden hesaplandığı için odak konuşma içinde de değişir: oyuncu üst
üste üç edat hatası yaparsa sonraki NPC cevabı edatlara yönelir. Etkisinin ölçümü
[evaluation/results.md](evaluation/results.md) içindedir.

## Saklama

Puanlar **ayrı bir tabloda saklanmaz**, her istekte kayıtlardan hesaplanır
([data-model.md](data-model.md), "Beceri puanları"). Formül değiştiğinde tüm oyuncuların puanı
kendiliğinden yeni formüle uyar.

## API

- `GET /api/learning/skills`: her kategorinin puanı, durumu, sayaçları ve tekrar eden hatalar.
- `GET /api/learning/recommendations`: öğrenme hedefi, gerekçesi ve tam sıralama.
- `GET /api/learning/errors`: oyuncunun hataları, en yeniden eskiye, görev adıyla. `category`
  (beceri), `limit` (en çok 100) ve `offset` ile süzülür ve sayfalanır; `total` süzgece uyan tüm hatadır.
  Her oyuncu yalnızca kendi hatalarını görür. Learning Progress'teki _See all_ bağlantısı açtığı
  `/pages/errors.html?category=...` sayfası (#134) bunu 20'şerli sayfalarla okur; sayfa hiçbir şey
  yazmaz, puanlar ve sayılar değişmez.
- `GET /api/learning/timeline`: her becerinin, oyuncunun pratik yaptığı her günün sonundaki puanı
  (en eskiden yeniye, en fazla son 30 gün). `score_timeline()` aynı formülü kullanır, son nokta
  her zaman güncel puana eşittir. Learning Progress ekranındaki grafik bunu çizer.

Ayrıntılar [data-model.md](data-model.md) içindedir.

## Kapsam dışı

- Öğrenme amacı (`learning_goal`: everyday, work, grammar) beceri sıralamasını etkilemez. Veri azken
  görev seçimine Adaptive Quest Engine yön verir ([quest-engine.md](quest-engine.md)).
  Diyalog odağı da öğrenme amacına değil, oyuncunun hatalarına ve sahneye bakar.
