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

Neyin doğru kullanım sayıldığı prompt'ta her kategori için yazılıdır (`CORRECT_USE_GUIDE`).
`vocabulary_usage` geniştir: kelime hatası olmayan, anlaşılan her mesaj bu beceriye fırsat verir.

**Soru içermeyen mesaj soru kurma puanı almaz** (`engines/questions.py`); soru işareti olmayan sorular
da sayılır.

**Edatsız mesaj edat puanı almaz** (#172). Yapay zekâ bazen içinde hiç edat olmayan bir cümleye de "edat doğru
kullanıldı" der (*I arrive two days ago*). Mesajda edat olabilecek hiçbir kelime yoksa kod bu puanı yazmaz
(`engines/prepositions.py`). Kural yalnızca puanı geri çevirir, hiç puan vermez; eksik edat (*listen music*) hata
olarak kalır. Emin olunamayan yerde yapay zekânın cevabı geçerlidir: mastardaki *to* (*to eat*) ve *wake up*'taki
*up* edattan ayırt edilmez. *a lot of* ve fiil olan *like* edat sayılmaz. #172 öncesinde yazılmış kayıtlar olduğu
gibi kalır.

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

Seviye testi ([placement-test.md](placement-test.md)) her beceri için 3 soru sorar (kelime kullanımı
için 4). Sonuç, becerinin başlangıç puanı olur: `30 + 40 × doğru / toplam` (`PLACEMENT_START_SCORES`,
`placement_start_score()`):

| Doğru | Başlangıç puanı |
|---|---|
| 0 / 3 | 30 |
| 1 / 3 | 43 |
| 2 / 3 | 57 |
| 3 / 3 | 70 |

- Üç dört soru zayıf bir kanıttır: puan ortaya yakın kalır, test tek başına bir beceriyi `strong` yapmaz ve
  başlangıç puanı pratikle birlikte söner.
- Sonuç yalnızca **henüz pratik yapılmamış** becerilere işlenir. Oyuncunun kendi cümleleri birkaç sorudan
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
sorular. Görevin açık hedefi varsa önce o gelir: prompt'un "NEXT GOAL" bölümü açık hedefleri sırayla
yazar, NPC sorusunu ilk açık hedefe yöneltir ve odak yalnızca bu sorunun **nasıl** sorulacağını etkiler;
hedefe uymuyorsa o cevapta kullanılmaz. "Ask …" ve "Suggest …" ile başlayan hedeflerde soruyu ya da öneriyi
NPC kendisi yapmaz, oyuncuya bırakır. Bütün hedefler bitince ve serbest sohbette soruyu yine odak seçer.
NPC'den ayrıca daha önce sorduğunu ya da oyuncunun söylediğini yeniden sormaması istenir. Örnekler: Past Simple için *What did you do yesterday?*, edatlar için *Where exactly did you
leave it?*, soru kurma için oyuncuyu soru sormaya davet etmek. NPC dil bilgisinin adını söylemez ve
cevabında oyuncuyu düzeltmez. Analiz kuralları odaktan bağımsızdır, yani odak becerisinde daha çok
hata aranmaz; böylece kişiselleştirme ölçülen hata oranlarını şişirmez.

Hata sayısı her mesajdan sonra yeniden hesaplandığı için odak konuşma içinde de değişir: oyuncu üst
üste üç edat hatası yaparsa sonraki NPC cevabı edatlara yönelir. Etkisinin ölçümü
[evaluation/results.md](evaluation/results.md) içindedir.

## Tekrar destesi (#121)

Oyuncunun hataları görev bitince kaybolmasın diye tekrar destesine **kart** olur. Kod
`src/api/app/engines/review.py` içindedir; saf Python'dur ve yapay zekâ çağırmaz. Tüm sayılar dosyanın
başında sabittir.

**Kart:** oyuncunun bir hatası, yani kategori, yanlış kelimeler (`original`) ve düzeltmesi
(`corrected`). Aynı hata birkaç mesajda yapıldıysa **tek karttır**; büyük-küçük harf, fazla boşluk,
kıvrık tırnak ve uçtaki noktalama farkı saymaz. Kart hatanın en yeni örneğini, oyuncunun o cümlesiyle
gösterir. Kart olmayanlar:

- pratik mesajlarındaki hatalar (#120): cümle oyunun düzeltmesidir, oyuncunun kendi cümlesi değildir,
- düzeltmesi yanlışıyla aynı olan, boş olan ya da 120 karakterden uzun hatalar (CARD_MAX_CHARS).

Anlaşılmayan mesajlar (#125) zaten hata kaydı üretmez, kart da olmaz.

**Cevap kontrolü:** oyuncu işaretli kelimelerin doğrusunu yazar. Cevap, normalleştirilmiş hâliyle
düzeltmeye eşitse doğrudur. Hatanın düzeltildiği **bütün cümle** de doğru sayılır (yanlış kelimeler
cümlede aynen geçiyorsa). Mesajda başka hatalar da varsa kart yalnızca kendi hatasını sorar: ötekiler düzeltilmiş
de olsa, olduğu gibi kalmış da olsa cevap doğrudur. Cevaptan sonra gösterilen cümlede ise hepsi düzeltilmiştir. Kontrol sunucuda yapılır; düzeltme sayfaya cevaptan önce gönderilmez.
Cevap kontrolü bilerek katıdır: eş anlamlı başka bir doğru cevap yanlış sayılır, kart yarın yeniden
gelir. Bunun bedeli küçüktür ve kural açıklanabilir kalır.

**Aralıklı tekrar (Leitner kutusuna benzer):**

| Durum | Kart ne zaman gelir |
|---|---|
| Yeni kart | Bugün |
| 1. doğru cevap | 1 gün sonra |
| 2. doğru cevap (art arda) | 3 gün sonra |
| 3. doğru cevap | 7 gün sonra |
| 4. doğru cevap | 14 gün sonra |
| 5. doğru cevap | Öğrenildi, desteden çıkar |
| Yanlış cevap | Yarın; art arda doğru sayısı 0'a döner |

(REVIEW_INTERVALS_DAYS, RETRY_AFTER_DAYS.) Bir kart günde bir kez cevaplanır. Günler oyuncunun saat
dilimine göre sayılır, seri ve hatırlatma (#131) gibi.

**Bugünün destesi:** önce günü gelmiş kartlar (en eski günü gelen önce), sonra yeni kartlar (en eski
hata önce). Günde en fazla **10 kart** cevaplanır (CARDS_PER_DAY); fazlası ertesi güne kalır. Böylece çok
hatası olan oyuncu bir günde boğulmaz. Dashboard'da "Bugün N kart" bu destenin uzunluğudur.

**Beceri puanına katkısı yok.** Tekrar sonuçları puanı, tekrar eden hatayı ve öğrenme hedefini
değiştirmez. Neden: kart oyuncuya kendi hatasını ve o hatanın düzeltmesi daha önce gösterilmiş
olarak gelir; doğrusunu yeniden yazmak, pratik mesajları gibi (#120), oyuncunun yeni bir cümlede
yapıyı kullanabildiğinin kanıtı değildir. Puan yalnızca konuşmalardaki kendi cümlelerinden gelir; bu
yüzden aynı formül ve aynı açıklama geçerli kalır. Tekrarın etkisi dolaylıdır: oyuncu yapıyı
konuşmada doğru kullanınca puan yükselir.

**My words:** oyuncunun başladığı ya da bitirdiği görevlerin London notes ifadeleri günlükte "My
words" sekmesinde, görevin kelime kartlarıyla toplanır. Kilitli ya da hiç başlanmamış görevin notları
gösterilmez.

**Kural kartları:** her beceri için kısa bir kural (İngilizce ve Türkçe) ve iki yanlış → doğru örnek
`app/content/rules.json` içindedir; içerik doğrulaması her beceriye tam bir kart ve kartta tam iki örnek
ister. Kart diyalogdaki düzeltmeden, Learning Progress'teki "Practise next"ten ve tekrar kartının
sonucundan açılır.

## Alıştırma atölyesi (#176)

Oyuncu bir beceriyi, seçtiği seviyede 10 soruluk kısa turlarla çalışır. Kurallar
`src/api/app/engines/exercises.py` içindedir; saf Python'dur ve yapay zekâ çağırmaz, yani AI kapalıyken de
çalışır. Soruları ekip yazar: `src/api/app/content/exercises/<beceri>_<seviye>.json`, her dosyada 35 soru.
Bir beceri, dört seviyesinin dosyası da varsa atölyede açılır. Beş becerinin
beşi de açıktır (700 soru).

| Tür | Oyuncu ne yapar | Doğru sayılan |
|---|---|---|
| `choice` | Boşluğa uyan seçeneği seçer | Tek doğru seçenek |
| `gap` | Boşluğa uyan kelimeleri yazar | Kabul listesi ya da bütün cümle |
| `order` | Karışık kelimeleri sıraya dizer | Kabul listesindeki dizilişler |
| `fix` | Cümlenin işaretli kelimelerini düzeltir | Kabul listesi ya da bütün cümle |
| `match` | 4–5 satırın her birine eşini bulur (#185) | Bütün çiftler doğruysa |

**Cevap kontrolü:** büyük-küçük harf, fazla boşluk, kıvrık tırnak ve kelimelerin ucundaki noktalama
sayılmaz; cevabın çevresindeki tırnaklar da sayılmaz. Bunun dışında cevap, kabul listesindeki metinlerden
biriyle kelimesi kelimesine aynı olmalıdır. Kısa ve uzun biçimi (`doesn't`, `does not`) kod tahmin etmez,
sorunun listesi ikisini de yazar. Neden: `'s`'nin `is`, `has` ya da iyelik olduğu ve kısa biçimin orada
kullanılıp kullanılamayacağı (`where she's.` olmaz) cümleye bağlıdır. Listede unutulan `doesn't`, `I'm` gibi
biçimleri `tests/test_exercise_bank.py` bulur; `'s` biçimleri orada soru soru yazılıdır ve içerik okumasında
kontrol edilir. Bütün cümleyi yazan oyuncu, verilen kelimeleri değiştirmeden yazar.
Doğru cevap ve açıklama sayfaya ancak oyuncu o soruyu cevapladıktan sonra gönderilir.
Açıklama oyuncunun açıklama dilindedir (#133). Model ara sıra başka bir dilde cevap verebiliyor (Claude
Haiku'da Rusça ve Portekizce görüldü); `engines/explanation.py` böyle bir açıklamanın yerine o becerinin hazır kısa
açıklamasını koyar. Düzeltmenin kendisi değişmez.

**Turdaki sorular:** önce hiç cevaplanmamış sorular (rastgele), sonra son cevabı yanlış olanlar, en son da
son cevabı doğru olanlar gelir; son iki grupta en eski cevap önce gelir. Seçilen 10 soru karıştırılır. Böylece
bir beceri ve seviyenin 35 sorusu, turlar sonuna kadar cevaplanırsa üç tur boyunca hiç tekrar etmez; erken
bitirilen turun cevapsız soruları yeni soru sayılmaya devam eder. Seçenekler ve karışık kelimeler bir tur
içinde hep aynı sırada durur; karışık kelimeler hiçbir zaman doğru sırada gelmez. Sıra, turun gizli bir
rastgele değerinden çıkar; sayfanın bildiği kimliklerden hesaplanabilseydi doğru cevabı ele verirdi.

**Eşleştirme (#185):** çiftler üç türdendir (`kind`): kelime ile anlamı (`meaning`), söz ile karşılığı
(`reply`) ve cümlenin iki yarısı (`halves`). Satırlar dosyadaki sırayla, eşler turun gizli değeriyle
karıştırılarak gönderilir; doğru sıra da rastlantıyla çıkabilir, çünkü "hiç çıkmaz" demek de ipucu olurdu.
Sayfa cevabı, satırların sırasıyla ve aralarına ` / ` koyarak yollar; bu yüzden bir çiftin metninde `/`
bulunamaz. Soru tek sorudur: bütün çiftler doğruysa doğru sayılır. Sonuçta (`pairs`) her çiftin doğru eşi,
oyuncunun seçtiği ve doğru olup olmadığı döner. Her satırın tek uygun eşi olduğunu kod bilemez, bunu içerik
okuması kontrol eder. Eşleştirmeler dosyaların sonuna eklendi (31–35): önceki 600 sorunun saklama anahtarı
değişmedi, yani oyuncuların eski cevapları yerinde kaldı; bunu `tests/test_exercise_bank.py` korur. Bir soru
bilerek değiştirilince oradaki `FIRST_600` da yenilenir.

**Öneri:** beceri, soruları olan en öncelikli öğrenme hedefidir; seviye, oyuncunun profildeki
seviyesidir. Oyuncu ikisini de değiştirebilir.

**Sayfa (#177):** `/pages/practice.html`. Sunucunun gönderdiğini gösterir, neyin doğru olduğuna kendisi karar
vermez; sayfanın metinleri ve küçük kuralları `src/frontend/js/components/practice.js` içindedir. Düzeltme sorusunda
işaretli kelimelerin yerini de (`mark_start`, `mark_end`) sunucu, cevabı kontrol ettiği kuralla söyler; sayfa
kendisi arasaydı "is"i "This"in içinde bulabilirdi. Yönerge "Change only what is wrong" der,
çünkü eş anlamlı bir fiil de doğru cümle kurar ama sorulan o değildir. Daha önce cevaplanmış bir soruya
yeniden gönderilen cevap sayılmaz; farklı bir cevapsa sayfa bunu ve sayılan ilk cevabı yazar.

Bağlantı koparsa cevabın sunucuya ulaşıp ulaşmadığı bilinemez; sayfa da bunu söyler, cevabı saklar ve aynı
düğmeyle yeniden göndertir. Bir istek sürerken alıştırma alanındaki hiçbir düğme çalışmaz, böylece iki yanıt aynı ekranı
değiştirmeye çalışmaz. Kelime sıralamada birden çok doğru diziliş olabilir; oyuncunun dizilişini virgülleriyle
birlikte (`player_sentence`) sunucu yazar. Başka sekmede başka bir oyuncu giriş yaparsa açık sayfalar onun adına yeniden yüklenir.

**Geçmiş (#186):** `/pages/practice-history.html`. Biten turlar en yeniden eskiye, sayfa sayfa listelenir.
Listedeki ve grafikteki sayılar saklanan cevaplardan sayılır: bir soru sonradan değişse de o günkü sonuç aynı
kalır. Eski tur açıldığında değişmiş sorular gösterilmez, çünkü verilen cevap yeni soruya göre kontrol edilmedi;
sayfa kaç sorunun eksik olduğunu yazar (`left_out`), sonucu ise oynandığı günkü sayılarla verir (`played`). Cevaplanmamış sorunun doğru cevabı burada da gönderilmez.
Bütün açık soruları değiştiği için bitmiş sayılan tur da listededir; tarihi son cevabının tarihidir ve yeni
tur açılınca da öyle kalır.

Grafik beceri başına son 20 turun (`CHART_ROUNDS`) doğru oranını gösterir; cevapsız turun oranı olmadığı için
o tur grafikte yoktur. Turlar farklı seviyelerde olabildiği için seviye değişen yerler işaretlidir. Grafik
Progress'teki konuşma grafiğine karışmaz. Günler tarayıcının saat dilimiyle yazılır.

**Yanlışlarımı çalış:** `POST /api/exercises/rounds` isteğinde `mistakes: true`. Turda yalnızca son cevabı yanlış
olan sorular bulunur; 10'dan çoksa en uzun süredir bekleyenler seçilir, azsa tur kısa olur. Beceri ya da seviye
verilmezse en çok yanlışın olduğu yer seçilir. Yanlış kalmadıysa 409 döner ve tur açılmaz.

**Beceri puanına katkısı yok.** Turlar puanı, XP'yi, rozetleri, seriyi ve hikâyeyi değiştirmez. Neden: bir
seçeneği işaretlemek ya da hazır kelimeleri dizmek, oyuncunun yapıyı kendi cümlesinde kullanabildiğinin
kanıtı değildir. Puan seviye testinden ve konuşmalardan gelir (tekrar destesiyle aynı kural).

**İçerik kuralları** (`app/content/exercise_bank.py` ve `tests/test_exercise_bank.py`): dosyada tam 35 soru ve
her türden en az 5 soru, tekil kimlik, hiçbir cümle ve hiçbir çift iki kez geçmez, seçenekler birbirinden ayrı cevaplardır,
sıralama sorusunun öteki dizilişleri aynı kelimelerden oluşur ve en az bir yanlış diziliş vardır, her doğru
cevap yazılabilir uzunluktadır, tamamlanacak metin tek cümledir. Dosyalar uygulama açılırken okunur; hata
varsa uygulama açılmaz. Cümleler seviye testinin ve AI ölçüm setinin
cümlelerine benzemez; yoksa atölye testin cevaplarını öğretir, ölçüm de yeni cümleleri ölçmez.

Soru cümlesinde "not" başka yerde duran seçenek doğru cevapla aynı anlama gelebildiği için reddedilir. Yazan
kişi seçeneğin gerçekten yanlış olduğunu okuyup onayladıysa onu `read_as_wrong` listesine yazar.

## Dinleyip yazma (#187)

Oyuncu bir cümleyi dinler, duyduğunu yazar ve hangi kelimeleri kaçırdığını görür (`/pages/dictation.html`).
Kurallar `src/api/app/engines/dictation.py` içindedir; saf Python'dur ve yapay zekâ çağırmaz.

**Karşılaştırma:** yazılan kelimeler cümlenin kelimeleriyle en çok eşleşme verecek biçimde hizalanır. Her
kelime şunlardan biridir:

| Durum | Anlamı |
|---|---|
| `right` | Duyulan kelime yazılmış |
| `missing` | Cümlede var, yazılmamış |
| `extra` | Yazılmış, cümlede yok |
| `different` | Yerine başka bir kelime yazılmış |

Kulakla ayırt edilemeyen farklar hata değildir: büyük-küçük harf, noktalama, aksan işareti (`cafe`, `café`),
kısa ve uzun biçim (`doesn't`, `does not`), rakamla yazılan sayı, İngiliz ve Amerikan yazımı, ayrı yazılan
birleşik kelime (`lunch time`). Atölyeden farkı: orada soru yazıyı ölçer ve kısa biçimi soru soru liste belirler;
burada ölçülen yalnızca ne duyulduğudur.

**Tur:** 8 cümle, seçilen seviyeden rastgele. Bir önceki turun cümleleri, yeteri kadar başka cümle varken gelmez.

**Beceri puanına katkısı yok.** Hiçbir şey veritabanına yazılmaz: cevap kontrol edilir ve unutulur. XP, rozetler,
seri, güven ve hikâye de değişmez. Neden: duyamayan ya da sesi olmayan bir oyuncu bu yüzden geride kalmamalıdır.

**Cümle neden sayfada:** tarayıcının sesi metni okuyabilmek için ona ihtiyaç duyar, bu yüzden cümle turla birlikte
gelir. Sayfa onu baştan göstermez; anlayamayan oyuncu cevaptan önce **Show the text** ile açabilir. Puan olmadığı
için saklamanın başka bir anlamı da yoktur.

**İçerik kuralları** (`app/content/dictation.py`): her seviyede en az 25 cümle; en fazla 8, 11, 14 ve 17 kelime
(A1, A2, B1, B2); rakam ve tire yok; yalnızca motorun bildiği kısa biçimler; aynı duyulan iki cümle yok. Dosya
uygulama açılırken okunur; hata varsa uygulama açılmaz.

## Okuma köşesi (#188)

Oyuncu seviyesine uygun kısa bir metin okur ve sorularını cevaplar (`/pages/reading.html`). Metinleri ekip yazar:
`src/api/app/content/reading/<seviye>.json`. Cevap içerik dosyasıyla karşılaştırılır; soruları yapay zekâ değerlendirmez.

| Soru | Ne sorulur | Kanıt |
|---|---|---|
| `choice` | Bir doğru, iki ya da üç yanlış seçenek | Cevabı gösteren cümle |
| `true_false` | Bir ifade doğru mu, yanlış mı, yoksa metinde yok mu | Doğru ve yanlışta bir cümle; "metinde yok"ta metnin ne söylediğini anlatan not (İngilizce ve Türkçe) |
| `find` | Metnin dört cümlesinden hangisi soruyu cevaplar | Cümlenin kendisi |

Cevap yazdırılmaz, seçtirilir: burada ölçülen okuduğunu anlamaktır, yazım hatası sonucu değiştirmemelidir.

**Öneri:** oyuncunun kendi seviyesindeki yarım kalan ilk metin, yoksa yeni olan ilk metin. Seviyenin bütün metinleri
okunduysa öneri yoktur; sayfa başka bir seviyeye bakmayı söyler. Öteki seviyelerin metinleri her zaman açıktır.

**Cevap sızmaz:** doğru cevap, kanıt cümlesi ve not yalnızca oyuncu o soruyu cevapladıktan sonra gelir. Çoktan
seçmelide şıkların sırası hangisinin doğru olduğundan bağımsız hesaplanır ve her açılışta aynıdır; `find`
sorusunda cümleler metindeki sıradadır. `tests/test_reading_bank.py` hep aynı yeri ya da hep en uzun şıkkı seçmenin
işe yaramadığını da kontrol eder.

**Kendi cümlelerinle anlat (yapay zekâ):** son sorudan sonra oyuncu isterse metni 5 kelime ile 500 karakter arasında
anlatır. Yapay zekâ yalnızca görüş bildirir (`services/ai/retelling.py`): yazılan metne uyuyor mu (`yes`, `partly`,
`no`), kısa bir yorum ve en fazla üç dil düzeltmesi. Cevabı şemayla doğrulanır; oyuncunun yazmadığı bir cümlenin
"düzeltmesi" ve sayıyı değiştiren "düzeltme" atılır; yanlış bilgi yalnızca yorumda anlatılır. Son sorudan önce açılmaz (`409`), yani yorumu hiçbir cevabı ele vermez. Diyaloglarla aynı istek
sınırını kullanır, hiçbir şey saklanmaz ve düzeltmeler beceri puanına sayılmaz.

**Rozet:** bütün soruları cevaplanmış ve en az %70'i doğru olan metin "anlaşılmış" sayılır (`is_understood`); beş
metin **Bookworm** rozetini kazandırır. Sınır, okumadan şık seçmek rozet getirmesin diye vardır.

**Beceri puanına katkısı yok.** XP, seri, güven ve hikâye de değişmez. Beceri puanları oyuncunun görev ve
sohbetlerde kendi kurduğu cümlelerden gelir; okuma başka bir şeyi ölçer.

**İçerik kuralları** (`app/content/reading.py`): her seviyede en az 8 metin ve en az 4 tür; metin başına en az 5 soru
ve her soru çeşidinden en az bir tane; kelime sayısı A1'de 60–90, A2'de 100–140, B1'de 160–210, B2'de 220–300;
kanıt metinde birebir bir cümle; işaretli kelimeler metinde geçer. Dosyalar uygulama açılırken okunur; hata varsa
uygulama açılmaz. Metinler ilk günden açık olduğu için görevlerde olanları, kararları ve sonları anlatmaz.

## Saklama

Puanlar **ayrı bir tabloda saklanmaz**, her istekte kayıtlardan hesaplanır
([data-model.md](data-model.md), "Beceri puanları"). Formül değiştiğinde tüm oyuncuların puanı
kendiliğinden yeni formüle uyar.

## API

- `GET /api/learning/skills`: her kategorinin puanı, durumu, sayaçları ve tekrar eden hatalar.
- `GET /api/learning/recommendations`: öğrenme hedefi, gerekçesi ve tam sıralama.
- `GET /api/learning/errors`: oyuncunun hataları, en yeniden eskiye, görev adıyla. `category`
  (beceri), `limit` (en çok 100) ve `offset` ile süzülür ve sayfalanır; `total` süzgece uyan tüm hatadır.
  Her oyuncu yalnızca kendi hatalarını görür. Learning Progress'teki _See all mistakes_ bağlantısı açtığı
  `/pages/errors.html?category=...` sayfası (#134) bunu 20'şerli sayfalarla okur; sayfa hiçbir şey
  yazmaz, puanlar ve sayılar değişmez.
- `GET /api/learning/review`, `POST /api/learning/review/{error_id}/answer`: tekrar destesi (#121).
- `GET /api/learning/words`: My words; `GET /api/learning/rules`: kural kartları.
- `GET /api/exercises/rounds?limit=&before=`, `GET /api/exercises/progress`: alıştırma geçmişi (#186).
  Sayfa, `before` ile verilen turdan devam eder: arada biten bir tur sayfaları kaydırmaz.
- `GET /api/exercises/options`, `POST /api/exercises/rounds`, `GET /api/exercises/rounds/{id}`,
  `POST /api/exercises/rounds/{id}/answers`, `POST /api/exercises/rounds/{id}/finish`: alıştırma atölyesi (#176).
- `GET /api/dictation/round?level=&skip=`, `POST /api/dictation/check`,
  `GET /api/dictation/sentences/{id}/speech` (kaydı yoksa `204`): dinleyip yazma (#187).
- `GET /api/reading/texts`, `GET /api/reading/texts/{id}`, `POST /api/reading/texts/{id}/answers`,
  `POST /api/reading/texts/{id}/retelling`: okuma köşesi (#188).
- `GET /api/learning/timeline`: her becerinin, oyuncunun pratik yaptığı her günün sonundaki puanı
  (en eskiden yeniye, en fazla son 30 gün). `score_timeline()` aynı formülü kullanır, son nokta
  her zaman güncel puana eşittir. Learning Progress ekranındaki grafik bunu çizer.

Ayrıntılar [data-model.md](data-model.md) içindedir.

## Kapsam dışı

- Öğrenme amacı (`learning_goal`: everyday, work, grammar) beceri sıralamasını etkilemez. Veri azken
  görev seçimine Adaptive Quest Engine yön verir ([quest-engine.md](quest-engine.md)).
  Diyalog odağı da öğrenme amacına değil, oyuncunun hatalarına ve sahneye bakar.
