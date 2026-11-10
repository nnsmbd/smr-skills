#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
publish.py - локальная передача статьи (этап 07 активной методологии).

В коробке реализован адаптер `manual`: сохраняет файл в `ready-for-publication/`
для ручной публикации. Это локальная передача, не подтверждение публикации.

Адаптер `smr-web` (tools/smr_web.py) конвертирует draft.md в JSON для сайта smr-web
(`ready-for-publication/<slug>.smr-web.json`, всегда status=draft); с `--push` создаёт
черновик через админ-API. Подробности: methodology/smr-web-adapter.md.

Адаптеры `wordpress` / `ghost` / `notion` / `custom` - точки расширения под ваш
CMS: метод понятен (взять структурированные данные статьи и отдать в API вашей
платформы), но сама интеграция зависит от вашего стека, поэтому реализуется вами.
Никогда не отдавайте тело «сырой» строкой с самодельным экранированием - только
структурированными полями (этим вы избегаете класса багов с литеральными `\\n`).

Использование:
  python3 tools/publish.py --adapter manual --slug my-post --status draft work/my-post/draft.md
  python3 tools/publish.py --adapter manual --slug my-post --status ready_for_publication work/my-post/draft.md
  python3 tools/publish.py --adapter smr-web --slug my-post work/my-post/draft.md
  SMR_WEB_BASE_URL=https://... SMR_WEB_ADMIN_SESSION=... python3 tools/publish.py --adapter smr-web --slug my-post --push work/my-post/draft.md
Коды выхода: 0 - локальный файл сохранён; 1 - адаптер требует вашей реализации; 2 - ошибка ввода;
для smr-web --push: 3 - slug уже есть, 4 - сессия/Origin отклонены, 5 - ошибка сервера или проверки.
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

ADAPTERS = ("manual", "smr-web", "wordpress", "ghost", "notion", "custom")


def set_frontmatter_status(text, status):
    """Проставить status в YAML-frontmatter (создать, если его нет)."""
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            head = text[3:end]
            body = text[end + 4:]
            if re.search(r"^status:", head, re.M):
                head = re.sub(r"^status:.*$", f"status: {status}", head, flags=re.M)
            else:
                head = head.rstrip() + f"\nstatus: {status}\n"
            return f"---{head}\n---{body}"
    return f"---\nstatus: {status}\n---\n\n{text}"


def publish_manual(slug, status, draft_path):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,127}", slug):
        sys.stderr.write("slug должен быть именем статьи из латинских букв, цифр и дефисов\n")
        return 2
    if status not in ("draft", "ready_for_publication"):
        sys.stderr.write("manual сохраняет файл локально; status=published требует подтверждения на вашем сайте\n")
        return 2
    text = Path(draft_path).read_text(encoding="utf-8")
    out_dir = "ready-for-publication"
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, f"{slug}.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(set_frontmatter_status(text, status))
    print(f"manual-адаптер: файл сохранён локально -> {out_path} (status={status}); публикация не подтверждена")
    if status == "draft":
        print("Черновик готов для чтения и правок; внешние действия не выполнялись.")
    else:
        print("Файл готов для согласованной передачи; фактический выпуск требует отдельного разрешения и проверки результата.")
    return 0


def publish_smr_web(slug, status, draft_path, push, base_url):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import smr_web

    if status == "published":
        sys.stderr.write("smr-web создаёт только черновики; публикует владелец в админке сайта\n")
        return 2
    session = os.environ.get("SMR_WEB_ADMIN_SESSION", "")
    if push:
        base_url = base_url or os.environ.get("SMR_WEB_BASE_URL", "")
        problem = smr_web.check_push_config(base_url, session)
        if problem:
            sys.stderr.write(problem + "\n")
            return 2
    text = Path(draft_path).read_text(encoding="utf-8")
    payload, errors = smr_web.build_payload(text, slug)
    if errors:
        sys.stderr.write("smr-web: черновик не конвертирован, файл не записан:\n")
        for e in errors:
            sys.stderr.write(f"  - {e}\n")
        return 2
    out_dir = "ready-for-publication"
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, f"{slug}.smr-web.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")
    if not push:
        print(f"smr-web: JSON сохранён локально -> {out_path} (status=draft); на сайт не отправлялся")
        return 0
    print(f"smr-web: JSON сохранён локально -> {out_path} (status=draft); отправка на сайт...", flush=True)
    code, message = smr_web.push_draft(payload, base_url, session)
    (sys.stdout if code == 0 else sys.stderr).write(message + "\n")
    return code


def main():
    p = argparse.ArgumentParser(
        description="Адаптер публикации статьи. В коробке - manual; остальные под ваш CMS.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--adapter", required=True, choices=ADAPTERS, help="способ публикации (cms.adapter)")
    p.add_argument("--slug", required=True, help="slug статьи")
    p.add_argument("--status", default="ready_for_publication", choices=("draft", "ready_for_publication", "published"), help="статус локальной передачи; published не поддерживается manual")
    p.add_argument("--push", action="store_true", help="только smr-web: создать черновик на сайте (SMR_WEB_ADMIN_SESSION из окружения)")
    p.add_argument("--base-url", default="", help="только smr-web: базовый URL сайта (или SMR_WEB_BASE_URL)")
    p.add_argument("draft", help="путь к черновику (.md)")
    args = p.parse_args()

    if not os.path.isfile(args.draft):
        sys.stderr.write(f"нет файла: {args.draft}\n")
        sys.exit(2)

    if (args.push or args.base_url) and args.adapter != "smr-web":
        sys.stderr.write("--push и --base-url поддерживает только адаптер smr-web\n")
        sys.exit(2)

    if args.adapter == "manual":
        sys.exit(publish_manual(args.slug, args.status, args.draft))
    if args.adapter == "smr-web":
        sys.exit(publish_smr_web(args.slug, args.status, args.draft, args.push, args.base_url))

    sys.stderr.write(
        f"адаптер «{args.adapter}» не реализован в коробке - подключите API вашего CMS "
        f"в этой функции (см. tools/README.md, раздел «Публикация»). "
        f"Передавайте тело структурированными полями, не сырой строкой.\n"
    )
    sys.exit(1)


if __name__ == "__main__":
    main()
