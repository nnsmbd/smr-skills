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
DIMENSIONS = {"message", "product", "hook", "segment", "need", "awareness", "offer", "price", "format", "cta", "trust", "next_step", "positioning", "landing", "barrier",
              "scenario", "product_moment", "sensory", "speech", "on_screen_text", "emotion", "comments"}
# schema_version 3: one evidence-checked final report per staged study.
KINDS = {"pattern": "Подтверждённые паттерны", "observation": "Наблюдения", "opportunity": "Возможности", "own_problem": "Проблемы нашего бренда"}
BLOCKS = {"own": "Наш бренд", "audience": "Аудитория и сегменты", "competitors": "Конкуренты и соответствие продукту", "ads": "Meta Ads", "landing": "Посадочные и путь покупки",
          "instagram": "Instagram", "video": "Видео", "consumers": "Потребительские сигналы", "comparison": "Сравнение"}
UNITS = {"ads", "posts", "videos", "creatives", "comments"}
FULL_REVIEW_UNITS = {"ads", "posts", "videos", "creatives"}  # analyse everything available; only comments are sampled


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
        if eid not in saved["covered_evidence_ids"]: raise ValueError("Visual evidence was not reviewed")
        if not anchor.get("detail"): raise ValueError("Specify actual visible element/frame")
        if saved["view_scope"] == "sampled_frames" and anchor.get("view_scope") != "sampled_frames": raise ValueError("Frames are not proof of full-video viewing")
        return verify_evidence(project, eid)
    if anchor.get("kind") == "transcript":
        import media
        row = research.ledger(project)["requests"][anchor["request_key"]]
        if row["competitor"] != competitor: raise ValueError("Transcript belongs to another competitor")
        saved = media.verified_transcript(project, anchor["request_key"])
        if saved["evidence_id"] != eid: raise ValueError("Quote the transcript saved for this media file")
        text = confined(project, verify_evidence(project, eid)["path"]).read_text(encoding="utf-8")
        if not anchor.get("quote") or anchor["quote"] not in text: raise ValueError("Exact quote missing from the transcript")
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


def evidence_source(project, evidence_id):
    """Which collection produced this evidence: source, API operation, media origin and kind (manual pages and flows included)."""
    for row in research.ledger(project)["requests"].values():
        inspection = row.get("inspection") or {}
        if evidence_id in {row.get("evidence_id"), inspection.get("image_evidence_id"), inspection.get("sheet_evidence_id"), *row.get("evidence_ids", []), *inspection.get("frame_evidence_ids", [])}:
            return {"source": row["source"], "operation": row["request"].get("operation"), "origin": row.get("origin"), "kind": inspection.get("kind")}
    try:
        import media
        for path in confined(project, "research/media/transcripts").glob("*.json"):
            saved = read_json(path)
            if saved.get("evidence_id") == evidence_id:
                row = research.ledger(project)["requests"][saved["request_key"]]
                return {"source": "transcript", "operation": None, "origin": row.get("origin"), "kind": "video"}
    except OSError: pass
    return {"source": "flow", "operation": None, "origin": None, "kind": None}


def evidence_operation(project, evidence_id):
    found = evidence_source(project, evidence_id)
    return found["operation"] or found["source"]


# Each analytical block is closed only by a source of the matching kind, never by any formally valid anchor.
BLOCK_SOURCES = {
    "ads": lambda s: s["source"] == "scrapecreators" or s["origin"] == "ads",
    "instagram": lambda s: s["source"] == "tikhub" or s["origin"] == "instagram" or s["source"] == "manual",
    "consumers": lambda s: s["operation"] == "comments" or s["source"] in {"manual", "flow"},
    "video": lambda s: s["kind"] == "video",
    "landing": lambda s: s["source"] in {"manual", "flow", "browser"},
}


def anchor_identity(anchor):
    return (anchor.get("request_key") or anchor["evidence_id"], anchor.get("pointer", ""), anchor.get("detail", ""))


def check_absence(project, competitor, absence):
    """«No ads» is a finding only after a complete, error-free collection for that GEO."""
    import ads
    record = research.current(project)
    if absence.get("module") != "ads" or absence.get("country") not in record["plan"]["geo"]: raise ValueError("Absence claims are supported for Ads in an approved GEO")
    path = confined(project, f"research/ads/{record['plan']['id']}-{competitor}-{absence['country']}.json")
    if not path.is_file(): raise ValueError("No collection for this GEO: absence is unknown, not observed")
    data = ads.verify_summary(project, read_json(path))
    failed = [r for r in research.ledger(project)["requests"].values() if r["study"] == record["plan"]["id"] and r["competitor"] == competitor and r["module"] == "ads" and r["status"] != "ok"]
    if data["unique_ads"] != 0 or not data["pagination_complete"] or failed:
        raise ValueError("Absence needs zero ads, complete pagination and no failed Ads requests")


def check_v3_finding(project, analysis, item, roles):
    if item.get("kind") not in KINDS or item.get("block") not in BLOCKS:
        raise ValueError("v3 finding needs kind (pattern/observation/opportunity/own_problem) and block")
    if any(not item.get(k) for k in ("title", "observation", "interpretation", "alternative", "business_meaning")):
        raise ValueError("v3 finding: fact → source → interpretation → alternative → business meaning → confidence")
    if item["kind"] == "own_problem" and roles.get(item["competitor"]) != "own": raise ValueError("own_problem is about our own brand")
    anchors = item["anchors"]
    if item["kind"] == "pattern":
        sample = item.get("sample") or {}
        if len({anchor_identity(a) for a in anchors}) < 2: raise ValueError("A pattern needs at least two distinct anchored examples")
        if not all(isinstance(sample.get(k), int) and not isinstance(sample.get(k), bool) for k in ("matched", "of")) or not sample.get("unit") or not 2 <= sample["matched"] <= sample["of"]:
            raise ValueError("A pattern states how often it occurs: sample.matched of sample.of units")
    fits = BLOCK_SOURCES.get(item["block"])
    if fits and not any(fits(evidence_source(project, a["evidence_id"])) for a in anchors):
        raise ValueError(f"A {item['block']} finding must cite {item['block']} evidence, not another source")
    if item["block"] == "competitors" and roles.get(item["competitor"]) == "own": raise ValueError("The competitors block is about competitors")
    if item["block"] == "own" and roles.get(item["competitor"]) != "own": raise ValueError("The own block is about our own brand")
    if item["block"] == "consumers":
        import instagram
        voices = [a for a in anchors if evidence_operation(project, a["evidence_id"]) in {"comments", "manual", "flow"}]
        if not voices: raise ValueError("A consumer signal must cite comments or reviews, not brand content")
        if all(evidence_operation(project, a["evidence_id"]) == "comments" and instagram.comment_signal(a.get("quote", "")) != "text" for a in voices):
            raise ValueError("Tag-only or emoji-only comments are not consumer signals")
    if item["block"] == "video" and not any(a.get("kind") in {"visual", "transcript"} and evidence_source(project, a["evidence_id"])["kind"] == "video" for a in anchors):
        raise ValueError("A video finding cites reviewed video frames or a transcript")
    if item.get("absence"): check_absence(project, item["competitor"], item["absence"])


def check_samples(project, analysis):
    """Every collected source states what was available, selected, reviewed and unavailable, and how it was chosen.
    Counts are checked against the collectors so a sample cannot be shrunk or inflated in the text."""
    import instagram, media, ads
    record = research.current(project)
    plan = record["plan"]
    rows = [r for r in research.ledger(project)["requests"].values() if r["study"] == plan["id"] and r["status"] == "ok"]
    samples = {(s.get("competitor"), s.get("unit")): s for s in analysis.get("samples", [])}
    collected = {}  # (competitor, unit) -> (available according to the tool, verified reviews)
    for c in plan["competitors"]:
        mine = [r for r in rows if r["competitor"] == c["id"]]
        reviewed = {"ads": 0, "instagram_video": 0}
        for key, r in research.ledger(project)["requests"].items():
            if r["study"] != plan["id"] or r["competitor"] != c["id"] or r["source"] != "media" or r["status"] != "ok": continue
            try: media.verified_review(project, key)
            except (ValueError, KeyError, OSError): continue
            if r.get("origin", "ads") == "ads": reviewed["ads"] += 1
            elif (r.get("inspection") or {}).get("kind") == "video": reviewed["instagram_video"] += 1
        if any(r["module"] == "ads" for r in mine):
            files = [confined(project, f"research/ads/{plan['id']}-{c['id']}-{g}.json") for g in plan["geo"]]
            unique = sum(ads.verify_summary(project, read_json(f))["unique_ads"] for f in files if f.is_file())
            collected[(c["id"], "ads")] = (unique, None)
            if "creative" in c["modules"] and unique: collected[(c["id"], "creatives")] = (unique, reviewed["ads"])
        if any(r["source"] == "tikhub" for r in mine):
            index = instagram.summary(project, c["id"])
            collected[(c["id"], "posts")] = (len(index["posts"]), None)
            videos = sum(1 for versions in index["posts"].values() if versions[-1].get("is_video"))
            if videos: collected[(c["id"], "videos")] = (videos, reviewed["instagram_video"])
            if index["comments"]: collected[(c["id"], "comments")] = (len(index["comments"]), None)
    for key in collected:
        if key not in samples: raise ValueError(f"Describe the {key[1]} sample for {key[0]}: population, selected, reviewed, method, strata")
    for (cid, unit), sample in samples.items():
        if unit not in UNITS or not sample.get("method") or not sample.get("strata"): raise ValueError("Sample needs a unit, selection method and strata")
        values = [sample.get(k) for k in ("population", "selected", "reviewed")] + [sample.get("unavailable", 0)]
        if not all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in values) or not values[2] <= values[1] <= values[0] or values[2] + values[3] > values[0]:
            raise ValueError("Sample counts: reviewed ≤ selected ≤ population and reviewed + unavailable ≤ population")
        if values[3] and not sample.get("unavailable_reason"): raise ValueError("Say why materials were unavailable")
        available, verified = collected.get((cid, unit), (0, None))
        if sample["population"] < available: raise ValueError(f"{cid}: population of {unit} is {sample['population']}, but the tool collected {available}")
        if unit in {"ads", "posts", "comments"} and sample["selected"] > available: raise ValueError(f"{cid}: {sample['selected']} {unit} selected but only {available} collected")
        if verified is not None and sample["reviewed"] > verified: raise ValueError(f"{cid}: {sample['reviewed']} {unit} reviewed but only {verified} verified media reviews")
        sample["collected_by_tool"] = available
    return collected


def validate(project, analysis):
    refs = {}
    # Rich analysis is optional for legacy dossier imports, explicit in new research templates.
    strict = analysis.get("schema_version") in (2, 3)
    v3 = analysis.get("schema_version") == 3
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
            if claim.get("actual_targeting") or claim.get("performance_verified") or claim.get("sales_verified"):
                raise ValueError("Public research does not establish targeting, performance or sales")
    if v3:
        for item in analysis.get("findings", []):
            with claim_scope(project, analysis, item):
                check_v3_finding(project, analysis, item, {c["id"]: c.get("role") for c in research.current(project)["plan"]["competitors"]})
        if not analysis.get("studies"): check_samples(project, analysis)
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
        # The failing check is named so the agent fixes the claim instead of guessing.
        print(json.dumps({"stopped": True, "error_type": type(exc).__name__, "detail": "Check source bindings, exact anchors and review scope: " + str(exc)[:300]}, ensure_ascii=False)); return 1

if __name__ == "__main__": raise SystemExit(main())
