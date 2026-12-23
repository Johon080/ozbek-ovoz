"""Gapiring uslublari: modelning o'zi o'rganib olgan ohanglari (rol va muomala), ularning o'zbekcha nomi va belgisi.

Bu yerda faqat modelda haqiqatan bor narsalar yozilgan (gapiring 0.2.1, ROLE_MANNERS): effekt bilan yasalgani yo'q.
Modelda yo'q ohanglar (pichirlash, baqirish, hayrat, yig'i) TONES da None: sayt ularni soxtalashtirmaydi.
Uslub kaliti: "rol-muomala" yoki "rol-muomala-belgi", masalan "operator-warm", "narrator-news-serious".
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Manner:
    key: str
    group: str               # ro'yxatdagi guruh
    label: str
    write: str               # matndagi belgisi: [operator samimiy]
    near: str                # Google'dagi eng yaqin ohang (matn ikkala tizimda ham ishlasin); "/" - oddiy
    note: str
    sample: str              # shu uslub yaxshi eshitiladigan gap: namuna shu gapda yozilgan
    gap: float = 0.6         # gaplar orasidagi eng uzun tabiiy pauza, soniya

    @property
    def role(self) -> str:
        return self.key.split("-")[0]

    @property
    def manner(self) -> str:
        return self.key.split("-")[1]

    @property
    def mark(self) -> str:
        return (self.key.split("-") + [""])[2]


OPERATOR, HELPER, FORMAL, READER, FEELING = ("Telefon operatori", "Jonli yordamchi", "Rasmiy yordamchi", "Diktor", "His-tuyg\u02bbu")
# Matn boshqa kompyuterda ham o'qiladi: \u02bb o'rniga oddiy apostrof yozilsa ham belgi topiladi (emotions.fold).
_ROWS = [
    ("operator-neutral", OPERATOR, "Oddiy", "operator", "/", "aniq va xolis",
     "Assalomu alaykum, sizni eshitaman. Qanday yordam bera olaman?"),
    ("operator-warm", OPERATOR, "Samimiy", "operator samimiy", "mehribon", "iliq qabul",
     "Qo\u02bbng\u02bbiroq qilganingiz uchun rahmat. Hozir hammasini birga hal qilamiz."),
    ("operator-cheerful", OPERATOR, "Quvnoq", "operator quvnoq", "xursand", "tetik, ko\u02bbtarinki",
     "Ajoyib yangilik! Buyurtmangiz bugunoq yo\u02bblga chiqadi."),
    ("operator-empathetic", OPERATOR, "Hamdard", "operator hamdard", "mehribon", "tushunib, ko\u02bbngil ko\u02bbtarib",
     "Sizni juda yaxshi tushunaman. Bunday holat yoqimsiz, albatta yordam beramiz."),
    ("operator-calm", OPERATOR, "Xotirjam", "operator xotirjam", "sokin", "vazmin, shoshilmasdan",
     "Xavotir olmang, buyurtmangiz joyida. Hozir tekshirib beraman."),
    ("operator-dictation", OPERATOR, "Aytib yozdirish", "operator diktovka", "sekin", "yozib olishga ulgurasiz",
     "Yozib oling, iltimos. Chilonzor tumani, o\u02bbn yettinchi uy, birinchi qavat."),
    ("operator-persuasive", OPERATOR, "Ishontiruvchi", "operator ishontiruvchi", "reklama", "telefonda savdo uchun",
     "Bugun xarid qilsangiz, yetkazib berish bepul. Imkoniyatni qo\u02bbldan boy bermang."),
    ("operator-brisk", OPERATOR, "Chaqqon", "operator chaqqon", "tez", "qisqa va tez",
     "Xo\u02bbp, qabul qildim. Kuryer yarim soatda yetib boradi."),
    ("operator-serious", OPERATOR, "Jiddiy", "operator jiddiy", "jiddiy", "ish yuzasidan, qat\u02bciy",
     "Shartnoma muddati ertaga tugaydi. Hujjatlarni bugun topshirishingiz kerak."),

    ("assistant-neutral", HELPER, "Oddiy", "yordamchi", "/", "jonli suhbat ohangi",
     "Men shu yerdaman. Savolingizni bemalol berishingiz mumkin."),
    ("assistant-warm", HELPER, "Samimiy", "yordamchi samimiy", "mehribon", "iliq, tabassum bilan",
     "Salom! Sizni yana ko\u02bbrib turganimdan juda xursandman."),
    ("assistant-cheerful", HELPER, "Quvnoq", "yordamchi quvnoq", "xursand", "quvonch bilan",
     "Zo\u02bbr! Hammasi tayyor, endi bemalol boshlasak bo\u02bbladi."),
    ("assistant-empathetic", HELPER, "Hamdard", "yordamchi hamdard", "mehribon", "dardingizga sherik",
     "Bu haqiqatan og\u02bbir bo\u02bblsa kerak. Sizni tushunaman."),
    ("assistant-calm", HELPER, "Xotirjam", "yordamchi xotirjam", "sokin", "sokin, vazmin",
     "Chuqur nafas oling. Shoshiladigan joyimiz yo\u02bbq."),
    ("assistant-dictation", HELPER, "Aytib yozdirish", "yordamchi diktovka", "sekin", "sekin va bo\u02bblib",
     "Birinchi, ikkita piyoz to\u02bbg\u02bbrang. Ikkinchi, yog\u02bbni qizdiring."),
    ("assistant-soothing", HELPER, "Taskin beruvchi", "yordamchi taskin", "sokin", "tinchlantirib",
     "Hammasi joyida bo\u02bbladi. Ko\u02bbzingizni yuming va dam oling."),
    ("assistant-serious", HELPER, "Jiddiy", "yordamchi jiddiy", "jiddiy", "muhim gap uchun",
     "Buni diqqat bilan eshiting. Parolingizni hech kimga aytmang."),
    ("assistant-neutral-hesitant", HELPER, "O\u02bbylanib", "yordamchi o\u02bbylanib", "/", "odamdek to\u02bbxtalib, o\u02bbylab gapiradi",
     "Bu savolni ko\u02bbp berishadi. Menimcha, ikkinchi yo\u02bbli osonroq."),

    ("assistant_formal-neutral", FORMAL, "Oddiy", "rasmiy", "/", "bir tekis, aniq",
     "Hurmatli mijoz, arizangiz qabul qilindi. Javobni uch kun ichida olasiz."),
    ("assistant_formal-warm", FORMAL, "Samimiy", "rasmiy samimiy", "mehribon", "odobli va iliq",
     "Bizni tanlaganingiz uchun minnatdormiz. Sizga xizmat qilish biz uchun sharaf."),
    ("assistant_formal-cheerful", FORMAL, "Quvnoq", "rasmiy quvnoq", "xursand", "bayramona, lekin rasmiy",
     "Sizni kompaniyamizning tug\u02bbilgan kuni bilan tabriklaymiz!"),
    ("assistant_formal-empathetic", FORMAL, "Hamdard", "rasmiy hamdard", "mehribon", "uzr so\u02bbrash uchun",
     "Yuzaga kelgan noqulaylik uchun uzr so\u02bbraymiz. Muammoni bugunoq hal qilamiz."),
    ("assistant_formal-calm", FORMAL, "Xotirjam", "rasmiy xotirjam", "sokin", "e\u02bclon va eslatmalar uchun",
     "Eslatib o\u02bbtamiz, qabul ertaga ertalab soat to\u02bbqqizda boshlanadi."),
    ("assistant_formal-dictation", FORMAL, "Aytib yozdirish", "rasmiy diktovka", "sekin", "rekvizit va manzil uchun",
     "Hisob raqamini yozib oling. Yigirma, ikki yuz sakson, uch."),
    ("assistant_formal-soothing", FORMAL, "Taskin beruvchi", "rasmiy taskin", "sokin", "muloyim",
     "Tashvishlanmang, ma\u02bclumotlaringiz ishonchli saqlanmoqda."),
    ("assistant_formal-serious", FORMAL, "Jiddiy", "rasmiy jiddiy", "jiddiy", "ogohlantirish uchun",
     "Diqqat. Texnik ishlar sababli xizmat vaqtincha to\u02bbxtatiladi."),

    ("narrator-book", READER, "Audio kitob", "audio kitob", "hikoya", "uzoq tinglashga qulay",
     "Kech kuz edi. Bog\u02bbdagi daraxtlar yalang\u02bbochlanib, yo\u02bblaklarni sariq barglar qoplagan edi."),
    ("narrator-article", READER, "Maqola", "maqola", "/", "tushuntirib o\u02bbqiydi",
     "Asalarilar kuniga bir necha ming gulga qo\u02bbnadi. Shu tufayli bog\u02bblar hosilga kiradi."),
    ("narrator-news", READER, "Yangiliklar", "yangiliklar", "jiddiy", "axborot dasturi",
     "Bugun poytaxtda yangi maktab ochildi. Unda ming nafar o\u02bbquvchi tahsil oladi."),
    ("narrator-tale", READER, "Ertak", "ertak", "hikoya", "bolalarga aytib beradi",
     "Bir bor ekan, bir yo\u02bbq ekan. Qalin o\u02bbrmonda kichkina quyoncha yashagan ekan."),
    ("narrator-article-serious", READER, "Jiddiy maqola", "jiddiy maqola", "jiddiy", "tahliliy matn",
     "Suv zaxiralari yil sayin kamayib bormoqda. Bu muammo har birimizga tegishli."),
    ("narrator-news-serious", READER, "Jiddiy yangilik", "jiddiy yangilik", "jiddiy", "muhim xabar",
     "Tog\u02bbli hududlarda qor ko\u02bbchishi xavfi e\u02bclon qilindi."),

    ("emotional-angry", FEELING, "Jahldor", "jahldor", "jahl", "jahli chiqqan",
     "Yetar endi! Shu ahvolda qancha kutish mumkin?"),
    ("emotional-upset", FEELING, "Xafa", "xafa", "gamgin", "ranjigan",
     "Men sizdan buni kutmagan edim. Juda xafa bo\u02bbldim."),
    ("emotional-irritated", FEELING, "Asabiy", "asabiy", "jahl", "sabri tugagan",
     "Buni sizga uch marta aytdim-ku. Endi qayta aytmayman."),
    ("emotional-worried", FEELING, "Xavotirli", "xavotirli", "qorqib", "tashvishda",
     "Hali ham kelmadi. Biror narsa bo\u02bblmadimikan?"),
    ("emotional-tired", FEELING, "Charchagan", "charchagan", "charchab", "holdan toygan",
     "Kun bo\u02bbyi ishladim. Endi bir oz dam olsam bo\u02bblarmikan."),
    ("emotional-sceptical", FEELING, "Ishonqiramay", "ishonqiramay", "kinoya", "shubha bilan",
     "Rostdanmi? Negadir bunga ishongim kelmayapti."),
    ("emotional-confused", FEELING, "Sarosimada", "sarosimada", "hayron", "gangib qolgan",
     "Shoshmang, men tushunmadim. Qaysi hujjat kerak edi?"),
    ("emotional-hurried", FEELING, "Shoshilgan", "shoshilgan", "tez", "vaqti yo\u02bbq",
     "Tezroq bo\u02bbling, avtobus hozir jo\u02bbnab ketadi!"),
    ("emotional-joking", FEELING, "Hazilkash", "hazilkash", "kulib", "kulib, hazil aralash",
     "Bunaqada osh emas, choy ham ichmay qolamiz, do\u02bbstim."),
    ("emotional-grateful", FEELING, "Minnatdor", "minnatdor", "mehribon", "rahmat aytib",
     "Katta rahmat sizga! Bu yaxshiligingizni hech qachon unutmayman."),
    ("emotional-curious", FEELING, "Qiziquvchan", "qiziquvchan", "/", "bilgisi kelib",
     "Voy, qiziq ekan. Keyin nima bo\u02bbldi?"),
    ("emotional-friendly", FEELING, "Do\u02bbstona", "do\u02bbstona", "mehribon", "tanish odamdek",
     "Qalaysiz, ishlar yaxshimi? Anchadan beri ko\u02bbrishmadik."),
    ("emotional-calm", FEELING, "Bosiq", "bosiq", "sokin", "his-hayajonsiz",
     "Mayli, bo\u02bblgani bo\u02bbldi. Ertaga yana urinib ko\u02bbramiz."),
    ("emotional-elderly", FEELING, "Keksalarcha", "keksalarcha", "sekin", "keksa odamdek gapiradi, ovozi o\u02bbsha",
     "Ha, bolam, bizning yoshligimizda bu yerlar hammasi bog\u02bb edi."),
]
_GAPS = {"operator-brisk": 0.35, "emotional-hurried": 0.3, "operator-persuasive": 0.45, "narrator-news": 0.5, "narrator-tale": 0.8,
         "narrator-book": 0.75, "assistant-calm": 0.8, "assistant-soothing": 0.9, "assistant_formal-calm": 0.75,
         "assistant_formal-soothing": 0.8, "operator-calm": 0.7, "operator-dictation": 0.9, "assistant-dictation": 0.9,
         "assistant_formal-dictation": 0.9, "emotional-tired": 0.8, "emotional-elderly": 0.8, "emotional-angry": 0.45}
MANNERS: dict[str, Manner] = {r[0]: Manner(*r, gap=_GAPS.get(r[0], 0.6)) for r in _ROWS}
# Yordamchi eng jonli guruh (ohangi 12 yarim ton oralig'ida yuradi), operator eng bir tekisi (8,6): o'lchov 2026-12-23, bir xil 3 matn
GROUPS = [HELPER, FEELING, READER, FORMAL, OPERATOR]

# Saytdagi umumiy ohang -> Gapiring uslubi. None: modelda yo'q, soxtasi yasalmaydi.
TONES: dict[str, str | None] = {
    "reklama": "assistant-cheerful", "xursand": "assistant-cheerful", "hayajon": "assistant-cheerful",
    "mehribon": "assistant-warm", "kulib": "emotional-joking", "hikoya": "narrator-tale", "jiddiy": "operator-serious",
    "sokin": "assistant-calm", "gamgin": "emotional-upset", "jahl": "emotional-angry", "qorqib": "emotional-worried",
    "kinoya": "emotional-sceptical", "charchab": "emotional-tired",
    "pichirlab": None, "baqirib": None, "hayron": None, "yiglab": None,
}
# Matn ichidagi tovushlar: modelda faqat kulgi, xo'rsinish, nafas (va pauza) bor
SOUNDS: dict[str, str | None] = {
    "kulgi": "[laugh]", "yengilkulgi": "[laugh]", "qiqirlash": "[laugh]", "xorsinib": "[sigh]", "nafas": "[breath]",
    "entikish": None, "hiqillash": None, "yotal": None, "tomoq": None, "esnash": None,
    "<laugh>": "[laugh]", "<laughter>": "[laugh]", "<chuckle>": "[laugh]", "<giggle>": "[laugh]", "<sigh>": "[sigh]",
    "<breath>": "[breath]", "<exhales>": "[breath]",
}
# Modelda bor deb yozilgan, lekin o'lchovda deyarli eshitilmagan tovushlar (xo'rsinish 32 urinishdan 2 tasida, nafas 48 tadan
# 11 tasida). Matnga yozilsa, modelga yuboriladi, lekin saytda taklif qilinmaydi va foydalanuvchiga aytiladi.
WEAK = ("xorsinib", "nafas")
HEARD = ("kulgi",)


# ====================================================================== tayyor sozlamalar (presetlar)
@dataclass(frozen=True)
class Preset:
    key: str
    label: str
    note: str
    here: dict | None        # Gapiring: {"style", "speed", "ambience", "voice"}; None - modelda bunday imkoniyat yo'q
    google: dict | None
    why: str = ""            # nega Gapiringda yo'q yoki nimasi effekt ekani


_NO_NATIVE = "Gapiring modelida bunday ohang yo\u02bbq, soxta effekt qo\u02bbyilmadi. Google ovozlarida bor."
PRESETS = [
    Preset("reklama", "Reklama", "jonli, baland kayfiyat", {"style": "assistant-cheerful"}, {"style": "reklama"}),
    # operator-cheerful emas: u har 6-8 gapdan bittasining boshiga ortiqcha tovush qo'shadi (sinovda 48 gapda 7 ta), bu uslubda 24 gapda 0
    Preset("quvnoq-reklama", "Quvnoq reklama", "bayram va aksiya uchun", {"style": "assistant_formal-cheerful"}, {"style": "xursand"}),
    Preset("youtube", "YouTube", "video uchun do\u02bbstona suhbat", {"style": "emotional-friendly"}, {"style": "xursand"}),
    Preset("podkast", "Podkast", "o\u02bbylab, tabiiy gapiradi", {"style": "assistant-neutral-hesitant"}, {"style": ""}),
    Preset("yangiliklar", "Yangiliklar", "diktor o\u02bbqishi", {"style": "narrator-news"}, {"style": "jiddiy"}),
    Preset("ertak", "Ertak", "bolalarga, shoshilmasdan", {"style": "narrator-tale"}, {"style": "hikoya"}),
    Preset("audiokitob", "Audio kitob", "uzoq tinglash uchun", {"style": "narrator-book"}, {"style": "hikoya"}),
    Preset("operator", "Telefon operatori", "aniq va xushmuomala", {"style": "operator-neutral"}, {"style": "mehribon"}),
    Preset("vazira", "VAZIRA eslatmasi", "bosiq, rasmiy eslatma", {"style": "assistant_formal-calm"}, {"style": "sokin"}),
    Preset("biznes", "Jiddiy biznes", "ishbilarmon ohang", {"style": "operator-serious"}, {"style": "jiddiy"}),
    Preset("multfilm", "Multfilm", "ingichka qahramon", {"style": "assistant-cheerful", "voice": "multfilm"},
           {"style": "xursand", "voice": "@multfilm"}, "Ovozga ton va tembr effekti beriladi, haqiqiy bola ovozi emas."),
    Preset("asmr", "ASMR", "sokin ovoz va mayin fon", {"style": "assistant-soothing", "ambience": "yomgir"},
           {"style": "pichirlab", "ambience": "yomgir"}, "Gapiring pichirlay olmaydi: sokin ohang va fon tovushi."),
    Preset("xursand", "Xursand", "quvonch bilan", {"style": "assistant-cheerful"}, {"style": "xursand"}),
    Preset("xafa", "Xafa", "ranjigan", {"style": "emotional-upset"}, {"style": "gamgin"}),
    Preset("jahldor", "Jahldor", "jahli chiqqan", {"style": "emotional-angry"}, {"style": "jahl"}),
    Preset("sokin", "Sokin", "tinchlantiradi", {"style": "assistant-calm"}, {"style": "sokin"}),
    Preset("empatik", "Empatik", "hamdardlik bilan", {"style": "operator-empathetic"}, {"style": "mehribon"}),
    Preset("shoshilgan", "Shoshilgan", "tez, hovliqib", {"style": "emotional-hurried"}, {"style": "tez"}),
    Preset("keksa", "Keksalarcha", "keksa odam ohangi, ovoz o\u02bbsha", {"style": "emotional-elderly"}, None,
           "Bu ohang: ovozning o\u02bbzi F1 yoki M1 bo\u02bblib qoladi."),
    Preset("hayron", "Hayron", "hayratlanib", None, {"style": "hayron"}, _NO_NATIVE),
    Preset("pichirlab", "Pichirlab", "juda past, sirli", None, {"style": "pichirlab"}, _NO_NATIVE),
    Preset("baland", "Baland ovozda", "qichqirib", None, {"style": "baqirib"}, _NO_NATIVE),
]


def preset_list(here: bool) -> list[dict]:
    """Bitta tizim uchun ro'yxat. Imkoniyati yo'g'i ham ko'rinadi, lekin o'chiq turadi va sababi yoziladi."""
    out = []
    for p in PRESETS:
        use = p.here if here else p.google
        if use is None and not here:
            continue
        out.append({"key": p.key, "label": p.label, "note": p.note, "available": use is not None, "why": p.why if here else "", **(use or {})})
    return out
