"""Controlled local end-to-end funnel; never contacts a real business or mailbox."""
import argparse
import datetime as dt
from email.message import EmailMessage
from email.utils import format_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import threading
from urllib.parse import parse_qs, urlparse
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import core
from fixture_support import approved, plan as research_plan
from browser import run
from mail import parse_message

class Funnel(BaseHTTPRequestHandler):
    received_email = None
    verification_token = "controlled-private-token"
    verified_with_cookie = False
    external_requests = 0
    def log_message(self, *_):
        pass
    def html(self, body, code=200, cookie=None):
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        if cookie: self.send_header("Set-Cookie", cookie)
        self.end_headers(); self.wfile.write(("<!doctype html><html><body>"+body+"</body></html>").encode())
    def do_GET(self):
        parsed=urlparse(self.path)
        if parsed.path == "/":
            self.html('<h1>Fixture free material</h1><form action="/signup" method="post"><input name="email" type="email" required><button type="submit">Get material</button></form>')
        elif parsed.path == "/waiting":
            self.html('<h1 id="waiting">Check your dedicated email</h1>')
        elif parsed.path.startswith("/verify/"):
            token=parsed.path.removeprefix("/verify/")
            if token == self.verification_token and "research_session=fixture-session" in self.headers.get("Cookie", ""):
                type(self).verified_with_cookie=True
                self.html('<h1 id="verified">Email verified</h1><a href="/material">Open material</a>')
            else:
                self.html('<h1 id="failed">Missing separate profile session or wrong token</h1>', 403)
        elif parsed.path == "/material" and self.verified_with_cookie:
            self.html('<h1 id="material">A real fixture checklist</h1><p>Item 1: reconcile receipts.</p>')
        elif parsed.path == "/delayed":
            self.html('<h1>Public fixture page</h1><div id="delayed"></div><script>setTimeout(()=>{document.querySelector("#delayed").innerHTML="<p id=delayed-success>Observed delayed public content</p>"},1800)</script>')
        else:
            self.html('<h1>Not found</h1>', 404)
    def do_POST(self):
        body=self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode()
        if self.path == "/signup":
            type(self).received_email=parse_qs(body).get("email", [None])[0]
            self.send_response(303); self.send_header("Location", "/waiting")
            self.send_header("Set-Cookie", "research_session=fixture-session; HttpOnly; SameSite=Lax")
            self.end_headers()
        else:
            self.html("Not found", 404)

def main():
    parser=argparse.ArgumentParser(); parser.add_argument("--output", required=True); args=parser.parse_args()
    project=Path(args.output).resolve(); project.mkdir(parents=True, exist_ok=True)
    server=ThreadingHTTPServer(("127.0.0.1", 0), Funnel)
    worker=threading.Thread(target=server.serve_forever, daemon=True); worker.start()
    base=f"http://127.0.0.1:{server.server_port}"
    config=core.read_json(core.HERE / "templates/config.example.json")
    config["setup_status"]="ready"
    config["business"]={"name":"Controlled fixture business", "audience":"Test readers", "offer":"Private local checklist", "goal":"Verify executable funnel"}
    config["identity"]["email"]="research@example.org"
    config["competitors"]=[{"id":"controlled-fixture","urls":[base+"/"]}]
    config["browser"]["headed"]=False
    config["grants"]=[{"id":"controlled-human-test", "approved_by":"Controlled test owner", "approved_at":core.now(),
                       "expires_at":(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=1)).isoformat(),
                       "authorization_ref":"Explicitly authorized local fixture only", "actions":["browse","form_fill","register","confirm_email"],
                       "targets":["127.0.0.1"], "flow_ids":["fixture-flow"]}]
    core.write_json(core.confined(project, "config.json"), config)
    approved(project, research_plan(config["competitors"][0]["id"], config["competitors"][0]["urls"]))
    core.start_flow(project, "fixture-flow", "controlled-fixture", base+"/")
    start=core.confined(project,"plans/signup.json")
    core.write_json(start,{"flow_id":"fixture-flow", "steps":[
        {"action":"navigate", "url":base+"/"},
        {"action":"fill", "selector":"input[name=email]", "identity_field":"email"},
        {"action":"click", "selector":"button[type=submit]", "intent":"register", "success_selector":"#waiting", "next_state":"awaiting_email"}
    ]})
    try:
        first=run(project,start)
        assert first["flow_state"] == "awaiting_email"
        assert Funnel.received_email == config["identity"]["email"]
        raw=EmailMessage(); raw["From"]="signup@example.org"; raw["To"]=Funnel.received_email
        raw["Date"]=format_datetime(dt.datetime.now(dt.timezone.utc)); raw["Subject"]="Fixture verification"
        raw.set_content("Confirm the controlled local registration: "+base+"/verify/"+Funnel.verification_token)
        parsed=parse_message(raw.as_bytes(), Funnel.received_email,["example.org"],["127.0.0.1"],dt.datetime.now(dt.timezone.utc)-dt.timedelta(minutes=1),allow_local_http=True)
        email_evidence=core.evidence(project, raw.as_bytes(),"email","", "Controlled MIME fixture, no IMAP mailbox contacted")
        core.write_json(core.confined(project,"mail/fixture.json"),{**parsed,"evidence_id":email_evidence["id"]})
        continuation=core.confined(project,"plans/verify.json")
        core.write_json(continuation,{"flow_id":"fixture-flow", "steps":[
            {"action":"confirm_email", "mail_file":"mail/fixture.json", "success_selector":"#verified", "next_state":"verified"},
            {"action":"snapshot", "success_selector":"#verified"},
            {"action":"click", "selector":"a", "intent":"navigate", "success_selector":"#material", "next_state":"completed"}
        ]})
        second=run(project,continuation)
        assert second["flow_state"] == "completed"
        assert second["registration_verified"] is True
        assert Funnel.verified_with_cookie
        assert not first["blocked_requests"] and not second["blocked_requests"]
        # Public completion after a delayed DOM update must save fresh proof and
        # must never invent a registration merely because the flow completed.
        config["grants"].append({**config["grants"][0], "id":"fixture-public-only", "actions":["browse"], "flow_ids":["public-flow"]})
        core.write_json(core.confined(project,"config.json"),config)
        approved(project, research_plan(config["competitors"][0]["id"], config["competitors"][0]["urls"]))
        core.start_flow(project,"public-flow","controlled-fixture",base+"/delayed")
        public_plan=core.confined(project,"plans/public.json")
        core.write_json(public_plan,{"flow_id":"public-flow","steps":[{"action":"navigate","url":base+"/delayed","success_selector":"#delayed-success","next_state":"completed"}]})
        public=run(project,public_plan)
        assert public["flow_completed"] is True and public["registration_verified"] is False
        for eid in public["steps"][0]["evidence_ids"]:
            record=core.verify_evidence(project,eid)
            if record["kind"] in {"text","html"}:
                assert "Observed delayed public content" in core.confined(project,record["path"]).read_text()
        records=core.read_json(core.confined(project,"evidence/index.json"))
        assert any(r["kind"]=="screenshot" for r in records.values())
        for record in records.values():
            core.verify_evidence(project,record["id"])
            assert "token=" not in (record.get("source_url") or "")
        logs=core.confined(project,"events.jsonl").read_text()
        assert Funnel.verification_token not in logs
        for path in core.store(project).rglob("*"):
            if not path.is_file():continue
            relative=path.relative_to(core.store(project))
            if relative.parts[0] in {"browser-profile","mail"} or path.suffix==".eml":continue
            assert Funnel.verification_token.encode() not in path.read_bytes(), "Confirmation token leaked outside designated private source"
        result={"passed":True,"browser_steps":len(first["steps"])+len(second["steps"]),"state":"completed","separate_profile_cookie_survived_restart":True,
                "dedicated_fixture_email_submitted":True,"mime_confirmation_parsed":True,"evidence_count":len(records),"screenshots":sum(r["kind"]=="screenshot" for r in records.values()),
                "public_flow_completed_without_registration_claim":True,"delayed_success_saved_in_evidence":True,"path_token_absent_outside_private_source":True,
                "real_registrations":0,"real_email_reads_or_sends":0,"real_telegram_actions":0,"fixture_only":True}
        core.write_json(project/"fixture-result.json",result)
        print(json.dumps(result,indent=2))
    finally:
        server.shutdown(); server.server_close(); worker.join(timeout=5)

if __name__=="__main__": main()
