"""One Russian REPORT.md per study (or per synthesis of approved studies), with verified local evidence and honest coverage."""
from __future__ import annotations
import argparse
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
from core import confined, load_config, now, read_json, slug, store, verify_evidence, write_json
import research

LABELS = {"ads": "Реклама", "creative": "Креативы", "social": "Социальные сети", "landing": "Посадочные", "funnel": "Воронка", "market": "Рынок и потребности"}

def studies(project, analysis):
    """{version: record} of the plans this report covers; a synthesis names two or more approved versions."""
    versions = analysis.get("studies")
    if not versions:
        record = research.current(project)
        return {record["version"]: record}, False
    if not isinstance(versions, list) or len(versions) < 2 or len(set(versions)) != len(versions):
        raise ValueError("Synthesis needs two or more distinct approved plan versions")
    slug(analysis.get("synthesis_id") or "")
    return {v: research.approved_record(project, v) for v in versions}, True

def scoped(project, analysis, item):
    if not analysis.get("studies"): return nullcontext()
    if item.get("study_version") not in analysis["studies"]:
        raise ValueError("Synthesis items need study_version from the selected studies")
    return research.pinned(project, item["study_version"])

def build(project, analysis):
    import analysis as grounding
    records, synthesis = studies(project, analysis)
    latest = records[max(records)]
    plan = latest["plan"]
    names = {c["id"]: c["name"] for r in records.values() for c in r["plan"]["competitors"]}
    mode_labels = {"adaptive":"Adaptive — адаптивный", "quick":"Quick Ads Scan — быстрый обзор рекламы", "deep":"Deep Marketing Research — глубокое маркетинговое исследование", "full":"Full Competitor Intelligence — полное конкурентное исследование"}
    confidence_labels = {"confirmed":"подтверждена", "unverified":"не подтверждена", "ambiguous":"неоднозначна"}
    key = (lambda item, c, m: (item, c, m)) if synthesis else (lambda item, c, m: (c, m))
    expected = {key(v, c["id"], m) for v, r in records.items() for c in r["plan"]["competitors"] for m in c["modules"]}
    coverage = analysis.get("coverage", [])
    seen = [key(c.get("study_version"), c["competitor"], c["module"]) for c in coverage]
    if len(set(seen)) != len(coverage) or set(seen) != expected:
        raise ValueError("Account for every approved competitor/module exactly once, including not checked")
    if not analysis.get("limitations"):
        raise ValueError("Explicit source/coverage limitations required")
    findings = analysis.get("findings", [])
    hypotheses = analysis.get("hypotheses", [])
    if not findings and not analysis.get("no_findings_reason"): raise ValueError("Provide supported findings or explain why none")
    refs = grounding.validate(project, analysis)
    for group in (findings, hypotheses):
        for item in group:
            with scoped(project, analysis, item):
                in_plan = {c["id"] for c in research.current(project)["plan"]["competitors"]}
                if item.get("competitor") not in in_plan or not item.get("evidence_ids"):
                    raise ValueError("Each material finding/hypothesis needs a scoped competitor and evidence")
                for eid in item["evidence_ids"]:
                    refs[eid] = verify_evidence(project, eid)
                    grounding.check_owner(project, item["competitor"], eid)
    for item in findings:
        if any(not item.get(k) for k in ("observation", "interpretation", "business_meaning")):
            raise ValueError("Finding needs observation, interpretation and business meaning")
    for item in findings:
        for identifier in item.get("ad_ids", []):
            if not str(identifier).isdigit(): raise ValueError("Example Ad IDs must be numeric")
            matched = False
            for eid in item["evidence_ids"]:
                try:
                    raw = json.loads(confined(project, refs[eid]["path"]).read_bytes())
                    candidates = raw.get("results", raw.get("searchResults", [raw])) if isinstance(raw, dict) else []
                    if any(isinstance(row,dict) and str(row.get("ad_archive_id", row.get("adArchiveID", ""))) == str(identifier) for row in candidates): matched = True
                except (ValueError, UnicodeError): pass
            if not matched: raise ValueError("Example Ad ID absent from supplied original evidence")
    for item in hypotheses:
        if any(not item.get(k) for k in ("title", "priority", "test", "why_for_business")):
            raise ValueError("Hypothesis needs priority, own-business fit and a possible test")
    for item in coverage:
        if item.get("status") not in {"observed", "partial", "unavailable", "not_checked"} or not item.get("detail"):
            raise ValueError("Coverage status/detail required")
        if item["status"] in {"observed", "partial"} and not item.get("evidence_ids"):
            raise ValueError("Observed coverage needs evidence")
        with scoped(project, analysis, item):
            for eid in item.get("evidence_ids", []):
                refs[eid] = verify_evidence(project, eid)
                grounding.check_owner(project, item["competitor"], eid)
    report_id = analysis["synthesis_id"] if synthesis else plan["id"]
    root = confined(project, "reports/" + report_id)
    path = root / "REPORT.md"
    if synthesis:
        lines = ["# Сводное конкурентное исследование: " + plan["brief"]["business"], "", "Дата подготовки: " + now(), ""]
    else:
        lines = ["# Конкурентное исследование: " + plan["brief"]["business"], "", "Дата подготовки: " + now(), ""]
    if plan.get("fixture_only"):
        lines += ["**Учебный пример. Все компании, объявления и наблюдения фиктивны. Реальных запросов и расходов API нет.**", ""]
    lines += ["## Главное", ""]
    for item in findings[:4]:
        lines.append(f"- {names[item['competitor']]}: {item['observation']} Для нашего бизнеса: {item['business_meaning']} [{', '.join(item['evidence_ids'])}]")
    if not findings: lines.append(analysis["no_findings_reason"])
    lines += ["", "## Что и зачем исследовали", "", f"Бизнес: {plan['brief']['business']}. Предложение: {plan['brief']['offer']}. Аудитория: {plan['brief']['audience']}.", f"Цель: {plan['brief']['goal']}"]
    for version, record in records.items():
        p = record["plan"]
        if synthesis:
            lines += ["", f"### {p['id']} · план версии {version}", "", f"Решение владельца: {record['authorization_ref']}." + ("" if record["business_context_matches_current"] else " Бизнес-контекст этой версии отличается от текущего (бриф перерегистрирован позже).")]
        lines += [f"GEO: {', '.join(p['geo'])}. Период: {p['period']['label']}. Режим: {mode_labels[p['mode']]}.", f"Утверждённый план: версия {version}; результат: {p['deliverable']}", ""]
        for c in p["competitors"]:
            lines.append(f"- **{c['name']}** — {c['type']}; {c['reason']}. Подтверждение: {confidence_labels.get(c['identity']['confidence'], c['identity']['confidence'])}. Страницы: {', '.join(c['identity']['urls'])}.")
    lines += ["", "## Охват и ограничения сбора", "", "| Конкурент | Направление | Состояние | Что проверено |", "|---|---|---|---|"]
    status_labels = {"observed": "проверено в указанной выборке", "partial": "частично", "unavailable": "недоступно", "not_checked": "не проверено"}
    for item in coverage:
        detail = item["detail"].replace("|", "\\|").replace("\n", " ")
        study = f" (v{item['study_version']})" if synthesis else ""
        lines.append(f"| {names[item['competitor']]}{study} | {LABELS[item['module']]} | {status_labels[item['status']]} | {detail} |")
    for version, record in records.items():
        p = record["plan"]
        for c in p["competitors"]:
            for country in p["geo"]:
                ads_path = confined(project, f"research/ads/{p['id']}-{c['id']}-{country}.json")
                if "ads" not in c["modules"] or not ads_path.is_file(): continue
                ads = read_json(ads_path)
                # Numbers are computed by collection code, not inferred from copy or card count.
                lines += ["", f"**{c['name']}, {country}:** {ads['unique_ads']} уникальных Ad ID; получено страниц: {len(ads['page_requests'])}; повторы: {ads['duplicate_occurrences']}. Пагинация: {'завершена в API' if ads['pagination_complete'] else 'не завершена'}. Числа API по страницам: {ads['api_counts_by_page']}. Полнота относительно оригинальной Meta: {'не установлена' if ads['coverage_vs_original_meta'] == 'unverified' else ads['coverage_vs_original_meta']}."]
                quality_path = ads_path.with_suffix(".quality.json")
                if quality_path.is_file():
                    quality = read_json(quality_path)
                    n, d = quality["control_ids_found"], quality["independent_control_ids"]
                    lines += ["", f"Контрольная выборка оригинальной Meta ({quality['original_observed_at']}): найдено {n} из {d} независимо подтверждённых ID. Это доля совпадения контрольных ID, не оценка полной выдачи Meta. Приблизительное число в интерфейсе: {quality['approximate_original_meta_count']}.", "", "| Контрольный Ad ID | Подтверждён в оригинале | Есть в API | Статус | Запуск | Текст | Медиа |", "|---|---|---|---|---|---|---|"]
                    labels = {"not_checked":"не проверено", "match":"совпало", "mismatch":"расхождение", "missing_api":"нет в API", "partial":"частично"}
                    for row in quality["rows"][:10]:
                        values = [labels.get(row[key+"_match"], "не проверено") for key in ("status", "start_date", "body", "media")]
                        lines.append(f"| {row['ad_id']} | {'да' if row['independent_control'] else 'не проверено'} | {'да' if row['api_present'] else 'нет'} | " + " | ".join(values) + " |")
    from report_sections import sections
    lines.append("")
    for index, version in enumerate(records):
        part = analysis
        if synthesis:
            part = {**analysis, **{k: [i for i in analysis.get(k, []) if i.get("study_version") == version] for k in ("creative_reviews", "comparisons")}}
            lines += [f"# Материалы исследования {records[version]['plan']['id']} (v{version})", ""]
        with (research.pinned(project, version) if synthesis else nullcontext()):
            lines += sections(project, part, refs, include_business=index == 0)
    if analysis.get("schema_version") != 2:
        lines += ["Импорт прежнего формата: точные якоря цитат/кадров в этой версии анализа не проверялись. Доказательства проверены по SHA256.", ""]
    lines += ["", "## Наблюдения и значение для бизнеса", ""]
    for item in findings:
        lines += [f"### {item.get('title', names[item['competitor']])}", "", "Наблюдение: " + item["observation"], "", "Интерпретация: " + item["interpretation"], "", "Значение для нашего бизнеса: " + item["business_meaning"], "", "Основание: " + ", ".join(item["evidence_ids"]) + "." + (f" Исследование: {records[item['study_version']]['plan']['id']} (v{item['study_version']})." if synthesis else ""), ""]
        if item.get("confidence"):
            labels = {"high":"высокая", "medium":"средняя", "low":"низкая"}
            lines += ["Уверенность: " + labels[item["confidence"]] + ". Неизвестно: " + "; ".join(item.get("unknowns", [])) + ".", ""]
        if item.get("ad_ids"):
            lines += ["Примеры в оригинальной Meta Ads Library: " + ", ".join(f"[Ad {identifier}](https://www.facebook.com/ads/library/?id={identifier})" for identifier in item["ad_ids"][:5]) + ".", ""]
    if hypotheses:
        lines += ["## Приоритетные гипотезы", ""]
        for item in hypotheses:
            lines += [f"### {item['priority']}. {item['title']}", "", "Почему подходит: " + item["why_for_business"], "Проверка в собственном маркетинге: " + item["test"], "Основание: " + ", ".join(item["evidence_ids"]) + ".", "Статус: предложение; внедрение ожидает отдельного разрешения владельца.", ""]
    else:
        lines += ["Подтверждённых оснований для полезных гипотез пока недостаточно.", ""]
    book = research.ledger(project)
    uncertain = sum(1 for r in book["requests"].values() if r["status"] != "ok" or "charged" not in r and r["reserved"] > 0)
    lines += ["## Что осталось неизвестным", ""] + ["- " + item for item in analysis["limitations"]]
    lines += ["", "CTR, CPA, ROAS, рекламные расходы и точные настройки аудитории конкурентов неизвестны. Срок активности объявления не доказывает прибыльность. Поля платформ API не подтверждают фактические плейсменты.", "", "## Расходы и доказательства", "", f"Кредиты за всё время рабочего проекта: учтено или зарезервировано {research.total(book)}; согласованный максимум — {plan['budget']['max_credits']}. Операций без подтверждённого результата/кредитной квитанции: {uncertain}." + (" Это имитация учёта; реальных расходов нет." if plan.get("fixture_only") else ""), ""]
    uncertain_usd = sum(1 for r in book["requests"].values() if research.money(r.get("reserved_usd", "0")) > 0 and "charged_usd" not in r)
    lines += [f"USD за всё время проекта: учтено или зарезервировано ${research.usd_total(book)}; максимум ${plan['budget'].get('max_usd', '0')}. Без точной квитанции по сумме: {uncertain_usd}. Кредиты ScrapeCreators и доллары TikHub учитываются отдельно; резерв не объявляется подтверждённым расходом.", ""]
    for eid, ref in sorted(refs.items()):
        relative = os.path.relpath(confined(project, ref["path"]), root)
        lines.append(f"- [{eid}]({relative}) — {ref['source_url'] or 'локальный источник'}; наблюдение {ref['observed_at']}; SHA256 `{ref['sha256']}`.")
    lines += ["", "Исходные ответы, полные рекламные записи и история хранятся отдельно в `.recon/research/`, доказательства — в `.recon/evidence/`. Изменение URL без проверки содержимого не считается изменением креатива.", ""]
    # Nothing is written until every check above has passed.
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.exists():
        previous = path.read_bytes()
        previous_hash = hashlib.sha256(previous).hexdigest()
        history = root / "history" / (previous_hash + ".md")
        history.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        history.write_bytes(previous); history.chmod(0o600)
    path.write_text("\n".join(lines), encoding="utf-8"); path.chmod(0o600)
    index = confined(project, "reports/index.json")
    records_index = read_json(index) if index.exists() else {}
    relative = str(path.relative_to(store(project)))
    records_index[relative] = {"path": relative, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "created_at": now(), "complete": True, "research_complete": all(i["status"] == "observed" for i in coverage), "plan_version": sorted(records) if synthesis else latest["version"], "evidence_ids": sorted(refs)}
    write_json(index, records_index)
    write_json(root / "analysis.json", analysis)
    return path

def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--project", required=True); parser.add_argument("--analysis", required=True)
    parser.add_argument("--studies", help="Comma-separated approved plan versions for a synthesis report; each claim then carries study_version")
    args = parser.parse_args()
    try:
        analysis = read_json(args.analysis)
        if args.studies: analysis["studies"] = [int(v) for v in args.studies.split(",")]
        print(json.dumps({"report": str(build(args.project, analysis)), "delivered": False}, ensure_ascii=False)); return 0
    except (ValueError, KeyError, OSError) as exc:
        print(json.dumps({"stopped": True, "detail": str(exc)}, ensure_ascii=False)); return 1

if __name__ == "__main__": raise SystemExit(main())
