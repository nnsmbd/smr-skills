"""Source-aware tables shared by the single research report renderer."""
from core import confined, read_json, verify_evidence
import research

AWARENESS = {"unaware":"потребность не осознана", "problem_aware":"осознаёт проблему", "solution_aware":"знает способы решения", "product_aware":"знает продукт", "most_aware":"готов выбирать условия"}
DIMENSIONS = {"message":"Посыл", "product":"Продукт", "hook":"Хук", "segment":"Предполагаемый сегмент", "need":"Предполагаемая потребность", "awareness":"Осознанность", "offer":"Оффер", "price":"Цена и условия", "format":"Формат", "cta":"CTA", "trust":"Доверие", "next_step":"Следующий шаг", "positioning":"Позиционирование", "landing":"Посадочная", "barrier":"Наблюдаемый барьер"}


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
                lines += [f"Выбрано {len(index['posts'])} уникальных публикаций и {len(index['comments'])} публичных комментариев. Повторные записи публикаций: {index['duplicate_occurrences']}. Число в профиле и число исследованных публикаций различаются.", "", "| Публикация | Формат / дата | Подпись | Лайки / комментарии / просмотры / plays |", "|---|---|---|---|"]
                for code, versions in list(index["posts"].items())[:12]:
                    post = versions[-1]; refs[post["raw_evidence_id"]] = verify_evidence(project, post["raw_evidence_id"])
                    metrics = "; ".join(f"{ {'likes':'лайки','comments':'комментарии','views':'просмотры','plays':'воспроизведения'}[name]}: {cell(post['metrics'][name]['value'])} ({post['metrics'][name]['observed_at']})" for name in ("likes", "comments", "views", "plays"))
                    lines.append(f"| [{code}]({post['url']}) | {cell(post['format_reported'])}; timestamp {cell(post['taken_at_timestamp'])} | {cell((post['caption'] or '')[:400])} | {metrics} |")
                lines += ["", "Метрики относятся к своим снимкам; отсутствующее значение не равно нулю. Возможное кэширование источником не исключено. Просмотры и реакции не показывают продажи.", ""]
                for versions in list(index["comments"].values())[:10]:
                    comment = versions[-1]; refs[comment["evidence_id"]] = verify_evidence(project, comment["evidence_id"])
                    lines += [f"- Комментарий {comment['id']} к публикации {comment.get('media_id') or comment.get('post_code', 'неизвестно')}: «{comment['text']}»; получен {comment['observed_at']}. [{comment['evidence_id']}]"]
                if index["comments"]: lines += ["", "Комментарии — ограниченная публичная выборка с сортировкой, модерацией и возможным смещением; авторы не считаются подтверждёнными покупателями.", ""]
                for operation, state in index["pagination"].items(): lines.append(f"- {operation}: страниц {len(state['pages'])}; продолжение API исчерпано: {state['complete']}; остановка: {state['stop_reason'] or 'нет' }.")
                for warning in index["warnings"]: lines.append("- Ограничение: " + warning)
                lines.append("")
    creative = analysis.get("creative_reviews", [])
    if creative:
        lines += ["## Креативы, сегменты и осознанность", "", "Сегменты и пять уровней осознанности ниже — интерпретации содержания, а не сведения из Ads Manager.", ""]
        for item in creative:
            lines += [f"### {names[item['competitor']]} · {item['asset_id']}", "", f"Уверенность: {labels[item['confidence']]}. Осознанность: {', '.join(AWARENESS[k] for k in item.get('awareness_levels', [])) or 'не определена'}.", ""]
            for key, value in item["dimensions"].items(): lines.append(f"- **{DIMENSIONS[key]}:** {cell(value)}")
            lines += ["", "Значение для нашего бизнеса: " + item["business_fit"], "Неизвестно: " + "; ".join(item["unknowns"]), ""]
            for anchor in item["anchors"]: lines.append("- Основание " + anchor["evidence_id"] + ": " + ("«" + anchor["quote"] + "»" if anchor.get("quote") else anchor["detail"]) + ("; выбранные кадры" if anchor.get("view_scope") == "sampled_frames" else ""))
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
            lines.append(f"| {names[row['competitor']]} / {row.get('asset_id', 'неизвестно')} | {inspection.get('decoder_verified', False)} | {inspection.get('media_state', 'unavailable')} | {viewed} | {inspection.get('audio_state', 'unavailable')} |")
        lines += ["", "Извлечённые кадры не равны просмотру полного видео. Извлечённый WAV не равен прослушанному или расшифрованному звуку. Визуальные выводы делает агент по открытым локальным изображениям; внешнего платного анализатора нет.", ""]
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
