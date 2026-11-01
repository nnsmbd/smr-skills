"""Source-aware tables shared by the single research report renderer."""
from core import confined, read_json, verify_evidence
import research

AWARENESS = {"unaware":"потребность не осознана", "problem_aware":"осознаёт проблему", "solution_aware":"знает способы решения", "product_aware":"знает продукт", "most_aware":"готов выбирать условия"}
DIMENSIONS = {"message":"Посыл", "product":"Продукт", "hook":"Хук", "segment":"Предполагаемый сегмент", "need":"Предполагаемая потребность", "awareness":"Осознанность", "offer":"Оффер", "price":"Цена и условия", "format":"Формат", "cta":"CTA", "trust":"Доверие", "next_step":"Следующий шаг", "positioning":"Позиционирование", "landing":"Посадочная", "barrier":"Наблюдаемый барьер",
              "scenario":"Сценарий", "product_moment":"Момент продукта", "sensory":"Вкус, текстура, упаковка", "speech":"Речь и звук", "on_screen_text":"Текст в кадре", "emotion":"Эмоция", "comments":"Реакция в комментариях"}
CONFIDENCE = {"high":"высокая", "medium":"средняя", "low":"низкая"}
UNITS = {"ads":"объявления", "posts":"публикации", "videos":"видео", "creatives":"креативы", "comments":"комментарии"}


def cell(value):
    if value is None or value == "": return "неизвестно"
    if isinstance(value, (list, dict)): value = __import__("json").dumps(value, ensure_ascii=False)
    return str(value).replace("|", "\\|").replace("\n", " ")


def sections(project, analysis, refs, include_business=True):
    record = research.current(project); plan = record["plan"]
    names = {c["id"]:c["name"] for c in plan["competitors"]}
    labels = {"high":"высокая", "medium":"средняя", "low":"низкая"}
    lines = []; business = research.business_context(project)
    for eid in business["evidence_ids"]: refs[eid] = verify_evidence(project, eid)
    if include_business: lines += ["## Наш бизнес", "", f"**{plan['brief']['business']}**. {plan['brief']['offer']}", "", "Контекст покупки: " + plan['brief']['audience'], "Задача исследования: " + plan['brief']['goal'], ""]
    for key, value in business["brief"].items():
        if include_business and key not in {"business", "offer", "audience", "goal"}: lines.append(f"- { {'limitations':'Ограничения', 'products':'Продукты', 'prices':'Цены', 'geography':'География', 'positioning':'Позиционирование'}.get(key,key)}: {cell(value)}")
    if include_business: lines += ["", "Основание брифа: " + ", ".join(business["evidence_ids"]) + ". Неуказанные цены и условия собственного бизнеса не предполагаются.", ""]
    for c in plan["competitors"]:
        rows = []
        for country in plan["geo"]:
            path = confined(project, f"research/ads/{plan['id']}-{c['id']}-{country}.json")
            if not path.is_file(): continue
            import ads
            data = ads.verify_summary(project, read_json(path))
            # Each displayed source must still be intact. Derived summaries are local indexes.
            for versions in data["ads"].values():
                item = versions[-1]; refs[item["evidence_id"]] = verify_evidence(project, item["evidence_id"])
                rows.append((country, item))
        if rows:
            lines += [f"## Рекламные примеры: {c['name']}", "", "Ниже — до 12 примеров из собранной выборки. DPA-карточки не считаются отдельными Ad ID. Платформы указаны API; распределение показов по размещениям неизвестно.", "", "| Ad ID / GEO | Активность / запуск | Формат / платформы | Сообщение / CTA | Посадочная / карточки |", "|---|---|---|---|---|"]
            for country, item in rows[:12]:
                activity = "активно в API" if item["is_active"] is True else "неактивно в API" if item["is_active"] is False else "статус неизвестен"
                if item.get("long_running_attention_signal"): activity += f"; {item['active_age_days']} дней от запуска — сигнал внимания, не прибыльности"
                if item.get("date_status_warning"): activity += "; противоречие статуса/даты окончания"
                lines.append(f"| [Ad {item['ad_id']}]({item['meta_url']}) / {country} | {activity}; {cell(item.get('start_date_iso'))} | {cell(item['format_reported'])}; {cell(item['platforms_reported'])} | {cell((item['body'] or '')[:450])}; CTA: {cell(item['cta'])} | {cell(item['landing_url'])}; {item['card_count']} |")
            lines.append("")
        if "tikhub" in c.get("modules", {}).get("social", {}).get("sources", []):
            import instagram
            index = instagram.verify_index(project, c["id"])
            for row in instagram.approved_rows(project, record, c["id"]): instagram.cached_payload(project, row)
            if index["profiles"] or index["posts"] or index["comments"]:
                lines += [f"## Instagram и вопросы покупателей: {c['name']}", ""]
                if index["profiles"]:
                    user = index["profiles"][-1]; refs[user["evidence_id"]] = verify_evidence(project, user["evidence_id"])
                    lines += [f"[@{user['username']}](https://www.instagram.com/{user['username']}/): подписчики {cell(user['followers'])}; публикации в профиле {cell(user['posts_reported'])}. Снимок: {user['observed_at']}.", ""]
                lines += [f"Собрано {len(index['posts'])} уникальных публикаций (в таблице до 20) и {len(index['comments'])} публичных комментариев. Повторные записи публикаций: {index['duplicate_occurrences']}. Число в профиле и число исследованных публикаций различаются.", "", "| Публикация | Формат / дата | Подпись | Лайки / комментарии / просмотры / plays |", "|---|---|---|---|"]
                for code, versions in list(index["posts"].items())[:20]:
                    post = versions[-1]; refs[post["raw_evidence_id"]] = verify_evidence(project, post["raw_evidence_id"])
                    metrics = "; ".join(f"{ {'likes':'лайки','comments':'комментарии','views':'просмотры','plays':'play_count','ig_plays':'ig_play_count'}[name]}: {cell(post['metrics'][name]['value'])} ({post['metrics'][name]['observed_at']})" for name in ("likes", "comments", "views", "plays", "ig_plays") if name in post["metrics"])
                    lines.append(f"| [{code}]({post['url']}) | {cell(post['format_reported'])}; timestamp {cell(post['taken_at_timestamp'])} | {cell((post['caption'] or '')[:400])} | {metrics} |")
                lines += ["", "Метрики относятся к своим снимкам; отсутствующее значение не равно нулю. `play_count` может включать воспроизведения на Facebook, `ig_play_count` — только Instagram; сравнивай ролики по одному полю. Возможное кэширование источником не исключено. Охват и реакции — это внимание, а не продажи.", ""]
                kinds = {}
                for versions in index["comments"].values(): kinds.setdefault(instagram.comment_signal(versions[-1]["text"]), []).append(versions[-1])
                if index["comments"]:
                    lines += [f"Комментарии: всего {len(index['comments'])}; с текстом {len(kinds.get('text', []))}; только отметки друзей {len(kinds.get('tag_only', []))}; только эмодзи/символы {len(kinds.get('emoji_or_symbols', []))}. Отметки и эмодзи (часто розыгрыши) не считаются потребительскими сигналами.", ""]
                for comment in sorted(kinds.get("text", []), key=lambda c: -(c.get("like_count") or 0))[:15]:
                    refs[comment["evidence_id"]] = verify_evidence(project, comment["evidence_id"])
                    lines += [f"- Комментарий {comment['id']} к публикации {comment.get('media_id') or comment.get('post_code', 'неизвестно')} (лайков {cell(comment.get('like_count'))}): «{comment['text']}»; получен {comment['observed_at']}. [{comment['evidence_id']}]"]
                if index["comments"]: lines += ["", "Комментарии — ограниченная публичная выборка с сортировкой, модерацией и возможным смещением; авторы не считаются подтверждёнными покупателями.", ""]
                for operation, state in index["pagination"].items():
                    reached = "весь согласованный период получен" if (state["stop_reason"] or "").startswith("Period start reached") else f"продолжение API исчерпано: {state['complete']}"
                    lines.append(f"- {operation}: страниц {len(state['pages'])}; {reached}; остановка: {state['stop_reason'] or 'нет' }.")
                for warning in index["warnings"]: lines.append("- Ограничение: " + warning)
                lines.append("")
    creative = analysis.get("creative_reviews", [])
    if creative:
        lines += ["## Креативы, сегменты и осознанность", "", "Сегменты и пять уровней осознанности ниже — интерпретации содержания, а не сведения из Ads Manager.", ""]
        for item in creative:
            lines += [f"### {names[item['competitor']]} · {item['asset_id']}", "", f"Уверенность: {labels[item['confidence']]}. Осознанность: {', '.join(AWARENESS[k] for k in item.get('awareness_levels', [])) or 'не определена'}.", ""]
            for key, value in item["dimensions"].items(): lines.append(f"- **{DIMENSIONS[key]}:** {cell(value)}")
            lines += ["", "Значение для нашего бизнеса: " + item["business_fit"], "Неизвестно: " + "; ".join(item["unknowns"]), ""]
            for anchor in item["anchors"]: lines.append("- Основание " + anchor_text(anchor))
            lines.append("")
    import media
    media_rows = [(k,r) for k,r in research.ledger(project)["requests"].items() if r["study"] == plan["id"] and r["source"] == "media"]
    if media_rows:
        lines += ["## Что действительно просмотрено", "", "| Конкурент / объект | Файл проверен декодером | Материал | Просмотр | Звук |", "|---|---|---|---|---|"]
        for key, row in media_rows:
            inspection = row.get("inspection", {}); viewed = "не просмотрено"
            try:
                saved = media.verified_review(project, key)
                viewed = "выбранные кадры" if saved["view_scope"] == "sampled_frames" else "изображение"
                for eid in saved["evidence_ids"]: refs[eid] = verify_evidence(project, eid)
            except (ValueError, KeyError, OSError): pass
            audio = inspection.get("audio_state", "unavailable")
            try:
                transcript = media.verified_transcript(project, key); refs[transcript["evidence_id"]] = verify_evidence(project, transcript["evidence_id"])
                audio = f"локальная расшифровка ({transcript['language']}, приблизительно){', пусто' if transcript['empty'] else ''}"
            except (ValueError, KeyError, OSError): pass
            frames = len(inspection.get("frame_evidence_ids", []))
            lines.append(f"| {names[row['competitor']]} / {row.get('asset_id', 'неизвестно')} | {inspection.get('decoder_verified', False)} | {inspection.get('media_state', 'unavailable')} | {viewed}{f' ({frames} кадров)' if frames else ''} | {audio} |")
        lines += ["", "Извлечённые кадры не равны просмотру полного видео. Извлечённый WAV не равен прослушанному звуку; автоматическая расшифровка приблизительна, особенно для узбекского. Визуальные выводы делает агент по открытым локальным изображениям; внешнего платного анализатора нет.", ""]
    if analysis.get("comparisons"):
        lines += ["## Сравнение подходов и значение для нас", "", "| Критерий | Конкурент | Наблюдение | Значение для нашего бизнеса | Уверенность / неизвестное |", "|---|---|---|---|---|"]
        for item in analysis["comparisons"]: lines.append("| " + " | ".join(cell(v) for v in (item["criterion"], names[item["competitor"]], item["observation"], item["business_meaning"], labels[item["confidence"]] + "; " + "; ".join(item["unknowns"]))) + " |")
        lines.append("")
    rows = [r for r in research.ledger(project)["requests"].values() if r["study"] == plan["id"]]
    if rows:
        lines += ["## Выполнение источников", "", "| Источник | Операции | Ошибки / незавершённые | Среднее время ответа, сек |", "|---|---|---|---|"]
        for source in sorted({r["source"] for r in rows}):
            sample = [r for r in rows if r["source"] == source]
            times = [r["elapsed_seconds"] for r in sample if r.get("elapsed_seconds") is not None]
            elapsed = round(sum(times)/len(times),3) if times else None
            lines.append(f"| {source} | {len(sample)} | {sum(r['status'] != 'ok' for r in sample)} | {cell(elapsed)} |")
        lines += ["", "Время измерено локально; для подставленных ответов оно не характеризует скорость реального API.", ""]
    return lines


def anchor_text(anchor):
    if anchor.get("kind") == "visual": return f"{anchor['evidence_id']}: {anchor['detail']} (выбранные кадры, не полный просмотр)" if anchor.get("view_scope") == "sampled_frames" else f"{anchor['evidence_id']}: {anchor['detail']}"
    if anchor.get("kind") == "transcript": return f"{anchor['evidence_id']}: «{anchor['quote']}» (автоматическая расшифровка, приблизительно)"
    return f"{anchor['evidence_id']}: «{anchor['quote']}»" + (f" (`{anchor['pointer']}`)" if anchor.get("pointer") else "")


def completeness(project, analysis, records, synthesis):
    """Required blocks come from the approved plan (its companies and modules), not from what happened to be collected.
    A planned direction that was not collected, or materials left unreviewed, keep the report partial."""
    import analysis as grounding
    latest = records[max(records)]; plan = latest["plan"]
    studies = {r["plan"]["id"] for r in records.values()}
    rows = [r for r in research.ledger(project)["requests"].values() if r["study"] in studies]
    ok = [r for r in rows if r["status"] == "ok"]
    companies = {c["id"]: c for r in records.values() for c in r["plan"]["competitors"]}
    roles = {cid: c.get("role") for cid, c in companies.items()}
    others = {cid for cid, role in roles.items() if role and role != "own"}
    planned = lambda test: [cid for cid, c in companies.items() if any(test(m, spec) for m, spec in c["modules"].items())]
    social = planned(lambda m, spec: m == "social")
    required = {}
    if "own" in roles.values(): required.update(own="наш бренд в плане", audience="наш бренд в плане")
    if others: required["competitors"] = "в плане есть конкуренты"
    if planned(lambda m, spec: m == "ads"): required["ads"] = "Meta Ads в плане"
    if planned(lambda m, spec: m in {"landing", "funnel"}): required["landing"] = "посадочные в плане"
    if social: required["instagram"] = "Instagram в плане"
    if planned(lambda m, spec: m == "social" and "comments" in spec.get("operations", [])) or planned(lambda m, spec: m == "market"): required["consumers"] = "комментарии или отзывы в плане"
    has_video = any((r.get("inspection") or {}).get("kind") == "video" for r in ok if r["source"] == "media")
    for cid in social:
        try: has_video = has_video or any(v[-1].get("is_video") for v in __import__("instagram").summary(project, cid)["posts"].values())
        except (ValueError, KeyError, OSError): pass
    if planned(lambda m, spec: m == "creative") and (has_video or social): required["video"] = "креативы и видео в плане"
    if len(others) >= 2: required["comparison"] = "два и более конкурента"
    found = {}
    for item in analysis.get("findings", []): found.setdefault(item["block"], []).append(item)
    if analysis.get("comparisons"): found.setdefault("comparison", []).extend(analysis["comparisons"])
    notes = analysis.get("block_notes", {})
    blocks = {block: "verified" if found.get(block) else "missing" for block in required}
    reasons = [f"блок «{grounding.BLOCKS[b]}» без подтверждённого вывода" + (f" ({notes[b]})" if notes.get(b) else "") for b, state in blocks.items() if state == "missing"]
    for cid, c in companies.items():
        for module in c["modules"]:
            if not any(r["competitor"] == cid and r["module"] == module for r in ok):
                reasons.append(f"{c['name']}: направление «{module}» в плане, но данных не собрано")
    for sample in analysis.get("samples", []):
        if sample["unit"] in grounding.FULL_REVIEW_UNITS and sample["reviewed"] + sample.get("unavailable", 0) < sample["population"]:
            reasons.append(f"{companies[sample['competitor']]['name']}: разобрано {sample['reviewed']} из {sample['population']} ({UNITS[sample['unit']]})")
    stage = plan.get("stage", {}).get("number")
    if synthesis: reasons.append("сводка нескольких study ID (прежний формат), а не одно поэтапное исследование")
    elif stage != 6 and not (not stage and plan["mode"] == "quick"):
        # A Quick Ads Scan is one plan by design; deeper research must reach stage 6.
        reasons.append("план не на этапе 6" if stage else "глубокое исследование без этапов")
    gaps = [c for c in analysis.get("coverage", []) if c["status"] != "observed"]
    if gaps: reasons.append(f"неполный охват источников: {len(gaps)}")
    failed = [r for r in rows if r["status"] != "ok"]
    if failed: reasons.append(f"запросов с ошибкой или без результата: {len(failed)}")
    table = ["", "## Проверенность блоков", "", "| Блок | Почему обязателен | Состояние | Выводов |", "|---|---|---|---|"]
    for block, why in required.items():
        table.append(f"| {grounding.BLOCKS[block]} | {why} | {'подтверждён доказательствами' if blocks[block] == 'verified' else 'не подтверждён'} | {len(found.get(block, []))} |")
    table += ["", "Обязательные блоки определяются по утверждённому плану. Блок подтверждён, если в нём есть вывод, опирающийся на источник подходящего вида (реклама — на Ads, Instagram — на данные Instagram, потребители — на комментарии или отзывы, видео — на проверенные кадры или расшифровку). Это проверяет связь с источником, а не истинность рассуждений.", ""]
    return {"complete": not reasons, "reasons": reasons, "blocks": blocks, "table": table}


def stage_history(project, plan):
    if not plan.get("stage"): return []
    lines = ["", "## Этапы исследования", "", "| Этап | План | Запросы / ошибки | Расходы | Решение владельца |", "|---|---|---|---|---|"]
    for number, name in research.STAGES.items():
        if number == 1:
            lines.append(f"| 1. {name} | первая утверждённая версия | — | — | план утверждён |"); continue
        receipt = research.stage_receipt(project, plan["id"], number)
        skipped = next((i["reason"] for i in plan["stage"].get("skipped", []) if i["number"] == number), None)
        if not receipt:
            current = number == plan["stage"]["number"]
            lines.append(f"| {number}. {name} | {'текущий' if current else 'пропущен: ' + skipped if skipped else 'не выполнен'} | — | — | — |"); continue
        a = receipt["accounting"]
        lines.append(f"| {number}. {name} | v{receipt['plan_version']} | {a['requests']} / {len(a['failed_or_pending'])} | {a['credits']} кр.; ${a['usd']} | {'принят: ' + receipt['authorization_ref'] if receipt.get('accepted_by') else 'ожидает решения'} |")
    return lines + ["", "Данные всех этапов хранятся в одном исследовании; доказательства прежних этапов проверяются тем же механизмом, что и новые.", ""]


def profiles(plan):
    if not any(c.get("role") for c in plan["competitors"]): return []
    lines = ["", "## Кого и зачем исследовали", "", "| Компания | Роль | Приоритет | Зачем исследуем | Соответствие нашему продукту |", "|---|---|---|---|---|"]
    for c in sorted(plan["competitors"], key=lambda c: list(research.ROLES).index(c.get("role", "own"))):
        relevance = c.get("relevance") or {}
        lines.append(f"| {c['name']} | {research.ROLES.get(c.get('role'), c['type'])} | {research.PRIORITIES.get(relevance.get('priority'), '—')} | {cell(relevance.get('why', c['reason']))} | {cell(relevance.get('product_fit', 'наш продукт'))} |")
    return lines + ["", "Косвенные и зарубежные компании — ориентиры по коммуникации, а не прямые конкуренты за ту же полку.", ""]


def samples_table(analysis, names):
    samples = analysis.get("samples", [])
    if not samples: return []
    lines = ["", "## Охват материалов", "", "Реклама, публикации, видео и креативы разбираются полностью; выборкой могут быть только комментарии.", "", "| Компания | Единица | Доступно | Собрано инструментом | Выбрано | Разобрано | Недоступно | Как выбирали | Слои |", "|---|---|---|---|---|---|---|---|---|"]
    for s in samples:
        gap = f"{s.get('unavailable', 0)} ({cell(s.get('unavailable_reason'))})" if s.get("unavailable") else "0"
        lines.append(f"| {names[s['competitor']]} | {UNITS[s['unit']]} | {s['population']} | {s.get('collected_by_tool', '—')} | {s['selected']} | {s['reviewed']} | {gap} | {cell(s['method'])} | {cell(', '.join(s['strata']))} |")
    biased = [s for s in samples if set(s["strata"]) <= {"top", "viral", "топ"}]
    if biased: lines += ["", "Внимание: выборка " + ", ".join(f"{names[s['competitor']]} ({UNITS[s['unit']]})" for s in biased) + " составлена только из самых популярных материалов; выводы о типичном контенте по ней не делаются."]
    return lines + [""]


def findings_v3(findings, names):
    import analysis as grounding
    lines = []
    for kind, title in grounding.KINDS.items():
        group = [f for f in findings if f["kind"] == kind]
        if not group: continue
        lines += ["", "## " + title, ""]
        for block, block_title in grounding.BLOCKS.items():
            items = [f for f in group if f["block"] == block]
            if not items: continue
            lines += [f"### {block_title}", ""]
            for item in items:
                lines += [f"#### {item['title']}", "", f"**Компания:** {names[item['competitor']]}.", "", "**Факт.** " + item["observation"]]
                if item.get("sample"): lines[-1] += f" Встречается: {item['sample']['matched']} из {item['sample']['of']} ({item['sample']['unit']})."
                sources = [anchor_text(a) for a in item["anchors"]]
                links = [f"[Ad {i}](https://www.facebook.com/ads/library/?id={i})" for i in item.get("ad_ids", [])[:5]] + [f"[{c}](https://www.instagram.com/p/{c}/)" for c in item.get("post_codes", [])[:5]]
                lines += ["", "**Источник.** " + "; ".join(sources) + (". Примеры: " + ", ".join(links) if links else "") + ".", "", "**Интерпретация.** " + item["interpretation"], "", "**Альтернативное объяснение.** " + item["alternative"], "", "**Значение для нашего бизнеса.** " + item["business_meaning"], "", f"**Уверенность:** {CONFIDENCE[item['confidence']]}. Неизвестно: " + "; ".join(item["unknowns"]) + ".", ""]
    return lines
