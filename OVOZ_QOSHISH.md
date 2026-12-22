# Yangi haqiqiy ovoz qoʻshish

Gapiring modelida ikkita odam ovozi bor: F1 va M1. Bola, bobo, buvi yoki oʻzingizning ovozingiz kerak boʻlsa, modelni shu odamning yozuvida oʻqitish mumkin. Ton va tembr effekti bu ishni bajarmaydi: u faqat F1 yoki M1 ni oʻzgartiradi.

Bu ish bir marta qilinadi va NVIDIA videokartali Linux kompyuter talab qiladi (12 GB video xotira, 30 GB disk). Oʻz kompyuteringizda boʻlmasa, bir necha soatga ijaraga olinadi. Bu yoʻlni biz oʻzimiz sinamadik: quyidagi raqamlar model mualliflarining [yoʻriqnomasidan](https://huggingface.co/islomov/gapi-uz-gapiring-v2/blob/main/FINETUNE.md).

## 1. Rozilik

Ovoz egasi yozma rozilik beradi: kim, qachon, ovozidan nima uchun foydalaniladi. Bola ovozi uchun ota-onasi yoki vasiysi ham imzolaydi. Mashhur odam, aktyor yoki boshqa xizmat diktorining ovozini ruxsatsiz oʻqitish mumkin emas. Rozilik matnini yurist bilan kelishib oling.

## 2. Yozuv

- Bitta odam, bitta xona, bitta mikrofon; musiqa va boshqa ovozlarsiz; 24 kGs yoki undan yuqori.
- Jami bir soatcha toza nutq, har biri 3–15 soniyalik boʻlaklar.
- Har bir boʻlakning matni aynan aytilgan soʻzlar boʻlsin: raqamlar soʻz bilan. Notoʻgʻri matn kam yozuvdan ham yomonroq.
- Har boʻlakka u haqiqatan qanday oʻqilgan boʻlsa, shu rol va ohang yoziladi. Yangi ovoz faqat yozib olingan ohanglarni oʻrganadi.
- Bitta sokin, toza 4–8 soniyalik boʻlak «namuna» boʻladi.

## 3. Oʻqitish va ONNX ga oʻtkazish

Buyruqlar mualliflarning yoʻriqnomasida bosqichma-bosqich yozilgan: `prepare_model.py`, `prepare_data.py`, `train.py`, `export_onnx.py`. Ularning sinovida bir soatlik yozuv RTX 3090 da 8 daqiqada oʻqitilgan va 200 qadam eng yaxshi natija bergan. Uzoqroq oʻqitilsa, ovoz ozgina yaqinlashadi, lekin soʻzlar buziladi: 2–3 xil qadamni eksport qilib, quloq bilan tanlang.

## 4. Saytga qoʻshish

Tayyor papkani `data/modellar/ovozlar/` ichiga koʻchiring va yoniga `ovoz.json` yozing:

```text
data/modellar/ovozlar/aziza/
  bundle.json, tokenizer.json, *_int8.onnx
  voices/aziza.npy
  ovoz.json
```

```json
{
  "name": "Aziza",
  "gender": "ayol",
  "age": "katta",
  "tone": "yoʻgʻon",
  "note": "katta yosh, muloyim",
  "consent": "2026-12-20, yozma rozilik, reklama va audiokitob uchun",
  "license": "shaxsiy foydalanish"
}
```

Sahifani yangilang: ovoz «Qoʻshilgan ovozlar» guruhida chiqadi va F1, M1 kabi hamma uslubda ishlaydi. `consent` yozilmagan ovoz roʻyxatga qoʻshilmaydi. Bu matn ovoz kartasida koʻrinadi: unga familiya, telefon va hujjat raqamini yozmang, imzolangan rozilikni oʻzingizda saqlang. `gender`: `ayol`, `erkak` yoki `bola`. `age` (yozish shart emas): `ogil`, `qiz`, `osmir`, `yosh`, `orta`, `katta`, `bobo`, `buvi`; `tone`: `ingichka`, `oʻrta`, `yoʻgʻon`. Shu ikkisi yozilsa, ovoz oʻz toifasida («Bobo», «Qiz bola», «Yoʻgʻon» …) ham topiladi: yoshni odam haqiqatan shu yoshda boʻlsagina yozing.

Model fayllari CC BY 4.0: yangi ovozda ham «Gapiring by Gapi, an adaptation of Kyutai Pocket TTS» yozuvi qoladi.
