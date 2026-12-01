#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sverka.py - сверка фактов между исходником и правкой.

Редактура меняет форму. Факты, цифры, имена, ссылки, цитаты и отрицания
обязаны доехать до результата без потерь. Программа достаёт из обоих текстов
«атомы» (числа с единицами, даты, суммы, проценты, имена и названия, слова
латиницей, текст в кавычках, ссылки, упоминания через @ и #) и показывает:

  - что было в исходнике и пропало в правке;
  - что появилось в правке, хотя в исходнике этого не было;
  - предложения, где поменялось число отрицаний («не», «нет», «без», «никогда»):
    так чаще всего молча переворачивается смысл;
  - предложения, где возможность стала фактом («позволяет повышать» -> «выросло»)
    или появился результат, которого в исходнике нет;
  - мысли исходника, у которых в правке нет пары (возможно, выпали);
  - насколько текст сжался или раздулся.

Запуск:
  python3 sverka.py ИСХОДНИК.md ПРАВКА.md
  python3 sverka.py ИСХОДНИК.md ПРАВКА.md --json

Код выхода: 0 - атомы и отрицания совпали, 1 - есть расхождения (разобрать
каждое: это правка по делу или потеря смысла), 3 - ошибка.

Нужен Python 3.8 или новее, сторонних библиотек нет.
"""
import sys
import os
import re
import json
import argparse
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import proverka as pv  # noqa: E402

NUM_WORDS = {
    "ноль": "0", "один": "1", "одна": "1", "одно": "1", "одного": "1", "одной": "1",
    "два": "2", "две": "2", "двух": "2", "три": "3", "трёх": "3", "трех": "3",
    "четыре": "4", "четырёх": "4", "четырех": "4", "пять": "5", "пяти": "5",
    "шесть": "6", "шести": "6", "семь": "7", "семи": "7", "восемь": "8", "восьми": "8",
    "девять": "9", "девяти": "9", "десять": "10", "десяти": "10", "одиннадцать": "11",
    "двенадцать": "12", "пятнадцать": "15", "двадцать": "20", "тридцать": "30",
    "сорок": "40", "пятьдесят": "50", "шестьдесят": "60", "сто": "100", "двести": "200",
    "триста": "300", "пятьсот": "500", "тысяча": "1000", "тысячу": "1000", "полтора": "1.5",
    "полторы": "1.5", "пару": "2", "пара": "2", "дважды": "2", "трижды": "3",
}

UNITS = (
    r"%|процент\w*|₽|руб\w*|р\.|тыс\.?|тысяч\w*|млн\.?|миллион\w*|млрд\.?|миллиард\w*|\$|€|долл\w*|евро"
    r"|сек\w*|мин\w*|час\w*|дн[яей]|день|дней|недел\w*|месяц\w*|год\w*|лет|раз\w*|x|×|шт\.?|человек\w*|чел\.?"
    r"|слов\w*|знак\w*|символ\w*|стр\w*|кг|км|м|см|гб|мб|кб"
)

MONTHS = r"январ\w*|феврал\w*|март\w*|апрел\w*|ма[йя]\w*|июн\w*|июл\w*|август\w*|сентябр\w*|октябр\w*|ноябр\w*|декабр\w*"

NEG_RE = re.compile(r"(?<![а-яё])(?:не|нет|ни|без|никогда|нигде|никто|ничего|нельзя|невозможно)(?![а-яё])")

# Уверенность. «Позволяет повышать качество» и «качество выросло» делят слова,
# поэтому сверка по словам считает их парой, а смысл другой: возможность стала
# фактом, и правка приписала автору результат, которого он не заявлял.
MAYBE_RE = re.compile(r"(?<![а-яё])(?:позволя|может|могут|можно|возможн|способн|помога|поможет|помогут|вероятн|скорее всего)")
RESULT_RE = re.compile(r"(?<![а-яё])(?:вырос|увеличил|улучшил|сократил|снизил|повысил|подрос|удвоил|утроил|окупил)[а-яё]*")


def load(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def text_of(raw):
    clean = pv.strip_code(raw)
    paras = pv.paragraphs_of(clean)
    sents = []
    for p in paras:
        for s in p.sentences:
            sents.append(s)
    return clean, paras, sents


def norm_num(s):
    s = s.replace(" ", "").replace(" ", "").replace(" ", "")
    s = s.replace(",", ".")
    s = re.sub(r"\.0+$", "", s)
    return s


def unit_key(u):
    u = u.lower().rstrip(".")
    for key, pat in (("%", r"%|процент"), ("руб", r"₽|руб|р$"), ("тыс", r"тыс"), ("млн", r"млн|миллион"),
                     ("млрд", r"млрд|миллиард"), ("$", r"\$|долл"), ("€", r"€|евро"), ("сек", r"сек"),
                     ("мин", r"мин"), ("час", r"час"), ("день", r"дн|день|дней"), ("нед", r"недел"),
                     ("мес", r"месяц"), ("год", r"год|лет"), ("раз", r"раз|x|×"), ("чел", r"человек|чел"),
                     ("слов", r"слов"), ("знак", r"знак|символ")):
        if re.match(pat, u):
            return key
    return u


def atoms(raw):
    clean, paras, sents = text_of(raw)
    body = "\n".join(p.text for p in paras)
    found = Counter()
    ctx = {}

    def add(kind, value, where):
        key = (kind, value)
        found[key] += 1
        ctx.setdefault(key, where)

    # ссылки, почта, @ и # - по сырому тексту (разметка ссылок снимается при чистке)
    for m in re.finditer(r"https?://[^\s)\]>»\"']+", clean):
        add("ссылка", m.group(0).rstrip(".,;:!?"), m.group(0))
    for m in re.finditer(r"(?<![\w.])@[A-Za-z0-9_]{3,}", clean):
        add("упоминание", m.group(0).lower(), m.group(0))
    for m in re.finditer(r"(?<![\w&])#[A-Za-zА-Яа-яЁё0-9_]{2,}", clean):
        if not re.match(r"#\d+$", m.group(0)):
            add("метка", m.group(0).lower(), m.group(0))
    for m in re.finditer(r"`([^`\n]{1,80})`", raw):
        add("код", m.group(1).strip(), m.group(0))

    low = body.lower()
    # даты
    for m in re.finditer(r"(?<![\d.])(\d{1,2})\.(\d{1,2})(?:\.(\d{2,4}))?(?![\d])", body):
        add("дата", "%s.%s" % (int(m.group(1)), int(m.group(2))), pv.snippet(body, m.start(), m.end()))
    for m in re.finditer(r"(?<![\d])(\d{1,2})\s+(" + MONTHS + r")", low):
        add("дата", "%s %s" % (int(m.group(1)), m.group(2)[:4]), pv.snippet(body, m.start(), m.end()))
    # числа с единицами и без
    num_rx = re.compile(r"(?<![\w.,])(\d{1,3}(?:[   ]\d{3})+|\d+(?:[.,]\d+)?)(?:\s*[-–—]\s*(\d+(?:[.,]\d+)?))?\s*(" + UNITS + r")?(?![а-яёa-z])", re.I)
    for m in num_rx.finditer(body):
        a = norm_num(m.group(1))
        # даты уже взяты отдельно
        tail = body[m.end():m.end() + 1]
        if re.match(r"\d{1,2}\.\d{1,2}", body[m.start():m.start() + 5]) and "." in body[m.start():m.end() + 3]:
            pass
        rng = norm_num(m.group(2)) if m.group(2) else None
        u = unit_key(m.group(3)) if m.group(3) else ""
        val = a + ("-" + rng if rng else "") + (" " + u if u else "")
        add("число", val, pv.snippet(body, m.start(), m.end()))
    # числа словами - в отдельный словарь для сопоставления («семь дней» = «7 дней»)
    words_nums = Counter()
    ws = pv.words_of(low)
    for i, w in enumerate(ws):
        if w in NUM_WORDS:
            words_nums[NUM_WORDS[w]] += 1
            if i + 1 < len(ws) and re.match(r"^(?:" + UNITS + r")$", ws[i + 1], re.I):
                words_nums[NUM_WORDS[w] + " " + unit_key(ws[i + 1])] += 1
    # текст в кавычках
    for m in re.finditer(r"«([^«»\n]{2,120})»|\"([^\"\n]{2,120})\"|“([^”\n]{2,120})”", body):
        q = (m.group(1) or m.group(2) or m.group(3)).strip()
        add("в кавычках", q.lower(), "«%s»" % q)
    # латиница: названия, бренды, термины
    latin_body = re.sub(r"(?<![\w.])[@#][A-Za-zА-Яа-яЁё0-9_]+", " ", body)
    for m in re.finditer(r"(?<![A-Za-z0-9])[A-Za-z][A-Za-z0-9+.#-]*(?:\s+[A-Z0-9][A-Za-z0-9+.#-]*)*", latin_body):
        v = m.group(0).strip(".-")
        if len(v) >= 2 and not re.match(r"https?$|www$", v, re.I):
            add("название", v.lower(), v)
    # имена кириллицей с большой буквы не в начале предложения
    for s in sents:
        toks = re.findall(r"[«\"(]?[А-ЯЁ][а-яё]+(?:-[А-ЯЁ]?[а-яё]+)?", s)
        first = pv.first_word(s)
        for i, t in enumerate(re.finditer(r"(?<![А-Яа-яЁё-])([А-ЯЁ][а-яё]{2,}(?:-[А-ЯЁа-яё]+)?)", s)):
            word = t.group(1)
            if t.start() <= 2 or word.lower() == first:
                continue
            prev = s[max(0, t.start() - 2):t.start()]
            if re.search(r"[.!?:]\s?$", prev):
                continue
            add("имя", word.lower()[:5], word)
    return found, ctx, words_nums, sents


def stems(sent):
    return {w[:5] for w in pv.words_of(sent) if len(w) >= 4 or re.match(r"[a-z0-9]{2,}$", w)}


def neg_count(sent):
    return len(NEG_RE.findall(sent.lower()))


def main():
    ap = argparse.ArgumentParser(description="Сверка фактов между исходником и правкой")
    ap.add_argument("original")
    ap.add_argument("result")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    try:
        a_raw = load(args.original)
        b_raw = load(args.result)
    except Exception as e:
        print("ошибка чтения:", e)
        sys.exit(3)

    a, a_ctx, a_wn, a_sents = atoms(a_raw)
    b, b_ctx, b_wn, b_sents = atoms(b_raw)

    missing = []
    added = []
    for key, n in a.items():
        m = b.get(key, 0)
        if m < n:
            kind, val = key
            # цифра могла стать словом: «3» -> «три»
            if kind == "число" and b_wn.get(val, 0) >= n - m:
                continue
            missing.append((key, n - m, a_ctx[key]))
    for key, n in b.items():
        m = a.get(key, 0)
        if m < n:
            kind, val = key
            if kind == "число" and a_wn.get(val, 0) >= n - m:
                continue
            added.append((key, n - m, b_ctx[key]))

    # отрицания и выпавшие мысли
    b_st = [(s, stems(s)) for s in b_sents]
    neg_flags = []
    lost = []
    for s in a_sents:
        st = stems(s)
        if len(st) < 2:
            continue
        best, best_s = 0.0, None
        for t, tst in b_st:
            if not tst:
                continue
            inter = len(st & tst)
            score = inter / float(len(st))
            if score > best:
                best, best_s = score, t
        if best >= 0.5 and best_s is not None:
            if neg_count(s) != neg_count(best_s):
                neg_flags.append((s, best_s))
        elif best < 0.3 and len(st) >= 3:
            lost.append((s, round(best, 2)))

    # обратная сторона: предложения правки, у которых нет пары в исходнике,
    # могут нести новое утверждение, которого автор не делал
    a_st = [stems(s) for s in a_sents]
    new_claims = []
    for t in b_sents:
        tst = stems(t)
        if len(tst) < 3:
            continue
        best = 0.0
        for st in a_st:
            if not st:
                continue
            score = len(tst & st) / float(len(tst))
            best = max(best, score)
        if best < 0.3:
            new_claims.append((t, round(best, 2)))

    # возможность стала фактом. Два признака:
    #  - правка заявляет результат («выросло», «сократили»), которого нет ни в
    #    одном предложении исходника, а у предложения есть пара в исходнике;
    #  - в паре было «может / позволяет / можно», в правке этого нет. Здесь
    #    пара строже (похожи в обе стороны): иначе пункт списка, нарезанный из
    #    длинной фразы с «можно», читается как потерянная оговорка.
    a_results = {m.group(0)[:5] for s in a_sents for m in RESULT_RE.finditer(s.lower())}
    certainty = []
    for t in b_sents:
        tl = t.lower()
        tst = stems(t)
        if len(tst) < 3:
            continue
        loose, loose_score, strict, strict_score = None, 0.0, None, 0.0
        for s, st in zip(a_sents, a_st):
            if not st:
                continue
            inter = len(tst & st)
            to_b, to_a = inter / float(len(tst)), inter / float(len(st))
            if max(to_b, to_a) > loose_score:
                loose, loose_score = s, max(to_b, to_a)
            if min(to_b, to_a) > strict_score:
                strict, strict_score = s, min(to_b, to_a)
        new_results = [m.group(0) for m in RESULT_RE.finditer(tl) if m.group(0)[:5] not in a_results]
        if new_results and loose is not None and loose_score >= 0.3:
            certainty.append((loose, t))
        elif (strict is not None and strict_score >= 0.3
              and MAYBE_RE.search(strict.lower()) and not MAYBE_RE.search(tl)):
            certainty.append((strict, t))

    wa = len(pv.words_of(" ".join(a_sents)))
    wb = len(pv.words_of(" ".join(b_sents)))
    change = round((wb - wa) * 100.0 / wa) if wa else 0

    ok = not missing and not added and not neg_flags and not certainty
    if args.json:
        print(json.dumps({
            "itog": "СОВПАЛО" if ok else "РАЗОБРАТЬ",
            "slov_bylo": wa, "slov_stalo": wb, "izmenenie_pct": change,
            "propalo": [{"vid": k[0], "znachenie": k[1], "raz": n, "gde": c} for k, n, c in missing],
            "poyavilos": [{"vid": k[0], "znachenie": k[1], "raz": n, "gde": c} for k, n, c in added],
            "otricaniya": [{"bylo": x, "stalo": y} for x, y in neg_flags],
            "uverennost": [{"bylo": x, "stalo": y} for x, y in certainty],
            "vozmozhno_vypali": [{"predlozhenie": x, "shodstvo": sc} for x, sc in lost],
            "novoe_bez_pary": [{"predlozhenie": x, "shodstvo": sc} for x, sc in new_claims],
        }, ensure_ascii=False, indent=1))
    else:
        print("Сверка фактов: %s" % ("СОВПАЛО" if ok else "РАЗОБРАТЬ"))
        print("  слов было %d, стало %d (%+d%%)" % (wa, wb, change))
        if change < -15:
            print("  ⚠ текст сжался больше чем на 15%: проверь, не выпали ли мысли")
        if change > 10:
            print("  ⚠ текст вырос больше чем на 10%: редактура не должна добавлять содержание")
        if missing:
            print("\n  Было в исходнике, пропало в правке:")
            for (kind, val), n, c in missing:
                print("    · %s «%s»%s - %s" % (kind, val, " ×%d" % n if n > 1 else "", c))
        if added:
            print("\n  Появилось в правке, в исходнике не было:")
            for (kind, val), n, c in added:
                print("    · %s «%s»%s - %s" % (kind, val, " ×%d" % n if n > 1 else "", c))
        if neg_flags:
            print("\n  Поменялось число отрицаний (проверь, не перевернулся ли смысл):")
            for x, y in neg_flags:
                print("    было:  " + pv.snippet(x, width=140))
                print("    стало: " + pv.snippet(y, width=140))
        if certainty:
            print("\n  Возможность стала фактом или появился результат, которого автор не заявлял:")
            for x, y in certainty:
                print("    было:  " + pv.snippet(x, width=140))
                print("    стало: " + pv.snippet(y, width=140))
        if lost:
            print("\n  У этих предложений исходника нет пары в правке (выпали или переписаны целиком):")
            for x, sc in lost[:15]:
                print("    · " + pv.snippet(x, width=140))
            if len(lost) > 15:
                print("    … и ещё %d" % (len(lost) - 15))
        if new_claims:
            print("\n  В правке есть предложения без пары в исходнике (проверь, не добавлено ли новое утверждение):")
            for x, sc in new_claims[:15]:
                print("    · " + pv.snippet(x, width=140))
        if ok and not lost and not new_claims:
            print("  все числа, имена, ссылки, цитаты и отрицания на месте")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
