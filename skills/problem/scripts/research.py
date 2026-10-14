#!/usr/bin/env python3
"""Import evidence; validate model-authored clusters. Standard library only."""
import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

SKILL = Path(__file__).resolve().parent.parent


class ResearchError(ValueError):
    pass


def read_json(path):
    with Path(path).open(encoding="utf-8-sig") as f:
        return json.load(f)


def encoded(value):
    return quote(str(value), safe="")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(dump(value), encoding="utf-8")
    tmp.replace(path)


def external_workspace(value):
    path = Path(value).expanduser().resolve()
    if path == SKILL or SKILL in path.parents:
        raise ResearchError("Workspace must be outside the installed skill")
    return path


def init_workspace(workspace):
    workspace = external_workspace(workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    config = workspace / "project.json"
    if not config.exists():
        config.write_text((SKILL / "templates/project.example.json").read_text(encoding="utf-8"), encoding="utf-8")
    for name, initial in (("decisions.json", {"decisions": []}), ("changes.json", {"changes": []})):
        if not (workspace / name).exists():
            write_json(workspace / name, initial)
    return {"workspace": str(workspace), "config_preserved": True, "research_started": False}


def text_value(value):
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return "".join(item if isinstance(item, str) else str(item.get("text", "")) for item in value if isinstance(item, (str, dict))).strip()
    return ""


def dated(value, source_timezone, project_timezone):
    if value is None or value == "":
        return None, "missing"
    value = str(value)
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return date.fromisoformat(value).isoformat(), "day"
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if moment.tzinfo is None:
            if not source_timezone:
                return None, "timezone_missing"
            moment = moment.replace(tzinfo=ZoneInfo(source_timezone))
        return moment.astimezone(ZoneInfo(project_timezone)).isoformat(), "timestamp"
    except (ValueError, KeyError):
        return None, "invalid"


def mapped(row, fields, key):
    field = fields.get(key, key)
    return row.get(field)


def source_rows(source, path):
    kind = source.get("format", "json")
    if kind == "csv":
        with path.open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f)), {}
    data = read_json(path)
    if kind == "telegram-json":
        if not isinstance(data, dict) or not isinstance(data.get("messages"), list):
            raise ResearchError("Telegram input must be the JSON export of one selected chat")
        expected = str(source.get("telegram_chat_id", ""))
        actual = str(data.get("id", ""))
        if not expected or actual != expected:
            raise ResearchError("Telegram chat id differs or is not configured; inspect the chosen export")
        return data["messages"], {"chat_id": actual}
    if kind != "json":
        raise ResearchError("Supported formats: json, csv, telegram-json")
    if isinstance(data, dict):
        data = data.get(source.get("records_key", "messages"))
    if not isinstance(data, list):
        raise ResearchError("JSON input must be an array or an object with a configured records_key")
    return data, {}


def ingest(workspace):
    workspace = external_workspace(workspace)
    config = read_json(workspace / "project.json")
    timezone = config.get("timezone")
    if not timezone:
        raise ResearchError("Set project timezone from the recipient's context")
    ZoneInfo(timezone)
    sources = config.get("sources", [])
    if not isinstance(sources, list):
        raise ResearchError("sources must be an array")
    ids = [str(s.get("id", "")) for s in sources]
    if any(not x for x in ids) or len(ids) != len(set(ids)):
        raise ResearchError("Every source needs its own nonempty id")
    messages, by_id, receipts = [], {}, []
    for source in sources:
        sid = str(source["id"])
        if source.get("authorization") != "confirmed":
            raise ResearchError("Source access must be confirmed: " + sid)
        if source.get("coverage") not in ("complete", "partial", "unknown"):
            raise ResearchError("Set actual coverage for source: " + sid)
        if source.get("audience") not in ("clients", "mixed", "unknown"):
            raise ResearchError("Set actual audience for source: " + sid)
        files = source.get("files", [])
        if not isinstance(files, list):
            raise ResearchError("files must be an explicit list")
        counts = Counter()
        for raw_path in files:
            path = Path(raw_path).expanduser()
            if not path.is_absolute():
                path = workspace / path
            path = path.resolve()
            file_hash = digest(path.read_bytes())
            rows, _ = source_rows(source, path)
            for index, row in enumerate(rows):
                counts["input_rows"] += 1
                if not isinstance(row, dict):
                    raise ResearchError(f"Invalid row {index} in {sid}")
                telegram = source.get("format") == "telegram-json"
                if telegram and row.get("type") != "message":
                    counts["service_records"] += 1
                    continue
                fields = source.get("fields", {})
                text = text_value(row.get("text") if telegram else mapped(row, fields, "text"))
                if not text:
                    counts["empty_text"] += 1
                    continue
                mid = row.get("id") if telegram else mapped(row, fields, "message_id")
                stable = mid is not None and str(mid) != ""
                eid = encoded(sid) + ":" + (encoded(mid) if stable else "import:" + file_hash + ":" + str(index))
                author = row.get("from_id") if telegram else mapped(row, fields, "author_id")
                author = str(author) if author is not None and str(author) else None
                name = row.get("from") if telegram else mapped(row, fields, "author_name")
                timestamp = row.get("date") if telegram else mapped(row, fields, "occurred_at")
                when, quality = dated(timestamp, source.get("timezone"), timezone)
                role = mapped(row, fields, "role") if not telegram else None
                role = role or ("client" if source["audience"] == "clients" else "unknown")
                if role not in ("client", "staff", "unknown"):
                    raise ResearchError("role must be client, staff or unknown")
                record = {"evidence_id": eid, "source_id": sid, "message_id": str(mid) if stable else None,
                          "author_id": author, "author_name": str(name) if name else None,
                          "identity_scope": source.get("identity_namespace") or "source:" + sid,
                          "occurred_at": when, "date_quality": quality, "raw_date": timestamp,
                          "text": text, "role": role, "url": mapped(row, fields, "url") if not telegram else None}
                if eid in by_id:
                    if record != by_id[eid]:
                        raise ResearchError("Conflicting versions of evidence " + eid + "; decide which export is authoritative")
                    counts["duplicates_removed"] += 1
                    continue
                by_id[eid] = record
                messages.append(record)
                counts["messages_kept"] += 1
                if not stable:
                    counts["missing_message_id"] += 1
                if not author:
                    counts["unknown_author"] += 1
                if not when:
                    counts["unknown_date"] += 1
        receipts.append({"source_id": sid, "coverage": source["coverage"], "audience": source["audience"],
                         "declared_files": len(files), "empty_or_unavailable_export": counts["messages_kept"] == 0,
                         "counts": dict(counts)})
    # Same text/time/author without stable IDs is only a possible duplicate; keep it.
    candidates = Counter((m["source_id"], m["author_id"], str(m["raw_date"]), m["text"]) for m in messages if m["message_id"] is None)
    receipt = {"sources": receipts, "messages": len(messages), "no_sources": not sources,
               "possible_duplicates_without_ids": sum(n - 1 for n in candidates.values() if n > 1),
               "warning": "Counts describe imported evidence only; source completeness is declared, not independently proved"}
    write_json(workspace / "normalized.json", {"timezone": timezone, "messages": messages})
    write_json(workspace / "ingest-receipt.json", receipt)
    return receipt


def identities(config):
    result = {}
    for person in config.get("identity_map", []):
        pid = str(person.get("person_id", ""))
        if not pid or not person.get("basis"):
            raise ResearchError("Identity map needs a person_id and an explicit basis")
        for alias in person.get("aliases", []):
            key = (str(alias.get("source_id", "")), str(alias.get("author_id", "")))
            if not all(key):
                raise ResearchError("Identity alias needs source_id and stable author_id")
            canonical = "person:" + encoded(pid)
            if key in result and result[key] != canonical:
                raise ResearchError("Conflicting identity map")
            result[key] = canonical
    return result


def count_people(records, identity_map):
    known, per_scope = set(), defaultdict(set)
    unknown = 0
    scopes = set()
    roles = Counter()
    for record in records:
        roles[record["role"]] += 1
        if record["author_id"] is None:
            unknown += 1
            continue
        key = (record["source_id"], record["author_id"])
        mapped_person = identity_map.get(key)
        canonical = mapped_person or "identity:" + encoded(record["identity_scope"]) + ":" + encoded(record["author_id"])
        scope = "mapped-people" if mapped_person else record["identity_scope"]
        scopes.add(scope)
        known.add(canonical)
        # Authors with confirmed global mappings remain distinct within the source scope.
        per_scope[record["identity_scope"]].add(canonical)
        if mapped_person:
            per_scope["mapped-people"].add(canonical)
    ambiguous = len(scopes) > 1
    lower = max((len(x) for x in per_scope.values()), default=0)
    if unknown and lower == 0:
        lower = 1
    upper = len(known) + unknown
    return {"identified_author_identities": len(known), "known_people_exact": None if ambiguous else len(known),
            "total_people_exact": len(known) if not ambiguous and not unknown else None,
            "people_lower_bound": lower, "people_upper_bound": upper,
            "unknown_author_messages": unknown, "cross_source_identity_unresolved": ambiguous,
            "message_roles": dict(roles), "client_relationship_unconfirmed": roles["unknown"] > 0,
            "scope": "authors of selected evidence; this is not a share of all clients"}


def period_day(record):
    return record["occurred_at"][:10] if record["occurred_at"] else None


def closed_decisions(workspace, until):
    result = {}
    for decision in read_json(workspace / "decisions.json").get("decisions", []):
        if decision.get("status") != "closed":
            raise ResearchError("Only explicit closed decisions are supported")
        pid = decision.get("problem_id")
        at = decision.get("decided_at", "")
        date.fromisoformat(at)
        if at > until:
            continue
        if not pid or not decision.get("rationale") or not decision.get("verification_path"):
            raise ResearchError("Closure needs problem_id, rationale and verification_path")
        path = Path(decision["verification_path"])
        if not path.is_absolute():
            path = workspace / path
        if digest(path.read_bytes()) != decision.get("verification_sha256"):
            raise ResearchError("Closure verification missing or hash differs")
        result[pid] = decision
    return result


def validate(workspace, problems_path, period_id, since, until, previous=None, save=False):
    workspace = external_workspace(workspace)
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", period_id):
        raise ResearchError("period-id must be a safe unique file name")
    date.fromisoformat(since)
    date.fromisoformat(until)
    if since > until:
        raise ResearchError("since must not be after until")
    config = read_json(workspace / "project.json")
    normalized = read_json(workspace / "normalized.json")
    messages = normalized["messages"]
    all_by_id = {m["evidence_id"]: m for m in messages}
    in_period = [m for m in messages if period_day(m) and since <= period_day(m) <= until]
    undated = [m for m in messages if not period_day(m)]
    data = read_json(problems_path)
    problems = data.get("problems")
    if not isinstance(problems, list):
        raise ResearchError("problems must be an array")
    ids = [p.get("problem_id") for p in problems]
    if any(not x for x in ids) or len(set(ids)) != len(ids):
        raise ResearchError("Each problem needs its own stable problem_id")
    idmap = identities(config)
    checked = []
    for problem in problems:
        if not problem.get("title") or not problem.get("summary") or not problem.get("evidence"):
            raise ResearchError("Problem needs title, summary and real evidence")
        evidence_records, seen = [], set()
        for item in problem["evidence"]:
            eid, literal = item.get("evidence_id"), item.get("quote")
            if eid not in all_by_id:
                raise ResearchError("Unknown evidence: " + str(eid))
            record = all_by_id[eid]
            if not isinstance(literal, str) or not literal.strip() or literal not in record["text"]:
                raise ResearchError("Quote is not in evidence: " + eid)
            day = period_day(record)
            if day and not since <= day <= until:
                raise ResearchError("Evidence is outside the selected period: " + eid)
            if record["role"] == "staff":
                raise ResearchError("Staff message cannot be counted as client evidence: " + eid)
            if eid not in seen:
                seen.add(eid)
                evidence_records.append(record)
        for change in problem.get("proposed_changes", []):
            if not all(change.get(k) for k in ("change_id", "target", "proposal", "hypothesis", "measure")):
                raise ResearchError("Change needs id, target, proposal, hypothesis and measure")
            if not change.get("evidence_ids") or not set(change["evidence_ids"]).issubset(seen):
                raise ResearchError("Change must cite evidence of this problem")
        dated_records = [m for m in evidence_records if period_day(m)]
        unknown_records = [m for m in evidence_records if not period_day(m)]
        checked.append({**problem, "computed": {"dated_messages": len(dated_records),
                         "undated_messages": len(unknown_records), "period_people": count_people(dated_records, idmap),
                         "all_evidence_people": count_people(evidence_records, idmap)}})
    prior = read_json(previous) if previous else None
    if prior and prior.get("period_id") == period_id:
        raise ResearchError("Previous period must differ from current")
    old_ids = {p["problem_id"] for p in prior.get("problems", [])} if prior else set()
    closure = closed_decisions(workspace, until)
    history = []
    for pid in sorted(set(ids) | old_ids | set(closure)):
        current = pid in ids
        if pid in closure:
            current_problem = next((p for p in checked if p["problem_id"] == pid), None)
            evidence_ids = {e["evidence_id"] for e in current_problem["evidence"]} if current_problem else set()
            # A historical message inside a wide period cannot reopen a later closure.
            after = any(period_day(all_by_id[eid]) and period_day(all_by_id[eid]) > closure[pid]["decided_at"] for eid in evidence_ids)
            pending_undated = any(not period_day(all_by_id[eid]) for eid in evidence_ids)
            status = "signal_after_closure" if after else "closed"
        elif current:
            status = "recurring" if pid in old_ids else "new"
        else:
            status = "not_observed"
        item = {"problem_id": pid, "status": status}
        if pid in closure:
            item["undated_evidence_pending"] = pending_undated
            item["closure_decided_at"] = closure[pid]["decided_at"]
        history.append(item)
    result = {"period_id": period_id, "since": since, "until": until, "timezone": normalized["timezone"],
              "source_receipt": read_json(workspace / "ingest-receipt.json"),
              "messages_in_period": len(in_period), "undated_messages": len(undated),
              "period_authors": count_people([m for m in in_period if m["role"] != "staff"], idmap),
              "problems": checked, "history": history, "previous_period_id": prior.get("period_id") if prior else None,
              "semantic_review_required": True, "comparability_review_required": prior is not None}
    if save:
        target = workspace / "periods" / (period_id + ".json")
        if target.exists() and target.read_text(encoding="utf-8") != dump(result):
            raise ResearchError("Saved period differs; preserve it and use a new period-id")
        write_json(target, result)
    return result


def verify(root):
    root = Path(root).resolve()
    manifest = read_json(root / "file-manifest.json")
    for entry in manifest["files"]:
        path = root / entry["path"]
        if path.is_symlink() or root not in path.resolve().parents or digest(path.read_bytes()) != entry["sha256"]:
            raise ResearchError("Package integrity failed: " + entry["path"])
    return {"verified_immutable_files": len(manifest["files"]), "personal_license_excluded": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "ingest"):
        command = sub.add_parser(name)
        command.add_argument("--workspace", required=True)
    command = sub.add_parser("validate")
    command.add_argument("--workspace", required=True)
    command.add_argument("--problems", required=True)
    command.add_argument("--period-id", required=True)
    command.add_argument("--since", required=True)
    command.add_argument("--until", required=True)
    command.add_argument("--previous")
    command.add_argument("--save", action="store_true")
    command = sub.add_parser("verify")
    command.add_argument("--root", default=str(SKILL))
    args = parser.parse_args()
    try:
        if args.command == "init":
            result = init_workspace(args.workspace)
        elif args.command == "ingest":
            result = ingest(args.workspace)
        elif args.command == "verify":
            result = verify(args.root)
        else:
            result = validate(args.workspace, args.problems, args.period_id, args.since, args.until, args.previous, args.save)
        print(dump(result), end="")
    except (OSError, ValueError, KeyError, TypeError) as error:
        print("Research check failed: " + str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
