"""Scoped Instagram research through the official TikHub SDK; dry-run by default."""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import importlib.metadata
import json
import re
import time
from pathlib import Path
from urllib.parse import urlparse
from core import confined, evidence, now, read_json, slug, verify_evidence, write_json
import research

SDK_VERSION = "2.2.0"
METHODS = {"profile": "fetch_user_info_by_username_v2", "posts": "fetch_user_posts", "reels": "fetch_user_reels", "details": "fetch_post_by_url_v2", "comments": "fetch_post_comments"}
# instagram_v1.fetch_post_comments_v2 returned HTTP 400 even for the provider's documented demo parameters (2026-10-30);
# comments use the official instagram_v2 route, addressed by an observed post shortcode.
# instagram_v1.fetch_user_posts_v2 returned HTTP 400 for some accounts while instagram_v2 worked (2026-10-30).
RESOURCES = {**{operation: "instagram_v1" for operation in METHODS}, "comments": "instagram_v2", "posts": "instagram_v2"}
CURSOR_PARAM = {"posts": "pagination_token", "reels": "max_id", "comments": "pagination_token"}


def route(operation):
    return "/api/v1/" + RESOURCES[operation].replace("_", "/") + "/" + METHODS[operation]


def unwrap(payload):
    value = payload.get("data") if isinstance(payload, dict) else None
    for _ in range(4):
        if isinstance(value, dict) and isinstance(value.get("data"), dict): value = value["data"]
        else: break
    return value


def profile_object(payload):
    value = unwrap(payload)
    if not isinstance(value, dict): raise ValueError("Profile response data is unavailable")
    if isinstance(value.get("user"), dict): value = value["user"]
    elif isinstance(value.get("graphql"), dict): value = value["graphql"].get("user", {})
    if not value.get("username") or value.get("id", value.get("pk")) is None:
        raise ValueError("Profile schema changed or returned only echoed query parameters")
    return value


def nodes(payload, operation):
    data = unwrap(payload)
    if operation == "profile": data = profile_object(payload)
    if not isinstance(data, dict): raise ValueError("Expected object in response data")
    if operation == "comments":
        values = data.get("comments", data.get("items"))
    elif isinstance(data.get("items"), list):
        values = data["items"]
    else:
        edge = data.get("edge_owner_to_timeline_media", data.get("edge_felix_video_timeline", data))
        if isinstance(edge, dict) and isinstance(edge.get("edges"), list):
            return [e["node"] for e in edge["edges"] if isinstance(e, dict) and isinstance(e.get("node"), dict)]
        if isinstance(data.get("user"), dict):
            nested = {"data": data["user"]}
            return nodes(nested, "posts")
        values = data.get("items", data.get("reels", data.get("posts")))
    if values is None and operation == "profile": return []
    if not isinstance(values, list) or not all(isinstance(v, dict) for v in values): raise ValueError("Unknown list schema; preserve raw and stop")
    return [v.get("media", v) for v in values]


def next_cursor(payload, operation):
    if operation == "posts" and isinstance(payload, dict) and isinstance(payload.get("data"), dict) and "pagination_token" in payload["data"]:
        if not nodes(payload, operation): return None
        cursor = payload["data"]["pagination_token"]
        if cursor is not None and not isinstance(cursor, str): raise ValueError("Invalid pagination cursor")
        return cursor or None
    if operation == "comments":
        outer = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(outer, dict) or not nodes(payload, operation): return None
        cursor = outer.get("pagination_token")
        if cursor is not None and not isinstance(cursor, str): raise ValueError("Invalid pagination cursor")
        return cursor or None
    data = unwrap(payload)
    if not isinstance(data, dict): return None
    if operation == "posts":
        if isinstance(data.get("user"), dict): data = data["user"]
        data = data.get("edge_owner_to_timeline_media", data)
        page = data.get("page_info", data)
        cursor = page.get("end_cursor")
        more = page.get("has_next_page", data.get("has_more"))
    elif operation == "reels":
        page = data["paging_info"] if isinstance(data.get("paging_info"), dict) else data
        cursor, more = page.get("next_max_id", page.get("max_id")), page.get("more_available", page.get("has_more"))
    else: cursor, more = data.get("next_min_id", data.get("min_id")), data.get("has_more_comments", data.get("has_more_headload_comments", data.get("has_more")))
    if more is False: return None
    if more is True and not cursor: raise ValueError("Provider reports continuation without cursor")
    if cursor is not None and not isinstance(cursor, str): raise ValueError("Invalid pagination cursor")
    return cursor or None


def count(value):
    if isinstance(value, dict): value = value.get("count")
    if isinstance(value, str) and value.isdigit(): value = int(value)
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def shortcode(node):
    return node.get("shortcode", node.get("code"))


def public_post_url(url):
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in {"instagram.com", "www.instagram.com"} or parsed.query or parsed.fragment or parsed.username or parsed.password:
        raise ValueError("Use an exact public Instagram post URL")
    match = re.fullmatch(r"/(p|reel)/([A-Za-z0-9_-]+)/?", parsed.path)
    if not match: raise ValueError("A post/reel shortcode is required")
    return match[2]


def summary_path(project, competitor, study):
    return confined(project, f"research/instagram/{study}-{slug(competitor)}.json")


def summary(project, competitor):
    record, c, spec = research.scope(project, competitor, "social", "tikhub")
    path = summary_path(project, competitor, record["plan"]["id"])
    return read_json(path) if path.exists() else {"study_id": record["plan"]["id"], "competitor": competitor, "profiles": [], "posts": {}, "comments": {}, "pagination": {}, "warnings": [], "duplicate_occurrences": 0}


def verify_index(project, competitor):
    record, _, _ = research.scope(project, competitor, "social", "tikhub")
    index = summary(project, competitor)
    sources = {r["evidence_id"]:r for r in approved_rows(project, record, competitor)}
    originals = {eid:cached_payload(project,row) for eid,row in sources.items()}
    known = observed_posts(project, record, competitor)
    for user in index["profiles"]:
        original = profile_object(originals[user["evidence_id"]])
        if user["username"] != original["username"] or user["id"] != str(original.get("id", original.get("pk"))) or user["followers"] != count(original.get("follower_count", original.get("edge_followed_by"))) or user["posts_reported"] != count(original.get("media_count",original.get("edge_owner_to_timeline_media"))):
            raise ValueError("Profile index differs from original")
    for code, versions in index["posts"].items():
        for item in versions:
            row = sources[item["raw_evidence_id"]]; op = row["request"]["operation"]
            if op == "details":
                if public_post_url(row["request"]["params"]["post_url"]) != code: raise ValueError("Details index identity changed")
                node = unwrap(originals[item["raw_evidence_id"]])
                if isinstance(node.get("items"),list): node=node["items"][0]
            else: node = next(n for n in nodes(originals[item["raw_evidence_id"]],op) if shortcode(n) == code)
            expected = normalize_post(node, {**row,"request_key":item["metrics"]["likes"]["source_request"]}, known.get(code))
            for key in ("id","shortcode","caption","taken_at_timestamp","media","format_reported","is_video"):
                if item.get(key) != expected.get(key): raise ValueError("Post index differs from original: " + key)
            for key in expected["metrics"]:
                # Indexes written before ig_plays existed simply lack that metric; they are not rewritten.
                if key == "ig_plays" and key not in item["metrics"]: continue
                if item["metrics"][key]["value"] != expected["metrics"][key]["value"] or item["metrics"][key]["evidence_id"] != row["evidence_id"]: raise ValueError("Metric index differs from original")
    for versions in index["comments"].values():
        for item in versions:
            row=sources[item["evidence_id"]]
            node=next(n for n in nodes(originals[item["evidence_id"]],"comments") if str(n.get("pk",n.get("id")))==item["id"])
            if item["text"] != node["text"] or item["post_code"] != str(row["request"]["params"]["code_or_url"]): raise ValueError("Comment index differs from original")
    return index


def cached_payload(project, row):
    ref = verify_evidence(project, row["evidence_id"])
    raw = confined(project, row["raw_path"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != row["raw_sha256"] or ref["sha256"] != row["raw_sha256"]:
        raise ValueError("Original Instagram response changed")
    return json.loads(raw)


def approved_rows(project, record, competitor, operation=None):
    return [r for r in research.ledger(project)["requests"].values() if r["study"] == record["plan"]["id"] and r["competitor"] == competitor and r["source"] == "tikhub" and r["status"] == "ok" and (operation is None or r["request"].get("operation") == operation)]


def observed_posts(project, record, competitor):
    result = {}
    for row in approved_rows(project, record, competitor):
        op = row["request"]["operation"]
        if op not in {"profile", "posts", "reels"}: continue
        for node in nodes(cached_payload(project, row), op):
            code = shortcode(node)
            if code: result[code] = node
    selected = set(summary(project, competitor)["posts"])
    return {k:v for k,v in result.items() if k in selected}


def validate_request(project, competitor, operation, params):
    record, c, spec = research.scope(project, competitor, "social", "tikhub")
    if operation not in METHODS or operation not in spec.get("operations", []): raise ValueError("TikHub operation outside approved plan")
    username = c["identity"].get("instagram_username")
    if not username or not re.fullmatch(r"[A-Za-z0-9_.]{1,30}", username): raise ValueError("Approve an exact Instagram username")
    contract = record["plan"].get("sources", {}).get("tikhub", {})
    checked = dt.date.fromisoformat(contract.get("docs_checked_at", ""))
    age = (dt.datetime.now(dt.timezone.utc).date() - checked).days
    costs = contract.get("max_request_usd", {})
    if not 0 <= age <= 7 or contract.get("sdk_version") != SDK_VERSION or not str(contract.get("docs_url", "")).startswith(("https://docs.tikhub.io/", "https://github.com/TikHub/")) or operation not in costs:
        raise ValueError("Fresh official SDK/route/pricing contract required")
    price = research.money(costs[operation])
    if price <= 0: raise ValueError("Reserve an explicit positive request cost ceiling")
    if operation == "profile":
        if params != {"username": username}: raise ValueError("Wrong Instagram username")
    else:
        profiles = approved_rows(project, record, competitor, "profile")
        if not profiles: raise ValueError("Fetch and verify this advertiser's profile first")
        user = profile_object(cached_payload(project, profiles[-1]))
        user_id = str(user.get("id", user.get("pk")))
        if operation == "posts":
            if set(params) - {"username", "user_id", "pagination_token"} or params.get("user_id") != user_id or params.get("username") != username: raise ValueError("Wrong owner/list parameters")
        elif operation == "reels":
            allowed = {"user_id", "count", CURSOR_PARAM[operation]}
            if set(params) - allowed or params.get("user_id") != user_id: raise ValueError("Wrong owner/list parameters")
            if not isinstance(params.get("count"), int) or isinstance(params["count"], bool) or not 1 <= params["count"] <= spec.get("page_size", 12): raise ValueError("Page count exceeds approved volume")
        else:
            observed = observed_posts(project, record, competitor)
            if operation == "details":
                if set(params) != {"post_url"} or public_post_url(params["post_url"]) not in observed: raise ValueError("Details need an observed post of this owner")
            else:
                allowed = {"code_or_url", "sort_by", "pagination_token"}
                if set(params) - allowed or str(params.get("code_or_url")) not in observed or params.get("sort_by") != spec.get("comment_sort", "popular"):
                    raise ValueError("Comments need an observed scoped post and approved sort")
    if operation in CURSOR_PARAM:
        cursor_key = CURSOR_PARAM[operation]
        descriptor = {k:v for k,v in params.items() if k != cursor_key}
        previous = [r for r in approved_rows(project, record, competitor, operation) if {k:v for k,v in r["request"]["params"].items() if k != cursor_key} == descriptor]
        cursor = params.get(cursor_key)
        if cursor and not any(next_cursor(cached_payload(project, r), operation) == cursor for r in previous): raise ValueError("Foreign or invented cursor")
        if len(previous) >= spec.get("max_pages", 1) and not any(r["request"]["params"] == params for r in previous): raise ValueError("Approved pagination ceiling reached")
    return record, c, spec, price


def redact(value, secret=None):
    if isinstance(value, dict): return {str(k): ("[REDACTED]" if str(k).lower() in {"api_key", "authorization", "access_token", "refresh_token", "cookies", "password"} else redact(v, secret)) for k,v in value.items()}
    if isinstance(value, list): return [redact(v, secret) for v in value]
    if isinstance(value, str) and secret: return value.replace(secret, "[REDACTED]")
    return value


def normalize_post(node, receipt, fallback=None):
    fallback = fallback or {}
    code = shortcode(node) or shortcode(fallback)
    text = node.get("caption")
    if isinstance(text, dict): text = text.get("text")
    if text is None: text = "\n".join(e.get("node", {}).get("text", "") for e in node.get("edge_media_to_caption", {}).get("edges", [])) or None
    owner = node.get("owner", node.get("user", {}))
    owner = owner if isinstance(owner, dict) else {}
    metrics = {"likes": count(node.get("like_count", node.get("edge_liked_by", node.get("edge_media_preview_like")))), "comments": count(node.get("comment_count", node.get("edge_media_to_comment"))), "views": count(node.get("video_view_count", node.get("view_count"))), "plays": count(node.get("play_count")), "ig_plays": count(node.get("ig_play_count"))}
    media = list(node.get("medias") or [])
    for key, role in (("video_url", "video"), ("display_url", "image"), ("thumbnail_src", "thumbnail")):
        if node.get(key): media.append({"type": role, "link": node[key]})
    if node.get("video_versions") and not node.get("video_url"):
        media.append({"type":"video", "data":{"video_versions":node["video_versions"]}})
    if node.get("image_versions2") and not node.get("display_url"):
        media.append({"type":"thumbnail" if node.get("is_video") or node.get("media_type") == 2 else "image", "data":{"image_versions2":node["image_versions2"]}})
    for i, child in enumerate(node.get("carousel_media") or []): media.append({"type": "video" if child.get("media_type") == 2 else "image", "index": i, "data": child})
    for i, edge in enumerate(node.get("edge_sidecar_to_children", {}).get("edges", [])): media.append({"type": "video" if edge.get("node", {}).get("is_video") else "image", "index": i, "data": edge.get("node")})
    return {"id": str(node.get("pk", node.get("id", fallback.get("id", "")))), "shortcode": code, "url": "https://www.instagram.com/p/" + code + "/" if code else None, "username": node.get("username", owner.get("username")), "format_reported": node.get("__typename", node.get("media_type", fallback.get("__typename"))), "is_video": node.get("is_video", node.get("media_type") == 2 if node.get("media_type") else fallback.get("is_video")), "caption": text, "taken_at_timestamp": node.get("taken_at_timestamp", node.get("taken_at")), "metrics": {k: {"value": v, "source_request": receipt["request_key"], "observed_at": receipt["finished_at"], "evidence_id": receipt["evidence_id"]} for k,v in metrics.items()}, "media": media, "media_status": "metadata_only", "raw_evidence_id": receipt["evidence_id"], "raw_path": receipt["raw_path"], "provider_cached": receipt.get("provider_cached"), "provider_cached_at": receipt.get("provider_cached_at")}


def is_collab(node, owner, username):
    """Instagram collab posts appear in each coauthor's feed; accept only if this competitor is a listed coauthor."""
    if not owner.get("username") or owner["username"].lower() == username.lower(): return False
    coauthors = {str(c.get("username", "")).lower() for c in node.get("coauthor_producers") or [] if isinstance(c, dict)}
    return username.lower() in coauthors


def index_response(project, competitor, operation, params, payload, receipt):
    with research.locked(project):
        return _index_response(project, competitor, operation, params, payload, receipt)


def _index_response(project, competitor, operation, params, payload, receipt):
    record, c, spec = research.scope(project, competitor, "social", "tikhub")
    index = summary(project, competitor)
    username = c["identity"]["instagram_username"]
    if operation == "profile":
        user = profile_object(payload)
        if user["username"].lower() != username.lower(): raise ValueError("Provider returned another profile")
        index["profiles"].append({"username": user["username"], "id": str(user.get("id", user.get("pk"))), "name": user.get("full_name"), "biography": user.get("biography"), "followers": count(user.get("follower_count", user.get("edge_followed_by"))), "posts_reported": count(user.get("media_count", user.get("edge_owner_to_timeline_media"))), "observed_at": receipt["finished_at"], "evidence_id": receipt["evidence_id"], "request_key": receipt["request_key"]})
    if operation in {"profile", "posts", "reels"}:
        media_nodes = nodes(payload, operation)
        for node in media_nodes:
            owner = node.get("owner", node.get("user", {})) or {}
            collab = is_collab(node, owner, username)
            if owner.get("username") and owner["username"].lower() != username.lower() and not collab: raise ValueError("Provider mixed competitor posts")
            user_profiles = index["profiles"]
            if not collab and owner.get("id", owner.get("pk")) is not None and user_profiles and str(owner.get("id", owner.get("pk"))) != user_profiles[-1]["id"]:
                raise ValueError("Post owner ID differs from verified profile")
            item = normalize_post(node, receipt)
            if collab: item["collab_owner"] = owner["username"]
            if not item["shortcode"] or not item["id"]: raise ValueError("Post missing stable identifiers")
            if not owner.get("username") and owner.get("id", owner.get("pk")) is None:
                raise ValueError("Post ownership unavailable; raw preserved, do not mix")
            if not in_period(item, record["plan"]): continue
            if item["shortcode"] not in index["posts"] and len(index["posts"]) >= spec.get("max_posts", 24):
                if "Approved post sample reached; raw contains unselected records" not in index["warnings"]: index["warnings"].append("Approved post sample reached; raw contains unselected records")
                continue
            versions = index["posts"].setdefault(item["shortcode"], [])
            index["duplicate_occurrences"] += bool(versions)
            versions.append(item)
    elif operation == "details":
        known = observed_posts(project, record, competitor)
        code = public_post_url(params["post_url"])
        body = unwrap(payload)
        if not isinstance(body, dict): raise ValueError("Unknown details schema")
        if isinstance(body.get("items"), list) and body["items"]: body = body["items"][0]
        details_owner = body.get("owner") or body.get("user") or {}
        if body.get("username", details_owner.get("username")) != username and not is_collab(body, details_owner, username):
            raise ValueError("Details owner was not confirmed")
        if shortcode(body) and shortcode(body) != code: raise ValueError("Details shortcode mismatch")
        item = normalize_post(body, receipt, known[code])
        base = normalize_post(known[code], receipt)
        if not shortcode(body) and (item["caption"] != base["caption"] or item["taken_at_timestamp"] != base["taken_at_timestamp"]):
            raise ValueError("URL details without IDs must match caption and timestamp")
        index["posts"].setdefault(code, []).append(item)
    elif operation == "comments":
        for node in nodes(payload, operation):
            identifier = str(node.get("pk", node.get("id", "")))
            if not identifier or not isinstance(node.get("text"), str): raise ValueError("Comment ID/text missing")
            key = str(params["code_or_url"]) + ":" + identifier
            if key not in index["comments"] and len(index["comments"]) >= spec.get("max_comments", 30):
                if "Approved comment sample reached; raw contains unselected records" not in index["warnings"]: index["warnings"].append("Approved comment sample reached; raw contains unselected records")
                continue
            if key not in index["comments"] and spec.get("max_comments_per_post") and comments_for(index, params["code_or_url"]) >= spec["max_comments_per_post"]: continue
            entry = {"id": identifier, "post_code": str(params["code_or_url"]), "text": node["text"], "created_at": node.get("created_at"), "like_count": count(node.get("comment_like_count", node.get("like_count"))), "source_request": receipt["request_key"], "evidence_id": receipt["evidence_id"], "observed_at": receipt["finished_at"]}
            index["comments"].setdefault(key, []).append(entry)
    write_json(summary_path(project, competitor, record["plan"]["id"]), index)
    return index


def comments_for(index, code):
    return sum(1 for key in index["comments"] if key.split(":", 1)[0] == str(code))


def comment_signal(text):
    """Separate tag-only/emoji-only replies (giveaways, greetings) from comments that can carry a consumer signal."""
    words = [w for w in re.split(r"\s+", text.strip()) if w]
    if not words: return "empty"
    if all(w.startswith("@") for w in words): return "tag_only"
    if not re.search(r"[^\W\d_]", re.sub(r"@\S+", "", text)): return "emoji_or_symbols"
    return "text"


def page_older_than_period(payload, operation, plan):
    """Feeds are newest first; once the oldest item on a page predates the period, later pages are outside it.
    The last item is used because pinned posts sit at the top regardless of date."""
    start = plan["period"].get("start_date")
    items = nodes(payload, operation)
    if not start or not items: return False
    stamp = items[-1].get("taken_at_timestamp", items[-1].get("taken_at"))
    try: return dt.datetime.fromtimestamp(float(stamp), dt.timezone.utc).date().isoformat() < start
    except (ValueError, TypeError, OverflowError, OSError): return False


def in_period(post, plan):
    stamp = post.get("taken_at_timestamp")
    if stamp is None: return True  # Retain with unknown date, never invent a period.
    try: day = dt.datetime.fromtimestamp(float(stamp), dt.timezone.utc).date().isoformat()
    except (ValueError, TypeError, OverflowError, OSError): return True
    return (not plan["period"].get("start_date") or day >= plan["period"]["start_date"]) and (not plan["period"].get("end_date") or day <= plan["period"]["end_date"])


def request(project, competitor, operation, params, live=False, sdk_factory=None):
    record, _, _, price = validate_request(project, competitor, operation, params)
    fixture = sdk_factory is not None
    if fixture and not record["plan"].get("fixture_only"): raise ValueError("Mock SDK requires a fixture-only project")
    if live and record["plan"].get("fixture_only"): raise ValueError("Fixture study cannot call live TikHub")
    if not live and not fixture: return {"dry_run": True, "operation": operation, "params": params, "reserved_usd": str(price), "network_called": False}
    key, old, fresh = research.reserve(project, competitor, "social", "tikhub", {"operation": operation, "params": params}, usd=price)
    if not fresh:
        if old["status"] != "ok" or old.get("fixture") != fixture: raise ValueError("Already attempted or fixture/live mismatch; no automatic retry")
        return {"request_key": key, "receipt": old, "payload": cached_payload(project, old), "reused": True}
    secret = None
    client = None
    started = time.monotonic()
    calls = []
    fields = {"fixture": fixture, "request_key": key, "sdk_version": SDK_VERSION}
    try:
        if importlib.metadata.version("tikhub") != SDK_VERSION: raise ValueError("Install the validated official tikhub version")
        if fixture: client = sdk_factory()
        else:
            from credentials import get_key
            from tikhub import TikHub
            secret = get_key("tikhub")
            client = TikHub(api_key=secret, max_retries=0, timeout=45, parse_response=False)
        if client._retry_policy.max_retries != 0 or client._client.follow_redirects: raise ValueError("SDK retries/redirects must be disabled")
        def on_request(req):
            if calls or req.method != "GET" or req.url.host != "api.tikhub.io" or req.url.path != route(operation) or dict(req.url.params) != {k:str(v) for k,v in params.items()}:
                raise ValueError("SDK attempted an extra or out-of-scope request")
            calls.append({"method": req.method, "path": req.url.path})
        def on_response(res):
            fields.update(http_status=res.status_code, request_id=res.headers.get("x-request-id"))
        client._client.event_hooks["request"].append(on_request)
        client._client.event_hooks["response"].append(on_response)
        try:
            payload = getattr(getattr(client, RESOURCES[operation]), METHODS[operation])(**params)
        except Exception as exc:
            fields.update(exception_type=type(exc).__name__, http_status=getattr(exc, "status_code", fields.get("http_status")))
            body = getattr(exc, "response_body", None)
            if body is not None: save_raw(project, key, redact(body, secret), fields)
            raise ValueError("Official SDK request failed") from None
        if not isinstance(payload, dict): raise ValueError("Expected SDK JSON object")
        payload = redact(payload, secret)
        save_raw(project, key, payload, fields)
        if payload.get("code") not in (0, 200, "200", "0"): raise ValueError("API code is not success; raw preserved")
        fields.update(provider_cached=payload.get("cached"), provider_cached_at=payload.get("cached_at"))
        ev = evidence(project, json.dumps(payload, ensure_ascii=False), "json", "https://api.tikhub.io" + route(operation), "TikHub official SDK response" + ("; synthetic fixture" if fixture else ""))
        # Save the exact same serialized bytes for raw and evidence provenance.
        fields["evidence_id"] = ev["id"]
        fields["raw_sha256"] = ev["sha256"]
        confined(project, fields["raw_path"]).write_bytes(confined(project, ev["path"]).read_bytes())
        provisional = {**fields, "finished_at": now()}
        index_response(project, competitor, operation, params, payload, provisional)
        row = research.finish(project, key, "ok", 0, elapsed_seconds=time.monotonic()-started, http_requests=len(calls), **fields)
        return {"request_key": key, "receipt": row, "payload": payload, "reused": False}
    except Exception as exc:
        if research.ledger(project)["requests"][key]["status"] == "pending":
            cost = "0" if fields.get("http_status") and fields["http_status"] != 200 else None
            research.finish(project, key, "error", 0, charged_usd=cost, error_type=type(exc).__name__, error_detail=str(exc)[:200] if isinstance(exc, ValueError) else None, elapsed_seconds=time.monotonic()-started, http_requests=len(calls), **fields)
        status = fields.get("http_status")
        reason = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
        # Keep the real reason visible: an API error is a gap in coverage, never an observed absence.
        raise ValueError(f"TikHub {operation} stopped: {reason}" + (f"; HTTP {status}" if status else "") + (f"; request_id {fields['request_id']}" if fields.get("request_id") else "") + f"; receipt {key[:12]}. Provider text and keys are not printed; no automatic retry") from None
    finally:
        if client is not None: client.close()


def save_raw(project, key, payload, fields):
    path = confined(project, f"research/instagram/raw/{key}.json")
    raw = json.dumps(payload, ensure_ascii=False).encode()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.write_bytes(raw); path.chmod(0o600)
    fields.update(raw_path=str(path.relative_to(confined(project, "."))), raw_sha256=hashlib.sha256(raw).hexdigest())


def observed_code(project, record, competitor, post):
    """Accept an observed shortcode or numeric media ID and return the observed post shortcode."""
    observed = observed_posts(project, record, competitor)
    if str(post) in observed: return str(post)
    for code, node in observed.items():
        if str(node.get("pk", node.get("id", ""))).split("_")[0] == str(post): return code
    raise ValueError("Comments need an observed scoped post")


def collect(project, competitor, operation, media_id=None, live=False, sdk_factory=None):
    if operation not in {"posts", "reels", "comments"}: raise ValueError("Collect posts, reels or comments")
    record, c, spec = research.scope(project, competitor, "social", "tikhub")
    if operation in {"posts", "reels"}:
        response = request(project, competitor, "profile", {"username": c["identity"].get("instagram_username")}, live, sdk_factory)
        if response.get("dry_run"): return response
        user = profile_object(response["payload"])
        params = {"user_id": str(user.get("id", user.get("pk"))), "count": spec.get("page_size", 12)}
        if operation == "posts": params = {"username": c["identity"]["instagram_username"], "user_id": params["user_id"]}
    else: params = {"code_or_url": observed_code(project, record, competitor, media_id), "sort_by": spec.get("comment_sort", "popular")}
    cursor_key = CURSOR_PARAM[operation]
    pages, seen, stop = [], set(), None
    complete = False
    if not live and sdk_factory is None: return request(project, competitor, operation, params)
    try:
        for _ in range(spec.get("max_pages", 1)):
            selected = summary(project, competitor)
            if len(selected["comments"] if operation == "comments" else selected["posts"]) >= spec.get("max_comments" if operation == "comments" else "max_posts", 30 if operation == "comments" else 24):
                stop = "Approved item sample reached; API exhaustion unverified"; break
            response = request(project, competitor, operation, params, live, sdk_factory)
            pages.append(response["request_key"])
            cursor = next_cursor(response["payload"], operation)
            if not cursor: complete = True; break
            if operation in {"posts", "reels"} and page_older_than_period(response["payload"], operation, record["plan"]):
                complete = True; stop = "Period start reached; older pages are outside the approved period"; break
            selected = summary(project, competitor)
            if len(selected["comments"] if operation == "comments" else selected["posts"]) >= spec.get("max_comments" if operation == "comments" else "max_posts", 30 if operation == "comments" else 24):
                stop = "Approved item sample reached; API continuation remains"; break
            if operation == "comments" and spec.get("max_comments_per_post") and comments_for(selected, params["code_or_url"]) >= spec["max_comments_per_post"]:
                stop = "Approved per-post comment sample reached; API continuation remains"; break
            if cursor in seen: raise ValueError("Repeated cursor")
            seen.add(cursor); params = {**params, cursor_key: cursor}
        if not complete and not stop: stop = "Approved page ceiling reached or repeated cursor"
    except (ValueError, OSError) as exc: stop = str(exc)
    index = summary(project, competitor)
    index["pagination"][operation + (":" + str(media_id) if media_id else "")] = {"pages": pages, "complete": complete, "stop_reason": stop}
    write_json(summary_path(project, competitor, record["plan"]["id"]), index)
    return {"file": str(summary_path(project, competitor, record["plan"]["id"])), "pagination_complete": complete, "stop_reason": stop, "posts": len(index["posts"]), "comments": len(index["comments"])}


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument("--project", required=True); p.add_argument("--competitor", required=True); p.add_argument("--live", action="store_true")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("profile"); d = sub.add_parser("details"); d.add_argument("--url", required=True)
    for operation in ("posts", "reels", "comments"):
        d = sub.add_parser(operation)
        if operation == "comments": d.add_argument("--media-id", required=True)
    args = p.parse_args()
    try:
        record, c, _ = research.scope(args.project, args.competitor, "social", "tikhub")
        if args.command == "profile": result = request(args.project, args.competitor, "profile", {"username": c["identity"].get("instagram_username")}, args.live)
        elif args.command == "details": result = request(args.project, args.competitor, "details", {"post_url": args.url}, args.live)
        else: result = collect(args.project, args.competitor, args.command, getattr(args, "media_id", None), args.live)
        print(json.dumps({k:v for k,v in result.items() if k != "payload"}, ensure_ascii=False, indent=2)); return 0
    except Exception as exc:
        detail = str(exc) if isinstance(exc, ValueError) else "Check approved business/scope/budget and local receipts"
        print(json.dumps({"stopped": True, "error_type": type(exc).__name__, "detail": detail + ". No automatic retry."}, ensure_ascii=False)); return 1

if __name__ == "__main__": raise SystemExit(main())
