"""Approved research scope and durable, fail-closed request accounting (stdlib)."""
from __future__ import annotations
import argparse
from contextlib import contextmanager
import datetime as dt
import fcntl
import hashlib
import json
import math
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlparse
from core import confined, now, read_json, slug, write_json, project_root

MODES = {
    "quick": {"ads": "scan"},
    "deep": {"ads": "deep", "creative": "deep", "social": "sample", "landing": "sample"},
    "full": {"ads": "deep", "creative": "deep", "social": "sample", "landing": "deep", "funnel": "deep"},
    "adaptive": {},
}
MODULES = {"ads", "creative", "social", "landing", "funnel", "market"}
# A staged study keeps one id per researched brand; each stage is an approved plan version of it.
STAGES = {1: "План и согласование", 2: "Наш бренд и аудитория", 3: "Выбор и подтверждение конкурентов", 4: "Meta Ads", 5: "Instagram и потребители", 6: "Сравнение и итоговый REPORT.md"}
ROLES = {"own": "наш бренд", "direct": "прямой", "indirect": "косвенный", "foreign": "зарубежный ориентир"}
PRIORITIES = {"key": "ключевой", "secondary": "второстепенный", "reference": "ориентир"}

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()

def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0

@contextmanager
def locked(project):
    path = confined(project, "research/state.lock")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open("a") as stream:
        path.chmod(0o600)
        fcntl.flock(stream, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)

def ledger(project):
    path = confined(project, "research/ledger.json")
    return read_json(path) if path.exists() else {"schema_version": 2, "requests": {}}

def total(book):
    # Missing/uncertain receipts keep the full reservation, including crashes and errors.
    return sum(row.get("charged", row["reserved"]) for row in book["requests"].values())

def money(value):
    if isinstance(value, bool): raise ValueError("USD must be a finite nonnegative decimal")
    try: amount = Decimal(str(value))
    except (InvalidOperation, ValueError): raise ValueError("Invalid USD value") from None
    if not amount.is_finite() or amount < 0: raise ValueError("Invalid USD value")
    return amount

def usd_total(book):
    return sum((money(row.get("charged_usd", row.get("reserved_usd", "0"))) for row in book["requests"].values()), Decimal("0"))

def record_business(project, brief, evidence_ids):
    """A source-backed business brief is prepared before competitor selection/approval."""
    from core import verify_evidence
    if any(not brief.get(k) for k in ("business", "audience", "offer", "goal")) or not evidence_ids:
        raise ValueError("Business context needs business/audience/offer/goal and source evidence")
    for eid in evidence_ids: verify_evidence(project, eid)
    content = {"brief": brief, "evidence_ids": sorted(set(evidence_ids))}
    record = {**content, "digest": digest(content), "project": str(project_root(project)), "recorded_at": now()}
    with locked(project):
        path = confined(project, "research/business/current.json")
        if path.exists():
            old = read_json(path)
            write_json(confined(project, "research/business/history/" + old["digest"] + ".json"), old)
        write_json(path, record)
    return record

def business_context(project):
    from core import verify_evidence
    record = read_json(confined(project, "research/business/current.json"))
    if record.get("project") != str(project_root(project)) or digest({"brief": record["brief"], "evidence_ids": record["evidence_ids"]}) != record["digest"]:
        raise ValueError("Business context changed or belongs to another project")
    for eid in record["evidence_ids"]: verify_evidence(project, eid)
    return record

def validate_plan(plan):
    def check_secrets(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key.lower() in {"api_key", "password", "access_token", "refresh_token", "cookies", "session", "authorization", "x-api-key", "api_hash"}:
                    raise ValueError("Credentials/session data must never be stored in research plans")
                check_secrets(item)
        elif isinstance(value, list):
            for item in value: check_secrets(item)
    check_secrets(plan)
    if plan.get("schema_version") != 2 or plan.get("mode") not in MODES:
        raise ValueError("Plan schema_version=2 and mode quick/deep/full/adaptive required")
    slug(plan["id"])
    for name in ("business", "audience", "offer", "goal"):
        if not plan.get("brief", {}).get(name):
            raise ValueError("Plan brief needs " + name)
    if not plan.get("geo") or not plan.get("period", {}).get("label") or not plan.get("deliverable"):
        raise ValueError("State GEO, period and deliverable")
    for geo in plan["geo"]:
        if geo != "ALL" and (len(geo) != 2 or not geo.isalpha() or not geo.isupper()):
            raise ValueError("Use country codes such as UZ, or a separate ALL scope")
    if plan["period"].get("start_date"): dt.date.fromisoformat(plan["period"]["start_date"])
    if plan["period"].get("end_date"): dt.date.fromisoformat(plan["period"]["end_date"])
    if plan["period"].get("start_date", "") > plan["period"].get("end_date", "9999-12-31"): raise ValueError("Period start is after end")
    budget = plan.get("budget", {})
    if not all(number(budget.get(k)) for k in ("expected_credits", "max_credits")):
        raise ValueError("Explicit nonnegative expected/max credits required")
    if budget["expected_credits"] > budget["max_credits"]:
        raise ValueError("Expected expense exceeds maximum")
    if money(budget.get("expected_usd", "0")) > money(budget.get("max_usd", "0")):
        raise ValueError("Expected USD exceeds maximum USD")
    competitors = plan.get("competitors", [])
    if not competitors or len({c["id"] for c in competitors}) != len(competitors):
        raise ValueError("Choose distinct competitors")
    for c in competitors:
        slug(c["id"])
        for field in ("name", "type", "reason", "identity", "modules"):
            if not c.get(field): raise ValueError("Competitor missing " + field)
        if not c["identity"].get("confidence") or not c["identity"].get("urls"):
            raise ValueError("Record identity confidence and exact public pages")
        for url in c["identity"]["urls"]:
            parsed = urlparse(url)
            if parsed.scheme not in {"https", "http"} or not parsed.hostname or parsed.username or parsed.password:
                raise ValueError("Invalid identity URL")
        identity = c["identity"]
        if identity.get("page_id") and not str(identity["page_id"]).isdigit():
            raise ValueError("Facebook Page ID must be numeric")
        for module, spec in c["modules"].items():
            if module not in MODULES or not spec.get("depth") or not spec.get("sources"):
                raise ValueError("Module needs depth and explicit sources")
            if not isinstance(spec.get("max_units"), int) or isinstance(spec["max_units"], bool) or spec["max_units"] < 1:
                raise ValueError("Module max_units must be a positive integer")
            if module == "social" and "tikhub" in spec["sources"]:
                if not spec.get("operations") or not set(spec["operations"]) <= {"profile", "posts", "reels", "details", "comments"}:
                    raise ValueError("Select explicit TikHub operations")
                for field, ceiling in (("max_pages", 1000), ("page_size", 100), ("max_posts", 10000), ("max_comments", 10000)):
                    if not isinstance(spec.get(field), int) or isinstance(spec[field], bool) or not 1 <= spec[field] <= ceiling:
                        raise ValueError("TikHub needs bounded pages, page size, posts and comments")
                if "max_comments_per_post" in spec and (not isinstance(spec["max_comments_per_post"], int) or isinstance(spec["max_comments_per_post"], bool) or not 1 <= spec["max_comments_per_post"] <= spec["max_comments"]):
                    raise ValueError("max_comments_per_post must be 1..max_comments")
                if not identity.get("instagram_username"): raise ValueError("TikHub requires exact Instagram identity")
            if module == "ads":
                if not spec.get("operations") or not set(spec["operations"]) <= {"companies", "company_ads", "details", "search_ads"}:
                    raise ValueError("Select explicit Ads operations")
                if not isinstance(spec.get("max_pages"), int) or isinstance(spec["max_pages"], bool) or spec["max_pages"] < 1:
                    raise ValueError("Ads needs a pagination ceiling")
            if module == "creative" and "max_frames" in spec:
                if not isinstance(spec["max_frames"], int) or isinstance(spec["max_frames"], bool) or not 3 <= spec["max_frames"] <= 600:
                    raise ValueError("creative.max_frames must be 3–600")
    if "stage" in plan: validate_stage(plan)
    return plan

def validate_stage(plan):
    """A staged plan says which stage it executes, what it collects and why each company is studied."""
    stage = plan["stage"]
    if not isinstance(stage, dict) or stage.get("number") not in STAGES or stage["number"] == 1:
        raise ValueError("Stage number 2–6 required; stage 1 is the proposal and its approval")
    collect = stage.get("collect")
    if not isinstance(collect, list) or not set(collect) <= MODULES:
        raise ValueError("stage.collect lists the modules this stage may request (empty for no collection)")
    for module, operations in stage.get("operations", {}).items():
        if module not in collect or not isinstance(operations, list) or not operations:
            raise ValueError("stage.operations narrows modules listed in stage.collect")
    for item in stage.get("skipped", []):
        if item.get("number") not in STAGES or not item.get("reason"): raise ValueError("A skipped stage needs its number and reason")
    if "reopen" in stage and (not isinstance(stage["reopen"], dict) or not str(stage["reopen"].get("reason", "")).strip()):
        raise ValueError("Reopening an accepted stage needs stage.reopen.reason shown to the owner")
    roles = {c["id"]: c.get("role") for c in plan["competitors"]}
    if not any(role == "own" for role in roles.values()): raise ValueError("A staged study includes our own brand with role=own")
    for c in plan["competitors"]:
        if c.get("role") not in ROLES: raise ValueError("Competitor role must be own, direct, indirect or foreign")
        if c["role"] == "own": continue
        relevance = c.get("relevance") or {}
        if relevance.get("priority") not in PRIORITIES or not relevance.get("why") or not relevance.get("product_fit"):
            raise ValueError("Explain why each competitor is studied: relevance.priority/why/product_fit")
    if stage["number"] == 2 and any(roles[c["id"]] != "own" and set(c["modules"]) & set(collect) for c in plan["competitors"]):
        raise ValueError("Stage 2 collects only our own brand; competitors come in stage 3")

def stage_path(project, study, number):
    return confined(project, f"research/stages/{slug(study)}/{number}.json")

def stage_receipt(project, study, number):
    path = stage_path(project, study, number)
    return read_json(path) if path.is_file() else None

def latest_approved_stage_version(project, study, number):
    """Newest approved plan version that executes this stage; its report is the one that must be accepted."""
    versions = []
    for path in confined(project, "research/approvals").glob("*.json"):
        try: record = read_json(confined(project, f"research/plans/{path.stem}.json"))
        except (OSError, ValueError): continue
        receipt = read_json(path)
        if receipt.get("decision") == "approved" and receipt.get("digest") == record["digest"] and record["plan"]["id"] == study and record["plan"].get("stage", {}).get("number") == number:
            versions.append(record["version"])
    return max(versions, default=None)

def stage_accepted(project, study, number):
    """Accepted means: the owner accepted the report of the newest approved version of this stage."""
    receipt = stage_receipt(project, study, number) or {}
    return bool(receipt.get("accepted_by")) and receipt.get("plan_version") == latest_approved_stage_version(project, study, number)

def check_stage_transition(project, plan, previous):
    """Stages advance one at a time and only after the owner accepted the previous stage report.
    An accepted stage is reopened only by an explicit stage.reopen.reason that the owner approves."""
    number = plan["stage"]["number"]
    skipped = {item["number"] for item in plan["stage"].get("skipped", [])}
    earlier = previous["plan"].get("stage", {}).get("number") if previous and previous["plan"]["id"] == plan["id"] else None
    accepted = (stage_receipt(project, plan["id"], number) or {}).get("accepted_by")
    if plan["stage"].get("reopen"):
        if not accepted or (earlier is not None and number != earlier):
            raise ValueError("Only the latest accepted stage can be reopened; otherwise revise the stage or propose the next one")
        return
    if accepted: raise ValueError(f"Stage {number} is accepted; propose the next stage or reopen it with stage.reopen.reason")
    if earlier is None:
        missing = [n for n in range(2, number) if n not in skipped and not stage_accepted(project, plan["id"], n)]
        if missing: raise ValueError("Start the staged study at stage 2 or record skipped stages with reasons: " + ", ".join(map(str, missing)))
        return
    if number < earlier or number > earlier + 1 + len({n for n in skipped if earlier < n < number}):
        raise ValueError("Stages advance one at a time; revise the current stage or propose the next one")
    if number > earlier and not stage_accepted(project, plan["id"], earlier):
        raise ValueError(f"Stage {earlier} report is not accepted by the owner yet; stop and wait")

def check_stage_request(record, competitor, module, request):
    plan = record["plan"]
    if "stage" not in plan: return
    stage = plan["stage"]
    if module not in stage["collect"]:
        raise ValueError(f"Stage {stage['number']} does not collect {module}; propose the stage that does")
    allowed = stage.get("operations", {}).get(module)
    if allowed and request.get("operation") not in allowed:
        raise ValueError(f"Stage {stage['number']} allows only {', '.join(allowed)} for {module}")
    role = next(c.get("role") for c in plan["competitors"] if c["id"] == competitor)
    if stage["number"] == 2 and role != "own": raise ValueError("Stage 2 collects only our own brand")

def propose(project, plan):
    business = business_context(project)
    if any(plan.get("brief", {}).get(k) != business["brief"].get(k) for k in ("business", "audience", "offer", "goal")):
        raise ValueError("Plan brief differs from prepared business context")
    if _PINNED: raise ValueError("Historical plan is read-only; propose outside synthesis checks")
    plan = {**plan, "business_context_digest": business["digest"]}
    validate_plan(plan)
    with locked(project):
        index = confined(project, "research/current.json")
        previous = read_json(index) if index.exists() else None
        if "stage" in plan: check_stage_transition(project, plan, previous)
        version = (previous["version"] + 1) if previous else 1
        record = {"version": version, "project": str(project_root(project)), "plan": plan, "digest": digest(plan), "created_at": now()}
        write_json(confined(project, f"research/plans/{version}.json"), record)
        write_json(index, record)
    return record

_PINNED = []  # approved historical plans opened read-only for synthesis checks

def approved_record(project, version):
    """An earlier approved plan version, with the same provenance checks as current()."""
    if isinstance(version, bool) or not isinstance(version, int) or version < 1:
        raise ValueError("Plan version must be a positive integer")
    record = read_json(confined(project, f"research/plans/{version}.json"))
    if record.get("version") != version or record["project"] != str(project_root(project)) or digest(record["plan"]) != record["digest"]:
        raise ValueError("Plan modified or copied from another project; propose and approve again")
    validate_plan(record["plan"])
    receipt_path = confined(project, f"research/approvals/{version}.json")
    receipt = read_json(receipt_path) if receipt_path.is_file() else {}
    if receipt.get("digest") != record["digest"] or receipt.get("decision") != "approved" or receipt.get("project") != record["project"]:
        raise ValueError("This exact plan version is not approved")
    if not receipt.get("authorization_ref") or not receipt.get("approved_by"):
        raise ValueError("Missing human authorization provenance")
    return {**record, "authorization_ref": receipt["authorization_ref"],
            "business_context_matches_current": record["plan"].get("business_context_digest") == business_context(project)["digest"]}

@contextmanager
def pinned(project, version):
    """Read evidence through an earlier approved plan; requests and approvals stay blocked."""
    _PINNED.append(approved_record(project, version))
    try:
        yield _PINNED[-1]
    finally:
        _PINNED.pop()

def current(project, approved=True):
    if _PINNED:
        if not approved: raise ValueError("Historical plan is read-only; propose and approve through research/current.json")
        return _PINNED[-1]
    record = read_json(confined(project, "research/current.json"))
    if record["project"] != str(project_root(project)) or digest(record["plan"]) != record["digest"]:
        raise ValueError("Plan modified or copied from another project; propose and approve again")
    validate_plan(record["plan"])
    if record["plan"].get("business_context_digest") != business_context(project)["digest"]:
        raise ValueError("Business context changed; prepare and approve an updated plan")
    if approved:
        receipt = read_json(confined(project, f"research/approvals/{record['version']}.json"))
        if receipt.get("digest") != record["digest"] or receipt.get("decision") != "approved" or receipt.get("project") != record["project"]:
            raise ValueError("This exact plan version is not approved")
        if not receipt.get("authorization_ref") or not receipt.get("approved_by"):
            raise ValueError("Missing human authorization provenance")
    return record

def approve(project, version, plan_digest, actor, authorization_ref):
    if not actor.strip() or not authorization_ref.strip():
        raise ValueError("Record the actual human and source of their explicit decision")
    with locked(project):
        record = current(project, approved=False)
        if record["version"] != version or record["digest"] != plan_digest:
            raise ValueError("Stale decision; show the current proposal")
        if total(ledger(project)) > record["plan"]["budget"]["max_credits"] or usd_total(ledger(project)) > money(record["plan"]["budget"].get("max_usd", "0")):
            raise ValueError("Plan budget is below already spent/reserved project credits")
        receipt = {"version": version, "digest": plan_digest, "project": record["project"], "decision": "approved", "approved_by": actor, "authorization_ref": authorization_ref, "approved_at": now()}
        path = confined(project, f"research/approvals/{version}.json")
        if path.exists(): raise ValueError("Approval already recorded; do not overwrite history")
        write_json(path, receipt)
        return receipt

def scope(project, competitor, module, source):
    record = current(project)
    c = next((c for c in record["plan"]["competitors"] if c["id"] == competitor), None)
    spec = c.get("modules", {}).get(module) if c else None
    if not spec or source not in spec["sources"]:
        raise ValueError("Competitor/module/source outside approved research plan")
    return record, c, spec

def action_scope(project, action, target, flow_id=None):
    """Second boundary used by existing browser/mail/Telegram adapters, in addition to grants."""
    record = current(project)
    plan = record["plan"]
    if flow_id:
        flow_path = confined(project, "flows/" + slug(flow_id) + ".json")
        if not flow_path.is_file(): raise ValueError("Create a scoped flow before accessing it")
        flow = read_json(flow_path)
        c = next((c for c in plan["competitors"] if c["id"] == flow["competitor_id"]), None)
        module = flow.get("module", "funnel")
    else:
        host = urlparse(target).hostname if target.startswith(("http://", "https://")) else target
        matches = [c for c in plan["competitors"] if host in c.get("targets", []) or host in [urlparse(u).hostname for u in c["identity"]["urls"]]]
        if len(matches) != 1: raise ValueError("Research action needs an unambiguous scoped flow")
        c, module = matches[0], "funnel"
    if not c: raise ValueError("Flow competitor outside approved plan")
    source = "mail" if action.startswith("mail_") else "telegram" if action.startswith("telegram_") else "browser"
    scope(project, c["id"], module, source)
    allowed = set(c.get("targets", [])) | {urlparse(u).hostname for u in c["identity"]["urls"]}
    host = urlparse(target).hostname if target.startswith(("http://", "https://")) else target
    if host not in allowed: raise ValueError("Action target outside approved competitor sources")
    if module != "funnel" and action != "browse":
        raise ValueError("External funnel actions require the funnel module and separate grants")
    return c["id"], module, source

def reserve(project, competitor, module, source, request, credits=0, usd="0"):
    if _PINNED: raise ValueError("Historical plan is read-only; no requests or reservations")
    if not number(credits): raise ValueError("Invalid reservation")
    usd = money(usd)
    with locked(project):
        record, _, spec = scope(project, competitor, module, source)
        book = ledger(project)
        if any(row.get("overrun") for row in book["requests"].values()):
            raise ValueError("Unexpected provider charge: reconcile costs before any further requests")
        key = digest({"study": record["plan"]["id"], "competitor": competitor, "module": module, "source": source, "request": request})
        if key in book["requests"]:
            return key, book["requests"][key], False
        check_stage_request(record, competitor, module, request)
        stage = record["plan"].get("stage", {}).get("number")
        reported = stage_receipt(project, record["plan"]["id"], stage) if stage else None
        if reported and reported["plan_version"] == record["version"]:
            raise ValueError(f"Stage {stage} is reported; wait for the owner's decision before more requests")
        if reported and reported.get("accepted_by") and not record["plan"]["stage"].get("reopen"):
            raise ValueError(f"Stage {stage} is accepted; collection reopens only through an approved stage.reopen")
        used = sum(1 for row in book["requests"].values() if row["study"] == record["plan"]["id"] and row["competitor"] == competitor and row["module"] == module)
        if used >= spec["max_units"] or total(book) + credits > record["plan"]["budget"]["max_credits"] or usd_total(book) + usd > money(record["plan"]["budget"].get("max_usd", "0")):
            raise ValueError("Approved volume or cumulative project budget exhausted; keep partial result")
        row = {"study": record["plan"]["id"], "plan_version": record["version"], "stage": stage, "competitor": competitor, "module": module, "source": source, "request": request, "reserved": credits, "reserved_usd": str(usd), "status": "pending", "created_at": now()}
        book["requests"][key] = row
        write_json(confined(project, "research/ledger.json"), book)
        return key, row, True

def finish(project, key, status, charged=None, charged_usd=None, **fields):
    if _PINNED: raise ValueError("Historical plan is read-only; no requests or reservations")
    with locked(project):
        book = ledger(project)
        row = book["requests"][key]
        if row["status"] != "pending": raise ValueError("Cannot overwrite a completed request")
        if charged is not None and not number(charged): raise ValueError("Invalid credit receipt")
        row.update(fields, status=status, finished_at=now())
        if charged is not None:
            row["charged"] = charged
            row["overrun"] = charged > row["reserved"]
        if charged_usd is not None:
            row["charged_usd"] = str(money(charged_usd))
            row["overrun"] = row.get("overrun", False) or money(charged_usd) > money(row.get("reserved_usd", "0"))
        write_json(confined(project, "research/ledger.json"), book)
        return row

def stage_accounting(book, study, number):
    rows = [(key, row) for key, row in book["requests"].items() if row["study"] == study and row.get("stage") == number]
    failed = [{"request_key": key, "competitor": row["competitor"], "module": row["module"], "source": row["source"], "status": row["status"], "error_type": row.get("error_type"), "http_status": row.get("http_status"), "detail": row.get("error_detail")} for key, row in rows if row["status"] != "ok"]
    return {"requests": len(rows), "ok": sum(row["status"] == "ok" for _, row in rows), "failed_or_pending": failed,
            "credits": sum(row.get("charged", row["reserved"]) for _, row in rows),
            "usd": str(sum((money(row.get("charged_usd", row.get("reserved_usd", "0"))) for _, row in rows), Decimal("0"))),
            "usd_without_receipt": sum(1 for _, row in rows if money(row.get("reserved_usd", "0")) > 0 and "charged_usd" not in row)}

def checkpoint(project, summary_text):
    """Close the executing stage: save its report with exact accounting, then stop for the owner."""
    if not summary_text.strip(): raise ValueError("Write what was done, found, failed and what the next stage would need")
    with locked(project):
        record = current(project)
        stage = record["plan"].get("stage")
        if not stage: raise ValueError("Only a staged plan has stage checkpoints")
        study, number = record["plan"]["id"], stage["number"]
        accounting = stage_accounting(ledger(project), study, number)
        if any(item["status"] == "pending" for item in accounting["failed_or_pending"]):
            raise ValueError("Pending requests must be reconciled or recorded as errors before the stage report")
        lines = [summary_text.rstrip(), "", f"## Учёт этапа {number}: {STAGES[number]}", "", f"План версии {record['version']} (`{record['digest']}`). Запросов: {accounting['requests']}, успешно: {accounting['ok']}. Кредиты: {accounting['credits']}. USD (учтено или зарезервировано): {accounting['usd']}; без точной квитанции: {accounting['usd_without_receipt']}."]
        for item in accounting["failed_or_pending"]:
            lines.append(f"- Ошибка: {item['competitor']} / {item['module']} / {item['source']}: {item['error_type'] or item['status']}" + (f", HTTP {item['http_status']}" if item["http_status"] else "") + (f" — {item['detail']}" if item["detail"] else "") + f" (`{item['request_key'][:12]}`).")
        if not accounting["failed_or_pending"]: lines.append("- Ошибок и незавершённых запросов нет.")
        lines += ["", "Этап завершён. Дальнейшие запросы заблокированы до решения владельца по этому отчёту."]
        text = "\n".join(lines) + "\n"
        report = confined(project, f"research/stages/{slug(study)}/STAGE-{number}.md")
        report.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        path = stage_path(project, study, number)
        if path.exists():
            old = read_json(path)
            # A reopened stage closes again with a new report; the accepted one stays in history.
            if old.get("accepted_by") and (old["plan_version"] == record["version"] or not stage.get("reopen")):
                raise ValueError("This stage was already accepted; propose the next stage")
            write_json(path.parent / "history" / f"{number}-{old['summary_sha256']}.json", old)
        report.write_text(text, encoding="utf-8"); report.chmod(0o600)
        receipt = {"study": study, "stage": number, "name": STAGES[number], "plan_version": record["version"], "plan_digest": record["digest"], "report_path": str(report.relative_to(confined(project, "."))), "summary_sha256": hashlib.sha256(text.encode()).hexdigest(), "accounting": accounting, "reported_at": now()}
        write_json(path, receipt)
        return receipt, text

def accept_stage(project, number, summary_sha256, actor, authorization_ref):
    if not actor.strip() or not authorization_ref.strip():
        raise ValueError("Record the actual human and source of their explicit decision")
    with locked(project):
        record = current(project)
        path = stage_path(project, record["plan"]["id"], number)
        receipt = read_json(path) if path.is_file() else None
        if not receipt or receipt["plan_version"] != record["version"] or receipt["summary_sha256"] != summary_sha256:
            raise ValueError("Stale decision; show the current stage report")
        if receipt.get("accepted_by"): raise ValueError("Stage decision already recorded")
        if hashlib.sha256(confined(project, receipt["report_path"]).read_bytes()).hexdigest() != summary_sha256:
            raise ValueError("Stage report changed after it was shown")
        receipt.update(accepted_by=actor, authorization_ref=authorization_ref, accepted_at=now())
        write_json(path, receipt)
        return receipt

def proposal_text(record):
    p = record["plan"]
    lines = [f"# План исследования · версия {record['version']}", "", f"Бизнес: {p['brief']['business']}. Цель: {p['brief']['goal']}", f"Режим: {p['mode']}; GEO: {', '.join(p['geo'])}; период: {p['period']['label']}"]
    if p.get("stage"):
        stage = p["stage"]
        lines += ["", f"**Этап {stage['number']} из 6: {STAGES[stage['number']]}.** Исследование `{p['id']}`; данные прошлых этапов остаются в нём же.", "Собирает: " + (", ".join(stage["collect"]) or "ничего нового, только анализ сохранённого") + "." + ("".join(f" {m}: только {', '.join(ops)}." for m, ops in stage.get("operations", {}).items()))]
        lines += [f"- Пропущен этап {item['number']} ({STAGES[item['number']]}): {item['reason']}" for item in stage.get("skipped", [])]
        if stage.get("reopen"): lines.append(f"- **Повторное открытие уже принятого этапа {stage['number']}.** Причина: {stage['reopen']['reason']}. Прежний отчёт сохранится в истории; этап закроется новым отчётом и новым решением владельца.")
        lines += ["После этапа будет отчёт и остановка до решения владельца."]
        for item in p.get("roadmap", []):
            lines.append(f"- Дальше, этап {item.get('stage')}: {item.get('intent', '')}; ориентир расходов {item.get('expected', 'уточнится')}")
    lines += ["", "| Компания | Роль, приоритет и зачем исследуем | Модули и предел объёма |", "|---|---|---|"]
    for c in p["competitors"]:
        modules = "; ".join(f"{k}: {s['depth']}, до {s['max_units']} операций, источники {', '.join(s['sources'])}" for k,s in c["modules"].items())
        relevance = c.get("relevance") or {}
        why = f"{ROLES.get(c.get('role'), c['type'])}, {PRIORITIES.get(relevance.get('priority'), 'приоритет не указан')}: {relevance.get('why', c['reason'])}; соответствие продукту: {relevance.get('product_fit', 'не оценено')}" if c.get("role") and c["role"] != "own" else f"{c['type']}: {c['reason']}"
        lines.append(f"| {c['name']} | {why}; идентичность {c['identity']['confidence']}; {', '.join(c['identity']['urls'])} | {modules} |")
        identity = c["identity"]
        lines += [f"\n**{c['name']}**: Page ID {identity.get('page_id', 'не подтверждён')}; Instagram @{identity.get('instagram_username', 'не подтверждён')}; основание идентичности: {identity.get('verification_ref', 'не указано')}."]
        for module, spec in c["modules"].items():
            volume = "; ".join(f"{key}: {spec[key]}" for key in ("operations", "max_pages", "page_size", "max_posts", "max_comments", "max_ads", "max_bytes", "max_video_seconds", "max_frames", "comment_sort") if key in spec)
            if volume: lines.append(f"- {module}: {volume}")
    lines += ["", f"Ожидаемые дополнительные затраты: {p['budget']['expected_credits']} кредитов. Максимум за всё время этого рабочего проекта, включая прошлые расходы и резервы: {p['budget']['max_credits']} кредитов.", "Результат: " + p["deliverable"], "", "Внешние действия требуют отдельных grants. Ожидается явное решение пользователя по этой версии.", f"Контрольная сумма плана: {record['digest']}"]
    lines += [f"USD: ожидается дополнительно {p['budget'].get('expected_usd', '0')}; совокупный максимум проекта {p['budget'].get('max_usd', '0')}. Неизвестные списания остаются резервами.", "Бизнес изучен по сохранённым источникам: " + p["business_context_digest"]]
    return "\n".join(lines) + "\n"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("propose"); p.add_argument("--file", required=True)
    p = sub.add_parser("approve"); p.add_argument("--version", required=True, type=int); p.add_argument("--digest", required=True); p.add_argument("--actor", required=True); p.add_argument("--authorization-ref", required=True)
    p = sub.add_parser("business"); p.add_argument("--file", required=True); p.add_argument("--evidence", action="append", required=True)
    sub.add_parser("status")
    p = sub.add_parser("complete"); p.add_argument("--request-key", required=True); p.add_argument("--evidence", action="append", required=True)
    p = sub.add_parser("checkpoint"); p.add_argument("--summary", required=True, help="Markdown: what was done, found, failed; proposal for the next stage")
    p = sub.add_parser("accept-stage"); p.add_argument("--stage", required=True, type=int); p.add_argument("--digest", required=True); p.add_argument("--actor", required=True); p.add_argument("--authorization-ref", required=True)
    p = sub.add_parser("authorize"); p.add_argument("--competitor", required=True); p.add_argument("--module", required=True); p.add_argument("--source", required=True); p.add_argument("--target", required=True); p.add_argument("--observation-id", required=True)
    args = parser.parse_args()
    try:
        if args.command == "business":
            print(json.dumps(record_business(args.project, read_json(args.file), args.evidence), ensure_ascii=False, indent=2))
        elif args.command == "propose":
            record = propose(args.project, read_json(args.file))
            text = proposal_text(record)
            output = confined(args.project, "research/PROPOSAL.md")
            output.write_text(text, encoding="utf-8"); output.chmod(0o600)
            print(text)
        elif args.command == "checkpoint":
            receipt, text = checkpoint(args.project, Path(args.summary).read_text(encoding="utf-8"))
            print(text); print(json.dumps({"stage": receipt["stage"], "digest": receipt["summary_sha256"], "report": receipt["report_path"], "waiting_for_owner": True}, ensure_ascii=False))
        elif args.command == "accept-stage": print(json.dumps(accept_stage(args.project, args.stage, args.digest, args.actor, args.authorization_ref), ensure_ascii=False, indent=2))
        elif args.command == "approve": print(json.dumps(approve(args.project, args.version, args.digest, args.actor, args.authorization_ref), ensure_ascii=False, indent=2))
        elif args.command == "complete":
            from core import verify_evidence
            receipt = ledger(args.project)["requests"][args.request_key]
            record, _, _ = scope(args.project, receipt["competitor"], receipt["module"], receipt["source"])
            if receipt["source"] != "manual" or receipt["study"] != record["plan"]["id"]:
                raise ValueError("Only an active manual observation can be completed here")
            for eid in args.evidence: verify_evidence(args.project, eid)
            print(json.dumps(finish(args.project, args.request_key, "ok", 0, evidence_ids=args.evidence), ensure_ascii=False))
        elif args.command == "authorize":
            record, competitor, spec = scope(args.project, args.competitor, args.module, args.source)
            from urllib.parse import urlparse
            if args.source != "manual": raise ValueError("Use dedicated adapters for networked browser/mail/Telegram/paid API sources")
            host = urlparse(args.target).hostname
            allowed = {urlparse(u).hostname for u in competitor["identity"]["urls"]} | set(competitor.get("targets", []))
            if host not in allowed: raise ValueError("Target outside approved competitor")
            key, receipt, fresh = reserve(args.project, args.competitor, args.module, args.source, {"target": args.target, "observation_id": args.observation_id})
            if not fresh: raise ValueError("Manual observation already reserved; inspect existing evidence")
            print(json.dumps({"authorized": True, "request_key": key, "scope": args.module, "target": args.target, "external_actions": False}, ensure_ascii=False))
        else:
            record = current(args.project, approved=False)
            try: current(args.project); approved = True
            except (ValueError, OSError): approved = False
            stage = record["plan"].get("stage", {}).get("number")
            reported = stage_receipt(args.project, record["plan"]["id"], stage) if stage else None
            stage_state = None if not stage else "accepted" if (reported or {}).get("accepted_by") and reported["plan_version"] == record["version"] else "reopened" if record["plan"]["stage"].get("reopen") and (reported or {}).get("accepted_by") else "accepted" if (reported or {}).get("accepted_by") else "reported_waiting_for_owner" if reported and reported["plan_version"] == record["version"] else "in_progress"
            print(json.dumps({"study": record["plan"]["id"], "stage": stage, "stage_state": stage_state, "version": record["version"], "digest": record["digest"], "approved": approved, "spent_or_reserved": total(ledger(args.project)), "usd_spent_or_reserved": str(usd_total(ledger(args.project))), "requests": len(ledger(args.project)["requests"])}, ensure_ascii=False))
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(json.dumps({"stopped": True, "error_type": type(exc).__name__, "detail": str(exc)}, ensure_ascii=False)); return 1

if __name__ == "__main__": raise SystemExit(main())
