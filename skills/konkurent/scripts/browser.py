"""Execute a declared funnel plan in a dedicated project Chromium profile."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import urljoin, urlparse
from core import append_event, confined, evidence, load_config, now, read_json, require_permission, safe_url, slug, transition, write_json

def action_permission(step):
    action = step.get("action")
    if action in {"navigate", "snapshot", "wait"}:
        return "browse"
    if action in {"fill", "select", "check"}:
        return "form_fill"
    if action == "click":
        if step.get("intent") not in {"navigate", "register", "confirm_email"}:
            raise ValueError("Every click needs intent: navigate, register or confirm_email")
        return {"navigate": "browse", "register": "register", "confirm_email": "confirm_email"}[step["intent"]]
    if action == "confirm_email":
        return "confirm_email"
    if action == "human":
        intent = step.get("intent", "navigate")
        if intent not in {"navigate", "register", "confirm_email"}:
            raise ValueError("Human step still needs a declared authorized action")
        return {"navigate": "browse", "register": "register", "confirm_email": "confirm_email"}[intent]
    raise ValueError("Unsupported browser action; no arbitrary JavaScript or payment action")

def private_source(project, url, mark=False):
    source = safe_url(url)
    registry_path = confined(project, "accounts/private-browser-documents.json")
    registry = read_json(registry_path) if registry_path.is_file() else {"document_hashes": []}
    digest = hashlib.sha256(source.encode()).hexdigest()
    if mark and digest not in registry["document_hashes"]:
        registry["document_hashes"].append(digest)
        write_json(registry_path, registry)
    if digest in registry["document_hashes"]:
        parsed = urlparse(source)
        return parsed.scheme + "://" + parsed.netloc + "/private-confirmation"
    return source

def capture(project, page, note, private_confirmation=False):
    source = private_source(project, page.url, private_confirmation)
    text = page.locator("body").inner_text(timeout=15000)
    # Remove entered values from the saved HTML; the actual browser is not altered.
    html = page.evaluate("""() => { const c=document.documentElement.cloneNode(true); c.querySelectorAll('input,textarea,select').forEach(n=>{n.removeAttribute('value');n.removeAttribute('checked');if(n.tagName==='TEXTAREA') n.textContent='';}); c.querySelectorAll('script').forEach(n=>n.remove()); return '<!doctype html>'+c.outerHTML; }""")
    records = [evidence(project, text, "text", source, note), evidence(project, html, "html", source, note)]
    try:
        records.append(evidence(project, page.screenshot(full_page=True, timeout=15000), "screenshot", source, note + "; private screenshot may contain recipient profile data"))
    except Exception:
        append_event(project, {"type": "screenshot_unavailable", "source_url": source})
    return records

def run(project, plan_path, interactive_human=False):
    config = load_config(project)
    if config["browser"].get("engine") != "playwright":
        raise ValueError("This adapter uses Playwright. For native Hermes read references/browser.md")
    plan = read_json(plan_path)
    flow_id = slug(plan["flow_id"])
    flow_path = confined(project, "flows/" + flow_id + ".json")
    flow = read_json(flow_path)
    from research import action_scope, reserve
    competitor, module, source = action_scope(project, "browse", flow["entry_url"], flow_id)
    if not 1 <= len(plan.get("steps", [])) <= 20:
        raise ValueError("One browser run supports 1–20 declared steps")
    if flow["state"] == "completed":
        raise ValueError("Completed flow cannot be silently replayed")
    if interactive_human and (not sys.stdin.isatty() or not config["browser"].get("headed", True)):
        raise ValueError("Human continuation requires the recipient's interactive terminal and a visible dedicated browser")
    for step in plan.get("steps", []):
        action_permission(step)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise ValueError("Install requirements in an isolated venv, then python -m playwright install chromium") from exc
    request_key, _, fresh = reserve(project, competitor, module, source, {"flow": flow_id, "steps_digest": hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()})
    if not fresh:
        raise ValueError("Browser plan already attempted; inspect history before planning continuation")
    profile = confined(project, "browser-profile")
    profile.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock = confined(project, "browser.lock")
    lock_fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.write(lock_fd, str(os.getpid()).encode()); os.close(lock_fd)
    results = []
    try:
        with sync_playwright() as driver:
            context = driver.chromium.launch_persistent_context(str(profile), headless=not config["browser"].get("headed", True), accept_downloads=False, service_workers="block")
            storage_path = confined(project, "accounts/browser-storage.json")
            if storage_path.is_file():
                # Chromium drops session cookies on a normal exit; restore only
                # this dedicated project's own recorded browser state.
                context.add_cookies(read_json(storage_path).get("cookies", []))
            page = context.pages[0] if context.pages else context.new_page()
            active_action = ["browse"]
            denied_requests = []
            pending_navigation = []
            from research import scope
            _, approved_competitor, approved_module = scope(project, competitor, module, source)
            allowed_hosts = {urlparse(url).hostname for url in approved_competitor["identity"]["urls"]}
            allowed_hosts.update(approved_competitor.get("targets", []))
            allowed_hosts.update(approved_module.get("resource_hosts", []))
            # Same dedicated context for browser restarts; no copying or CDP attachment to personal profiles.
            def validate_destination(url, method, navigation):
                    parsed = urlparse(url)
                    if parsed.scheme not in {"https", "http"} or parsed.hostname not in allowed_hosts:
                        raise ValueError("Unlisted destination")
                    if parsed.username or parsed.password:
                        raise ValueError("Embedded credentials are unsupported")
                    if parsed.scheme == "http" and parsed.hostname not in {"127.0.0.1", "localhost"}:
                        raise ValueError("HTTPS required")
                    if navigation:
                        require_permission(config, active_action[0], url, flow_id)
                    if method not in {"GET", "HEAD", "OPTIONS"}:
                        if active_action[0] not in {"register", "confirm_email"}:
                            raise ValueError("Page attempted an unapproved network mutation")
                        require_permission(config, active_action[0], url, flow_id)
            def gate(route):
                request = route.request
                url, method = request.url, request.method
                navigation = request.is_navigation_request()
                try:
                    # Chromium/Playwright routing does not call the route handler
                    # again for every HTTP redirect. Never continue an intercepted
                    # request: fetch exactly one hop, inspect Location, and only
                    # then authorize the next request. API fetch shares this
                    # dedicated context's cookie jar, not any personal profile.
                    for _ in range(20):
                        validate_destination(url, method, navigation)
                        headers = request.all_headers()
                        if (urlparse(url).scheme, urlparse(url).netloc) != (urlparse(request.url).scheme, urlparse(request.url).netloc):
                            headers = {k: v for k, v in headers.items()
                                       if k.lower() not in {"cookie", "authorization", "proxy-authorization", "host", "referer"}}
                        if method != request.method:
                            headers = {k: v for k, v in headers.items()
                                       if k.lower() not in {"content-length", "content-type"}}
                        response = route.fetch(url=url, method=method, headers=headers,
                                               post_data="" if method != request.method else request.post_data_buffer,
                                               max_redirects=0, timeout=30000)
                        location = response.headers.get("location")
                        if response.status not in {301, 302, 303, 307, 308} or not location:
                            route.fulfill(response=response)
                            return
                        next_url = urljoin(url, location)
                        next_method = ("GET" if response.status == 303 and method != "HEAD"
                                       or response.status in {301, 302} and method == "POST" else method)
                        # Check even a blocked POST-preserving redirect before
                        # following it; never replay identity/password data.
                        url, method = next_url, next_method
                        validate_destination(url, method, navigation)
                        if next_method not in {"GET", "HEAD", "OPTIONS"}:
                            raise ValueError("Redirect preserving a mutation needs a direct verified step")
                        if navigation:
                            pending_navigation.append(next_url)
                            # Finish this intercepted navigation without letting
                            # Chromium follow the HTTP redirect behind our gate.
                            # The outer loop immediately navigates to the checked
                            # destination. An abort here creates a racing internal
                            # chrome-error navigation and can lose a valid funnel.
                            checkpoint_headers = {k: v for k, v in response.headers.items()
                                                  if k.lower() not in {"location", "content-length", "content-encoding", "content-type"}}
                            checkpoint_headers["content-type"] = "text/html; charset=utf-8"
                            route.fulfill(response=response, status=200, headers=checkpoint_headers,
                                          body="<!doctype html><html><body>Authorized redirect checkpoint</body></html>")
                            return
                        # A resource response can be fulfilled in its initial
                        # slot. A document must use a fresh browser navigation so
                        # its actual URL, origin, relative links and evidence agree.
                    raise ValueError("Too many authorized redirect hops")
                except ValueError as exc:
                    denied_requests.append({"host": urlparse(url).hostname, "method": method,
                                            "reason": str(exc)})
                    route.abort()
            context.route("**/*", gate)
            def navigate(url):
                for _ in range(20):
                    try:
                        page.goto(url, wait_until="domcontentloaded", timeout=30000)
                    except Exception:
                        if not pending_navigation:
                            raise
                    if pending_navigation:
                        url = pending_navigation.pop(0)
                        continue
                    return
                raise ValueError("Too many authorized navigation redirects")
            def block_websocket(socket_route):
                record = {"host": urlparse(socket_route.url).hostname, "transport": "websocket", "reason": "Unsupported protocol: no separately verified funnel adapter"}
                denied_requests.append(record)
                append_event(project, {"type": "websocket_blocked", "flow_id": flow_id, **record})
                # A routed socket never connects to its server unless explicitly
                # calling connect_to_server. Do not synchronously close inside
                # this callback: Playwright 1.63 deadlocks before mock handshake.
                # The main loop records evidence, stops the flow and closes the
                # entire dedicated context instead, without a server connection.
            context.route_web_socket("**/*", block_websocket)
            try:
                for number, step in enumerate(plan["steps"], 1):
                    permission = action_permission(step)
                    target = step.get("url") or (page.url if page.url != "about:blank" else flow["entry_url"])
                    grant = require_permission(config, permission, target, flow_id)
                    active_action[0] = permission
                    action = step["action"]
                    if action == "navigate":
                        navigate(step["url"])
                    elif action == "confirm_email":
                        private = read_json(confined(project, step["mail_file"]))
                        url = private["verification_urls"][int(step.get("link_index", 0))]
                        require_permission(config, "confirm_email", url, flow_id)
                        verify_host = urlparse(url).hostname
                        if verify_host not in allowed_hosts:
                            raise ValueError("Add the exact verification host to the authorized project resources first")
                        private_source(project, url, True)
                        navigate(url)
                    elif action == "fill":
                        if "identity_field" in step:
                            value = config["identity"].get(step["identity_field"], "")
                        elif "value_env" in step:
                            if not step["value_env"].startswith("RECON_FORM_"):
                                raise ValueError("Form secrets need separate RECON_FORM_* variables")
                            value = os.getenv(step["value_env"], "")
                        else:
                            value = step.get("value", "")
                        if not value:
                            raise ValueError("Required recipient field is missing; ask the recipient")
                        field = page.locator(step["selector"])
                        if field.get_attribute("type") == "password" and "value_env" not in step:
                            raise ValueError("Passwords must not be stored in a plan/config")
                        field.fill(value, timeout=15000)
                    elif action == "select":
                        page.locator(step["selector"]).select_option(step["value"], timeout=15000)
                    elif action == "check":
                        if not step.get("conditions_reviewed") or not step.get("authorization_ref"):
                            raise ValueError("Before agreeing to terms, record their actual wording and the recipient authorization")
                        page.locator(step["selector"]).set_checked(bool(step.get("checked", True)), timeout=15000)
                    elif action == "click":
                        try:
                            page.locator(step["selector"]).click(timeout=15000)
                        except Exception:
                            if not pending_navigation:
                                raise
                        if pending_navigation:
                            navigate(pending_navigation.pop(0))
                        page.wait_for_load_state("domcontentloaded", timeout=30000)
                    elif action == "wait":
                        if not step.get("selector"):
                            raise ValueError("Wait for a real page condition, not an invented duration")
                        page.locator(step["selector"]).wait_for(state="visible", timeout=min(int(step.get("timeout_ms", 15000)), 30000))
                    socket_blocked = any(r.get("transport") == "websocket" for r in denied_requests)
                    if step.get("success_selector") and action != "human" and not denied_requests:
                        page.locator(step["success_selector"]).wait_for(state="visible", timeout=15000)
                    records = capture(project, page, f"Flow {flow_id}, step {number}: {action}", permission == "confirm_email")
                    result = {"step": number, "action": action, "url": records[0]["source_url"], "grant_id": grant,
                              "evidence_ids": [r["id"] for r in records], "observed_at": now()}
                    if step.get("success_selector") and action != "human" and not denied_requests:
                        result["success_condition_observed"] = True
                    results.append(result)
                    append_event(project, {"type": "browser_step", "flow_id": flow_id, **result})
                    if denied_requests:
                        result["network_blocked"] = True
                        reason = ("WebSocket-dependent funnel unsupported; no socket server connected"
                                  if any(r.get("transport") == "websocket" for r in denied_requests)
                                  else "Network gate rejected a destination or unsupported redirect")
                        transition(project, flow_id, "blocked", records[0]["id"], reason)
                        break
                    if action == "human":
                        if read_json(flow_path)["state"] == "planned":
                            transition(project, flow_id, "browsing", records[0]["id"])
                        transition(project, flow_id, "awaiting_human", records[0]["id"], step.get("reason", "Human account authorization/verification needed"))
                        if not interactive_human:
                            break
                        input("Complete this authorized step in the separate visible browser, then press Enter. No codes/passwords in this prompt: ")
                        if step.get("success_selector"):
                            page.locator(step["success_selector"]).wait_for(state="visible", timeout=15000)
                        records = capture(project, page, f"Flow {flow_id}: human continuation observed", permission == "confirm_email")
                        transition(project, flow_id, "browsing", records[0]["id"])
                        result["human_continuation_evidence_ids"] = [r["id"] for r in records]
                    if read_json(flow_path)["state"] == "planned":
                        transition(project, flow_id, "browsing", records[0]["id"])
                    if step.get("next_state"):
                        if step["next_state"] in {"verified", "completed"} and not step.get("success_selector"):
                            raise ValueError("Verified/completed requires an observed page success condition")
                        transition(project, flow_id, step["next_state"], records[0]["id"], step.get("reason", ""))
                        if step["next_state"] == "verified" and permission in {"register", "confirm_email"}:
                            observed_flow = read_json(flow_path)
                            observed_flow["registration_verified"] = True
                            observed_flow["registration_verification_evidence_ids"] = [r["id"] for r in records]
                            write_json(flow_path, observed_flow)
                    if step.get("next_state") in {"awaiting_email", "awaiting_human", "blocked", "completed"}:
                        break
                if denied_requests:
                    append_event(project, {"type": "network_destinations_blocked", "flow_id": flow_id, "requests": denied_requests})
                return {"steps": results, "flow_state": read_json(flow_path)["state"], "blocked_requests": denied_requests,
                        "flow_completed": read_json(flow_path)["state"] == "completed",
                        "registration_verified": bool(read_json(flow_path).get("registration_verified", False))}
            except Exception:
                if not denied_requests:
                    raise
                # A prevented request is a real stop, including when goto/click
                # throws before a page can be captured. Persist proof without
                # credential-bearing paths/query strings or a false success.
                proof = evidence(project, json.dumps(denied_requests), "text", None,
                                 "Browser network destination blocked before forwarding")
                if read_json(flow_path)["state"] not in {"blocked", "completed"}:
                    transition(project, flow_id, "blocked", proof["id"],
                               "Network gate rejected a destination or unsupported redirect")
                append_event(project, {"type": "network_destinations_blocked", "flow_id": flow_id,
                                       "requests": denied_requests})
                return {"steps": results, "flow_state": read_json(flow_path)["state"],
                        "blocked_requests": denied_requests, "flow_completed": False,
                        "registration_verified": bool(read_json(flow_path).get("registration_verified", False))}
            finally:
                try:
                    write_json(storage_path, context.storage_state())
                finally:
                    context.close()
    finally:
        from research import finish
        finish(project, request_key, "error" if sys.exc_info()[0] else ("blocked" if read_json(flow_path)["state"] == "blocked" else "ok"), 0)
        lock.unlink(missing_ok=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True); parser.add_argument("--plan", required=True)
    parser.add_argument("--interactive-human", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.project, args.plan, args.interactive_human), ensure_ascii=False, indent=2)); return 0
    except Exception as exc:
        print(json.dumps({"completed": False, "error_type": type(exc).__name__, "detail": "Funnel stopped. Inspect local evidence and authorization; no secrets are printed."})); return 1

if __name__ == "__main__":
    raise SystemExit(main())
