"""Dialogdagi ismdan ovoz tanlash: Malika - ayol, Ali - erkak, Bobo - keksa ovoz."""
from __future__ import annotations

import re

from .emotions import fold
from .normalize import cyr_to_lat

ROLES = {"bobo": "@bobo", "bobojon": "@bobo", "buva": "@bobo", "chol": "@bobo", "qariya": "@bobo", "otaxon": "@otaxon",
         "buvi": "@buvi", "buvijon": "@buvi", "momo": "@buvi", "kampir": "@buvi", "enaxon": "@onaxon", "onaxon": "@onaxon", "ena": "@buvi",
         "dada": "Algieba", "dadajon": "Algieba", "ota": "Algieba", "otajon": "Algieba",
         "ona": "Sulafat", "onajon": "Sulafat", "oyi": "Sulafat", "oyijon": "Sulafat",      # yetuk, iliq ovozlar
         "bola": "@bola", "bolakay": "@bola", "ogilcha": "@bola", "ogil": "@bola", "nabira": "@bola",
         "qizaloq": "@qizaloq", "qizcha": "@qizaloq", "ogirtoy": "@bola",
         "osmir": "@osmir_yigit", "oquvchi": "@osmir_yigit", "diktor": "Alnilam", "elon": "Alnilam",
         "quyon": "@quyoncha", "quyoncha": "@quyoncha", "olmaxon": "@quyoncha", "sichqon": "@quyoncha", "mushuk": "@multfilm",
         "ayiq": "@yogon", "ayiqpolvon": "@yogon", "dev": "@dev", "podshoh": "@podshoh", "podsho": "@podshoh", "shoh": "@podshoh", "jodugar": "@jodugar", "yovuz": "@yovuz",
         "ertakchi": "@ertakchi", "hikoyachi": "@ertakchi", "sher": "@yogon", "bori": "@yogon"}
WOMAN_WORDS = {"ayol", "ona", "onajon", "oyi", "oyijon", "opa", "opajon", "singil", "xola", "amma", "kelin", "qiz", "xonim",
               "malika", "qirolicha", "kotiba", "hamshira", "mijozayol", "yanga", "qaynona", "tulki", "aya", "bekach"}
MAN_WORDS = {"erkak", "ota", "otajon", "dada", "dadajon", "aka", "akajon", "uka", "amaki", "toga", "kuyov", "yigit", "janob",
             "shoh", "podshoh", "podsho", "sotuvchi", "haydovchi", "mijoz", "doktor", "shifokor", "rais", "usta", "domla",
             "boshlovchi", "operator", "qaynota", "direktor", "boshliq", "polvon", "botir"}
WOMEN = set("""malika nilufar dilnoza gulnora madina zilola shahnoza nigora feruza zarina sevara munisa laylo kamola aziza
 lola gulchehra barno mohira nodira oydin saida sitora umida yulduz ziyoda iroda dildora maftuna shoira ozoda nargiza
 gavhar robiya hilola durdona charos muattar mavluda oygul feruzaxon shaxnoza shaxlo shahlo dilfuza surayyo farangiz
 parizoda sabina kamila amina fotima zuhra oysha hadicha zaynab maryam sarvinoz ruxshona nozima nafisa xurshida lobar
 jamila manzura matluba muqaddas hulkar mehri mehribon sohiba dilorom zamira zebo zulfiya nasiba xadicha karina diana
 anna elena olga svetlana natalya irina marina tatyana
 adolat anora asal barchinoy bibi darya dilbar dinora ekaterina farida gulbahor guli gulsanam gulshan halima hanifa
 inobat intizor karima komila kseniya kumush mamura marhabo mastura mubina muhabbat muhayyo natasha noila oftob
 ominaxon oybarchin rano rayhona risolat rohila rushana ruxsora sadoqat samira sanobar saodat sarvara shahrizoda
 shirin soliha tabassum tamara umeda vasila visola xolida yayra yuliya zebiniso""".split())
MEN = set("""ali vali aziz jasur sardor bekzod otabek farhod sherzod rustam ulugbek bobur temur akmal anvar botir davron
 dilshod doniyor elyor eldor farrux gayrat hamid husan hasan ibrohim islom ismoil jahongir jamshid javohir kamol komil
 laziz mirzo murod nodir obid oybek olim orif otajon ravshan sanjar samandar shavkat shohruh shoxrux sobir sirojiddin
 toxir tohir umid umar usmon xurshid yusuf zafar zohid qodir abdulla abdulaziz asror baxtiyor begzod bilol diyor
 fazliddin habib hikmat ilhom jaloliddin kozim maruf mansur mashrab navruz nurbek oqil polat ramziddin said salim
 sarvar suhrob toshmat eshmat ergash gani karim rahim soli muhammad ahmad mustafo shuhrat zokir
 akbar azamat abdulloh abdullo bahodir bahrom doston erkin firdavs golib hamza ikrom ilyos iskandar jahon jamol
 kamron komron mahmud mirshod muzaffar mustafa musa odil qahramon qobil quvonch rasul rauf samad shahzod shahboz shohjahon
 shukur sulton sunnat timur tolqin tolib vohid xasan yunus zoir otkir oktam asad eshon nikita ilya misha dima kolya maksim aleksey
 alisher shermuhammad abdurahmon ivan sergey aleksandr andrey dmitriy mixail
 abduvali abror anton artyom asilbek azim behruz bekmurod bunyod eson fozil gofur gulom igor jabbor jalol javlon
 kirill lutfulla malik maqsud mirjalol mirolim muhriddin muslim nizom nosir nurali oleg olmas omon ozod parviz pavel
 qahhor ravil rinat roman saidakbar sattor sayfulla sodiq timofey tursun xolmat yodgor yoqub zayniddin""".split())
PERSONS = {"oqituvchi", "muallim", "xodim", "mehmon", "xaridor", "suhbatdosh", "ovoz", "odam", "kishi", "notanish", "talaba",
           "aktyor", "qahramon", "bemor", "oshpaz", "muxbir", "jurnalist", "politsiyachi", "farishta", "echki", "qozi", "xoroz", "it"}   # jinsi noma'lum
WOMAN_ENDS = ("oy", "gul", "bibi", "niso", "noza", "xon", "bonu", "begim", "ova", "eva", "yeva")
MAN_ENDS = ("bek", "boy", "jon", "ali", "iddin", "illo", "ulla", "mirza", "mirzo", "ov", "ev", "yev", "sher", "murod",
            "qul", "berdi", "bobo", "dor", "yor")


def _words(name: str) -> list[str]:
    """Ismning so'zlari: "2-Ayol" -> ["ayol"]."""
    return [fold(re.sub(r"^\d+-", "", w)) for w in cyr_to_lat(name).split()]


def role(name: str) -> str | None:
    """Rol nomi bo'lsa, tayyor personaj ovozi: "Bobo" -> "@bobo"."""
    words = _words(name)
    return ROLES.get("".join(words)) or next((ROLES[w] for w in words if w in ROLES), None)


def is_person(name: str) -> bool:
    """Ism yoki qarindosh/kasb nomi ekani aniq (oxiri "-a" degan taxminning o'zi yetmaydi: "Dushanba", "Ijara")."""
    words = _words(name)
    return any(w in ROLES or w in PERSONS or w in WOMEN or w in MEN or w in WOMAN_WORDS or w in MAN_WORDS for w in words) or (
        gender(name) is not None and not (words[0].endswith("a") or words[0].startswith("gul")))


def gender(name: str) -> str | None:
    """Ismdan jins: "ayol", "erkak" yoki None (bilib bo'lmadi)."""
    words = _words(name)
    for w in words:
        if w in WOMEN or w in WOMAN_WORDS:
            return "ayol"
        if w in MEN or w in MAN_WORDS:
            return "erkak"
    for w in words:
        if w.endswith("boy") and len(w) > 4:
            return "erkak"
        for ends, sex in ((WOMAN_ENDS, "ayol"), (MAN_ENDS, "erkak")):
            stem = next((w[:-len(e)] for e in ends if w.endswith(e) and len(w) > len(e) + 1), None)
            if stem is not None:
                if w.endswith(("ova", "eva")):          # Karimova: ism erkakniki bo'lsa ham, familiya ayolniki
                    return "ayol"
                if stem in WOMEN:
                    return "ayol"
                if stem in MEN:
                    return "erkak"
                return sex
    first = words[0] if words else ""
    if len(first) >= 4 and (first.endswith("a") or first.startswith("gul")):      # Munira, Sayyora, Gulbahor ...
        return "ayol"
    return None
