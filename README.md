# SpeakQuest

**Your Words Change The Story**

SpeakQuest, İngilizce öğrenmeyi interaktif bir macera oyununa dönüştüren, yapay zekâ destekli,
web tabanlı bir dil öğrenme platformudur. Oyuncu Londra'ya yeni taşınmış bir karakteri
canlandırır, yapay zekâ destekli karakterlerle (NPC) İngilizce konuşur, görevleri tamamlar ve
verdiği kararlarla hikâyenin gidişatını değiştirir.

Sistem oyuncunun dil hatalarını takip eder ve sonraki görevleri bu hatalara göre seçer.
Örneğin oyuncu geçmiş zamanda sürekli hata yapıyorsa, hikâyenin doğal akışı içinde geçmiş zaman
kullanmayı gerektiren yeni bir görev açılır.

> **Proje durumu:** MVP uçtan uca oynanabilir: kayıt ve giriş, karakter, şehir haritası ve 4 mekân,
> AI destekli NPC diyaloğu ve hata analizi, Learning Engine, Story Engine, Adaptive Quest Engine,
> 10 görev ve 4 hikâye sonu. MVP'den sonra dört İngilizce seviyesi, seviye testi, tekrar destesi, NPC'lerle
> serbest sohbet, dinleme modu, dinleyip yazma, okuma köşesi, rozetler ve haftalık hedef eklendi. Teslim sürümü `v1.0.0`'dır (#23).

---

## İçindekiler

- [Projenin Amacı](#projenin-amacı)
- [Hedef Kitle](#hedef-kitle)
- [Nasıl Çalışır](#nasıl-çalışır)
- [Temel Sistemler](#temel-sistemler)
- [Kapsam (MVP)](#kapsam-mvp)
- [Teknolojiler](#teknolojiler)
- [Mimari](#mimari)
- [Klasör Yapısı](#klasör-yapısı)
- [Kurulum ve Çalıştırma](#kurulum-ve-çalıştırma)
- [Kullanım](#kullanım)
- [Seviye testi](#seviye-testi)
- [Sesli giriş ve NPC seslendirmesi](#sesli-giriş-ve-npc-seslendirmesi)
- [Serbest sohbet](#serbest-sohbet)
- [Tekrar destesi, My words ve kural kartları](#tekrar-destesi-my-words-ve-kural-kartları)
- [Listen and write](#listen-and-write)
- [Reading corner](#reading-corner)
- [Alıştırma atölyesi](#alıştırma-atölyesi)
- [Rozetler ve günlük seri](#rozetler-ve-günlük-seri)
- [Verilerimi nasıl silerim?](#verilerimi-nasıl-silerim)
- [API Özeti](#api-özeti)
- [Güvenlik başlıkları](#güvenlik-başlıkları)
- [Test](#test)
- [Geliştirme Süreci](#geliştirme-süreci)
- [Yol Haritası](#yol-haritası)
- [Ekip](#ekip)

---

## Projenin Amacı

Geleneksel dil öğrenme uygulamaları çoğunlukla kelime ezberine, testlere ve birbirinden bağımsız
alıştırmalara dayanır. SpeakQuest şu problemlere çözüm getirmeyi hedefler:

- İngilizce konuşma pratiği yapacak bir ortam bulamamak.
- Öğrenme sürecinin monotonlaşması ve motivasyon kaybı.
- Sürekli tekrarlanan hataların takip edilmemesi.
- İçeriğin öğrencinin ihtiyaçlarına göre değişmemesi.
- Öğrenilen İngilizcenin gündelik hayat senaryolarına aktarılamaması.

Temel fikir: Kullanıcı yalnızca İngilizce öğrenmez; İngilizceyi kullanarak hikâyenin içinde
yaşar ve hikâyeyi değiştirir. SpeakQuest bir chatbot değil, öğrencinin eksiklerini analiz eden,
görevleri kişiselleştiren ve kararlarını hatırlayan bir öğrenme oyunudur.

## Hedef Kitle

- A1–B2 seviyesinde İngilizce öğrenenler. Dört seviyede de aynı 10 görev oynanır; NPC oyuncunun seviyesine
  göre konuşur: A1'de çok kısa ve basit cümleler kurar, takılan oyuncuya kolay bir soruyla yardım eder; B2'de
  doğal hızda, deyimlerle konuşur (#113).
- Üniversite öğrencileri.
- İngilizce konuşma pratiği yapmak isteyenler.
- Oyunlaştırılmış öğrenmeyi tercih eden kullanıcılar.

## Nasıl Çalışır

1. Kullanıcı kayıt olur ve karakterini oluşturur (ad, avatar, İngilizce seviyesi, öğrenme hedefi).
2. Güneydoğu Londra'daki mahallesinin 2D haritasından ya da dashboard'dan başlangıç görevini oynar; görev
   bitince yeni görevler ve mekânlar açılır.
3. Haritadan bir mekâna girer (Apartment, Café, Office, Market) ve oradaki NPC ile İngilizce yazışır.
   NPC'ler İngiliz İngilizcesi konuşur; ekrandaki **London notes** paneli görevin yerel kelimelerini
   (flat, queue, council tax…) kısaca açıklar.
4. Yapay zekâ NPC'nin cevabını üretir ve kullanıcının mesajını dil bilgisi açısından analiz eder.
5. Backend hataları kaydeder, beceri puanlarını ve hikâye durumunu günceller.
6. Görev tamamlandığında XP kazanılır ve sistem, oyuncunun zayıf olduğu konuya göre sonraki görevi seçer.

**Örnek:** _The Job Interview_ görevinde mülakatçı sorar:

> **NPC:** Can you tell me about your previous experience?
> **Oyuncu:** Last year I work in a restaurant.

Sistem hatayı **Past Simple** olarak işaretler ve _"Last year I worked in a restaurant."_ önerisini
gösterir. Ancak mesaj anlaşılır olduğu için görev başarısız sayılmaz: **iletişim başarısı ile dil
bilgisi doğruluğu ayrı değerlendirilir.** Daha sonra oyuncuya _The Missing Backpack_ görevi açılabilir:
bir arkadaşın çantası kaybolmuştur ve oyuncu dün olanları anlatarak yardım eder. Böylece geçmiş zaman
pratiği hikâyenin içine yerleşir.

## Temel Sistemler

### Learning Engine (Adaptif Öğrenme)

Kullanıcının mesajlarındaki hataları kategorilere ayırır, hangi hataların tekrarlandığını takip eder,
güçlü ve zayıf becerileri belirler ve zaman içindeki gelişimi ölçer. İlk sürümde desteklenen kategoriler:

| Kategori | Örnek hata | Düzeltme |
|---|---|---|
| Present Simple | She go to work every day. | She goes to work every day. |
| Past Simple | Yesterday I go to school. | Yesterday I went to school. |
| Question Formation | Where you live? | Where do you live? |
| Prepositions | I am good in English. | I am good at English. |
| Vocabulary Usage | Can you make me a favor? | Can you do me a favor? |

Yapay zekâ hataları **tespit eder**; hata sıklığı, önceliklendirme, gelişim takibi ve sonraki öğrenme
hedefinin seçimi Python ile yazılan Learning Engine tarafından yapılır. Puan formülü, tekrar eden hata kuralı ve
hedef seçimi [docs/learning-engine.md](docs/learning-engine.md) içinde açıklanır.

### Story Engine (Dinamik Hikâye)

Oyuncunun konumunu, aktif ve tamamlanmış görevlerini, NPC'lerle ilişkisini (güven puanı), verdiği
kararları ve hikâyenin hangi bölümde olduğunu yönetir. Yeni görevlerin açılma koşullarını kontrol
eder ve farklı hikâye sonlarını belirler. Örneğin bir karaktere yardım etmek güven puanını artırır ve
yeni bir görevin kilidini açar; yardım etmemek farklı bir olaya yol açar.

### Adaptive Quest Engine

Learning Engine ve Story Engine'i birleştirerek bir sonraki görevi seçer. Seçim rastgele değildir;
şu kriterlere bakılır: dil seviyesi, tekrar eden hata kategorileri, önceki görevler, hikâye durumu,
görev ön koşulları, NPC ilişkileri ve son çalışılan konular. İlk sürümde görevler önceden hazırlanmış
şablonlardan seçilir; yapay zekâ bu şablonların diyaloglarını kişiselleştirir.
Kurallar ve puanlama [docs/quest-engine.md](docs/quest-engine.md) içindedir.

### Yapay Zekânın Rolü ve Sınırları

Yapay zekâ NPC diyaloglarını üretir, kullanıcı mesajını anlar ve dil hatalarını analiz eder. Cevaplar
yapılandırılmış JSON olarak alınır ve backend tarafından doğrulanır:

```json
{
  "npc_reply": "That sounds great! What did you do there?",
  "communication_success": true,
  "detected_errors": [
    {
      "category": "past_simple",
      "original": "Last year I work in a restaurant.",
      "corrected": "Last year I worked in a restaurant.",
      "explanation": "Geçmişte tamamlanmış olaylarda fiilin geçmiş zaman biçimi kullanılır."
    }
  ],
  "correctly_used": ["prepositions"],
  "feedback": "Good answer! Remember to use the past form of the verb.",
  "suggested_story_action": "interview_positive",
  "objectives_met": ["describe_experience"]
}
```

Güvenlik ve tutarlılık için şu kurallar uygulanır:

- XP, seviye, görev tamamlama ve hikâye durumu **yalnızca backend** tarafından hesaplanır.
  Yapay zekâ oyun durumunu doğrudan değiştiremez.
- `suggested_story_action` yalnızca bir öneridir; nihai kararı Story Engine verir.
- Anlaşılmayan bir mesajda düzeltme gösterilmez ve beceri puanları değişmez: ne denmek istendiği
  bilinmediği için yapay zekânın düzeltmesi yalnızca bir tahmindir. Oyuncu bunun yerine neyin
  anlaşılmadığını ve örnek bir cevabı görür, ipucu paneli de kendiliğinden açılır.
- Düzeltilmiş cümleyi yeniden yazmak (**Write it correctly**) pratiktir; beceri puanına sayılmaz.
- `objectives_met` yalnızca bir iddiadır; hangi hedefin karşılandığına backend karar verir.
  Yalnızca anlaşılan mesajlar ve görevin kendi hedefleri sayılır.
- Doğrulanmamış AI cevabı veritabanına veya oyun durumuna uygulanmaz.
- API anahtarları frontend kodunda bulunmaz, backend ortam değişkenlerinde saklanır.
- AI servisi hata verdiğinde uygulama çökmez, kullanıcıya anlaşılır bir mesaj gösterilir.

NPC'ler oyuncunun en çok ihtiyaç duyduğu yapıyı doğal biçimde kullandıracak sorular sorar: Learning
Engine oyuncunun kendi hatalarından bir hedef beceri seçer (yeni oyuncuda sahnenin becerisi), prompt
NPC'ye bu yapıyı gerektiren sorular sordurur ([docs/learning-engine.md](docs/learning-engine.md)).

Hata analizinin doğruluğu etiketli 53 cümle ve 12 cümlelik bir kontrol setiyle ölçülmüştür: anlaşılır
ama küçük hatalı cümlelerin hiçbiri yanlışlıkla "anlaşılmadı" sayılmadı ve ana setteki hatalı cümlelerin
%97'sinde doğru kategori bulundu. Yöntem, önce/sonra karşılaştırması ve sınırlar:
[docs/evaluation/results.md](docs/evaluation/results.md).

## Kapsam (MVP)

İlk sürüm küçük ama uçtan uca çalışan bir oyundur.

**MVP'de olanlar** (hepsi tamamlandı)

- Kayıt, giriş ve oturum yönetimi
- Karakter oluşturma
- Ana dashboard (profil, seviye, XP, aktif görev, gelişim)
- 2D şehir haritası ve 3 mekân: **Café, Apartment, Office**
- 3 NPC ve 5 temel görev (hikâye, görevler ve sonlar: [docs/story-bible.md](docs/story-bible.md))
- MVP'den sonra eklenen: **rozetler ve günlük seri** (aşağıda "Rozetler ve günlük seri")
- MVP'den sonra eklenen: 4. mekân **Riverside Market**, yeni NPC **Rosa**, 3 yeni görev ve
  toplam 4 farklı son; diyalogda tarayıcı üzerinden sesli giriş ve NPC seslendirmesi
- MVP'den sonra eklenen: **Londra teması** (hikâye Londra'da geçer, NPC'ler İngiliz İngilizcesi konuşur,
  her görevde Londra notları; ayrıntı [docs/story-bible.md](docs/story-bible.md#londra-notları))
- MVP'den sonra eklenen: **dört İngilizce seviyesi** (A1, A2, B1, B2). Aynı 10 görev her seviyede oynanır,
  NPC oyuncunun seviyesine göre konuşur; seviye testi de dört seviyeden birini önerir (#113)
- MVP'den sonra eklenen: Present Simple ve Question Formation için karar istemeyen iki görev,
  **The House Meeting** (Alex) ve **A Weekend Away** (Olivia). Kararlarda "hayır" diyen oyuncuya da
  açılırlar ve sonları değiştirmezler (#140)
- MVP'den sonra eklenen: **tekrar destesi**, kelime ve kural kartları (#121), NPC cümlesinin kolay hâli ve
  Türkçesi (#137), görevi biten NPC'lerle **serbest sohbet** (#139), verileri indirme (#135), isteğe bağlı
  **haftalık hedef** (#141), **dinleme modu** ve düzeltilen cümleyi sesli söyleme (#138)
- MVP'den sonra eklenen: **alıştırma atölyesi** (Practice sayfası), bir beceride 10 soruluk kısa turlar (#176, #177)
- MVP'den sonra eklenen: **alıştırma geçmişi**, biten turlar, gelişim grafiği ve yanlışlardan tur açma (#186)
- MVP'den sonra eklenen: atölyeye **eşleştirme sorusu** ve 100 yeni soru (#185)
- Yapay zekâ destekli yazılı diyalog ve İngilizce hata analizi
- Learning Engine ve Story Engine
- Kullanıcıya göre görev seçimi
- XP ve seviye sistemi
- Öğrenme gelişimi (Learning Progress) ekranı
- Quest Journal (aktif, tamamlanan ve kilitli görevler)
- İki farklı hikâye sonu (bugün dört)

**MVP dışında bırakılanlar** (sonraki sürümlere)

- 3D oyun dünyası ve serbest karakter hareketi
- Gerçek zamanlı çok oyunculu sistem
- Sunucu tarafında ses kaydı ve telaffuz analizi
- Gelişmiş karakter animasyonları
- Mobil uygulama
- Kendi dil modelimizi eğitmek
- Ödeme sistemi

## Teknolojiler

| Katman | Teknoloji |
|---|---|
| Frontend | HTML5, CSS3, JavaScript, Bootstrap |
| Backend | Python, FastAPI, REST API |
| Veritabanı | PostgreSQL, SQLAlchemy ORM |
| Yapay Zekâ | Google Gemini API ([karar belgesi](docs/decisions/0001-ai-provider.md)) |
| Altyapı | Docker, Docker Compose, Alembic (migration), GitHub Actions (CI) |
| Araçlar | Git, GitHub, VS Code, Postman, pytest |

Frontend bilinçli olarak framework kullanmadan (React, Vue vb. olmadan) saf HTML, CSS, JavaScript ve
Bootstrap ile geliştirilir.

## Mimari

```mermaid
flowchart LR
    U[Kullanıcı<br/>Tarayıcı] -->|REST / JSON| API[FastAPI Backend]
    API --> AUTH[Auth & Player]
    API --> DLG[Dialogue Service]
    DLG -->|kontrollü bağlam| AI[(LLM API<br/>Gemini)]
    AI -->|yapılandırılmış JSON| VAL[Cevap Doğrulama]
    VAL --> LE[Learning Engine]
    VAL --> SE[Story Engine]
    LE --> QE[Adaptive Quest Engine]
    SE --> QE
    AUTH --> DB[(PostgreSQL)]
    LE --> DB
    SE --> DB
    QE --> DB
```

Bir mesajın yolculuğu:

1. Frontend, kullanıcının mesajını `POST /dialogue/message` ile gönderir.
2. Backend aktif görevi, NPC'yi ve hikâye durumunu veritabanından alır.
3. Yapay zekâya yalnızca gerekli bağlam gönderilir.
4. Gelen JSON doğrulanır; geçersizse bir kez daha istenir. Yine olmazsa hiçbir şey kaydedilmez ve oyuncudan
   mesajını yeniden göndermesi istenir.
5. Learning Engine hataları kaydeder ve beceri puanlarını günceller.
6. Story Engine önerilen aksiyonun kurallara uygun olup olmadığını kontrol eder ve durumu günceller.
7. Frontend NPC cevabını ve varsa geri bildirimi gösterir.

## Klasör Yapısı

```
SPEAKQUEST/
├── .github/
│   ├── workflows/ci.yml            # her PR'da testleri, migration'ları ve kod denetimini çalıştıran GitHub Actions
│   ├── dependabot.yml              # aylık, gruplanmış bağımlılık güncelleme PR'ları
│   ├── ISSUE_TEMPLATE/             # görev ve hata şablonları
│   └── pull_request_template.md
├── src/
│   ├── api/                        # FastAPI backend
│   │   ├── app/
│   │   │   ├── main.py             # uygulama girişi, router'lar ve frontend servisi
│   │   │   ├── core/               # ayarlar, veritabanı bağlantısı, yardımcılar
│   │   │   ├── models/             # SQLAlchemy modelleri
│   │   │   ├── schemas/            # Pydantic şemaları
│   │   │   ├── routers/            # REST endpointleri (/api/...)
│   │   │   ├── services/ai/        # LLM istemcisi ve prompt'lar
│   │   │   ├── engines/            # learning, story, quest motorları ve hata kategorileri
│   │   │   └── content/            # hikâye içeriği (JSON) ve seed komutu
│   │   ├── alembic/                # veritabanı migration'ları
│   │   ├── scripts/                # AI sağlayıcı karşılaştırması, hata analizi değerlendirmesi, demo oyuncuları ve maliyeti
│   │   ├── tests/                  # pytest testleri
│   │   ├── Dockerfile
│   │   ├── requirements.txt        # çalışma bağımlılıkları
│   │   ├── requirements-dev.txt    # test ve kod denetimi bağımlılıkları
│   │   └── ruff.toml               # backend kod denetimi kuralları
│   └── frontend/                   # HTML, CSS, JS, Bootstrap
│       ├── index.html              # landing sayfası
│       ├── pages/                  # diğer sayfalar
│       ├── css/                    # main.css (tasarım değişkenleri, ortak bileşenler), notebook.css (defter tasarımı)
│       ├── js/                     # api istemcisi, durum yönetimi, ortak bileşenler, sayfa betikleri
│       ├── tests/                  # Node ile çalışan ön yüz birim testleri
│       └── assets/                 # logo, portreler, avatarlar, sahneler
├── docs/
│   ├── data-model.md               # veritabanı tabloları ve modüller arası sınırlar
│   ├── story-bible.md              # hikâye, görevler ve içerik formatı
│   ├── learning-engine.md          # beceri puanı, tekrar eden hata ve hedef seçimi
│   ├── quest-engine.md             # görev önerisi kuralları ve puanlama
│   ├── placement-test.md           # seviye testinin soruları ve puanlaması
│   ├── design-system.md            # renkler, tipografi, bileşenler, erişilebilirlik
│   ├── demo.md                     # sunum senaryosu ve gerçek AI ile oynanış
│   ├── decisions/                  # mimari kararlar (ör. AI sağlayıcısı seçimi)
│   ├── evaluation/                 # hata analizi değerlendirme seti ve sonuçları
│   └── screenshots/                # ekran görüntüleri
├── scripts/lint.sh                 # CI'daki kod denetimleri tek komutta
├── eslint.config.js, package.json  # yalnızca geliştirme için ESLint (frontend'in derleme adımı yok)
├── docker-compose.yml              # PostgreSQL + API geliştirme ortamı
├── .env.example                    # örnek ortam değişkenleri (gerçek anahtar içermez)
└── README.md
```

## Kurulum ve Çalıştırma

### Docker ile (önerilen)

**Gereksinimler:** Git ve [Docker Desktop](https://www.docker.com/products/docker-desktop/).

```bash
git clone https://github.com/emirulasozdag/SPEAKQUEST.git
cd SPEAKQUEST
docker compose up --build
```

| Adres | İçerik |
|---|---|
| http://localhost:8000 | Uygulama (frontend) |
| http://localhost:8000/api/docs | Otomatik API dokümantasyonu (Swagger) |
| http://localhost:8000/api/health | API, veritabanı, şema ve AI durumu |

`.env` dosyası olmadan da geliştirme varsayılanlarıyla çalışır. Değerleri değiştirmek için
`.env.example` dosyasını `.env` olarak kopyalayın. `.env` dosyası `.gitignore` içindedir ve asla
commitlenmez. Kod ve sayfa değişiklikleri container yeniden başlatılmadan yansır. Durdurmak için
`docker compose down` kullanılır.

**AI (NPC diyaloğu) için:** `.env` içine `AI_PROVIDER=gemini` ve kendi `AI_API_KEY` değerinizi yazın
(ücretsiz anahtar: <https://aistudio.google.com/apikey>), sonra `docker compose up -d` çalıştırın. Anahtar boşsa
oyun yine açılır ama NPC'lerle konuşulamaz, yani görev bitirilemez: diyalog ekranı AI'ın kurulu olmadığını söyler,
yazılan metin kutuda kalır ve oyunda hiçbir şey değişmez. Oyunu anahtarsız gezmek için aşağıdaki demo oyuncularını
kullanın. Bir oyuncu mesajı için yapılan AI çağrıları (tekrar deneme ve
düzeltme denemesi dahil) toplam `AI_MESSAGE_BUDGET_SECONDS` (varsayılan 30) saniyede biter; sağlayıcı daha yavaşsa
oyuncu mesajını yeniden göndermesini isteyen bir uyarı görür. Model adı `AI_MODEL` ile değiştirilebilir; seçim gerekçesi
[docs/decisions/0001-ai-provider.md](docs/decisions/0001-ai-provider.md) içindedir.

**AI çalışıyor mu?** `/api/health` cevabındaki `ai` alanı son AI çağrısının sonucunu söyler; sağlık kontrolü
sağlayıcıyı kendisi çağırmaz. `not_configured`: `AI_PROVIDER` ya da `AI_API_KEY` boş. `unknown`: API başladığından
beri hiç AI çağrısı yapılmadı. `ok`: son çağrı çalıştı. `auth`: anahtar reddedildi. `model_not_found`: `AI_MODEL`
yanlış. `auth` ve `model_not_found`, bir çağrı yeniden çalışana kadar sürer; zaman aşımı gibi geçici hatalar durumu
değiştirmez. Bu iki durumda ve `not_configured`'da üst menüde _"Server online, AI
offline"_ görünür ve diyalog ekranı oyuncuya tekrar denemenin işe yaramayacağını söyler.

Claude ile çalıştırmak için `AI_PROVIDER=anthropic` ve Anthropic Console'dan aldığınız API anahtarını yazın
(Claude.ai aboneliği API anahtarı değildir). Varsayılan model `claude-opus-5-5`'tir; daha hızlı ve ucuz seçenekler
için `AI_MODEL=claude-sonnet-5-5` ya da `claude-haiku-5-5`. `AI_EFFORT` (varsayılan `low`) Claude'un cevaptan önce
ne kadar düşüneceğini belirler; oyuncu her mesajda beklediği için düşük tutulur.

**Demo oyuncuları (AI anahtarı gerekmez):** hikâyenin başında, ortasında ve sonunda duran üç hazır oyuncu oyunun
bütün sayfalarını dolu hâliyle gösterir. `.env` içine `DEMO_MODE=true` yazın ve uygulamayı başlatın:

```bash
docker compose up -d
```

Oyuncular açılışta kendiliğinden kurulur; sonraki açılışlarda oldukları gibi kalırlar. Üçünü de baştaki hâline
döndürmek için: `docker compose exec api python -m scripts.seed_demo_players`. Ana sayfada, giriş ve kayıt sayfalarında **Demo players** bölümü çıkar; bir oyuncuya tıklamak şifre sormadan oyunu açar.
Ayrıntı ve uyarılar: [docs/demo.md](docs/demo.md#hazır-demo-oyuncuları-tek-tıkla-giriş).

PostgreSQL bilgisayarınızda **5433** portundan erişilebilir (yerel bir PostgreSQL ile çakışmaması
için). Gerekirse `.env` içindeki `POSTGRES_PORT` ile değiştirilebilir. Bilgisayarınızda 8000 portu
başka bir uygulama tarafından kullanılıyorsa `.env` içine örneğin `API_PORT=8010` yazın; oyun
http://localhost:8010 adresinde açılır.

**Gizli anahtar (`SECRET_KEY`):** giriş token'larını imzalar; bilen herkes herhangi bir oyuncu olarak
giriş yapabilir. Kendi bilgisayarınız dışında kullanmadan önce rastgele bir anahtar üretip `.env`'e yazın:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

`ENVIRONMENT=development` (varsayılan) iken varsayılan ya da kısa bir anahtar yalnızca uyarı olarak
loglanır. Başka bir ortamda (ör. `ENVIRONMENT=production`) anahtar varsayılan değer, `.env.example`
içindeki örnek değer ya da 32 karakterden kısaysa uygulama başlamaz.

**Değiştirilebilen ayarlar:** `.env.example` içindeki her ayar Docker'da `api` konteynerine aktarılır
(`docker-compose.yml`): `ENVIRONMENT`, `SECRET_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `AI_*` ve deneme
sınırları (`DIALOGUE_RATE_*`, `LOGIN_RATE_*`, `REGISTER_RATE_*`, `PASSWORD_CHECK_RATE_*`, `EXPORT_RATE_*`) ve `DEMO_MODE`. `.env`'i değiştirdikten sonra
`docker compose up -d` konteyneri yeni değerlerle yeniden oluşturur.

### Docker olmadan (yalnızca backend geliştirme)

**Gereksinimler:** Python 3.12 ya da 3.13 (sabitlenen `psycopg` sürümünün Python 3.14 paketi yoktur, kurulum orada
hata verir) ve çalışan bir PostgreSQL (örneğin `docker compose up -d db`, 5433 portunda).

```bash
cp .env.example .env            # Windows: copy .env.example .env
cd src/api
python3.12 -m venv .venv        # Windows: py -3.12 -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
alembic upgrade head
python -m app.content.seed
uvicorn app.main:app --reload
```

`alembic upgrade head` tabloları oluşturur, `python -m app.content.seed` mekânları, NPC'leri ve görevleri
yükler (ikisi de tekrar çalıştırılabilir). Uygulama <http://localhost:8000> adresinde açılır.

Ayarlar `src/api` içinden çalıştırılsa da proje kökündeki `.env`'den okunur (`app/core/config.py`).
`src/api` içinde ayrı bir `.env` varsa onun değerleri önceliklidir. Veritabanı adresi `.env` içindeki
`DATABASE_URL`'dir; AI için aynı dosyaya `AI_PROVIDER=gemini` ve `AI_API_KEY` yazılır.

### Veritabanı migration'ları

Bekleyen migration'lar API container'ı her başladığında otomatik uygulanır (`alembic upgrade head`).
Yeni bir model `src/api/app/models/` altına eklenince migration şöyle oluşturulur:

```bash
docker compose exec api alembic revision --autogenerate -m "create player_profiles table"
docker compose restart api
```

**Sorun giderme: "database update needed".** `docker compose` migration'ları yalnızca konteyner başlarken
uygular, `--reload` ise yeni kodu hemen yükler. Yeni migration içeren bir dal çektikten sonra üst menüde _"Server
online, database update needed"_ görünürse:

```bash
docker compose restart api
```

Docker olmadan `src/api` içinde `alembic upgrade head` çalıştırın. `/api/health` cevabındaki `database_schema`
alanı `ok`, `outdated` ya da `unknown` olur (`unknown`: veritabanı okunamıyor, `alembic_version` tablosu yok ya
da veritabanı koddan ileride). Eksik migration'ların adı API logunda bir kez yazar
(`docker compose logs api`). Migration kendiliğinden çalıştırılmaz.

**Sorun giderme (macOS): `OSError: [Errno 35] Resource deadlock avoided`.** Repo iCloud'a senkronlanan bir
klasördeyse (ör. `~/Documents`, "Mac Depolamasını Optimize Et" açıkken) iCloud bazı dosyaları diskten boşaltır;
Docker bu dosyaları okuyamaz, testler ve API bu hatayla durur. iCloud ayrıca `dosya 2.py` gibi kopyalar ve
`.git` içinde `main 2` gibi bozuk referanslar üretebilir. Repoyu iCloud dışındaki bir klasörde (ör. `~/dev`)
tutun.

Mevcut tablolar: `users`, `player_profiles`, `locations`, `npcs`, `quest_templates`, `quest_progress`,
`free_chats`, `dialogue_messages`, `message_helps`, `language_errors`, `skill_observations`, `placement_skills`,
`review_cards`, `story_states`, `npc_relationships`, `story_decisions` ve `player_badges`. Şifreler yalnızca bcrypt hash'i olarak saklanır.
Alıştırma atölyesi `exercise_rounds` ve `exercise_answers`, okuma köşesi `reading_answers` tablosunu kullanır.
Bütün tablolar, ilişkileri ve hangi iş paketine ait oldukları [docs/data-model.md](docs/data-model.md)
içinde anlatılır. Yeni bir tablo ekleyen PR bu dokümanı da günceller.

## Kullanım

1. **Landing Page** üzerinden _Start Adventure_ ile başlayın, kayıt olun veya giriş yapın.
2. **Character Creation** ekranında karakter adınızı, avatarınızı, İngilizce seviyenizi ve öğrenme
   hedefinizi seçin.
3. **Dashboard** üzerinden seviyenizi, XP'nizi, aktif görevinizi ve öğrenme gelişiminizi görün.
   _Continue quest_ ile kaldığınız yerden devam edin.
4. **City Map** üzerinden bir mekâna tıklayın.
5. **Dialogue** ekranında NPC ile İngilizce yazışın. Görev hedefi ve ilerleme göstergesi ekranda yer
   alır; hata yaptığınızda düzeltme ve kısa açıklama gösterilir.
6. **Quest Journal** ekranında aktif, tamamlanan ve kilitli görevleri, ödüllerini ve hikâyede verdiğiniz
   kararları inceleyin. Önerilen
   görev _"Why this quest was suggested for you"_ açıklamasıyla, kilitli görevler de neyi beklediğiyle
   birlikte gösterilir.
7. **Learning Progress** ekranında hata kategorilerinizi, sık yaptığınız hataları ve zaman içindeki
   gelişiminizi takip edin. Her becerideki _See all mistakes_ bağlantısı, `/pages/errors.html` adresindeki
   **Bütün hatalarım** listesini o beceriye süzülmüş olarak açar: yanlış ve doğru hali, açıklama, görev adı
   ve tarihiyle, en yeni üstte. Beceri adreste (`?category=...`) durur, _Load more_ sonraki 20 hatayı
   getirir, _View conversation_ hatanın geçtiği görevin konuşmasına (serbest sohbetteki hatada sohbet
   sayfasına) götürür. Liste yalnızca okur;
   puanlar değişmez.
   Sayfadaki _Learning report_ bağlantısı, `/pages/report.html` adresindeki yazdırılabilir **öğrenme
   raporunu** açar: karakter, seviye ve XP, tamamlanan görevler, beceri puanları, son hatalar ve önerilen
   çalışma odağı. Puanlar API'den geldiği gibi gösterilir. _Print or save as PDF_ düğmesi tarayıcının
   yazdırma penceresini açar; menü, düğmeler ve bağlantılar çıktıda gizlenir.
8. Oynanabilecek görev kalmadığında hikâye biter. **Ending** ekranı (`/pages/ending.html`) ulaştığınız
   sonu, sizi oraya götüren kararları, kazandığınız XP'yi ve en çok gelişen becerinizi gösterir.

## Seviye testi

Seviyesinden emin olmayan oyuncu, karakter ya da profil formundaki **"Not sure? Take a 3-minute level
test"** bağlantısıyla kısa bir test yapar: beş beceri için 16 çoktan seçmeli soru (her beceri A2 ve B1
düzeyinde, ayrıca üç A1 ve üç B2 soru) ve isteğe bağlı kısa bir yazma görevi. Sorular ve doğru cevaplar backend'dedir; doğru cevaplar tarayıcıya hiç gönderilmez. Yazıyı
AI değerlendirir (CEFR tahmini, yorum ve en fazla üç düzeltme); AI yoksa öneri yalnızca sorulardan çıkar.
Sonuç A1, A2, B1 ya da B2 **önerisidir**: örneğin **Use B2** oyuncuyu forma seviye seçili olarak döndürür, son karar
oyuncunundur. Beceri sonuçları, henüz pratik yapılmamış becerilerin başlangıç puanı olur. Puanlama kuralı ve
ayrıntılar: [docs/placement-test.md](docs/placement-test.md).

### Ekran görüntüleri

Görüntüler [demo oyuncularından](docs/demo.md#hazır-demo-oyuncuları-tek-tıkla-giriş) alınmıştır.

| Diyalog ve düzeltmeler | Dashboard |
|---|---|
| ![NPC ile diyalog ve Past Simple düzeltmesi](docs/screenshots/readme/dialogue.png) | ![Dashboard: aktif görev, tekrar kartları ve NPC güveni](docs/screenshots/readme/dashboard.png) |
| **City Map** | **Quest Journal** |
| ![Şehir haritası ve dört mekân](docs/screenshots/readme/map.png) | ![Quest Journal ekranı](docs/screenshots/readme/journal.png) |
| **Learning Progress** | **Hikâye sonu** |
| ![Learning Progress ekranı](docs/screenshots/readme/progress.png) | ![Ending ekranı: Heart of the Neighbourhood](docs/screenshots/readme/ending.png) |

## Sesli giriş ve NPC seslendirmesi

Diyalog ekranında oyuncu **Speak** düğmesiyle cevabını konuşarak girebilir. Tarayıcının Web Speech API'si
konuşmayı, oyuncu konuşurken mesaj kutusuna yazar; mesaj otomatik gönderilmez, oyuncu düzenleyip kendisi gönderir. Tarayıcı
konuşma tanımayı desteklemiyorsa düğme görünmez; mikrofon izni reddedilirse ne yapılacağını söyleyen bir
mesaj çıkar. Ses kaydı SpeakQuest sunucusuna hiç gönderilmez ve saklanmaz (bazı tarayıcılar, ör. Chrome,
konuşmayı kendi çevrimiçi servisinde metne çevirir; gizlilik sayfasında yazar).

NPC cevapları sesli dinlenebilir: her satırda **Listen** düğmesi vardır; yan paneldeki **Voice** bölümünden
"Read replies aloud" (varsayılan kapalı), karakter sesleri, tarayıcı sesi ve hız seçilir. Bu ayarlar
yalnızca tarayıcıda (`localStorage`) tutulur. Kod `src/frontend/js/components/voice.js` içindedir.

**Karakter sesleri:** `AI_PROVIDER=gemini` iken her karakter kendi doğal İngiliz sesiyle konuşur
(`services/ai/speech.py`). Görevlerin açılış cümleleri önceden kaydedilmiştir (`app/content/speech/`), anahtar
olmadan da çalar. Sonraki cümleler dinlenince Gemini'de üretilir, birkaç saniye sürer ve sunucu kapanana kadar
bellekte tutulur; veritabanına yazılmaz. Ücretsiz planda her modelin dakikada 3, günde 10 yeni cümle hakkı vardır;
birinci model dolunca ikincisine geçilir (günde toplam 20). O da dolunca, anahtar yokken ya da hata olunca cümleyi tarayıcının sesi okur. `AI_VOICES=false` yeni cümle üretimini
kapatır, `AI_VOICE_MODEL` modeli değiştirir. Bir açılış cümlesi ya da ses değişince kayıtlar
`python -m scripts.record_openings` ile yenilenir (`src/api` içinde); eksik kaydı bir test yakalar.

Tarayıcı sesleri işletim sisteminden gelir. Oyun en anlaşılır olanı kendisi seçer: cihazdaki kaliteli
kayıtlar (Enhanced, Premium), sonra normal sesler; aralarında İngiliz sesleri öndedir. macOS ve iOS'un robot gibi
konuşan eski sesleri (Rocko, Eddy, Fred…) ve ses efektleri, başka ses varken listeye alınmaz. "online" yazan sesler
(ör. Chrome'daki Google sesleri) daha doğaldır, ama okunan metni tarayıcının üreticisine gönderir; bu yüzden
cihazda ses varken kendiliğinden seçilmezler.

**Listening mode** (#138, varsayılan kapalı) aynı bölümdedir: NPC'nin yeni cümlesi önce yalnızca ses olarak
gelir, yazısı **Show text** ile açılır. Eski mesajlar hep yazılıdır. Karakterin kendi sesi
yeterlidir, tarayıcıda İngilizce ses olması gerekmez; cümleyi ikisi de okuyamazsa yazı kendiliğinden görünür. Aynı **Voice** bölümü serbest sohbette de vardır; sesli okuma açıkken orada ayrıca bir not
çıkar ve **Turn off** ile kapatılabilir.

Düzeltme kartındaki **Listen** doğru cümleyi okur, **Say it** ise oyuncunun söylediğini kelime kelime doğru
cümleyle karşılaştırır, duyduğunu yazar ve eksik ya da farklı kelimeleri gösterir (`js/components/say-it.js`). Bu bir telaffuz
notu değildir: beceri puanını ve hedefleri değiştirmez, sunucuya bir şey göndermez. Mikrofon İngiliz
İngilizcesi (`en-GB`) bekler; tarayıcı desteklemiyorsa `en-US` kullanılır. Tarayıcının desteklemediği
düğmeler görünmez.

## Serbest sohbet

Bir görev bitince oyuncu o görevin NPC'siyle yeniden konuşabilir: üst menüdeki **Chat**, haritada NPC'nin
yanındaki **Chat** düğmesi ya da hikâye bitince dashboard'daki ve son sayfasındaki bağlantı
`/pages/chat.html` adresini açar. Konu en zayıf beceriden önerilir, oyuncu
değiştirebilir. Sohbet sekiz oyuncu mesajından sonra NPC'nin vedasıyla biter. Hatalar görevlerdeki gibi düzeltilir
ve beceri puanına sayılır; XP, güven, kararlar, rozetler, seri ve hikâye sonu değişmez. Aktif bir görev varken
sohbet açılamaz. Kurallar: [docs/story-bible.md](docs/story-bible.md#serbest-sohbet-139).

## Tekrar destesi, My words ve kural kartları

- **Review:** konuşmalardaki kendi hataların kart olur. Kartta kendi cümlen ve işaretli yanlış kelimeler
  durur; doğrusunu yazarsın, cevap sunucuda kontrol edilir. Doğru cevap kartı her seferinde daha geç
  getirir (1, 3, 7, 14 gün, sonra öğrenildi), yanlış cevap yarın getirir. Günde en fazla 10 kart.
  Dashboard'da "N cards today" görünür. Tekrarlar beceri puanını değiştirmez
  ([learning-engine.md](docs/learning-engine.md), "Tekrar destesi").
- **My words:** oynadığın görevlerin London notes ifadeleri Quest journal'daki "My words" sekmesinde
  kelime kartı olarak toplanır.
- **Kural kartları:** her becerinin kısa kuralı (İngilizce ve Türkçe) ve iki örneği; diyalogdaki
  düzeltmeden, Progress'teki "Practise next"ten ve tekrar kartından "See the rule" ile açılır.

## Listen and write

Oyuncu Linden Street'teki karakterlerin kısa cümlelerini dinler ve duyduğunu yazar (#187). Dashboard'daki
**Practise listening** düğmesi ve Learning Progress'teki bağlantı `/pages/dictation.html` adresini açar.

- Bir tur 8 cümledir. Seviye oyuncunun kendi seviyesiyle başlar, A1–B2 arasından değiştirilebilir. Her
  seviyede 26 cümle vardır (`app/content/dictation.json`).
- Cümle istendiği kadar **Listen** ya da **Listen slowly** ile dinlenir. Yazısı baştan gizlidir; anlayamayan
  oyuncu **Show the text** ile açabilir.
- Sonuç kelime kelime gösterilir: doğru, eksik, fazla ya da farklı. Büyük harf, noktalama ve kısa ya da uzun
  biçim (`doesn't`, `does not`) hata sayılmaz.
- XP, beceri puanı, rozetler, seri, güven ve hikâye değişmez. Yazılan cevap sunucuda kontrol edilir, saklanmaz
  ve ses servisine gönderilmez.
- Tarayıcıda İngilizce ses yoksa sayfa bunu söyler. Oyunda hiçbir şey bu sayfaya bağlı değildir.

![Listen and write: kaçan kelimeler kutu içinde, söylenmeyen kelimelerin üstü çizili](docs/screenshots/listen-and-write/result.png)

Cümleyi tarayıcının sesi okur; `app/content/speech/` içinde kaydı olan cümle karakterin kendi sesiyle çalar. Şu an
bu cümlelerin kaydı yoktur; `python -m scripts.record_openings` görev açılışlarından sonra bunları da kaydeder.
Kurallar: [learning-engine.md](docs/learning-engine.md), "Dinleyip yazma".

## Reading corner

Oyuncu oyunun Londra'sından kısa metinler okur ve soruları cevaplar (#188). Dashboard'daki **Practise reading**
düğmesi ve Learning Progress'teki bağlantı `/pages/reading.html` adresini açar.

- 32 özgün metin vardır, her seviyede (A1–B2) 8 tane: menü, mektup, e-posta, haber, ilan, duyuru, broşür ve yazı
  (`app/content/reading/`). Uzunluk seviyeyle artar: A1'de 60–90, B2'de 220–300 kelime.
- Sayfa oyuncunun seviyesinden bir metin önerir; yarım kalan metin yeni metinden önce gelir. Her seviyenin metinleri
  açıktır ve okunanlar işaretlidir.
- Her metnin en az 5 sorusu vardır: çoktan seçmeli, doğru / yanlış / metinde yok ve cevabı veren cümleyi bulma.
  İlk cevap sayılır. Cevaptan sonra onu kanıtlayan cümle metinde işaretlenir.
- Altı noktalı kelimelere basınca İngilizce tanımı ve Türkçesi açılır.
- Cevaplar saklanır, bu yüzden metin başka bir cihazda da kaldığı yerden devam eder. Oyunu sıfırlamak ve hesabı
  silmek cevapları da siler.
- Son sorudan sonra oyuncu isterse metni kendi cümleleriyle anlatır (**Ask the AI teacher**). Yapay zekâ
  yazılanın metne uyup uymadığını söyler ve en fazla üç dil hatasını düzeltir. Yazılan da cevabı da saklanmaz;
  yapay zekâ kapalıysa sayfanın geri kalanı aynen çalışır.
- Beş metni bitirip her birinde soruların en az %70'ini doğru cevaplayan oyuncu **Bookworm** rozetini kazanır.
- XP, beceri puanı, seri, güven ve hikâye değişmez. Soruların cevapları yapay zekâsız kontrol edilir.

![Reading corner: solda metin ve işaretli cümle, sağda sorunun sonucu](docs/screenshots/reading-corner/result.png)

![Reading corner: oyuncu metni kendi cümleleriyle anlatır, yapay zekâ iki hatayı düzeltir](docs/screenshots/reading-corner/retelling.png)

Kurallar: [learning-engine.md](docs/learning-engine.md), "Okuma köşesi".


## Alıştırma atölyesi

Menüdeki **Practice** ya da Progress'teki **Practise with exercises** bağlantısı `/pages/practice.html` sayfasını açar.

- **Seçim:** beceri ve seviye. Önerilen beceri ve oyuncunun kendi seviyesi işaretli gelir; her seviyenin
  yanında kaç sorunun denendiği yazar. Beş becerinin her seviyesinde 35, toplam 700 soru vardır.
- **Tur:** 10 soru, beş tür: seçenek, boşluk, kelime sıralama, hata düzeltme ve eşleştirme. Hepsi dokunarak
  ya da yalnız klavyeyle çözülür; kelimeler ve eşler sürüklenmez, basılınca yerine geçer.
- **Sonuç:** cevaptan sonra doğrusu, açıklaması ve kural kartı; tur bitince puan ve yanlışlar.
- **Kaybolmayanlar:** yarım kalan tur sayfa yeniden açılınca kaldığı sorudan sürer. Gönderilmemiş cevap
  bağlantı kopsa da sayfa yenilense de yerinde durur (yalnızca o tarayıcıda saklanır).

**Practice history** (`/pages/practice-history.html`, Practice sayfasındaki _See your practice history_
bağlantısı) biten turları en yeniden eskiye listeler. Bir tur açılınca soruları, verilen cevaplar, doğruları ve
açıklamaları yeniden okunur. Sayfada ayrıca:

- beceri başına, son 20 turun doğru oranını gösteren bir grafik ve aynı sayıların tablosu,
- beceri ve seviye başına kaç sorunun denendiği ve kaçının son cevabının doğru olduğu,
- **Practise my mistakes**: son cevabı yanlış olan sorulardan bir tur. Doğru cevaplanan soru yanlışlardan çıkar.

Yapay zekâ kullanılmaz; turlar beceri puanını, XP'yi ve hikâyeyi değiştirmez. Kurallar:
[docs/learning-engine.md](docs/learning-engine.md#alıştırma-atölyesi-176).

## Rozetler ve günlük seri

Dashboard'daki **Your streak** paneli oyuncunun kaç gündür art arda İngilizce pratik yaptığını, **Badges**
paneli de on rozeti gösterir. Bir gün, oyuncunun bir NPC'ye en az bir mesaj yazdığı, **oyuncunun kendi saat dilimindeki** takvim
günüdür; yalnızca giriş yapmak seriyi artırmaz. Bugün henüz yazılmadıysa seri oyuncunun gece yarısına kadar
korunur.

**Saat dilimi:** tarayıcı her istekte IANA adını (ör. `Europe/Istanbul`) `X-Time-Zone` başlığıyla gönderir; başlık
yoksa ya da ad geçersizse UTC kullanılır. Seri, hatırlatma ve ilerleme grafiği aynı günü kullanır
(`app/core/days.py`). Zamanlar veritabanında UTC kalır ve saat dilimi saklanmaz; bu yüzden başka bir saat
diliminden girildiğinde eski mesajlar da o dilimin günlerine göre sayılır (seri sayısı değişebilir, kazanılmış
rozetler geri alınmaz). Bu özellik `tzdata` bağımlılığını ekler; çektikten sonra
Docker imajını bir kez yeniden oluşturun: `docker compose up --build`.

Rozetler `src/api/app/content/badges.json` dosyasında tanımlıdır (ad, açıklama, simge ve koşul) ve
yüklenirken şemayla doğrulanır. Koşullar backend'de, oyunun zaten tuttuğu veriden hesaplanır: gönderilen
mesaj, hatasız ve anlaşılan mesaj, tamamlanan görev, en uzun seri, bir NPC'nin güveni ve hikâye sonu
(`app/engines/badges.py`). Kazanılan rozet `player_badges` tablosuna bir kez yazılır; aynı anda gelen iki
istek bile onu iki kez yazamaz. Rozet XP vermez, seviyeler yalnızca görevlerden gelir.

Yeni rozet kazanılınca mesajın, görevin ya da okuma sorusunun cevabı onu `badges_earned` alanında döner ve
ekranda bir bildirim çıkar. `GET /api/player/badges` her rozeti, kazanılma zamanını ve ilerlemeyi
(ör. 2 / 10) döner. Oyunu sıfırlamak ya da hesabı silmek rozetleri de siler.

**Haftalık hedef (isteğe bağlı):** oyuncu profilinde haftada 2, 3 ya da 5 gün pratik yapmayı seçebilir;
varsayılan "No goal"dur. Hedef seçilince **Your streak** panelinde haftanın yedi günü ve hedefe kalan gün görünür. Hafta
oyuncunun saat dilimiyle Pazartesi başlar ve bir gün serideki kuralla sayılır (serbest sohbet sayılmaz). Hedef
tamamlanınca küçük bir kutlama çıkar; tamamlanmazsa metin oyuncuyu suçlamaz. Yalnızca hedef saklanır
(`player_profiles.weekly_goal`), günler her istekte mesajlardan hesaplanır (`week_of`,
`app/engines/badges.py`). Hedef XP ya da rozet vermez, seriyi değiştirmez ve oyunu sıfırlayınca kalır. Hedefi
olmayan oyuncu için `GET /api/player/badges` cevabında `weekly_goal` alanı `null`'dır.

![Dashboard'da seri ve rozetler](docs/screenshots/badges/dashboard.jpg)

## Verilerimi nasıl silerim?

Oyunun hangi verileri sakladığı, mesajların hangi AI servisine gönderildiği ve silme yolları oyun içindeki
**Privacy** sayfasında ([src/frontend/pages/privacy.html](src/frontend/pages/privacy.html), footer'dan ve
kayıt sayfasından bağlantılı) sade İngilizceyle anlatılır. Kayıt formunda ve diyalog ekranında mesaj
kutusunun altında "gerçek kişisel bilgi yazma" uyarısı vardır.

**Verilerimin kopyasını almak:** **Profile** sayfasındaki _Download my data_ butonu (`GET /api/player/export`)
oyunun size ait sakladığı her şeyi tek bir JSON dosyası olarak indirir: hesap (e-posta ve kayıt tarihi),
karakter, hikâye durumu, görevler ve her görevin konuşması (istenen basit ya da Türkçe satırlar dahil),
serbest sohbetler, dil hataları, beceri kayıtları, seviye testi sonucu, kararlar, NPC güveni, tekrar kartları ve rozetler.
Alıştırma turları ve cevapları ile okuma köşesinin cevapları da dosyadadır.
Dosya istek anında üretilir, sunucuda saklanmaz ve hiçbir kaydı değiştirmez. Şifre özeti, token sürümü ve
başka oyunculara ait hiçbir bilgi dosyada yoktur. Oyuncu başına deneme sınırı vardır; sınır aşılınca `429`
döner (`EXPORT_RATE_LIMIT`, `.env.example`). Hesap silme penceresi silmeden önce bu kopyayı almayı hatırlatır.
Yeni bir oyuncu tablosu eklenip dışa aktarmaya (`app/services/player_export.py`) konmazsa
`tests/test_player_export.py` düşer.

**Hesabı silmek:** **Profile** sayfasında _Delete account_ butonuna basın, mevcut şifrenizi girin ve onay kutusunu
işaretleyin. Hesabınız, karakteriniz ve size ait tüm oyun ve öğrenme verisi (görev ilerlemesi,
diyaloglar, dil hataları, beceri puanları, hikâye durumu, kararlar ve rozetler) kalıcı olarak silinir; oturumunuz
kapanır ve landing page'e yönlendirilirsiniz. Bu işlem geri alınamaz.

**Şifre değiştirme:** `POST /api/auth/change-password` mevcut şifreyi doğrular ve yeni bir token döner;
şifre değişince o ana kadar açılmış tüm oturumlar kapanır (eski token'lar `401` alır). Şifre isteyen
işlemlerde (şifre değiştirme, hesap silme) hesap başına deneme sınırı vardır; sınır aşılınca `429`
döner (`PASSWORD_CHECK_RATE_LIMIT`, `.env.example`).

Hesabı silmeden yalnızca oyunu baştan başlatmak için Profile sayfasındaki _Reset game progress_
(`POST /api/player/reset`) kullanılır: görevler, diyaloglar, hatalar, beceri puanları, hikâye durumu,
kararlar ve rozetler silinir, XP ve seviye sıfırlanır; hesap ve karakter kalır.

Aynı işlem API ile de yapılabilir: `DELETE /api/auth/me` gövdesinde `{"password": "..."}` ister.
Şifre doğruysa `204` döner, yanlışsa `403` döner ve hiçbir şey silinmez. Silinen hesabın token'ı
artık çalışmaz (`401`).

## API Özeti

| Alan | Endpoint |
|---|---|
| Auth | `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `DELETE /auth/me`, `POST /auth/change-password` |
| Player | `GET /player/profile`, `PUT /player/profile`, `GET /player/progress`, `GET /player/badges`, `GET /player/export`, `POST /player/reset` |
| Locations | `GET /locations`, `GET /locations/{id}` |
| Quests | `GET /quests`, `GET /quests/active`, `POST /quests/{id}/start`, `POST /quests/{id}/complete` (görevler `culture_notes` alanıyla döner) |
| Dialogue | `POST /dialogue/message`, `GET /dialogue/history/{quest_id}`, `GET /dialogue/summary/{quest_id}`, `POST /dialogue/messages/{id}/help` (NPC cümlesinin kolay hâli / Türkçesi), `POST /dialogue/messages/{id}/speech` (NPC cümlesinin sesi) |
| Chats | `GET /chats`, `GET /chats/options`, `POST /chats`, `GET /chats/{id}`, `POST /chats/{id}/messages`, `POST /chats/{id}/finish` (serbest sohbet) |
| Learning | `GET /learning/errors`, `GET /learning/skills`, `GET /learning/recommendations`, `GET /learning/timeline`, `GET /learning/review`, `POST /learning/review/{error_id}/answer`, `GET /learning/words`, `GET /learning/rules` |
| Exercises | `GET /exercises/options`, `GET /exercises/progress`, `GET /exercises/rounds`, `POST /exercises/rounds`, `GET /exercises/rounds/{id}`, `POST /exercises/rounds/{id}/answers`, `POST /exercises/rounds/{id}/finish` |
| Dictation | `GET /dictation/round`, `POST /dictation/check`, `GET /dictation/sentences/{id}/speech` (Listen and write) |
| Reading | `GET /reading/texts`, `GET /reading/texts/{id}`, `POST /reading/texts/{id}/answers`, `POST /reading/texts/{id}/retelling` (Reading corner) |
| Placement | `GET /placement/test`, `POST /placement/result` (seviye testi, [docs/placement-test.md](docs/placement-test.md)) |
| Story | `GET /story/state`, `GET /story/decisions/{quest_id}`, `POST /story/decision`, `GET /story/ending` |
| Demo | `GET /demo/accounts`, `POST /demo/login` (yalnızca `DEMO_MODE=true` iken, aksi halde `404`) |
| Sistem | `GET /health` |

**Oyuncu profili:** `PUT /api/player/profile` gövdesi `character_name` (1–30 karakter), `avatar`
(1–3), `english_level` (`A1`, `A2`, `B1`, `B2`), `learning_goal` (`everyday`, `work`, `grammar`) ve isteğe
bağlı `explanation_language` (`tr`, `en`) ile `weekly_goal` (`2`, `3`, `5` ya da `null`) alır. `explanation_language`, hata açıklamalarının dilini seçer:
gönderilmezse yeni karakterde `tr` olur, mevcut karakterde kayıtlı değer korunur; başka bir değer `422`
alır. `weekly_goal` gönderilmezse kayıtlı hedef korunur, `null` hedefi kaldırır. İlk çağrı karakteri oluşturur (`201`), sonraki çağrılar günceller (`200`). `xp` ve `level` istemciden
gönderilirse istek `422` ile reddedilir; bu değerleri yalnızca backend kuralları değiştirir.
Karakter henüz oluşturulmadıysa `GET /api/player/profile` `404` döner.

**İlerleme özeti:** `GET /api/player/progress` seviye, XP, seviye içi ilerleme, tamamlanan ve toplam
görev sayısı, en zayıf beceri (`weakest_skill`: Learning Engine puanı en düşük, pratik yapılmış beceri;
henüz pratik yoksa `null`) ve son aktivite zamanını (`last_activity_at`) tek cevapta döner. Cevap XP çubuğu için `xp_into_level` (bu seviyede kazanılan XP) ve
`xp_needed_for_next` (sonraki seviye için gereken XP; en yüksek seviyede `null`) alanlarını da içerir.

**Hatırlatma:** Oyuncu 3 gün (`REMINDER_AFTER_DAYS`) ya da daha uzun süredir görev başlatmadıysa,
tamamlamadıysa veya mesaj yazmadıysa `GET /api/player/progress` cevabındaki `reminder` alanı dolar
(`days_away`, `npc_name`, `quest_title`, `message`); aksi halde ve hiç oynamamış oyuncuda `null` döner.
Gün farkı oyuncunun saat dilimindeki takvim günleriyle hesaplanır; sayfayı açmak aktivite sayılmaz. Mesaj, bekleyen görevin
NPC'sinin ağzından yazılır: önce aktif görev, yoksa Adaptive Quest Engine'in önerdiği görev, ikisi de
yoksa genel bir metin kullanılır. Kural `app/engines/reminder.py` içindedir. Dashboard'un en
üstünde kapatılabilir bir uyarı olarak gösterilir; kapatılınca oyuncunun o günü için tarayıcıda
(`localStorage`) hatırlanır.

Tüm endpointler kimlik doğrulama, yetkilendirme ve girdi doğrulaması içerir. Her kullanıcı yalnızca
kendi verisine erişebilir. Görev tamamlama gibi kritik işlemler istemciden gelen değerlere güvenilerek
değil, backend kurallarıyla doğrulanarak yapılır.

**Hata formatı:** her hata cevabı aynı şekildedir: `{"detail": "...", "request_id": "..."}`. Doğrulama
hatalarında (`422`) `detail`, gönderilen değerleri tekrar etmeyen bir alan listesidir. Beklenmeyen bir
hata iç ayrıntı göstermeden `500` ve genel bir cümleyle döner; ayrıntı yalnızca loga yazılır.

**Veritabanının tutamayacağı girdi:** istek gövdeleri `RequestBody`'den türer ve satır kimlikleri `RowId`
tipindedir (`app/schemas/request.py`). Herhangi bir alanda NUL karakteri (`\x00`) `422` alır ve AI
çağrılmaz; hiçbir satırda olamayacak bir kimlik (0, negatif ya da çok büyük) o adresin kendi `404` cevabını
alır. `tests/test_bad_input.py` bunu bütün adreslerde dener.

**İstek kimliği ve loglama:** her `/api` cevabında `X-Request-ID` başlığı vardır (çağıran geçerli bir
kimlik gönderirse o kullanılır). Backend logları `key=value` satırlarıdır ve her satır o isteğin
kimliğini taşır: istek başına bir satır (`endpoint` rota şablonu olarak, `status`, `ms`) ve diyalogda
AI adımının süresi (`ai analysis ... ms`). Loga istek/cevap gövdesi, sorgu parametreleri, e-posta,
şifre, token, API anahtarı veya oyuncu mesajı yazılmaz. Bir hata bildirildiğinde `request_id` ile
`docker compose logs api | grep <request_id>` o isteğin bütün satırlarını bulur.

**Diyalog hız sınırı:** bir oyuncu dakikada en fazla 10 mesaj gönderebilir
(backend ayarları `dialogue_rate_limit` ve `dialogue_rate_window_seconds`, `app/core/config.py`); sonraki mesaj `429` ve `Retry-After`
başlığıyla reddedilir ve AI çağrılmaz. Bu, paylaşılan ücretsiz AI kotasını tek bir oyuncunun
tüketmesini önler.

## Güvenlik başlıkları

Her cevapta `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` ve
`Referrer-Policy: strict-origin-when-cross-origin` bulunur. Sayfalar bir Content Security Policy ile
sunulur: betikler yalnızca bu sunucudan ve sürümü sabit Bootstrap CDN'inden yüklenir, satır içi betik ve
stil niteliği kullanılmaz, sayfa başka bir sitede çerçeve içinde açılamaz. Politika
`src/api/app/core/security_headers.py` içindedir; yeni bir dış kaynak eklenirse orada da izin verilmelidir.
`/api/docs` (Swagger) kendi satır içi betiğini kullandığı için CSP dışında tutulur.

## Test

Backend testleri `pytest` ile yazılır. Her Pull Request'te GitHub Actions üzerinde otomatik çalışır.
Tarayıcı olmadan çalışabilen ön yüz modüllerinin (ör. ses bileşeni) birim testleri Node'un kendi test
aracıyla yazılır ve CI'da `frontend-tests` işinde çalışır; yerelde Node 22.13+ ile:
`node --test "src/frontend/tests/*.test.mjs"`.
Yerelde çalıştırmak için:

```bash
docker compose exec api pip install -r requirements-dev.txt
docker compose exec api python -m pytest
```

ya da Docker olmadan `src/api` klasöründe `pytest`.

API container'ına yalnızca `src/api` ve `src/frontend` bağlanır. Bu yüzden repo kökündeki dosyaları
(`docs/`, `.env.example`, `docker-compose.yml`) okuyan yaklaşık 40 test container'da gerekçesiyle atlanır
(`pytest -rs` gerekçeyi gösterir). Paketin tamamı Docker olmadan `src/api` içinde ve CI'da koşar; CI'da bu
dosyalar bulunamazsa testler atlanmaz, başarısız olur (`tests/repo_files.py`).

Testler varsayılan olarak bellekte SQLite ile çalışır. Aynı testleri PostgreSQL'de çalıştırmak için
yalnızca testlere ayrılmış boş bir veritabanı verin (her testte tablolar silinip yeniden kurulur). İlk komut bu
veritabanını bir kez oluşturur, ikincisi `src/api` içinde çalışır:

```bash
docker compose exec db createdb -U speakquest speakquest_test
TEST_DATABASE_URL=postgresql+psycopg://speakquest:speakquest@localhost:5433/speakquest_test pytest
```

Windows PowerShell'de ikinci satır yerine:

```powershell
$env:TEST_DATABASE_URL="postgresql+psycopg://speakquest:speakquest@localhost:5433/speakquest_test"; pytest
```

CI'da altı denetim vardır: `api-tests` testleri SQLite'ta çalıştırır. `postgres` işi ise gerçek bir
PostgreSQL'de tek bir migration head olduğunu kontrol eder, boş veritabanında `alembic upgrade head`,
`alembic check` ve `alembic downgrade base` çalıştırır ve testleri PostgreSQL'de koşar. Üçüncü iş
`browser-tests` tarayıcı duman testlerini üç parça hâlinde aynı anda koşar (aşağıda). Dördüncü iş `frontend-tests` ön yüz
modüllerinin Node birim testlerini koşar (yukarıda).
`lint` ve `dependency-audit` işleri aşağıdaki kod denetimlerini çalıştırır.
`tests/test_access_control.py` her korumalı endpoint'in token istediğini ve bir oyuncunun başka bir
oyuncunun verisini okuyup değiştiremediğini doğrular.

**Tarayıcı duman testleri:** `tests/browser/` ana oyun akışını gerçek bir tarayıcıda (Playwright,
Chromium) dener: kayıt → giriş → karakter → dashboard, harita → görev başlatma → diyalog (mesaj,
düzeltme rozeti, karar, görevi tamamlama ve özet), Quest Journal sekmeleri ve Learning Progress.
Sonradan eklenen sayfalar da kapsanır: seviye testi, rozetler ve seri, yazdırılabilir rapor, hikâye
sonu, serbest sohbet, haftalık hedef, üç demo oyuncusuyla sayfa düzeni, dinleme modu (sahte ses ve mikrofonla), dinleyip yazma (sahte sesle), tarayıcının Geri tuşuyla ya da başka sekmeden sonra sayfaya dönüş, gizlilik sayfası ve profildeki şifre değiştirme, ilerlemeyi sıfırlama ve hesap silme.
Alıştırma atölyesi de kapsanır: dört soru türü yalnız klavyeyle, kelime sıralama dokunarak, kopan bağlantı ve ikinci sekme; geçmiş sayfasında grafik, eski tur, yanlışlardan tur ve saat dilimi.
Testler sunucuyu kendisi başlatır; her test boş bir test veritabanı ve sahte AI istemcisi kullanır,
gerçek AI çağrılmaz. Her test sayfada JavaScript ya da konsol hatası olmadığını da kontrol eder.
Normal `pytest` bu testleri atlar, tarayıcı gerekmez. Çalıştırmak için `src/api` klasöründe:

```bash
pip install -r requirements-dev.txt
python -m playwright install chromium
pytest -m browser
```

Tarayıcıyı görerek izlemek için `pytest -m browser --headed --slowmo 300`. CI'daki `browser-tests`
denetimi, test dosyalarını üçe bölen `browser-tests-part` işlerinin hepsi geçince yeşil olur; bir test
kırılırsa ekran görüntüsü o parçanın `browser-test-screenshots-<parça>` artifact'i olarak yüklenir (yerelde `--screenshot only-on-failure --output test-results`).

**Kod denetimi ve bağımlılık taraması:** CI'daki `lint` işi backend'de `ruff check`, frontend'de
ESLint çalıştırır. Yalnızca hata yakalayan kurallar açıktır (tanımsız isim, kullanılmayan import ya da
değişken, ulaşılamayan kod, yinelenen anahtar…); biçim ve stil kuralı yoktur, kodu toplu biçimlendirmez.
Bir bulgu işi kırmızı yapar. Kurallar ve bilinçli istisnalar gerekçeleriyle `src/api/ruff.toml` ve
`eslint.config.js` içindedir. Satırlık bir istisna gerekirse sebebiyle birlikte `# noqa: <kod>` ya da
`// eslint-disable-next-line <kural> -- <sebep>` yazılır. ESLint yalnızca geliştirme aracıdır; kökteki
`package.json` frontend'e derleme adımı eklemez, tarayıcı bu paketleri hiç yüklemez.

`dependency-audit` işi `pip-audit` ile `requirements*.txt` içindeki sürümlerde bilinen güvenlik açığı
arar. Şimdilik yalnızca uyarır, PR'ı engellemez: bulgular işin özetinde (Summary) ve uyarı olarak görünür.
Açık bulunursa: açığın uygulamayı gerçekten etkileyip etkilemediğine bakılır, düzeltilmiş sürüme geçen
bir PR açılır (çoğunlukla Dependabot'un aylık PR'ı yeterlidir) ve testler yeşilse merge edilir. Hemen
yükseltilemiyorsa sebebi ve takip issue'su PR'da ya da issue'da yazılır. Dependabot `pip` ve GitHub
Actions için ayda bir, ekosistem başına tek gruplanmış PR açar (`.github/dependabot.yml`).

Aynı denetimleri yerelde tek komutla çalıştırmak için (Python ortamında `requirements-dev.txt` kurulu,
Node 22.13+; ESLint için repo kökünde bir kez `npm ci`):

```bash
npm ci
./scripts/lint.sh               # Windows: Git Bash içinde
```

Testlerde öncelik verilen alanlar:

- Kayıt, giriş ve yetkilendirme
- Görev başlatma ve tamamlama kuralları
- XP ve seviye hesaplaması
- Learning Engine'in hata sayımı ve öğrenme hedefi seçimi
- Story Engine'in karar ve görev açma kuralları
- Hatalı veya eksik AI JSON cevaplarının güvenli şekilde ele alınması

**Demo senaryosu:** İki kullanıcı aynı başlangıç görevini oynar. Birincisi Past Simple'da, ikincisi
Question Formation'da zorlanır. Sistem bu farkı kaydeder ve iki kullanıcıya farklı sonraki görevler
önerir. Kullanıcıların farklı kararları da NPC ilişkilerini ve hikâye sonunu değiştirir. Adım adım
yol, yazılacak mesajlar ve gerçek AI ile oynanışın sonuçları [docs/demo.md](docs/demo.md) içindedir.

## Geliştirme Süreci

Proje GitHub Flow ile geliştirilir:

- `main` dalı her zaman çalışır durumdadır; doğrudan `main`'e commit yapılmaz.
- Her görev bir GitHub Issue olarak açılır ve kısa ömürlü bir dalda (`feature/...`, `fix/...`) yapılır.
- Değişiklikler Pull Request ile, en az bir ekip üyesinin incelemesinden sonra `main`'e birleştirilir.
- Commitler küçük ve tek amaçlıdır; mesajlar [Conventional Commits](https://www.conventionalcommits.org/)
  biçimini izler (ör. `feat(api): add quest start endpoint`).
- API anahtarları ve `.env` dosyaları asla commitlenmez.
- Sürümler semantic versioning ile etiketlenir (`v0.1.0`, `v1.0.0`) ve GitHub Releases üzerinden yayınlanır.

## Yol Haritası

- [x] **Aşama 1 – Altyapı:** klasör yapısı, FastAPI projesi, PostgreSQL bağlantısı, ortam değişkenleri,
  Docker, CI ve tüm sayfaların UI taslağı
- [x] **Aşama 2 – Veritabanı ve kullanıcı sistemi:** SQLAlchemy modelleri, kayıt/giriş, karakter profili
- [x] **Aşama 3 – Frontend:** ortak tasarım sistemi, temel sayfalar, responsive tasarım, harita ve görev ekranları
- [x] **Aşama 4 – Temel oyun sistemi:** mekânlar, NPC'ler, görev kuralları, XP, hikâye durumu
- [x] **Aşama 5 – AI entegrasyonu:** AI servis katmanı, NPC diyalogları, hata analizi, JSON doğrulama
- [x] **Aşama 6 – Learning Engine:** hata kategorileri, beceri puanları, gelişim verileri
- [x] **Aşama 7 – Adaptive Story Engine:** kararlar, NPC ilişkileri, kişiye göre görev seçimi, farklı sonlar
- [x] **Aşama 8 – Test ve tamamlama:** unit, API ve tarayıcı testleri, demo senaryosu, temiz kurulum
  kontrolü, dokümantasyon ve `v1.0.0` sürümü

**Sonraki sürümler için fikirler:** telaffuz geri bildirimi, yeni şehirler ve karakterler, premium hikâye
paketleri, gelişmiş öğrenme analizi, eğitim kurumlarına özel kullanım.

## Ekip

| Ad Soyad | GitHub | Sorumluluk |
|---|---|---|
| Emir Ulaş Özdağ | [@emirulasozdag](https://github.com/emirulasozdag) | Hesap ve güvenlik, Adaptive Quest Engine ve hikâye kararları, Riverside Market ve Londra teması, seviye testi, sesli giriş, tekrar destesi, serbest sohbet |
| Nisanur İlhan | [@ilhannisanur](https://github.com/ilhannisanur) | AI istemcisi, cevap doğrulama ve AI değerlendirmesi, içerik ve görev API'leri, Learning Engine, diyalog ekranı, loglama ve hata formatı |
| Ceyda Yıldız | [@ceydayildizz](https://github.com/ceydayildizz) | Oyuncu profili, hikâye ve görev içeriği, Story Engine, diyalog akışı, defter tasarımı, demo, İngilizce seviyeleri, dinleme modu ve karakter sesleri, haftalık hedef, tarayıcı testleri ve kod denetimi |

Kalıcı roller yoktur; tablo her üyenin ağırlıklı çalıştığı alanları gösterir.

---

Bu proje **SENG461 – Web Programming with Python and Git** dersi kapsamında geliştirilmiştir.

Kod [MIT lisansı](LICENSE) ile paylaşılır.
