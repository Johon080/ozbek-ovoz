/* Sahifa tili: oʻzbekcha (asli) va ruscha. Matn oʻzbekcha yoziladi, bu fayl ekranga chiqayotganini tarjima qiladi.
   Foydalanuvchining matni, ismlar va fayl nomlari tarjima qilinmaydi: ular translate="no" ichida turadi.
   Tarjimasi yoʻq yozuv oʻzbekcha qoladi va Til.missing roʻyxatiga tushadi (sinov shuni tekshiradi). */
"use strict";

const Til = (() => {
  const RU = {
    /* yuqori qator, tizim tanlash */
    "Oʻzbek Ovoz": "Oʻzbek Ovoz", "Oʻzbek Ovoz: matndan jonli ovoz": "Oʻzbek Ovoz: живой голос из текста", "YouTube": "YouTube", ", an adaptation of": ", an adaptation of", "Tayyorlanyapti": "Готовим", "tanlanmoqda": "выбирается", "Studiya": "Студия", "Agent": "Агент", "Qoʻngʻiroqlar": "Звонки", "Audiolarim": "Мои аудио", "Til": "Язык", "Boʻlimlar": "Разделы",
    "Matndan jonli ovoz": "Живой голос из текста", "Ovoz tizimi": "Система озвучивания", "Haqiqiy oʻzbekcha ovoz": "Настоящий узбекский голос",
    "bepul, cheksiz, shu kompyuterda": "бесплатно, без лимита, на этом компьютере", "internet orqali, kunlik limiti bor": "через интернет, есть дневной лимит",
    "Qayta ulanish": "Подключиться снова", "hali oʻrnatilmagan": "ещё не установлен", "kalit qoʻshilmagan": "ключ не добавлен",
    /* talaffuz */
    "Talaffuz": "Произношение", "Diktorcha": "Дикторское", "Toshkentcha": "Ташкентское",
    "Professional diktordek: adabiy, aniq va ravon.": "Как профессиональный диктор: литературно, чётко и плавно.",
    "Jonli suhbatdek: «men ham» emas, «manam» deydi. Doʻstona reklama va dialogga mos.": "Как в живой беседе: не «men ham», а «manam». Для дружеской рекламы и диалогов.",
    "Bu audio talaffuz tanlanmasdan tayyorlangan. Birini tanlasangiz, matn qayta oʻqilishi mumkin.": "Это аудио сделано без выбора произношения. Если выбрать, текст может прочитаться заново.",
    /* yaratilgan diktorlar */
    "Diktorlar": "Дикторы", "Gemini TTS": "Gemini TTS", "tavsifdan yaratilgan": "создан по описанию", "jiddiy": "серьёзный", "ravon": "плавный", "mehribon": "ласковый", "kunlik limiti kichikroq": "дневной лимит меньше", "hozir ishlamayapti": "сейчас не работает", "Ovoz tanlash": "Выбрать голос", "Belgini oʻchirish": "Удалить из текста", "Saqlangan ovoz hozir yoʻq, oʻrniga boshqasi qoʻyildi.": "Сохранённый голос сейчас недоступен, вместо него выбран другой.",
    "Teleyangilik diktori (erkak)": "Диктор теленовостей (мужчина)", "Teleyangilik diktori (ayol)": "Диктор теленовостей (женщина)", "Diktor (ayol)": "Диктор (женщина)", "Diktor (erkak)": "Диктор (мужчина)",
    "TV reklama diktori (ayol)": "Диктор ТВ-рекламы (женщина)", "TV reklama diktori (erkak)": "Диктор ТВ-рекламы (мужчина)", "Hujjatli film diktori": "Диктор документальных фильмов",
    "Radio boshlovchisi (qiz)": "Радиоведущая (девушка)", "Radio boshlovchisi (yigit)": "Радиоведущий (парень)", "Toshkentlik qiz": "Девушка из Ташкента", "Toshkentlik yigit": "Парень из Ташкента",
    "Katta yoshli ayol": "Женщина в возрасте", "Katta yoshli erkak": "Мужчина в возрасте", "Keksa bobo": "Пожилой дедушка", "Quvnoq bobo": "Весёлый дедушка", "Mehribon buvi": "Ласковая бабушка", "Quvnoq buvi": "Весёлая бабушка",
    /* ovoz boʻlimlari va guruhlari */
    "Diktorlar tanlandi": "Выбраны дикторы", "Google ovozlari": "Голоса Google", "Google orqali": "через Google", "Yoshlar": "Молодые", "Keksalar": "Пожилые", "Dublaj": "Дубляж",
    "Oʻrta yoshli ayollar": "Женщины средних лет", "Oʻrta yoshli erkaklar": "Мужчины средних лет", "Bolalar va oʻsmirlar": "Дети и подростки", "Otaxon va onaxonlar": "Бабушки и дедушки", "Dublaj va personajlar": "Дубляж и персонажи",
    "Ayol diktorlar": "Женщины-дикторы", "Erkak diktorlar": "Мужчины-дикторы", "Qidirish: reklama, yangilik, ayol…": "Поиск: реклама, новости, женский…", "Qidirish: yumshoq, yosh, dublaj…": "Поиск: мягкий, молодой, дубляж…",
    "Yosh yigit": "Молодой парень", "Yosh qiz": "Молодая девушка", "Otaxon": "Отец семейства", "Onaxon": "Матушка", "Bosh qahramon (yigit)": "Главный герой", "Bosh qahramon (qiz)": "Главная героиня", "Yovuz odam": "Злодей",
    "Jodugar kampir": "Ведьма", "Podshoh": "Царь", "Dev": "Великан", "Kichkina jonivor": "Маленький зверёк", "Ertakchi (erkak)": "Сказочник", "Ertakchi (ayol)": "Сказочница", "Kino treyleri": "Кинотрейлер",
    "7–9 yosh": "7–9 лет", "Bobo (diktor)": "Дедушка (диктор)", "Buvi (diktor)": "Бабушка (диктор)", "Dev dublaji": "Дубляж: великан", "Diktor uslubida": "В стиле диктора",
    "Ertak diktori (ayol)": "Диктор сказок (женщина)", "Ertak diktori (erkak)": "Диктор сказок (мужчина)", "F1 ovozi": "голос F1", "F1 ovoziga effekt": "эффект на голосе F1", "Jodugar dublaji": "Дубляж: ведьма",
    "Jonivor dublaji": "Дубляж: зверёк", "M1 ovozi": "голос M1", "M1 ovoziga effekt": "эффект на голосе M1", "Onaxon (diktor)": "Матушка (диктор)", "Otaxon (diktor)": "Отец семейства (диктор)",
    "Oʻgʻil bola (diktor)": "Мальчик (диктор)", "Oʻsmir qiz (diktor)": "Девочка-подросток (диктор)", "Oʻsmir yigit (diktor)": "Подросток (диктор)", "Podshoh dublaji": "Дубляж: царь", "Qahramon dublaji (qiz)": "Дубляж: героиня",
    "Qahramon dublaji (yigit)": "Дубляж: герой", "Qizaloq (diktor)": "Девочка (диктор)", "Treyler diktori": "Диктор трейлеров", "Yangilik diktori (ayol)": "Диктор новостей (женщина)", "Yangilik diktori (erkak)": "Диктор новостей (мужчина)",
    "Yosh diktor (qiz)": "Молодой диктор (девушка)", "Yosh diktor (yigit)": "Молодой диктор (парень)", "Yovuz dublaji": "Дубляж: злодей", "haqiqiy bola emas": "не настоящий ребёнок", "ingichkalash": "тоньше",
    "multfilm ovozi": "голос для мультфильма", "ochiq": "открытый", "rasmiy": "официальный", "yoʻgʻonlash": "ниже",
    "18 yoshlarda": "около 18 лет", "60 yoshlarda": "около 60 лет", "75 yoshlarda": "около 75 лет", "dono": "мудрый", "jasur": "отважный", "kinoyali": "язвительный", "sovuq": "холодный", "ayyor": "хитрый", "qaltiroq": "дрожащий", "juda yoʻgʻon": "очень низкий", "ulkan": "огромный", "chaqqon": "шустрый", "yoʻgʻon": "низкий", "taʼsirli": "впечатляющий",
    /* asboblar */
    "Ohang": "Тон", "Tovush": "Звуки", "Pauza": "Пауза", "Urgʻu": "Выделить", "Matnni bezash": "Оформление текста", "Belgilangan soʻzni kuchliroq aytadi": "Выделенное слово звучит сильнее",
    "Matnni shu yerga yozing yoki qoʻying": "Введите или вставьте текст", "Matn": "Текст", "Shu gapga": "Для фразы", "Butun matnga": "Для всего текста",
    "Kursor turgan qator yoki belgilangan soʻzlar shu ohangda oʻqiladi.": "Так прозвучит строка с курсором или выделенные слова.",
    "Ohang belgilanmagan hamma gap shu ohangda oʻqiladi.": "Так прозвучат все фразы, у которых нет своего тона.",
    "Uslub guruhlari": "Группы стилей", "Ohanglar": "Тон", "Tayyor uslublar": "Готовые стили", "bu tizimda yoʻq": "нет в этой системе",
    "Tovush kursor turgan joyda eshitiladi.": "Звук появится там, где стоит курсор.", "Ovozning oʻzidan": "Голосом",
    "Yoʻtal, esnash, yigʻi va boshqa tovushlar Gapiring modelida yoʻq: ular Google ovozlarida bor.": "Кашля, зевка, плача и других звуков в модели Gapiring нет: они есть у голосов Google.",
    "Ovoz effektlari, alohida trekda": "Звуковые эффекты, отдельная дорожка",
    "Kursor turgan joyda jim turadi. Nuqta va boʻsh qatorda oʻzi ham qisqa toʻxtaydi.": "Молчание в месте курсора. На точке и пустой строке короткая пауза будет и сама.",
    "0,5 soniya": "0,5 секунды", "Kulgi": "Смех", "Yengil kulgi": "Лёгкий смех", "Qiqirlash": "Хихиканье", "Xoʻrsinish": "Вздох", "Entikish": "Ах от неожиданности", "Hiqillab yigʻlash": "Всхлипы",
    "Chuqur nafas": "Глубокий вдох", "Yoʻtal": "Кашель", "Tomoq qirish": "Покашливание", "Esnash": "Зевок",
    "Qoʻngʻiroq": "Звонок", "Vjux": "Вжух", "Pop": "Хлопок", "Chertish": "Щелчок", "Qarsaklar": "Аплодисменты", "Eshik taqillashi": "Стук в дверь", "Soat chiqillashi": "Тиканье часов", "Kuchli zarba": "Сильный удар", "Gʻalaba": "Победа",
    /* namuna matnlar */
    "Namunani eshiting yoki undan boshlang": "Послушайте пример или начните с него", "Reklama": "Реклама", "Chegirma haqida, jonli ohang": "О скидке, живой тон",
    "Chegirma eʼloni, diktor ovozida": "Объявление о скидке голосом диктора", "Jonli, tabiiy suhbat ohangi": "Живой разговорный тон", "Dialog": "Диалог", "F1 va M1 suhbatlashadi": "Разговаривают F1 и M1",
    "Ikki odam suhbati, har kimga oʻz ovozi": "Разговор двоих, у каждого свой голос", "Ertak": "Сказка", "Bolalarga, shoshilmasdan": "Детям, не торопясь", "Yangiliklar": "Новости", "Yangilik": "Новости",
    "Diktor oʻqishi": "Читает диктор", "Rasmiy diktor oʻqishi": "Официальный дикторский тон", "Eslatma": "Напоминание", "Rasmiy, xotirjam ohang": "Официально и спокойно", "Avtojavob": "Автоответчик",
    "Kompaniya telefoni uchun": "Для телефона компании", "Audio kitob": "Аудиокнига", "Uzoq tinglashga qulay": "Удобно слушать долго", "Video": "Видео", "YouTube, Reels va TikTok uchun": "Для YouTube, Reels и TikTok",
    "Hikoya": "История", "Ertak va audiokitob": "Сказка и аудиокнига", "Multfilm": "Мультфильм", "Bola va dadasi gaplashadi": "Разговаривают ребёнок и папа", "Tabrik": "Поздравление", "Tugʻilgan kun, bayram": "День рождения, праздник",
    /* varaq osti */
    "Qatorlar": "По строкам", "Fayldan": "Из файла", "Saqlash": "Сохранить", "Tozalash": "Очистить", "Sozlamalar": "Настройки", "Qator qoʻshish": "Добавить строку",
    "Har bir qatorga alohida ovoz, uslub, tezlik va balandlik": "Свой голос, стиль, темп и громкость для каждой строки", "Matn, ovoz va sozlamalarni loyiha qilib saqlash": "Сохранить текст, голос и настройки как проект",
    "Ovozlashtirish": "Озвучить", "Boshqacha oʻqish": "Озвучить иначе", "Toʻxtatish": "Остановить", "Boshlanyapti": "Начинаем", "Navbatda": "В очереди", "Yigʻilyapti": "Собираем аудио",
    "Xabarni yopish": "Закрыть сообщение", "Matn tozalandi.": "Текст очищен.", "Qaytarish": "Вернуть",
    /* qatorlar */
    "Shu qatorning ovozi": "Голос строки", "Shu qatorning uslubi": "Стиль строки", "Shu qatorning tezligi": "Темп строки", "Oddiy tezlik": "Обычный", "Shu qatorning balandligi": "Громкость строки", "Balandlik": "Громкость", "Baland": "Громко", "Balandroq": "Громче", "Pastroq": "Тише", "Past": "Тихо", "Eshitish": "Послушать", "Oʻqilyapti…": "Читаем…",
    "Yuqoriga surish": "Выше", "Pastga surish": "Ниже", "Pastiga qator qoʻshish": "Добавить строку ниже", "Qatorni oʻchirish": "Удалить строку", "Qator oʻchirildi.": "Строка удалена.",
    "Avval shu qatorga matn yozing.": "Сначала напишите текст в этой строке.", "Bu qator oʻqilmadi. Qayta bosing.": "Строку не удалось прочитать. Нажмите ещё раз.",
    /* natija */
    "Tayyor ovoz": "Готовое аудио", "Namuna: shunday chiqadi": "Пример: так это звучит", "Tinglash": "Слушать", "Toʻxtatib turish": "Пауза", "Variantlarni solishtirish": "Сравнение вариантов", "Solishtirish": "Сравнить",
    "Audioning eshitilayotgan joyi": "Позиция воспроизведения", "Yuklab olish": "Скачать", "Ulashish": "Поделиться", "Yana": "Ещё", "Subtitr (SRT)": "Субтитры (SRT)", "YouTube, Premiere va kompyuterdagi CapCut uchun": "Для YouTube, Premiere и CapCut на компьютере",
    "WAV": "WAV", "Montaj uchun, siqilmagan sifat": "Для монтажа, без сжатия", "OGG (Opus)": "OGG (Opus)", "Telegramda ovozli xabar sifatida yuborish uchun": "Чтобы отправить в Telegram как голосовое сообщение",
    "Faqat ovoz (WAV)": "Только голос (WAV)", "Musiqa, fon va effektlarsiz trek": "Дорожка без музыки, фона и эффектов", "Faqat fon (WAV)": "Только фон (WAV)", "Musiqa, fon tovushi va effektlar, ovozsiz trek": "Музыка, фон и эффекты без голоса",
    "Asl ovoz (WAV)": "Исходный голос (WAV)", "Ton, tembr va tezlik oʻzgartirilmagan nusxasi": "Копия без изменения высоты, тембра и темпа", "Havolani nusxalash": "Скопировать ссылку", "Havolani olgan odam audioni tinglay oladi": "Послушать сможет каждый, у кого есть ссылка",
    "Shu gapni qayta oʻqitish": "Прочитать эту фразу заново", "Tayyor! Oʻzbek Ovoz": "Готово! Oʻzbek Ovoz", "Ovoz tayyor.": "Аудио готово.", "Koʻrish": "Показать",
    /* kutubxona va loyihalar */
    "Audio kutubxona": "Библиотека аудио", "Loyihalar": "Проекты", "Loyihada matn, ovozlar va hamma sozlamalar saqlanadi.": "В проекте хранятся текст, голоса и все настройки.", "Tahrirlash": "Изменить", "Oʻchirish": "Удалить",
    "Audio oʻchirildi.": "Аудио удалено.", "Loyiha oʻchirildi.": "Проект удалён.", "Loyiha nomi": "Название проекта", "Nomi": "Название", "Bekor qilish": "Отмена", "Nusxa qilib saqlash": "Сохранить как копию",
    "Bu audio butunlay oʻchiriladi va havolasi ishlamay qoladi. Oʻchirilsinmi?": "Аудио будет удалено навсегда, ссылка перестанет работать. Удалить?",
    /* maslahatlar */
    "Yaxshi chiqishi uchun maslahatlar": "Советы для хорошего результата", "Gapni belgilang yoki kursorni qatorga qoʻying, keyin «Ohang»ni bosing. Bitta gapga bitta ohang yetadi.": "Выделите фразу или поставьте курсор в строку и нажмите «Тон». На фразу хватает одного тона.",
    "Kulgi va effektlar": "Смех и эффекты", "«Tovush» kursor turgan joyga haqiqiy kulgi yoki qoʻngʻiroq, taqillash kabi effekt qoʻyadi.": "«Звуки» ставят в место курсора живой смех или эффект: звонок, стук.",
    "«Qatorlar»ni bossangiz, har bir gapning ovozi, uslubi, tezligi va balandligi alohida tanlanadi, oʻrni almashadi va bittadan eshitiladi.": "В режиме «По строкам» у каждой фразы свой голос, стиль, темп и громкость. Строки можно менять местами и слушать по одной.",
    "BOSH harflar bilan yozilgan soʻz kuchliroq aytiladi: «Bu juda MUHIM».": "Слово ЗАГЛАВНЫМИ буквами звучит сильнее: «Bu juda MUHIM».", "Har qatorni ism bilan boshlang: «Ali: Salom!». Har bir ismga alohida ovoz tanlanadi.": "Начинайте строку с имени: «Ali: Salom!». Каждому имени можно выбрать свой голос.",
    "Sonlar va sanalar": "Числа и даты", "99 000 soʻm, 25%, 12.05.2027 oʻzi soʻz bilan oʻqiladi. Boshqacha oʻqilishi kerak boʻlsa, «Talaffuz lugʻati»ga yozing.": "99 000 soʻm, 25%, 12.05.2027 читаются словами. Если нужно иначе, добавьте в «Словарь произношения».",
    "Bitta gap yoqmasa": "Если не понравилась одна фраза", "Tayyor audioda shu gap yonidagi aylana belgisini bosing: faqat oʻsha gap qayta oʻqiladi.": "Нажмите круглую стрелку рядом с ней: заново прочитается только эта фраза.",
    "Ovoz modeli:": "Голосовая модель:", "Ovozlar: Google Gemini TTS.": "Голоса: Google Gemini TTS.", "Foydalanish shartlari": "Условия использования",
    /* ovozlar */
    "Ovoz": "Голос", "Ovozlar": "Голоса", "Ovoz va sozlamalar": "Голос и настройки", "Yopish": "Закрыть", "Ovoz qidirish": "Поиск голоса", "Qidirish: tiniq, bosiq, multfilm…": "Поиск: чистый, спокойный, мультфильм…",
    "Kutubxonadan qidirish": "Поиск в библиотеке", "Nomi yoki ovozi boʻyicha qidirish": "Поиск по названию или голосу", "Bunday audio topilmadi.": "Такого аудио нет.", "Bunday loyiha topilmadi.": "Такого проекта нет.",
    "Bunday ovoz yoʻq, lekin shunday uslub bor:": "Такого голоса нет, но есть такой стиль:", "Ovozlarni saralash": "Фильтр голосов",
    "Hammasi": "Все", "Sevimli": "Избранные", "Ayol": "Женские", "Erkak": "Мужские", "Bolalar": "Детские", "Yoshi": "Возраст", "Tembri": "Тембр", "Vazifasi": "Для чего", "Yoshi boʻyicha": "По возрасту", "Tembri boʻyicha": "По тембру", "Nima uchun ekani boʻyicha": "По назначению",
    "Oʻgʻil bola": "Мальчик", "Qiz bola": "Девочка", "Oʻsmir": "Подросток", "Yosh": "Молодой", "Oʻrta yosh": "Средний возраст", "Katta yosh": "Старший возраст", "Bobo": "Дедушка", "Buvi": "Бабушка", "Ingichka": "Тонкий", "Oʻrtacha": "Средний", "Yoʻgʻon": "Низкий",
    "Diktor, yangilik": "Диктор, новости", "Hikoya, ertak": "История, сказка", "Podkast": "Подкаст", "Taqdimot": "Презентация", "Haqiqiy ovozlar": "Настоящие голоса", "Effektlar": "Эффекты", "Sizning ovozlaringiz": "Ваши голоса",
    "haqiqiy ovoz": "настоящий голос", "effekt": "эффект", "Google ovozi": "голос Google", "sizning ovozingiz": "ваш голос", "shu kompyuterda": "на этом компьютере", "internet orqali": "через интернет", "Google Gemini API shartlari": "условия Google Gemini API",
    "Yulduzchani bosing, yoqqan ovozlar shu yerda yigʻiladi.": "Нажимайте звёздочку: понравившиеся голоса соберутся здесь.", "Bunday ovoz topilmadi.": "Такого голоса нет.", "Hamma ovozlarni koʻrsatish": "Показать все голоса", "Google personajlari": "Персонажи Google", "«Keksalarcha» uslubi": "Стиль «По-стариковски»",
    "Haqiqiy ovoz qoʻshish uchun shu odamning yozma roziligi va bir soatcha toza yozuvi kerak: yoʻriqnomasi loyihaning": "Чтобы добавить настоящий голос, нужны письменное согласие человека и около часа чистой записи. Инструкция в файле проекта", "faylida.": ".",
     "uchun ovoz tanlang": "— выберите голос",
    "ayol": "женский", "erkak": "мужской", "tiniq": "чистый", "tabiiy": "естественный", "jonli": "живой", "bosiq": "спокойный", "ishonchli": "уверенный", "ingichka ovoz": "тонкий голос", "yoʻgʻon ovoz": "низкий голос", "multfilm effekti": "мультяшный эффект", "haqiqiy bola ovozi emas": "не настоящий детский голос",
    "F1 ingichka": "F1 тонкий", "F1 yoʻgʻon": "F1 низкий", "M1 ingichka": "M1 тонкий", "M1 yoʻgʻon": "M1 низкий", "Multfilm (F1)": "Мультфильм (F1)", "Multfilm (M1)": "Мультфильм (M1)",
    "F1 ovoziga ingichkalash effekti": "голос F1 с эффектом утончения", "F1 ovoziga yoʻgʻonlash effekti": "голос F1 с эффектом понижения", "M1 ovoziga ingichkalash effekti": "голос M1 с эффектом утончения", "M1 ovoziga yoʻgʻonlash effekti": "голос M1 с эффектом понижения",
    "aniq va ishonchli": "чёткий и уверенный", "yorqin": "яркий", "quvnoq": "весёлый", "yosh": "молодой", "yengil": "лёгкий", "xotirjam": "спокойный", "silliq": "гладкий", "mayin": "мягкий", "yumshoq": "мягкий", "yetuk": "зрелый", "vazmin": "степенный", "dadil": "смелый", "muloyim": "нежный", "iliq": "тёплый", "samimiy": "искренний",
    "tushuntiruvchi": "объясняющий", "hayajonli": "взволнованный", "kuchli": "сильный", "qatʼiy": "твёрдый", "nafasli": "с придыханием", "sirli": "таинственный", "xirildoq": "хрипловатый", "diktorcha": "дикторский", "salobatli": "солидный", "bir tekis": "ровный", "doʻstona": "дружелюбный", "oddiy": "простой", "bilimdon": "знающий",
    "Qizaloq": "Девочка", "Oʻsmir yigit": "Парень-подросток", "Oʻsmir qiz": "Девушка-подросток", "Reklama diktori (erkak)": "Диктор рекламы (мужчина)", "Reklama diktori (ayol)": "Диктор рекламы (женщина)", "Multfilm qahramoni": "Герой мультфильма",
    "6–8 yosh": "6–8 лет", "5–7 yosh": "5–7 лет", "15 yoshlarda": "около 15 лет", "radio va TV reklamasi": "реклама на радио и ТВ", "ingichka": "тонкий",
    /* sozlamalar */
    "Gapirish surʼati": "Темп речи", "Sekin": "Медленно", "Oddiy": "Обычный", "Tez": "Быстро", "Modelning oʻzi sekin yoki tez gapiradi. Bunday boshqaruvi yoʻq uslubda tayyor ovoz ozgina tezlatiladi yoki sekinlatiladi.": "Модель сама говорит медленнее или быстрее. Если стиль этого не умеет, готовый голос немного ускоряется или замедляется.",
    "Tezlik": "Скорость", "asl holicha": "без изменений", "ton bilan birga": "вместе с тоном", "Davomiylik tanlangan, shuning uchun tezlik oʻzi hisoblanadi.": "Выбрана длительность, поэтому скорость считается сама.", "Ovoz toni": "Высота голоса", "Baland yoki past ohangda gapiradi, surʼati oʻzgarmaydi.": "Говорит выше или ниже, темп не меняется.",
    "Tembr": "Тембр", "Chapga yoʻgʻonroq, oʻngga ingichkaroq. Bu effekt: ovoz egasi oʻzgarmaydi, asl nusxasi saqlanadi.": "Влево ниже, вправо тоньше. Это эффект: голос тот же, исходная копия сохраняется.",
    "Ovoz balandligi": "Громкость голоса", "odatdagi": "обычная", "Faqat ovoz oʻzgaradi, musiqa va fon joyida qoladi. Bitta gapning balandligi «Qatorlar»da tanlanadi.": "Меняется только голос, музыка и фон остаются как есть. Громкость одной фразы выбирается в режиме «По строкам».", "Davomiylik": "Длительность", "Avto": "Авто", "Boshqa": "Другая", "Necha soniya": "Сколько секунд",
    "15 s": "15 с", "30 s": "30 с", "60 s": "60 с", "Matn tanlangan vaqtga sigʻadigan tezlikda oʻqiladi.": "Текст читается так, чтобы уложиться в выбранное время.",
    "Fon tovushi": "Фоновый звук", "Yoʻq": "Нет", "Yomgʻir": "Дождь", "Dengiz": "Море", "Shamol": "Ветер", "Gulxan": "Костёр", "Tungi bogʻ": "Ночной сад", "Yumshoq shovqin": "Мягкий шум", "Fon balandligi": "Громкость фона", "Yomgʻir, dengiz, gulxan: ASMR, ertak va podkast uchun.": "Дождь, море, костёр: для ASMR, сказок и подкастов.",
    "Derazaga urilayotgan mayin yomgʻir. Ovozdan alohida trekda turadi.": "Мягкий дождь по окну. Идёт отдельной дорожкой.", "Sekin toʻlqinlar. Ovozdan alohida trekda turadi.": "Медленные волны. Идут отдельной дорожкой.", "Past, yumshoq shamol. Ovozdan alohida trekda turadi.": "Тихий мягкий ветер. Идёт отдельной дорожкой.",
    "Chirsillab yonayotgan oʻtin. Ovozdan alohida trekda turadi.": "Потрескивающие дрова. Идут отдельной дорожкой.", "Chirildoqlar. Ovozdan alohida trekda turadi.": "Сверчки. Идут отдельной дорожкой.", "ASMR va uyqu uchun bir tekis past shovqin. Ovozdan alohida trekda turadi.": "Ровный тихий шум для ASMR и сна. Идёт отдельной дорожкой.",
    "Effektlar balandligi": "Громкость эффектов", "Fon musiqasi": "Фоновая музыка", "Musiqa qoʻshish": "Добавить музыку", "Musiqa yuklanyapti…": "Загружаем музыку…", "Musiqa balandligi": "Громкость музыки", "Musiqani olib tashlash": "Убрать музыку", "Musiqa qoʻshildi": "Музыка добавлена",
    "Ovoz gapirganda musiqa oʻzi pasayadi. Oʻzingizga tegishli yoki ruxsatli musiqani qoʻying.": "Когда звучит голос, музыка сама становится тише. Добавляйте свою музыку или ту, на которую есть разрешение.",
    "Talaffuz lugʻati": "Словарь произношения", "Soʻz qoʻshish": "Добавить слово", "Notoʻgʻri oʻqilgan soʻzni eshitilishi boʻyicha yozing: «Wildberries» oʻrniga «Vayldberis».": "Неверно прочитанное слово напишите так, как оно звучит: вместо «Wildberries» — «Vayldberis».", "Yozilishi": "Пишется", "Oʻqilishi": "Читается",
    "Ovoz modellari": "Модели голоса", "Toʻliq": "Полная", "Yengil": "Лёгкая", "Faylini oʻchirish": "Удалить файл", "Son va sanalarni soʻz bilan oʻqish": "Читать числа и даты словами", "«Ism: gap» qatorlarini dialog deb oʻqish": "Читать строки «Имя: фраза» как диалог", "Hammasini asliga qaytarish": "Вернуть всё как было",
    /* uslublar: guruh, nom, izoh */
    "Telefon operatori": "Оператор телефона", "Jonli yordamchi": "Живой помощник", "Rasmiy yordamchi": "Официальный помощник", "Diktor": "Диктор", "His-tuygʻu": "Чувства",
    "Samimiy": "Тёплый", "Quvnoq": "Весёлый", "Hamdard": "С сочувствием", "Xotirjam": "Спокойный", "Aytib yozdirish": "Под запись", "Ishontiruvchi": "Убедительный", "Chaqqon": "Быстрый", "Jiddiy": "Серьёзный", "Taskin beruvchi": "Успокаивающий", "Oʻylanib": "Задумчиво", "Maqola": "Статья", "Jiddiy maqola": "Серьёзная статья", "Jiddiy yangilik": "Серьёзная новость",
    "Jahldor": "Сердито", "Xafa": "Обиженно", "Asabiy": "Раздражённо", "Xavotirli": "Тревожно", "Charchagan": "Устало", "Ishonqiramay": "Недоверчиво", "Sarosimada": "Растерянно", "Shoshilgan": "В спешке", "Hazilkash": "Шутливо", "Minnatdor": "Благодарно", "Qiziquvchan": "С любопытством", "Doʻstona": "По-дружески", "Bosiq": "Сдержанно", "Keksalarcha": "По-стариковски",
    "Operator": "Оператор", "Yordamchi": "Помощник", "Rasmiy": "Официально",
    "aniq va xolis": "чётко и нейтрально", "iliq qabul": "тёплый приём", "tetik, koʻtarinki": "бодро, с подъёмом", "tushunib, koʻngil koʻtarib": "с пониманием и поддержкой", "vazmin, shoshilmasdan": "размеренно, не торопясь", "yozib olishga ulgurasiz": "успеете записать", "telefonda savdo uchun": "для продаж по телефону", "qisqa va tez": "коротко и быстро", "ish yuzasidan, qatʼiy": "по делу, твёрдо",
    "jonli suhbat ohangi": "живой разговорный тон", "Odatdagi": "По умолчанию", "samimiy ohang": "тёплый тон", "quvnoq ohang": "весёлый тон", "iliq, tabassum bilan": "тепло, с улыбкой", "quvonch bilan": "с радостью", "dardingizga sherik": "разделит вашу беду", "sokin, vazmin": "тихо, размеренно", "sekin va boʻlib": "медленно, по частям", "tinchlantirib": "успокаивая", "muhim gap uchun": "для важного", "odamdek toʻxtalib, oʻylab gapiradi": "с запинками, как человек",
    "bir tekis, aniq": "ровно и чётко", "odobli va iliq": "вежливо и тепло", "bayramona, lekin rasmiy": "празднично, но официально", "uzr soʻrash uchun": "для извинений", "eʼlon va eslatmalar uchun": "для объявлений и напоминаний", "rekvizit va manzil uchun": "для реквизитов и адресов", "ogohlantirish uchun": "для предупреждений",
    "uzoq tinglashga qulay": "удобно слушать долго", "tushuntirib oʻqiydi": "читает, объясняя", "axborot dasturi": "выпуск новостей", "bolalarga aytib beradi": "рассказывает детям", "tahliliy matn": "аналитический текст", "muhim xabar": "важное сообщение",
    "jahli chiqqan": "рассержен", "ranjigan": "обижен", "sabri tugagan": "терпение кончилось", "tashvishda": "беспокоится", "holdan toygan": "без сил", "shubha bilan": "с сомнением", "gangib qolgan": "сбит с толку", "vaqti yoʻq": "нет времени", "kulib, hazil aralash": "со смехом и шуткой", "rahmat aytib": "благодарит", "bilgisi kelib": "хочет узнать", "tanish odamdek": "как знакомый", "his-hayajonsiz": "без эмоций", "keksa odamdek gapiradi, ovozi oʻsha": "говорит как пожилой, голос тот же",
    /* tayyor uslublar */
    "jonli, baland kayfiyat": "живо, с подъёмом", "Quvnoq reklama": "Весёлая реклама", "bayram va aksiya uchun": "для праздников и акций", "video uchun jonli suhbat": "живая речь для видео", "oʻylab, tabiiy gapiradi": "вдумчиво и естественно", "diktor oʻqishi": "читает диктор", "bolalarga, shoshilmasdan": "детям, не торопясь", "uzoq tinglash uchun": "для долгого прослушивания",
    "aniq va xushmuomala": "чётко и вежливо", "VAZIRA eslatmasi": "Напоминание VAZIRA", "bosiq, rasmiy eslatma": "спокойное официальное напоминание", "Jiddiy biznes": "Серьёзный бизнес", "ishbilarmon ohang": "деловой тон", "ingichka qahramon": "герой с тонким голосом", "sokin ovoz va mayin fon": "тихий голос и мягкий фон", "Xursand": "Радостно", "Sokin": "Спокойно", "tinchlantiradi": "успокаивает",
    "Empatik": "С эмпатией", "hamdardlik bilan": "с сочувствием", "tez, hovliqib": "быстро, взволнованно", "keksa odam ohangi, ovoz oʻsha": "интонация пожилого, голос тот же", "Hayron": "Удивлённо", "hayratlanib": "с удивлением", "Pichirlab": "Шёпотом", "juda past, sirli": "очень тихо, таинственно", "Baland ovozda": "Громко", "qichqirib": "криком",
    "Hayajonli": "Взволнованно", "Mehribon": "Ласково", "Kulib gapirish": "Со смехом", "Pichirlash": "Шёпот", "Baqirish": "Крик", "Gʻamgin": "Грустно", "Yigʻlab": "Плача", "Jahl bilan": "Гневно", "Qoʻrqib": "Испуганно", "Kinoya": "С иронией",
    "Ovozga ton va tembr effekti beriladi, haqiqiy bola ovozi emas.": "Голос меняется эффектом высоты и тембра, это не настоящий детский голос.", "Gapiring pichirlay olmaydi: sokin ohang va fon tovushi.": "Gapiring не умеет шептать: спокойная интонация и фоновый звук.", "Bu ohang: ovozning oʻzi F1 yoki M1 boʻlib qoladi.": "Это интонация: сам голос остаётся F1 или M1.",
    "Gapiring modelida bunday ohang yoʻq, soxta effekt qoʻyilmadi. Google ovozlarida bor.": "В модели Gapiring такой интонации нет, поддельный эффект не ставим. Она есть у голосов Google.", "Googleʼga oʻtish": "Перейти на Google",
    "Bu gapga faqat ohangi qoʻyildi. Ovozi va foni «Butun matnga» tanlanganda qoʻshiladi.": "Для фразы поставлен только тон. Голос и фон добавятся, если выбрать «Для всего текста».",
    /* tekshirish */
    "Tuzatish": "Исправить", "tushunarsiz.": "— непонятная метка. Может быть,", "boʻlsa kerak.": "?", "tushunarsiz, oʻqilmaydi.": "— непонятная метка, прочитана не будет.",
    "Gapiring modelida yoʻq: shu joy oddiy oʻqiladi, soxta effekt qoʻyilmaydi.": "нет в модели Gapiring: это место прочитается обычно, без поддельного эффекта.", "Gapiringda koʻpincha eshitilmaydi.": "в Gapiring чаще всего не слышно.",
    /* model */
    "saytning oʻz serverida": "на сервере сайта", "bepul, saytning oʻz serverida": "бесплатно, на сервере сайта", "Saida ovozi hali tayyor emas.": "Голос Saida ещё не готов.", "Gapiring hali tayyor emas.": "Gapiring ещё не готов.", "Ovoz tayyor.": "Голос готов.", "Bu ovoz serverda hali tayyor emas. Hozircha boshqa ovozni tanlang.": "Этот голос на сервере ещё не готов. Пока выберите другой.",
    "Server uni yuklab olyapti, birozdan keyin ochiladi.": "Сервер его загружает, скоро откроется.", "Hozircha boshqa ovozni tanlang.": "Пока выберите другой голос.",
    "Bu bir marta,": "Это один раз,", "Model yuklanmadi.": "Модель не загрузилась.", "Keyin internetsiz, bepul va cheksiz ishlaydi.": "Потом работает без интернета, бесплатно и без лимита.", "Qayta urinish": "Повторить", "Gapiring modeli tayyor. Endi internetsiz ham ishlaydi.": "Модель Gapiring готова. Теперь работает и без интернета.",
    "shovqin": "шум", "xirillash": "хрип", "uzilish": "обрывы", "uzun jimlik": "долгая тишина", "bir xil ohang": "монотонно", "davomiylik matnga mos emas": "длительность не соответствует тексту", "soʻz tushib qolgan": "пропущено слово", "ortiqcha yoki takror soʻz": "лишнее или повторённое слово", "gʻalati uzun tovush": "странный долгий звук", "soʻzsiz gʻoʻngʻirlash": "гудение без слов", "soʻz buzilgan boʻlishi mumkin": "возможно, слово искажено", "boʻsh audio": "пустое аудио",
    "Quloq": "Слух", "Har bir gapni eshitib tekshiradi: soʻz buzilsa yoki son boshqacha chiqsa, qayta oʻqitadi": "Прослушивает каждую фразу: если слово искажено или число звучит иначе, перечитывает", "Matnda summa yoki muhim son bor.": "В тексте есть сумма или важное число.", "Matnda katta summa bor, model bunday sonlarni baʼzan adashtiradi. Yuborishdan oldin eshitib koʻring.": "В тексте крупная сумма, модель иногда путает такие числа. Прослушайте перед отправкой.", "son yoki summa boshqacha eshitildi": "число или сумма прозвучали иначе", "Quloq tayyor. Endi har bir gap eshitib tekshiriladi.": "Слух готов. Теперь каждая фраза проверяется на слух.", "Tugagach, har bir gap eshitib tekshiriladi.": "После загрузки каждая фраза будет проверяться на слух.", "Quloq yuklanmadi.": "Слух не загрузился.", "Xato soʻzlarni sayt oʻzi topsinmi?": "Пусть сайт сам находит ошибки в словах?", "Keyin": "Позже", "Keyin ham yuklab olsa boʻladi: Sozlamalar, «Ovoz modellari».": "Скачать можно и позже: Настройки, «Модели голоса».", ". Quloq:": ". Слух:", ", MIT. Quloq:": ", MIT. Слух:",
    "Saida ovozi tayyor. Endi internetsiz ham ishlaydi.": "Голос Saida готов. Теперь работает и без интернета.", "Saida ovozi": "Голос Saida", "Silero: alohida ayol ovozi, juda yengil va tez": "Silero: отдельный женский голос, очень лёгкий и быстрый",
    "aniq va ravon": "чётко и гладко", "uslubi bitta": "один стиль", "hali yuklanmagan": "ещё не загружен", ". Saida:": ". Saida:",
    "bitta uslubda oʻqiydi: tanlangan uslub va tovushlar bu ovozda ishlamaydi.": "читает в одном стиле: выбранные стили и звуки с этим голосом не работают.",
    "bitta uslubda oʻqiydi. Uslub kerak boʻlsa, F1 yoki M1 ni tanlang.": "читает в одном стиле. Если нужен стиль, выберите F1 или M1.",
    "Large INT8: odatdagi tanlov, sinovda toʻliq modeldan qolishmadi": "Large INT8: обычный выбор, в тесте не уступила полной модели", "Large FULL: katta model, sekinroq ishlaydi": "Large FULL: большая модель, работает медленнее", "Edge: kuchsiz kompyuterlar uchun, ovozi soddaroq": "Edge: для слабых компьютеров, голос попроще",
    /* shu kompyuter: telefon, kalitlar, toʻxtatish */
    "Telefondan ulanish": "Подключить телефон", "Google kalitlari": "Ключи Google", "Dasturni toʻxtatish": "Остановить программу", "Tekshirilyapti…": "Проверяем…", "Qayta tekshirish": "Проверить снова", "Oʻrnatdim, tekshirish": "Установлено, проверить",
    "Telefoningizda shu saytning oʻzi ochiladi, ovozni esa shu kompyuter tayyorlaydi. Ikkalasini bepul Tailscale dasturi bogʻlaydi: internetga port ochilmaydi, faqat sizning qurilmalaringiz kiradi.": "На телефоне откроется этот же сайт, а озвучивать будет этот компьютер. Их связывает бесплатная программа Tailscale: порт в интернет не открывается, войдут только ваши устройства.",
    "Kompyuterga va telefonga": "Установите", "oʻrnating.": "на компьютер и телефон.", "Ikkalasida bitta akkaunt bilan kiring.": "Войдите на обоих в один и тот же аккаунт.", "Shu yerga qaytib, tugmani bosing.": "Вернитесь сюда и нажмите кнопку.",
    "Tailscale shaxsiy foydalanish uchun bepul.": "Для личного использования Tailscale бесплатен.",
    "Tailscale bu kompyuterda ishlamayapti. Dasturni oching va akkauntingizga kiring: telefonda ham shu akkaunt boʻlsin.": "Tailscale на этом компьютере не работает. Откройте программу и войдите в свой аккаунт: на телефоне должен быть тот же.",
    "Telefoningizda shu saytning oʻzi ochiladi, ovozni esa shu kompyuter tayyorlaydi. Tailscale tayyor: faqat sizning akkauntingizdagi qurilmalar kira oladi.": "На телефоне откроется этот же сайт, а озвучивать будет этот компьютер. Tailscale готов: войти смогут только устройства вашего аккаунта.",
    "Yoqish": "Включить", "Ruxsat sahifasi": "Страница разрешения", "Manzilni nusxalash": "Скопировать адрес", "Manzil nusxalandi.": "Адрес скопирован.", "Manzilni nusxalang:": "Скопируйте адрес:", "Telefon uchun QR kod": "QR-код для телефона",
    "Tailscale bir marta ruxsat soʻrayapti. Sahifani ochib, «Enable» tugmasini bosing, keyin shu yerda «Yoqish»ni yana bosing.": "Tailscale один раз просит разрешение. Откройте страницу, нажмите «Enable», а потом ещё раз «Включить» здесь.",
    "Telefon kamerasini kodga qarating yoki manzilni yozing. Telefonda Tailscale yoqilgan boʻlsin, kompyuter esa uxlab qolmasin.": "Наведите камеру телефона на код или введите адрес. На телефоне должен быть включён Tailscale, а компьютер не должен засыпать.",
    "Telefonda sahifani «Bosh ekranga qoʻshish» orqali ilova qilib qoʻysa boʻladi.": "На телефоне страницу можно установить как приложение: «На экран „Домой“».",
    "Google AI Studio kalitlari": "Ключи Google AI Studio", "Kalitni shu yerga qoʻying": "Вставьте ключ сюда", "Kalitlarni oʻchirish": "Удалить ключи", "Bepul kalit:": "Бесплатный ключ:", "Google AI Studio": "Google AI Studio",
    ". U faqat shu kompyuterdagi faylda turadi. Google ovozi tanlanganda matn Google serveriga yuboriladi.": ". Он хранится только в файле на этом компьютере. Если выбран голос Google, текст отправляется на сервер Google.",
    "Kalit qoʻyilmagan. U faqat Google ovozlari uchun kerak: Gapiring va Saida kalitsiz ishlaydi.": "Ключа нет. Он нужен только для голосов Google: Gapiring и Saida работают без ключа.",
    "Kalit saqlandi. Google ovozlari ochiq.": "Ключ сохранён. Голоса Google доступны.", "Kalitlar oʻchirildi.": "Ключи удалены.", "Hamma Google kalitlari oʻchirilsinmi?": "Удалить все ключи Google?",
    "Dastur toʻxtatilsinmi? Tayyorlanayotgan ovoz ham toʻxtaydi.": "Остановить программу? Аудио, которое сейчас готовится, тоже остановится.",
    "Dastur toʻxtatildi. Qayta ochish uchun ish stolidagi «Oʻzbek Ovoz» belgisini bosing.": "Программа остановлена. Чтобы открыть снова, нажмите значок «Oʻzbek Ovoz» на рабочем столе.",
    "Dastur Terminal orqali ochilgan: uni oʻsha oynada toʻxtating.": "Программа запущена из Терминала: остановите её в том же окне.", "Buni kompyuterning oʻzida qiling.": "Сделайте это на самом компьютере.",
    "Tailscale topilmadi.": "Tailscale не найден.", "Tailscale javob bermadi. Tailscale dasturini ochib, qayta urinib koʻring.": "Tailscale не ответил. Откройте программу Tailscale и попробуйте снова.",
    "Tailscale Serveʼda boʻsh port qolmagan (443, 8443, 10000).": "В Tailscale Serve не осталось свободных портов (443, 8443, 10000).",
    "Bu portda Tailscale Funnel yoqilgan: manzil internetga ochiq. Avval Funnelʼni oʻchiring.": "На этом порту включён Tailscale Funnel: адрес открыт в интернет. Сначала выключите Funnel.",
    "Bu manzil faqat kompyuter egasining Tailscale qurilmalarida ochiladi.": "Этот адрес открывается только на устройствах владельца компьютера в Tailscale.", "Bu soʻrov boshqa saytdan keldi, bajarilmadi.": "Запрос пришёл с другого сайта и не выполнен.",
    "Hamma audio shu kompyuterda saqlanadi. Joy tugasa, eng eskisi oʻzi oʻchadi.": "Все аудио хранятся на этом компьютере. Если место закончится, самые старые удалятся сами.",
    /* xabar va xatolar */
    "Kursorni kuchli aytiladigan soʻzga qoʻying yoki soʻzni belgilang.": "Поставьте курсор на слово, которое нужно выделить, или выделите его.", "Audio ochilmadi. Internetni tekshiring.": "Аудио не открылось. Проверьте интернет.", "Audio ochilmadi. Internetni tekshirib, qayta bosing.": "Аудио не открылось. Проверьте интернет и нажмите ещё раз.",
    "Lugʻatga 100 tagacha soʻz sigʻadi.": "В словарь помещается до 100 слов.", "Brauzerda joy qolmadi. Keraksiz loyihani oʻchirib, qayta saqlang.": "В браузере не осталось места. Удалите ненужный проект и сохраните снова.", "Sozlamalar asliga qaytdi.": "Настройки сброшены.", "Musiqa fayli juda katta: 30 MB dan oshmasin.": "Файл музыки слишком большой: не больше 30 МБ.", "Fayl juda katta: 10 MB dan oshmasin.": "Файл слишком большой: не больше 10 МБ.", "Fayl ochilyapti…": "Открываем файл…", "Matn fayldan olindi.": "Текст взят из файла.", "Fayldagi matn ochildi.": "Текст из файла открыт.", "Fayl ochildi. Uzun boʻlgani uchun oxiri kesildi.": "Файл открыт. Он длинный, поэтому конец обрезан.", "Matn va sozlamalar ochildi.": "Текст и настройки открыты.", "kalit kiritilmagan": "ключ не добавлен",
    "Avval matn yozing yoki namunalardan birini tanlang.": "Сначала напишите текст или выберите пример.", "Internet uzildi. Matningiz saqlangan. Ulanib, qayta bosing.": "Нет связи. Текст сохранён. Подключитесь и нажмите ещё раз.", "Server yangilandi. Matningiz saqlangan: qayta bosing.": "Сервер обновился. Текст сохранён: нажмите ещё раз.",
    "Diskda joy qolmadi, audio saqlanmadi. Matnni qisqaroq boʻlaklarga boʻlib koʻring.": "На диске не осталось места, аудио не сохранено. Попробуйте разделить текст на части покороче.",
    "Internet uzildi. Ovoz serverda tayyorlanyapti, ulanishingiz bilan shu yerda chiqadi.": "Нет связи. Аудио готовится на сервере и появится здесь, как только вы подключитесь.", "Audio saqlanmadi. Qayta bosing.": "Аудио не сохранилось. Нажмите ещё раз.", "Toʻxtatildi.": "Остановлено.", "Kutilmagan xato. Qayta bosing.": "Неожиданная ошибка. Нажмите ещё раз.",
    "Audio ulashishga tayyorlanyapti…": "Готовим аудио к отправке…", "Fayl tayyor. «Ulashish»ni yana bir marta bosing.": "Файл готов. Нажмите «Поделиться» ещё раз.", "Havola nusxalandi. Uni olgan odam audioni tinglay oladi.": "Ссылка скопирована. Послушать сможет каждый, кто её получит.", "Havolani nusxalang:": "Скопируйте ссылку:",
    "Hozir boshqa audio tayyorlanyapti. Tugashini kuting yoki toʻxtating.": "Сейчас готовится другое аудио. Дождитесь или остановите.", "Ovozlashtirish hali sozlanmagan: sayt egasi kalit qoʻshishi kerak.": "Озвучивание ещё не настроено: владелец сайта должен добавить ключ.", "Google ovozlari uchun bepul Gemini kaliti kerak: uni .env faylidagi GEMINI_API_KEY ga yozing.": "Для голосов Google нужен бесплатный ключ Gemini: впишите его в GEMINI_API_KEY в файле .env.",
    "Gapiring ovozlari tanlandi": "Выбраны голоса Gapiring", "Google ovozlari tanlandi": "Выбраны голоса Google", "Internetga ulanib boʻlmadi. Ulanishni tekshirib, qayta urinib koʻring.": "Не удалось подключиться к интернету. Проверьте связь и попробуйте ещё раз.", "Server hozir yangilanyapti. Yarim daqiqadan keyin qayta urinib koʻring.": "Сервер обновляется. Попробуйте через полминуты.",
    "Server oʻchiq: kompyuterda «Oʻzbek Ovoz» dasturini oching, keyin qayta ulaning. Matningiz shu yerda saqlangan.": "Сервер выключен: откройте на компьютере программу «Oʻzbek Ovoz» и подключитесь снова. Ваш текст сохранён здесь.",
    "Matn yozing: oʻqiladigan soʻz topilmadi.": "Напишите текст: нечего читать.", "Google hozir band. Yarim daqiqadan keyin qayta bosing.": "Google сейчас занят. Нажмите ещё раз через полминуты.", "Google hozir juda band. Birozdan keyin qayta bosing.": "Google сейчас очень занят. Нажмите ещё раз чуть позже.", "Google bilan aloqa uzildi. Birozdan keyin qayta bosing.": "Связь с Google прервалась. Нажмите ещё раз чуть позже.",
    "Google bu matnni oʻqiy olmadi. Matnni qisqartirib yoki sal oʻzgartirib koʻring.": "Google не смог прочитать этот текст. Сократите или немного измените его.", "Google bu matnni oʻz qoidalariga koʻra oʻqimadi. Matnni oʻzgartirib koʻring.": "Google не стал читать этот текст из-за своих правил. Измените текст.", "Google audio qaytarmadi. Qayta bosing yoki matnni boʻlaklarga ajrating.": "Google не вернул аудио. Нажмите ещё раз или разделите текст.", "Google audio qaytarmadi. Qayta bosing.": "Google не вернул аудио. Нажмите ещё раз.",
    "Google kalitlari ishlamayapti. Sayt egasi kalitni yangilashi kerak.": "Ключи Google не работают. Владелец сайта должен их обновить.", "Google kaliti sozlanmagan": "Ключ Google не настроен", "Oldingi audio hali tayyorlanyapti. Tugashini kuting yoki toʻxtating.": "Предыдущее аудио ещё готовится. Дождитесь или остановите его.", "Hozir navbat toʻla. Bir daqiqadan keyin qayta bosing.": "Очередь заполнена. Нажмите ещё раз через минуту.",
    "Bu audio topilmadi.": "Это аудио не найдено.", "Bu audio topilmadi: saqlash muddati tugagan boʻlishi mumkin.": "Аудио не найдено: возможно, истёк срок хранения.", "Bu audio saqlash muddati tugab, oʻchirilgan.": "Срок хранения аудио истёк, оно удалено.", "Bu audio allaqachon oʻchirilgan.": "Это аудио уже удалено.", "Oldingi fayl (WAV yoki OGG) hali yuklab olinyapti. U tugagach qayta bosing.": "Предыдущий файл (WAV или OGG) ещё скачивается. Нажмите, когда он закончится.",
    "Fayl boʻsh. Boshqa fayl tanlang.": "Файл пустой. Выберите другой.", "Bu faylda matn topilmadi.": "В файле нет текста.", "Bu turdagi fayl ochilmaydi. Word (.docx) yoki .txt tanlang, yoki matnni nusxalab qoʻying.": "Такой файл не открывается. Выберите Word (.docx) или .txt либо вставьте текст.", "Bu fayl matn emas. Word (.docx) yoki .txt tanlang.": "Это не текстовый файл. Выберите Word (.docx) или .txt.",
    "Bu Word fayli juda katta. Matnni nusxalab qoʻying.": "Файл Word слишком большой. Вставьте текст вручную.", "Bu fayl Word hujjati emas yoki buzilgan. Matnni nusxalab qoʻying.": "Это не документ Word или он повреждён. Вставьте текст вручную.", "Musiqa topilmadi. Faylni qayta tanlang.": "Музыка не найдена. Выберите файл снова.", "Fon musiqasi serverda qolmagan. Faylni qayta tanlang.": "Фоновой музыки на сервере уже нет. Выберите файл снова.",
    "Audioni yigʻib boʻlmadi. Qayta bosing.": "Не удалось собрать аудио. Нажмите ещё раз.", "Pauzalar jami 5 daqiqadan oshib ketdi. Baʼzilarini qisqartiring.": "Паузы вместе длиннее 5 минут. Сократите некоторые.", "Bu loyiha topilmadi.": "Проект не найден.", "Bu loyiha allaqachon oʻchirilgan.": "Проект уже удалён.", "Loyiha juda katta: matnni ikkiga boʻling.": "Проект слишком большой: разделите текст на два.",
    "Model fayli hozir band. Birozdan keyin qayta urinib koʻring.": "Файл модели сейчас занят. Попробуйте чуть позже.", "Hozir ovoz tayyorlanyapti. Tugagach oʻchiring.": "Сейчас готовится аудио. Удалите, когда закончится.", "Model fayli buzilgan holda keldi va oʻchirildi. Qayta bosing.": "Файл модели пришёл повреждённым и удалён. Нажмите ещё раз.",
    "bir soʻz tushib qolgan boʻlishi mumkin, tinglab koʻring": "возможно, пропущено слово, послушайте", "Sayt ishlashi uchun brauzerda JavaScript yoqilgan boʻlishi kerak.": "Для работы сайта включите JavaScript.",
  };
  const MANNER = { samimiy: "тепло", quvnoq: "весело", hamdard: "с сочувствием", xotirjam: "спокойно", diktovka: "под запись", ishontiruvchi: "убедительно", chaqqon: "быстро", jiddiy: "серьёзно", taskin: "успокаивая", "oʻylanib": "задумчиво" };
  const many = (n, one, few, lots) => { const a = Math.abs(Number(String(n).replace(/\s/g, ""))) || 0, t = a % 100, u = a % 10; return t > 10 && t < 20 ? lots : u === 1 ? one : u > 1 && u < 5 ? few : lots; };
  const sec = (n) => `${n} ${many(n, "секунда", "секунды", "секунд")}`, min = (n) => `${n} ${many(n, "минута", "минуты", "минут")}`;
  const through = (s) => s.replace("минута", "минуту").replace("секунда", "секунду");
  const phrases = (n) => `${n} ${many(n, "фраза", "фразы", "фраз")}`, chars = (n) => `${n} ${many(n, "символ", "символа", "символов")}`;
  /* Ichida son yoki nom bor yozuvlar. t - ichki boʻlagini tarjima qiladi */
  const RULES = [
    [/^(.+): tinglash$/, (m, t) => `${t(m[1])}: слушать`], [/^(.+): toʻxtatish$/, (m, t) => `${t(m[1])}: остановить`], [/^(.+): namunani tinglash$/, (m, t) => `${t(m[1])}: послушать пример`],
    [/^(.+): sevimli$/, (m, t) => `${t(m[1])}: в избранное`], [/^(.+): namunasi yoʻq$/, (m, t) => `${t(m[1])}: примера нет`], [/^(.+): oʻchirish$/, (m) => `${m[1]}: удалить`], [/^(.+): amallar$/, (m) => `${m[1]}: действия`],
    [/^(.+): boshqacha oʻqitish$/, (m) => `${m[1]}: читать иначе`], [/^(.+): ovozi (.+), almashtirish$/, (m, t) => `${m[1]}: голос ${t(m[2])}, сменить`], [/^(.+): bu tizimda yoʻq$/, (m, t) => `${t(m[1])}: нет в этой системе`],
    [/^(Operator|Yordamchi|Rasmiy) (\S+)$/, (m, t) => (MANNER[m[2]] ? `${t(m[1])}: ${MANNER[m[2]]}` : null)],
    [/^(.+) \(effekt\)$/, (m, t) => `${t(m[1])} (эффект)`], [/^(.+) \((\d+)\)$/, (m, t) => (RU[m[1]] ? `${t(m[1])} (${m[2]})` : null)],
    [/^Umumiy: (.+)$/, (m, t) => `Общий: ${m[1] === "oddiy" ? "обычный" : t(m[1])}`],
    [/^Lotin yoki kirill, (.+) belgigacha$/, (m) => `Латиница или кириллица, до ${m[1]} символов`], [/^([\d\s]+) belgi\. Koʻpi bilan ([\d\s]+) belgi boʻlsin\.$/, (m) => `${chars(m[1])}. Можно не больше ${m[2]}.`],
    [/^([\d\s]+) belgi, taxminan (.+)$/, (m, t) => `${chars(m[1])}, примерно ${t(m[2])}`], [/^([\d\s]+) belgi, ([\d,.]+) soniyaga sigʻdiriladi$/, (m) => `${chars(m[1])}, уложим в ${m[2]} с`], [/^([\d\s]+) belgi$/, (m) => chars(m[1])],
    [/^(\d+) soniya$/, (m) => sec(m[1])], [/^(\d+) daqiqa$/, (m) => min(m[1])], [/^(\d+) daqiqa (\d+) soniya$/, (m) => `${min(m[1])} ${sec(m[2])}`],
    [/^(\d+) ta ovoz$/, (m) => `${m[1]} ${many(m[1], "голос", "голоса", "голосов")}`], [/^bugun (\d\d:\d\d)$/, (m) => `сегодня ${m[1]}`], [/^kecha (\d\d:\d\d)$/, (m) => `вчера ${m[1]}`],
    [/^Butun matn «(.+)» uslubida oʻqiladi\. Ovozning oʻzi oʻsha qoladi\.$/, (m, t) => `Весь текст прозвучит в стиле «${t(m[1])}». Сам голос останется прежним.`], [/^(\S+) bitta uslubda oʻqiydi\. Uslub kerak .+$/, (m) => `${m[1]} читает в одном стиле. Если нужен стиль, выберите F1 или M1.`],
    [/^Yana ([\d\s]+) ta audio bor: koʻrsatish$/, (m) => `Показать ещё аудио: ${m[1]}`],
    [/^(\d+)-variant$/, (m) => `вариант ${m[1]}`], [/^Oldingi (\d+) ta varianti$/, (m) => `Ещё варианты: ${m[1]}`], [/^Yana (\d+) ta gapni koʻrsatish$/, (m) => `Показать ещё: ${phrases(m[1])}`],
    [/^Har bir audio (\d+) kun saqlanadi va (.+)$/, (m) => `Каждое аудио хранится ${m[1]} ${many(m[1], "день", "дня", "дней")} ${m[2].startsWith("shu") ? "на этом компьютере" : "и видно только в этом браузере"}.`],
    [/^Qoʻyilgan kalitlar: (\d+) ta \((.+)\)\. .+$/, (m) => `Ключей: ${m[1]} (${m[2]}). Новый заменит старые.`], [/^Kalitga oʻxshamaydi: «(.+)»\. .+$/, (m) => `Не похоже на ключ: «${m[1]}». Скопируйте его целиком из Google AI Studio.`],
    [/^Tailscale manzilni yoqmadi: (.+)$/, (m) => `Tailscale не включил адрес: ${m[1]}`],
    [/^«(.+)» qatorida (.+)\. Eshitib koʻring, .+$/, (m, t) => `Фраза «${m[1]}»: ${m[2].split(", ").map((x) => t(x)).join(", ")}. Послушайте, при необходимости нажмите круглую стрелку рядом.`], [/^«(.+)» aniq eshitilmadi$/, (m) => `«${m[1]}» плохо слышно`],
    [/^Navbatda: (\d+)-oʻrin$/, (m) => `В очереди: ${m[1]}-е место`], [/^Oʻqilyapti, (\d+)%$/, (m) => `Читаем, ${m[1]}%`],
    [/^(Matn|Sozlama) oʻzgardi, bu audio esa eskisi\. .+$/, (m) => `${m[1] === "Matn" ? "Текст изменился" : "Настройки изменились"}, а аудио прежнее. Нажмите «Озвучить», чтобы обновить.`],
    [/^Qanday oʻqiladi: (\d+) ta son va qisqartma$/, (m) => `Как прочитается: числа и сокращения, ${m[1]}`],
    [/^Qanday oʻqiladi: (\d+) ta soʻz va son$/, (m) => `Как прочитается: слова и числа, ${m[1]}`],
    [/^(pastroq|balandroq), ([−+]\d+) dB$/, (m) => `${m[1] === "pastroq" ? "тише" : "громче"}, ${m[2]} дБ`],
    [/^(pastroq|balandroq|yoʻgʻonroq|ingichkaroq), (.+)$/, (m) => `${{ pastroq: "ниже", balandroq: "выше", "yoʻgʻonroq": "ниже", ingichkaroq: "тоньше" }[m[1]]}, ${m[2]}`],
    [/^«(.+)» uslubi qoʻyildi\.(?: (.+))?$/, (m, t) => `Стиль «${t(m[1])}» включён.${m[2] ? ` ${t(m[2])}` : ""}`], [/^«(.+)» saqlandi\.$/, (m) => `«${m[1]}» сохранён.`], [/^«(.+)» shu brauzerda saqlandi\.$/, (m) => `«${m[1]}» сохранён в этом браузере.`], [/^(.+) ovozida ton effekti yoʻq: F1 yoki M1 ni tanlang\.$/, (m) => `У голоса ${m[1]} нет эффекта тона: выберите F1 или M1.`],
    [/^(.+ ochildi\.) (Google|Gapiring) hozir ishlamaydi: (.+) ovozi qoldi\.$/, (m, t) => `${t(m[1])} ${m[2]} сейчас недоступен: остался голос ${t(m[3])}.`],
    [/^«(.+)» ochildi\.$/, (m) => `«${m[1]}» открыт.`],
    [/^«(.+)» loyihasi oʻchirilsinmi\? .+$/, (m) => `Удалить проект «${m[1]}»? Аудио из него останутся.`],
    [/^(.+)\. ([\d\s]+) MB, ishlaganda ([\d\s]+) MB xotira\.$/, (m, t) => `${t(m[1])}. ${m[2]} МБ, при работе ${m[3]} МБ памяти.`], [/^Yuklab olish, ([\d\s]+) MB$/, (m) => `Скачать, ${m[1]} МБ`],
    [/^Quloq yuklab olinyapti: (\d+)%$/, (m) => `Слух загружается: ${m[1]}%`], [/^(Model .+ adashtiradi\. )?«Quloq» har bir gapni eshitib tekshiradi: .+, ([\d\s]+) MB\.$/, (m) => `${m[1] ? "Модель иногда ошибается и в них. " : ""}«Слух» прослушивает каждую фразу: если слово искажено или число звучит иначе, перечитывает её. Скачивается один раз, ${m[2]} МБ.`],
    [/^Gapiring modeli yuklab olinyapti: (\d+)%$/, (m) => `Модель Gapiring загружается: ${m[1]}%`], [/^Saida ovozi yuklab olinyapti: (\d+)%$/, (m) => `Голос Saida загружается: ${m[1]}%`], [/^Bu bir marta, ([\d\s]+) MB\. .+$/, (m) => `Это один раз, ${m[1]} МБ. Потом работает и без интернета, ваш текст не уходит с компьютера.`],
    [/^Gapiring modelini bir marta yuklab olish kerak: ([\d\s]+) MB\.$/, (m) => `Модель Gapiring нужно один раз скачать: ${m[1]} МБ.`], [/^Bu modelni bir marta yuklab olish kerak: ([\d\s]+) MB\.$/, (m) => `Эту модель нужно один раз скачать: ${m[1]} МБ.`],
    [/^Saida ovozini bir marta yuklab olish kerak: ([\d\s]+) MB\.$/, (m) => `Голос Saida нужно один раз скачать: ${m[1]} МБ.`], [/^Bu ovozni bir marta yuklab olish kerak: ([\d\s]+) MB\.$/, (m) => `Этот голос нужно один раз скачать: ${m[1]} МБ.`],
    [/^Matn ([\d\s]+) belgi, koʻpi bilan ([\d\s]+) belgi boʻlsin\. .+$/, (m) => `В тексте ${chars(m[1])}, можно не больше ${m[2]}. Озвучьте его по частям.`],
    [/^Ovoz tayyor, (.+)$/, (m, t) => `Аудио готово, ${t(m[1])}`], [/^Server yangilandi\. (\d+) ta gap tayyor: .+$/, (m) => `Сервер обновился. Готово: ${phrases(m[1])}. Нажмите «Озвучить», чтобы продолжить с этого места.`],
    [/^Toʻxtatildi\. Tayyor boʻlgan (\d+) ta gap saqlandi\.$/, (m) => `Остановлено. Сохранено: ${phrases(m[1])}.`], [/^(.+) (\d+) ta gap tayyor, davom ettirsangiz qayta oʻqilmaydi\.$/, (m, t) => `${t(m[1])} Готово: ${phrases(m[2])}, при продолжении они не читаются заново.`],
    [/^(\d+) ta ovoz: yoshlar, .+$/, (m) => `${m[1]} ${many(m[1], "голос", "голоса", "голосов")}: молодые, дети, дубляж`],
    [/^(\d+) ta ovoz: diktorlar, .+$/, (m) => `${m[1]} ${many(m[1], "голос", "голоса", "голосов")}: дикторы, дети, дубляж`],
    [/^(.+): bugungi limiti tugadi, yangisi soat (\S+) da ochiladi\. .+$/, (m, t) => `${t(m[1])}: дневной лимит закончился, новый откроется в ${m[2]}. Пока выберите другой голос.`],
    [/^«(.+)» ovozining bugungi limiti tugadi\. Yangi limit soat (\S+) da ochiladi\. .+$/, (m, t) => `Дневной лимит голоса «${t(m[1])}» закончился. Новый откроется в ${m[2]}. Пока выберите другой голос.`],
    [/^(.+ ochildi\.) (.+ hozir yoʻq, oʻrniga boshqasi qoʻyildi\.)$/, (m, t) => `${t(m[1])} ${t(m[2])}`],
    [/^(.+): hozir ishlamayapti$/, (m, t) => `${t(m[1])}: сейчас не работает`],
    [/^«(.+)» ovozi hozir ishlamayapti\. Boshqa ovozni tanlang\.$/, (m, t) => `Голос «${t(m[1])}» сейчас не работает. Выберите другой голос.`],
    [/^Bugungi limit (?:tugadi|tugagan)\. Yangi limit soat (\S+) da ochiladi\.$/, (m) => `Дневной лимит закончился. Новый откроется в ${m[1]}.`], [/^Google limiti tugadi\. (\d+) daqiqadan keyin qayta bosing\.$/, (m) => `Лимит Google закончился. Нажмите ещё раз через ${through(min(m[1]))}.`],
    [/^(?:Taxminan (.+)da tayyor boʻladi|Yana biroz qoldi)\. Sahifani .+$/, (m, t) => `${m[1] ? `Будет готово примерно через ${through(t(m[1]))}.` : "Осталось немного."} Страницу можно закрыть, работа продолжится.`],
    [/^«(.+)» toifasida haqiqiy ovoz hali yoʻq: .+$/, (m, t) => `Настоящего голоса «${t(m[1])}» пока нет: в этой системе только F1, M1 и Saida, их возраст официально не указан.`], [/^«(.+)» toifasiga aniq mos keladigan ovoz yoʻq: .+$/, (m, t) => `Точного голоса «${t(m[1])}» нет: Google не указывает возраст голосов.`],
    [/^Gapiring hali ishlamaydi: (.+)\. Oʻrnatish buyrugʻini qayta ishga tushiring\.$/, (m) => `Gapiring пока не работает (${m[1]}). Запустите команду установки ещё раз.`], [/^Gapiring hali sozlanmagan: (.+)\.$/, (m) => `Gapiring ещё не настроен (${m[1]}).`],
    [/^Model yuklab olinyapti: (\d+)%\. .+$/, (m) => `Модель загружается: ${m[1]}%. Как закончится, можно озвучивать.`], [/^«(.+)» modeli hali yuklab olinmagan \((\d+) MB\)\. .+$/, (m, t) => `Модель «${t(m[1])}» ещё не скачана (${m[2]} МБ). Скачайте её один раз.`],
    [/^Gapiringda «(.+)» uslubi yoʻq\. .+$/, (m, t) => `В Gapiring нет стиля «${t(m[1])}». Выберите другой или перейдите на голос Google.`], [/^Matn juda uzun: ([\d\s,]+) belgi\. Koʻpi bilan ([\d\s,]+) belgi boʻlsin\.$/, (m) => `Текст слишком длинный: ${m[1]} символов. Можно не больше ${m[2]}.`],
    [/^WAV (\d+) daqiqagacha .+$/, (m) => `WAV доступен для аудио до ${m[1]} минут. Скачайте MP3.`], [/^Alohida trek (\d+) daqiqagacha .+$/, (m) => `Отдельная дорожка доступна для аудио до ${m[1]} минут. Скачайте MP3.`], [/^Kutilmagan xato yuz berdi\. Qayta bosing\. Xato kodi: (.+)$/, (m) => `Неожиданная ошибка. Нажмите ещё раз. Код: ${m[1]}`], [/^Serverda xato yuz berdi \((\d+)\)\. .+$/, (m) => `Ошибка на сервере (${m[1]}). Попробуйте ещё раз.`],
    [/^Diskda joy yetmaydi: model uchun yana (\d+) MB boʻshating\.$/, (m) => `Не хватает места на диске: освободите ещё ${m[1]} МБ для модели.`], [/^Model saqlanadigan sayt javob bermadi \((.+)\)\. .+$/, (m) => `Сайт с моделью не ответил (${m[1]}). Нажмите ещё раз чуть позже.`],
    [/^([\d,.]+) soniya soʻralgan edi, ([\d,.]+) soniya chiqdi\. .*$/, (m) => `Просили ${m[1]} с, получилось ${m[2]} с.`], [/^(\d+)% Oʻzbek Ovoz$/, (m) => m[0]],
  ];
  const missing = new Set(), texts = new WeakMap(), attrs = new WeakMap(), NAMES = ["aria-label", "title", "placeholder", "aria-valuetext", "alt", "label"];
  let lang = "uz";

  /* Butun yozuv, qoida, keyin vergul bilan ajratilgan boʻlaklar: «ayol, tiniq, tabiiy» */
  function find(s, deep = true) {
    if (RU[s] !== undefined) return RU[s];
    for (const [re, to] of RULES) { const m = re.exec(s); if (m) { const got = to(m, (x) => find(x) ?? x); if (got) return got; } }
    if (deep && s.includes(", ")) {
      const parts = s.split(", "), got = parts.map((p) => find(p, false));
      if (got.some((g) => g !== null)) { parts.forEach((p, i) => { if (got[i] === null) note(p); }); return parts.map((p, i) => got[i] ?? p).join(", "); }
    }
    return null;
  }
  /* Nomlar, raqamlar va belgilar tarjima talab qilmaydi */
  function note(s) { if (/\p{L}{2,}/u.test(s) && !/^(?:[A-Z][a-z]*(?: [A-Z][a-z0-9]*)*|[A-Z]\d|[A-Z ]+\d*|CC.BY.*|an adaptation of|, (?:MIT|Apache-2\.0)\.|Silero v5|uzinfocom-edu-ai .*|Gapiring .*|Kyutai .*|Gemini TTS|\[.*\]|.*\.(?:md|mp3|docx))$/.test(s)) missing.add(s); }
  function say(uz) {
    if (lang === "uz" || !uz) return uz;
    const s = uz.replace(/\s+/g, " ").trim();
    if (!s) return uz;
    const got = find(s);
    if (got === null) { note(s); return uz; }
    return (/^[.,!?]/.test(got) ? "" : uz.match(/^\s*/)[0]) + got + uz.match(/\s*$/)[0];
  }
  const OUT = 'script, style, noscript, [translate="no"]', skip = (el) => !el || Boolean(el.closest(OUT));
  function text(n) {
    if (n.parentElement.tagName === "TEXTAREA") return;                          // yozilgan matnga tegilmaydi
    const was = texts.get(n), now = n.data;
    if (was && now === was.shown && was.lang === lang) return;
    const uz = was && now === was.shown ? was.uz : now;                       // kod yozgan yangi matn asl hisoblanadi
    const shown = say(uz);
    texts.set(n, { uz, shown, lang });
    if (shown !== now) n.data = shown;
  }
  function attributes(el) {
    const all = attrs.get(el) || {};
    for (const a of NAMES) {
      const now = el.getAttribute(a);
      if (now === null) continue;
      const was = all[a], uz = was && now === was.shown ? was.uz : now, shown = say(uz);
      all[a] = { uz, shown };
      if (shown !== now) el.setAttribute(a, shown);
    }
    attrs.set(el, all);
  }
  function walk(root) {
    if (root.nodeType === 3) { if (!skip(root.parentElement)) text(root); return; }
    if (root.nodeType !== 1 || skip(root)) return;
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT, { acceptNode: (n) => (n.nodeType === 1 && n.matches(OUT) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT) });
    attributes(root);
    while (w.nextNode()) { if (w.currentNode.nodeType === 3) text(w.currentNode); else attributes(w.currentNode); }
  }
  const watch = new MutationObserver((list) => {
    if (lang === "uz") return;
    for (const m of list) {
      if (m.type === "childList") m.addedNodes.forEach(walk);
      else if (m.type === "characterData") { if (!skip(m.target.parentElement)) text(m.target); }
      else if (!skip(m.target)) attributes(m.target);
    }
  });
  function set(next) {
    lang = next === "ru" ? "ru" : "uz";
    document.documentElement.lang = lang;
    document.querySelectorAll("[data-lang]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === lang)));
    walk(document.body);
    document.dispatchEvent(new Event("til"));                    // tarjimani oʻzi yozadigan joylar qayta chiziladi
    const title = document.querySelector("title");
    if (title && title.firstChild) text(title.firstChild);
  }
  /* Tanlov shu brauzerda saqlanadi; xotira yopiq boʻlsa (maxfiy oyna) sahifa oʻzbekcha ochilaveradi */
  function saved(next) { try { if (next) localStorage.setItem("ovoz.til", next); return localStorage.getItem("ovoz.til"); } catch (e) { return null; } }
  function start() {
    watch.observe(document.documentElement, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: NAMES });
    document.addEventListener("click", (e) => { const b = e.target.closest("[data-lang]"); if (b && b.dataset.lang !== lang) { set(b.dataset.lang); saved(lang); const other = document.querySelector(`[data-lang]:not([data-lang="${lang}"])`); if (other && other.offsetParent) other.focus({ preventScroll: true }); } });
    if (saved() === "ru") set("ru");
  }
  start();
  return { say, set, missing, get lang() { return lang; } };
})();
