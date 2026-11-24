"""Тело dzen-vc.md → простой HTML для вставки в редакторы Дзена и vc.ru.

python3 md2html.py <dzen-vc.md>  →  печатает JSON {title, lead, html}
Поддерживает: ## / ###, абзацы, списки 1. и -, цитаты >, ---, **жирный**, *курсив*, [ссылки](url), ![картинки](url).
"""
import html, json, re, sys

src = open(sys.argv[1], encoding="utf-8").read()
head, body = src.split("\n---\n", 1)
title = re.search(r"^Заголовок: (.+)$", head, re.M).group(1).strip()
lead = re.search(r"^Подзаголовок / лид: (.+)$", head, re.M).group(1).strip()


def inline(t):
    t = html.escape(t, quote=False)
    t = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r'<a href="\2">\1</a>', t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<i>\1</i>", t)
    t = re.sub(r"`([^`]+)`", r"\1", t)
    return t


out, para, lst, kind = [], [], [], None


def flush():
    global para, lst, kind
    if para:
        out.append("<p>" + inline(" ".join(para)) + "</p>")
        para = []
    if lst:
        out.append(f"<{kind}>" + "".join(f"<li>{inline(i)}</li>" for i in lst) + f"</{kind}>")
        lst, kind = [], None


for raw in body.strip().splitlines():
    line = raw.strip()
    if not line:
        flush(); continue
    if line == "---":
        flush(); out.append("<hr>"); continue
    m = re.match(r"^(#{2,3})\s+(.+)$", line)
    if m:
        flush(); out.append(f"<h{len(m.group(1))}>{inline(m.group(2))}</h{len(m.group(1))}>"); continue
    m = re.match(r"^!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"([^\"]*)\")?\)$", line)
    if m:
        flush(); out.append(f'<figure><img src="{m.group(2)}" alt="{html.escape(m.group(1))}"><figcaption>{html.escape(m.group(3) or "")}</figcaption></figure>'); continue
    if line.startswith(">"):
        flush(); out.append("<blockquote>" + inline(line.lstrip("> ").strip()) + "</blockquote>"); continue
    m = re.match(r"^(\d+)\.\s+(.+)$", line) or re.match(r"^[-*]\s+(.+)$", line)
    if m:
        k = "ol" if line[0].isdigit() else "ul"
        if para: out.append("<p>" + inline(" ".join(para)) + "</p>"); para = []
        if kind and kind != k: flush()
        kind = k; lst.append(m.groups()[-1]); continue
    if lst: flush()
    para.append(line)
flush()
print(json.dumps({"title": title, "lead": lead, "html": "\n".join(out)}, ensure_ascii=False))
