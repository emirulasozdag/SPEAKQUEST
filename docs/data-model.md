# Veri Modeli

Bu doküman SpeakQuest MVP'sinin veritabanı sözleşmesidir. Bir tabloyu ekleyen veya değiştiren PR
bu dosyayı da günceller. Tablolar SQLAlchemy modelleri olarak `src/api/app/models/` altında yazılır
ve her değişiklik tek bir Alembic migration zincirine eklenir.

**Durum:** aşağıdaki tabloların hepsi uygulandı ve migration zincirinde (`src/api/alembic/versions/`)
yer alıyor. Her başlığın yanındaki numara tabloyu ekleyen issue'dur.

## Genel kurallar

- Her tablonun `id` adında tam sayı birincil anahtarı vardır.
- Oyuncuya ait her tablo `user_id` üzerinden `users.id`'ye bağlanır ve `ON DELETE CASCADE` kullanır.
  Böylece bir hesap silinince tüm oyun verisi de silinir.
- Endpoint'ler oyuncu verisini her zaman token'daki kullanıcının `user_id`'siyle süzer. Hiçbir endpoint
  istemciden gelen bir `user_id`'ye güvenmez.
- İçerik tabloları (`locations`, `npcs`, `quest_templates`) oyuncuya ait değildir. İçerik dosyalarından
  seed komutuyla yüklenir ve `slug` ile tanımlanır, böylece seed tekrar çalıştırılabilir.
- Sabit değer kümeleri (seviye, kategori, durum) `String` + `CheckConstraint` olarak saklanır. Bu hem
  PostgreSQL'de hem de testlerdeki SQLite'ta aynı şekilde çalışır. Geçerli değerler Python'da tek bir
  yerde tanımlanır ve kod oradan okur.
- Zaman damgaları `DateTime(timezone=True)` ve `server_default=now()` kullanır.
- XP, seviye, görev durumu, güven puanı ve hikâye durumu yalnızca backend kurallarıyla değişir.
  AI çıktısı bu tablolara doğrudan yazılmaz.

## İlişki şeması

```
users 1──1 player_profiles
  │
  ├──1 story_states
  ├──* npc_relationships  *──1 npcs
  ├──* story_decisions    *──1 quest_templates
  ├──* player_badges      (badges.json'daki slug)
  ├──* placement_skills   (seviye testinin beceri sonuçları)
  ├──* review_cards       (tekrar destesindeki kartların durumu, anahtarla language_errors'a bağlı)
  ├──* exercise_rounds    (alıştırma turları; sorular app/content/exercises/ içinde, #176)
  │        └──* exercise_answers
  ├──* reading_answers    (okuma köşesinin cevapları; metinler app/content/reading/ içinde, #188)
  ├──* free_chats         *──1 npcs   (görevsiz serbest sohbet, #139)
  │        └──* dialogue_messages
  ├──* quest_progress     *──1 quest_templates
  │        └──* dialogue_messages
  │                 ├──* language_errors
  │                 ├──* skill_observations
  │                 └──* message_helps   (NPC cümlesinin kolay hâli / Türkçesi)

locations 1──* npcs 1──* quest_templates
```

## Tablolar

### `users` · uygulandı (#1)

| Alan | Tip | Not |
|---|---|---|
| id | int PK | |
| email | varchar(255) | unique, index, küçük harfe çevrilmiş |
| password_hash | varchar(255) | bcrypt |
| token_version | int | şifre her değiştiğinde artar; token bu değeri taşır, eski token'lar `401` alır (#71) |
| created_at | timestamptz | |

### `player_profiles` · uygulandı (#3)

Oyuncunun karakteri. Her hesabın en fazla bir profili olur.

| Alan | Tip | Not |
|---|---|---|
| id | int PK | |
| user_id | int FK → users | unique, cascade |
| character_name | varchar(30) | boş olamaz |
| avatar | smallint | 1–3 |
| english_level | varchar(2) | `A1`, `A2`, `B1`, `B2` (#113) |
| learning_goal | varchar(20) | `everyday`, `work`, `grammar` |
| explanation_language | varchar(2) | `tr`, `en`; varsayılan `tr`, CHECK kısıtlı (#133). Hata açıklamalarının dili; NPC ve geri bildirim cümlesi her zaman İngilizce |
| weekly_goal | smallint | `2`, `3`, `5` ya da boş (hedef yok, varsayılan); CHECK kısıtlı (#141). Haftanın günleri saklanmaz, mesajlardan hesaplanır |
| xp | int | varsayılan 0, yalnızca backend değiştirir |
| level | int | varsayılan 1, yalnızca backend değiştirir |
| created_at, updated_at | timestamptz | |

Mevcut bölüm ve konum `story_states`'te, aktif görev `quest_progress`'te tutulur. Profil bunları
kopyalamaz, API cevabında bir araya getirilir.

### `locations` · uygulandı (#9)

| Alan | Tip | Not |
|---|---|---|
| id | int PK | |
| slug | varchar(40) | unique (`apartment`, `cafe`, `office`, `market`) |
| name | varchar(80) | |
| description | text | |
| sort_order | int | haritadaki sıra |

Mekânın kilitli olup olmadığı saklanmaz. Story Engine bunu oyuncunun durumuna göre hesaplar.

### `npcs` · uygulandı (#9)

| Alan | Tip | Not |
|---|---|---|
| id | int PK | |
| slug | varchar(40) | unique (`mia`, `alex`, `olivia`, `rosa`) |
| location_id | int FK → locations | |
| name | varchar(60) | |
| role | varchar(80) | |
| personality | text | prompt'a girer |
| speaking_style | text | prompt'a girer |
| knows | JSON | NPC'nin bildiği hikâye bilgileri; prompt'a girer |

### `quest_templates` · uygulandı (#9, içerik formatı #5)

| Alan | Tip | Not |
|---|---|---|
| id | int PK | |
| slug | varchar(60) | unique |
| title | varchar(120) | |
| chapter | int | hikâye bölümü; adı veritabanında değil `content/chapters.json`'da (#122) |
| location_id | int FK → locations | |
| npc_id | int FK → npcs | |
| target_skills | JSON | hata kategorisi listesi |
| min_level, max_level | varchar(2) | seviye aralığı |
| summary | text | sahnenin kısa anlatımı |
| npc_opening | text | NPC'nin ilk cümlesi |
| objectives | JSON | `[{id, description}]`, tamamlama bunlara bakar |
| prerequisites | JSON | görev, bayrak ve güven eşiği koşulları |
| rewards | JSON | XP ve güven değişimi |
| allowed_story_actions | JSON | AI'nın önerebileceği aksiyonların whitelist'i |
| decision_points | JSON | oyuncu kararları ve seçenekleri |
| locked_summary | text, null | kilitliyken gösterilen tarafsız özet; başlangıç görevinde boş |
| npc_knows | JSON | NPC'nin yalnızca bu görevde bildikleri; yalnızca prompt'a girer |
| culture_notes | JSON | `[{phrase, note}]` Londra ve İngiliz İngilizcesi notları (#27); oyuncuya gösterilir, ifadeler prompt'a girer |

Şablonların içeriği `src/api/app/content/` altındaki JSON dosyalarıdır (`locations.json`,
`npcs.json`, `quests/<slug>.json`); format ve hikâye [story-bible.md](story-bible.md) içindedir.
İçerik dosyalarında mekân ve NPC slug ile gösterilir; seed komutu (#9) bunları id'lere çevirir ve
`app/content/schema.py` içindeki `load_content()` ile doğrulanmış içeriği okur. Tablo, bu
dosyaların sorgulanabilir kopyasıdır.

**Seed (`python -m app.content.seed`):** satırları `slug` ile eşler. Yeni slug eklenir, değişen satır
aynı `id` ile yerinde güncellenir (oyuncu ilerlemesi geçerli kalır), değişmeyen satıra dokunulmaz;
ikinci çalıştırma hiçbir şeyi değiştirmez. İçerik dosyasından silinen satır **silinmez**, çünkü
oyuncunun o görevde ilerlemesi olabilir; içerik kaldırmak bilinçli bir migration işidir. Docker
başlangıcında `alembic upgrade head`'den sonra çalışır.

**API:** `GET /api/locations` ve `GET /api/locations/{id}` mekânı, NPC'lerini (`id, slug, name, role`)
ve görevleri (`id, slug, title, chapter, chapter_title, summary, npc_slug, status`) döner. `personality`,
`speaking_style`, `knows`, `npc_opening`, `rewards` ve `prerequisites` oyuncuya hiç gönderilmez
(hikâye bilgisi içerebilirler, yalnızca sunucuda ve AI prompt'unda kullanılırlar). Görev `status`
değeri `services/quests.py` içindeki `quest_statuses()` ile hesaplanır: başlatılmış görev oyuncunun
ilerlemesinden (`active`, `completed`, #7) gelir; diğerleri Story Engine'in bayrak ve güven koşullarına
(`is_unlocked()`, #13) göre `available` ya da `locked` döner. Kilitli görevde `summary` yerine
`locked_summary` gösterilir (#65).

Hikâye sonları (`endings.json`) tabloya yazılmaz; Story Engine onları doğrudan içerik
dosyasından okur. Oyuncunun ulaştığı son `story_states.ending` alanında slug olarak tutulur.

### `quest_progress` · uygulandı (#7)

Bir oyuncunun bir görevle ilişkisi. Ayrı bir `dialogue_sessions` tablosu yoktur: bir görev denemesi
aynı zamanda o görevin diyalog oturumudur.

| Alan | Tip | Not |
|---|---|---|
| id | int PK | |
| user_id | int FK → users | cascade |
| quest_template_id | int FK → quest_templates | |
| status | varchar(12) | `active`, `completed` |
| objectives_met | JSON | backend'in doğruladığı hedef id'leri; her diyalog turunda `engines/objectives.py` ekler (#31) |
| story_trust_gained | int | bu görevin sohbetinde story action'larla eklenen güven; görev başına en fazla 6 (#68) |
| xp_awarded | int | tamamlanınca verilen XP, tekrar ödül vermeyi engeller |
| started_at, completed_at | timestamptz | |

`(user_id, quest_template_id)` unique'tir. Kullanıcı başına yalnızca bir `active` görev olabilir:
bunu API'nin kontrolüne ek olarak veritabanı da zorlar (`status = 'active'` üzerinde kısmi unique
index), böylece aynı anda gelen iki istek de ikinci aktif görevi açamaz. `locked` ve `available`
saklanmaz, Story Engine'in `is_unlocked()` fonksiyonu her istekte hesaplar.

**API:** `GET /api/quests` oyuncunun görevlerini durumlarıyla (`locked`, `available`, `active`,
`completed`), `GET /api/quests/active` aktif görevi hedefleriyle (`met` alanını yalnızca backend
doğrular) döner; aktif görev yoksa `404`. `POST /api/quests/{id}/start` görevi başlatır (`201`):
bilinmeyen görev `404`; kilitli, zaten aktif, zaten tamamlanmış ya da başka görev aktifken `409`.
NPC'nin ilk cümlesi (`npc_opening`) bu cevaplarda yoktur; görev başlatılırken aynı transaction'da
şablondan okunup diyaloğun ilk mesajı olarak saklanır ve geçmişte görünür.

`POST /api/quests/{id}/complete` aktif görevi tamamlar ve XP'yi bir kez öder. Tek ölçüt görev
şablonundaki iletişim hedefleridir: her hedef id'si `objectives_met` içinde olmalıdır. Dil bilgisi
hataları tamamlamayı engellemez. Bilinmeyen görev `404`; başlatılmamış, zaten tamamlanmış, hedefleri
eksik ya da karakteri olmayan oyuncu için `409`. Cevap görevi, kazanılan XP'yi, yeni XP/seviyeyi ve
seviye atlanıp atlanmadığını döner. Aynı görev için gelen ikinci istek, `status = 'active'` koşullu
güncellemede satır bulamadığı için XP almaz. Şablondaki güven ödülü (`rewards.trust`) aynı transaction'da Story Engine ile eklenir (#13).

**XP ve seviye:** `engines/progression.py`. Seviye eşikleri `LEVEL_THRESHOLDS = (0, 50, 140, 260, 400,
560)`. On görevin toplamı 880 XP'dir ve bir oyuncu hikâyede yoluna göre 7–10 görev oynar; son seviye
olan 6'ya (560 XP) hikâyenin sonlarına doğru ulaşılır, en büyük beş ödül (550 XP) yetmez (#119, #140).
Her kararda "hayır" diyen oyuncu yedi görevle 540 XP toplar ve seviye 5'te kalır. Görev tamamlanırken
`add_xp()` sonucu `player_profiles.xp/level` ve `quest_progress.xp_awarded` alanlarına yazılır.

### `dialogue_messages` · uygulandı (#11)

| Alan | Tip | Not |
|---|---|---|
| id | int PK | |
| quest_progress_id | int FK → quest_progress, null | cascade, index; görev mesajı |
| free_chat_id | int FK → free_chats, null | cascade, index; serbest sohbet mesajı (#139) |
| role | varchar(6) | `player`, `npc` |
| text | text | oyuncu mesajı en fazla 500 karakter |
| communication_success | bool, null | yalnızca oyuncu mesajlarında |
| feedback | text | AI'ın mesaj hakkındaki cümlesi (#120); NPC mesajlarında ve eski mesajlarda boş |
| correctly_used | json | mesajda hatasız kullanılan beceriler (#120); aynı mesajda hatası olan beceri yazılmaz |
| practice | bool | "Write it correctly" ile yeniden yazılan cümle (#120); beceri puanına sayılmaz |
| reaction | text, null | yalnızca görevdeki NPC mesajında: kabul edilen hikâye eyleminin tepkisi, "Alex smiles." (#123); yoksa ve eski mesajlarda boş |
| trust_change | int | o tepkinin eklediği güven; varsayılan 0 |
| created_at | timestamptz | |

Prompt'a yalnızca son N mesaj girer. Tüm geçmiş sadece oyuncunun kendisine gösterilir.

Her mesaj tek bir konuşmaya aittir: `ck_dialogue_messages_one_conversation` kısıtı
`quest_progress_id` ile `free_chat_id`'den tam birinin dolu olmasını ister (#139). Mesajın sahibini
ve yerini (görev adı ya da "Chat with Alex") bulan sorgular `services/conversations.py`
yardımcılarını kullanır: hata listesi, tekrar destesi, NPC cümlesine yardım, son 10 mesaj penceresi,
son etkinlik zamanı ve sıfırlama.

**Hedef işaretleme (#31):** AI cevabındaki `objectives_met`, bu mesajın karşıladığını düşündüğü
hedef id'lerinin listesidir (prompt görevin hedeflerini id ve açıklamayla verir). Bu yalnızca bir
iddiadır; `engines/objectives.py` şu kurallarla karar verir: (1) yalnızca görev şablonundaki id'ler
sayılır, bilinmeyen ve başka görevin id'leri yok sayılır ve loglanır; (2) yalnızca
`communication_success` true olan mesaj hedef karşılayabilir, dil bilgisi hataları engellemez; (3)
karşılanmış hedef geri alınmaz. AI hata verirse ya da cevap geçersizse hiçbir hedef işaretlenmez
(zaten hiçbir şey yazılmaz). `POST /api/dialogue/message` cevabı `objectives` (her hedef için `id`,
`description`, `met`) ve bu mesajla ilk kez karşılanan `newly_met` id'lerini döner.

**Düzeltmeler ve özet (#32):** `GET /api/dialogue/history/{quest_id}` her oyuncu mesajı için o mesajın
`language_errors` kayıtlarını `corrections` olarak da döner (NPC mesajlarında boş); böylece rozetler
sayfa yenilenince geri gelir. `GET /api/dialogue/summary/{quest_id}` görev konuşmasının özetini döner:
`messages_sent`, NPC'nin anladığı mesaj sayısı (`understood`), `mistakes`, en sık hata kategorisi
(`top_category`, hata yoksa `null`) ve en fazla 3 örnek düzeltme (`examples`: önce her kategoriden en
yenisi, en sık kategori önce). Özet yalnızca saklanan mesajlardan ve `language_errors`'tan hesaplanır;
başlatılmamış görev ve başka oyuncunun görevi için `404`.

**API:** `GET /api/dialogue/history/{quest_id}` oyuncunun o görevdeki mesajlarını `id` sırasıyla
(eskiden yeniye) döner. Görev yoksa ya da oyuncu onu hiç başlatmadıysa `404`; başka bir oyuncunun
konuşması da aynı şekilde `404` döner. Tablo `users`'a değil `quest_progress`'e bağlı olduğundan
hesap silinirken mesajlar `quest_progress` satırlarından önce açıkça silinir.

**Geri bildirim ve pratik (#120):** `POST /api/dialogue/message` cevabı ve geçmişteki her mesaj `feedback`,
`correctly_used` ve `practice` alanlarını taşır; sayfa yenilenince kaybolmazlar. Mesaj anlaşılmadıysa
`feedback` nedenini ve örnek bir cevabı içerir, `correctly_used` boştur. İstekte `"practice": true`
gönderilirse NPC normal cevap verir ve hedefler işaretlenebilir, ama `skill_observations` satırı
yazılmaz, mesaj "son 10 mesaj" penceresine girmez ve hatasız mesaj rozetine sayılmaz. Pratik cümlesinde
yeni bir hata varsa gösterilmek üzere `language_errors`'a yazılır.

### `free_chats` · uygulandı (#139)

Görevi biten bir NPC ile hedefsiz, ödülsüz bir sohbet. Mesajlar `dialogue_messages`'a `free_chat_id`
ile yazılır; düzeltme, beceri gözlemi ve NPC cümlesine yardım görevdeki gibi çalışır.

| Alan | Tip | Not |
|---|---|---|
| id | int PK | |
| user_id | int FK → users | cascade, index |
| npc_id | int FK → npcs | |
| topic | varchar(30) | beş beceriden biri; varsayılan `choose_practice_focus` önerisi, oyuncu değiştirebilir |
| status | varchar(10) | `active`, `finished` |
| player_messages | int | 0–8; oyuncu mesajı sayısı |
| started_at | timestamptz | |
| finished_at | timestamptz, null | |

**Kurallar** (`engines/free_chat.py`, `services/free_chat.py`):

- Yalnızca tamamlanmış bir görevin NPC'siyle sohbet açılır; görev aktifken sohbet açılmaz.
- Oyuncunun aynı anda tek açık sohbeti olur (`uq_free_chats_one_active_per_user`, `status = 'active'`
  koşullu tekil indeks). Aynı anda iki istek gelirse indeks birini reddeder (`409`).
- Görev başlatmak açık sohbeti bitirir (`services/quests.finish_open_chats`). API sormaz; oyuncuya onayı
  sayfa sorar (`js/components/quest-start.js`).
- Aynı oyuncunun yazma işlemleri önce oyuncunun `users` satırını kilitler (`services/locks.lock_player`):
  sohbet açma, AI cevabından sonra görev ya da sohbet mesajını yazma, görev başlatma ve tamamlama,
  hikâye kararı, rozet verme, tekrar kartı cevabı, alıştırma turu açma, cevaplama ve bitirme (#176),
  sıfırlama ve hesap silme. Böylece görev ile sohbet aynı anda
  açık kalamaz, sıfırlamanın ortasında sohbet açılamaz ve bu işlemler ile sıfırlama birbirini ters
  sırada beklemez (deadlock olmaz).
  Sıra her zaman önce oyuncu, sonra sohbet ya da görev satırıdır.
- Sekizinci oyuncu mesajında prompt NPC'ye vedalaşmasını söyler (`DialogueContext.closing`) ve sohbet
  biter. Oyuncu sohbeti erken de bitirebilir; bitirme iki kez çağrılırsa bir şey değişmez.
- XP, güven, bayrak, karar, hedef ve bölüm değişmez; AI'ın önerdiği hikâye aksiyonu yok sayılır
  (prompt yalnızca `continue`'ya izin verir). Rozetler ve seri yalnızca görev mesajlarını sayar.
- AI cevap veremezse hiçbir şey yazılmaz. AI beklenirken başka bir mesaj sohbeti değiştirdiyse
  (`player_messages` ya da `status` farklıysa) ikinci mesaj yazılmaz, `409` döner.
- Hata listesi ve tekrar destesi sohbet hatalarını da gösterir; yer adı "Chat with Alex",
  `quest_id` `null`'dır.

**API:** `GET /api/chats/options` (sohbet edilebilecek NPC'ler, önerilen konu, aktif görev var mı),
`GET /api/chats` (yeniden eskiye; mesaj yazılmadan bitmiş sohbetler listelenmez), `POST /api/chats` (`201`), `GET /api/chats/{id}` (mesajlar,
düzeltmeler, yardımlar ve özet), `POST /api/chats/{id}/messages` (görev mesajlarıyla aynı hız
sınırı), `POST /api/chats/{id}/finish`. Başka oyuncunun sohbeti `404`'tür. Sıfırlama ve hesap silme
sohbetleri ve mesajlarını siler.

### `message_helps` · uygulandı (#137)

Oyuncunun anlamadığı bir NPC cümlesinin kolaylaştırılmış hâli ya da Türkçesi.

| Alan | Tip | Not |
|---|---|---|
| id | int PK | |
| message_id | int FK → dialogue_messages | cascade, index; yalnızca `role = npc` mesajlar |
| kind | varchar(10) | `simpler`, `turkish` |
| text | text | AI'ın cevabı, en fazla 1200 karakter |
| created_at | timestamptz | |

`(message_id, kind)` tekildir: aynı cümle için AI bir kez çağrılır, sonraki isteklerde saklanan cevap
döner. **API:** `POST /api/dialogue/messages/{id}/help` (`{"kind": "simpler" | "turkish"}`). Başka
oyuncunun ya da olmayan bir mesaj için `404`, oyuncunun kendi mesajı için `422`. Yeni bir istek
diyalogla aynı mesaj sınırını paylaşır (`429`); AI yoksa `200` ile `status: "ai_unavailable"` döner ve
hiçbir şey saklanmaz. Ayrı ve küçük bir AI çağrısıdır (`services/ai/help.py`); diyalog prompt'u
değişmez, NPC cümlesi prompt'a `<npc_line>` etiketleri arasında veri olarak girer. Yardım yalnızca
okumaya yardımdır: beceri puanı, güven, hikâye aksiyonu ve görev hedefleri değişmez.
`GET /api/dialogue/history/{quest_id}` her NPC mesajı için verilmiş yardımları `helps` alanında döner
(ör. `{"turkish": "…"}`), böylece sayfa yenilenince kaybolmazlar. Oyun sıfırlanınca ve hesap
silinirken mesajlardan önce silinir.

### `language_errors` · uygulandı (#12, Learning Engine üzerinden yazılır)

| Alan | Tip | Not |
|---|---|---|
| id | int PK | |
| user_id | int FK → users | cascade, `(user_id, category)` index |
| message_id | int FK → dialogue_messages | cascade, index (#19) |
| category | varchar(30) | `present_simple`, `past_simple`, `question_formation`, `prepositions`, `vocabulary_usage` |
| original | text | |
| corrected | text | |
| explanation | text | tek kısa cümle |
| explanation_language | varchar(2) | `tr`, `en`; varsayılan `tr`, CHECK kısıtlı (#133). Açıklamanın yazıldığı dil, yani isteğin gönderildiği andaki oyuncu ayarı; ayar sonradan değişse de eski açıklama kendi diliyle gösterilir |
| created_at | timestamptz | |

### `skill_observations` · uygulandı (#12; puanlar #16)

Spec'in istediği "öğrenme fırsatı" kaydı. Bir mesaj bir beceriyi kullanma fırsatı verdiyse, kategori
başına bir satır yazılır. Fırsat yoksa satır yoktur. Böylece geçmiş zaman içermeyen bir cümle
Past Simple puanını artırmaz.

| Alan | Tip | Not |
|---|---|---|
| id | int PK | |
| user_id | int FK → users | cascade, `(user_id, category, created_at)` index |
| message_id | int FK → dialogue_messages | cascade, index (#19) |
| category | varchar(30) | `language_errors` ile aynı enum |
| result | varchar(9) | `correct`, `incorrect` |
| created_at | timestamptz | |

Beceri puanları ve tekrar eden hata kuralı (#16) bu kayıtlardan her istekte hesaplanır, ayrı bir
tabloda saklanmaz (aşağıdaki "Beceri puanları" bölümü).

Satırları yalnızca `engines/learning.record_message_analysis()` yazar. `communication_success` false olan
mesaj için `language_errors` ve `skill_observations` satırı yazılmaz (#125). Bir mesajdaki her kategori
tek fırsattır: aynı kategoride hem hata hem doğru kullanım varsa sonuç `incorrect` olur.

**API:** `POST /api/dialogue/message` (`{"message": "..."}`) aktif görevdeki NPC'ye mesaj gönderir.
Akış `services/dialogue.send_message()` içindedir: mesaj kırpılır; boşsa ya da 500 karakteri
aşıyorsa `422`, karakter ya da aktif görev yoksa `409`. Dil modeline yalnızca NPC, görev, seviye,
kısa bir hikâye özeti, son mesajlar ve oyuncunun pratik odağı (bir beceri adı, #20) gider. Cevap doğrulandıktan sonra tek transaction'da oyuncu
mesajı (`communication_success` ile) ve NPC cevabı saklanır, hatalar ve fırsatlar Learning Engine
üzerinden yazılır (mesaj anlaşılmadıysa hiçbiri yazılmaz ve `corrections` boş döner, #125), önerilen hikâye aksiyonu Story Engine'e (`apply_suggested_action`) iletilir. Cevap
`npc_reply`, `communication_success`, `corrections` (`original → corrected` + açıklama ve `explanation_language`; #133),
`feedback`, `story_action` (`suggested`, `accepted`) ve saklanan iki mesajı içerir. Dil modeli
yapılandırılmamışsa, hata verirse ya da geçersiz cevap dönerse yine `200` döner ama
`status: "ai_unavailable"` ve yedek NPC cümlesiyle; hiçbir şey saklanmaz, oyuncu mesajı tekrar
gönderebilir. Görev hedefleri aynı transaction'da işaretlenir (#31).

### `placement_skills` · uygulandı (#120)

Seviye testinin beceri başına sonucu: o becerinin **başlangıç puanı** buradan gelir
([learning-engine.md](learning-engine.md), "Seviye testinden başlangıç puanı").

| Alan | Tip | Not |
|---|---|---|
| id | int PK | |
| user_id | int FK → users | cascade, `(user_id, category)` unique |
| category | varchar(30) | `language_errors` ile aynı enum |
| correct | smallint | doğru cevap sayısı, 0 ile `total` arası |
| total | smallint | sorulan soru sayısı |
| taken_at | timestamptz | |

Satırları yalnızca `services/placement.save_start_scores()` yazar ve yalnızca henüz pratik yapılmamış
beceriler için. Oyun sıfırlanınca silinir.

### `review_cards` · uygulandı (#121)

Tekrar destesindeki bir kartın aralıklı tekrar durumu ([learning-engine.md](learning-engine.md), "Tekrar
destesi"). Kart, oyuncunun **ayrı bir hatasıdır**: kategori, yanlış kelimeler ve düzeltmesi. Aynı hata
birkaç mesajda yapılmışsa tek karttır. Hatalar `language_errors`'ta kalır; bu tablo yalnızca kartın
nerede durduğunu tutar ve satır, kart **ilk kez cevaplandığında** yazılır. Hiç cevaplanmamış kartın
satırı yoktur.

| Alan | Tip | Not |
|---|---|---|
| id | int PK | |
| user_id | int FK → users | cascade, `(user_id, card_key)` unique |
| card_key | varchar(300) | `kategori ␟ yanlış ␟ doğru`, büyük-küçük harf, boşluk ve uçtaki noktalama olmadan (`engines/review.card_key()`) |
| streak | smallint | son yanlıştan beri art arda doğru cevap |
| due_on | date null | kartın yeniden geleceği gün, oyuncunun kendi gününde; öğrenilen kartta null |
| last_reviewed_on | date | son cevabın günü; bir kart günde bir kez cevaplanır |
| reviews | int | toplam cevap (en az 1) |
| correct_reviews | int | doğru cevap, 0 ile `reviews` arası |
| updated_at | timestamptz | |

`language_errors`'a yabancı anahtarla değil anahtarla bağlıdır: kart aynı hatanın en yeni örneğini
gösterir ve oyuncu hatayı yeniden yapınca kartın durumu kaybolmaz. Satırları yalnızca
`services/review.answer_card()` yazar. Oyun sıfırlanınca ya da hesap silinince silinir
(`PROGRESS_MODELS`).

**API:** `GET /api/learning/review` bugünün kartlarını (`cards`: `error_id`, `category`, `original`,
`sentence`, `quest_title`, `is_new`, `streak`; düzeltme gönderilmez) ve sayıları (`answered_today`,
`cards_per_day`, `later`, `over_limit`, `learned`, `next_due_on`) döner. `POST
/api/learning/review/{error_id}/answer` (`{"answer": "..."}`, 1–500 karakter) cevabı sunucuda kontrol
eder, kartın yeni gününü yazar ve düzeltmeyi açıklamasıyla döner; oyuncunun olmayan ya da kart
olamayan hata `404`, bugünün destesinde olmayan kart (bugün cevaplanmış, sonraki güne kalmış,
öğrenilmiş ya da günlük sınırın dışında) `409`. Günler `X-Time-Zone` başlığındaki saat dilimiyle
sayılır. `GET /api/learning/words` oyuncunun başladığı görevlerin London notes ifadelerini
(`quests`: `quest_id`, `quest_title`, `chapter`, `chapter_title`, `location_name`, `notes`) başladığı
sırayla döner. `GET /api/learning/rules` her beceri için kural kartını (`app/content/rules.json`)
döner.

### Beceri puanları · uygulandı (#16, tablo yok)

Planda bir `skill_scores` tablosu vardı. Uygulamada **tablo yoktur**: puanlar, tekrar eden hatalar
ve öğrenme hedefi her istekte `skill_observations`, `placement_skills` ve oyuncunun son mesajlarından
`engines/learning.py` ile hesaplanır. Nedenleri: puan zaten bu kayıtlardan yeniden üretilebilir bir
özetti; saklanan bir kopya her mesajda güncellenmek zorunda kalır ve kayıtlarla çelişebilirdi; formül
değişince eski satırları yeniden hesaplamak gerekirdi. Oyuncu başına kayıt sayısı küçük olduğu için
hesap ucuzdur. Gerekirse ileride önbellek olarak eklenebilir; API değişmez.

Formül, eşikler ve öğrenme hedefi seçimi [learning-engine.md](learning-engine.md) içindedir.

**API:** `GET /api/learning/skills` her kategori için `score` (0–100), `start_score`, `from_level_test`, `status` (`not_practised`,
`weak`, `developing`, `strong`), `opportunities`, `correct_count`, `error_count`, son 10 mesajdaki hata
sayısı (`recent_mistakes`), `repeated` ve `last_practiced_at` döner; ayrıca tekrar eden hata kategorileri
(`repeated_mistakes`) ve puan bantları (`bands`: `status`, `lowest`, `highest`). `GET /api/learning/recommendations` sıradaki öğrenme hedefini (`target`:
`category`, `reason`, oyuncuya gösterilecek `message` (hataya dayanan hedefte son hatadan bir örnekle), `score`) ve beş kategorinin tam sırasını
(`ranking`) döner; seviye gerektiği için karakter yoksa `404`. `GET /api/learning/errors` oyuncunun
hatalarını en yeniden eskiye, görev adıyla döner (`category` süzgeci, `limit` 1–100 varsayılan 20,
`offset`; cevapta `total`). Hepsi yalnızca token'daki oyuncunun verisini okur.

### `story_states` · uygulandı (#13)

| Alan | Tip | Not |
|---|---|---|
| id | int PK | |
| user_id | int FK → users | unique, cascade |
| chapter | int | |
| current_location_id | int FK → locations, null | son başlatılan görevin mekânı |
| flags | JSON | kararların açtığı bayrak slug'ları, ör. `["helped_alex"]` |
| ending | varchar(40), null | ulaşılan son |
| updated_at | timestamptz | |

Karakter oluşturulduğunda aynı transaction'da bir kez yaratılır (bölüm 1, bayrak yok); karakteri
düzenlemek sıfırlamaz. Migration, bu tablodan önce oluşturulmuş karakterler için de başlangıç
durumunu ekler. Görev başlatılınca `current_location_id` görevin mekânına geçer. Görev
tamamlanınca bölüm yeniden hesaplanır: hâlâ oynanabilecek (`available` ya da `active`) görevlerin
en küçük bölümü; hiçbiri kalmadıysa son tamamlanan bölüm.

### `npc_relationships` · uygulandı (#13)

| Alan | Tip | Not |
|---|---|---|
| id | int PK | |
| user_id | int FK → users | cascade |
| npc_id | int FK → npcs | `(user_id, npc_id)` unique |
| trust | int | 0–100, Story Engine sınırlar; veritabanında da CHECK var |

Satırı olmayan NPC'nin güveni 0'dır. Güven yalnızca Story Engine üzerinden değişir
(`services/story.py`): görev tamamlanınca şablondaki `rewards.trust` aynı transaction'da eklenir
(tamamlama bir kez yapılabildiği için ödül de bir kez gelir), AI'nın önerdiği aksiyon
`apply_story_action()` ile süzülür, kararlar (#17) da aynı yolu kullanır.

**API:** `GET /api/story/state` oyuncunun bölümünü, mekânını (`{slug, name}` ya da `null`),
bayraklarını, sonunu ve her NPC için `{slug, name, trust}` listesini döner. Karakter yoksa `404`.
NPC'lerin prompt bilgileri (`personality`, `knows`) bu cevapta yoktur.

### `story_decisions` · uygulandı (#17)

| Alan | Tip | Not |
|---|---|---|
| id | int PK | |
| user_id | int FK → users | cascade |
| quest_template_id | int FK → quest_templates | |
| decision_key | varchar(60) | şablondaki karar noktası |
| choice | varchar(60) | şablondaki seçeneklerden biri |
| created_at | timestamptz | |

`(user_id, quest_template_id, decision_key)` unique'tir. Aynı karar iki kez verilemez.

Karar yalnızca başlatılmış (aktif ya da tamamlanmış) bir görev için verilebilir
(`POST /api/story/decision`). Seçeneğin etkileri (bayraklar ve güven) Story Engine'in
`apply_decision()` fonksiyonuyla `story_states.flags` ve `npc_relationships` tablolarına yazılır.
`GET /api/story/decisions/{quest_id}` seçenekleri etkileri olmadan döner. Hikâye sonu
`choose_ending()` fonksiyonunda, `endings.json` sırasıyla seçilir.

### `exercise_rounds` ve `exercise_answers` · uygulandı (#176)

Alıştırma atölyesinin turları ve cevapları ([learning-engine.md](learning-engine.md), "Alıştırma
atölyesi"). Sorular veritabanında değil, `app/content/exercises/` içindedir; satırlar yalnızca sorunun
anahtarını tutar: kimliği ve sorunun içeriğinden çıkan kısa bir işaret (`ps_a1_01.361804ce`). Sorunun
cümlesi ya da cevapları değişirse anahtar da değişir ve soru herkes için yeni bir soru olur; eski bir
sonuç hiçbir zaman yeni cevabın yanında gösterilmez. Yalnızca açıklama değişirse anahtar aynı kalır.
İşaret doğru cevaptan da hesaplandığı için sunucudan çıkmaz: sayfa ve dışa aktarılan dosya yalnızca kimliği
(`ps_a1_01`) görür.

`exercise_rounds`:

| Alan | Tip | Not |
|---|---|---|
| id | int PK | |
| user_id | int FK → users | cascade, index |
| category | varchar(30) | beş beceriden biri |
| level | varchar(2) | `A1`, `A2`, `B1`, `B2` |
| status | varchar(10) | `active`, `finished` |
| exercise_ids | json | turun soru anahtarları, gösterildikleri sırayla |
| shuffle_key | varchar(32) | seçeneklerin ve kelimelerin karışık sırasını belirleyen rastgele gizli değer; sayfaya da dışa aktarılan dosyaya da girmez |
| started_at | timestamptz | |
| finished_at | timestamptz, null | |

`exercise_answers`:

| Alan | Tip | Not |
|---|---|---|
| id | int PK | cevapların sırasıdır; bir sorunun son cevabı en büyük kimliktir |
| user_id | int FK → users | cascade, `(user_id, exercise_id)` index |
| round_id | int FK → exercise_rounds | cascade, `user_id` ile birlikte (`fk_exercise_answers_round_user`), yani cevap ile turun oyuncusu hep aynıdır; `(round_id, exercise_id)` unique |
| exercise_id | varchar(40) | sorunun anahtarı |
| answer | varchar(200) | oyuncunun yazdığı |
| correct | boolean | cevap verildiği andaki sonuç |
| answered_at | timestamptz | |

- Oyuncunun aynı anda tek açık turu olur (`uq_exercise_rounds_one_active_per_user`).
- Bir turda soruya verilen **ilk cevap** sayılır; aynı istek yeniden gelirse kayıtlı sonuç döner.
- Sonradan dosyadan çıkarılan ya da değiştirilen bir soru turda gösterilmez; turun geri kalanı bitirilebilir.
  Cevaplanacak soru kalmadıysa tur bitmiş sayılır ve yeni tur açılınca `finished` yazılır.
- Tur ve cevapları tek sorguyla okunur; aynı anda gelen son cevap yarım bir sonuç göstermez.
- Satırlar oyun sıfırlanınca ya da hesap silinince silinir (`PROGRESS_MODELS`).

### `reading_answers` · uygulandı (#188)

Okuma köşesinin cevapları ([learning-engine.md](learning-engine.md), "Okuma köşesi"). Metinler ve sorular
veritabanında değil, `app/content/reading/` içindedir.

| Alan | Tip | Not |
|---|---|---|
| id | int PK | |
| user_id | int FK → users | cascade |
| text_id | varchar(40) | metnin kimliği (`a2_night_bus`) |
| question_id | varchar(20) | sorunun anahtarı: sırası ve içeriğinden çıkan kısa bir işaret (`q2.361804ce`) |
| answer | varchar(300) | oyuncunun seçtiği cevap |
| correct | boolean | cevap verildiği andaki sonuç |
| answered_at | timestamptz | |

- `(user_id, text_id, question_id)` unique'tir (`uq_reading_answers_user_question`): **ilk cevap** sayılır, aynı
  istek yeniden gelirse kayıtlı sonuç döner. Oyuncunun cevaplarını okuyan sorgular da bu index'i kullanır.
- Metnin durumu ayrıca saklanmaz: hiç cevap yoksa yeni, bir kısmı cevaplandıysa yarım, hepsi cevaplandıysa okunmuştur.
- Bir soru ya da cevabı değişirse anahtarı da değişir ve soru yeniden açılır. Yalnızca notu değişirse aynı kalır.
  İşaret doğru cevaptan da hesaplandığı için sunucudan çıkmaz; sayfa ve dışa aktarılan dosya yalnızca `q2` görür.
- Satırlar oyun sıfırlanınca ya da hesap silinince silinir (`PROGRESS_MODELS`).

### `player_badges` · uygulandı (#93)

| Alan | Tip | Not |
|---|---|---|
| id | int PK | |
| user_id | int FK → users | cascade |
| badge_slug | varchar(40) | `app/content/badges.json` içindeki rozetin slug'ı |
| earned_at | timestamptz | rozetin kazanıldığı an |

`(user_id, badge_slug)` unique'tir: bir rozet bir oyuncuya bir kez verilir. Kayıt
`INSERT … ON CONFLICT DO NOTHING RETURNING id` ile yapılır; aynı anda iki istek aynı rozeti kazanırsa
yalnızca satırı gerçekten yazan istek rozeti "yeni" diye bildirir.

Rozet kataloğu veritabanında değil, içerik dosyasındadır. Koşullar `engines/badges.py` içinde,
mevcut tablolardan hesaplanır, bu yüzden seri için ayrı bir sütun yoktur: seri, oyuncunun
`dialogue_messages` tablosundaki mesajlarının, oyuncunun saat dilimine çevrilen günlerinden çıkarılır (zamanlar UTC saklanır). Oyun sıfırlanınca mesajlar
silindiği için seri de sıfırlanır; rozetler de `PROGRESS_MODELS` listesinde olduğu için silinir.

## Modüller arası sınırlar

| Modül | Okur | Yazar | AI'ya bağlı mı? |
|---|---|---|---|
| AI servisi (`services/ai`) | Prompt için verilen bağlam | Hiçbir tablo | Evet. Sadece doğrulanmış `DialogueAnalysis` döner |
| Learning Engine (`engines/learning.py`) | `skill_observations`, `language_errors`, `placement_skills`, oyuncunun `dialogue_messages` | `language_errors`, `skill_observations` | Hayır |
| Tekrar destesi (`engines/review.py`, `services/review.py`) | `language_errors`, oyuncunun `dialogue_messages`, `review_cards` | `review_cards` | Hayır. Cevap Python'da, kayıtlı düzeltmeyle karşılaştırılır |
| Alıştırma atölyesi (`engines/exercises.py`, `services/exercises.py`) | `app/content/exercises/`, `exercise_rounds`, `exercise_answers`; öneri için Learning Engine | `exercise_rounds`, `exercise_answers` | Hayır. Cevap Python'da, soru dosyasındaki kabul listesiyle karşılaştırılır |
| Okuma köşesi (`engines/reading.py`, `services/reading.py`) | `app/content/reading/`, `reading_answers`, oyuncunun seviyesi | `reading_answers` | Cevaplar hayır: içerik dosyasındaki doğru seçenekle karşılaştırılır. Yalnızca isteğe bağlı "kendi cümlelerinle anlat" adımı AI'ya gider ve saklanmaz |
| Story Engine (`engines/story.py`) | `story_states`, `npc_relationships`, `story_decisions`, `quest_progress`, `quest_templates` | `story_states`, `npc_relationships`, `story_decisions` | Hayır. AI'nın önerdiği aksiyonu şablonun whitelist'ine göre kabul ya da reddeder |
| Adaptive Quest Engine (`engines/quest.py`) | Learning ve Story Engine'in sonuçları, `quest_templates` | Hiçbir tablo | Hayır. Sadece öneri ve gerekçe döner |
| Progression (`engines/progression.py`) | `quest_progress`, `player_profiles` | `player_profiles.xp`, `level`, `quest_progress.xp_awarded` | Hayır |
| Rozetler (`engines/badges.py`, `services/badges.py`) | `dialogue_messages`, `language_errors`, `quest_progress`, `npc_relationships`, `story_states`, `reading_answers` | `player_badges` | Hayır. Mesaj ya da görev commit edildikten sonra çalışır; hata verirse asıl işlem bozulmaz |

Bir diyalog mesajında akış şöyledir: router mesajı alır → AI servisi analiz eder → Learning Engine
hata ve fırsatları kaydeder → Story Engine önerilen aksiyonu doğrular → görev hedefleri güncellenir.
Bu adımlar tek transaction içinde yapılır. AI hata verirse hiçbir tablo değişmez.

## Kullanıcı verisini silme

Tüm oyuncu tabloları `users`'a `ON DELETE CASCADE` ile bağlıdır. Bir hesabı silmek, ona ait tüm
oyun ve öğrenme verisini siler. Hesabı koruyup yalnızca ilerlemeyi sıfırlamak için `POST /api/player/reset` kullanılır (#29).

## Kullanıcı verisini dışa aktarma

`GET /api/player/export` (#135) oyuncunun bütün satırlarını tek bir JSON belgesinde döner
(`app/services/player_export.py`). Satırların her sütunu kopyalanır, yani mevcut bir tabloya eklenen yeni
sütun kendiliğinden dosyaya girer. Yeni bir tablo ise girmez: `tests/test_player_export.py`, içerik
tabloları (`locations`, `npcs`, `quest_templates`) ve `users` dışındaki her tablonun bir bölümde
(`SINGLE_ROW_SECTIONS`, `LIST_SECTIONS`) ya da bir görevin içinde (`NESTED_MODELS`) dışa aktarıldığını
denetler. `users`'tan yalnızca `email` ve `created_at` alınır; `password_hash`, `token_version` ve
`user_id` hiçbir satırda yoktur. Tarihler UTC'dir. Belge istek anında üretilir, saklanmaz.
Alıştırma turunun gizli karıştırma değeri (`shuffle_key`, #176) de dosyaya girmez.
