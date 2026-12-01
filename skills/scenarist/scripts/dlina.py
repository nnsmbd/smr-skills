#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
dlina.py - сколько секунд займёт сценарий, если его произнести.

Считает только то, что звучит вслух: метки голосов («ОН:», «Я:»), ремарки в
квадратных скобках, разметку и ссылки выбрасывает. Темп - 18 знаков в
секунду, это бодрая речь коротких роликов (около 170 слов в минуту). Если
автор говорит медленнее, передай свой темп: --temp 15.

Запуск:
  python3 dlina.py СЦЕНАРИЙ.md
  python3 dlina.py СЦЕНАРИЙ.md --predel 50 --temp 18

Код выхода: 0 - укладывается в предел, 1 - длиннее предела, 3 - ошибка.
"""
import sys
import re
import argparse


def spoken(raw):
    lines = []
    fence = False
    for line in raw.split("\n"):
        if re.match(r"^\s*(```|~~~)", line):
            fence = not fence
            continue
        s = line.strip()
        if not s or re.match(r"^(#{1,6}\s|---+$|\*\*\*+$)", s):
            continue
        s = re.sub(r"\[[^\]]*\]", " ", s)            # ремарки [показываю экран]
        s = re.sub(r"\((?:кадр|титр|экран|пауза|показ)[^)]*\)", " ", s, flags=re.I)
        s = re.sub(r"^\s*[A-ZА-ЯЁ][A-ZА-ЯЁ ]{0,15}:\s*", "", s)  # ОН: / Я: / ВЕДУЩИЙ:
        s = re.sub(r"https?://\S+", " ", s)
        s = s.replace("**", "").replace("__", "").replace("`", "")
        s = re.sub(r"\s+", " ", s).strip()
        if s:
            lines.append(s)
    return " ".join(lines)


def main():
    ap = argparse.ArgumentParser(description="Длина сценария в секундах")
    ap.add_argument("path")
    ap.add_argument("--predel", type=float, default=50.0, help="предел в секундах (по умолчанию 50)")
    ap.add_argument("--temp", type=float, default=18.0, help="знаков в секунду (по умолчанию 18)")
    args = ap.parse_args()
    try:
        raw = open(args.path, encoding="utf-8").read()
    except Exception as e:
        print("ошибка чтения:", e)
        sys.exit(3)
    text = spoken(raw)
    chars = len(text)
    words = len(re.findall(r"[a-zа-яё0-9]+(?:-[a-zа-яё0-9]+)*", text.lower()))
    sec = chars / args.temp
    limit_chars = int(args.predel * args.temp)
    ok = sec <= args.predel + 1e-9
    print("≈%d сек · %d знаков · %d слов · предел %d сек (%d знаков) · %s"
          % (round(sec), chars, words, args.predel, limit_chars, "укладывается" if ok else "ДЛИННЕЕ на %d знаков" % (chars - limit_chars)))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
