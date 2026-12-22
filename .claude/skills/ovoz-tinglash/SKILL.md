---
name: ovoz-tinglash
description: Ovoz (audio, TTS, diktor yozuvi) sifatini haqiqatan eshitib tekshiradi - so'zlar to'liq aytilganmi, shovqin, xirillash, uzilish, uzun jimlik bormi, kulgi va boshqa tovushlar eshitiladimi, ohang (xursand, g'amgin, pichirlash ...) oddiy o'qishdan ajraladimi. Ovozni tinglab ko'r, tekshir, ovozlarni solishtir, nuqson bormi deyilganda yoki ovoz, uslub, ohang, kesish, yig'ish kodi o'zgargandan keyin ishlating. Use when asked to listen to, check, compare or verify Uzbek speech audio.
---

# Ovozni eshitib tekshirish

Claude audioni o'zi eshita olmaydi. Bu vosita uning o'rniga uch yo'l bilan eshitadi:

1. **O'lchov** (numpy, kalit kerak emas): shovqin, xirillash, uzilish, jimlik, ohang tekisligi.
2. **Tinglovchi modellar** (Google, `GEMINI_API_KEY` kerak): audio qayta matnga aylantiriladi va so'zma-so'z
   solishtiriladi; ikki yozuv yonma-yon eshittirilib, qaysi biri g'amginroq, qaysi birida kulgi borligi so'raladi.
3. **Harfma-harf eshitish** (ochiq model, o'z kompyuteringizda, kalit kerak emas): `o'` bilan `o`, `g'` bilan `g`,
   `x` bilan `h`, `q` bilan `k` ajratib aytilganmi va gap boshqa tilga og'ib ketmaganmi.

"Tingladim" deb faqat shu buyruqlar bajarilgandan keyin ayting va natijani vosita nomi bilan ayting:
"nutqni tanish modeli hamma so'zni eshitdi", "tinglovchi model kulgini topdi".

## Buyruqlar

```bash
T=.claude/skills/ovoz-tinglash/scripts/tingla.py
python3 $T sinov                                    # avval: vositaning o'zi ishlayaptimi (7 holat, 15 soniya)
python3 $T fayl ovoz.mp3 --matn "Aytilishi kerak bo'lgan matn"
python3 $T taqqosla xursand.mp3 oddiy.mp3 --savol xursand
python3 $T tovush ovoz.mp3 --nima kulgi
python3 $T ohanglar --ovoz Kore                     # 19 ta ohang: Flash limitidan 2 ta so'rov
python3 $T ovozlar --faqat Kore,Puck,@bola          # --faqat bo'lmasa hammasi: 40 ta so'rov
python3 .claude/skills/ovoz-tinglash/scripts/harflar.py ovoz.mp3 --matn "Aytilishi kerak bo'lgan matn"
```

`--lite` - ovozni zaxira modelda (Flash-Lite) yasaydi: asosiy modelning kunlik limiti sarflanmaydi. Chiqish kodi 0 -
hammasi joyida, 1 - nuqson bor. Loyiha kutubxonalari (`requirements.txt`) va `ffmpeg` kerak.

## Qachon nima qilinadi

- **Bitta tayyor audio**: `fayl` + matn. NUQSON chiqsa, sababi yozilgan bo'ladi.
- **Ohang uslubi o'zgardi** (`app/emotions.py`): yangi uslub bilan va uslubsiz bir xil gapni yasab, `taqqosla`. Gapning
  ma'nosi betaraf bo'lsin ("Ertaga soat beshda ko'chada uchrashamiz"): "Juda xursandman!" degan gapni model ohangsiz
  ham xursand o'qiydi va farq ko'rinmaydi. Bitta ovozga ishonmang, kamida ikkitasida sinang.
- **Kesish, yig'ish, tezlik kodi o'zgardi**: `ohanglar --lite` va `ovozlar --lite --faqat Kore,Puck,@bobo`.
- **Chiqarishdan oldin**: `sinov`, keyin `ohanglar` va `ovozlar`.

## Harfma-harf eshitish

`harflar.py` matnni ovozga majburan tekislaydi va har shubhali harfni o'xshashi bilan solishtiradi: "bo'ldi" deyildimi
yoki "boldi". Modelga til aytilmaydi: gap ozarbaychaga yoki turkchaga og'ib ketgan bo'lsa, o'sha yozuvda yozadi. Birinchi
safar 292 MB model yuklab olinadi (`~/.cache/ovoz-tinglash`), `pip install onnxruntime` kerak.

- 95 ta haqiqiy o'zbek so'zlovchisida to'g'ri harf eshitilgani: g 100%, q 100%, o 99%, k 97%, o' 89%, h 88%, x 85%,
  g' 59%. Shundan past bo'lsa, qarab chiqing; bitta-ikkita sust harf nuqson emas, odamlarda ham bo'ladi.
- Bir xil 12 gapda odamlar va saytning Kore, Puck ovozlari: o' 91% ga 96%, x 89% ga 100%, h 77% ga 75-92%.
- **Aksentni o'lchamaydi**: arab, turk, nepal va rus ovozlari o'qigan o'zbekcha matnda ham hamma harf to'g'ri chiqdi va
  hammasi "o'zbekcha" deb yozildi. "O'zbekcha talaffuzi tekshirildi" demang, "tovushlar ajratib aytilgan" deng.
- Ozarbaychada ham deyarli bir xil gap ("Go'zalligingiz uchun eng yaxshisi!") qisqa va yolg'iz o'qilsa, ba'zi ovoz
  og'ib ketadi: oldiga yoki ortiga gap qo'shilsa, yo'qoladi.
- Bola va multfilm ovozini model past eshitadi, shuning uchun vosita ovozni 3 va 5 yarim ton pasaytirib ham sinaydi.

## Natijaga qancha ishonsa bo'ladi

Har bir savol javobi oldindan ma'lum yozuvlarda sinalgan (2026-yil 21-dekabr):

| Tekshiruv | Sinov | Natija |
|---|---|---|
| So'zlar va nuqsonlar | 160 ta haqiqiy odam yozuvi (o'zbekcha) | o'rtacha moslik 98,9%; 17 tasi belgilandi: 8 tasida kuchli shovqin, 5 tasida uzun jimlik bor edi, 4 tasida so'z topilmadi |
| Buzilgan audio | shovqin, xirillash, uzilish, kesilgan gap, jimlik, jim fayl | hammasi sezildi, tozasiga tegilmadi |
| Ohang (`taqqosla`) | aktyorlarning 60 juft yozuvi | 53 tasi to'g'ri (88%) |
| Kulgi (`tovush`) | 24 ta kulgi, 24 ta kulgisiz yozuv | 22 tasi topildi, yolg'on javob 0 |
| Boshqa tovushlar | tovushsiz 14 ta yozuv | 3-5 tasida yolg'on "bor": "YO'Q" javobi ishonchliroq |
| Keksa ovoz | 14 juft yozuv | 13 tasi to'g'ri |

`taqqosla` ikkala tartibda so'raydi: "Farqi aniq emas" degani javob tartibga qarab o'zgargan, ya'ni model farqni
eshitmagan. Buni "o'tdi" deb hisoblamang.

## Bu vosita bilan baholab BO'LMAYDI

- **Tabiiylik, "haqiqiy odamdekmi"** va **o'zbekcha talaffuz sofligi**. Sinovda model haqiqiy o'zbek so'zlovchisini
  12 martadan 0 marta tanladi, ya'ni teskari javob berdi. Bunday savol bermang va "tabiiy ekani tekshirildi" demang.
  Buni odam eshitib baholaydi: 3-5 ta namuna yuborib, foydalanuvchidan so'rang.
- **Bola ovozi rostdan boladekmi**: sinab bo'lmagan.
- **Urg'u to'g'riligi** (yangi - yangí): nutqni tanish modeli urg'uni ko'rsatmaydi.

## Diqqat

- Kalitni chiqarmang, faylga yozmang, repoga qo'shmang.
- Sinov uchun olingan odam yozuvlari (RAVDESS, CREMA-D, FLEURS) repoga qo'shilmaydi: ularning litsenziyasi boshqa.
- Bepul kalitda asosiy modelga kuniga 10 ta ovoz so'rovi beriladi (har kalit va modelga alohida), limit Toshkent vaqti
  bilan 13:00 da (yozda 12:00) yangilanadi. Sayt ham shu kalitlarda ishlaydi: hammasini sinovga sarflamang.
