#!/usr/bin/env python3
"""Offline config checks. No URLs, keys, photos or remote APIs are fetched."""
from __future__ import annotations

import argparse
import json
import os
import re
from urllib.parse import urlsplit

import _config as cfgmod


def valid_url(value):
    if not isinstance(value, str):
        return False
    try:
        url = urlsplit(value)
        return url.scheme in ("http", "https") and bool(url.hostname) and not url.username
    except ValueError:
        return False


def validate(cfg, demo=False):
    errors, warnings = [], []
    effective = {}

    def get(key, default=None):
        return cfgmod.get(cfg, key, default)

    def text(key):
        value = get(key, "")
        return value.strip() if isinstance(value, str) else ""

    def flag(key, default=False):
        value = get(key, default)
        if type(value) is not bool:
            warnings.append(key + ": нужен bool; ветка считается выключенной")
            return False
        return value

    def warn_missing(branch, fields):
        missing = [key for key in fields if not text(key)]
        if missing:
            warnings.append(branch + ": не заполнены " + ", ".join(missing))
        return not missing

    if not isinstance(cfg, dict):
        return {"errors": ["Корень конфига должен быть словарём"], "warnings": [],
                "effective": {"base_article": False, "setup_required": True}}
    if type(get("schema_version", 1)) is not int or get("schema_version", 1) not in (1, 2):
        errors.append("schema_version: поддерживаются 1 (legacy) и 2")
    status = text("setup.status") or "draft"
    if status not in ("draft", "ready"):
        errors.append("setup.status: допустимы draft | ready")
    effective["setup_required"] = status != "ready"
    if not text("audience.profile"):
        warnings.append("audience.profile: уточни читателя до персонализированной статьи")

    for key in ("project.own_sources", "seo.data_sources", "voice.forbidden",
                "editorial.banned_words", "research.daily_balance"):
        values = get(key, [])
        if not isinstance(values, list) or any(not isinstance(v, str) for v in values):
            errors.append(key + ": нужен список строк")

    mode = text("article.length.mode") or "adaptive"
    lo, hi = get("article.length.min_words"), get("article.length.max_words")
    if mode not in ("adaptive", "range"):
        errors.append("article.length.mode: допустимы adaptive | range")
    elif mode == "range":
        if lo is None and hi is None:
            errors.append("article.length: range требует хотя бы одну заданную границу")
        for name, value in (("min_words", lo), ("max_words", hi)):
            if value is not None and (type(value) is not int or value <= 0):
                errors.append("article.length." + name + ": нужна положительная целая граница или null")
        if type(lo) is int and type(hi) is int and lo > hi:
            errors.append("article.length: min_words больше max_words")
    elif lo is not None or hi is not None:
        warnings.append("article.length: adaptive игнорирует границы; объём определяется задачей")
    effective["length_mode"] = mode

    cta_requested = flag("cta.enabled", bool(text("cta.offer") and text("cta.url")))
    effective["cta"] = False
    if cta_requested:
        complete = warn_missing("cta", ("cta.offer", "cta.url"))
        if text("cta.url") and not valid_url(text("cta.url")):
            warnings.append("cta.url: нужна http/https ссылка")
            complete = False
        effective["cta"] = complete

    transfer = flag("telegram.enabled") and flag("telegram.transfer_audience")
    effective["telegram"] = False
    if transfer:
        complete = warn_missing("telegram", ("telegram.channel_url", "telegram.value.kind",
                                  "telegram.value.description", "telegram.value.url", "telegram.value.source"))
        for key in ("telegram.channel_url", "telegram.value.url"):
            if text(key) and not valid_url(text(key)):
                warnings.append(key + ": нужна http/https ссылка")
                complete = False
        value_status = text("telegram.value.status") or "unverified"
        if value_status not in ("confirmed", "verified"):
            warnings.append("telegram.value: ценность не подтверждена; CTA выключен")
            complete = False
        if value_status == "verified" and not text("telegram.value.checked_at"):
            warnings.append("telegram.value.checked_at: отсутствует дата заявленной проверки")
            complete = False
        if value_status == "confirmed":
            warnings.append("telegram.value: подтверждение владельца не заменяет проверку ссылки перед выпуском")
        effective["telegram"] = complete

    effective["video"] = False
    video_requested = flag("video.enabled") and flag("video.embedding", True)
    if video_requested:
        channels = get("video.channels", [])
        valid_channels = isinstance(channels, list) and all(valid_url(v) for v in channels)
        if not valid_channels:
            warnings.append("video.channels: нужен список http/https ссылок; ветка выключена")
        sources = valid_channels and (bool(channels) or bool(text("video.catalog")))
        if not sources:
            warnings.append("video: нет каналов или каталога; основной текст доступен без видео")
        refreshed = bool(text("video.catalog_refreshed_at"))
        if not refreshed:
            warnings.append("video.catalog_refreshed_at: сначала обнови каталог; свежесть не подтверждена")
        fallback = text("video.no_match") or "skip"
        if fallback not in ("skip", "ask"):
            warnings.append("video.no_match: допустимы skip | ask; применяй skip")
        effective["video"] = bool(sources and refreshed)
        effective["video_no_match"] = fallback if fallback in ("skip", "ask") else "skip"

    image_requested = flag("image.enabled", bool(text("image.tool")))
    effective["image_prompt"] = image_requested
    effective["image_generation"] = image_requested and bool(text("image.tool"))
    effective["face"] = False
    if image_requested:
        if not text("image.tool"):
            warnings.append("image.tool: обложка будет промптом; генератор ещё не выбран")
        if flag("image.face.use"):
            effective["face"] = bool(text("image.face.reference")) and flag("image.face.consent_confirmed")
            if not effective["face"]:
                warnings.append("image.face: нужен предоставленный ref и ответ об использовании; делай без лица")
        low, high = get("image.headline_words_min"), get("image.headline_words_max")
        if (any(v is not None and (type(v) is not int or v < 1) for v in (low, high))
                or (type(low) is int and type(high) is int and low > high)):
            warnings.append("image.headline_words_min/max: некорректный ориентир; не ограничивай фразу им")

    adapter = text("cms.adapter") or "manual"
    publish_mode = text("publishing.mode") or "manual"
    if adapter not in ("manual", "smr-web", "wordpress", "ghost", "notion", "custom"):
        errors.append("cms.adapter: неизвестный адаптер")
    if publish_mode not in ("manual", "confirm", "automatic"):
        errors.append("publishing.mode: допустимы manual | confirm | automatic")
    if text("project.domain") in ("example.com", "example.org", "example.net"):
        demo = True
    # Скопированный пустой шаблон не становится рабочим лишь от переключателя ready.
    recipient_configured = bool(text("audience.profile") and text("project.domain"))
    ready = status == "ready" and recipient_configured and not demo
    adapter_ready = adapter != "manual" and flag("publishing.adapter_verified")
    authorized = bool(text("publishing.authorization_ref"))
    effective["external_adapter"] = ready and adapter_ready
    effective["automatic_publication"] = bool(ready and adapter_ready and authorized and publish_mode == "automatic")
    effective["publication_mode"] = publish_mode
    if publish_mode == "automatic" and not effective["automatic_publication"]:
        warnings.append("publishing: automatic недоступен без настроенного проекта, ready, реального адаптера и сохранённого разрешения; готовь черновик")
    if demo:
        warnings.append("Демо-конфиг не разрешает внешнюю публикацию")
    effective["base_article"] = not errors
    return {"errors": errors, "warnings": warnings, "effective": effective,
            "verification": "offline; доступность URL, права, картинка и CMS не проверены"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", help="Явный путь к конфигу получателя")
    args = parser.parse_args()
    path = cfgmod.find_config(args.config)
    if not path:
        result = {"errors": ["Конфиг не найден; запусти AUTOPILOT.md для выбранного проекта"],
                  "warnings": [], "effective": {"setup_required": True, "base_article": False}}
    else:
        with open(path, encoding="utf-8") as source:
            raw = source.read()
        try:
            import yaml
        except ImportError:
            # Зависимость необязательна; mini-loader читает только заявленную форму.
            unsupported = re.search(r"^[ \t]*[^#\n]+:[ \t]*[>|&*](?:[ \t#]|$)|^[ \t]*- [^\n]+:[ \t]", raw, re.M)
            if unsupported or "\t" in raw:
                result = {"errors": ["Без PyYAML нужен простой YAML: скаляры и списки строк, без блоков/якорей/словарей в списке"],
                          "warnings": [], "effective": {"base_article": False}}
                print(json.dumps(result, ensure_ascii=False, indent=2))
                return 1
        else:
            try:
                yaml.safe_load(raw)
            except Exception:
                result = {"errors": ["Некорректный YAML"], "warnings": [],
                          "effective": {"base_article": False}}
                print(json.dumps(result, ensure_ascii=False, indent=2))
                return 1
        result = validate(cfgmod.load_config(path), demo=os.path.basename(path) == "config.example.yaml")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
