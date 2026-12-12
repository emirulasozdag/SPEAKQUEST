# Seviye testi (#95)

Karakter oluştururken oyuncu İngilizce seviyesini (A2 ya da B1) kendisi seçer. Emin olmayan oyuncu için
karakter ve profil formlarında **"Not sure? Take a 3-minute level test"** bağlantısı vardır. Test isteğe
bağlıdır ve yalnızca öneri verir: son karar oyuncunundur, seviye profilden her zaman değiştirilebilir.
Seviye önerisi ve yazılan metin saklanmaz; beceri başına doğru sayısı saklanır ve henüz pratik yapılmamış
becerilerin başlangıç puanı olur (#120, [learning-engine.md](learning-engine.md)).

Fikir PersonalizedAI projesindeki yerleştirme testinden geldi. Oradaki test sahte puanlıyordu (cevaplar
rastgele, yazma ve konuşma her zaman tam puan), bu yüzden sorular ve kural SpeakQuest için baştan yazıldı.
Dinleme ve konuşma bölümü bilerek yok: ses puanlaması güvenilir yapılamıyordu.

## Test

- **10 çoktan seçmeli soru** (`src/api/app/content/placement.json`). Beş hata kategorisinin her biri için
  biri A2, biri B1 düzeyinde iki soru: Present Simple, Past Simple, soru kurma, edatlar, kelime seçimi.
  Aynı kategoriler Learning Engine'de de kullanıldığı için sonuç ekranındaki beceri dökümü oyunun geri
  kalanıyla aynı dili konuşur.
- **İsteğe bağlı yazma görevi:** "Son hafta sonunu ya da gelecek haftaki planlarını iki-dört cümleyle
  anlat." En az 12 kelime, en fazla 600 karakter.
- Doğru şıklar dağıtılmıştır: hep aynı şıkkı seçen oyuncu en fazla 3 doğru yapar, yani açık A2 alır
  (`test_always_picking_the_same_option_gives_a2`).

Soru dosyası yüklenirken şemayla doğrulanır (`load_placement()`): her becerinin bir A2 ve bir B1 sorusu
olmalı, doğru cevap şıklardan biri olmalı, aynı şık iki kez yazılamaz, soru kimlikleri tekildir.

## Puanlama kuralı

`src/api/app/engines/placement.py`, sırasıyla:

| Doğru sayısı | Yazma değerlendirildiyse | Yazma yoksa ya da değerlendirilemediyse |
|---|---|---|
| 8–10 | B1 | B1 |
| 6–7 (sınırda) | Yazı B1 ya da üstüyse B1, değilse A2 | 7 doğru ve 5 B1 sorusundan en az 3'ü doğruysa B1, değilse A2 |
| 0–5 | A2 | A2 |

Cevaplanmayan soru yanlış sayılır. Sonuç, önerilen seviye ile tek cümlelik bir gerekçe ("You got 8 of
10 questions right, so B1 conversations should suit you.") ve beceri başına doğru sayısıdır.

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

İki uç da giriş ister. Sonuç sayfasındaki **Use B1** düğmesi oyuncuyu geldiği forma
(`character.html` ya da `profile.html`) `?level=B1` ile döndürür; form seviyeyi seçili getirir ve altında
"testin önerisi" notunu gösterir. Profil sayfasında seviye ancak oyuncu **Save** dediğinde değişir.

![Seviye testi sonucu](screenshots/placement/result.jpg)
