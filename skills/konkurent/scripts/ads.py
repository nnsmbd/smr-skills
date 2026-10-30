"""Bounded ScrapeCreators Meta Ads Library adapter. Dry-run unless --live."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, HTTPRedirectHandler, build_opener
from core import confined, evidence, now, read_json, slug, write_json
import research

BASE = "https://api.scrapecreators.com"
ROUTES = {"companies": "/v1/facebook/adLibrary/search/companies", "company_ads": "/v1/facebook/adLibrary/company/ads", "details": "/v1/facebook/adLibrary/ad", "search_ads": "/v1/facebook/adLibrary/search/ads"}
DOCS = "https://docs.scrapecreators.com/v1/facebook/adlibrary/"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def live_transport(operation, params):
    from credentials import get_key
    key = get_key("scrapecreators")
    # No query secrets, redirects, retries, transcription, alternate host or arbitrary routes.
    encoded = urlencode(params)
    method = "POST" if operation in {"company_ads", "search_ads"} and len(encoded) > 6000 else "GET"
    data = json.dumps(params).encode() if method == "POST" else None
    request = Request(BASE + ROUTES[operation] + (("?" + encoded) if method == "GET" else ""), data=data, headers={"x-api-key": key, "Accept": "application/json", "Content-Type": "application/json"}, method=method)
    try:
        with build_opener(NoRedirect()).open(request, timeout=60) as response:
            return response.status, response.read().replace(key.encode(), b"[REDACTED]")
    except HTTPError as exc:
        return exc.code, exc.read().replace(key.encode(), b"[REDACTED]")

def rows(operation, payload):
    if operation == "details":
        if not (payload.get("adArchiveID") or payload.get("ad_archive_id")): raise ValueError("Details missing Ad ID")
        return [payload]
    key = "results" if operation == "company_ads" else "searchResults"
    if not isinstance(payload.get(key), list): raise ValueError("Response schema changed: missing " + key)
    if not all(isinstance(r, dict) for r in payload[key]): raise ValueError("Response contains non-object records")
    return payload[key]

def load_response(project, receipt):
    raw = confined(project, receipt["raw_path"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != receipt["raw_sha256"]:
        raise ValueError("Original API response changed")
    return json.loads(raw)

def effective_page(project, competitor, c):
    identity = c["identity"]
    if identity.get("page_id") and identity.get("verification_ref") and identity["confidence"] == "confirmed":
        return str(identity["page_id"])
    record = research.current(project)
    binding = read_json(confined(project, f"research/identities/{record['plan']['id']}-{slug(competitor)}.json"))
    if binding["plan_digest"] != record["digest"]: raise ValueError("Identity binding is stale; verify against current plan")
    return binding["page_id"]

def bind_identity(project, competitor, request_key, page_id):
    """Only a unique exact approved Instagram handle can bind a previously unknown Page ID."""
    if not str(page_id).isdigit(): raise ValueError("Page ID must be numeric")
    record, c, _ = research.scope(project, competitor, "ads", "scrapecreators")
    receipt = research.ledger(project)["requests"][request_key]
    if receipt["status"] != "ok" or receipt["study"] != record["plan"]["id"] or receipt["competitor"] != competitor or receipt["request"]["operation"] != "companies":
        raise ValueError("Need this competitor's successful Companies response")
    payload = load_response(project, receipt)
    expected = {h.lower().lstrip("@") for h in c["identity"].get("expected_handles", [])}
    matches = [r for r in rows("companies", payload) if str(r.get("ig_username", "")).lower().lstrip("@") in expected]
    if len(matches) != 1 or str(matches[0].get("page_id")) != str(page_id):
        raise ValueError("Identity ambiguous: compare original pages/control IDs and reapprove exact identity")
    binding = {"page_id": str(page_id), "plan_digest": record["digest"], "source_request": request_key, "matched_handle": matches[0]["ig_username"], "confirmed_at": now()}
    write_json(confined(project, f"research/identities/{record['plan']['id']}-{slug(competitor)}.json"), binding)
    return binding

def validate_request(project, competitor, operation, params):
    record, c, spec = research.scope(project, competitor, "ads", "scrapecreators")
    if operation not in ROUTES or operation not in spec["operations"]: raise ValueError("Ads operation outside approved plan")
    source = record["plan"].get("sources", {}).get("scrapecreators", {})
    try: checked = dt_date(source["docs_checked_at"])
    except (KeyError, ValueError, TypeError): raise ValueError("Record current official documentation and pricing check first")
    import datetime as dt
    age = (dt.datetime.now(dt.timezone.utc).date() - checked).days
    if not str(source.get("docs_url", "")).startswith("https://docs.scrapecreators.com/") or not 0 <= age <= 7 or source.get("request_credit_ceiling") != 1:
        raise ValueError("Docs/pricing check stale or not supported; stop and refresh approval")
    if operation == "companies":
        if set(params) != {"query"} or params["query"] not in c["identity"].get("queries", [c["name"]]):
            raise ValueError("Only exact approved company discovery queries")
    elif operation == "details":
        if set(params) != {"id", "trim", "get_transcript", "allow_long_transcription"} or params["trim"] != "false" or params["get_transcript"] != "false" or params["allow_long_transcription"] != "false":
            raise ValueError("Details: no transcription and untrimmed response")
        page = effective_page(project, competitor, c)
        # Details are limited to IDs actually observed for this page in this approved study.
        found = False
        for row in research.ledger(project)["requests"].values():
            if row["study"] != record["plan"]["id"] or row["competitor"] != competitor or row["status"] != "ok" or row["request"].get("operation") != "company_ads": continue
            if row["request"]["params"].get("pageId") != page: continue
            payload = load_response(project, row)
            if str(params["id"]) in [str(r.get("ad_archive_id")) for r in rows("company_ads", payload)]: found = True
        if not found: raise ValueError("Ad Details needs an observed scoped Ad ID")
    else:
        allowed = {"pageId", "country", "status", "media_type", "trim", "cursor", "start_date", "end_date"} if operation == "company_ads" else {"query", "country", "status", "media_type", "trim", "cursor", "start_date", "end_date"}
        if set(params) - allowed: raise ValueError("Unapproved Ads parameter")
        if params.get("country") not in record["plan"]["geo"] or params.get("status") != spec.get("status", "ACTIVE") or params.get("media_type") != spec.get("media_type", "ALL") or params.get("trim") != "false":
            raise ValueError("Ads filters outside approved plan")
        for date in ("start_date", "end_date"):
            if params.get(date) != record["plan"]["period"].get(date): raise ValueError("Date filters outside approved period")
        if operation == "company_ads" and params.get("pageId") != effective_page(project, competitor, c): raise ValueError("Wrong Page ID")
        if operation == "search_ads" and params.get("query") not in spec.get("search_queries", []): raise ValueError("Keyword search not explicitly approved")
        # Cursor comes only from an earlier same-scope page. No arbitrary cursors/scope mixing.
        cursor = params.get("cursor")
        matching = [r for r in research.ledger(project)["requests"].values() if r["study"] == record["plan"]["id"] and r["competitor"] == competitor and r["status"] == "ok" and r["request"].get("operation") == operation and {k:v for k,v in r["request"]["params"].items() if k != "cursor"} == {k:v for k,v in params.items() if k != "cursor"}]
        if cursor and not any(load_response(project, r).get("cursor") == cursor for r in matching): raise ValueError("Cursor has no matching approved source page")
        if len(matching) >= spec["max_pages"] and not any(r["request"]["params"] == params for r in matching): raise ValueError("Pagination ceiling reached; save partial result")
    return record, c, spec

def dt_date(value):
    import datetime as dt
    return dt.date.fromisoformat(value)

def request(project, competitor, operation, params, live=False, transport=None):
    record, c, spec = validate_request(project, competitor, operation, params)
    if transport is not None and not record["plan"].get("fixture_only"):
        raise ValueError("Test transport requires a separate fixture-only project")
    if live and record["plan"].get("fixture_only"):
        raise ValueError("Fixture-only plan cannot call live APIs")
    descriptor = {"operation": operation, "params": params}
    if not live and transport is None:
        return {"dry_run": True, "request": descriptor, "max_credits": 1, "network_called": False}
    key, receipt, fresh = research.reserve(project, competitor, "ads", "scrapecreators", descriptor, 1)
    if not fresh:
        if receipt.get("fixture") and not record["plan"].get("fixture_only"):
            raise ValueError("Synthetic response cannot be reused in live research")
        if receipt["status"] != "ok": raise ValueError("Request already attempted; no automatic retry after error/crash")
        raw = confined(project, receipt["raw_path"])
        if hashlib.sha256(raw.read_bytes()).hexdigest() != receipt["raw_sha256"]: raise ValueError("Cached raw response changed")
        return {"key": key, "receipt": receipt, "payload": json.loads(raw.read_bytes()), "reused": True}
    started = time.monotonic()
    raw_path = confined(project, f"research/raw/{key}.json")
    charged = None
    fields = {}
    try:
        status, raw = (transport or live_transport)(operation, params)
        if not isinstance(raw, bytes): raise ValueError("Transport must return original bytes")
        raw_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        raw_path.write_bytes(raw); raw_path.chmod(0o600)
        fields = {"http_status": status, "raw_path": str(raw_path.relative_to(confined(project, "."))), "raw_sha256": hashlib.sha256(raw).hexdigest(), "fixture": transport is not None}
        payload = json.loads(raw)
        if not isinstance(payload, dict): raise ValueError("Expected response object")
        fields.update(provider_cached=payload.get("cached"), provider_cached_at=payload.get("cached_at"))
        value = payload.get("credits_charged")
        charged = value if research.number(value) else None
        if status != 200 or payload.get("success") is not True: raise ValueError("API response unsuccessful; inspect saved raw locally")
        result_rows = rows(operation, payload)
        if operation != "companies":
            page = effective_page(project, competitor, c) if operation != "search_ads" else None
            for row in result_rows:
                if not (row.get("ad_archive_id") or row.get("adArchiveID")): raise ValueError("Ads record missing identifier")
                if page and str(row.get("page_id", row.get("pageID", ""))) != page: raise ValueError("API returned another advertiser; raw preserved, do not mix")
        ev = evidence(project, raw, "json", BASE + ROUTES[operation], "ScrapeCreators raw response" + ("; synthetic fixture" if transport else ""))
        fields["evidence_id"] = ev["id"]
        receipt = research.finish(project, key, "ok", charged, elapsed_seconds=time.monotonic()-started, **fields)
        if receipt.get("overrun"): raise RuntimeError("Unexpected charge; requests frozen for manual reconciliation")
        return {"key": key, "receipt": receipt, "payload": payload, "reused": False}
    except Exception as exc:
        book = research.ledger(project)
        if book["requests"][key]["status"] == "pending":
            research.finish(project, key, "error", charged, error_type=type(exc).__name__, elapsed_seconds=time.monotonic()-started, **fields)
        # Transport exceptions can echo request headers and URLs. Never propagate their text.
        raise ValueError("Ads request stopped; inspect local receipt/raw. No automatic retry. " + type(exc).__name__) from None

def text(value):
    return value.get("text") if isinstance(value, dict) else value

def normalize(row, receipt, country, status):
    snap = row.get("snapshot") or {}
    ad_id = str(row.get("ad_archive_id", row.get("adArchiveID", "")))
    cards = snap.get("cards") or []
    result = {"ad_id": ad_id, "meta_url": "https://www.facebook.com/ads/library/?id=" + ad_id, "page_id": str(row.get("page_id", row.get("pageID", ""))), "is_active": row.get("is_active", row.get("isActive")), "start_date_raw": row.get("start_date", row.get("startDate")), "end_date_raw": row.get("end_date", row.get("endDate")), "platforms_reported": row.get("publisher_platform", row.get("publisherPlatform")), "format_reported": snap.get("display_format"), "body": text(snap.get("body")), "title": text(snap.get("title")), "cta": snap.get("cta_text"), "landing_url": snap.get("link_url"), "images": snap.get("images") or [], "videos": snap.get("videos") or [], "cards": cards, "card_count": len(cards), "country_context": country, "status_filter": status, "collation_id": row.get("collation_id", row.get("collationID")), "observed_at": receipt["finished_at"], "evidence_id": receipt["evidence_id"], "raw_path": receipt["raw_path"], "url_content_verified": False, "provider_cached": receipt.get("provider_cached"), "provider_cached_at": receipt.get("provider_cached_at")}
    result["snapshot_digest"] = research.digest(snap)
    import datetime as dt
    for field in ("start_date", "end_date"):
        value = result[field + "_raw"]
        try:
            result[field + "_iso"] = dt.datetime.fromtimestamp(float(value), dt.timezone.utc).isoformat() if value is not None else None
        except (TypeError, ValueError, OverflowError, OSError): result[field + "_iso"] = None
    result["date_status_warning"] = bool(result["is_active"] and result["end_date_iso"] and result["end_date_iso"] < now())
    result["active_age_days"] = None
    if result["is_active"] is True and result["start_date_iso"]:
        observed_day = dt.datetime.fromisoformat(result["observed_at"].replace("Z", "+00:00"))
        result["active_age_days"] = max(0, (observed_day - dt.datetime.fromisoformat(result["start_date_iso"])).days)
    result["long_running_attention_signal"] = result["active_age_days"] is not None and result["active_age_days"] >= 60
    result["profitability"] = "unknown"
    result["missing_fields"] = [k for k in ("is_active", "start_date_raw", "platforms_reported", "format_reported", "body", "cta", "landing_url") if result[k] in (None, "", [])]
    return result

def verify_summary(project, data):
    expected = {}
    book = research.ledger(project)
    for key in data["page_requests"]:
        row = book["requests"][key]
        if row["study"] != data["study_id"] or row["competitor"] != data["competitor"] or row["status"] != "ok" or row["request"]["operation"] != "company_ads": raise ValueError("Collection page binding changed")
        __import__("core").verify_evidence(project, row["evidence_id"])
        payload = load_response(project, row)
        for node in rows("company_ads", payload):
            item = normalize(node,row,data["country"],data["status_filter"])
            expected.setdefault(item["ad_id"],[]).append(item)
    if set(expected) != set(data["ads"]) or len(expected) != data["unique_ads"]: raise ValueError("Collection IDs differ from raw")
    for aid, versions in expected.items():
        if len(versions) != len(data["ads"][aid]): raise ValueError("Collection versions differ from raw")
        for a,b in zip(versions,data["ads"][aid]):
            for key in ("body","title","cta","landing_url","cards","images","videos","is_active","start_date_raw","end_date_raw","platforms_reported","format_reported","page_id"):
                if a[key] != b[key]: raise ValueError("Ad index differs from original: " + key)
    return data


def collect(project, competitor, country, live=False, transport=None):
    record, c, spec = research.scope(project, competitor, "ads", "scrapecreators")
    params = {"pageId": effective_page(project, competitor, c), "country": country, "status": spec.get("status", "ACTIVE"), "media_type": spec.get("media_type", "ALL"), "trim": "false"}
    for date in ("start_date", "end_date"):
        if record["plan"]["period"].get(date): params[date] = record["plan"]["period"][date]
    if not live and transport is None: return request(project, competitor, "company_ads", params)
    output = confined(project, f"research/ads/{record['plan']['id']}-{slug(competitor)}-{country}.json")
    observed, seen_cursors, pages, counts = {}, set(), [], []
    duplicate_count = 0
    complete = False
    stopped = None
    try:
        while True:
            result = request(project, competitor, "company_ads", params, live, transport)
            payload = result["payload"]
            pages.append(result["key"])
            counts.append(payload.get("count", payload.get("total_count", payload.get("searchResultsCount"))))
            for row in rows("company_ads", payload):
                item = normalize(row, result["receipt"], country, params["status"])
                versions = observed.setdefault(item["ad_id"], [])
                duplicate_count += bool(versions)
                versions.append(item)  # Preserve every observed occurrence/version; count Ads by dictionary key.
            cursor = payload.get("cursor")
            if cursor in (None, ""):
                complete = True; break
            if not isinstance(cursor, str) or cursor in seen_cursors:
                raise ValueError("Cursor repeated or invalid; pagination incomplete")
            seen_cursors.add(cursor)
            if len(pages) >= spec["max_pages"]: raise ValueError("Approved page ceiling reached with a continuation cursor")
            params = {**params, "cursor": cursor}
    except (ValueError, OSError) as exc:
        stopped = str(exc)
    summary = {"study_id": record["plan"]["id"], "plan_version": record["version"], "plan_digest": record["digest"], "competitor": competitor, "country": country, "status_filter": params["status"], "page_id": params["pageId"], "unique_ads": len(observed), "api_counts_by_page": counts, "page_requests": pages, "pagination_complete": complete, "stop_reason": stopped, "duplicate_occurrences": duplicate_count, "ads": observed, "coverage_vs_original_meta": "unverified", "spent_or_reserved_project_credits": research.total(research.ledger(project))}
    flat = [versions[0] for versions in observed.values()]
    fields = ("is_active", "start_date_raw", "platforms_reported", "format_reported", "body", "cta", "landing_url")
    summary["field_coverage"] = {field: {"filled": sum(row[field] not in (None, "", []) for row in flat), "total": len(flat)} for field in fields}
    summary["card_records"] = sum(row["card_count"] for row in flat)
    summary["formats"] = {str(fmt): sum(str(row["format_reported"]) == fmt for row in flat) for fmt in {str(row["format_reported"]) for row in flat}}
    summary["date_status_warnings"] = sum(row["date_status_warning"] for row in flat)
    write_json(output, summary)
    return {"file": str(output), "unique_ads": len(observed), "pagination_complete": complete, "stop_reason": stopped, "project_spent_or_reserved": summary["spent_or_reserved_project_credits"]}

def compare_controls(project, summary, baseline):
    """Presence recall on independent controls; per-field status is never inferred from HTTP 200."""
    from core import verify_evidence
    if baseline.get("country") != summary["country"] or baseline.get("status_filter") != summary["status_filter"]:
        raise ValueError("Control and API GEO/status scopes differ")
    if not baseline.get("observed_at") or not baseline.get("reviewer"):
        raise ValueError("Record when and by whom original Meta was observed")
    controls=baseline.get("rows",[])
    if len({str(row["ad_id"]) for row in controls}) != len(controls): raise ValueError("Duplicate control IDs would distort denominator")
    checked=[]
    for row in controls:
        confirmed=row.get("original_present") is True
        if confirmed:
            if not row.get("original_evidence_id"): raise ValueError("Independent original controls need source evidence")
            verify_evidence(project,row["original_evidence_id"])
        identifier=str(row["ad_id"])
        versions=summary["ads"].get(identifier,[])
        item={"ad_id":identifier,"api_present":bool(versions),"original_present":row.get("original_present"),"independent_control":confirmed,"meta_url":"https://www.facebook.com/ads/library/?id="+identifier}
        for field, key in (("status","is_active"),("start_date","start_date_raw"),("body","body")):
            original=row.get("original_"+field)
            item[field+"_match"]="not_checked" if original is None or not confirmed else ("missing_api" if not versions else ("match" if any(v.get(key)==original for v in versions) else "mismatch"))
        # Visual equality needs an actual review: don't infer it from signed URLs.
        item["media_match"]=row.get("media_match","not_checked") if row.get("media_review_evidence_id") else "not_checked"
        if row.get("media_review_evidence_id"): verify_evidence(project,row["media_review_evidence_id"])
        checked.append(item)
    denominator=sum(row["independent_control"] for row in checked)
    numerator=sum(row["independent_control"] and row["api_present"] for row in checked)
    return {"rows":checked,"control_ids_found":numerator,"independent_control_ids":denominator,"control_id_match_fraction":numerator/denominator if denominator else None,"approximate_original_meta_count":baseline.get("approximate_meta_count"),"api_unique_ads":summary["unique_ads"],"pagination_complete":summary["pagination_complete"],"population_recall":"unknown; small controls and approximate UI count do not establish full recall","original_observed_at":baseline["observed_at"],"reviewer":baseline["reviewer"]}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True); parser.add_argument("--live", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("companies", "collect", "details", "bind-page"):
        p = sub.add_parser(name); p.add_argument("--competitor", required=True)
        if name == "companies": p.add_argument("--query", required=True)
        if name == "collect": p.add_argument("--country", required=True)
        if name == "details": p.add_argument("--id", required=True)
        if name == "bind-page": p.add_argument("--request-key", required=True); p.add_argument("--page-id", required=True)
    p=sub.add_parser("quality"); p.add_argument("--ads-file",required=True); p.add_argument("--baseline",required=True)
    args = parser.parse_args()
    try:
        if args.command == "quality":
            current=research.current(args.project)
            source_path=__import__("pathlib").Path(args.ads_file).resolve()
            if not source_path.is_relative_to(confined(args.project,"research/ads")): raise ValueError("Only this project's collection summary")
            summary=read_json(source_path)
            if summary.get("study_id") != current["plan"]["id"]: raise ValueError("Collection belongs to another study")
            research.scope(args.project,summary["competitor"],"ads","scrapecreators")
            result=compare_controls(args.project,summary,read_json(args.baseline))
            output=source_path.with_suffix(".quality.json");write_json(output,result)
            result={"file":str(output),"control_id_match_fraction":result["control_id_match_fraction"],"population_recall":"unknown"}
        elif args.command == "collect": result = collect(args.project, args.competitor, args.country, args.live)
        elif args.command == "bind-page": result = bind_identity(args.project, args.competitor, args.request_key, args.page_id)
        else:
            operation = "companies" if args.command == "companies" else "details"
            params = {"query": args.query} if operation == "companies" else {"id": args.id, "trim": "false", "get_transcript": "false", "allow_long_transcription": "false"}
            response = request(args.project, args.competitor, operation, params, args.live)
            result = {k:v for k,v in response.items() if k != "payload"}  # Raw media links/response bodies stay local.
        print(json.dumps(result, ensure_ascii=False, indent=2)); return 0
    except Exception as exc:
        print(json.dumps({"stopped": True, "error_type": type(exc).__name__, "detail": "Check approved scope, identity, docs and local receipts. Credentials and provider errors are not printed."})); return 1

if __name__ == "__main__": raise SystemExit(main())
