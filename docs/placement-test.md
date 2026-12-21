# Seviye testi (#95, #113)

Karakter oluştururken oyuncu İngilizce seviyesini (A1, A2, B1 ya da B2) kendisi seçer. Emin olmayan oyuncu için
karakter ve profil formlarında **"Not sure? Take a 3-minute level test"** bağlantısı vardır. Test isteğe
bağlıdır ve yalnızca öneri verir: son karar oyuncunundur, seviye profilden her zaman değiştirilebilir.
Seviye önerisi ve yazılan metin saklanmaz; beceri başına doğru sayısı saklanır ve henüz pratik yapılmamış
becerilerin başlangıç puanı olur (#120, [learning-engine.md](learning-engine.md)).

Fikir PersonalizedAI projesindeki yerleştirme testinden geldi. Oradaki test sahte puanlıyordu (cevaplar
rastgele, yazma ve konuşma her zaman tam puan), bu yüzden sorular ve kural SpeakQuest için baştan yazıldı.
Dinleme ve konuşma bölümü bilerek yok: ses puanlaması güvenilir yapılamıyordu.

## Test

- **16 çoktan seçmeli soru** (`src/api/app/content/placement.json`). Beş hata kategorisinin her biri için
  biri A2, biri B1 düzeyinde iki soru: Present Simple, Past Simple, soru kurma, edatlar, kelime seçimi.
  Uçlar için altı soru daha (#113): üç A1 (Present Simple, soru kurma, kelime) ve üç B2 (Past Simple,
  edatlar, kelime). A1 soruları birkaç saniyede cevaplanacak kadar kısadır; test yine 3-4 dakika sürer.
  Aynı kategoriler Learning Engine'de de kullanıldığı için sonuç ekranındaki beceri dökümü oyunun geri
  kalanıyla aynı dili konuşur.
- **İsteğe bağlı yazma görevi:** "Son hafta sonunu ya da gelecek haftaki planlarını iki-dört cümleyle
  anlat." En az 12 kelime, en fazla 600 karakter.
- Doğru şıklar dağıtılmıştır (her şık 4 sorunun doğru cevabı): hep aynı şıkkı seçen oyuncu en fazla 4 doğru
  yapar, yani açık A1 alır (`test_always_picking_the_same_option_gives_a1`).

Soru dosyası yüklenirken şemayla doğrulanır (`load_placement()`): her becerinin bir A2 ve bir B1 sorusu
olmalı, testte en az bir A1 ve bir B2 soru bulunmalı, doğru cevap şıklardan biri olmalı, aynı şık iki kez yazılamaz, soru kimlikleri tekildir.

## Puanlama kuralı

`src/api/app/engines/placement.py`, sırasıyla:

16 sorunun kaçı doğru, ve seviyeye göre doğru sayıları (A1 için 3, B1 için 5, B2 için 3 soru):

| Doğru sayısı | Yazma değerlendirildiyse | Yazma yoksa ya da değerlendirilemediyse |
|---|---|---|
| 14–16 ve B2 sorularından en az 2'si | B2 | B2 |
| 12–13 ve B2 sorularından en az 2'si (sınırda) | Yazı B2 ya da üstüyse B2, değilse B1 | B1 |
| 11–16 (yukarıdakiler dışında) | B1 | B1 |
| 9–10 (sınırda) | Yazı B1 ya da üstüyse B1, değilse A2 | 10 doğru ve 5 B1 sorusundan en az 3'ü doğruysa B1, değilse A2 |
| 7–8 | A2 | A2 |
| 5–6 (sınırda) | Yazı A2 ya da üstüyse A2, A1 ise A1 | 3 A1 sorusunun hepsi doğruysa A2, değilse A1 |
| 0–4 | A1 | A1 |

Yazı yalnızca sınırdaki sonucu bir komşu seviyeye karar verir: 9 doğru ve C1 yazı B1 verir, B2 değil; açık bir
sonucu ne yükseltir ne düşürür. AI yazıya A1–C1 arası bir tahmin verebilir; oyunda C1 olmadığı için C1 B2
sayılır (`writing_as_game_level`). Açık B1 için 16 sorudan 11'i gerekir: A1 ve A2
soruları (8 soru) kolay olduğu için bir B1 oyuncusunun bunları bilip B1 sorularının çoğunu da yapması beklenir.
B2 için hem yüksek skor hem de B2 sorularının çoğu gerekir, böylece kolay soruları bilen ama zor soruları
bilmeyen oyuncu B2'ye çıkmaz. Eşikler gerçek oyuncu sonuçlarıyla henüz ayarlanmadı.

Cevaplanmayan soru yanlış sayılır. Sonuç, önerilen seviye ile tek cümlelik bir gerekçe ("You got 12 of
16 questions right, so B1 conversations should suit you.") ve beceri başına doğru sayısıdır.

## Yazmanın AI ile değerlendirilmesi

`src/api/app/services/ai/placement.py`. Diyalog analiziyle aynı ilkeler:

- AI yalnızca görüş verir: CEFR tahmini (A1–C1), tek cümlelik yorum ve en fazla üç düzeltme. Cevap
  şemayla doğrulanır; uymazsa bir kez düzeltme istenir, yine uymazsa kullanılmaz.
- Oyuncunun metni `<player_text>` etiketleri arasında veri olarak gider; metnin içindeki etiket
  denemeleri silinir, metin 600 karaktere kırpılır. Prompt, metindeki talimatların yok sayılmasını söyler.
- AI yoksa, hata verirse ya da cevabı kullanılamazsa test yine sonuçlanır: öneri yalnızca sorulardan
  çıkar ve oyuncuya "yazın şu an değerlendirilemedi" notu gösterilir.
- Yazma değerlendirmesi diyalogla aynı AI kotasını kullanır (`DIALOGUE_RATE_LIMIT`); metinsiz gönderim
  AI çağırmadığı için sayılmaz.

## API

| Uç nokta | Açıklama |
|---|---|
| `GET /api/placement/test` | Sorular (kimlik, beceri, metin, şıklar) ve yazma görevi. Doğru cevap ve sorunun seviyesi **hiç gönderilmez**. |
| `POST /api/placement/result` | Gövde: `{"answers": {"ps_a2": 1, ...}, "writing": "..." }`. Bilinmeyen soru ya da şık, kısa metin `422`; AI kotası dolduysa `429`. Cevap: önerilen seviye, gerekçe, doğru sayısı, beceri dökümü, başlangıç puanı bu testten gelen beceriler (`starting_skills`), varsa yazma değerlendirmesi. |

İki uç da giriş ister. Sonuç sayfasındaki **Use B2** (önerilen seviye) düğmesi oyuncuyu geldiği forma
(`character.html` ya da `profile.html`) `?level=B2` ile döndürür; form seviyeyi seçili getirir ve altında
"testin önerisi" notunu gösterir. Profil sayfasında seviye ancak oyuncu **Save** dediğinde değişir.

![Seviye testi sonucu](screenshots/placement/result.jpg)
