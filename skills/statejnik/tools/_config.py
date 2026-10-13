#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_config.py - крошечный загрузчик config.yaml для инструментов «Скилла статей».

Зачем отдельный модуль. Инструменты config-driven: пороги и пути берутся из
config.yaml проекта. Но ставить ради этого PyYAML - лишняя зависимость. Здесь
самодостаточный мини-парсер ПОДМНОЖЕСТВА YAML, которого хватает для нашего
конфига: вложенные секции через отступы, скаляры (строки/числа/булевы),
инлайн-списки `[a, b]` и блочные списки (`- item`). Чистый stdlib.

Если в проекте уже стоит PyYAML - модуль использует его (точнее и полнее).
Если нет - падает на встроенный мини-парсер и продолжает работать.

Поддерживаемая форма конфига (всё опционально, берутся только нужные ключи):

    tools:
      originality:
        max_cosine: 0.50      # порог косинуса TF-IDF: выше → клон-риск
        max_ngram: 0.30       # порог Jaccard по n-граммам (дословные куски)
        ngram_n: 5            # длина словесной n-граммы
      read_aloud:
        max_sentence_words: 28
        max_word_len: 17
        max_consonant_run: 5
      cadence:
        max_per_1k: 8.0       # суммарная плотность AI-маркеров на 1000 слов
    voice:
      source: "./voice-samples" # папка с образцами голоса (опц., для калибровки)

Все функции чистые, кроме чтения самого файла конфига.
"""
from __future__ import annotations

import os
import re
import json


def find_config(explicit=None):
    """Явный путь либо scoped-конфиг текущего проекта; без обхода других проектов."""
    if explicit:
        # Ошибка явного пути не разрешает использовать другой профиль.
        return os.path.abspath(explicit) if os.path.isfile(explicit) else None
    scoped = os.path.join(os.getcwd(), ".statejnik", "config.yaml")
    if os.path.isfile(scoped):
        return scoped
    candidates = [os.path.join(os.getcwd(), "config.yaml")]
    here = os.path.dirname(os.path.abspath(__file__))
    skill_root = os.path.dirname(here)
    # Legacy skill/config.yaml ищем только при работе внутри самого навыка.
    try:
        in_skill = os.path.commonpath([os.path.realpath(os.getcwd()),
                                      os.path.realpath(skill_root)]) == os.path.realpath(skill_root)
    except ValueError:
        in_skill = False
    if in_skill:
        candidates.extend([os.path.join(here, "config.yaml"),
                           os.path.join(skill_root, "config.yaml")])
    for c in candidates:
        if os.path.isfile(c) and is_statejnik_config(load_config(c)):
            return c
    return None


def is_statejnik_config(data):
    """Отличить legacy профиль от случайного config.yaml приложения."""
    return (isinstance(data, dict)
            and isinstance(data.get("audience"), dict)
            and any(isinstance(data.get(key), dict) for key in ("voice", "cms")))


def load_config(path):
    """Прочитать конфиг в dict. Нет файла или ошибка чтения - пустой dict (работаем на дефолтах)."""
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
    except OSError:
        return {}
    # Если есть настоящий PyYAML - берём его, он надёжнее мини-парсера.
    try:
        import yaml  # type: ignore
        data = yaml.safe_load(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        pass
    return _mini_yaml(raw)


def get(cfg, dotted, default=None):
    """Достать вложенный ключ по точечному пути: get(cfg, 'tools.cadence.max_per_1k')."""
    node = cfg
    for part in dotted.split("."):
        if isinstance(node, dict) and part in node:
            node = node[part]
        else:
            return default
    return node if node is not None else default


# ── Мини-парсер YAML-подмножества (fallback, когда PyYAML недоступен) ────────────

def _scalar(token):
    """Привести строковый скаляр к bool/int/float/str/None, снять кавычки и хвостовой #комментарий."""
    s = token.strip()
    if not s:
        return ""
    s = _strip_comment(s)
    if len(s) >= 2 and s[0] in "\"'" and s[-1] == s[0]:
        if s[0] == '"':
            try:
                return json.loads(s)
            except (ValueError, TypeError):
                return s[1:-1]
        return s[1:-1].replace("''", "'")
    low = s.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if low in ("null", "~", "none", ""):
        return None
    if re.fullmatch(r"[-+]?\d+", s):
        return int(s)
    if re.fullmatch(r"[-+]?\d*\.\d+", s):
        return float(s)
    return s


def _strip_comment(token):
    """Удалить #комментарий вне кавычек, сохранив URL-фрагменты и # в строке."""
    quote, escaped = None, False
    for i, ch in enumerate(token):
        if quote:
            if escaped:
                escaped = False
            elif ch == "\\" and quote == '"':
                escaped = True
            elif ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#" and (i == 0 or token[i - 1].isspace()):
            return token[:i].rstrip()
    return token.strip()


def _split_top_commas(s):
    """Разбить строку по запятым верхнего уровня, уважая кавычки."""
    out, buf, quote, escaped = [], [], None, False
    for ch in s:
        if quote:
            buf.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\" and quote == '"':
                escaped = True
            elif ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
            buf.append(ch)
        elif ch == ",":
            out.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    if buf:
        out.append("".join(buf))
    return [p.strip() for p in out]


def _inline_list(token):
    inner = token.strip()[1:-1].strip()
    if not inner:
        return []
    return [_scalar(p) for p in _split_top_commas(inner)]


def _mini_yaml(raw):
    """
    Разобрать вложенные секции / скаляры / списки по отступам.

    Модель: стек кадров [indent, parent_dict, key]. Каждый кадр описывает «куда
    кладётся содержимое этого уровня» - в parent_dict под key. Ключ с пустым
    значением открывает новый уровень: его наполнение (вложенные ключи ИЛИ
    блочный список `- item`) определяется первой строкой-потомком. Поэтому dict
    создаётся лениво - только когда реально приходит вложенный `key:`, а список -
    когда приходит `- `. Так `voice.forbidden:` + `  - item` корректно становится
    списком на любой глубине.

    Покрывает наш config.yaml; экзотику YAML (якоря, многострочные блоки `|`/`>`)
    сознательно не трогает.
    """
    root = {}
    # base-кадр: всё верхнего уровня кладётся в root[None]→root напрямую через _put
    stack = [[-1, {"__root__": root}, "__root__"]]

    def _container(frame):
        """Лениво вернуть dict, лежащий в parent[key], создав его при нужде."""
        parent, key = frame[1], frame[2]
        cur = parent.get(key)
        if not isinstance(cur, dict):
            cur = {}
            parent[key] = cur
        return cur

    def _list(frame):
        """Лениво вернуть list, лежащий в parent[key], создав его при нужде."""
        parent, key = frame[1], frame[2]
        cur = parent.get(key)
        if not isinstance(cur, list):
            cur = []
            parent[key] = cur
        return cur

    for rawline in raw.splitlines():
        if not rawline.strip() or rawline.lstrip().startswith("#"):
            continue
        indent = len(rawline) - len(rawline.lstrip(" "))
        line = rawline.strip()

        # подняться до кадра, чей уровень строго меньше текущего отступа
        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()
        frame = stack[-1]

        # элемент блочного списка: «- value» - наполняет список текущего кадра
        if line.startswith("- ") or line == "-":
            item = _scalar(line[2:]) if len(line) > 2 else None
            _list(frame).append(item)
            continue

        if ":" not in line:
            continue
        key, _, rest = line.partition(":")
        key = key.strip()
        rest = _strip_comment(rest.strip())
        container = _container(frame)  # вложенный ключ → текущий уровень это dict

        if rest == "":
            # открыть новый уровень; чем он наполнится (dict/список) - решит потомок
            stack.append([indent, container, key])
            continue

        if rest.startswith("[") and rest.endswith("]"):
            container[key] = _inline_list(rest)
            continue

        container[key] = _scalar(rest)

    return root
