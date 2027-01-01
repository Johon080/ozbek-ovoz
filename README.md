# Oʻzbek Ovoz

Oʻzbek tilida gapiradigan ovoz studiyasi va telefon agenti. Bitta serverda:

- **Ovoz studiyasi.** Matnni ravon oʻzbekcha ovozga aylantiradi. Avval ovoz tizimi, keyin uning ovozi va uslubi tanlanadi:
  - **Gapiring** (kompyuterning oʻzida, bepul, cheksiz, internetsiz): F1 ayol va M1 erkak ovozi, 43 xil uslub va ohang; yana 20 ta rol (bolalar, yoshlar, dublaj).
  - **Google** (internet orqali, kunlik limiti bor): 30 ta ovoz va 35 ta rol (bolalar, yoshlar, dublaj), yana 13 ta yaratilgan ovoz; sahifada **Google** va **Diktorlar** boʻlimlariga ajratilgan, 19 xil ohang (pichirlab, baqirib, kulib, yigʻlab ...), 10 xil tovush.
  - **Ikki xil talaffuz.** «Diktorcha»: yozilganidek, adabiy, aniq. «Toshkentcha»: jonli suhbatdagidek, «men ham» emas, «manam» deydi.
  - Ikkalasida: dialog va har bir qatorga alohida ovoz, uslub, tezlik; talaffuz lugʻati; aniq pauzalar; ovoz toni va tembr; fon tovushi, effekt va musiqa alohida trekda; kerakli soniyaga sigʻdirish; MP3, WAV, Telegram uchun OGG va SRT subtitr. Bitta gapni qayta oʻqitish mumkin, qolgani oʻzgarmaydi. Loyihalar saqlanadi va qayta ochiladi. Sahifa oʻzbek va rus tilida.
- **Ovozni tinglab tekshirish.** Google audiolari foydalanuvchiga berilishidan oldin nutqni tanish modeliga eshittiriladi: soʻz tushib qolgan yoki buzilgan gap qayta oʻqitiladi.
- **Suhbatdosh agent.** Claude asosida: qarzni muloyim eslatadi, qabulga yozadi (zapis), uchrashuvni eslatadi, sayt mehmonlariga javob beradi. Mijozning gapini tushunadi, savolga javob beradi, natijani saqlaydi.
- **Telefon qoʻngʻiroqlari.** Twilio yoki oʻz Asterisk serveringiz orqali: kiruvchi va chiquvchi qoʻngʻiroqlar, mijozlar roʻyxati boʻyicha kampaniya, qayta urinish, ruxsat etilgan soatlar, operatorga ulash.
- **Sayt vidjeti.** Saytingizga bitta qator kod bilan qoʻyiladigan yordamchi (matn va ovoz).
- **API.** Boshqa agentlar, botlar va saytlar uchun (`agent_tool.py` tayyor vosita).

## Kompyuterga oʻrnatish

Bitta buyruq hammasini oʻzi oʻrnatadi, brauzerda ochadi va ish stoliga belgi qoʻyadi. Keyingi safar shu belgini bosish kifoya. Administrator paroli va API kalit kerak emas.

**Mac va Linux** (Terminal):

```bash
curl -fsSL https://raw.githubusercontent.com/Johon080/ozbek-ovoz/main/ornat.sh | bash
```

**Windows** (PowerShell):

```powershell
irm https://raw.githubusercontent.com/Johon080/ozbek-ovoz/main/ornat.ps1 | iex
```

| | |
|---|---|
| Kerak | macOS 13+, 64-bitli Windows 10/11 yoki Linux; 2 GB boʻsh joy; Gapiring uchun 1 GB boʻsh xotira |
| Yuklab olinadi | dastur va kutubxonalar (taxminan 100 MB), birinchi ochilganda Gapiring modeli (347 MB). Keyin internet kerak emas |
| Qayerda turadi | `ozbek-ovoz` papkasi: audio va modellar `data` ichida, kalitlar `.env` da |
| Yangilash | shu buyruqni qayta bering: audio, loyiha va kalitlar joyida qoladi |
| Toʻxtatish | Sozlamalar → «Dasturni toʻxtatish» |
| Kompyuter umumiy boʻlsa | kompyuterda boshqa odamning ham akkaunti bor boʻlsa, `.env` ga `ADMIN_PASSWORD=parol` yozing (login: admin). Aks holda dastur yoqiq turganda u ham saytni ocha oladi |
| Butunlay oʻchirish | dasturni toʻxtatib, papkani va ish stolidagi belgini oʻchiring |

Server faqat shu kompyuterning oʻzini tinglaydi (`127.0.0.1`): tarmoqqa ham, internetga ham port ochilmaydi. Gapiring va Saida tanlanganda matn ham, ovoz ham kompyuterdan chiqmaydi; Google ovozi tanlanganda matn Google serveriga yuboriladi.

### Telefondan ulanish

Telefon katta modelni oʻzida ishlata olmaydi, shuning uchun u kompyuterga ulanadi: ovozni kompyuter tayyorlaydi. Ikkalasini [Tailscale](https://tailscale.com/download) yopiq tarmogʻi bogʻlaydi (shaxsiy foydalanish uchun bepul).

1. Kompyuterga va telefonga Tailscale oʻrnating, ikkalasida bitta akkaunt bilan kiring.
2. Saytda Sozlamalar → «Telefondan ulanish» → «Yoqish» ni bosing. Tailscale birinchi marta ruxsat soʻrasa, ochilgan sahifada «Enable» ni bosing.
3. Telefon kamerasini chiqqan QR kodga qarating. Sahifani «Bosh ekranga qoʻshish» orqali ilova qilib qoʻysa boʻladi.

Manzil HTTPS bilan ishlaydi va faqat sizning akkauntingizdagi qurilmalarga ochiladi, begonalarga 403 qaytadi. Kompyuter oʻchiq boʻlsa, telefondagi sahifa ochiladi va «Server oʻchiq» deb aytadi.

### Dasturchilar uchun

```bash
pip install -r requirements.txt -r requirements-lokal.txt      # lokal ovozlarsiz: faqat requirements.txt va tizimda ffmpeg
python yurgiz.py server
```

Internetdagi server uchun Docker (lokal ovozlarsiz, Google kaliti bilan):

```bash
docker build -t ozbek-ovoz .
docker run -p 8000:8000 --env-file .env -v ozbek-data:/data ozbek-ovoz
```

Serverga 512 MB xotira yetadi: 20 000 belgilik matnda sayt 350 MB gacha oladi. Xotirasi 700 MB dan kam serverda ishlar navbat bilan, bittadan bajariladi. Docker va Railway `requirements.lock`, oʻrnatish buyrugʻi esa `requirements-lokal.lock` dagi aniq versiyalarni oʻrnatadi: yangi chiqqan kutubxona saytni toʻsatdan buzib qoʻymaydi.

## Lokal ovoz modellari

| Model | Hajmi | Xotira | Tezligi* | Harf xatosi** |
|---|---|---|---|---|
| Gapiring Large INT8 («Tez», odatdagisi) | 347 MB | 0,8 GB | 1,8× | 4,0% |
| Gapiring Large FULL («Toʻliq») | 1 307 MB | 2,3 GB | 0,8× | 4,3% |
| Gapiring Edge («Yengil», kuchsiz kompyuter uchun) | 118 MB | 0,35 GB | 4,9× | 4,0% |
| Saida (Silero v5) | 89 MB | 0,2 GB | 30× dan ortiq | boshqa matnlarda 3,2% |
| «Quloq»: ovoz emas, tekshiruvchi (ixtiyoriy) | 458 MB | 0,85 GB | 25× | |

\* Server protsessorining 2 ta oqimida (Xeon 2,3 GGs): 1 soniyada necha soniya ovoz tayyor boʻladi. \*\* 28 ta qiyin gap, ikki ovoz; nutqni tanish modeli shunday eshitgan, uning oʻzi ham haqiqiy odam yozuvlarida 4,6% xato qiladi. Toʻliq model aniqroq chiqmadi, shuning uchun odatda «Tez» tanlangan.

**Ravon oʻqishi uchun.** Ovozi va uslubi bir xil gaplar 150 belgigacha (kitob va ertakda 280) birlashtirilib, bir nafasda oʻqiladi: ohang gapdan gapga oʻtadi, pauzalar modelning oʻziniki. Har qatorga boshqa uslub qoʻyilsa, har qator alohida oʻqiladi va nutq eʼlondek uzilib chiqadi: butun matnga bitta uslub tanlagan yaxshi. «Yordamchi» uslublari eng jonlisi, «Operator» uslublari ataylab bir tekis. Gaplar orasidagi va ibora ichidagi ortiqcha jimlik hamma tizimda diktorlar nutqida oʻlchangan darajagacha qisqartiriladi (gapdan keyin 0,15–0,31 soniya, vergulda 0,2 gacha); `[pauza 1s]` bilan soʻralgan pauza, uch nuqta, diktant va ertak uslubi oʻzicha qoladi. Boʻgʻiq ovoz tiniqlashtiriladi (`app/tts/clear.py`), tiniq ovozga tegilmaydi.

**«Quloq» nima qiladi.** Tayyor boʻlgan har bir gapni nutqni tanish modeli eshitadi va matn bilan solishtiradi. Soʻz tushib qolgan, ortiqcha soʻz qoʻshilgan yoki soʻz buzilgan boʻlsa, gap boshqa urinishda qayta oʻqiladi va eng toʻgʻrisi olinadi. Son va summalar soʻzma-soʻz solishtiriladi: bitta son boshqacha chiqsa ham gap qayta oʻqiladi; baribir toʻgʻrilanmasa, sahifada oʻsha gap yonida ogohlantirish chiqadi. Hammasi shu kompyuterning oʻzida. Uni «Ovoz modellari» sozlamasidan bir marta yuklab olasiz, xohlasangiz oʻchirasiz: usiz ham hamma ovoz ishlaydi. Talaffuzning chiroyi va aksentini bilmaydi, ularni quloq bilan oʻzingiz baholaysiz.

**Kichik serverda (Railway va shunga oʻxshash).** Lokal ovozni onlayn saytning oʻzida ham ochsa boʻladi, 1 GB xotira yetadi: «Tez» katta model bilan butun sayt 0,6 GB gacha band qiladi (uzun audio yigʻilayotganda model xotiradan vaqtincha boʻshatiladi). Oʻzgaruvchilar: `ENABLED_ENGINES=gapiring,gemini`, `GAPIRING_MODELS=tez,saida`, `MODEL_IDLE_MINUTES=10` (bekor turgan model xotirani boʻshatadi). Diski 500 MB boʻlsa yana `MODELS_TEMP=saida` (Saida vaqtinchalik diskda turadi va har ishga tushganda qayta yuklanadi) va `RENDER_STORE_MB=60` (saqlangan audiolar joyi; yuklangan fon musiqasiga yana shuning uchdan biri beriladi). Taklif qilinmaydigan modellarning eski fayllari oʻzi oʻchadi. Katta model 2 yadroli serverda ovozning oʻzidan sekinroq tayyorlaydi; tezlik muhimroq boʻlsa, `GAPIRING_MODELS=yengil,saida` va `RENDER_STORE_MB=140` qoʻying: qariyb uch barobar tezroq, ovozi soddaroq. Bunday serverda har bir mehmonga bitta matnda 20 000, bir kunda 60 000 belgi beriladi: bitta odam serverni band qilib qoʻymasin. Yadrosi 4 tadan kam serverda model bitta oqimda ishlaydi, bu ikki barobar tezroq.

Hech bir model 100% xatosiz emas. Raqam, sana va summalar «Qanday oʻqiladi» qatorida oldindan koʻrinadi, notoʻgʻri oʻqilgan soʻz talaffuz lugʻatiga yoziladi, bitta gap qayta oʻqitiladi. F1 va M1 katta summalarni (million, milliard) baʼzan adashtiradi: «Quloq» yoqilmagan boʻlsa, sayt bunday audio ostida eslatma chiqaradi, yuborishdan oldin eshitib koʻring.

**Gapiring nimani qila olmaydi:** pichirlash, baqirish, yigʻlash va hayronlik unda yoʻq, sayt buni aytadi va soxta effekt qoʻymaydi. Haqiqiy bola, bobo yoki buvi ovozi ham yoʻq: ton va tembr oʻzgartirilgan presetlarga «effekt» deb yozilgan. Yangi haqiqiy ovoz qoʻshish: [OVOZ_QOSHISH.md](OVOZ_QOSHISH.md).

**Litsenziya.** Gapiring by [Gapi](https://gapi.uz), an adaptation of [Kyutai Pocket TTS](https://huggingface.co/kyutai/pocket-tts), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): [model sahifasi](https://huggingface.co/islomov/gapi-uz-gapiring-v2). Saida: [Silero](https://github.com/snakers4/silero-models) `v5_cis_base_nostress`, MIT. Quloq: [uzinfocom-edu-ai/asr-uz-fastconformer-large](https://huggingface.co/uzinfocom-edu-ai/asr-uz-fastconformer-large), Apache-2.0, ONNX nusxasi [OpenVoiceOS](https://huggingface.co/OpenVoiceOS-Model-Exports/asr-uz-fastconformer-large-onnx) dan. Bu yozuvlarni saytdan olib tashlamang.

## Ovoz dvigatellari

| Dvigatel | Kalit | Emotsiyalar | Klonlash | Qachon tanlash kerak |
|---|---|---|---|---|
| Gapiring va Saida | kerak emas | 43 ta uslub, kulgi | yoʻq | Oʻz kompyuterida bepul va cheksiz: diktor, reklama, ertak, telefon matnlari |
| Gemini TTS | `GEMINI_API_KEY` | haqiqiy | yoʻq | Diktor ovozlari, pichirlash, baqirish, yigʻlash, 30 ta ovoz va 43 ta rol |
| ElevenLabs v3 | `ELEVENLABS_API_KEY` | eng ifodali | ha | Oʻz ovozingizni klonlash, mijoz gapini tanish |
| Aisha / VoiceLab | `AISHA_API_KEY` | qisman (kayfiyat) | oʻz kabinetida | VoiceLab.uz ovozlari, rasmiy API orqali |
| Edge (Madina, Sardor) | kerak emas | faqat taqlid | yoʻq | Oddiy oʻqish, eʼlon |

Shaxsiy kompyuterda faqat Gapiring va Google koʻrinadi, boshqasi `ENABLED_ENGINES` bilan qoʻshiladi. Bir tizim ishlamay qolsa, sayt boshqasiga oʻzi oʻtmaydi: pullik xizmat bilmasdan ishlatilib qolmaydi.

**VoiceLab haqida.** VoiceLab.uz saytidagi ovozlar aktyorlarga va kompaniyaga tegishli, shuning uchun ularni nusxalamadik. Ularni qonuniy ishlatish yoʻli bor: VoiceLab ortidagi Aisha kompaniyasining rasmiy API'si. `.env` ga oʻz `AISHA_API_KEY` kalitingizni yozing. Aisha javob formati ochiq hujjatlar asosida yozilgan va haqiqiy kalit bilan sinalmagan: xato chiqsa, `app/tts/aisha.py` ni tekshiring.

## Tayyor namunalar

Bosh sahifadagi 8 ta namuna (reklama, video, dialog, hikoya, multfilm, tabrik, yangilik, avtojavob), Google'ning 30 ta ovozi, 35 ta rol va 13 ta yaratilgan ovoz, Gapiringning 28 ta ovozi (2 tasi asl, qolgani shu ikki ovozga berilgan uslub va effekt), 19 ohang va 10 tovushning har birida tinglash tugmasi bor. Ular oldindan yozib qoʻyilgan (`static/namuna`), shuning uchun eshitish Google limitini sarflamaydi. Namunadan boshlash uchun kartani bosing: matn va ovoz tayyor qoʻyiladi, oʻzingiznikiga almashtirasiz.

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

Bir lahzalik tovushlar: `[kulgi]`, `[yengil kulgi]`, `[qiqirlash]`, `[xorsinib]`, `[entikish]`, `[hiqillash]`, `[nafas]`, `[yotal]`, `[tomoq qirish]`, `[esnash]`. Pauza: `[pauza 1s]`, `[pauza 500ms]`. KATTA HARFLAR bilan yozilgan soʻz urgʻu bilan oʻqiladi. Bitta qatorning balandligi: `[balandlik +3]` yoki `[balandlik -3]` (detsibel), soʻz bilan ham boʻladi: `[balandlik past]`, `[balandlik baland]`. Butun ovozniki «Ovoz balandligi» surgichida, musiqa va fonga tegmaydi.

```text
[reklama] Diqqat! Faqat shu hafta barcha kiyimlarga 30 foiz chegirma!
[pichirlab] Sizga bir sir aytaymi? Birinchi 100 ta xaridorga sovgʻa bor.
[baqirib] Shoshiling, aksiya 20-dekabrgacha! [kulgi]
```

Raqamlar, sanalar, summalar va telefon raqamlari avtomatik soʻz bilan oʻqiladi: «1 250 000 soʻm» → «bir million ikki yuz ellik ming soʻm», «20-dekabr» → «yigirmanchi dekabr», foiz, vaqt, oʻlchov birligi va qisqartmalar ham. Studiyada «Qanday oʻqiladi» qatorida koʻrinadi, xato boʻlsa oʻz lugʻatingizga toʻgʻrisini yozib qoʻyasiz. Telefon raqami guruhlab oʻqiladi: «+998 90 123 45 67» → «plyus toʻqqiz yuz toʻqson sakkiz, toʻqson, yuz yigirma uch, qirq besh, oltmish yetti».

**Talaffuz: Diktorcha yoki Toshkentcha.** Yozilishi va aytilishi bir xil emas. Matn ustidagi tanlov ikkalasini beradi:

| Yozilgani | Diktorcha | Toshkentcha |
|---|---|---|
| Men ham keldim, menga ayting. | oʻzidek | Manam keldim, manga ayting. |
| Doʻstlar sovgʻa olyapti. | oʻzidek | Doʻstlar sovgʻa olvotti. |
| Bizning narxlarimiz qanday? | oʻzidek | Bizni narxlarimiz qanaqa? |

«Diktorcha» reklama, yangilik, taqdimot va eʼlonga mos: professional diktorlar matnni yozilganidek oʻqiydi. «Toshkentcha» bloger, doʻstona reklama va dialogga mos. Son, summa, sana va telefon raqamlari ikkalasida ham bir xil, oʻzgarmaydi. Nima qanday aytilishi «Qanday oʻqiladi» qatorida oldindan koʻrinadi; yoqmagan soʻzni oʻz lugʻatingizga yozasiz, lugʻat hamma qoidadan ustun.

**Dialog.** Qatorlarni `Ism: gap` koʻrinishida yozing: sayt suhbat ekanini oʻzi taniydi va har bir ismga mos ovoz tanlaydi (Malikaga ayol, Aliga erkak, Boboga yetuk erkak ovozi). Ovozni almashtirish uchun ism ustiga bosing. Sozlamalarda oʻchirib qoʻyish ham mumkin.

**Video uchun.** «Ovozlashtirish» dan keyin MP3 yoki WAV va SRT subtitrni yuklab oling. Fon musiqasini yuklasangiz, u ovoz ostiga qoʻshiladi va gapirilayotganda pasayadi. «Davomiylik» da kerakli soniyani yozsangiz, nutq shunga sigʻdiriladi. Ish serverda bajariladi: sahifani yopsangiz ham toʻxtamaydi.

**Qancha saqlanadi, chegarasi qancha.** Oʻz kompyuteringizda son, belgi va soat boʻyicha chegara yoʻq: uzun matn boʻlaklab oʻqiladi, yangi matnlar navbatga turadi. Audiolar 5 GB gacha saqlanadi (`RENDER_STORE_MB`), toʻlsa eng eskisi oʻchadi. Internetdagi saytda audio 14 kun turadi (`RENDER_KEEP_DAYS`), har bir mehmon faqat oʻzinikini koʻradi, loyihalari esa oʻz brauzerida saqlanadi.

**Google limiti.** Bepul kalitda har bir model kuniga 10 ta soʻrov beradi (bitta soʻrovga taxminan 1 500 belgi sigʻadi). Asosiy modelning limiti tugasa, sayt zaxira modelga oʻtadi va buni yozib qoʻyadi. Koʻp ishlatilsa, toʻlovli kalit oling. Bir nechta kalit yozilsa (vergul bilan), soʻrovlar ularga teng taqsimlanadi. Bepul kalitga yuborilgan matnni Google oʻz mahsulotlarini yaxshilash uchun ishlatishi mumkin: maxfiy matn yubormang.

## Diktor ovozlari

Google tizimidagi 7 ta diktor («Teleyangilik diktori», «TV reklama diktori», «Hujjatli film diktori» …) va 6 ta jonli suhbat ovozi yozma tavsifdan yaratilgan. Ular haqiqiy odamning ovozi emas va hech kimning yozuvidan klonlanmagan. Bunday ovoz faqat oʻzini yaratgan Google kaliti bilan oʻqiydi, shuning uchun:

- sayt ularni kalitlaringizdan oʻzi topadi, topilmaganini roʻyxatda koʻrsatmaydi;
- kunlik limiti kichikroq: u oʻzini yaratgan bitta kalitniki, shu kalitdagi boshqa ovozlar bilan umumiy. Tugasa, «Ayol ovozlari» va «Erkak ovozlari» qolgan kalitlar bilan ishlayveradi;
- tanlangan diktor vaqtincha topilmasa, oʻrniga jimgina boshqa odam oʻqimaydi: sahifa buni aytadi, tanlovingiz va tayyor audiolar joyida qoladi. Telefon agenti esa jim qolmasin deb odatdagi ovozda gapiradi;
- kalitlar almashsa yoki muddati (taxminan bir yil) tugasa, `python -m app.tts.diktor_yarat` buyrugʻi yetishmayotganlarini qayta yaratadi (bepul kalitda ham boʻladi). Kalitlaringizda shunday ovozlar bor boʻlsa, sayt yangi qoʻshilganlarini yoqilganda oʻzi yaratadi. Undan keyin saytni qayta yoqing: ochiq turgan sayt roʻyxatni olti soatda bir yangilaydi.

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

Oʻz kompyuteringizda kalit kerak emas. Parol yoki `API_KEY` qoʻyilgan serverda har bir soʻrovga `X-API-Key: <API_KEY>` sarlavhasini qoʻshing; toʻliq roʻyxat oʻsha serverning `/docs` sahifasida.

| Soʻrov | Nima qiladi |
|---|---|
| `GET /api/v1/health` | Holat: qaysi tizim va model tayyor |
| `GET /api/v1/voices?engine=gapiring` | Ovozlar |
| `GET /api/v1/presets?engine=gapiring` | Tayyor uslublar va rol/ohanglar |
| `POST /api/v1/synthesis` | Ovozlashtirishni navbatga qoʻyadi, `id` qaytaradi |
| `GET /api/v1/jobs/{id}`, `POST /api/v1/jobs/{id}/cancel` | Jarayon foizi va natija, toʻxtatish |
| `GET /api/v1/downloads/{id}.mp3` (`.wav`, `.ogg`, `.srt`) | Tayyor fayl |
| `GET /api/models`, `POST` va `DELETE /api/models/{nomi}` | Lokal modellar: holati, yuklab olish, oʻchirish |
| `POST /api/check` | Matnni oldindan tekshirish: soʻzlovchilar, xato teglar, sonlar qanday oʻqilishi, taxminiy davomiylik |
| `POST /api/jobs`, `GET /api/jobs/{id}` | Sahifaning oʻzi ishlatadigan navbat: hamma sozlama, qisman qayta oʻqitish |
| `POST /api/tts`, `POST /api/tts/full` | Kutib turib MP3 yoki havola, SRT va `audio_base64` olish |
| `GET /api/voices` | Hamma tizimlarning ovozlari, har birida `engine` nomi (`?engine=gemini` — bittasiniki) |
| `POST /api/agent/chat` | Agent bilan bitta xabar almashish |
| `POST /api/campaigns`, `GET /api/calls` | Kampaniya, qoʻngʻiroqlar va natijalar |

`engine` yozilmasa, sayt uni ovoz nomidan aniqlaydi: `Kore` — Google, `f1` — Gapiring. Ovoz ham yozilmasa, F1 oʻqiydi (Gapiring oʻrnatilmagan boʻlsa, roʻyxatdagi keyingi tizim).

Talaffuz: `"talaffuz": "diktor"` yoki `"toshkent"`. Yozilmasa, hammasi avvalgidek oʻqiladi.

```bash
curl -X POST http://localhost:8000/api/v1/synthesis -H "Content-Type: application/json" \
  -d '{"text": "Mahsulot boʻyicha qoldiq 527 000 soʻm.", "engine": "gapiring", "voice": "f1"}'
```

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
  manners.py         Gapiring uslublari va presetlar
  scene.py, tone.py  fon tovushi va effektlar, ovoz toni va tembr
  local_api.py       model fayllari, loyihalar, /api/v1
  own.py, phone.py   shaxsiy kompyuter himoyasi, telefondan ulanish
  config.py          .env sozlamalari
  emotions.py        ohang va tovush teglari
  normalize.py       raqam, sana, summani soʻzga aylantirish
  talaffuz.py        ikki xil talaffuz: diktorcha va toshkentcha
  audio.py           ffmpeg, aralashtirish, effektlar, μ-law, ovoz faolligini aniqlash
  tts/               Gapiring, Saida, Gemini, ElevenLabs, Aisha, Edge
  stt/               ElevenLabs Scribe, Gemini
  agent/             Claude bilan suhbat, vositalar, ssenariylar, telefon sessiyasi
  telephony/         Twilio, Asterisk, avtomatik terish
asterisk/            Asterisk sozlama namunalari
static/              brauzer sahifalari va vidjet
tests/               testlar
agent_tool.py        tashqi agentlar uchun vosita
ornat.sh, ornat.ps1  kompyuterga oʻrnatish (Mac va Linux, Windows)
yurgiz.py            serverni yoqish, ochish, toʻxtatish
```

## Manbalar

- [Gapiring v2 modeli](https://huggingface.co/islomov/gapi-uz-gapiring-v2) va [Python paketi](https://pypi.org/project/gapiring/)
- [Silero modellari](https://github.com/snakers4/silero-models)
- [Tailscale buyruqlari (serve)](https://tailscale.com/docs/reference/tailscale-cli)
- [ElevenLabs modellari (Eleven v3, audio teglari)](https://elevenlabs.io/docs/overview/models)
- [ElevenLabs: oʻzbekcha nutqni tanish](https://elevenlabs.io/speech-to-text/uzbek)
- [Gemini: nutq yaratish (TTS)](https://ai.google.dev/gemini-api/docs/generate-content/speech-generation)
- [Aisha: Text-to-Speech API](https://aisha.group/en/api-documentation/text-to-speech)
- [Twilio Media Streams](https://www.twilio.com/docs/voice/media-streams)
- [Asterisk AudioSocket](https://docs.asterisk.org/Configuration/Channel-Drivers/AudioSocket/)
