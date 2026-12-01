#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
proverka.py - замер машинного почерка в русском тексте.

Ничего не правит. Печатает, что нашлось, с цитатами и номерами строк, и итог:
ЧИСТО (код выхода 0) или ПРАВИТЬ (код 1). Ошибка чтения - код 3.

Запуск:
  python3 proverka.py ТЕКСТ.md                      письменный текст: статья, письмо, страница
  python3 proverka.py ТЕКСТ.md --vid post           пост в мессенджере или соцсети
  python3 proverka.py ТЕКСТ.md --vid rech           речь: сценарий ролика, текст под суфлёр
  python3 proverka.py ТЕКСТ.md --vid slaidy         слайды, карточки, заголовки: поблочно, допуск ноль
  python3 proverka.py ТЕКСТ.md --pasport ПАСПОРТ.json   дополнительно сверить ритм с автором
  python3 proverka.py ТЕКСТ.md --json               вывод для программ

Что считается. Живой человек пишет и говорит криво: предложения разной длины,
мысль иногда спотыкается, одно и то же называется одним словом. Нейросеть пишет
гладко и симметрично: разворот «не А, а Б», пары одинаковых зачинов, короткий
чеканный вывод в конце каждого абзаца, слова-пустышки вроде «подход» и
«уровень». Программа меряет плотность таких мест на 1000 слов и сравнивает с
порогами. Пороги сняты с живой речи и живых текстов: у живого автора
разворотов «не А, а Б» около нуля на тысячу слов.

Чего программа не видит (это делает чтение глазами и вслух): кальки с
английского, выдуманные термины, неверные предлоги, смешанные метафоры, фразы,
которые грамматически верны, но так никто не говорит. Чистый результат здесь
не доказывает, что текст живой. Грязный - доказывает, что он машинный.

Нужен Python 3.8 или новее, сторонних библиотек нет.
"""
import sys
import re
import json
import argparse
import statistics

# ─────────────────────────── пороги по видам текста ───────────────────────────
# Для каждой оси: сколько допускается. «max» - штук на весь текст, «k» - штук
# на 1000 слов. Если заданы оба, допуск = большее из двух (короткому тексту
# хватает «max», длинному - плотности). None - ось не проверяется в этом виде.

PROFILES = {
    "tekst": {
        "antitezy": {"max": 1, "k": 1.5},
        "razvorot": {"max": 0},
        "smysl_antitezy": {"max": 1, "k": 2.0},
        "parallel": {"max": 1, "k": 3.0},
        "ritorika": {"max": 0, "k": 1.0},
        "obryvki": {"max": 1, "k": 3.0},
        "odinochnye": {"max": 0},
        "troyki": {"max": 1},
        "parazity": {"k": 15.0},
        "abstrakcii": {"max": 1, "k": 2.0},
        "slogany": {"max": 0, "k": 0.3},
        "literatura": {"max": 0},
        "kancelyarit": {"max": 0, "k": 1.0},
        "shtampy": {"max": 1, "k": 2.0},
        "kryuchki": {"max": 3},
        "superlativy": {"max": 3},
        "uchitel": {"max": 0},
        "shablony": {"max": 0},
        "zavereniya": {"max": 0},
        "davlenie": {"max": 0},
        "vopros_zatychka": {"max": 1},
        "tire": {"max": 0},
        "nevidimye": {"max": 0},
        "stakkato": {"max": 2, "k": 4.0},
        "spiski_zhirnye": {"max": 3},
    },
    "post": None,  # заполняется ниже: письменный текст с послаблениями для коротких абзацев
    "rech": {
        "antitezy": {"max": 1, "k": 2.0},
        "razvorot": {"max": 0},
        "smysl_antitezy": {"max": 1, "k": 2.5},
        "parallel": {"max": 1, "k": 3.0},
        "ritorika": {"max": 1, "k": 1.5},
        "obryvki": {"max": 2, "k": 6.0},
        "odinochnye": {"max": 1},
        "troyki": {"max": 1},
        "parazity": {"k": 22.0},
        "abstrakcii": {"max": 1, "k": 2.0},
        "slogany": {"max": 0, "k": 0.3},
        "literatura": {"max": 0},
        "kancelyarit": {"max": 0, "k": 0.5},
        "shtampy": {"max": 0, "k": 1.5},
        "kryuchki": {"max": 1},
        "superlativy": {"max": 2},
        "uchitel": {"max": 0},
        "shablony": {"max": 0},
        "zavereniya": {"max": 0},
        "davlenie": {"max": 0},
        "vopros_zatychka": {"max": 2},
        "tire": {"max": 0},
        "nevidimye": {"max": 0},
        "stakkato": {"max": 3},
        "spiski_zhirnye": None,
    },
}

# Пост в мессенджере: те же запреты, что у письменного текста, но короткие
# абзацы и рубленые строки здесь норма жанра, поэтому ритм мягче.
PROFILES["post"] = dict(PROFILES["tekst"])
PROFILES["post"].update({
    "obryvki": {"max": 2, "k": 5.0},
    "stakkato": {"max": 3, "k": 6.0},
    "parazity": {"k": 20.0},
    "spiski_zhirnye": {"max": 4},
})

# Поблочный вид (слайды, карточки, заголовки): в каждом блоке допуск ноль по осям,
# которые зал или читатель видит во весь экран.
SLIDE_ZERO_AXES = [
    "antitezy", "razvorot", "smysl_antitezy", "parallel", "slogany",
    "abstrakcii", "literatura", "shablony", "zavereniya", "davlenie",
    "shtampy", "odinochnye", "tire", "nevidimye", "kryuchki",
]

# Ритм: целевые значения по видам.
RHYTHM = {
    "tekst": {"cv_min": 0.40, "short_final_max": 35},
    "post": {"cv_min": 0.35, "short_final_max": None},
    "rech": {"cv_min": 0.35, "short_final_max": 45},
}

AXIS_TITLES = {
    "antitezy": "развороты «не А, а Б» / «А, а не Б» / «ты не А, ты Б»",
    "razvorot": "«Это не А. Это Б» через точку (допуск ноль всегда)",
    "smysl_antitezy": "смысловые развороты: «вместо», «не просто…, а», «на деле», «из А в Б»",
    "parallel": "пары предложений с одинаковым зачином, «Один… Другой…»",
    "ritorika": "риторические крючки: «понимаешь, да?», «представь себе»",
    "obryvki": "чеканные обрывки в 1-2 слова без глагола",
    "odinochnye": "одиночные слова через точку подряд («Просто. Быстро. Дёшево.»)",
    "troyki": "симметричные тройки с одинаковым окончанием",
    "parazity": "слова-паразиты (вот, ну, просто, реально, типа…)",
    "abstrakcii": "пустые слова: подход, уровень, ценность, экосистема…",
    "slogany": "развязка-слоган вместо причины («Разница в…», «Всё дело в…»)",
    "literatura": "литературные обороты: «эпоха закончилась», «в мире, где»",
    "kancelyarit": "канцелярит и связки сочинения: «однако», «таким образом»",
    "shtampy": "штампы нейросетей: «является», «позволяет», «ключевой»",
    "kryuchki": "крючки-двоеточия: «Главное:», «Хорошая новость:»",
    "superlativy": "анонс важности в начале фразы: «Самое важное…»",
    "uchitel": "учительский и безличный тон: «давайте разберём», «ты узнаешь»",
    "shablony": "шаблонные зачины и концовки: «Сегодня поговорим», «Спасибо за внимание»",
    "zavereniya": "заверения в честности: «без прикрас», «честно говоря»",
    "davlenie": "давление и приманки: «успей», «гарантирую», «секрет»",
    "vopros_zatychka": "вопрос-затычка: «Почему? Потому что…»",
    "tire": "длинное тире «—» и короткое «–» вместо дефиса",
    "nevidimye": "невидимые символы (нулевой ширины, мягкий перенос)",
    "stakkato": "три и больше коротких предложения подряд",
    "spiski_zhirnye": "списки «**Термин:** пояснение» вместо живого текста",
}

# ─────────────────────────── словари ───────────────────────────

CONNECTOR_STARTS = {
    "и", "а", "но", "ну", "вот", "да", "нет", "так", "это", "я", "ты", "мы", "вы",
    "он", "она", "оно", "они", "потому", "что", "значит", "короче", "то", "тут",
    "там", "если", "когда", "ещё", "еще", "или", "уже", "вон", "в", "на", "с",
    "по", "за", "из", "к", "у", "о", "об", "от", "до", "не", "же", "бы",
    "как", "все", "всё", "его", "её", "их", "мне", "меня", "тебе", "тебя",
}

SPOKEN_INTERJECTIONS = {
    "стоп", "окей", "ок", "погнали", "серьёзно", "серьезно", "всё", "все", "ну",
    "вот", "да", "нет", "понятно", "смотри", "слушай", "короче", "значит",
    "поехали", "давай", "ясно", "именно", "точно", "ага", "и всё", "а зря",
    "вот так", "вот и всё", "кстати", "первое", "второе", "третье", "итак",
    "наоборот", "ну вот", "так что", "и да", "а нет", "то есть", "спасибо",
    "привет", "ладно", "хорошо", "отлично", "класс", "бывает", "увы", "жаль",
    "готово", "всё готово", "все готово", "проверено", "работает", "получилось",
}

PARASITES = [
    r"вот", r"ну", r"там", r"вообще", r"прям", r"прямо", r"просто",
    r"реально", r"типа", r"как бы", r"короче", r"значит", r"ваще",
    r"собственно", r"так сказать", r"это самое", r"в общем", r"по сути",
    r"как говорится", r"в принципе", r"буквально",
]

RHETORICAL = [
    r"понимаеш[ьъ]?,?\s*да\b", r"чувствуеш[ьъ]?\s+разниц", r"знаеш[ьъ]?,?\s*что\s*\?",
    r"улавливаеш[ьъ]?", r"согласис[ьъ]", r"представь(?:те)?\s+себе", r"вдумайт?е?с[ья]",
    r"замечаеш[ьъ]?,?\s*да", r"а\s+теперь\s+представь", r"задумайся",
    r"угадай", r"спойлер\s*:", r"звучит\s+знакомо\s*\?", r"знакомо\s*\?",
    r"как\s+думаешь\s*\?", r"сюрприз\s*:", r"звучит\s+как\s+[а-яё]+\s*\?", r"как\s+вам\s+такое\s*\?",
]

ABSTRACT_TERMS = [
    r"подход[аеуом]*", r"уровень(?!\s*(?:\d|ноль|один|два|три|четыре|пять))", r"уровн[еяию]м?(?!\s*(?:\d|ноль|один|два|три|четыре|пять))", r"реальност[иьюей]*",
    r"эффективност[иьюей]*", r"ценност[иьюей]*", r"потенциал[аеу]*",
    r"экосистем[аыуе]*", r"синерги[июяей]*", r"инструментари[йяюем]*",
    r"аспект[аеыов]*", r"парадигм[аыуе]*", r"вокруг (?:него|неё|нее|них|этого)",
    r"в рамках", r"с точки зрения", r"на новый уровень", r"по-настоящему",
    r"как надо", r"как следует", r"полноценн[оаыеуй]+", r"грамотн[оаыеуй]+",
    r"системн[оаыеуй]+", r"осознанн[оаыеуй]+", r"качественн[оаыеуй]+",
    r"держит уровень", r"у всех разн[оаыеый]+", r"трансформаци[яиюей]+",
    r"масштабировани[еяю]", r"вектор[аеу]?", r"контекст[аеу]? бизнеса",
]

SLOGAN_OPENERS = [
    r"разниц[аеуы]\s+(?:в|делает|делают)", r"разницу\s+(?:делает|делают|создаёт|создают)",
    r"отличается\s+(?:то|лишь|только)", r"(?:всё\s+)?дело\s+(?:в|не\s+в)",
    r"секрет\s+(?:в|прост)", r"(?:вопрос|суть)\s+(?:в|лишь\s+в|только\s+в)",
    r"главное\s*[-:—]\s*это", r"именно\s+(?:это|в\s+этом)", r"вот\s+в\s+ч[её]м",
    r"в\s+этом\s+(?:и\s+)?(?:весь\s+)?(?:смысл|секрет|суть)",
    r"так\s+(?:это\s+)?и\s+работает", r"вот\s+и\s+весь\s+секрет", r"именно\s+(?:здесь|тут)",
]

LITERARY = [
    r"эпох[аиыу]\s+\S+\s+(?:закончил|прошл|ушл)", r"в\s+мире,?\s+где",
    r"настоящая\s+революция", r"эра\s+\S+\s+(?:ушла|закончилась|наступила)",
    r"настала\s+эра", r"наступила\s+эра", r"гряд[её]т\s+время",
    r"мы\s+стоим\s+на\s+пороге", r"новая\s+грамотность", r"правила\s+игры\s+изменились",
    r"меняет\s+правила\s+игры", r"игра\s+изменилась", r"будущее\s+уже\s+(?:здесь|наступило)",
    r"будущее\s+за\s+теми", r"в\s+современном\s+мире", r"в\s+эпоху\s+\S+",
    r"новые\s+горизонты", r"открывает\s+(?:новые\s+)?двери", r"магия\s+(?:происходит|случается)",
    r"(?:это|вот)\s+и\s+есть\s+\S+", r"кто\s+понял\s*[-—,]", r"мир\s+уже\s+не\s+будет\s+прежним",
    r"точка\s+невозврата", r"тихая\s+революция", r"стирает\s+границы",
]

CLERICAL = [
    r"однако", r"таким\s+образом", r"важно\s+отметить", r"стоит\s+(?:отметить|сказать|подчеркнуть)",
    r"следует\s+(?:понимать|отметить|помнить|учитывать)", r"необходимо\s+(?:учитывать|отметить|понимать)",
    r"как\s+было\s+сказано\s+выше", r"вышеупомянут", r"также\s+стоит", r"при\s+этом\s+важно",
    r"более\s+того", r"кроме\s+того", r"помимо\s+этого", r"в\s+свою\s+очередь",
    r"в\s+заключени[еи]", r"подводя\s+итог", r"подвед[её]м\s+итог", r"резюмируя",
    r"в\s+целом", r"в\s+конечном\s+(?:итоге|счёте|счете)", r"исходя\s+из\s+(?:этого|вышесказанного)",
    r"вместе\s+с\s+тем", r"тем\s+не\s+менее", r"следовательно", r"в\s+связи\s+с\s+(?:этим|тем)",
    r"во-первых[^.!?]*[.!?][^.!?]*во-вторых",
]

AI_CLICHES = [
    r"являе?тся", r"являются", r"представляет\s+собой", r"позволяет", r"позволяют",
    r"осуществля\w*", r"данн(?:ый|ая|ое|ого|ой|ому|ом|ую)(?![а-яё])", r"на\s+сегодняшний\s+день",
    r"неотъемлем\w*", r"игра(?:ет|ют)\s+(?:ключевую|важную|решающую)\s+роль",
    r"широк(?:ий|ого|ому|ом)\s+спектр", r"ключев(?:ой|ая|ое|ые|ого|ую|ым|ых)",
    r"уникальн\w*", r"инновацион\w*", r"оптимизир\w*", r"погрузи(?:ться|мся)",
    r"раскры(?:ть|вает|вают|вается|ваются)\s+(?:свой\s+|весь\s+)?потенциал", r"весь\s+потенциал", r"открывает\s+(?:новые\s+)?возможност",
    r"стремительн\w*", r"беспрецедентн\w*", r"по-настоящему", r"впечатляющ\w*",
    r"невероятн\w*", r"мощн(?:ый|ая|ое|ые|ого|ым)\s+инструмент", r"в\s+конце\s+дня",
    r"по\s+бумагам", r"сделать\s+разницу", r"делает\s+разницу", r"на\s+ежедневной\s+основе",
    r"на\s+регулярной\s+основе", r"вызов(?:ы|ом|ами)?\s+(?:для|перед)", r"бесшовн\w*",
    r"надёжн(?:ый|ого)\s+партн[её]р", r"решени[ея]\s+под\s+ключ", r"с\s+л[её]гкостью",
    r"в\s+два\s+счёта", r"проще\s+простого", r"в\s+мгновение\s+ока",
]

HOOK_WORDS = (
    r"главное|самое\s+(?:главное|важное|интересное|мощное|сложное|приятное|неприятное|ценное|полезное|смешное)"
    r"|ключевой\s+момент|важн(?:ая|ый)\s+(?:деталь|момент|нюанс)|хорошая\s+новость|плохая\s+новость"
    r"|суть|фишка|секрет|нюанс|итог|вывод|правило|совет|лайфхак|полезная\s+мелочь|отдельная\s+история"
    r"|важное\s+уточнение|оговорка|парадокс|ирония|подвох|загвоздка|проблема\s+в\s+том|мораль"
)
HOOK_COLON = re.compile(r"^[«\"'(\s]*(?:и\s+)?(?:вот\s+)?(?:(?:ещё|еще|одна|один|вторая|второй|третья|третий|главная|главный)\s+)?(?:" + HOOK_WORDS + r")[^.!?\n:]{0,40}:")
HOOK_PHRASES = [
    r"(?:тут|здесь|вот)\s+(?:и\s+)?самое\s+(?:интересное|главное|важное)", r"ради\s+чего\s+вс[её]\s+и\s+затевалось",
    r"вот\s+в\s+ч[её]м\s+суть", r"и\s+тут\s+начинается", r"а\s+теперь\s+самое",
    r"и\s+вот\s+тут", r"и\s+самое\s+(?:мощное|главное|интересное)", r"но\s+есть\s+нюанс",
    r"и\s+это\s+ещё\s+не\s+всё", r"дальше\s+[-—]\s+больше", r"но\s+самое\s+интересное",
]

SUPERLATIVE_OPEN = re.compile(
    r"^[«\"'(\s]*(?:и\s+|но\s+|а\s+)?(?:самы[йейхм]|самая|самое|самые|самую|главны[йехм]|главная|главное"
    r"|ключев(?:ой|ая|ое|ые)|лучше\s+всего|практичнее\s+всего|важнее\s+всего|интереснее\s+всего"
    r"|удивительнее\s+всего|страшнее\s+всего|опаснее\s+всего)\b"
)
SUPERLATIVE_PHRASES = [
    r"означает\s+одно", r"что\s+это\s+значит\s*(?:на\s+практике)?\s*[.?:]", r"дальше\s+начинается",
    r"стоит\s+дороже\s+(?:всей|всего)", r"которые\s+стоит\s+держать\s+в\s+голове",
]

TEACHER = [
    r"давайте\s+(?:разберём|разберем|рассмотрим|посмотрим|поговорим|начн[её]м|попробуем)",
    r"давай\s+(?:разберём|разберем|рассмотрим)", r"важно\s+понимать", r"обрати(?:те)?\s+внимание",
    r"следует\s+помнить", r"ты\s+узнаешь", r"вы\s+узнаете", r"тебе\s+расскажут", r"здесь\s+(?:объяснят|покажут|расскажут)",
    r"рассмотрим\s", r"разбер[её]мся\s+(?:вместе|подробнее|по\s+порядку)", r"как\s+вы\s+уже\s+знаете",
    r"как\s+ты\s+уже\s+знаешь", r"запомни(?:те)?\s*:", r"не\s+забывай(?:те)?\s*,\s*что", r"помни(?:те)?\s*:",
]

TEMPLATES = [
    r"^привет,?\s+друзья", r"^сегодня\s+(?:поговорим|я\s+расскажу|разбер[её]м)", r"в\s+этой\s+статье\s+(?:вы|ты)\s+узна",
    r"^здравствуйте,?\s+дорогие", r"^сегодня\s+я\s+хочу\s+поделиться", r"спасибо\s+за\s+внимание",
    r"подписывай(?:тесь|ся)\s+на\s+(?:канал|меня)", r"жду\s+(?:вас|тебя|ваши|твои)\s+(?:в\s+)?комментари",
    r"до\s+новых\s+встреч", r"и\s+теперь\s+ты\s+понимаешь", r"именно\s+поэтому", r"надеюсь,?\s+(?:это|статья|материал)\s+был",
    r"пишите\s+в\s+комментариях", r"делитесь\s+(?:в\s+)?комментариях", r"ставьте\s+лайк", r"не\s+забудь(?:те)?\s+подписаться",
    r"наконец-то\s+ты\s+наш[её]л", r"в\s+современном\s+(?:быстро\s+)?меняющемся\s+мире",
]

ASSURANCES = [
    r"без\s+прикрас", r"без\s+преувеличени[йя]", r"честно\s+говоря", r"положа\s+руку\s+на\s+сердце",
    r"и\s+это\s+(?:правда|реально)\s+работает", r"не\s+для\s+красного\s+словца", r"серь[её]зно,\s+без\s+шуток",
    r"говорю\s+как\s+есть", r"скажу\s+честно", r"буду\s+честен", r"буду\s+честна", r"если\s+честно",
    r"без\s+воды", r"только\s+факты", r"по-честному", r"проверено\s+на\s+себе",
]

PRESSURE = [
    r"осталось\s+\d+\s+мест", r"цена\s+вырастет", r"успе(?:й|йте)\s", r"пока\s+не\s+поздно",
    r"специально\s+для\s+(?:тебя|вас)", r"секрет\s+(?:миллионер|успеха|богат)", r"гарантиру(?:ю|ем)",
    r"гарантированн\w*\s+(?:результат|доход|заработ)", r"у\s+тебя\s+(?:всё\s+)?получится", r"верю\s+в\s+(?:тебя|вас)",
    r"это\s+меняет\s+вс[её]", r"дорогие\s+друзья", r"солнышки", r"мои\s+дорогие", r"только\s+сегодня",
    r"последний\s+шанс", r"ты\s+(?:должен|обязан)\s+это\s+(?:знать|увидеть)", r"шок", r"сенсаци",
]

SMYSL_ANTI = [
    r"\bвместо\s+того,?\s+чтобы", r"не\s+просто\s+[^,.!?\n]{1,40},\s+а\b", r"не\s+только\s+[^.!?\n]{1,50}\s+но\s+и",
    r"на\s+деле\b", r"казалось\s+бы", r"перестаёт\s+быть\s+[^.!?\n]{1,40}\s+и\s+становится",
    r"перестает\s+быть\s+[^.!?\n]{1,40}\s+и\s+становится", r"из\s+[а-яё]+\s+в\s+[а-яё]+\b(?=[^.!?\n]{0,15}(?:превра|станов|перех))",
    r"превраща(?:ет|ется|ют)\s+[^.!?\n]{1,40}\s+в\s", r"уже\s+не\s+[^.!?\n]{1,30},\s+а\s+",
    r"не\s+столько\s+[^.!?\n]{1,40},\s+сколько",
]

CONTRAST_PAIRS = [
    ("один", "другой"), ("одни", "другие"), ("одному", "другому"), ("одна", "другая"),
    ("кто-то", "кто-то"), ("первый", "второй"), ("первое", "второе"),
    ("раньше", "теперь"), ("раньше", "сейчас"), ("вчера", "сегодня"),
    ("было", "стало"), ("снаружи", "внутри"), ("для", "для"), ("где-то", "где-то"),
]

PRONOUNS = {"я", "ты", "мы", "вы", "он", "она", "оно", "они", "тебе", "тебя",
            "меня", "мне", "нас", "вас", "его", "её", "их", "себя", "себе"}

VERB_END = re.compile(
    r"(ть|ться|ти|чь|ишь|ешь|ёшь|ает|яет|ует|юет|ют|ут|ат|ят|ит|ет|ём|им|ем|"
    r"ишься|ется|ится|ал|ала|ало|али|ял|яла|ил|ила|или|ыл|ыла|ел|ела|нул|нула|ай|ей|и)$"
)

WORD_RE = re.compile(r"[a-zа-яё0-9]+(?:[-'][a-zа-яё0-9]+)*", re.I)

# ─────────────────────────── разбор текста ───────────────────────────


def strip_code(raw):
    """Блоки кода и строчный код не проверяются: там примеры, а не текст автора."""
    out = []
    fence = False
    for line in raw.split("\n"):
        if re.match(r"^\s*(```|~~~)", line):
            fence = not fence
            out.append("")
            continue
        if fence:
            out.append("")
            continue
        out.append(re.sub(r"`[^`\n]+`", "код", line))
    return "\n".join(out)


def strip_markup(line):
    s = re.sub(r"<[^>\n]+>", " ", line)
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"https?://[^\s)\]>»]+?(?=[.,;:!?)»]*(?:\s|$))", "ссылка", s)
    s = s.replace("**", "").replace("__", "")
    s = re.sub(r"(?<![\w*])\*(?!\s)([^*\n]+?)\*(?!\w)", r"\1", s)
    s = re.sub(r"^\s{0,3}>+\s?", "", s)
    s = re.sub(r"^\s*#{1,6}\s*", "", s)
    s = re.sub(r"^\s*(?:[-*+•]|\d+[.)])\s+", "", s)
    s = s.replace("|", " ")
    return s


class Para(object):
    def __init__(self, line_no, lines, kind):
        self.line_no = line_no
        self.raw_lines = lines
        self.kind = kind  # 'text' | 'heading' | 'list' | 'table' | 'quote'
        self.text = " ".join(strip_markup(l).strip() for l in lines).strip()
        self.sentences = split_sentences(self.text) if self.text else []


def split_sentences(text):
    parts = re.split(r"(?<=[.!?…])[\"»)]*\s+(?=[«\"(]*[A-ZА-ЯЁ0-9—–-])", text)
    res = []
    for p in parts:
        p = p.strip()
        if p:
            res.append(p)
    return res


def paragraphs_of(clean):
    lines = clean.split("\n")
    paras = []
    buf = []
    start = 0
    kind = None

    def flush():
        if buf and any(x.strip() for x in buf):
            paras.append(Para(start + 1, list(buf), kind or "text"))

    for i, line in enumerate(lines):
        st = line.strip()
        if not st or re.match(r"^\s*(---+|\*\*\*+|___+)\s*$", st):
            flush()
            buf, kind = [], None
            continue
        if re.match(r"^\s*#{1,6}\s", line):
            flush()
            paras.append(Para(i + 1, [line], "heading"))
            buf, kind = [], None
            continue
        this_kind = "text"
        # продолжение пункта списка, перенесённое на новую строку с отступом
        if not buf and paras and paras[-1].kind == "list" and re.match(r"^\s{2,}\S", line) \
                and not re.match(r"^\s*(?:[-*+•]|\d+[.)])\s+", line):
            last = paras.pop()
            paras.append(Para(last.line_no, last.raw_lines + [line], "list"))
            continue
        if re.match(r"^\s*(?:[-*+•]|\d+[.)])\s+", line):
            this_kind = "list"
        elif st.startswith("|"):
            this_kind = "table"
        elif st.startswith(">"):
            this_kind = "quote"
        if this_kind in ("list", "table"):
            flush()
            paras.append(Para(i + 1, [line], this_kind))
            buf, kind = [], None
            continue
        if not buf:
            start = i
            kind = this_kind
        buf.append(line)
    flush()
    return paras


def words_of(text):
    return WORD_RE.findall(text.lower())


def first_word(sent):
    m = re.match(r"[«»\"'\-—–(\s]*([a-zа-яё]+(?:-[a-zа-яё]+)?)", sent.lower())
    return m.group(1) if m else ""


def snippet(s, a=0, b=None, width=90):
    s = s.replace("\n", " ").strip()
    if b is None:
        return s[:width] + ("…" if len(s) > width else "")
    lo = max(0, a - 35)
    hi = min(len(s), b + 35)
    return ("…" if lo > 0 else "") + s[lo:hi].strip() + ("…" if hi < len(s) else "")


# ─────────────────────────── детекторы ───────────────────────────


class Hits(object):
    def __init__(self):
        self.data = {}

    def add(self, axis, line_no, text):
        self.data.setdefault(axis, []).append((line_no, text))

    def count(self, axis):
        return len(self.data.get(axis, []))


def find_regex(hits, axis, paras, patterns, low_only=True, start_only=False):
    for p in paras:
        if not p.text:
            continue
        low = p.text.lower()
        for pat in patterns:
            rx = re.compile(("^" if start_only else "") + pat, re.I)
            for m in rx.finditer(low):
                hits.add(axis, p.line_no, snippet(p.text, m.start(), m.end()))


def det_antithesis(hits, paras):
    for p in paras:
        low = p.text.lower()
        for m in re.finditer(r"(?<![а-яёa-z])не\s+[^,.!?:;\n]{1,45}?,\s+а\s+(?!не\b)", low):
            hits.add("antitezy", p.line_no, snippet(p.text, m.start(), m.end()))
        for m in re.finditer(r",\s+а\s+не\s+", low):
            hits.add("antitezy", p.line_no, snippet(p.text, m.start(), m.end()))
        for m in re.finditer(r"(?<![а-яё])ты\s+не\s+[^,.!?\n]{1,40},\s+ты\s+", low):
            hits.add("antitezy", p.line_no, snippet(p.text, m.start(), m.end()))
        for s in p.sentences:
            if re.match(r"^[«»\"'\-—–\s]*а\s+не\s+", s.lower()):
                hits.add("antitezy", p.line_no, "начало с «А не…»: " + snippet(s))


def det_razvorot(hits, paras, all_sentences):
    subj = r"(?:это|дело|суть|проблема|вопрос|он|она|оно|они|задача|цель|смысл)"
    rx_inline = re.compile(r"(?<![а-яё])" + subj + r"\s+не\s+(?:в\s+)?[^.,;:!?\n]{1,45}[.,—–-]\s*(?:а\s+)?" + subj + r"\s", re.I)
    for p in paras:
        low = p.text.lower()
        for m in rx_inline.finditer(low):
            hits.add("razvorot", p.line_no, snippet(p.text, m.start(), m.end()))
    for i in range(len(all_sentences) - 1):
        ln1, s1 = all_sentences[i]
        ln2, s2 = all_sentences[i + 1]
        a, b = s1.lower(), s2.lower()
        if re.search(r"(?<![а-яё])(?:это|дело|суть|проблема|вопрос)\s+(?:вовсе\s+|совсем\s+)?не\b", a) and \
                re.match(r"^[«»\"'\-—–\s]*(?:а\s+|и\s+)?(?:это|дело\s+в|суть\s+в|проблема\s+в|вопрос\s+в)\b", b):
            if len(a) < 160:
                hits.add("razvorot", ln1, snippet(s1, width=60) + " || " + snippet(s2, width=60))


def det_parallel(hits, all_sentences):
    for i in range(len(all_sentences) - 1):
        ln1, s1 = all_sentences[i]
        ln2, s2 = all_sentences[i + 1]
        w1, w2 = first_word(s1), first_word(s2)
        if not w1 or not w2:
            continue
        if w1 == w2 and len(w1) >= 3 and w1 not in CONNECTOR_STARTS:
            hits.add("parallel", ln1, "«%s… / %s…»: %s || %s" % (w1, w2, snippet(s1, width=40), snippet(s2, width=40)))
            continue
        if (w1, w2) in CONTRAST_PAIRS:
            hits.add("parallel", ln1, "«%s… / %s…»: %s || %s" % (w1, w2, snippet(s1, width=40), snippet(s2, width=40)))
            continue
        b1 = " ".join(re.sub(r"[«»\"'\-—–,.:;!?]", " ", s1.lower()).split()[:2])
        b2 = " ".join(re.sub(r"[«»\"'\-—–,.:;!?]", " ", s2.lower()).split()[:2])
        if b1 and b1 == b2 and len(b1.split()) == 2 and w1 in CONNECTOR_STARTS and len(b1) > 4:
            hits.add("parallel", ln1, "«%s… / %s…»: %s || %s" % (b1, b2, snippet(s1, width=40), snippet(s2, width=40)))


def has_verb(words):
    for w in words:
        if VERB_END.search(w) and len(w) > 2:
            return True
    return False


def det_short_sentences(hits, paras, all_sentences):
    # чеканные обрывки
    for ln, s in all_sentences:
        core = re.sub(r"[«»\"'\-—–.,:;!?…()]", " ", s).strip().lower()
        ws = core.split()
        if not (1 <= len(ws) <= 2):
            continue
        if not s.rstrip().endswith("."):
            continue
        if core in SPOKEN_INTERJECTIONS or " ".join(ws) in SPOKEN_INTERJECTIONS:
            continue
        if any(w in PRONOUNS for w in ws) or has_verb(ws):
            continue
        if any(ch.isdigit() for ch in core) or re.search(r"[a-z]", core):
            continue
        hits.add("obryvki", ln, s.strip())
    # одиночные слова через точку подряд и стаккато
    run_single = []
    run_short = []
    for ln, s in all_sentences + [(0, "конец конец конец конец конец конец конец конец.")]:
        core = re.sub(r"[«»\"'\-—–.,:;!?…()]", " ", s).strip().lower()
        n = len(core.split())
        if 1 <= n <= 2 and s.rstrip().endswith(".") and core not in SPOKEN_INTERJECTIONS:
            run_single.append((ln, s))
        else:
            if len(run_single) >= 3:
                hits.add("odinochnye", run_single[0][0], " ".join(x[1] for x in run_single))
            run_single = []
        if 1 <= n <= 5:
            run_short.append((ln, s))
        else:
            if len(run_short) >= 3:
                hits.add("stakkato", run_short[0][0], " ".join(x[1] for x in run_short)[:120])
            run_short = []


def det_triads(hits, paras):
    rx = re.compile(r"(?<![а-яё-])([а-яё]{4,}),\s+([а-яё]{4,})\s+и\s+([а-яё]{4,})(?![а-яё-])", re.I)
    for p in paras:
        low = p.text.lower()
        for m in rx.finditer(low):
            a, b, c = m.group(1), m.group(2), m.group(3)
            if a[-2:] == b[-2:] == c[-2:] and len({a, b, c}) == 3:
                hits.add("troyki", p.line_no, snippet(p.text, m.start(), m.end()))


def det_parasites(text):
    low = text.lower()
    total = 0
    by = {}
    for pat in PARASITES:
        c = len(re.findall(r"(?<![а-яё-])" + pat + r"(?![а-яё-])", low))
        if c:
            by[pat] = c
            total += c
    top = sorted(by.items(), key=lambda x: -x[1])
    return total, ["%s ×%d" % (w, c) for w, c in top]


def det_abstract(hits, paras):
    for p in paras:
        low = p.text.lower()
        for pat in ABSTRACT_TERMS:
            for m in re.finditer(r"(?<![а-яё-])(" + pat + r")(?![а-яё])", low):
                hits.add("abstrakcii", p.line_no, "«%s»: %s" % (m.group(1), snippet(p.text, m.start(), m.end())))


def det_slogans(hits, all_sentences):
    for ln, s in all_sentences:
        low = s.lower()
        for pat in SLOGAN_OPENERS:
            if re.match(r"^[^а-яёa-z0-9]*(?:и\s+|а\s+|но\s+)?" + pat, low):
                hits.add("slogany", ln, snippet(s))
                break


def det_hooks(hits, paras, all_sentences):
    for ln, s in all_sentences:
        low = s.lower()
        if HOOK_COLON.match(low):
            hits.add("kryuchki", ln, snippet(s))
    find_regex(hits, "kryuchki", paras, HOOK_PHRASES)


def det_superlatives(hits, paras, all_sentences):
    for ln, s in all_sentences:
        low = s.lower()
        if SUPERLATIVE_OPEN.match(low) and not HOOK_COLON.match(low):
            hits.add("superlativy", ln, snippet(s))
    find_regex(hits, "superlativy", paras, SUPERLATIVE_PHRASES)


def det_fake_qa(hits, all_sentences):
    for i in range(len(all_sentences) - 1):
        ln1, s1 = all_sentences[i]
        ln2, s2 = all_sentences[i + 1]
        if not s1.rstrip().endswith("?"):
            continue
        n = len(words_of(s1))
        if n > 6:
            continue
        b = s2.lower()
        if re.match(r"^[«\"'\-—–\s]*(?:потому\s+что|всё\s+просто|ответ\s+прост|очень\s+просто|просто\s*:|дело\s+в\s+том|а\s+вот\s+почему|объясняю|рассказываю|отвечаю|очевидно)", b) \
                or (n <= 3 and re.match(r"^[«\"'\-—–\s]*(?:это|так|вот)\b", b)):
            hits.add("vopros_zatychka", ln1, snippet(s1, width=50) + " → " + snippet(s2, width=60))


def det_typography(hits, raw_lines):
    for i, line in enumerate(raw_lines, 1):
        for m in re.finditer("—", line):
            hits.add("tire", i, "длинное тире: " + snippet(line, m.start(), m.end()))
        for m in re.finditer(r"(?<=\s)–(?=\s)", line):
            hits.add("tire", i, "короткое тире как дефис: " + snippet(line, m.start(), m.end()))
        for m in re.finditer("[​‌‍⁠﻿­]", line):
            hits.add("nevidimye", i, "код символа U+%04X в строке" % ord(m.group(0)))


def det_bold_lists(hits, raw_lines):
    for i, line in enumerate(raw_lines, 1):
        if re.match(r"^\s*(?:[-*+•]|\d+[.)])\s+\*\*[^*\n]{1,60}\*\*\s*[:—–-]", line) or \
                re.match(r"^\s*(?:[-*+•]|\d+[.)])\s+\*\*[^*\n]{1,60}:\*\*", line):
            hits.add("spiski_zhirnye", i, snippet(line))


# ─────────────────────────── ритм ───────────────────────────


def rhythm(paras):
    lens = []
    for p in paras:
        if p.kind != "text":
            continue
        for s in p.sentences:
            n = len(words_of(s))
            if n:
                lens.append(n)
    cv = None
    median = None
    if len(lens) >= 8:
        mean = statistics.mean(lens)
        cv = round(statistics.pstdev(lens) / mean, 2) if mean else None
        median = statistics.median(lens)
    # Метроном концовок меряется только на длинных абзацах (три предложения и
    # больше): в постах из коротких абзацев короткая последняя фраза естественна.
    body = [p for p in paras if p.kind == "text" and len(p.sentences) >= 3]
    short_final = 0
    examples = []
    for p in body:
        last = p.sentences[-1].strip()
        if len(last) < 75:
            short_final += 1
            if len(examples) < 5:
                examples.append((p.line_no, last))
    share = round(short_final * 100.0 / len(body)) if len(body) >= 4 else None
    return {
        "sentences": len(lens), "cv": cv, "median": median,
        "short_final": short_final, "paragraphs": len(body), "short_final_pct": share,
        "short_final_examples": examples, "gate_cv": len(lens) >= 15,
        "gate_final": len(body) >= 6,
    }


# ─────────────────────────── сборка ───────────────────────────


def allowed(rule, words):
    if rule is None:
        return None
    a = rule.get("max", 0)
    if "k" in rule:
        a = max(a, rule["k"] * words / 1000.0)
    return a


def analyse(raw, vid):
    clean = strip_code(raw)
    raw_lines = clean.split("\n")
    paras = paragraphs_of(clean)
    text_all = " ".join(p.text for p in paras if p.text)
    words = len(words_of(text_all))
    all_sentences = []
    for p in paras:
        if p.kind == "table":
            continue
        for s in p.sentences:
            all_sentences.append((p.line_no, s))

    hits = Hits()
    det_antithesis(hits, paras)
    det_razvorot(hits, paras, all_sentences)
    find_regex(hits, "smysl_antitezy", paras, SMYSL_ANTI)
    det_parallel(hits, [x for x in all_sentences])
    find_regex(hits, "ritorika", paras, RHETORICAL)
    det_short_sentences(hits, paras, [x for x in all_sentences])
    det_triads(hits, paras)
    det_abstract(hits, paras)
    det_slogans(hits, all_sentences)
    find_regex(hits, "literatura", paras, LITERARY)
    find_regex(hits, "kancelyarit", paras, [r"(?<![а-яё])" + p + r"(?![а-яё])" for p in CLERICAL])
    find_regex(hits, "shtampy", paras, [r"(?<![а-яё])" + p for p in AI_CLICHES])
    det_hooks(hits, paras, all_sentences)
    det_superlatives(hits, paras, all_sentences)
    find_regex(hits, "uchitel", paras, TEACHER)
    for p in paras:
        low = p.text.lower()
        for pat in TEMPLATES:
            rx = re.compile(pat, re.I)
            target = low
            if pat.startswith("^"):
                target = low
            for m in rx.finditer(target):
                hits.add("shablony", p.line_no, snippet(p.text, m.start(), m.end()))
    find_regex(hits, "zavereniya", paras, ASSURANCES)
    find_regex(hits, "davlenie", paras, [r"(?<![а-яё])" + p for p in PRESSURE])
    det_fake_qa(hits, all_sentences)
    det_typography(hits, raw.split("\n"))
    det_bold_lists(hits, raw.split("\n"))
    par_total, par_top = det_parasites(text_all)
    rh = rhythm(paras)
    return {
        "words": words, "hits": hits, "parasites": (par_total, par_top),
        "rhythm": rh, "paras": paras, "all_sentences": all_sentences,
    }


def gate(res, vid, author_par=None, author_final=None):
    prof = PROFILES[vid]
    words = max(res["words"], 1)
    fails = []
    rows = []
    for axis in AXIS_TITLES:
        rule = prof.get(axis)
        if rule is None:
            continue
        if axis == "parazity":
            n = res["parasites"][0]
        else:
            n = res["hits"].count(axis)
        lim = allowed(rule, words)
        if axis == "parazity" and author_par:
            # У автора свои тики: потолок не ниже его собственной плотности в полтора раза.
            lim = max(lim, author_par * 1.5 * words / 1000.0)
        bad = n > lim + 1e-9
        rows.append((axis, n, lim, bad))
        if bad:
            fails.append(axis)
    rh = res["rhythm"]
    rtarget = RHYTHM[vid]
    rhythm_fails = []
    if rh["cv"] is not None and rh["gate_cv"] and rh["cv"] < rtarget["cv_min"]:
        rhythm_fails.append("cv")
    sf_max = rtarget["short_final_max"]
    if sf_max is not None and author_final is not None:
        # Если автор сам часто кончает абзац коротким ударом, это его голос.
        sf_max = max(sf_max, author_final + 10)
    if sf_max is not None and rh["short_final_pct"] is not None and rh["gate_final"] and rh["short_final_pct"] > sf_max:
        rhythm_fails.append("short_final")
    return rows, fails, rhythm_fails


def per_block(raw):
    clean = strip_code(raw)
    lines = clean.split("\n")
    blocks = []
    cur = []
    start = 1
    has_sep = any(re.match(r"^\s*(#{1,6}\s|---+\s*$|\*\*\*+\s*$)", l) for l in lines)
    for i, l in enumerate(lines, 1):
        sep = re.match(r"^\s*(#{1,6}\s|---+\s*$|\*\*\*+\s*$)", l) if has_sep else (not l.strip())
        if sep:
            if cur and any(x.strip() for x in cur):
                blocks.append((start, "\n".join(cur)))
            cur = [l] if (has_sep and re.match(r"^\s*#{1,6}\s", l)) else []
            start = i
            continue
        cur.append(l)
    if cur and any(x.strip() for x in cur):
        blocks.append((start, "\n".join(cur)))
    return blocks


def run_blocks(raw, as_json):
    blocks = per_block(raw)
    report = []
    dirty = 0
    for start, text in blocks:
        res = analyse(text, "tekst")
        found = []
        for axis in SLIDE_ZERO_AXES:
            for ln, t in res["hits"].data.get(axis, []):
                found.append((axis, start + ln - 1, t))
        title = text.strip().split("\n", 1)[0][:70]
        if found:
            dirty += 1
        report.append({"start": start, "title": title, "found": found})
    if as_json:
        print(json.dumps({"vid": "slaidy", "blocks": len(blocks), "dirty": dirty,
                          "report": [{"start": r["start"], "title": r["title"],
                                      "found": [{"os": a, "stroka": l, "tekst": t} for a, l, t in r["found"]]}
                                     for r in report if r["found"]]},
                         ensure_ascii=False, indent=1))
    else:
        print("Проверка поблочно (слайды, карточки, заголовки): допуск ноль в каждом блоке")
        for r in report:
            if not r["found"]:
                continue
            print("\n[строка %d] %s" % (r["start"], r["title"]))
            for a, l, t in r["found"][:8]:
                print("   · %s (стр. %d): %s" % (AXIS_TITLES[a].split(":")[0], l, t))
        print("\n─────────────────────────────────────")
        print("блоков: %d · с находками: %d · итог: %s" % (len(blocks), dirty, "ПРАВИТЬ" if dirty else "ЧИСТО"))
    return 1 if dirty else 0


def compare_passport(res, passport_path):
    try:
        with open(passport_path, encoding="utf-8") as f:
            pas = json.load(f)
    except Exception as e:
        return ["паспорт голоса не прочитан: %s" % e]
    notes = []
    rh = res["rhythm"]
    a = pas.get("ritm", {})
    if rh["median"] and a.get("mediana_slov"):
        m, am = rh["median"], a["mediana_slov"]
        if abs(m - am) / float(am) > 0.4:
            notes.append("длина предложения: у текста медиана %s слов, у автора %s - заметно другая" % (m, am))
    if rh["cv"] is not None and a.get("razbros_cv"):
        if rh["cv"] < a["razbros_cv"] * 0.75:
            notes.append("разброс длин %.2f против %.2f у автора: текст ровнее, чем пишет автор" % (rh["cv"], a["razbros_cv"]))
    words = max(res["words"], 1)
    par_k = res["parasites"][0] * 1000.0 / words
    ap = pas.get("parazity_na_1000")
    if ap is not None and ap > 0 and par_k > ap * 1.8 + 2:
        notes.append("слов-паразитов %.1f на 1000 против %.1f у автора: засев тиков перебор" % (par_k, ap))
    obr = pas.get("obrashchenie")
    low = " ".join(p.text for p in res["paras"]).lower()
    ty = len(re.findall(r"(?<![а-яё])(?:ты|тебе|тебя|твой|твоя|твои|твоё|твое|сделай|попробуй|смотри)(?![а-яё])", low))
    vy = len(re.findall(r"(?<![а-яё])(?:вы|вам|вас|ваш|ваша|ваши|ваше|сделайте|попробуйте|смотрите)(?![а-яё])", low))
    if obr == "ты" and vy > ty and vy >= 2:
        notes.append("автор обращается на «ты», а в тексте «вы» (%d против %d)" % (vy, ty))
    if obr == "вы" and ty > vy and ty >= 2:
        notes.append("автор обращается на «вы», а в тексте «ты» (%d против %d)" % (ty, vy))
    if pas.get("tire_na_1000", 0) == 0 and res["hits"].count("tire"):
        notes.append("автор не ставит длинное тире, а в тексте оно есть")
    never = pas.get("nikogda_ne_govorit") or []
    for w in never:
        if w and re.search(r"(?<![а-яё])" + re.escape(w.lower()), low):
            notes.append("слово из списка «автор так не говорит»: «%s»" % w)
    return notes


def render(res, vid, rows, fails, rhythm_fails, limit, passport_notes):
    words = res["words"]
    verdict = "ПРАВИТЬ" if (fails or rhythm_fails) else "ЧИСТО"
    name = {"tekst": "письменный текст", "post": "пост в мессенджере", "rech": "речь"}[vid]
    print("Машинный почерк: %s  (%d слов, вид: %s)" % (verdict, words, name))
    print("")
    for axis, n, lim, bad in rows:
        mark = "  ⚠" if bad else ""
        lim_s = ("%.1f" % lim).rstrip("0").rstrip(".") if lim is not None else "-"
        print("  %-66s %3d  допуск %s%s" % (AXIS_TITLES[axis], n, lim_s, mark))
    rh = res["rhythm"]
    rt = RHYTHM[vid]
    print("")
    if rh["cv"] is None:
        print("  ритм: предложений меньше 8, разброс длин не считается")
    else:
        print("  ритм: разброс длин предложений %.2f (живой текст от %.2f)%s, медиана %s слов%s"
              % (rh["cv"], rt["cv_min"], "  ⚠" if "cv" in rhythm_fails else "", rh["median"],
                 "" if rh["gate_cv"] else " (предложений меньше 15, справочно)"))
    if rh["short_final_pct"] is None:
        print("  концовки абзацев: длинных абзацев (от трёх предложений) меньше 4, доля не считается")
    elif rt["short_final_max"] is None:
        print("  концовки длинных абзацев: коротким ударом кончаются %d из %d = %d%% (в постах справочно)"
              % (rh["short_final"], rh["paragraphs"], rh["short_final_pct"]))
    else:
        print("  концовки длинных абзацев: коротким чеканным предложением кончаются %d из %d = %d%% (цель до %d%%)%s"
              % (rh["short_final"], rh["paragraphs"], rh["short_final_pct"], rt["short_final_max"],
                 "  ⚠" if "short_final" in rhythm_fails else ("" if rh["gate_final"] else " (длинных абзацев меньше 6, справочно)")))
    par_total, par_top = res["parasites"]
    if par_top:
        print("  слова-паразиты по частоте: " + ", ".join(par_top[:8]))

    shown = [a for a, n, lim, bad in rows if n and a != "parazity"]
    if shown:
        print("\nНаходки (сначала то, что превышает допуск):")
        order = [a for a in shown if a in fails] + [a for a in shown if a not in fails]
        for axis in order:
            items = res["hits"].data.get(axis, [])
            print("\n  %s%s" % (AXIS_TITLES[axis], "  ⚠ превышен допуск" if axis in fails else "  (в допуске, но посмотреть)"))
            for ln, t in items[:limit]:
                print("    стр. %-4d %s" % (ln, t))
            if len(items) > limit:
                print("    … и ещё %d" % (len(items) - limit))
    if "short_final" in rhythm_fails and rh["short_final_examples"]:
        print("\n  концовки абзацев одним коротким ударом, примеры:")
        for ln, t in rh["short_final_examples"]:
            print("    стр. %-4d %s" % (ln, t))
    if passport_notes:
        print("\nСверка с паспортом голоса автора:")
        for n in passport_notes:
            print("  · " + n)
    print("\nЧего программа не видит: кальки с английского, выдуманные термины, кривые предлоги,")
    print("смешанные метафоры, фразы, которые так никто не говорит. Это ловит только чтение вслух.")


def main():
    ap = argparse.ArgumentParser(description="Замер машинного почерка в русском тексте")
    ap.add_argument("path", help="файл с текстом (.md или .txt)")
    ap.add_argument("--vid", choices=["tekst", "post", "rech", "slaidy"], default="tekst",
                    help="tekst - статья, письмо, страница (по умолчанию); post - пост в мессенджере; "
                         "rech - сценарий и текст под суфлёр; slaidy - слайды и карточки поблочно")
    ap.add_argument("--pasport", help="паспорт голоса автора (json от pasport.py)")
    ap.add_argument("--json", action="store_true", help="вывод для программ")
    ap.add_argument("--limit", type=int, default=6, help="сколько цитат показывать на ось")
    args = ap.parse_args()
    try:
        with open(args.path, encoding="utf-8") as f:
            raw = f.read()
    except Exception as e:
        print("ошибка чтения:", e)
        sys.exit(3)
    if not WORD_RE.search(raw):
        print("пустой файл")
        sys.exit(3)
    if args.vid == "slaidy":
        sys.exit(run_blocks(raw, args.json))
    res = analyse(raw, args.vid)
    author_par = None
    author_final = None
    if args.pasport:
        try:
            with open(args.pasport, encoding="utf-8") as f:
                pj = json.load(f)
            author_par = pj.get("parazity_na_1000")
            author_final = (pj.get("ritm") or {}).get("korotkie_finaly_pct")
        except Exception:
            author_par = None
    rows, fails, rhythm_fails = gate(res, args.vid, author_par, author_final)
    notes = compare_passport(res, args.pasport) if args.pasport else []
    if args.json:
        out = {
            "vid": args.vid, "slov": res["words"],
            "itog": "ПРАВИТЬ" if (fails or rhythm_fails) else "ЧИСТО",
            "provaleno": fails + ["ritm_" + x for x in rhythm_fails],
            "osi": {a: {"naideno": n, "dopusk": lim, "primery": [{"stroka": l, "tekst": t} for l, t in res["hits"].data.get(a, [])[:args.limit]]}
                    for a, n, lim, bad in rows},
            "ritm": {k: v for k, v in res["rhythm"].items() if k != "short_final_examples"},
            "parazity": res["parasites"][1],
            "sverka_s_golosom": notes,
        }
        print(json.dumps(out, ensure_ascii=False, indent=1))
    else:
        render(res, args.vid, rows, fails, rhythm_fails, args.limit, notes)
    sys.exit(1 if (fails or rhythm_fails) else 0)


if __name__ == "__main__":
    main()
