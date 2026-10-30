"""V2 behavioural tests: execution boundaries, durable costs, realistic API contracts."""
import copy
import datetime as dt
import hashlib
import json
import multiprocessing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ads
import core
import research
import report
from fixture_support import plan, approved, ad, ads_page

def concurrent_reserve(path, cursor, queue):
    try:
        research.reserve(path, "fixture", "ads", "scrapecreators", {"parallel": cursor}, 1)
        queue.put("ok")
    except ValueError:
        queue.put("blocked")

class Research(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.project = Path(self.temp.name)
        self.p = plan(); self.record = approved(self.project, self.p)
        self.params = {"pageId": "10001", "country": "UZ", "status": "ACTIVE", "media_type": "ALL", "trim": "false"}
    def tearDown(self): self.temp.cleanup()
    def transport(self, operation, params): return 200, ads_page([ad()])
    def request(self, params=None, transport=None): return ads.request(self.project, "fixture", "company_ads", params or self.params, transport=transport or self.transport)
    def revise(self): self.record = approved(self.project, self.p)
    def analysis(self):
        ev = core.evidence(self.project, "Synthetic offer: composition before order", "text", "https://example.org/gifts")
        return {"coverage": [{"competitor": "fixture", "module": "ads", "status": "observed", "detail": "Фиктивная выборка из одного объявления", "evidence_ids": [ev["id"]]}, {"competitor": "fixture", "module": "funnel", "status": "not_checked", "detail": "Действия воронки не проводились"}], "findings": [{"competitor": "fixture", "observation": "В учебном примере состав набора указан до заказа", "interpretation": "Это может помочь сравнить подарки", "business_meaning": "У нашей лавки покупатели спрашивают состав; его стоит объяснять заранее", "evidence_ids": [ev["id"]]}], "hypotheses": [], "limitations": ["Учебная выборка; оригинальная Meta не проверялась"]}

    def test_no_approval_no_network_even_with_live_flag(self):
        research.propose(self.project, self.p)
        with patch.object(ads, "live_transport") as transport:
            with self.assertRaises((ValueError, OSError)): ads.request(self.project, "fixture", "company_ads", self.params, live=True)
            transport.assert_not_called()
        self.assertEqual(research.total(research.ledger(self.project)), 0)

    def test_stale_or_changed_plan_requires_new_human_decision(self):
        old = self.record
        self.p["budget"]["max_credits"] = 10
        newer = research.propose(self.project, self.p)
        with self.assertRaises(ValueError): research.approve(self.project, old["version"], old["digest"], "Owner", "human-decision")
        with self.assertRaises(OSError): research.current(self.project)
        research.approve(self.project, newer["version"], newer["digest"], "Owner", "human-decision")
        path = core.confined(self.project, "research/current.json"); value = core.read_json(path)
        value["plan"]["geo"] = ["ALL"]; core.write_json(path, value)
        with self.assertRaises(ValueError): research.current(self.project)

    def test_missing_authorization_and_invalid_budgets_rejected(self):
        with self.assertRaises(ValueError): research.approve(self.project, 1, self.record["digest"], "", "")
        for value in (-1, float("nan"), float("inf"), True, "unlimited"):
            bad = copy.deepcopy(self.p); bad["budget"]["max_credits"] = value
            with self.assertRaises(ValueError): research.propose(self.project, bad)

    def test_dry_run_never_reserves_or_calls_network(self):
        with patch.object(ads, "live_transport") as transport:
            result = ads.request(self.project, "fixture", "company_ads", self.params)
            self.assertTrue(result["dry_run"]); transport.assert_not_called()
        self.assertFalse(research.ledger(self.project)["requests"])

    def test_live_and_fixture_data_cannot_mix(self):
        with patch.object(ads, "live_transport") as transport:
            with self.assertRaises(ValueError): ads.request(self.project, "fixture", "company_ads", self.params, live=True)
            transport.assert_not_called()
        self.p["fixture_only"] = False; self.revise()
        with self.assertRaises(ValueError): self.request()

    def test_module_competitor_source_geo_page_and_transcription_boundaries(self):
        for competitor, module, source in (("other", "ads", "scrapecreators"), ("fixture", "social", "browser"), ("fixture", "ads", "tikhub")):
            with self.assertRaises(ValueError): research.scope(self.project, competitor, module, source)
        for change in ({"country": "ALL"}, {"pageId": "99999"}, {"status": "INACTIVE"}, {"get_transcript": "true"}, {"start_date": "2020-01-01"}, {"cursor": "foreign"}):
            with self.subTest(change=change), self.assertRaises(ValueError): self.request({**self.params, **change})
        with self.assertRaises(ValueError): ads.validate_request(self.project, "fixture", "details", {"id":"20001", "trim":"false", "get_transcript":"true", "allow_long_transcription":"true"})

    def test_docs_must_be_current_before_network(self):
        self.p["sources"]["scrapecreators"]["docs_checked_at"] = "2020-01-01"; self.revise()
        with patch.object(ads, "live_transport") as transport:
            with self.assertRaises(ValueError): self.request()
            transport.assert_not_called()

    def test_raw_bytes_receipt_and_cache_survive_restart_without_repeat_charge(self):
        raw = ads_page([ad()])
        first = self.request(transport=lambda *_: (200, raw))
        self.assertEqual(core.confined(self.project, first["receipt"]["raw_path"]).read_bytes(), raw)
        again = self.request(transport=lambda *_: self.fail("Repeated transport"))
        self.assertTrue(again["reused"]); self.assertEqual(research.total(research.ledger(self.project)), 1)
        self.revise(); self.assertTrue(self.request()["reused"])
        self.assertEqual(research.total(research.ledger(self.project)), 1)

    def test_raw_tampering_prevents_cache_reuse(self):
        result = self.request(); core.confined(self.project, result["receipt"]["raw_path"]).write_text("{}")
        with self.assertRaises(ValueError): self.request()

    def test_crash_reservation_is_not_retried_or_reset_by_reapproval(self):
        research.reserve(self.project, "fixture", "ads", "scrapecreators", {"operation":"company_ads", "params":self.params}, 1)
        self.revise()
        with self.assertRaises(ValueError): self.request()
        self.assertEqual(research.total(research.ledger(self.project)), 1)

    def test_error_does_not_leak_key_or_retry(self):
        def bad(*_): raise RuntimeError("x-api-key: secret-fixture-marker")
        with self.assertRaises(ValueError) as ctx: self.request(transport=bad)
        self.assertNotIn("secret-fixture-marker", str(ctx.exception))
        with self.assertRaises(ValueError): self.request()
        self.assertNotIn("secret-fixture-marker", core.confined(self.project, "research/ledger.json").read_text())
        self.assertEqual(research.total(research.ledger(self.project)), 1)

    def test_http_200_is_not_proof_and_unknown_charges_stay_reserved(self):
        for raw in (b'{"success":false}', b'{"success":true,"unexpected":[]}', b'not json'):
            # New operation identity, same approved query list extended explicitly.
            query = str(len(research.ledger(self.project)["requests"]))
            self.p["competitors"][0]["identity"]["queries"].append(query); self.revise()
            with self.assertRaises(ValueError): ads.request(self.project, "fixture", "companies", {"query":query}, transport=lambda *_: (200,raw))
        self.assertEqual(research.total(research.ledger(self.project)), 3)

    def test_credit_receipt_zero_and_overrun_freeze(self):
        self.request(transport=lambda *_: (200, ads_page([ad()], charge=0)))
        self.assertEqual(research.total(research.ledger(self.project)), 0)
        self.p["competitors"][0]["identity"]["queries"].append("new"); self.revise()
        with self.assertRaises(ValueError): ads.request(self.project,"fixture","companies",{"query":"new"},transport=lambda *_:(200,b'{"success":true,"searchResults":[],"credits_charged":4}'))
        with self.assertRaises(ValueError): research.reserve(self.project,"fixture","ads","scrapecreators",{"new":True},1)
        self.assertEqual(research.total(research.ledger(self.project)),4)

    def test_project_budget_and_module_volume_do_not_reset(self):
        self.p["budget"]={"expected_credits":1,"max_credits":1};self.revise()
        self.request();self.revise()
        with self.assertRaises(ValueError): research.reserve(self.project,"fixture","ads","scrapecreators",{"new":True},1)
        self.p["budget"]={"expected_credits":0,"max_credits":0}
        with self.assertRaises(ValueError): self.revise()

    def test_concurrent_reservations_cannot_overspend(self):
        self.p["budget"]={"expected_credits":1,"max_credits":1};self.revise()
        ctx=multiprocessing.get_context("fork");q=ctx.Queue()
        workers=[ctx.Process(target=concurrent_reserve,args=(str(self.project),i,q)) for i in range(2)]
        for w in workers:w.start()
        for w in workers:w.join(5);self.assertEqual(w.exitcode,0)
        self.assertCountEqual([q.get(timeout=2),q.get(timeout=2)],["ok","blocked"])
        self.assertEqual(research.total(research.ledger(self.project)),1)

    def test_complete_pagination_duplicates_and_dpa_are_distinct(self):
        carousel=ad("20002",format="DPA");carousel["snapshot"]["cards"]=[{"title":"Товар A"},{"title":"Товар B"}]
        def transport(_,p): return (200,ads_page([ad()],"next")) if not p.get("cursor") else (200,ads_page([ad(),carousel]))
        out=ads.collect(self.project,"fixture","UZ",transport=transport);summary=core.read_json(out["file"])
        self.assertTrue(summary["pagination_complete"]);self.assertEqual(summary["unique_ads"],2)
        self.assertEqual(summary["duplicate_occurrences"],1);self.assertEqual(summary["ads"]["20002"][0]["card_count"],2)
        self.assertTrue(ads.collect(self.project,"fixture","UZ",transport=lambda *_:self.fail("Replay"))["pagination_complete"])
        self.assertEqual(research.total(research.ledger(self.project)),2)

    def test_stop_with_partial_on_budget_and_resume_only_with_new_budget(self):
        self.p["budget"]={"expected_credits":1,"max_credits":1};self.revise()
        def transport(_,p): return 200,ads_page([ad("20002" if p.get("cursor") else "20001")],None if p.get("cursor") else "next")
        out=ads.collect(self.project,"fixture","UZ",transport=transport)
        self.assertFalse(out["pagination_complete"]);self.assertEqual(out["unique_ads"],1)
        self.p["budget"]["max_credits"]=2;self.revise()
        result=ads.collect(self.project,"fixture","UZ",transport=transport)
        self.assertTrue(result["pagination_complete"]);self.assertEqual(result["unique_ads"],2)
        self.assertEqual(research.total(research.ledger(self.project)),2)

    def test_repeated_cursor_and_wrong_advertiser_stop(self):
        result=ads.collect(self.project,"fixture","UZ",transport=lambda *_:(200,ads_page([ad()],"same")))
        self.assertFalse(result["pagination_complete"]);self.assertEqual(result["unique_ads"],1)
        self.p["id"]="other-study";self.revise()
        result=ads.collect(self.project,"fixture","UZ",transport=lambda *_:(200,ads_page([ad(page_id="999")])))
        self.assertEqual(result["unique_ads"],0);self.assertFalse(result["pagination_complete"])

    def test_identity_uses_exact_handle_not_similar_name(self):
        self.p["competitors"][0]["identity"].pop("page_id");self.p["competitors"][0]["identity"]["confidence"]="unverified";self.revise()
        raw=json.dumps({"success":True,"credits_charged":1,"searchResults":[{"name":"Учебный конкурент регион","page_id":"9","ig_username":"fixture_region"},{"name":"Другое отображаемое имя","page_id":"10001","ig_username":"fixture_shop"}]}).encode()
        result=ads.request(self.project,"fixture","companies",{"query":"Учебный конкурент"},transport=lambda *_:(200,raw))
        with self.assertRaises(ValueError): ads.bind_identity(self.project,"fixture",result["key"],"9")
        ads.bind_identity(self.project,"fixture",result["key"],"10001")
        self.assertEqual(self.request()["payload"]["results"][0]["page_id"],"10001")

    def test_ambiguous_identity_never_auto_selects(self):
        raw=json.dumps({"success":True,"searchResults":[{"page_id":"1","ig_username":"fixture_shop"},{"page_id":"2","ig_username":"fixture_shop"}]}).encode()
        result=ads.request(self.project,"fixture","companies",{"query":"Учебный конкурент"},transport=lambda *_:(200,raw))
        with self.assertRaises(ValueError): ads.bind_identity(self.project,"fixture",result["key"],"1")

    def test_details_only_for_observed_id_without_transcription(self):
        p={"id":"20001","trim":"false","get_transcript":"false","allow_long_transcription":"false"}
        with self.assertRaises(ValueError): ads.validate_request(self.project,"fixture","details",p)
        self.request();ads.validate_request(self.project,"fixture","details",p)
        with self.assertRaises(ValueError): ads.validate_request(self.project,"fixture","details",{**p,"id":"99999"})

    def test_missing_text_and_ambiguous_dates_are_preserved(self):
        result=self.request(transport=lambda *_:(200,ads_page([ad(body="")])))
        n=ads.normalize(result["payload"]["results"][0],result["receipt"],"UZ","ACTIVE")
        self.assertIn("body",n["missing_fields"]);self.assertTrue(n["is_active"])
        self.assertEqual(n["end_date_raw"],1700000001);self.assertNotIn("profitable",n)

    def test_project_copy_and_evidence_isolation(self):
        import shutil
        with tempfile.TemporaryDirectory() as other:
            shutil.copytree(core.store(self.project),Path(other)/".recon")
            with self.assertRaises(ValueError): research.current(other)
            with self.assertRaises((ValueError,OSError)): core.verify_evidence(other,"missing")

    def test_report_accepts_zero_or_two_hypotheses_and_preserves_history(self):
        analysis=self.analysis();path=report.build(self.project,analysis)
        self.assertEqual(path.name,"REPORT.md");core.verify_report(self.project,path)
        self.assertIn("не проверено",path.read_text());self.assertIn("Интерпретация:",path.read_text())
        for i in (1,2):analysis["hypotheses"].append({"title":f"Гипотеза {i}","priority":i,"test":"Проверить в собственной рекламе","why_for_business":"Покупатели спрашивают состав","competitor":"fixture","evidence_ids":analysis["findings"][0]["evidence_ids"]})
        report.build(self.project,analysis);self.assertEqual(len(list((path.parent/"history").glob("*.md"))),1)
        path.write_text("unreviewed")
        with self.assertRaises(ValueError):core.verify_report(self.project,path)

    def test_report_rejects_unscoped_or_unevidenced_claims_and_unaccounted_modules(self):
        a=self.analysis();a["coverage"].pop()
        with self.assertRaises(ValueError):report.build(self.project,a)
        a=self.analysis();a["findings"][0]["evidence_ids"]=["missing"]
        with self.assertRaises(ValueError):report.build(self.project,a)
        a=self.analysis();a["findings"][0]["competitor"]="someone-else"
        with self.assertRaises(ValueError):report.build(self.project,a)

    def test_all_modes_share_scope_but_allow_different_competitor_depth(self):
        for mode in research.MODES:
            self.p["mode"]=mode
            second=copy.deepcopy(self.p["competitors"][0]);second["id"]="second";second["modules"]={"creative":{"depth":"deep","sources":["manual"],"max_units":2}}
            self.p["competitors"]=[self.p["competitors"][0],second];self.revise()
            research.scope(self.project,"second","creative","manual")
            with self.assertRaises(ValueError):research.scope(self.project,"second","ads","scrapecreators")

    def test_browser_and_mail_grants_do_not_replace_research_approval(self):
        from test_workflow import profile
        from browser import run
        import mail
        config=profile();core.write_json(core.confined(self.project,"config.json"),config)
        research.propose(self.project,self.p)
        with self.assertRaises((ValueError,OSError)):core.start_flow(self.project,"blocked-flow","fixture","https://example.org/")
        core.write_json(core.confined(self.project,"flows/fake-flow.json"),{"id":"fake-flow","competitor_id":"fixture","entry_url":"https://example.org/","state":"planned"})
        step=core.confined(self.project,"plans/fake.json");core.write_json(step,{"flow_id":"fake-flow","steps":[{"action":"navigate","url":"https://example.org/"}]})
        with patch.object(mail.imaplib,"IMAP4_SSL") as imap:
            with self.assertRaises((ValueError,OSError)):run(self.project,step)
            imap.assert_not_called()

    def test_funnel_action_cannot_use_landing_scope_or_extra_target(self):
        from test_workflow import profile
        config=profile();core.write_json(core.confined(self.project,"config.json"),config)
        self.p["competitors"][0]["modules"]["landing"]={"depth":"sample","sources":["browser"],"max_units":1};self.revise()
        core.start_flow(self.project,"landing","fixture","https://example.org/",module="landing")
        with self.assertRaises(ValueError):core.require_permission(core.load_config(self.project),"register","https://example.org/","landing")
        with self.assertRaises(ValueError):research.action_scope(self.project,"browse","https://unapproved.example/","landing")

    def test_media_scope_observed_origin_bytes_and_no_bulk_download(self):
        import media
        self.p["competitors"][0]["modules"]["creative"]={"depth":"one asset","sources":["media"],"max_units":1,"media_hosts":["media.example.org"],"max_bytes":1024};self.revise()
        ads.collect(self.project,"fixture","UZ",transport=self.transport)
        url="https://media.example.org/image.jpg?expires=fixture"
        self.assertTrue(media.download(self.project,"fixture","UZ","20001",url)["dry_run"])
        with self.assertRaises(ValueError):media.download(self.project,"fixture","UZ","20001","https://attacker.example/file",transport=lambda *_:b"x")
        # Magic is a separate check from decoding: the fixture intentionally exercises only magic.
        receipt=media.download(self.project,"fixture","UZ","20001",url,transport=lambda *_:b"\xff\xd8\xffsynthetic-magic-only")
        self.assertEqual(receipt["file_type"],"jpg");self.assertFalse(receipt["decoder_verified"])
        self.assertEqual(media.download(self.project,"fixture","UZ","20001",url,transport=lambda *_:self.fail("Replay"))["sha256"],receipt["sha256"])
        with self.assertRaises(ValueError):media.file_type(b"<!doctype html>not media")

    def test_media_failure_is_not_automatically_retried(self):
        import media
        self.p["competitors"][0]["modules"]["creative"]={"depth":"one asset","sources":["media"],"max_units":1,"media_hosts":["media.example.org"]};self.revise()
        ads.collect(self.project,"fixture","UZ",transport=self.transport)
        url="https://media.example.org/image.jpg?expires=fixture"
        with self.assertRaises(ValueError):media.download(self.project,"fixture","UZ","20001",url,transport=lambda *_:b"<html>access denied</html>")
        with self.assertRaises(ValueError):media.download(self.project,"fixture","UZ","20001",url,transport=lambda *_:self.fail("Retry"))

    def test_independent_controls_keep_unknown_fields_and_inexact_denominator(self):
        result=ads.collect(self.project,"fixture","UZ",transport=self.transport);summary=core.read_json(result["file"])
        ev=core.evidence(self.project,"Synthetic original control: Ad 20001 present", "text", "https://www.facebook.com/ads/library/")
        baseline={"country":"UZ","status_filter":"ACTIVE","observed_at":core.now(),"reviewer":"Synthetic human","approximate_meta_count":87,"rows":[{"ad_id":"20001","original_present":True,"original_evidence_id":ev["id"],"original_status":True},{"ad_id":"99999","original_present":True,"original_evidence_id":ev["id"]},{"ad_id":"not-confirmed","original_present":None}]}
        quality=ads.compare_controls(self.project,summary,baseline)
        self.assertEqual(quality["control_id_match_fraction"],0.5)
        self.assertEqual(quality["independent_control_ids"],2)
        self.assertEqual(quality["rows"][0]["status_match"],"match")
        self.assertEqual(quality["rows"][0]["body_match"],"not_checked")
        self.assertEqual(quality["rows"][0]["media_match"],"not_checked")
        self.assertIn("unknown",quality["population_recall"])
        core.write_json(Path(result["file"]).with_suffix(".quality.json"),quality)
        text=report.build(self.project,self.analysis()).read_text()
        self.assertIn("найдено 1 из 2",text)
        self.assertIn("Подтверждён в оригинале",text)
        baseline["country"]="ALL"
        with self.assertRaises(ValueError):ads.compare_controls(self.project,summary,baseline)

    def test_secret_fields_never_enter_plan_storage(self):
        self.p["sources"]["scrapecreators"]["api_key"]="synthetic-secret-marker"
        with self.assertRaises(ValueError):research.propose(self.project,self.p)
        self.assertNotIn("synthetic-secret-marker",core.confined(self.project,"research/current.json").read_text())

if __name__ == "__main__":unittest.main()
