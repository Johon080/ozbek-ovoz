"""Dialogdagi ismdan ovoz tanlash: Malika - ayol, Ali - erkak, Bobo - keksa ovoz."""
from __future__ import annotations

from .emotions import fold
from .normalize import cyr_to_lat

ROLES = {"bobo": "@bobo", "bobojon": "@bobo", "buva": "@bobo", "chol": "@bobo", "qariya": "@bobo", "otaxon": "@bobo",
         "buvi": "@buvi", "buvijon": "@buvi", "momo": "@buvi", "kampir": "@buvi", "enaxon": "@buvi", "ena": "@buvi",
         "bola": "@bola", "bolakay": "@bola", "ogilcha": "@bola", "ogil": "@bola", "nabira": "@bola",
         "qizaloq": "@qizaloq", "qizcha": "@qizaloq", "ogirtoy": "@bola",
         "osmir": "@osmir_yigit", "oquvchi": "@osmir_yigit", "diktor": "@reklama_erkak", "elon": "@reklama_erkak",
         "quyon": "@multfilm", "quyoncha": "@multfilm", "olmaxon": "@multfilm", "sichqon": "@multfilm", "mushuk": "@multfilm",
         "ayiq": "@yogon", "ayiqpolvon": "@yogon", "dev": "@yogon", "sher": "@yogon", "bori": "@yogon"}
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
 anna elena olga svetlana natalya irina marina tatyana""".split())
MEN = set("""ali vali aziz jasur sardor bekzod otabek farhod sherzod rustam ulugbek bobur temur akmal anvar botir davron
 dilshod doniyor elyor eldor farrux gayrat hamid husan hasan ibrohim islom ismoil jahongir jamshid javohir kamol komil
 laziz mirzo murod nodir obid oybek olim orif otajon ravshan sanjar samandar shavkat shohruh shoxrux sobir sirojiddin
 toxir tohir umid umar usmon xurshid yusuf zafar zohid qodir abdulla abdulaziz asror baxtiyor begzod bilol diyor
 fazliddin habib hikmat ilhom jaloliddin kozim maruf mansur mashrab navruz nurbek oqil polat ramziddin said salim
 sarvar suhrob toshmat eshmat ergash gani karim rahim soli muhammad ahmad mustafo shuhrat zokir
 alisher shermuhammad abdurahmon ivan sergey aleksandr andrey dmitriy mixail""".split())
WOMAN_ENDS = ("oy", "gul", "bibi", "niso", "noza", "xon", "bonu", "begim", "ova", "eva", "yeva")
MAN_ENDS = ("bek", "boy", "jon", "ali", "iddin", "illo", "ulla", "mirza", "mirzo", "ov", "ev", "yev", "sher", "murod",
            "qul", "berdi", "bobo", "dor", "yor")


def role(name: str) -> str | None:
    """Rol nomi bo'lsa, tayyor personaj ovozi: "Bobo" -> "@bobo"."""
    key = fold(cyr_to_lat(name))
    return ROLES.get(key) or next((ROLES[w] for w in (fold(p) for p in cyr_to_lat(name).split()) if w in ROLES), None)


def gender(name: str) -> str | None:
    """Ismdan jins: "ayol", "erkak" yoki None (bilib bo'lmadi)."""
    words = [fold(w) for w in cyr_to_lat(name).split()]
    for w in words:
        if w in WOMEN or w in WOMAN_WORDS:
            return "ayol"
        if w in MEN or w in MAN_WORDS:
            return "erkak"
    for w in words:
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
