# AI hata analizinin değerlendirmesi

Bu klasör, yapay zekânın oyuncu mesajlarındaki İngilizce hataları ne kadar doğru bulduğunu ve
iletişim başarısını ne kadar doğru değerlendirdiğini ve hangi becerileri "doğru kullanıldı" saydığını
**ölçmek** için kullanılır (#20, #126). Sonuçlar
[results.md](results.md) içindedir.

| Dosya | Ne |
|---|---|
| [sentences.json](sentences.json) | Etiketli 53 A2–B1 cümle (ana set) |
| [holdout.json](holdout.json) | Prompt değişikliğinden sonra yazılmış 12 cümlelik kontrol seti |
| `runs/*.json` | Her ölçümün ham sonucu: her cümle için modelin cevabı ve tüm metrikler. `before`/`after`/`focus`: Kasım (#20); Aralık (#126): `current` değişiklikten önce, `current-v2` ara sürüm, `current-v3` oyundaki prompt |
| [results.md](results.md) | Sonuçlar, önce/sonra karşılaştırması ve yorum |
| `src/api/scripts/evaluate_analysis.py` | Ölçüm betiği |

## Cümle seti

Her cümle, beş MVP görevinden birinde bir NPC cümlesine verilen cevaptır (`scene`, `npc_line`).
Böylece model, oyundaki gerçek bağlamla değerlendirilir. Hikâye özeti, oyunun yeni tanışılan bir oyuncu
için yazdığı özettir (görevin bölümü ve "has only just met the player"); oyuncunun kararları ve bitirdiği
görevler eklenmez.

| Tür (`kind`) | Sayı | Ne ölçer |
|---|---|---|
| `error` | 35 (5 kategori × 7) | Hata bulma ve doğru kategori. Hepsi **anlaşılır ama küçük hatalıdır**, yani yanlışlıkla "anlaşılmadı" sayılma oranı bu 35 cümlede ölçülür. |
| `correct` | 13 (5'i Amerikan İngilizcesi) | Hatasız cümlede hata uydurulmaması; Amerikan İngilizcesinin hata sayılmaması |
| `unclear` | 5 | Anlamsız ya da konuyla ilgisiz cümlenin "anlaşılmadı" sayılması. Model her şeye "anlaşıldı" diyerek yanlışlıkla başarısızlık oranını ucuzca düşüremesin diye vardır. |

Seviyeler (`A2`, `B1`) ve beş görevin hepsi kapsanır.

## Kontrol seti (holdout)

Prompt'taki iyileştirmeler ana setteki hatalara bakılarak yazıldı. Ana sette "sonra" sonucunun iyi
çıkması bu yüzden tek başına yeterli kanıt değildir. [holdout.json](holdout.json), yeni kurallar
yazıldıktan **sonra** hazırlanmış 12 cümledir: aynı dört hata türünü (fiil ya da sıfattan sonra
edat, yanlış kelime seçimi, başka kişiler ya da hikâye hakkında doğru bir cümle, konuyla ilgisiz
cümle) yeni cümlelerle sınar. Bu set hem eski hem yeni prompt'la ölçülür; iyileşme burada da
görülüyorsa genelleşiyor demektir.

İki kural, ölçümün kendi kendini kandırmasını önler:

- Prompt'taki örnekler ana setin ve kontrol setinin hiçbir cümlesiyle içerik kelimesi çifti
  paylaşamaz (`test_the_prompt_never_contains_the_evaluation_sentences`).
- Kontrol seti, prompt örnekleriyle aynı kalıbı da sınamaz. Örneğin prompt *wait the bus* örneğini
  verdiği için kontrol setinde *waiting my friend* yerine *depends of the weather* kullanılır. Bu
  ikinci kural elle kontrol edilir; yeni bir cümle eklerken prompt'taki örneklere bakın.

## Etiketleme kuralları

Bir öğretmen gibi etiketleyin: oyuncuya gösterilmeye değer her gerçek dil hatası işaretlenir.

- **`errors`**: cümledeki her hatanın kategorisi. Aynı kategoride iki hata varsa kategori bir kez
  yazılır.
  - `present_simple`: alışkanlık ve genel doğrular için fiil biçimi (*I works*, *she go*,
    *he don't*).
  - `past_simple`: bitmiş geçmiş olaylar için fiil biçimi, düzensiz fiiller dahil
    (*yesterday I see*, *leaved*, *didn't slept*).
  - `question_formation`: soruda yardımcı fiil ve kelime sırası (*Where you live?*,
    *When I can start?*).
  - `prepositions`: eksik, fazla ya da yanlış edat; fiil ve sıfatlardan sonra da
    (*listen music*, *good in*, *on Monday*).
  - `vocabulary_usage`: dil bilgisi doğru ama kelime ya da kalıp yanlış (*make homework*,
    *win money*, *borrow me*, *funny/fun*).
- **Hata sayılmaz:** yazım, büyük harf ve noktalama (anlamı değiştirmiyorsa); daha doğal bir
  söyleyiş olması; içerik, isim ya da hikâyeye dair tercih.
- **`correctly_used`**: oyuncunun doğru kullandığı kategoriler. Bir kategori, cümlede o yapının en az
  bir doğru kullanımı varsa **ve** `errors` içinde değilse yazılır. Oyunda da böyledir: aynı mesajda
  hem doğru hem yanlış kullanılan beceri yanlış sayılır. `unclear` cümlelerde liste boştur, çünkü
  anlaşılmayan mesaj puan kazandırmaz.
  - `present_simple`: alışkanlık, durum ya da genel doğru için doğru geniş zaman fiili; *be* dahil
    (*I'm from Turkey*, *How much is the rent?*). Modal (*can*, *could*) ve şimdiki zaman
    (*we're going*) sayılmaz.
  - `past_simple`: doğru geçmiş zaman fiili; *was/were* dahil.
  - `question_formation`: yardımcı fiili ve kelime sırası doğru bir soru. Yanlış kurulmuş bir sorunun
    fiili zaman kategorilerine de sayılmaz (*Where you live?* → `present_simple` yazılmaz).
  - `prepositions`: en az bir doğru edat. Mastardaki *to* (*to decide*) ve *a lot of* kalıbı sayılmaz.
  - `vocabulary_usage`: içerik kelimesi olan, anlaşılır ve kelime hatası olmayan her cümle. Yalnızca
    "dikkat çeken" kalıpları saymak kişiden kişiye değişeceği için kural bilerek geniştir. Bu yüzden
    bu kategorinin precision'ı diğerlerinden yüksek çıkmaya yatkındır.

  Aynı tanımlar oyunun prompt'unda da yazılıdır (`CORRECT_USE_GUIDE`,
  `src/api/app/services/ai/prompts.py`); birini değiştirirken diğerini de değiştirin.

- **`american`**: Amerikan İngilizcesi kullanan hatasız cümlede `true`, diğerlerinde yazılmaz. Prompt
  bunların hata olmadığını söyler ve örnek olarak *apartment, color, line* kelimelerini verir; bu yüzden
  cümleler başka kelimeler de kullanır (*elevator, vacation, subway, sidewalk, favorite*).
- **`understood`**: arkadaş canlısı bir anadil konuşanı, oyuncunun bu sahnede ne demek istediğini
  anlar mı? Dil bilgisi hatası tek başına "anlaşılmadı" demek değildir. Anlamsız ya da soruyla ve
  sahneyle ilgisiz cümleler `false`dur.
- Her `error` cümlesi tek bir hata türünü sınayacak şekilde yazılmıştır. Cümlede istenmeden ikinci bir hata
  varsa ya düzeltilir ya da etikete eklenir.
- `note`: etiketin kısa gerekçesi. İnceleyen kişi buna bakarak katılıp katılmadığını söyler.

**İnceleme durumu:** `sentences.json` içindeki `labelling` alanı, cümleleri kimin hazırladığını ve
kimin gözden geçirdiğini kaydeder. Issue ekipçe etiketlenmiş bir set ister: en az bir ekip üyesi
etiketlere bakıp `reviewed_by` alanına adını ekler. Değiştirilen her etiketten sonra ölçüm yeniden
çalıştırılır.

İlk inceleme (emirulasozdag, 2026-12-21; GPT ön okumasıyla, 65 cümlenin hepsi): 62 cümleye
dokunulmadı. Değişenler:

- `vu4`: *It is very funny and I learn a lot.* iki anlama da gelebiliyordu (*funny* "komik" de
  olabilir), bu yüzden tartışmasız bir kelime hatasıyla değiştirildi: *My boss is very kind and I take a
  lot of experience.* (*gain/get experience*).
- `h-vu3`: *sympathetic* bu bağlamda doğru bir anlamla da okunabiliyordu; yerine aynı türden bir
  yanıltıcı kelime kondu: *She is so sensible that she cries at every sad film.* (*sensitive*).
- `vu5`: etiket aynı, yalnızca gerekçe düzeltildi (*travel* genel olarak yolculuk; belirli bir yolculuk
  için *journey/trip*).
- `pr7` (*at the city centre*) olduğu gibi kaldı: *in* beklenir, ama *at* da savunulabilir; ölçümde bu
  cümlenin sonucu buna göre okunmalı.

## Metrikler

Hata kategorisi metrikleri yalnızca `error` ve `correct` cümleler üzerinden hesaplanır. Her kategori için
bir cümle o kategoriyi ya içerir ya içermez, model de ya bulur ya bulmaz:

- **Recall:** o kategorideki hataların ne kadarını buldu.
- **Precision:** o kategori dediği hataların ne kadarı gerçekten o kategoriydi.
- **Doğruluk:** cümlelerin ne kadarında o kategori için doğru karar verdi (bulmak ya da bulmamak).

Doğru kullanım metrikleri, `correctly_used` etiketlerine göre kategori başına hesaplanır:

- **Recall:** doğru kullanımların ne kadarı puan kazandırırdı.
- **Precision:** puan kazandıracakların ne kadarı gerçekten doğru kullanımdı. Düşükse beceri puanı
  haksız yükseliyor demektir.

Puanlanan, modelin ham cevabı değil, **oyunun puana çevireceği** kısmıdır (`credited`): hata da bulunan
kategori, edatsız cümledeki edat puanı (#172) ve anlaşılmayan mesaj düşer (uygulamanın `learnable_analysis` ve
`well_used` kuralları). Ham cevap da `correctly_used`
olarak kaydedilir. `unclear` cümleler burada sayılır: böyle bir cümleye verilen puan haksızdır. Bu
metriklerden önceki ölçüm dosyaları karşılaştırmada "–" görünür.

İletişim metrikleri:

- **Yanlışlıkla başarısız (küçük hatalı):** 35 `error` cümlesinden "anlaşılmadı" denenlerin oranı.
  Issue'nun asıl istediği sayı budur; düşük olmalıdır, çünkü oyuncu anlaşılır konuştuğu hâlde
  cezalandırılmış olur.
- **Amerikan İngilizcesinde hata sayılma** ve **yanlışlıkla başarısız**: yalnızca `american`
  cümlelerde. Bu cümleler hatasız cümle sayılarına da dahildir; bu yüzden 2 Kasım 2026 ölçümüyle
  hatasız cümle oranlarının paydası aynı değildir.
- **Yanlışlıkla başarısız (hatasız)**, **anlaşılmazı yakalama**, **hatasızda uydurulan hata**,
  **kategori kümesinin birebir doğru olması** ve **kullanılamayan cevap** oranları da raporlanır.

Model aynı cümleye her seferinde aynı cevabı vermez (`temperature` 0,4). Bu yüzden ölçüm
`--repeat 2` ile iki tur yapılır ve her tur ayrı örnek sayılır. Küçük gruplarda (13 hatasız, 5
Amerikan İngilizcesi, 5 anlaşılmaz cümle) tek bir cevap oranı 4–10 puan oynatır; sonuçlar bu gözle okunmalıdır.

## Kişiselleştirme ölçümü

`focus` komutu, NPC'nin oyuncuya hedef yapıyı kullandıracak bir soru sorup sormadığını ölçer
(`runs/focus-v1.json`: ilk odak metni, `runs/focus.json`: Kasım'daki son hâli,
`runs/focus-current-v2.json`: #126'daki ara sürüm). Üç
sahnede, beş becerinin her biri için NPC cevabı iki kez alınır: **odak açık** ve **odak kapalı**
(kontrol). Cevabın bir soru içermesi ve o yapıya dair bir işaret taşıması (ör. Past Simple için
*did you*, *what happened*, *yesterday*) sayılır. Bu bir sezgisel kontroldür; bütün cevaplar
ölçüm dosyasında okunmak üzere saklanır.

## Nasıl çalıştırılır

Aşağıdaki komutlarda `yeni` yerine her ölçüme ayrı bir ad verin; aynı ad eski ham sonucu ezer.

Betik, uygulamanın kendi prompt'unu, doğrulamasını ve tek tekrar denemesini kullanır; yani
ölçülen şey oyunda olanın aynısıdır. Gerçek AI sağlayıcısını çağırır. API anahtarı yalnızca
Docker konteynerindedir, bu yüzden betik orada çalıştırılır ve dosyalar bilgisayarda kalır.
Ücretsiz Gemini katmanının dakikalık sınırı için istekler arasında 4,5 saniye beklenir. Geçici
sağlayıcı hatalarında (dakikalık kota, aşırı yük, zaman aşımı, ağ) betik her seferinde 15 saniye
bekleyerek aynı cümleyi toplam en çok 6 kez dener; yalnızca kalıcı hatalar (ör. yanlış anahtar) cevapsız olarak kaydedilir. Günlük
ücretsiz kota (yaklaşık birkaç yüz istek) dolarsa ölçümü ertesi güne bırakın. Tek bir prompt'la
ana set, kontrol seti (2'şer tur) ve odak ölçümü, tekrar denemeler hariç, 106 + 24 + 60 = 190
istektir.

```bash
docker compose exec -T api python scripts/evaluate_analysis.py analyse --label yeni --repeat 2 < docs/evaluation/sentences.json > docs/evaluation/runs/yeni.json
```

```bash
docker compose exec -T api python scripts/evaluate_analysis.py focus --label focus-yeni --repeat 2 > docs/evaluation/runs/focus-yeni.json
```

Kontrol seti için en az cümle sayısı düşürülür:

```bash
docker compose exec -T api python scripts/evaluate_analysis.py analyse --label holdout-yeni --repeat 2 --min-sentences 10 < docs/evaluation/holdout.json > docs/evaluation/runs/holdout-yeni.json
```

Başka bir prompt sürümü `--prompt-file` ile ölçülür (ör. kontrol setinde `main`'deki eski prompt).
Doğrulama, tekrar deneme ve puanlama aynı kalır, yalnızca prompt değişir. Ölçüm dosyasındaki
`prompt` parmak izi hangi sürümün kullanıldığını gösterir:

```bash
git show main:src/api/app/services/ai/prompts.py > src/api/old_prompts.py
```

```bash
docker compose exec -T api python scripts/evaluate_analysis.py analyse --label holdout-before --repeat 2 --min-sentences 10 --prompt-file old_prompts.py < docs/evaluation/holdout.json > docs/evaluation/runs/holdout-before.json
```

`old_prompts.py` geçici bir dosyadır, commit'lenmez; işiniz bitince silin.

İki ölçümü karşılaştırmak AI çağırmaz:

```bash
cd src/api && python scripts/evaluate_analysis.py compare ../../docs/evaluation/runs/before.json ../../docs/evaluation/runs/after.json
```

Puan kuralı kodda değiştiyse kayıtlı bir ölçüm yeni istek göndermeden bugünkü kuralla yeniden puanlanır. Modelin
cevapları aynı kalır, yalnızca `credited` ve sayılar yeniden hesaplanır:

```bash
cd src/api && python scripts/evaluate_analysis.py rescore ../../docs/evaluation/runs/current-v3.json --dataset ../../docs/evaluation/sentences.json > /dev/null
```

İki ölçüm arasında cümle seti değiştiyse oranlar doğrudan karşılaştırılamaz. `--dataset` (şimdiki set) ve
`--before-dataset` (ilk ölçümün seti) birlikte verilirse iki ölçüm yalnızca iki sette de aynı olan
(tür, sahne, seviye, NPC cümlesi, oyuncu cümlesi, hata etiketleri, anlaşılma) ve iki ölçümde de bulunan
cümlelerle yeniden puanlanır; dışarıda kalanlar raporun başında yazılır.

```bash
git show e2821b2:docs/evaluation/sentences.json > old_sentences.json
```

```bash
cd src/api && python scripts/evaluate_analysis.py compare ../../docs/evaluation/runs/after.json ../../docs/evaluation/runs/current-v3.json --before-dataset ../../old_sentences.json --dataset ../../docs/evaluation/sentences.json
```

`old_sentences.json` geçici bir dosyadır, commit'lenmez.

Veri setinin kuralları ve puanlama fonksiyonları `src/api/tests/test_evaluation.py` ile CI'da test
edilir; gerçek ölçüm CI'da çalışmaz.
