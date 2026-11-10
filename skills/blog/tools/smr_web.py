# -*- coding: utf-8 -*-
"""
smr_web.py - адаптер `smr-web` для tools/publish.py.

1. build_payload(text, slug) -> (payload | None, errors): конвертирует draft.md
   в JSON по контракту сайта smr-web (только черновик, status всегда "draft").
2. push_draft(payload, base_url, session, opener=None) -> (exit_code, message):
   создаёт черновик через POST /api/admin/materials и читает его обратно.

Только стандартная библиотека. Значение сессии нигде не печатается.
Коды push: 0 - создан и проверен; 2 - неверные настройки; 3 - slug уже есть;
4 - сессия/Origin отклонены; 5 - ошибка сервера, проверки или связи.
"""
import json
import math
import re
import socket
import urllib.error
import urllib.parse
import urllib.request

TIMEOUT = 20
CATEGORIES = ("AI", "DEVELOPMENT", "SYSTEMS", "MARKETING", "PRODUCT", "NOTES")
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")

_HEADING_RE = re.compile(r"^(#+)(\s+.*|)$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_NESTED_LIST_RE = re.compile(r"^[ \t]+(?:[-*+]|\d+[.)])\s")
_HTML_RE = re.compile(r"<[A-Za-z/!?][^>]*>")
_LINK_RE = re.compile(r"\[[^\]]*\]\(\s*([^)\s]*)[^)]*\)")
_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*:")
_LIST_OR_QUOTE_RE = re.compile(r"^(?:[-*]\s|\d+\.\s|>)")
_CODE_SPAN_RE = re.compile(r"`[^`]*`")


def _split_frontmatter(lines, errors):
    """-> (dict, индекс первой строки тела). Номера строк 0-based внутри lines."""
    meta = {}
    if not lines or lines[0].strip() != "---":
        return meta, 0
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return meta, i + 1
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_\-]*)\s*:\s*(.*?)\s*$", lines[i])
        if not m:
            continue
        value = m.group(2)
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
            if lines[i].count('"') and m.group(2)[0] == '"':
                value = value.replace('\\"', '"')
        meta[m.group(1).lower()] = value
    errors.append("строка 1: frontmatter не закрыт строкой ---")
    return meta, len(lines)


def _check_inline(n, line, errors):
    """Проверки конструкций внутри строки (вне блоков кода)."""
    if line.lstrip().startswith("|"):
        errors.append(f"строка {n}: таблицы не поддерживаются сайтом (строка начинается с |)")
    plain = _CODE_SPAN_RE.sub("", line)
    if "![" in plain:
        errors.append(f"строка {n}: изображения не поддерживаются (у сайта нет поля картинки)")
    if _HTML_RE.search(plain):
        errors.append(f"строка {n}: сырой HTML не поддерживается")
    for m in _LINK_RE.finditer(plain):
        url = m.group(1)
        if url.startswith("//"):
            errors.append(f"строка {n}: ссылка без схемы с // не поддерживается: {url}")
        elif _SCHEME_RE.match(url):
            if url.split(":", 1)[0].lower() not in ("http", "https", "mailto"):
                errors.append(f"строка {n}: неподдерживаемая схема ссылки: {url}")


def _strip_markup(text):
    text = _CODE_SPAN_RE.sub(lambda m: m.group(0)[1:-1], text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"\*(.+?)\*", r"\1", text)
    return text


def _range_error(errors, label, value, lo, hi, line=None):
    if not lo <= len(value) <= hi:
        where = f"строка {line}: " if line else ""
        errors.append(f"{where}{label}: длина {len(value)}, допустимо {lo}-{hi} символов")


def build_payload(text, slug):
    errors = []
    text = text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    meta, start = _split_frontmatter(lines, errors)

    h1 = None            # (n, text)
    before = []          # строки до H1
    intro = []           # (n, line)
    sections = []        # {"title", "line", "lines"}
    in_fence = False

    for idx in range(start, len(lines)):
        n = idx + 1
        line = lines[idx]
        if _FENCE_RE.match(line):
            if not in_fence:
                errors.append(f"строка {n}: блоки кода (```) не поддерживаются; используйте inline `код`")
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        hm = _HEADING_RE.match(line)
        if hm:
            level = len(hm.group(1))
            htext = hm.group(2).strip()
            if level >= 4:
                errors.append(f"строка {n}: заголовки уровня {level} не поддерживаются (максимум ###)")
                continue
            _check_inline(n, line, errors)
            if level == 1:
                if h1 is not None:
                    errors.append(f"строка {n}: второй H1; в статье один заголовок #")
                else:
                    h1 = (n, htext)
                continue
            if level == 2:
                sections.append({"title": htext, "line": n, "lines": []})
                continue
            # level 3: допустим только внутри раздела
            if not sections:
                intro.append((n, line))
            else:
                sections[-1]["lines"].append(line)
            continue

        _check_inline(n, line, errors)
        if _NESTED_LIST_RE.match(line):
            errors.append(f"строка {n}: вложенные/с отступом элементы списка не поддерживаются")
        if h1 is None:
            if line.strip():
                before.append(n)
        elif not sections:
            intro.append((n, line))
        else:
            sections[-1]["lines"].append(line)

    if before:
        errors.append(f"строка {before[0]}: текст до заголовка H1 не поддерживается; перенесите его под H2")

    # title
    fm_title = meta.get("title", "").strip()
    title = fm_title
    if h1 is not None:
        if fm_title and fm_title != h1[1].strip():
            errors.append(f"строка {h1[0]}: H1 отличается от title во frontmatter; оставьте одно значение")
        title = fm_title or h1[1].strip()
    if not title:
        errors.append("обязательное поле title отсутствует (нужен H1 или title во frontmatter)")
    else:
        _range_error(errors, "title", title, 5, 180, h1[0] if h1 and not fm_title else None)

    # excerpt / intro
    excerpt = meta.get("excerpt", "").strip()
    intro_text = "\n".join(l for _, l in intro).strip()
    if intro_text:
        first_n = next(n for n, l in intro if l.strip())
        paragraphs = [p for p in re.split(r"\n\s*\n", intro_text) if p.strip()]
        if excerpt:
            errors.append(f"строка {first_n}: текст между H1 и первым ## при заданном excerpt будет потерян; перенесите его под H2")
        elif len(paragraphs) > 1:
            errors.append(f"строка {first_n}: вступление длиннее одного абзаца; перенесите его под H2")
        elif any(_HEADING_RE.match(l) or _LIST_OR_QUOTE_RE.match(l) for _, l in intro if l.strip()):
            errors.append(f"строка {first_n}: вступление для excerpt должно быть обычным абзацем; перенесите его под H2")
        else:
            excerpt = _strip_markup(" ".join(l.strip() for _, l in intro if l.strip())).strip()
    if not excerpt:
        errors.append("обязательное поле excerpt отсутствует (frontmatter excerpt или абзац между H1 и первым ##)")
    else:
        _range_error(errors, "excerpt", excerpt, 10, 500)

    description = meta.get("description", "").strip()
    if not description:
        errors.append("обязательное поле description отсутствует (frontmatter)")
    else:
        _range_error(errors, "description", description, 10, 320)

    category = meta.get("category", "").strip()
    if not category:
        errors.append("обязательное поле category отсутствует (frontmatter)")
    elif category not in CATEGORIES:
        errors.append("category: допустимы " + " | ".join(CATEGORIES))

    if not isinstance(slug, str) or not SLUG_RE.match(slug):
        errors.append("slug: только латиница нижнего регистра, цифры и одиночные дефисы")
    else:
        _range_error(errors, "slug", slug, 3, 120)

    # sections
    out_sections = []
    if not sections:
        errors.append("нет ни одного раздела: добавьте хотя бы один заголовок ##")
    if len(sections) > 24:
        errors.append(f"разделов {len(sections)}, допустимо не более 24")
    words = 0
    for s in sections:
        stitle = s["title"].strip()
        body = "\n".join(s["lines"]).strip()
        _range_error(errors, "заголовок раздела", stitle, 2, 120, s["line"])
        _range_error(errors, f"текст раздела «{stitle}»", body, 1, 20000, s["line"])
        words += len(re.findall(r"\w+", body))
        out_sections.append({"title": stitle, "body": body})

    # readingMinutes
    raw_rm = meta.get("reading_minutes", "").strip()
    reading = None
    if raw_rm:
        if re.fullmatch(r"\d+", raw_rm) and 1 <= int(raw_rm) <= 120:
            reading = int(raw_rm)
        else:
            errors.append("reading_minutes: нужно целое число 1-120")
    else:
        reading = min(120, max(1, math.ceil(words / 180)))

    if errors:
        return None, errors
    return {
        "title": title,
        "slug": slug,
        "description": description,
        "excerpt": excerpt,
        "category": category,
        "readingMinutes": reading,
        "status": "draft",
        "sections": out_sections,
    }, []


# ---------------------------------------------------------------- push

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None


def check_push_config(base_url, session):
    """-> текст ошибки или None."""
    if not base_url:
        return "не задан базовый URL: --base-url или переменная SMR_WEB_BASE_URL"
    if not session:
        return "не задана переменная SMR_WEB_ADMIN_SESSION (значение cookie admin_session)"
    try:
        u = urllib.parse.urlsplit(base_url)
        host = u.hostname or ""
    except ValueError:
        return "некорректный базовый URL"
    if u.scheme not in ("http", "https") or not host or u.username or u.password:
        return "базовый URL должен быть вида https://host[:port] без логина"
    local = host in LOCAL_HOSTS or host.endswith(".localhost")
    if u.scheme != "https" and not local:
        return "отказ: сессия не отправляется по незащищённому http; нужен https (http только для localhost, 127.0.0.1, ::1)"
    return None


def _default_opener(base_url):
    host = urllib.parse.urlsplit(base_url).hostname or ""
    handlers = [_NoRedirect()]
    if host in LOCAL_HOSTS or host.endswith(".localhost"):
        handlers.append(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener(*handlers)


def _request(opener, method, url, session, origin, data=None):
    headers = {"Cookie": "admin_session=" + session, "Origin": origin, "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with opener.open(req, timeout=TIMEOUT) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        try:
            return e.code, e.read()
        finally:
            e.close()


def _json(body):
    try:
        return json.loads(body.decode("utf-8"))
    except (ValueError, AttributeError, UnicodeDecodeError):
        return None


def _server_error(body):
    data = _json(body)
    if isinstance(data, dict) and data.get("error"):
        return str(data["error"])
    return None


def _read_back(opener, base, session, origin, payload):
    """-> (found_verified: bool, id, text)."""
    try:
        status, body = _request(opener, "GET", base + "/api/admin/materials", session, origin)
    except (OSError, ValueError) as e:
        return False, None, f"не удалось прочитать список материалов ({type(e).__name__})"
    if status != 200:
        return False, None, f"чтение списка материалов вернуло HTTP {status}"
    data = _json(body)
    articles = data.get("articles") if isinstance(data, dict) else None
    if not isinstance(articles, list):
        return False, None, "ответ списка материалов не содержит articles"
    art = next((a for a in articles if isinstance(a, dict) and a.get("slug") == payload["slug"]), None)
    if art is None:
        return False, None, "материал с таким slug в списке не найден"
    if art.get("status") != "draft":
        return False, art.get("id"), f"материал найден, но status={art.get('status')!r}, ожидался draft"
    got = [s.get("title") for s in art.get("sections") or [] if isinstance(s, dict)]
    if got != [s["title"] for s in payload["sections"]]:
        return False, art.get("id"), "материал найден, но заголовки разделов не совпадают с отправленными"
    return True, art.get("id"), ""


def push_draft(payload, base_url, session, opener=None):
    err = check_push_config(base_url, session)
    if err:
        return 2, err
    base = base_url.rstrip("/")
    u = urllib.parse.urlsplit(base)
    origin = f"{u.scheme}://{u.netloc}"
    opener = opener or _default_opener(base)
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    admin = base + "/admin/materials"

    try:
        status, body = _request(opener, "POST", base + "/api/admin/materials", session, origin, data)
    except (OSError, ValueError) as e:  # таймаут, обрыв, отказ соединения
        ok, mid, note = _read_back(opener, base, session, origin, payload)
        if ok:
            return 0, (f"ответ на создание не получен ({type(e).__name__}), но черновик найден на сайте и совпадает "
                       f"(id: {mid}). Открыть: {admin}")
        return 5, (f"ответ на создание не получен ({type(e).__name__}); проверка чтением: {note}. "
                   "Результат записи неизвестен: проверьте админку вручную до повторной отправки.")

    if status == 201:
        ok, mid, note = _read_back(opener, base, session, origin, payload)
        if not ok:
            return 5, f"сайт ответил 201, но проверка чтением не пройдена: {note}"
        return 0, f"черновик создан и проверен (id: {mid}). Опубликует владелец в редакторе: {admin}"
    if status == 409:
        return 3, "материал с таким slug уже существует; ничего не перезаписано"
    if status in (401, 403):
        return 4, f"сайт отклонил сессию или Origin (HTTP {status}); войдите в админку заново и обновите SMR_WEB_ADMIN_SESSION"
    detail = _server_error(body)
    return 5, f"сайт вернул HTTP {status}" + (f": {detail}" if detail else "")
