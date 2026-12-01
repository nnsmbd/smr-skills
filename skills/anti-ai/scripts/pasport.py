#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
pasport.py - цифры голоса автора по его живым текстам.

Берёт папку или список файлов с текстами автора (посты, расшифровки эфиров,
письма, которые он писал сам) и считает, как он пишет: длина предложений и её
разброс, слова-паразиты, обращение на «ты» или «вы», знаки препинания, частые
зачины и обороты, слова нейросетей, которых у него нет вовсе.

Результат - json для других программ (proverka.py --pasport) и сводка в
консоль. Словесную часть паспорта (как звучит, любимые обороты, примеры фраз)
пишет агент по этой сводке и самим текстам, см. references/pasport-golosa.md.

Запуск:
  python3 pasport.py ~/golos/obrazcy --out ~/golos/pasport.json
  python3 pasport.py пост1.md пост2.md расшифровка.txt --out pasport.json

Чем больше текстов, тем точнее. Минимум для осмысленных цифр - около 1500
слов живого текста, хорошо - от 5000. Тексты, написанные нейросетью,
в образцы не класть: паспорт выучит чужой голос.
"""
import sys
import os
import re
import json
import argparse
import statistics
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import proverka as pv  # noqa: E402

STOP = set("""
и в во не что он на я с со как а то все всё она так его но да ты к у же вы за бы по только ее её мне было вот от
меня еще ещё нет о из ему теперь когда даже ну вдруг ли если уже или ни быть был него до вас нибудь опять уж
вам ведь там потом себя ничего ей может они тут где есть надо ней для мы тебя их чем была сам чтоб без будто
чего раз тоже себе под будет ж тогда кто этот того потому этого какой совсем ним здесь этом один почти мой тем
чтобы нее неё сейчас были куда зачем всех никогда можно при наконец два об другой хоть после над больше тот
через эти нас про всего них какая много разве три эту моя впрочем хорошо свою этой перед иногда лучше чуть
том нельзя такой им более всегда конечно всю между это эта эти этих этим этими свой своих своей своё свое
мои твой твои твоя наш наши ваш ваши который которые которая которое которых которым просто очень
""".split())

AI_WORDS = [
    ("являться", r"являе?тся|являются|являлся|являлась"),
    ("представляет собой", r"представля\w+\s+собой"),
    ("позволяет", r"позволя(?:ет|ют)"),
    ("осуществлять", r"осуществля\w*"),
    ("данный (в значении «этот»)", r"данн(?:ый|ая|ое|ого|ой|ому|ом|ую)(?![а-яё])"),
    ("ключевой", r"ключев(?:ой|ая|ое|ые|ого|ую|ым|ых)"),
    ("уникальный", r"уникальн\w*"),
    ("эффективный", r"эффективн\w*"),
    ("инновационный", r"инновацион\w*"),
    ("неотъемлемый", r"неотъемлем\w*"),
    ("однако", r"однако"),
    ("таким образом", r"таким\s+образом"),
    ("более того", r"более\s+того"),
    ("кроме того", r"кроме\s+того"),
    ("важно отметить", r"важно\s+отметить"),
    ("стоит отметить", r"стоит\s+отметить"),
    ("в современном мире", r"в\s+современном\s+мире"),
    ("погрузиться", r"погрузи(?:ться|мся)"),
    ("раскрыть потенциал", r"раскры\w+\s+(?:свой\s+|весь\s+)?потенциал"),
    ("в рамках", r"в\s+рамках"),
    ("с точки зрения", r"с\s+точки\s+зрения"),
    ("давайте разберём", r"давайте\s+разбер[её]м"),
    ("в заключение", r"в\s+заключени[еи]"),
    ("на сегодняшний день", r"на\s+сегодняшний\s+день"),
    ("играет ключевую роль", r"игра\w+\s+(?:ключевую|важную)\s+роль"),
    ("трансформация", r"трансформаци\w*"),
    ("экосистема", r"экосистем\w*"),
    ("синергия", r"синерги\w*"),
]


def collect(paths):
    files = []
    for p in paths:
        p = os.path.expanduser(p)
        if os.path.isdir(p):
            for root, _, names in os.walk(p):
                for n in sorted(names):
                    if n.lower().endswith((".md", ".txt")):
                        files.append(os.path.join(root, n))
        elif os.path.isfile(p):
            files.append(p)
    return files


def pct(values, q):
    if not values:
        return None
    v = sorted(values)
    k = max(0, min(len(v) - 1, int(round(q * (len(v) - 1)))))
    return v[k]


def main():
    ap = argparse.ArgumentParser(description="Цифры голоса автора по его текстам")
    ap.add_argument("paths", nargs="+", help="папка с образцами или файлы")
    ap.add_argument("--out", help="куда записать json (например ~/golos/pasport.json)")
    args = ap.parse_args()

    files = collect(args.paths)
    if not files:
        print("не нашёл ни одного .md или .txt по указанным путям")
        sys.exit(3)

    sent_lens = []
    words_total = 0
    texts = []
    paras_all = []
    firsts = []
    lasts = []
    openers = Counter()
    content = Counter()
    bigrams = Counter()
    bigram_docs = {}
    punct = Counter()
    long_paras = 0
    skipped_rhythm = []
    short_final = 0
    antithesis = 0
    razvorot = 0
    for f in files:
        try:
            raw = open(f, encoding="utf-8").read()
        except Exception:
            continue
        clean = pv.strip_code(raw)
        paras = pv.paragraphs_of(clean)
        text = " ".join(p.text for p in paras if p.text)
        ws = pv.words_of(text)
        if len(ws) < 20:
            continue
        texts.append(f)
        words_total += len(ws)
        sents = []
        file_lens = []
        file_long = 0
        file_short_final = 0
        for p in paras:
            if p.kind == "table":
                continue
            for s in p.sentences:
                sents.append((p.line_no, s))
                n = len(pv.words_of(s))
                if n and p.kind == "text":
                    file_lens.append(n)
                fw = pv.first_word(s)
                if fw:
                    openers[fw] += 1
            if p.kind == "text" and len(p.sentences) >= 3:
                file_long += 1
                if len(p.sentences[-1].strip()) < 75:
                    file_short_final += 1
        # Расшифровка без знаков препинания даёт «предложения» по сто слов и
        # ломает цифры ритма. Такие файлы в ритм не берём, в слова - берём.
        if file_lens and statistics.median(file_lens) <= 30 and max(file_lens) <= 80:
            sent_lens.extend(file_lens)
            long_paras += file_long
            short_final += file_short_final
        elif file_lens:
            skipped_rhythm.append(os.path.basename(f))
        paras_all.extend(paras)
        body = [s for _, s in sents if len(pv.words_of(s)) >= 4]
        if body:
            firsts.append(body[0][:160])
            lasts.append(body[-1][:160])
        cw = [w for w in ws if len(w) >= 4 and w not in STOP and not w.isdigit()]
        content.update(cw)
        seen = set()
        for a, b in zip(ws, ws[1:]):
            if a in STOP and b in STOP:
                continue
            if len(a) < 3 or len(b) < 3:
                continue
            bg = a + " " + b
            bigrams[bg] += 1
            seen.add(bg)
        for bg in seen:
            bigram_docs[bg] = bigram_docs.get(bg, 0) + 1
        punct["tire"] += raw.count("—") + len(re.findall(r"(?<=\s)–(?=\s)", raw))
        punct["defis_kak_tire"] += len(re.findall(r"(?<=\s)-(?=\s)", raw))
        punct["dvoetochie"] += text.count(":")
        punct["vosklicanie"] += text.count("!")
        punct["vopros"] += text.count("?")
        punct["mnogotochie"] += text.count("…") + text.count("...")
        punct["skobki"] += text.count("(")
        punct["elochki"] += text.count("«")
        punct["pryamye_kavychki"] += text.count('"')
        punct["emoji"] += len(re.findall("[\U0001F300-\U0001FAFF☀-➿]", raw))
        punct["yo"] += len(re.findall("ё", text.lower()))
        punct["e_vmesto_yo"] += len(re.findall(r"(?<![а-яё])(?:еще|все\s+равно|ее|ребенок|идет|пришел|нашел)(?![а-яё])", text.lower()))
        h = pv.Hits()
        pv.det_antithesis(h, paras)
        pv.det_razvorot(h, paras, sents)
        antithesis += h.count("antitezy")
        razvorot += h.count("razvorot")

    if words_total < 300:
        print("слишком мало текста: %d слов. Нужно хотя бы 1500, лучше 5000." % words_total)
        sys.exit(3)

    all_text = " ".join(p.text for p in paras_all if p.text)
    par_total, par_top = pv.det_parasites(all_text)
    low = all_text.lower()
    ty = len(re.findall(r"(?<![а-яё])(?:ты|тебе|тебя|твой|твоя|твои|твоё|твое)(?![а-яё])", low))
    vy = len(re.findall(r"(?<![а-яё])(?:вы|вам|вас|ваш|ваша|ваши|ваше)(?![а-яё])", low))
    if ty > vy * 2 and ty >= 5:
        obr = "ты"
    elif vy > ty * 2 and vy >= 5:
        obr = "вы"
    else:
        obr = "смешанное"

    k = 1000.0 / words_total
    mean = statistics.mean(sent_lens) if sent_lens else 0
    cv = round(statistics.pstdev(sent_lens) / mean, 2) if sent_lens and mean else None
    never = []
    uses = []
    for name, pat in AI_WORDS:
        c = len(re.findall(r"(?<![а-яё])" + pat, low))
        if c == 0:
            never.append(name)
        else:
            uses.append((name, c))

    sig = [(bg, c) for bg, c in bigrams.most_common(400) if c >= 3 and bigram_docs.get(bg, 0) >= 2]
    sig = [x for x in sig if not all(w in STOP for w in x[0].split())][:30]

    result = {
        "tekstov": len(texts),
        "slov": words_total,
        "ritm": {
            "mediana_slov": statistics.median(sent_lens) if sent_lens else None,
            "srednee_slov": round(mean, 1),
            "p10_slov": pct(sent_lens, 0.10),
            "p90_slov": pct(sent_lens, 0.90),
            "razbros_cv": cv,
            "dolya_korotkih_pct": round(100.0 * sum(1 for x in sent_lens if x <= 5) / len(sent_lens)) if sent_lens else None,
            "dolya_dlinnyh_pct": round(100.0 * sum(1 for x in sent_lens if x >= 25) / len(sent_lens)) if sent_lens else None,
            "korotkie_finaly_pct": round(100.0 * short_final / long_paras) if long_paras >= 4 else None,
        },
        "parazity_na_1000": round(par_total * k, 1),
        "parazity_chastye": par_top[:10],
        "antitezy_na_1000": round(antithesis * k, 2),
        "razvoroty_eto_ne": razvorot,
        "obrashchenie": obr,
        "tire_na_1000": round(punct["tire"] * k, 2),
        "znaki_na_1000": {key: round(v * k, 2) for key, v in punct.items()},
        "zachiny_chastye": [w for w, c in openers.most_common(15)],
        "slova_chastye": [w for w, c in content.most_common(40)],
        "oboroty_chastye": [bg for bg, c in sig],
        "nikogda_ne_govorit": never if words_total >= 3000 else [],
        "slova_neyrosetey_u_avtora": uses,
        "primery_nachal": firsts[:12],
        "primery_koncovok": lasts[:12],
        "faily": texts,
        "bez_ritma": skipped_rhythm,
    }

    if args.out:
        out = os.path.expanduser(args.out)
        d = os.path.dirname(out)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=1)

    r = result["ritm"]
    print("Паспорт голоса: %d текстов, %d слов" % (len(texts), words_total))
    if words_total < 1500:
        print("  ⚠ меньше 1500 слов: цифры приблизительные, добавь образцов")
    print("  предложение: медиана %s слов, от %s до %s (10-90%%), разброс %s"
          % (r["mediana_slov"], r["p10_slov"], r["p90_slov"], r["razbros_cv"]))
    print("  коротких (до 5 слов) %s%%, длинных (от 25) %s%%" % (r["dolya_korotkih_pct"], r["dolya_dlinnyh_pct"]))
    if r["korotkie_finaly_pct"] is not None:
        print("  длинные абзацы кончаются коротким ударом в %s%% случаев" % r["korotkie_finaly_pct"])
    if skipped_rhythm:
        print("  в ритм не взяты (похоже на расшифровку без знаков препинания): " + ", ".join(skipped_rhythm))
    print("  обращение: %s" % obr)
    print("  слов-паразитов %s на 1000: %s" % (result["parazity_na_1000"], ", ".join(par_top[:6]) or "нет"))
    print("  разворотов «не А, а Б» %s на 1000, «Это не А. Это Б»: %d" % (result["antitezy_na_1000"], razvorot))
    print("  длинное тире %s на 1000, дефис вместо тире %s на 1000"
          % (result["tire_na_1000"], result["znaki_na_1000"].get("defis_kak_tire")))
    print("  частые зачины: " + ", ".join(result["zachiny_chastye"][:10]))
    if result["oboroty_chastye"]:
        print("  повторяющиеся обороты: " + "; ".join(result["oboroty_chastye"][:15]))
    if never:
        if words_total >= 3000:
            print("  ни разу не встретилось (кандидаты в «так автор не говорит»): " + ", ".join(never))
        else:
            print("  список «так автор не говорит» не составлен: для него нужно от 3000 слов")
    if uses:
        print("  слова нейросетей, которые автор всё же употребляет: " + ", ".join("%s ×%d" % x for x in uses))
    if args.out:
        print("\nЗаписано: %s" % os.path.expanduser(args.out))


if __name__ == "__main__":
    main()
