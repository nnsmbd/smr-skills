"""Grounded research packets and checked claims; interpretation is performed by the agent."""
from __future__ import annotations
import argparse
import json
from contextlib import nullcontext
from pathlib import Path
from urllib.parse import urlparse
from core import confined, now, read_json, verify_evidence, write_json
import research

AWARENESS = {"unaware", "problem_aware", "solution_aware", "product_aware", "most_aware"}
CONFIDENCE = {"high", "medium", "low"}
DIMENSIONS = {"message", "product", "hook", "segment", "need", "awareness", "offer", "price", "format", "cta", "trust", "next_step", "positioning", "landing", "barrier"}


def pointer(value, path):
    if path == "": return value
    if not isinstance(path, str) or not path.startswith("/"): raise ValueError("Use an exact JSON pointer")
    for token in path[1:].split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        value = value[int(token)] if isinstance(value, list) else value[token]
    return value


def bound_evidence(project, competitor):
    """Use receipts/flow events, never brand names or arbitrary evidence IDs as identity proof."""
    record = research.current(project)
    ids = set()
    for row in research.ledger(project)["requests"].values():
        if row["study"] != record["plan"]["id"] or row["competitor"] != competitor or row["status"] != "ok": continue
        if row.get("evidence_id"): ids.add(row["evidence_id"])
        if row["source"] == "manual":
            from core import safe_url
            target = row["request"].get("target")
            for eid in row.get("evidence_ids", []):
                ref = verify_evidence(project,eid)
                if target and ref.get("source_url") == safe_url(target): ids.add(eid)
        else: ids.update(row.get("evidence_ids", []))
    for path in confined(project, "flows").glob("*.json"):
        flow = read_json(path)
        if flow.get("competitor_id") != competitor: continue
        # A flow is eligible only if this study actually ran a matching browser/mail/TG receipt.
        rows = research.ledger(project)["requests"].values()
        if not any(r["study"] == record["plan"]["id"] and r["competitor"] == competitor and r["request"].get("flow") == flow.get("id", path.stem) for r in rows): continue
        events = confined(project, "events.jsonl")
        if events.is_file():
            matching = [r for r in research.ledger(project)["requests"].values() if r["study"] == record["plan"]["id"] and r["competitor"] == competitor and r["request"].get("flow") == flow.get("id", path.stem)]
            for line in events.read_text().splitlines():
                event = json.loads(line)
                if event.get("flow_id") == flow.get("id", path.stem) and any(r.get("created_at", "") <= event.get("at", "") <= r.get("finished_at", "~") for r in matching):
                    ids.update(event.get("evidence_ids", []))
    return ids


def check_anchor(project, competitor, anchor):
    eid = anchor["evidence_id"]
    if anchor.get("kind", "text") == "visual":
        import media
        key = anchor["request_key"]
        row = research.ledger(project)["requests"][key]
        if row["competitor"] != competitor: raise ValueError("Visual belongs to another competitor")
        saved = media.verified_review(project, key)
        if eid not in saved["evidence_ids"]: raise ValueError("Visual evidence was not reviewed")
        if not anchor.get("detail"): raise ValueError("Specify actual visible element/frame")
        if saved["view_scope"] == "sampled_frames" and anchor.get("view_scope") != "sampled_frames": raise ValueError("Frames are not proof of full-video viewing")
        return verify_evidence(project, eid)
    if eid not in bound_evidence(project, competitor): raise ValueError("Evidence is not bound to this competitor and study")
    ref = verify_evidence(project, eid)
    raw = confined(project, ref["path"]).read_bytes()
    if "pointer" in anchor:
        value = pointer(json.loads(raw), anchor["pointer"])
        if "value" in anchor and value != anchor["value"]: raise ValueError("Fact value does not match original JSON")
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    else:
        if ref["kind"] not in {"text", "html", "json"}: raise ValueError("Binary evidence requires a verified visual review")
        text = raw.decode("utf-8")
    quote = anchor.get("quote")
    if not isinstance(quote, str) or not quote.strip() or quote not in text: raise ValueError("Exact quote missing from selected original field")
    return ref


def check_landing_match(project, competitor, match):
    import ads
    from core import safe_url
    record = research.current(project)
    if match["country"] not in record["plan"]["geo"]: raise ValueError("Landing GEO outside plan")
    path = confined(project, f"research/ads/{record['plan']['id']}-{competitor}-{match['country']}.json")
    data = ads.verify_summary(project, read_json(path))
    ad = data["ads"][str(match["ad_id"])][-1]
    destination = safe_url(ad["landing_url"])
    eid = match["landing_evidence_id"]
    if eid not in bound_evidence(project, competitor): raise ValueError("Landing evidence outside competitor/study")
    ref = verify_evidence(project, eid)
    if ref["source_url"] == destination: return
    # A guarded redirect is valid only through a flow that started at the actual ad destination.
    events_path = confined(project,"events.jsonl")
    events = [json.loads(line) for line in events_path.read_text().splitlines()] if events_path.exists() else []
    for flow_path in confined(project,"flows").glob("*.json"):
        flow = read_json(flow_path)
        if flow.get("competitor_id") == competitor and safe_url(flow["entry_url"]) == destination and any(eid in e.get("evidence_ids",[]) and e.get("flow_id") == flow["id"] for e in events): return
    raise ValueError("Observed page is not the ad destination or a verified redirect from it")


def claim_scope(project, analysis, claim):
    """In a synthesis each claim is checked inside the approved plan that collected its data."""
    if not analysis.get("studies"): return nullcontext()
    if claim.get("study_version") not in analysis["studies"]:
        raise ValueError("Synthesis claim needs study_version from the selected studies")
    return research.pinned(project, claim["study_version"])


def evidence_owners(project, evidence_id):
    """(study, competitor) pairs whose receipts produced this evidence; empty for owner/manual uploads."""
    owners = set()
    for row in research.ledger(project)["requests"].values():
        if row.get("status") != "ok": continue
        inspection = row.get("inspection") or {}
        produced = {row.get("evidence_id"), inspection.get("image_evidence_id"), *row.get("evidence_ids", []), *inspection.get("frame_evidence_ids", [])}
        if evidence_id in produced: owners.add((row["study"], row["competitor"]))
    return owners


def check_owner(project, competitor, evidence_id):
    owners = evidence_owners(project, evidence_id)
    if owners and (research.current(project)["plan"]["id"], competitor) not in owners:
        raise ValueError("Evidence was collected for another competitor or study: " + evidence_id)


def validate(project, analysis):
    refs = {}
    # Rich analysis is optional for legacy dossier imports, explicit in new research templates.
    strict = analysis.get("schema_version") == 2
    claims = list(analysis.get("creative_reviews", [])) + list(analysis.get("comparisons", []))
    if strict: claims += analysis.get("findings", []) + analysis.get("hypotheses", [])
    for claim in claims:
        with claim_scope(project, analysis, claim):
            names = {c["id"] for c in research.current(project)["plan"]["competitors"]}
            cid = claim.get("competitor")
            if cid not in names or claim.get("confidence") not in CONFIDENCE or not claim.get("unknowns") or not claim.get("anchors"):
                raise ValueError("Claims require scoped competitor, confidence, unknowns and exact anchors")
            for anchor in claim["anchors"]:
                ref = check_anchor(project, cid, anchor)
                refs[ref["id"]] = ref
            if not set(a["evidence_id"] for a in claim["anchors"]) <= set(claim.get("evidence_ids", [])):
                raise ValueError("Anchor IDs must appear in the claim evidence list")
            if claim.get("landing_match"): check_landing_match(project,cid,claim["landing_match"])
            if claim.get("actual_targeting") or claim.get("performance_verified"):
                raise ValueError("Public research does not establish targeting/performance")
    for item in analysis.get("creative_reviews", []):
        if not item.get("asset_id") or not item.get("dimensions") or not item.get("business_fit"):
            raise ValueError("Creative review needs asset, dimensions and own-business fit")
        if set(item["dimensions"]) - DIMENSIONS: raise ValueError("Unknown analysis dimension")
        if not set(item.get("awareness_levels", [])) <= AWARENESS: raise ValueError("Use the five awareness levels")
        if item.get("awareness_levels") and item.get("audience_status") != "interpretation": raise ValueError("Audience/awareness must be labelled interpretation")
        if any(k in item["dimensions"] for k in {"segment", "need", "awareness"}) and item.get("audience_status") != "interpretation": raise ValueError("Segment/needs are interpretation")
    for item in analysis.get("comparisons", []):
        if not all(item.get(k) for k in ("criterion", "observation", "business_meaning")): raise ValueError("Comparison needs common criterion, observation, business relevance")
    return refs


def packet(project, competitor):
    """An inspectable bounded input for the current agent, without an external model call."""
    record = research.current(project)
    c = next(c for c in record["plan"]["competitors"] if c["id"] == competitor)
    result = {"study": record["plan"]["id"], "competitor": competitor, "business": research.business_context(project), "identity": c["identity"], "ads": {}, "instagram": None, "evidence": [], "created_at": now(), "limits": ["Audience and awareness are interpretations", "No internal competitor KPIs", "API success is not source completeness"]}
    for country in record["plan"]["geo"]:
        path = confined(project, f"research/ads/{record['plan']['id']}-{competitor}-{country}.json")
        if path.is_file(): result["ads"][country] = read_json(path)
    if "tikhub" in c.get("modules", {}).get("social", {}).get("sources", []):
        import instagram
        result["instagram"] = instagram.summary(project, competitor)
    for eid in sorted(bound_evidence(project, competitor)):
        ref = verify_evidence(project, eid)
        result["evidence"].append(ref)
    result["media"] = []
    import media
    for key, row in research.ledger(project)["requests"].items():
        if row["study"] != record["plan"]["id"] or row["competitor"] != competitor or row["source"] != "media": continue
        state = {"request_key": key, "asset_id": row.get("asset_id"), "inspection": row.get("inspection"), "status": row["status"], "review": None}
        try: state["review"] = media.verified_review(project, key)
        except (ValueError, KeyError, OSError): pass
        result["media"].append(state)
    path = confined(project, f"research/analysis/{record['plan']['id']}-{competitor}-packet.json")
    write_json(path, result)
    return path


def compare_studies(project, before_id, after_id):
    from urllib.parse import urlsplit, urlunsplit
    from core import slug
    record = research.current(project)
    if after_id != record["plan"]["id"]: raise ValueError("Compare against the current approved study")
    def stable_url(value):
        if not value: return value
        u = urlsplit(value)
        return urlunsplit((u.scheme, u.netloc, u.path, "", ""))
    result = {"before": before_id, "after": after_id, "ads": [], "instagram": [], "limits": ["Missing ads are absent from this collection, not proven stopped", "Temporary URL changes do not establish creative changes", "Metric snapshots may be cached or observed at different times"]}
    for c in record["plan"]["competitors"]:
        for geo in record["plan"]["geo"]:
            paths = [confined(project, f"research/ads/{slug(study)}-{c['id']}-{geo}.json") for study in (before_id, after_id)]
            if not all(p.is_file() for p in paths): continue
            old, new = [read_json(p) for p in paths]
            if any(old.get(k) != new.get(k) for k in ("page_id", "country", "status_filter")):
                result["ads"].append({"competitor": c["id"], "geo": geo, "comparable": False, "reason": "Identity/GEO/status differ"}); continue
            changes = []
            for aid in sorted(set(old["ads"]) & set(new["ads"])):
                a,b = old["ads"][aid][-1], new["ads"][aid][-1]
                for row in (a,b): verify_evidence(project, row["evidence_id"])
                fields = [k for k in ("body", "title", "cta", "format_reported", "platforms_reported", "is_active") if a.get(k) != b.get(k)]
                if stable_url(a.get("landing_url")) != stable_url(b.get("landing_url")): fields.append("landing_url_path")
                card = lambda row: [(v.get("title"), v.get("body"), stable_url(v.get("link_url"))) for v in row.get("cards", [])]
                if card(a) != card(b): fields.append("card_copy_or_destination")
                if fields: changes.append({"ad_id": aid, "changed_fields": fields, "before_evidence": a["evidence_id"], "after_evidence": b["evidence_id"]})
            result["ads"].append({"competitor": c["id"], "geo": geo, "comparable": True, "added_to_sample": sorted(set(new["ads"])-set(old["ads"])), "absent_from_sample": sorted(set(old["ads"])-set(new["ads"])), "changes": changes, "pagination_before": old["pagination_complete"], "pagination_after": new["pagination_complete"]})
        paths = [confined(project, f"research/instagram/{slug(study)}-{c['id']}.json") for study in (before_id, after_id)]
        if all(p.is_file() for p in paths):
            old,new = [read_json(p) for p in paths]
            shared = []
            for code in sorted(set(old["posts"]) & set(new["posts"])):
                a,b = old["posts"][code][-1],new["posts"][code][-1]
                for row in (a,b): verify_evidence(project,row["raw_evidence_id"])
                shared.append({"shortcode":code,"caption_changed":a.get("caption") != b.get("caption"),"metrics_before":a["metrics"],"metrics_after":b["metrics"],"media_content_change":"unverified_without_compared_content_hashes"})
            result["instagram"].append({"competitor":c["id"],"shared_posts":shared,"new_to_sample":sorted(set(new["posts"])-set(old["posts"]))})
    output = confined(project, f"research/analysis/diff-{slug(before_id)}-{slug(after_id)}.json")
    write_json(output,result)
    return output


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument("--project", required=True)
    sub = p.add_subparsers(dest="command", required=True)
    q = sub.add_parser("packet"); q.add_argument("--competitor", required=True)
    q = sub.add_parser("validate"); q.add_argument("--file", required=True)
    q = sub.add_parser("diff"); q.add_argument("--before", required=True); q.add_argument("--after", required=True)
    args = p.parse_args()
    try:
        if args.command == "packet": result = {"packet": str(packet(args.project, args.competitor))}
        elif args.command == "diff": result = {"diff": str(compare_studies(args.project,args.before,args.after))}
        else: result = {"validated_evidence": len(validate(args.project, read_json(args.file)))}
        print(json.dumps(result)); return 0
    except (ValueError, KeyError, OSError, StopIteration) as exc:
        print(json.dumps({"stopped": True, "error_type": type(exc).__name__, "detail": "Check source bindings, exact anchors and review scope"})); return 1

if __name__ == "__main__": raise SystemExit(main())
