import datetime as dt
from email.message import EmailMessage
from email.utils import format_datetime
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import core
from fixture_support import approved
from browser import action_permission, private_source
from mail import parse_message

def profile():
    config = core.read_json(core.HERE / "templates/config.example.json")
    config["setup_status"] = "ready"
    config["business"] = {"name": "Fixture shop", "audience": "Local buyers", "offer": "A truthful offer", "goal": "Improve verified enquiries"}
    config["competitors"] = [{"id": "fixture", "urls": ["https://example.org/"]}]
    config["grants"] = [{"id": "fixture-grant", "approved_by": "Fixture human owner", "approved_at": core.now(),
                         "expires_at": (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)).isoformat(),
                         "authorization_ref": "controlled-test-only", "actions": ["browse", "form_fill", "register", "confirm_email", "implement"],
                         "targets": ["example.org"], "flow_ids": []}]
    return config

def message(to="research@example.org", sender="signup@example.org", url="https://example.org/verify?token=private-fixture-token", date=None):
    mail = EmailMessage(); mail["From"] = sender; mail["To"] = to; mail["Subject"] = "Confirm your registration"
    mail["Date"] = format_datetime(date or dt.datetime.now(dt.timezone.utc))
    mail.set_content(f"Verification code: 123456\nConfirm: {url}\n")
    return mail.as_bytes()

class Workflow(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.project = Path(self.temp.name)
        self.config = profile()
        core.write_json(core.confined(self.project, "config.json"), self.config)
        approved(self.project)
    def tearDown(self):
        self.temp.cleanup()
    def ev(self, text="observed offer"):
        return core.evidence(self.project, text, "text", "https://example.org/offer?token=secret")

    def test_authorization_exact_domain_expiry_flow_and_origin(self):
        self.assertEqual(core.require_permission(self.config, "register", "https://example.org/"), "fixture-grant")
        for target in ("https://example.org.attacker.test/", "https://attacker.test/?next=example.org"):
            with self.assertRaises(ValueError): core.require_permission(self.config, "register", target)
        self.config["grants"][0]["flow_ids"] = ["approved-flow"]
        with self.assertRaises(ValueError): core.require_permission(self.config, "register", "https://example.org/", "other-flow")
        self.config["grants"][0]["expires_at"] = "2000-01-01T00:00:00Z"
        with self.assertRaises(ValueError): core.require_permission(self.config, "browse", "https://example.org/", "approved-flow")
        self.config["grants"][0]["expires_at"] = (dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=1)).isoformat()
        self.config["grants"][0]["authorization_ref"] = ""
        with self.assertRaises(ValueError): core.require_permission(self.config, "browse", "https://example.org/", "approved-flow")

    def test_draft_and_unavailable_actions_fail_closed(self):
        self.config["setup_status"] = "draft"
        with self.assertRaises(ValueError): core.require_permission(self.config, "browse", "https://example.org/")
        self.config["setup_status"] = "ready"
        for action in ("payment", "captcha_bypass", "deliver_telegram"):
            with self.assertRaises(ValueError): core.require_permission(self.config, action, "example.org")

    def test_config_cannot_read_unrelated_environment_secrets(self):
        for channel, field in (("email", "password_env"), ("telegram", "api_hash_env")):
            for variable in ("AWS_SECRET_ACCESS_KEY", "HOME", "RECON_bad", "RECON_EMAIL_PASSWORD;anything"):
                config = profile()
                config[channel][field] = variable
                self.assertTrue(core.validate(config))
                core.write_json(core.confined(self.project,"config.json"),config)
                with self.assertRaises(ValueError): core.load_config(self.project)

    def test_evidence_tamper_and_path_escape(self):
        record = self.ev()
        self.assertEqual(record["source_url"], "https://example.org/offer")
        core.verify_evidence(self.project, record["id"])
        core.confined(self.project, record["path"]).write_text("tampered")
        with self.assertRaises(ValueError): core.verify_evidence(self.project, record["id"])
        with self.assertRaises(ValueError): core.confined(self.project, "../../outside")

    def test_private_confirmation_mask_survives_following_snapshots_and_reload(self):
        url="https://example.org/private-confirm/fixture-secret-token?secret=also-private"
        masked=private_source(self.project,url,True)
        self.assertEqual(masked,"https://example.org/private-confirmation")
        self.assertEqual(private_source(self.project,url),masked)
        self.assertEqual(private_source(self.project,url.split("?")[0]),masked)
        self.assertEqual(private_source(self.project,"https://example.org/material"),"https://example.org/material")
        registry=core.confined(self.project,"accounts/private-browser-documents.json").read_text()
        self.assertNotIn("fixture-secret-token",registry)

    def test_distinct_observations_keep_provenance(self):
        a = self.ev("same" ); b = core.evidence(self.project, "same", "text", "https://example.org/another")
        self.assertNotEqual(a["id"], b["id"])
        self.assertEqual(core.verify_evidence(self.project, a["id"])["source_url"], "https://example.org/offer")

    def test_email_filter_and_verification_secret_stays_private(self):
        parsed = parse_message(message(), "research@example.org", ["example.org"], ["example.org"])
        self.assertEqual(parsed["codes"], ["123456"])
        self.assertEqual(len(parsed["verification_urls"]), 1)
        self.assertIn("private-fixture-token", parsed["verification_urls"][0])
        record = self.ev()
        self.assertNotIn("token", record["source_url"])
        rejected = parse_message(message(url="https://example.org.attacker.test/verify?token=x"), "research@example.org", ["example.org"], ["example.org"])
        self.assertFalse(rejected["verification_urls"])
        with self.assertRaises(ValueError): parse_message(message(to="personal@example.org"), "research@example.org", ["example.org"], ["example.org"])
        with self.assertRaises(ValueError): parse_message(message(sender="sender@attacker.test"), "research@example.org", ["example.org"], ["example.org"])
        with self.assertRaises(ValueError): parse_message(message(date=dt.datetime.now(dt.timezone.utc)-dt.timedelta(days=2)), "research@example.org", ["example.org"], ["example.org"], dt.datetime.now(dt.timezone.utc)-dt.timedelta(hours=1))

    def test_email_html_href_and_embedded_credentials(self):
        mail = EmailMessage(); mail["From"]="signup@example.org"; mail["To"]="research@example.org"
        mail.set_content("A normal confirmation")
        mail.add_alternative('<a href="https://example.org/verify?secret=1">Verify</a><a href="https://user:pass@example.org/verify">Bad</a>', subtype="html")
        parsed = parse_message(mail.as_bytes(), "research@example.org", ["example.org"], ["example.org"])
        self.assertEqual(parsed["verification_urls"], ["https://example.org/verify?secret=1"])

    def test_flow_cannot_skip_evidence_or_falsely_finish(self):
        core.start_flow(self.project, "flow-1", "fixture", "https://example.org/")
        record = self.ev()
        with self.assertRaises(ValueError): core.transition(self.project, "flow-1", "completed", record["id"])
        with self.assertRaises(ValueError): core.transition(self.project, "flow-1", "browsing")
        for state in ("browsing", "awaiting_email", "verified", "completed"):
            core.transition(self.project, "flow-1", state, record["id"])
        with self.assertRaises(ValueError): core.transition(self.project, "flow-1", "browsing", record["id"])

    def test_diff_requires_value_change_and_preserves_history(self):
        a = self.ev(); b = self.ev("second observation")
        def observation(value, ev): return [{"key":"offer.price", "value": value, "unit":"RUB", "kind":"observed", "evidence_ids":[ev]}]
        baseline = core.snapshot(self.project, "fixture", observation(100, a["id"]))
        same = core.snapshot(self.project, "fixture", observation(100, b["id"]))
        changed = core.snapshot(self.project, "fixture", observation(120, b["id"]))
        self.assertTrue(baseline["baseline"]); self.assertFalse(same["changed"])
        self.assertEqual(changed["changed"][0]["before"]["value"], 100)
        self.assertEqual(len(list(core.confined(self.project, "competitors/fixture").glob("20*.json"))), 3)

    def test_report_rejects_missing_proof_and_never_claims_live_result(self):
        record = self.ev()
        idea = {"title":"Show actual conditions", "hypothesis":"May improve qualified enquiries", "why_for_business":"Buyers ask this", "business_context":"Fixture owner interview", "evidence_ids":[record["id"]], "implementation":"Add verified terms and check enquiries", "metric":"Qualified enquiries", "baseline":0, "target":5, "test_window":"14 days", "cost":0, "risk":"Small sample"}
        single = core.build_report(self.project, [idea], "1 controlled fixture", "No live competitor analysis")
        self.assertEqual(single.name, "REPORT.md")
        broken = {**idea, "title":"Missing proof", "evidence_ids":["missing"]}
        another = {**idea, "title":"Show verified FAQ"}
        with self.assertRaises(ValueError): core.build_report(self.project, [idea, another, broken], "fixture", "offline")
        path = core.build_report(self.project, [idea, another, {**idea, "title":"Explain follow-up route"}], "1 controlled fixture", "No live competitor analysis")
        text = path.read_text()
        self.assertIn("ожидает отдельного разрешения", text)
        self.assertNotIn("token=", text)
        core.verify_report(self.project, path)
        path.write_text(text + "\nUnreviewed edit")
        with self.assertRaises(ValueError): core.verify_report(self.project, path)

    def test_implementation_cannot_skip_test_or_actual_measurement(self):
        record = self.ev()
        with self.assertRaises(ValueError): core.record_experiment(self.project, "idea-1", "measured", "https://example.org/", [record["id"]])
        for stage in ("approved", "implemented", "tested"):
            core.record_experiment(self.project, "idea-1", stage, "https://example.org/", [record["id"]])
        with self.assertRaises(ValueError): core.record_experiment(self.project, "idea-1", "measured", "https://example.org/", [record["id"]], {"target":50})
        result = core.record_experiment(self.project, "idea-1", "measured", "https://example.org/", [record["id"]], {"name":"Enquiries", "baseline":0, "actual":2, "unit":"count", "window":"Fixture only", "source":record["id"]})
        self.assertEqual(result["history"][-1]["metric"]["actual"], 2)

    def test_browser_actions_require_explicit_intent(self):
        with self.assertRaises(ValueError): action_permission({"action":"click", "selector":"button"})
        with self.assertRaises(ValueError): action_permission({"action":"evaluate", "javascript":"anything"})
        self.assertEqual(action_permission({"action":"click", "intent":"register"}), "register")

if __name__ == "__main__": unittest.main()
