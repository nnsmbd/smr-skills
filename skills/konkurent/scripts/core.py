"""Project-local, evidence-backed reconnaissance. No recipient defaults or network."""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import uuid
from urllib.parse import urlparse, urlunparse

HERE = Path(__file__).resolve().parent.parent
STATES = {
    "planned": {"browsing", "blocked"},
    "browsing": {"awaiting_email", "awaiting_human", "verified", "completed", "blocked"},
    "awaiting_email": {"browsing", "awaiting_human", "verified", "blocked"},
    "awaiting_human": {"browsing", "verified", "blocked"},
    "verified": {"browsing", "completed", "blocked"},
    "blocked": {"browsing"}, "completed": set(),
}
ACTIONS = {"browse", "form_fill", "register", "confirm_email", "mail_read", "mail_send", "telegram_read", "telegram_join", "telegram_message", "deliver_email", "deliver_telegram", "implement"}

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()

def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.chmod(0o600)
    temporary.replace(path)

def project_root(project):
    root = Path(project).expanduser().resolve()
    if root == Path.home() or root == Path("/"):
        raise ValueError("Choose a dedicated project directory, not your home/root")
    return root

def store(project):
    root = project_root(project) / ".recon"
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if root.is_symlink():
        raise ValueError("Project state must not be a symlink")
    root.chmod(0o700)
    return root

def confined(project, relative):
    root = store(project).resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Path escapes the project state directory")
    return path

def slug(value):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", value):
        raise ValueError("ID must contain lowercase letters, digits and hyphens")
    return value

def load_config(project):
    path = confined(project, "config.json")
    if not path.exists():
        raise ValueError("First run: use init, then read AUTOPILOT.md")
    config = read_json(path)
    if config.get("schema_version") != 1:
        raise ValueError("Unsupported config schema")
    issues = validate(config)
    if issues:
        raise ValueError("Invalid recipient config: " + "; ".join(issues))
    config["_project_root"] = str(project_root(project))
    return config

def safe_url(url):
    parsed = urlparse(url)
    if parsed.scheme not in {"https", "http"} or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("A public HTTP(S) URL without embedded credentials is required")
    if parsed.scheme == "http" and parsed.hostname not in {"127.0.0.1", "localhost"}:
        raise ValueError("HTTPS is required; HTTP is allowed only for local controlled tests")
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path, "", "", ""))

def target_matches(target, permitted):
    if target.startswith(("https://", "http://")):
        return urlparse(target).hostname == permitted.lower().strip()
    return target == permitted

def require_permission(config, action, target, flow_id=None):
    if action not in ACTIONS:
        raise ValueError("Unsupported action; payment, deletion and CAPTCHA bypass are unavailable")
    if config.get("setup_status") != "ready":
        raise ValueError("Setup is draft: complete the recipient profile before external actions")
    for grant in config.get("grants", []):
        if action not in grant.get("actions", []):
            continue
        if not grant.get("authorization_ref") or not grant.get("approved_at") or not grant.get("approved_by"):
            continue
        try:
            expires = dt.datetime.fromisoformat(grant["expires_at"].replace("Z", "+00:00"))
            if expires.tzinfo is None or expires <= dt.datetime.now(dt.timezone.utc):
                continue
        except (KeyError, ValueError):
            continue
        if grant.get("flow_ids") and flow_id not in grant["flow_ids"]:
            continue
        if any(target_matches(target, allowed) for allowed in grant.get("targets", [])):
            if config.get("_project_root") and action not in {"deliver_email", "deliver_telegram", "implement"}:
                from research import action_scope
                action_scope(config["_project_root"], action, target, flow_id)
            return grant["id"]
    if action == "browse" and config.get("_project_root"):
        from research import action_scope, current
        action_scope(config["_project_root"], action, target, flow_id)
        return "research-read-v" + str(current(config["_project_root"])["version"])
    raise ValueError(f"No current recorded authorization for {action} on this target/flow")

def evidence(project, content, kind, source_url, note="", filename=None):
    data = content if isinstance(content, bytes) else content.encode("utf-8")
    digest = hashlib.sha256(data).hexdigest()
    evidence_id = "ev-" + uuid.uuid4().hex[:20]
    suffix = {"screenshot": ".png", "html": ".html", "email": ".eml", "json": ".json", "media": ".bin", "image": ".png", "video_frame": ".png", "audio": ".wav"}.get(kind, ".txt")
    blob = confined(project, "evidence/" + evidence_id + suffix)
    if not blob.exists():
        blob.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        blob.write_bytes(data)
        blob.chmod(0o600)
    record = {"id": evidence_id, "sha256": digest, "kind": kind, "path": str(blob.relative_to(store(project))),
              "source_url": safe_url(source_url) if source_url else None, "observed_at": now(), "note": note}
    index = confined(project, "evidence/index.json")
    from research import locked
    with locked(project):
        records = read_json(index) if index.exists() else {}
        records[evidence_id] = record
        write_json(index, records)
    return record

def verify_evidence(project, evidence_id):
    index = confined(project, "evidence/index.json")
    if not index.exists() or evidence_id not in read_json(index):
        raise ValueError("Missing evidence " + evidence_id)
    record = read_json(index)[evidence_id]
    blob = confined(project, record["path"])
    if not blob.is_file() or hashlib.sha256(blob.read_bytes()).hexdigest() != record["sha256"]:
        raise ValueError("Evidence changed or disappeared: " + evidence_id)
    return record

def append_event(project, event):
    path = confined(project, "events.jsonl")
    event = {"at": now(), **event}
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(event, ensure_ascii=False) + "\n")
    path.chmod(0o600)

def start_flow(project, flow_id, competitor_id, url, module="funnel"):
    path = confined(project, "flows/" + slug(flow_id) + ".json")
    if path.exists():
        raise ValueError("Flow already exists; resume it, do not overwrite its history")
    config = load_config(project)
    from research import scope
    scope(project, competitor_id, module, "browser")
    safe_url(url)
    flow = {"id": flow_id, "module": module, "competitor_id": slug(competitor_id), "entry_url": safe_url(url), "state": "planned", "history": [], "registration_verified": False}
    write_json(path, flow)
    try:
        require_permission(config, "browse", url, flow_id)
    except Exception:
        path.unlink()
        raise
    return flow

def transition(project, flow_id, new_state, evidence_id=None, reason=""):
    path = confined(project, "flows/" + slug(flow_id) + ".json")
    flow = read_json(path)
    if new_state not in STATES.get(flow["state"], set()):
        raise ValueError(f"Invalid transition {flow['state']} -> {new_state}")
    if new_state == "blocked" and not reason:
        raise ValueError("Blocked state needs the exact observed reason")
    if new_state != "blocked":
        if not evidence_id:
            raise ValueError("Observed transitions require an evidence ID")
        verify_evidence(project, evidence_id)
    event = {"from": flow["state"], "to": new_state, "at": now(), "evidence_id": evidence_id, "reason": reason}
    flow["history"].append(event)
    flow["state"] = new_state
    write_json(path, flow)
    append_event(project, {"type": "flow_transition", "flow_id": flow_id, **event})
    return flow

def snapshot(project, competitor_id, observations):
    competitor_id = slug(competitor_id)
    if not observations:
        raise ValueError("No observations")
    keys = set()
    for observation in observations:
        if not observation.get("key") or observation["key"] in keys:
            raise ValueError("Each observation needs a unique stable key")
        keys.add(observation["key"])
        if observation.get("kind") not in {"observed", "inference", "owner_report"}:
            raise ValueError("Observation kind must distinguish facts, inference and owner reports")
        if not observation.get("evidence_ids"):
            raise ValueError("Each observation needs evidence")
        for evidence_id in observation["evidence_ids"]:
            verify_evidence(project, evidence_id)
    dossier = confined(project, "competitors/" + competitor_id)
    dossier.mkdir(parents=True, exist_ok=True, mode=0o700)
    record = {"competitor_id": competitor_id, "observed_at": now(), "observations": observations}
    previous_path = dossier / "latest.json"
    previous = read_json(previous_path) if previous_path.exists() else None
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    write_json(dossier / (stamp + ".json"), record)
    write_json(previous_path, record)
    delta = diff_snapshots(previous, record)
    write_json(dossier / "latest-diff.json", delta)
    return delta

def diff_snapshots(previous, current):
    before = {o["key"]: o for o in (previous or {}).get("observations", [])}
    after = {o["key"]: o for o in current["observations"]}
    changed = []
    for key in sorted(before.keys() & after.keys()):
        # New evidence/time for the same observation does not invent a business change.
        fields = {"value", "kind", "unit"}
        if any(before[key].get(f) != after[key].get(f) for f in fields):
            changed.append({"key": key, "before": before[key], "after": after[key]})
    return {"baseline": previous is None, "added": [after[k] for k in sorted(after.keys()-before.keys())],
            "removed": [before[k] for k in sorted(before.keys()-after.keys())], "changed": changed}

def build_report(project, ideas, scope, limitations):
    config = load_config(project)
    from research import current
    study = current(project)["plan"]["id"]
    if len({idea.get("title") for idea in ideas}) != len(ideas):
        raise ValueError("Ideas must be distinct; no fixed idea count")
    lines = ["# Конкурентная разведка", "", "Период и выборка: " + scope, "", "Получатель: " + config["business"]["name"], ""]
    required = {"title", "hypothesis", "why_for_business", "business_context", "evidence_ids", "implementation", "metric", "baseline", "target", "test_window", "cost", "risk"}
    for i, idea in enumerate(ideas, 1):
        if any(k not in idea or idea[k] in (None, "", []) for k in required):
            raise ValueError(f"Idea {i} is missing its evidence, business fit, implementation or measurable test")
        refs = [verify_evidence(project, eid) for eid in idea["evidence_ids"]]
        if not any(ref.get("source_url") for ref in refs):
            raise ValueError("Each idea needs a verified source reference")
        lines += [f"## {i}. {idea['title']}", "", "Гипотеза: " + idea["hypothesis"], "",
                  "Почему подходит: " + idea["why_for_business"], "Контекст бизнеса: " + idea["business_context"], "",
                  "Наблюдения и доказательства:"]
        for ref in refs:
            lines.append(f"- {ref['id']} · {ref['source_url'] or 'локальный источник'} · {ref['observed_at']} · SHA256 {ref['sha256']}")
        lines += ["", "План внедрения: " + idea["implementation"], "",
                  f"Проверка: {idea['metric']}; исходное значение {idea['baseline']}; цель {idea['target']}; окно {idea['test_window']}.",
                  "Стоимость: " + str(idea["cost"]), "Риск: " + idea["risk"], "",
                  "Статус: предложение. Внедрение ожидает отдельного разрешения владельца.", ""]
    lines += ["## Ограничения", "", limitations, "", "Просмотры и реакции не подтверждают выручку конкурента. Неизвестные результаты остаются неизвестными."]
    path = confined(project, "reports/" + study + "/REPORT.md")
    if path.exists():
        old = path.read_bytes()
        history = path.parent / "history" / (hashlib.sha256(old).hexdigest() + ".md")
        history.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        history.write_bytes(old); history.chmod(0o600)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    path.chmod(0o600)
    index = confined(project, "reports/index.json")
    reports = read_json(index) if index.exists() else {}
    relative = str(path.relative_to(store(project)))
    reports[relative] = {"path": relative, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "created_at": now(),
                         "complete": True, "evidence_ids": sorted({eid for idea in ideas for eid in idea["evidence_ids"]})}
    write_json(index, reports)
    return path

def verify_report(project, path):
    report = Path(path).resolve()
    if not report.is_relative_to(confined(project, "reports")) or not report.is_file():
        raise ValueError("Only this project's report may be delivered")
    index = confined(project, "reports/index.json")
    relative = str(report.relative_to(store(project)))
    record = read_json(index).get(relative) if index.is_file() else None
    if not record or not record.get("complete") or hashlib.sha256(report.read_bytes()).hexdigest() != record["sha256"]:
        raise ValueError("Report was not validated or has changed since acceptance; regenerate it")
    for evidence_id in record["evidence_ids"]:
        verify_evidence(project, evidence_id)
    return record

def record_experiment(project, idea_id, stage, target, evidence_ids, metric=None):
    path = confined(project, "experiments/" + slug(idea_id) + ".json")
    experiment = read_json(path) if path.exists() else {"id": idea_id, "stage": "proposed", "history": []}
    previous = experiment["stage"]
    next_stage = {"proposed": "approved", "approved": "implemented", "implemented": "tested", "tested": "measured"}.get(previous)
    if stage != next_stage:
        raise ValueError("Follow proposed -> approved -> implemented -> tested -> measured")
    grant = require_permission(load_config(project), "implement", target, idea_id)
    if not evidence_ids:
        raise ValueError("Each implementation stage needs its actual evidence")
    for evidence_id in evidence_ids:
        verify_evidence(project, evidence_id)
    if stage == "measured" and (not metric or any(k not in metric for k in ("name", "baseline", "actual", "unit", "window", "source"))):
        raise ValueError("Measurement needs actual value, baseline, unit, period and source")
    event = {"stage": stage, "at": now(), "grant_id": grant, "evidence_ids": evidence_ids, "metric": metric}
    experiment["history"].append(event)
    experiment["stage"] = stage
    write_json(path, experiment)
    append_event(project, {"type": "experiment", "idea_id": idea_id, **event})
    return experiment

def validate(config):
    issues = []
    if config.get("schema_version") != 1:
        issues.append("schema_version must be 1")
    if config.get("setup_status") not in {"draft", "ready"}:
        issues.append("setup_status must be draft or ready")
    if config.get("setup_status") == "ready":
        for field in ("name", "audience", "offer", "goal"):
            if not config.get("business", {}).get(field):
                issues.append("business." + field + " is required")
        if not config.get("competitors"):
            issues.append("Choose at least 1 competitor")
    for competitor in config.get("competitors", []):
        try:
            slug(competitor["id"])
            for url in competitor.get("urls", []):
                safe_url(url)
        except (KeyError, ValueError) as exc:
            issues.append(str(exc))
    for channel in ("email", "telegram"):
        if config.get(channel, {}).get("enabled") and not config[channel].get("dedicated_account_confirmed"):
            issues.append(channel + " must be a separate account explicitly confirmed by its owner")
        for field, value in config.get(channel, {}).items():
            if field.endswith("_env") and (not isinstance(value, str) or not re.fullmatch(r"RECON_[A-Z][A-Z0-9_]*", value)):
                issues.append(channel + "." + field + " must name a dedicated RECON_* environment variable")
    if config.get("email", {}).get("enabled"):
        for field in ("imap_host", "smtp_host", "username_env", "password_env", "expected_sender_domains"):
            if not config["email"].get(field):
                issues.append("email." + field + " is required when enabled")
        if not config.get("identity", {}).get("email"):
            issues.append("Confirm identity.email for the dedicated mailbox")
    if config.get("delivery", {}).get("mode") not in {"local", "email", "telegram"}:
        issues.append("delivery.mode must be local, email or telegram")
    if config.get("identity", {}).get("truthful_research_identity") is not True:
        issues.append("Truthful authorized identity is required")
    return issues

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init")
    sub.add_parser("validate")
    p = sub.add_parser("evidence"); p.add_argument("--file", required=True); p.add_argument("--kind", default="text"); p.add_argument("--url", default=""); p.add_argument("--note", default="")
    p = sub.add_parser("flow-start"); p.add_argument("--id", required=True); p.add_argument("--competitor", required=True); p.add_argument("--url", required=True); p.add_argument("--module", default="funnel", choices=["funnel","landing","social","market"])
    p = sub.add_parser("flow-state"); p.add_argument("--id", required=True); p.add_argument("--state", required=True); p.add_argument("--evidence"); p.add_argument("--reason", default="")
    p = sub.add_parser("snapshot"); p.add_argument("--competitor", required=True); p.add_argument("--file", required=True)
    p = sub.add_parser("report"); p.add_argument("--ideas", required=True); p.add_argument("--scope", required=True); p.add_argument("--limitations", required=True)
    p = sub.add_parser("experiment"); p.add_argument("--id", required=True); p.add_argument("--stage", required=True); p.add_argument("--target", required=True); p.add_argument("--evidence", action="append", default=[]); p.add_argument("--metric-file")
    args = parser.parse_args()
    try:
        if args.command == "init":
            path = confined(args.project, "config.json")
            if path.exists():
                raise ValueError("Existing recipient config preserved; open it and continue AUTOPILOT")
            write_json(path, read_json(HERE / "templates/config.example.json"))
            result = {"created": str(path), "setup_status": "draft", "external_actions": False}
        elif args.command == "validate":
            issues = validate(load_config(args.project))
            result = {"valid": not issues, "issues": issues, "live_integrations_verified": False}
            if issues:
                print(json.dumps(result, ensure_ascii=False)); return 1
        elif args.command == "evidence":
            result = evidence(args.project, Path(args.file).read_bytes(), args.kind, args.url, args.note)
        elif args.command == "flow-start":
            result = start_flow(args.project, args.id, args.competitor, args.url, args.module)
        elif args.command == "flow-state":
            result = transition(args.project, args.id, args.state, args.evidence, args.reason)
        elif args.command == "snapshot":
            result = snapshot(args.project, args.competitor, read_json(args.file))
        elif args.command == "experiment":
            result = record_experiment(args.project, args.id, args.stage, args.target, args.evidence, read_json(args.metric_file) if args.metric_file else None)
        else:
            result = {"local_report": str(build_report(args.project, read_json(args.ideas), args.scope, args.limitations)), "delivered": False}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False)); return 1

if __name__ == "__main__":
    raise SystemExit(main())
