# Oʻzbek Ovoz

Oʻzbek tilida gapiradigan ovoz studiyasi va telefon agenti. Bitta serverda:

- **Ovoz studiyasi.** Matnni ravon oʻzbekcha ovozga aylantiradi: 30 ta ovoz va 10 ta personaj (bola, bobo, buvi, multfilm qahramoni ...), 19 xil ohang (pichirlab, baqirib, kulib, yigʻlab ...), 10 xil tovush (kulgi, xoʻrsinish, yoʻtal ...), dialog, fon musiqasi, aniq pauzalar, kerakli soniyaga sigʻdirish, MP3, WAV va SRT subtitr. Bitta gapni qayta oʻqitish mumkin, qolgani oʻzgarmaydi. Tayyor audiolar tarixda qoladi.
- **Ovozni tinglab tekshirish.** Har bir audio foydalanuvchiga berilishidan oldin nutqni tanish modeliga eshittiriladi: soʻz tushib qolgan yoki buzilgan gap qayta oʻqitiladi.
- **Suhbatdosh agent.** Claude asosida: qarzni muloyim eslatadi, qabulga yozadi (zapis), uchrashuvni eslatadi, sayt mehmonlariga javob beradi. Mijozning gapini tushunadi, savolga javob beradi, natijani saqlaydi.
- **Telefon qoʻngʻiroqlari.** Twilio yoki oʻz Asterisk serveringiz orqali: kiruvchi va chiquvchi qoʻngʻiroqlar, mijozlar roʻyxati boʻyicha kampaniya, qayta urinish, ruxsat etilgan soatlar, operatorga ulash.
- **Sayt vidjeti.** Saytingizga bitta qator kod bilan qoʻyiladigan yordamchi (matn va ovoz).
- **API.** Boshqa agentlar, botlar va saytlar uchun (`agent_tool.py` tayyor vosita).

## Tez ishga tushirish

`http://localhost:8000` faqat sayt ishga tushirilgan kompyuterning oʻzida ochiladi, telefonda ochilmaydi. Telefondan foydalanish uchun saytni internetga joylash kerak (pastdagi Docker boʻlimiga qarang).

### Mac'da eng oson yoʻl

1. Zipni oching: odatda `Downloads` ichida `ozbek-ovoz` papkasi paydo boʻladi.
2. Terminalni oching (Cmd+Space, "Terminal" deb yozing) va quyidagini kiriting:

   ```bash
   bash ~/Downloads/ozbek-ovoz/start-mac.command
   ```

   Papka boshqa joyda boʻlsa, `bash ` deb yozing (oxirida boʻsh joy bilan), `start-mac.command` faylini Terminal oynasiga sudrab tashlang va Enter bosing.

Birinchi marta skript 2–5 daqiqada kerakli hamma narsani (uv, Python 3.12, kutubxonalar, ffmpeg) shu papkaga oʻrnatadi, keyin brauzerda http://localhost:8000 ni oʻzi ochadi. Terminal oynasi ochiq turguncha sayt ishlaydi, toʻxtatish uchun Ctrl+C bosiladi. Keyingi safar xuddi shu buyruq bir necha soniyada ochadi.

### Qoʻlda (Windows, Linux, Mac)

Kerak: Python 3.11+ va ffmpeg.

```bash
# ffmpeg: Windows: winget install ffmpeg | macOS: brew install ffmpeg | Ubuntu: sudo apt install ffmpeg
cd ozbek-ovoz
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
uvicorn app.main:app --port 8000
```

Brauzerda oching: http://localhost:8000

Studiya uchun `.env` ga `GEMINI_API_KEY` ni yozing (Google AI Studio'da olinadi; bir nechta kalit vergul bilan ajratiladi). Kalitsiz ham ochiladi: bepul Edge ovozlari (Madina va Sardor) ishlaydi, lekin ular emotsiyaga faqat taqlid qiladi. Agent va telefon uchun kalitlar pastda yozilgan.

Docker bilan:

```bash
docker build -t ozbek-ovoz .
docker run -p 8000:8000 --env-file .env -v ozbek-data:/data ozbek-ovoz
```

Serverga 512 MB xotira yetadi: 20 000 belgilik matnda sayt 350 MB gacha oladi. Xotirasi 700 MB dan kam serverda ishlar navbat bilan, bittadan bajariladi. Docker va Railway `requirements.lock` dagi aniq versiyalarni oʻrnatadi: yangi chiqqan kutubxona saytni toʻsatdan buzib qoʻymaydi.

## Ovoz dvigatellari

| Dvigatel | Kalit | Emotsiyalar | Klonlash | Qachon tanlash kerak |
|---|---|---|---|---|
| Edge (Madina, Sardor) | kerak emas | faqat taqlid | yoʻq | Bepul, tez, ravon. Oddiy oʻqish, eʼlon, qoʻngʻiroq |
| Gemini TTS (asosiysi) | `GEMINI_API_KEY` | haqiqiy | yoʻq | Reklama, video, hikoya: pichirlash, baqirish, kulish. 30 ta ovoz va 10 ta personaj |
| ElevenLabs v3 | `ELEVENLABS_API_KEY` | eng ifodali | ha | Eng jonli ovoz, oʻz ovozingizni klonlash, mijoz gapini tanish |
| Aisha / VoiceLab | `AISHA_API_KEY` | qisman (kayfiyat) | oʻz kabinetida | VoiceLab.uz ovozlari, rasmiy API orqali |

Saytda faqat keraklisini koʻrsatish: `ENABLED_ENGINES=gemini`.

Rostini aytganda: Edge haqiqatan pichirlamaydi va kulmaydi. U tezlik, ohang va balandlikni oʻzgartirib, emotsiyaga taqlid qiladi. Reklamada haqiqiy emotsiya kerak boʻlsa, Gemini yoki ElevenLabs kalitini qoʻshing.

**VoiceLab haqida.** VoiceLab.uz saytidagi ovozlar aktyorlarga va kompaniyaga tegishli, shuning uchun ularni nusxalamadik. Ularni qonuniy ishlatish yoʻli bor: VoiceLab ortidagi Aisha kompaniyasining rasmiy API'si. `.env` ga oʻz `AISHA_API_KEY` kalitingizni yozing. Aisha javob formati ochiq hujjatlar asosida yozilgan va haqiqiy kalit bilan sinalmagan: xato chiqsa, `app/tts/aisha.py` ni tekshiring.

## Tayyor namunalar

Bosh sahifadagi 8 ta namuna (reklama, video, dialog, hikoya, multfilm, tabrik, yangilik, avtojavob), 30 ta ovoz, 10 ta personaj, 19 ohang va 10 tovushning har birida tinglash tugmasi bor. Ular oldindan yozib qoʻyilgan (`static/namuna`), shuning uchun eshitish Google limitini sarflamaydi. Namunadan boshlash uchun kartani bosing: matn va ovoz tayyor qoʻyiladi, oʻzingiznikiga almashtirasiz.

## Emotsiya teglari

Tegni gap oldiga qoʻying yoki studiyada «Ohang» tugmasidan tanlang (har birining namunasini eshitib koʻrsa boʻladi). Teg shu qator oxirigacha (yoki keyingi tegga qadar) amal qiladi, `[oddiy]` oddiy ohangga qaytaradi. Xato yozilgan teg oʻqilmaydi: sayt toʻgʻrisini taklif qiladi.

| Teg | Maʼnosi | Teg | Maʼnosi |
|---|---|---|---|
| `[pichirlab]` | pichirlab | `[mehribon]` | iliq, samimiy |
| `[baqirib]` | baqirib | `[hayron]` | hayron boʻlib |
| `[kulib]` | kulib gapiradi | `[qorqib]` | qoʻrqib |
| `[xursand]` | xursand | `[yiglab]` | yigʻlab |
| `[hayajon]` | hayajonli | `[kinoya]` | kinoya bilan |
| `[gamgin]` | gʻamgin | `[reklama]` | reklama diktori |
| `[jahl]` | jahl bilan | `[hikoya]` | hikoyachi |
| `[sokin]` | sokin | `[tez]`, `[sekin]` | tez yoki sekin |
| `[jiddiy]` | jiddiy, rasmiy | `[charchab]` | charchagan |
| `[oddiy]` | oddiy ohangga qaytish | | |

Bir lahzalik tovushlar: `[kulgi]`, `[yengil kulgi]`, `[qiqirlash]`, `[xorsinib]`, `[entikish]`, `[hiqillash]`, `[nafas]`, `[yotal]`, `[tomoq qirish]`, `[esnash]`. Pauza: `[pauza 1s]`, `[pauza 500ms]`. KATTA HARFLAR bilan yozilgan soʻz urgʻu bilan oʻqiladi.

```text
[reklama] Diqqat! Faqat shu hafta barcha kiyimlarga 30 foiz chegirma!
[pichirlab] Sizga bir sir aytaymi? Birinchi 100 ta xaridorga sovgʻa bor.
[baqirib] Shoshiling, aksiya 20-dekabrgacha! [kulgi]
```

Raqamlar, sanalar, summalar va telefon raqamlari avtomatik soʻz bilan oʻqiladi: «1 250 000 soʻm» → «bir million ikki yuz ellik ming soʻm», «20-dekabr» → «yigirmanchi dekabr», foiz, vaqt, oʻlchov birligi va qisqartmalar ham. Studiyada «Qanday oʻqiladi» qatorida koʻrinadi, xato boʻlsa oʻz lugʻatingizga toʻgʻrisini yozib qoʻyasiz. Telefon raqami guruhlab oʻqiladi: «+998 90 123 45 67» → «plyus toʻqqiz yuz toʻqson sakkiz, toʻqson, yuz yigirma uch, qirq besh, oltmish yetti».

**Dialog.** Qatorlarni `Ism: gap` koʻrinishida yozing: sayt suhbat ekanini oʻzi taniydi va har bir ismga mos ovoz tanlaydi (Malikaga ayol, Aliga erkak, Boboga keksa ovoz). Ovozni almashtirish uchun ism ustiga bosing. Sozlamalarda oʻchirib qoʻyish ham mumkin.

**Video uchun.** «Ovozlashtirish» dan keyin MP3 yoki WAV va SRT subtitrni yuklab oling. Fon musiqasini yuklasangiz, u ovoz ostiga qoʻshiladi va gapirilayotganda pasayadi. «Davomiylik» da kerakli soniyani yozsangiz, nutq shunga sigʻdiriladi. Tayyor audio 14 kun saqlanadi (`RENDER_KEEP_DAYS`) va faqat shu brauzerda koʻrinadi. Ish serverda bajariladi: sahifani yopsangiz ham toʻxtamaydi.

**Google limiti.** Bepul kalitda har bir model kuniga 10 ta soʻrov beradi (bitta soʻrovga taxminan 1 500 belgi sigʻadi). Asosiy modelning limiti tugasa, sayt zaxira modelga oʻtadi va buni yozib qoʻyadi. Koʻp ishlatilsa, toʻlovli kalit oling. Bepul kalitga yuborilgan matnni Google oʻz mahsulotlarini yaxshilash uchun ishlatishi mumkin: maxfiy matn yubormang.

## Ovoz klonlash

Faqat ovoz egasining roziligi bilan va faqat API orqali: `POST /api/voices/clone` (ElevenLabs kaliti va `ADMIN_PASSWORD` kerak). 1–3 daqiqalik toza yozuv, rozilik bergan odamning ismi va `consent=true` yuboriladi. Kim, qachon rozilik bergani bazaga yoziladi.

Boshqa odamning ovozini (masalan, mashhur aktyor yoki diktorning) ruxsatsiz klonlash va ishlatish mumkin emas.

## Agent

Agentning «miyasi» Claude (`.env`: `ANTHROPIC_API_KEY`). Standart model `claude-opus-5-5`, telefonda tez javob berishi uchun `AGENT_EFFORT=low`. Agar model biror soʻrovni rad etsa, server avtomatik ravishda zaxira modelga oʻtadi. Agent kompaniya haqida faqat `COMPANY_INFO` dagi maʼlumotga tayanadi, shuning uchun u yerga manzil, ish vaqti, narxlar va toʻlov usullarini yozing.

| Ssenariy | Nima qiladi | Jadval ustunlari |
|---|---|---|
| `qarz` | Qarzni muloyim eslatadi, toʻlov sanasini kelishadi | telefon, ism, summa, muddat, shartnoma |
| `eslatma` | Qabul yoki uchrashuvni eslatadi, tasdiqlatadi yoki koʻchiradi | telefon, ism, voqea, vaqt, manzil |
| `zapis` | Boʻsh vaqtni tekshirib, xizmatga yozib qoʻyadi | telefon, ism, xizmat |
| `maslahatchi` | Sayt mehmonlari savollariga javob beradi | |
| `erkin` | Siz yozgan ssenariy boʻyicha gaplashadi (soʻrovnoma, taklif) | istalgan |

Agent hamma ssenariyda:

- oʻzini sunʼiy intellekt yordamchisi deb tanishtiradi;
- qarz haqida gapirishdan oldin toʻgʻri odam bilan gaplashayotganini aniqlaydi, boshqa odamga qarz haqida hech narsa aytmaydi;
- qoʻrqitmaydi, bosim oʻtkazmaydi, jadvalda yoʻq summa, jarima yoki foizni oʻylab topmaydi;
- mijoz «boshqa qoʻngʻiroq qilmang» desa, raqamni roʻyxatga qoʻshadi va unga boshqa qoʻngʻiroq qilinmaydi;
- mijoz operator bilan gaplashmoqchi boʻlsa, operatorga ulaydi yoki operator uchun vazifa qoldiradi.

Agentni brauzerda sinab koʻring: **Agent** sahifasida ssenariyni tanlang va mijoz oʻrnida yozing yoki mikrofonga gapiring (mikrofon uchun `ELEVENLABS_API_KEY` yoki `GEMINI_API_KEY` kerak).

## Telefon qoʻngʻiroqlari

Telefonda agent mijozni eshitadi (ElevenLabs Scribe yoki Gemini orqali), Claude bilan javob tayyorlaydi va tanlangan ovozda gapiradi. Mijoz gapini boʻlsa, agent toʻxtaydi va tinglaydi.

### 1-yoʻl: Twilio

1. Twilio'da ovozli qoʻngʻiroq qila oladigan raqam oling. Oʻzbekistonga qoʻngʻiroq narxi va ruxsatlarini Twilio'da tekshiring.
2. `.env`: `TELEPHONY=twilio`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER` va `PUBLIC_URL` (https bilan, masalan `https://ovoz.example.uz`).
3. Kiruvchi qoʻngʻiroqlar uchun Twilio konsolida raqam sozlamalarida «A call comes in» → Webhook, POST: `https://SIZNING-SERVER/twilio/inbound`.
4. Chiquvchi qoʻngʻiroqlarda `/twilio/voice` va `/twilio/status` manzillari avtomatik beriladi. Server https va WebSocket (wss) orqali ochiq boʻlishi kerak.

### 2-yoʻl: Asterisk (mahalliy SIP operator orqali)

1. Asterisk 18+ (`app_audiosocket` va `func_curl` modullari bilan).
2. `asterisk/` papkasidagi namunalarni Asterisk sozlamalariga qoʻshing: `pjsip.conf` (operatoringiz bergan SIP maʼlumotlari), `extensions.conf`, `ari.conf`, `http.conf`.
3. `.env`: `TELEPHONY=asterisk`, `ASTERISK_ARI_PASSWORD`, `API_KEY`; shu kalitni `extensions.conf` dagi `OVOZ_KEY` ga ham yozing.
4. Oʻzbek Ovoz va Asterisk bitta serverda yoki bitta ichki tarmoqda ishlashi kerak (AudioSocket 9092-port va `/asterisk/*` manzillari faqat ichki tarmoqdan ochiladi).

### Kampaniya

**Qoʻngʻiroqlar** sahifasida Excel yoki CSV jadvalni yuklang, ssenariyni tanlang va «Boshlash» ni bosing. Avval «Sinov qoʻngʻirogʻi» bilan oʻz raqamingizga qoʻngʻiroq qilib koʻring.

- Qoʻngʻiroqlar faqat `CALL_HOURS_START`–`CALL_HOURS_END` soatlarida va `CALL_DAYS` kunlarida (Toshkent vaqti) qilinadi.
- Javob bermasa, band boʻlsa yoki avtojavob chiqsa, `RETRY_MINUTES` daqiqadan keyin qayta uriniladi: jami `MAX_ATTEMPTS` marta, kuniga `MAX_ATTEMPTS_PER_DAY` martadan koʻp emas.
- Bir vaqtda `MAX_CONCURRENT_CALLS` ta qoʻngʻiroq, har biri `MAX_CALL_SECONDS` soniyadan oshmaydi.
- Natijalar: toʻlov vaʼdalari, yozilganlar, operator vazifalari va har bir suhbat matni. «Natijalar (CSV)» Excel'da ochiladi.

### Qonun va odob

Oʻzbekistonda shaxsga doir maʼlumotlar, reklama va qarz undirish boʻyicha qonun talablari bor. Kampaniyani boshlashdan oldin yurist bilan maslahatlashing: mijoz raqamidan foydalanishga asos (rozilik yoki shartnoma), reklama qoʻngʻiroqlariga rozilik, qoʻngʻiroq vaqti va qarz haqida gapirish tartibi. Tizimdagi cheklovlar (ruxsat etilgan soatlar, urinishlar soni, «qoʻngʻiroq qilmang» roʻyxati, shaxsni tekshirish, sunʼiy intellekt ekanini aytish) yordam beradi, lekin yuridik maslahatning oʻrnini bosmaydi.

## Sayt vidjeti

`.env` da `WIDGET_ENABLED=true` qiling va saytingizga qoʻshing:

```html
<script src="https://SIZNING-SERVER/widget.js" defer></script>
```

Ixtiyoriy: `data-color="#127F7B"`, `data-label="Yordamchi"`, `data-position="left"`. Vidjet `WIDGET_SCENARIO` (standart `maslahatchi`) ssenariysi boʻyicha gaplashadi. Xarajatni cheklash uchun bitta IP manzildan daqiqasiga 20 ta, hammasi boʻlib soatiga `WIDGET_MAX_PER_HOUR` ta xabar qabul qilinadi. Server proksi orqasida ishlasa (Railway, Render, nginx), proksi manzilini `FORWARDED_ALLOW_IPS` muhit oʻzgaruvchisiga yozing.

## API va boshqa agentlar

Barcha soʻrovlarga `X-API-Key: <API_KEY>` sarlavhasini qoʻshing. Toʻliq roʻyxat: `http://localhost:8000/docs`.

| Soʻrov | Nima qiladi |
|---|---|
| `POST /api/tts` | MP3 qaytaradi |
| `POST /api/tts/full` | MP3 havolasi, SRT, oʻqilgan matn, davomiylik va `audio_base64` |
| `POST /api/jobs`, `GET /api/jobs/{id}` | Fonda ovozlashtirish: jarayon foizi va natija. `base` va `redo` bilan faqat oʻzgargan gap qayta oʻqiladi |
| `POST /api/check` | Matnni oldindan tekshirish: soʻzlovchilar, xato teglar, sonlar qanday oʻqilishi, taxminiy davomiylik |
| `GET /api/voices?engine=gemini` | Dvigatel ovozlari |
| `POST /api/agent/chat` | Agent bilan bitta xabar almashish |
| `POST /api/campaigns` | Jadvaldan kampaniya yaratish |
| `GET /api/calls` | Qoʻngʻiroqlar va natijalar |

```bash
curl -X POST http://localhost:8000/api/tts/full \
  -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
  -d '{"text": "[xursand] Assalomu alaykum!", "engine": "gemini", "voice": "Kore"}'
```

Python yoki LLM agenti uchun `agent_tool.py` tayyor: unda `uzbek_tts` vositasining sxemasi (`TOOL_SCHEMA`) va `synthesize()` funksiyasi bor.

```bash
OVOZ_URL=http://localhost:8000 OVOZ_API_KEY=... python agent_tool.py "[reklama] Faqat bugun!" --engine gemini --out reklama.mp3
```

## Xavfsizlik

- Serverni internetga chiqarishdan oldin `ADMIN_PASSWORD` va `API_KEY` ni oʻrnating. Ularsiz panel ochiq turadi (faqat oʻz kompyuteringizda ishlatish uchun), qoʻngʻiroq qilish, kampaniyani boshlash va ovoz klonlash esa umuman yopiq.
- Brauzerda login: `admin`, parol: `ADMIN_PASSWORD`.
- `.env` faylini hech kimga bermang va git'ga qoʻshmang.

## Testlar

```bash
pip install -r requirements-dev.txt
pytest -q
```

Ovozning oʻzini eshitib tekshirish uchun alohida vosita bor: `.claude/skills/ovoz-tinglash` (ichida `SKILL.md`). U soʻzlar, shovqin, uzilish, kulgi va ohanglarni, `harflar.py` esa oʻ/o, gʻ/g, x/h, q/k ajratib aytilganini tekshiradi. Qaysi javobiga qancha ishonsa boʻlishi ham yozilgan.

Testlar tashqi xizmatlarsiz ishlaydi: Claude, ovoz dvigatellari va telefoniya soxta (fake) obyektlar bilan almashtiriladi, audio esa ffmpeg bilan haqiqatan qayta ishlanadi.

## Tuzilishi

```text
app/
  main.py            sahifalar va API
  studio.py          studiya: fondagi ish, tarix, fayllar, chegaralar
  library.py         tayyor audiolar ombori
  listen.py          tayyor ovozni eshitib tekshirish
  cutter.py          bitta audioni gaplarga ajratish
  names.py           ismga qarab ovoz tanlash
  config.py          .env sozlamalari
  emotions.py        ohang va tovush teglari
  normalize.py       raqam, sana, summani soʻzga aylantirish
  audio.py           ffmpeg, aralashtirish, effektlar, μ-law, ovoz faolligini aniqlash
  tts/               Edge, Gemini, ElevenLabs, Aisha
  stt/               ElevenLabs Scribe, Gemini
  agent/             Claude bilan suhbat, vositalar, ssenariylar, telefon sessiyasi
  telephony/         Twilio, Asterisk, avtomatik terish
asterisk/            Asterisk sozlama namunalari
static/              brauzer sahifalari va vidjet
tests/               testlar
agent_tool.py        tashqi agentlar uchun vosita
```

## Manbalar

- [ElevenLabs modellari (Eleven v3, audio teglari)](https://elevenlabs.io/docs/overview/models)
- [ElevenLabs: oʻzbekcha nutqni tanish](https://elevenlabs.io/speech-to-text/uzbek)
- [Gemini: nutq yaratish (TTS)](https://ai.google.dev/gemini-api/docs/generate-content/speech-generation)
- [Aisha: Text-to-Speech API](https://aisha.group/en/api-documentation/text-to-speech)
- [Twilio Media Streams](https://www.twilio.com/docs/voice/media-streams)
- [Asterisk AudioSocket](https://docs.asterisk.org/Configuration/Channel-Drivers/AudioSocket/)
