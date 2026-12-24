"""Talaffuz: matn yozilganidek emas, aytiladigandek o'qiladi.

Yozuv bitta, aytilishi ikki xil:
  "diktor"   - adabiy: so'zlar yozilganicha qoladi, yangilik o'qiydigan professional diktor kabi;
  "toshkent" - Toshkentdagi jonli suhbat: "men ham" - "manam", "do'stlar" - "do'stla", "kerak emas" - "keremas".

"toshkent" qoidalari taxmin emas. Toshkentdagi jonli suhbatlar yozuvida (240 parcha, ikki soat) har bir so'z
yozilganidek aytilganmi yoki qisqarib, harfma-harf sanab chiqilgan. Bu yerda faqat ko'pchilik hollarda qisqarib
aytiladiganlari bor (qavsda nechtadan nechtasi):
  men - man (49/50), meni - mani (29/29), menga - manga (13/13), sen - san (8/8), -lar - -la (119/138),
  -larni, -larga - -lani, -laga (40/62), X ham - Xyam, Xam (40/41), X emas - Xmas (17/21), kerak - kere (38/57),
  -ngiz - -iz (40/40), -sangiz - -sez, -sayiz (12/12), -ning - -ni (25/25), -yapti - -votti (15/15),
  -ayotgan - -votgan (9/12), -aydi - -iydi (11/11), -maydi - -miydi (22/23), olib kel - opkel (15/15),
  bo'lib - bo'p (8/11), katta - kotta (10/10), bo'lar edi - bo'lardi (3/4).
Yozilganicha aytiladiganlari ham o'sha yerda ko'ringan va tegilmaydi: bir, hamma, chunki, juda, agar, bo'ladi, deb,
boshqa, masalan, sizga, sizni, -ib, -adigan.

So'z faqat o'zagi tanish bo'lsa o'zgaradi. Notanish so'z yozilganicha qoladi: adabiy o'qilgan so'z har doim to'g'ri, noto'g'ri
qisqartirilgani ("tomoqda" - "tovotti", "qamoqda" - "qavotti") esa boshqa so'zga aylanadi. Son, pul, sana, telefon va
foydalanuvchi lug'atidagi so'zga hech qachon tegilmaydi.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

DIKTOR, TOSHKENT = "diktor", "toshkent"
TURLAR = (DIKTOR, TOSHKENT)

_HARF = r"[^\W\d_]"
_APS = "\u02bb\u02bc\u2018\u2019`\u00b4'"
_SOZ = re.compile(rf"{_HARF}(?:{_HARF}|[{_APS}](?={_HARF})|(?<=[oOgG])[{_APS}])*")
_AP = str.maketrans({c: "'" for c in _APS})
_ENG_UZUN = 40      # bundan uzuni so'z emas: "ishlashlashlash..." o'zagini qidirish tuganmaydi
_JUFT = 15          # "ham ..., ham ..." juftini shuncha so'z ichidan qidiramiz

# Sonlar va o'lchovlar: narx va sana boshqacha eshitilib qolmasin
_SON = frozenset("""nol bir ikki uch to'rt besh olti yetti sakkiz to'qqiz o'n yigirma o'ttiz qirq ellik oltmish yetmish
sakson to'qson yuz ming million milliard trillion yarim butun foiz so'm so'mlik tiyin dollar yevro rubl tenge funt
birinchi ikkinchi uchinchi to'rtinchi beshinchi oltinchi yettinchi sakkizinchi to'qqizinchi o'ninchi yigirmanchi
o'ttizinchi qirqinchi ellikinchi yuzinchi minginchi plyus minus nuqta soat""".split())
_BOGLOVCHI = frozenset("va lekin ammo biroq yoki agar chunki ham esa hamda".split())

_OLMOSH = {"men": "man", "meni": "mani", "mening": "mani", "menga": "manga", "menda": "manda", "mendan": "mandan",
           "menimcha": "manimcha", "menmi": "manmi", "menman": "manman", "meniki": "maniki",
           "sen": "san", "seni": "sani", "sening": "sani", "senga": "sanga", "senda": "sanda", "sendan": "sandan",
           "senmi": "sanmi", "seningcha": "saningcha", "seniki": "saniki", "senlar": "sanla", "senlarga": "sanlaga",
           "senlarni": "sanlani", "senlarning": "sanlani", "senlarda": "sanlada", "senlardan": "sanladan",
           "uning": "uni", "ularning": "ulani",
           "kerak": "kere", "kerakmi": "keremi", "kerakku": "kereku", "bo'lib": "bo'p"}
_BUNDAY = {"bund": "bunaqa", "shund": "shunaqa", "qand": "qanaqa", "und": "unaqa", "o'shand": "o'shanaqa"}

# "qanday qilib", "qanday ishlaydi" ham ko'pincha "qanaqa" (132/187), lekin "qanday desam" (18/22), "qanday tanishgansiz" (14/14) shunday qoladi
_QANDAY_FEL = re.compile(r"desa|aytsa|tanish")

# --------------------------------------------------------------- fe'l o'zaklari
# Undosh bilan tugaydigani: "kel-ayotgan" - "kelvotgan", "bor-ingiz" - buyruq. Yasamalari ("yozil-", "keltir-") _undosh() da
_UNDOSH = frozenset("""
achin adash ag'dar ajral alish almash art axtar ayt bajar baqir bekin bekit ber bich bil bit bo'l boq bor bos boshqar
bot buk bur buyur buz chak chalg'it chalish chaq chaqir chek chert chiq chiqaz chiz cho'k cho'm chop cho'z dey eg ek
ergash esh eshit eskir et ez gapir ich intil ishlat ishon jo'nat kamsit kech kechik kechir kel keltir ker kes ket kez
kir kiy ko'ch ko'kar ko'm ko'nik ko'r ko'rsat ko'tar kul kurash kut kuy kuzat maqtan min obor och o'ch o'gir og'rit
o'l ol o'p oq o'q oqar o'r o'rgan o'rgat ort o's os osh oshir o't ot o'tir oz o'zgar pasaytir pish qayg'ur qayt qaz
qichqir qidir qil qir qirq qis qisqar qizar qiziq qoch qol qo'n qop qo'p qo'por qo'rq qo'sh qot qovur qo'y qo'zg'al
qur qurit qus qutqar qutul qutur sanch semir sep sev sez shosh shoshil silk sin sing siq soch sog'in so'k sol so'n
so'r sot sovur sug'ar sug'or sug'ur supur suq sur suyan suz talpin tarqal tayan teg tekshir tep ter tesh tik til tin
tindir tiq tiy to'k to'l top topin topshir to'q tort tortin to's to'y tug' tug'il tur turt tush tushun tushuntir tut
tuy tuz tuzal uch uchrat ulgur unut ur urin urish urush uyal uyg'on uyg'ot uz uzat yalin yarat yashir yashirin yech
yedir yengil yet yey yig' yiqil yirt yog' yon yo'nal yondash yop yopish yoq yo'qol yo'qot yor yorit yoshar yot yoy yoz
yubor yugur yuksal yuksalt yul yum yuq yur yut yutqaz yuv zerik zo'riq""".split())
_YASOVCHI = ("il", "in", "ish", "tir", "dir", "ir", "ar", "it", "iz", "giz", "qiz", "g'iz", "kaz", "qaz")
# "a" bilan tugaydigani: "ishla-yotgan" - "ishlavotgan", "qara-ydi" - "qariydi". Undoshdan keyingi "-la" doim shunday
_UNLI = re.compile(r"""(?:
    (?:.*(?:[^aeiou']|g')|to'|si|ti|u|e|ya|qu|no|o'pka|duma|yuma|sahifa|masxara|mayda|toza|qora|sara|arra|chegara|loyiha|
    xulosa|nusxa|reja|darra|ora|ara|uqa|bola|erka|ishqa|burda|panja|siypa|modda|taxta|ifoda|panala|xona|yara|to'da|parda|
    bo'ta|ingichka|baho|davo|imzo|jilo|jazo|xotira|udda|to'g'ri|yangi|yaxshi|belgi|qamchi|tarbiya|himoya|taqa|qurolla|
    cho'tka|tepki|teski|urg'u|orqa|bolg'a|dazmo)la|
    .{2,}sira|(?:yal|qal|mil|jil|mo'l|shal|ti|ken)tira|(?:g'il|shil|jil|dov|val|diy|shov|san|chul)dira|
    (?:hil|pir|lip|par|chir)pira|(?:zir|shir|sir|tir|yar)qira|
    ajra|alda|aqa|asra|ata|avra|aya|ayla|ayna|beja|beza|bo'sha|bo'ya|bu[lr]g'a|chanqa|charcha|chayna|chayqa|chida|chirma|
    chulg'a|esna|hayda|iska|ishqa|ista|jo'na|kavsha|kemira|kura|loyqa|maqta|mo'ra|o'lcha|o'qta|o'ra|o'rna|o'xsha|o'yna|oqsa|
    otna|qada|qama|qarg'a|qara|qatna|qayna|qayra|qiyna|qista|qo'msa|qo'zg'a|quvna|quvra|sakra|sana|sayra|serpa|shuva|silta|
    sina|so'ra|sudra|suya|suyka|surka|ta[mr]a|tarqa|tebra|teja|terga|ting?sha|tira|tirna|titra|to'n[kn]a|to'sha|to'xta|tuga|
    tuna|uchra|usha|yama|yangra|yasa|yasha|yashna|yayra|yumsha)""", re.X)
_I_OZAK = frozenset("achi chiri eri o'qi og'ri qazi ranji silji sovi tani tashi to'qi to'zi".split())
# shu o'zaklar ot ham bo'ladi, "-ingiz" bilan esa ko'pincha ot: "yozingiz", "yuzingiz", "tushingiz"
_FEL_OT = frozenset("""
bot botin bur chek ek ekin esh ich kech kelin kul kuy o'ch oq o'q ort osh ot o'yn qir qis qop qur sin singil soch sol
ter tik til tin to'q to'y tush tut uch uz yig'in yon yor yoz yuq""".split())

# ------------------------------------------------------------------- otlar
# -lar ko'plik emas: "dollar", "Salar", "molekular"; "yig'lar", "tozalar" - fe'l. Ham ot, ham fe'l bo'ladigani ("ishlar", "so'zlar",
# "kuylar") bu yerda yo'q: yakka kelsa ko'pincha ot, "ishlar edi" esa baribir "ishlardi"
_LAR_EMAS = re.compile(r"""
    angu|ay|cellu|cha|charaq|emak|chor|col|dol|ekzemp|es|formu|granu|insu|kapil|kol|kut|miyov|modu|moleku|musku|oku|perpendiku|pil|po|
    polya|popu|por|poy|qut|regu|sa|saq|seku|sellu|si|simi|singu|siy|ska|skaly|so|so'|tabu|tan|tash|temp|termu|ti|ting|toza|tu|tuyu|
    scho|u'n|ush|ux|ve|vovul|xoh|ya|yig'|yo'|yu|(?:bi|tri)po|[ck]aterpil|(?:mono|bi)?noku|.*stel|[st]?sirku|.*vasku""", re.X)
_NG_EMAS = re.compile(r"(?:.*(?:dengiz|chingiz|tengiz)|changiz|(?:mehr|far|zarr|nur|xur|mohr|gulr)angiz)")
# "-ma" bilan tugaydigan otlar; boshqasi buyruq: "olmangiz", "isitmangiz"
_MA_OT = re.compile(r"""(?:.*no|am|ham|ni|fir|.*for|nor|sum|sxe|te|progra?m|rekla|kelish|tarji|qo'llan|uyush|siste|dra|pija|gam|
    do'l|xur|kli|para|buyurt|quril|chegir|sozla|yo'llan|ishlan|birlash|dimla|bo'lin|qatla)ma""", re.X)
# "-ing" - "sizning"niki emas, "-in" bilan tugaydigan otning o'ziniki: "logining", "o'yining" (lekin "kitobining" - "kitobini")
_IN_OT = re.compile(r"""(?:
    adm|adrenal|album|am|apels|arsl|aspir|benz|bikk?|bitko|bo'g'|bo'y|ch|chem?p|delf|dizel|dolf|domen|dor?ch|ek|erk|folb|
    gemoglob|glitser|gruz|insul|jas|jasm|kabin|kamp|karant|kaz|kel|keros|kesk|kof[ei]|kokt|kombin|kostyum|loch|log|lot|
    magaz|mandar|margar|mart|mel?atonm?|mo'm|muov|mus?lim|nas|nikot|nor|olt|om|o'r|oset|o't|o'y|oyd|ozg'|paraf|penits?ill|
    pingv|plastil|plent|po'st|prote|put|qal|qiy|qor|qo'rg'osh|qo'sh|qo'ziqor|salq|sat|sek|serdol|shir|shovq|sok|sovr|stad|
    talq|task|taxm|tay|tek|term|to'g'|to'lq|tomoshab|toshq|to'y|trampl|trening|trod?|vitam|xo'jay|xot|yaq|yashir|yel|yig'|
    yog'|yong'|yorq|yos|zam|.*dd|.*gar|.*k[au]b|.*tir)in""", re.X)
_NING_EMAS = frozenset("""
avtotuning basseyning beginning bo'yning browning burning cleaning dining dizayning earning egning evening gardening
corning gimning husning isining jiyaning klining kombayning larning learning lightning listening manning matning meaning mining morning
opening o'rning planning qorning qo'shning qo'yning running screening skrining spinning training trening treyning tuning turning
tyuning vazning warning zehning""".split())
# unli bilan tugaydigan otlar: "foydalaning", "o'rganing" kabi buyruqlar bilan adashmaslik uchun ro'yxat
_NING_OT = frozenset("""
aka amma bino bobo bog'cha bola boshqa bu buva buvi dada dala dastur direktor doktor dorixona do'xtir dunyo firma
formula g'oya guruh hafta hamma havola hikoya idora karta katta kishi ko'cha korxona kutubxona loyiha mahalla
maktabgacha ma'lumotnoma maqola masala mashina mavzu momo musiqa muzika narsa nima oila ona opa orzu o'sha oshxona ota
oyi oyna programma qarg'a qarindosh qo'shni reklama sahifa sana shu soha tajriba tog'a u uka vazifa voqea xola xona
yara""".split())
_IN_EMAS = frozenset("""
art b bukil chek chidam cho'm d ek h iltimos j ker keyi kiy ko'r m og'r olt o't ovut qiy quy sev sig' sil silk sur t taq
tir tiy top tort ur xot yaq yashir yech yop yupan yut yuv z""".split())
# "-la" bilan tugaydigan otlar: "mahallangiz" - "mahallayiz"; "tinglangiz" esa buyruq
_LA_OT = re.compile(r"(?:mahal|kal|vil|g'al|til|mol|jum|ham|shu'|pil)la")
# "-moq" bilan tugaydigan otlar: "tomoqda", "barmoqda" - "yozmoqda" emas
_MOQ_OT = re.compile(r"""(?:besh|bosh|jimjiloq|shirin|oq|qora)?
    (?:bar|tar|to|qa|qar|(?:muz)?qay|chaq|il|so'q|ir|to'q|ah|quy|ya|may|tu|qu|sirt|chim|tuy|cho'q)""", re.X)
# "kamay-di", "jilmay-di" - inkor emas
_AY_EMAS = frozenset("amma bujma displa g'ilma g'ujma hamma jilma kama nima pla qula tinma xayma".split())

# ------------------------------------------------------------- qo'shilib ketadigan so'zlar
_OLIB = {"kel": "opkel", "ket": "opket", "bor": "obor", "chiqaz": "opchiqaz", "chiq": "opchiq", "qo'y": "opqo'y",
         "qol": "opqol", "kir": "opkir", "tush": "optush"}
# fe'lning o'zidan keyin keladigan qo'shimchalar: "olib keldi" qo'shiladi, "olib kelajak", "olib ketchup", "olib tushlik", "sotib olti" - yo'q
_TUSLANGAN = re.compile(r"""(?:di(?:m|ng|k|ngiz|lar|nglar)?|sa(?:m|ng|k|ngiz|lar|nglar)?|ib.*|ing(?:iz|lar|izlar)?|uv(?:di|chi).*|
    (?:gan|kan|qan|ma|moq|yap|yop|sin|a?ver|ol|gin|ish|ayot|yot|adigan|ar(?:di|mi|kan|ib|gan|ish|ing|sa|ma|moq|yap|ay|a[dmsy])).*|
    a(?:di|man|san|miz|siz|dilar|sizlar|sanlar|r|rmiz|rsiz|rman|rsan|rlar|y|ylik|yin|yap.*|qol.*)?|t(?:ir|t).*|
    [gkq]i(?:m|ng|si|miz|ngiz|lari))?(?:mi|mikin|mikan|ku|chi|yam|da)?""", re.X)
_MAJHUL = re.compile(r"^(a[rz])?i[ln](?:in)?(?=di|gan|ad|ar|sa|ib|ish|ma|mo|yap|ayot)")               # "olib kel-in-gan", "olib chiq-ar-il-di"
# "dam olib keldi" - dam olgan va kelgan, "nafas olib chiqardi" ham "olib chiq-" emas
_OLIB_OLDIN = frozenset("dam nafas uf qasos o'ch".split())
# "olib qolganini sanang", "olib borildi" (o'tkazildi), "sotib olmaxon" - boshqa ma'no
_OLIB_EMAS = re.compile(r"kelish(?:uv|ik|il)|chiqindi|boril|qolgani(?:ni|ga)?$|tushir|tushun|olma(?:xon|zor|liq|lar)")
# "olib bor kuchi bilan", "olib kir mashinaga", "olib qo'y sotib", "olib tush paytida", "olib chiqish eshigi": ikkinchi so'z ot
_OLIB_OT = {"bor": "kuch|gap|bisot|imkon", "kir": "yuv|mosh|mash|poroshok|sovun|kiyim", "qo'y": "sot|so'y|boq",
            "tush": "payt|vaqt|mahal|ko'r", "chiqish": "eshi|yo'l|joy|qism|tomon", "kirish": "eshi|yo'l|joy|qism|tomon"}
# "bo'lib" faqat "bo'lmoq"dan "bo'p" bo'ladi. "12 oyga bo'lib to'lang", "teng bo'lib" (qismlarga), "gapini bo'lib" hech qachon qisqarmaydi
_BOLIB_KEYIN = re.compile(r"to'l[ao]|sot|beril|bo'lib$|ye(?!t)|tarqat|tashla|o'qit|o'rgan")
_BOLIB_OLDIN = re.compile(r"(?!ega$|birga$|.*aqaga$).*(?:ga|kka|qqa)|teng|"
                          r"(?!(?:u|bu|shu|o'zi|qo'sh|jin|ay|xoti|keli|dushma|kapita|.*[^e]o)ni$).{2,}ni")      # "nonni", lekin "chempioni"
_SEN_NOM = frozenset("pol jermen loran lui etyen tropez deni moris daryosi".split())              # "Sen Pol" - klub, "san Pol" emas
_KATTA = re.compile(r"katta(?:|lar.*|roq.*|si.*|m|miz.*|ng|ngiz.*|ga|ni|da|dan|ning|dagi|kon.*|gina.*|cha.*|lik.*|lig.*|lash.*|mi|ku|dir)")
_YUKLAMA = frozenset("ku chi da a ya yu u mi ham am yam oq yoq ov e de".split())


def _qayta(w: str) -> str:
    """Solishtirish uchun oddiy ' - matnda oʻ, gʻ va tutuq belgisi."""
    return re.sub(r"(?<=[og])'", "\u02bb", w).replace("'", "\u02bc")


def _kabi(asl: str, yangi: str) -> str:
    """Bosh harflar asl so'zdagidek."""
    yangi = _qayta(yangi)
    if len(asl) > 1 and asl.isupper():
        return yangi.upper()
    return yangi[:1].upper() + yangi[1:] if asl[:1].isupper() else yangi


def _undosh(w: str) -> bool:
    """Undosh bilan tugagan fe'l o'zagimi: "kel", "yozil", "keltir", "ishlat", "gaplash"."""
    if w in _UNDOSH:
        return True
    if any(w.endswith(q) and len(w) - len(q) > 1 and _undosh(w[:-len(q)]) for q in _YASOVCHI):
        return True
    if w.endswith("ay") and len(w) > 4 or re.fullmatch(r".{2,}la(?:n|sh|t|ntir|shtir|nish|shish|til|nil|shtiril|ntiril)", w):
        return True                                                                          # "ko'pay", "foydalan", "tasdiqlash"
    return not w.endswith("lal") and any(w.endswith(q) and _unli(w[:-len(q)]) for q in ("l", "n", "t", "sh", "tir", "til", "nil", "shtir"))


def _unli(w: str) -> bool:
    """Unli bilan tugagan fe'l o'zagimi: "ishla", "qara", "de", "o'qi"."""
    return w in _I_OZAK or w in ("de", "ye") or _UNLI.fullmatch(w) is not None


def _ozak(w: str) -> str | None:
    """"-yotgan", "-yapti" oldidagi qismning aytiladigan o'zagi: "ishla" - "ishla", "kela" - "kel". Notanish bo'lsa None."""
    if _unli(w) or w[-1:] in ("i", "u"):
        return w
    return w[:-1] if w.endswith("a") and _undosh(w[:-1]) else None


def _lar(w: str) -> str | None:
    m = re.fullmatch(r"([a-z']+?)lar(ni|ga|da|dan|ning|mi|chi|)", w)
    if not m:
        return None
    asos, qosh = m[1], m[2]
    if _LAR_EMAS.fullmatch(asos) or asos.endswith("moqda") or asos not in _NING_OT and _undosh(asos + "l"):
        return None                                                                          # "bo'l-ar", "yozil-ar", "tarqal-ar"
    if len(asos) < 2 and asos != "u":
        return None
    return asos + "la" + ("ni" if qosh == "ning" else qosh)


def _ngiz(w: str) -> str | None:
    m = re.fullmatch(r"([a-z']+?)([aiu])ngiz(ni|ga|da|dan|ning|mi|chi|ku|cha|dek|day|lar|)", w)
    if not m or _NG_EMAS.match(w):
        return None
    asos, unli, qosh = m[1], m[2], {"ning": "ni", "lar": "la"}.get(m[3], m[3])
    if len(asos) < 2 or not qosh and _buyruq(asos, unli):
        return None
    if unli == "i":
        return asos + "iz" + qosh
    if unli == "u":
        return asos + "uyiz" + qosh
    # "borsangiz" - "borsez", lekin "narsangiz" - "narsayiz"
    shart = asos.endswith("s") and (_undosh(asos[:-1]) or _unli(asos[:-1]) or re.search(r"(?:ma|ver|vor|[^aeiou']ol)s$", asos))
    return asos + ("ez" if shart else "ayiz") + qosh


def _buyruq(asos: str, unli: str) -> bool:
    """"keling-iz", "yashang-iz", "olmang-iz" - hurmat bilan buyurish: "sizning..." degan "-ngiz"dek qisqarmaydi."""
    if unli == "i":
        if asos + "i" in _I_OZAK or asos in ("gaplash", "shosh", "ishlat", "boshlat"):
            return True
        return asos not in _FEL_OT and _undosh(asos) and not asos.endswith(("sh", "lat"))     # "kelishingiz kerak" - harakat nomi, "holatingiz" - ot
    fel = asos + "a"
    if unli != "a" or fel in _NING_OT or _LA_OT.fullmatch(fel):
        return False
    return not _MA_OT.fullmatch(fel) if asos.endswith("m") else _unli(fel)


def _ning(w: str) -> str | None:
    if not w.endswith("ning") or w in _NING_EMAS or len(w) < 6 or _IN_OT.fullmatch(w[:-3]):
        return None
    asos = w[:-4]
    if asos[-1] not in "aeiou'" or asos.endswith("g'"):
        return asos + "ni"
    if asos in _NING_OT or asos.endswith(("iya", "si")):
        return asos + "ni"
    if asos.endswith("i") and len(asos) > 3 and asos[:-1] not in _IN_EMAS and not asos.endswith("li"):
        return asos + "ni"
    return None


def _yapti(w: str) -> str | None:
    m = re.fullmatch(r"([a-z']+?)(yap|moqda)(ti|man|siz|san|miz|tilar|lar|sizlar|)(mi|ku|)", w)
    if not m:
        return None
    asos, fel, shaxs, qosh = m.groups()
    if (fel == "yap") != (shaxs not in ("", "lar")) and not (fel == "moqda" and shaxs in ("man", "siz", "san", "miz", "sizlar")):
        return None
    if fel == "moqda" and _MOQ_OT.fullmatch(asos):
        return None
    if asos.endswith("ma") and len(asos) > 3 and not _unli(asos):      # "ishlamayapti": inkor shu holicha aytiladi
        return asos + "yap" + {"": "ti", "lar": "tila", "tilar": "tila", "sizlar": "sizla"}.get(shaxs, shaxs) + qosh
    if asos.endswith("a"):
        asos = _ozak(asos) or asos                                     # "kelayapti" deb ham yozishadi: "kelvotti"
    yangi = {"ti": "tti", "": "tti", "man": "mman", "siz": "siz", "san": "ssan", "miz": "miz", "tilar": "tila",
             "lar": "tila", "sizlar": "sizla"}[shaxs]
    return asos + "vo" + yangi + qosh


def _ayotgan(w: str) -> str | None:
    m = re.fullmatch(r"([a-z']+?)yotgan([a-z]*)", w)
    asos = m and _ozak(m[1])
    return asos + "vot" + (_ngiz("gan" + m[2]) or "gan" + _qoldiq(m[2])) if asos else None


def _qoldiq(q: str) -> str:
    """Sifatdoshdan keyingi qo'shimcha: "-larni" - "-lani", "-ning" - "-ni"."""
    m = re.fullmatch(r"(|ing|dir?)lar(ni|ga|da|dan|ning|)", q)
    return m[1] + "la" + ("ni" if m[2] == "ning" else m[2]) if m else "ni" if q == "ning" else q


def _aydi(w: str) -> str | None:
    m = re.fullmatch(r"([a-z']{2,}a)y(di|man|miz|siz|san|dilar|sizlar)(mi|ku|)", w)
    if not m or not (_unli(m[1]) or m[1].endswith("ma") and len(m[1]) > 3) or m[1] in _AY_EMAS:
        return None
    return m[1][:-1] + "iy" + m[2].replace("lar", "la") + m[3]


def _bitta(w: str) -> str | None:
    """Bitta so'zning aytilishi. None - yozilganidek."""
    if w in _SON:
        return None
    if w in _OLMOSH:
        return _OLMOSH[w]
    m = re.fullmatch(r"(bund|shund|qand|und|o'shand)ay(mi|lar|larni|larga|)", w)
    if m:
        return _BUNDAY[m[1]] + m[2].replace("lar", "la")
    yangi = _yapti(w) or _ayotgan(w) or _lar(w) or _ngiz(w) or _aydi(w) or _ning(w)
    return "kotta" + (yangi or w)[5:] if _KATTA.fullmatch(w) else yangi


def _qosh(a: str, b: str, a2: str) -> str | None:
    """Ikki so'z qo'shilib aytiladimi. a, b - yozilgani, a2 - birinchi so'zning aytilishi."""
    if a in _SON or a in _BOGLOVCHI:
        return None
    if b == "ham":
        return a2 + ("yam" if a2[-1] in "aeiou" or a2.endswith("'") and a2[-2:] == "o'" else "am") if a not in ("kerak", "kere") else None
    toliq = a2 + "r" if a.endswith("lar") and a2.endswith("la") else a2       # unli oldida to'liq: "odamlarmas", "ishlardi"
    m = re.fullmatch(r"emas(mi|ku|man|siz|san|miz|)", b)
    if m:                                                                                    # "bu tush emas" - "tushmas" (yiqilmas) emas
        return ("kere" if a == "kerak" else toliq) + "mas" + m[1] if a not in _FEL_OT and a not in ("och", "yot") else None
    m = re.fullmatch(r"ed(i|im|ik|ing|ingiz|ilar|imi)", b)
    if m:
        oxir = "d" + {"ingiz": "iz", "ilar": "ila"}.get(m[1], m[1])
        if a.endswith("lar"):
            return toliq + oxir
        if a.endswith("moqda"):                                                              # "kelmoqda edi" - "kelvotgandi"
            return a2.removesuffix("tti") + "tgan" + oxir if a2.endswith("votti") else None
        if re.search(r"(?:gan|kan|qan|moqchi)$", a) or re.search(r"[^aeiou']?mas$", a) or a.endswith("ar") and _lar(a) is None:
            return a2 + oxir
        return a2 + "y" + oxir if a.endswith("sa") and len(a) > 3 else None
    if a == "olib" and not _OLIB_EMAS.match(b):
        for ozak, yangi in _OLIB.items():
            if b.startswith(ozak) and _TUSLANGAN.fullmatch(_MAJHUL.sub(r"\1", b[len(ozak):], count=1)):
                return yangi + (_bitta(b) or b)[len(ozak):]
        return None
    if a == "sotib" and b.startswith("ol") and not _OLIB_EMAS.match(b) and _TUSLANGAN.fullmatch(_MAJHUL.sub(r"\1", b[2:], count=1)):
        return "sotv" + (_bitta(b) or b)
    if b.startswith("yubor") and a.endswith("b") and a not in ("atab", "adashib", "qaytib"):    # "sizga atab yubordim", "pulni adashib yuboribman"
        yangi = "vor" + (_bitta(b) or b)[5:]
        if _unli(a[:-1]):                                                                    # "tashlab yubordi", "o'qib yuboring"
            return a[:-1] + yangi
        if a.endswith("ib") and _undosh(a[:-2]):                                             # "yozib", lekin "Habib yubordi" emas
            return a[:-2] + yangi
    return None


def _bolaklar(text: str, ozgarmas: frozenset[str]) -> list[tuple[int, int, str]]:
    """Boshqacha aytiladigan joylar: (boshi, oxiri, aytilishi)."""
    sozlar = [(m.start(), m.end(), m[0], m[0].lower().translate(_AP)) for m in _SOZ.finditer(text)]
    out: list[tuple[int, int, str]] = []
    i, n = 0, len(sozlar)
    baqiriq = not any(c.islower() for c in text)                  # hammasi bosh harfda: "MEN HAM" - qisqartma emas

    def tegilmaydi(k: int) -> bool:
        asl, w = sozlar[k][2], sozlar[k][3]
        return w in ozgarmas or len(w) > _ENG_UZUN or not re.fullmatch(r"[a-z']+", w) or not (asl.isupper() or asl[1:].islower() or len(asl) == 1)

    def yonma_yon(k: int) -> bool:
        return 0 <= k < n - 1 and text[sozlar[k][1]:sozlar[k + 1][0]].isspace()

    def tire(k: int) -> bool:
        """Boshqa so'zga chiziqcha bilan ulangan: "Sen-Jermen", "ishlar-ishlamas". "men-ku", "sen-chi" - yuklama."""
        return (k + 1 < n and text[sozlar[k][1]:sozlar[k + 1][0]] == "-" and sozlar[k + 1][3] not in _YUKLAMA
                or k > 0 and text[sozlar[k - 1][1]:sozlar[k][0]] == "-")

    def ism(k: int) -> bool:
        """Gap o'rtasida bosh harf: "Nivea Men", "Pulni Habib yubordi"."""
        asl, oldin = sozlar[k][2], text[max(0, sozlar[k][0] - 20):sozlar[k][0]].rstrip(" \t\"'\u00ab\u201c\u201e(-\u2013\u2014")
        return asl[:1].isupper() and not (asl.isupper() and len(asl) > 1) and oldin[-1:] not in ("", ".", "!", "?", "\u2026", ":", "\n")

    def qisqartma(k: int) -> bool:
        """"AQSH ham", "9-B emas": harflab o'qiladi, keyingi so'z qo'shilmaydi. "U ham" - olmosh."""
        return sozlar[k][2].isupper() and sozlar[k][3] != "u" and sozlar[k][3] not in _OLMOSH and not baqiriq

    def boshqa_soz(k: int) -> bool:
        """Yozilishi qoidadagi so'zdek, ma'nosi boshqa: "Sen-Jermen", "For Men", "ikkiga bo'lib", "bolalar ekan"."""
        w, oldin = sozlar[k][3], sozlar[k - 1][3] if yonma_yon(k - 1) else ""
        keyin = sozlar[k + 1][3] if yonma_yon(k) else ""
        if w == "bo'lib" and (_BOLIB_OLDIN.fullmatch(oldin) or _BOLIB_KEYIN.match(keyin)
                              or keyin.startswith("ber") and (not oldin or oldin in _SON)):
            return True
        if w.endswith("lar") and (keyin.startswith(("ekan", "emish")) or tire(k) and sozlar[min(k + 1, n - 1)][3].endswith("mas")):
            return True
        if w in ("men", "sen"):
            return (tire(k) or oldin == "for" or w == "sen" and keyin in _SEN_NOM
                    or ism(k) and yonma_yon(k - 1) and sozlar[k - 1][2][:1].isupper())
        # "Katta Qo'rg'on", "Katta-Darxon" - joy nomi
        return w == "katta" and sozlar[k][2][0].isupper() and k + 1 < n and sozlar[k + 1][2][:1].isupper() and not sozlar[k + 1][2].isupper() \
            and re.fullmatch(r"[\s-]+", text[sozlar[k][1]:sozlar[k + 1][0]]) is not None

    while i < n:
        bosh, oxir, asl, w = sozlar[i]
        if tegilmaydi(i):
            i += 1
            continue
        yangi = None if boshqa_soz(i) else _bitta(w)
        if yangi and w.endswith("moqda") and yonma_yon(i) and sozlar[i + 1][3].startswith(("ekan", "emish")):
            yangi = yangi.removesuffix("tti") + "tgan"                                       # "kelmoqda ekan" - "kelvotgan ekan"
        if yonma_yon(i) and not tegilmaydi(i + 1) and not tire(i + 1) and not qisqartma(i):
            b, oldin = sozlar[i + 1][3], sozlar[i - 1][3] if yonma_yon(i - 1) else ""
            if w == "qanday" and _QANDAY_FEL.match(b):
                i += 1
                continue
            alohida = (b == "ham" and _ham_ham(text, sozlar, i + 1)
                       or w in ("olib", "sotib") and (ism(i + 1) or oldin in _OLIB_OLDIN
                                                    or b in _OLIB_OT and yonma_yon(i + 1) and re.match(_OLIB_OT[b], sozlar[i + 2][3]))
                       or b.startswith(("yubor", "ed")) and ism(i))                 # "Habib yubordi", "ismi Olmas edi"
            juft = None if alohida else _qosh(w, b, yangi or w)
            if juft:
                # "boshlagan edim ham" bo'lmaydi, lekin "olib kelgan edim" bor: uchinchi so'z ham qo'shilishi mumkin
                j = i + 1
                if yonma_yon(j) and not tegilmaydi(j + 1) and re.match(r"emas" if b == "ham" else r"(?:ed|emas|ham$)", sozlar[j + 1][3]):
                    uch = _qosh("" if b == "ham" else b, sozlar[j + 1][3], juft)              # "arzon ham emas" - "arzonammas"
                    if uch:
                        juft, j = uch, j + 1
                out.append((bosh, sozlar[j][1], _kabi(asl, juft)))
                i = j + 1
                continue
        if yangi and yangi != w:
            out.append((bosh, oxir, _kabi(asl, yangi)))
        i += 1
    return out


def _ham_ham(text: str, sozlar: list, k: int) -> bool:
    """"ham arzon, ham sifatli", "telefon ham arzon, ham sifatli": juft "ham" qo'shilmaydi. "Onam ham, otam ham" - "onamam, otamam"."""
    j = k - 1
    while j >= max(0, k - _JUFT) and text[sozlar[j][1]:sozlar[j + 1][0]].isspace():
        if sozlar[j][3] == "ham" and (j == 0 or not text[sozlar[j - 1][1]:sozlar[j][0]].isspace()):      # "onam ham otam ham" emas
            return True
        j -= 1
    for j in range(k + 1, min(k + _JUFT, len(sozlar))):
        orasi = text[sozlar[j - 1][1]:sozlar[j][0]]
        if re.search(r"[.!?\u2026:;\n]", orasi):
            break
        if sozlar[j][3] == "ham" and "," in orasi:
            return True
    return False


def aytilishi(text: str, tur: str | None, ozgarmas: Iterable[str] = ()) -> str:
    """Tayyorlangan matnning aytilishi. tur - "toshkent"; boshqasida matn o'zgarmaydi. ozgarmas - tegilmaydigan so'zlar."""
    if tur != TOSHKENT or not text:
        return text
    out, oxir = [], 0
    for a, b, yangi in _bolaklar(text, sozlari(ozgarmas)):
        out += [text[oxir:a], yangi]
        oxir = b
    return "".join(out) + text[oxir:]


def farqlar(text: str, tur: str | None, ozgarmas: Iterable[str] = ()) -> list[dict]:
    """Ko'rsatish uchun: [{"from": "men ham", "to": "manam"}, ...]."""
    if tur != TOSHKENT or not text:
        return []
    return [{"from": re.sub(r"\s+", " ", text[a:b]), "to": yangi} for a, b, yangi in _bolaklar(text, sozlari(ozgarmas))]


def sozlari(matnlar: Iterable[str]) -> frozenset[str]:
    """Matnlardagi hamma so'z, solishtirish uchun."""
    return frozenset(m[0].lower().translate(_AP) for t in matnlar for m in _SOZ.finditer(t or ""))
