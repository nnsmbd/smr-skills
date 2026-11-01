"""Synthesis across approved studies: per-study anchors, evidence ownership, read-only history."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ads
import analysis
import core
import report
import report_sections
import research
from fixture_support import plan, approved, ad, ads_page


def study(identifier, competitor, page_id, body):
    p = plan(competitor=competitor); p["id"] = identifier
    c = p["competitors"][0]; c["identity"]["page_id"] = page_id; c["modules"].pop("funnel")
    return p, (lambda *_: (200, ads_page([ad(identifier=page_id + "1", page_id=page_id, body=body)])))


class Synthesis(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.project = Path(self.temp.name)
        self.versions, self.evidence = {}, {}
        for name, competitor, page_id, body in (("study-a", "alpha", "10001", "Состав виден до заказа"), ("study-b", "beta", "20002", "Доставка за один день")):
            p, transport = study(name, competitor, page_id, body)
            self.versions[competitor] = approved(self.project, p)["version"]
            ads.collect(self.project, competitor, "UZ", transport=transport)
            row = next(r for r in research.ledger(self.project)["requests"].values() if r["study"] == name and r["competitor"] == competitor)
            self.evidence[competitor] = row["evidence_id"]
    def tearDown(self): self.temp.cleanup()

    def analysis(self):
        a, b = self.versions["alpha"], self.versions["beta"]
        finding = lambda competitor, version, quote, ad_id: {"competitor": competitor, "study_version": version, "observation": quote, "interpretation": "Учебная интерпретация", "business_meaning": "Учебное значение", "evidence_ids": [self.evidence[competitor]], "ad_ids": [ad_id], "confidence": "medium", "unknowns": ["Эффективность"], "anchors": [{"evidence_id": self.evidence[competitor], "pointer": "/results/0/snapshot/body/text", "quote": quote}]}
        return {"schema_version": 2, "studies": [a, b], "synthesis_id": "fixture-synthesis",
                "coverage": [{"competitor": "alpha", "study_version": a, "module": "ads", "status": "observed", "detail": "Одна выдача", "evidence_ids": [self.evidence["alpha"]]},
                             {"competitor": "beta", "study_version": b, "module": "ads", "status": "observed", "detail": "Одна выдача", "evidence_ids": [self.evidence["beta"]]}],
                "findings": [finding("alpha", a, "Состав виден до заказа", "100011"), finding("beta", b, "Доставка за один день", "200021")],
                "hypotheses": [], "limitations": ["Учебная выборка"]}

    def test_synthesis_checks_each_claim_in_its_own_approved_study(self):
        path = report.build(self.project, self.analysis())
        text = path.read_text()
        self.assertEqual(path.parent.name, "fixture-synthesis")
        self.assertIn("study-a · план версии", text); self.assertIn("study-b · план версии", text)
        self.assertIn("Исследование: study-a", text); self.assertIn("Исследование: study-b", text)
        record = core.read_json(core.confined(self.project, "reports/index.json"))["reports/fixture-synthesis/REPORT.md"]
        self.assertEqual(record["plan_version"], sorted(self.versions.values()))
        core.verify_report(self.project, path)

    def test_evidence_attributed_to_another_competitor_is_rejected(self):
        a = self.analysis(); f = a["findings"][1]
        f["evidence_ids"] = [self.evidence["alpha"]]; f["anchors"][0]["evidence_id"] = self.evidence["alpha"]
        with self.assertRaises(ValueError): report.build(self.project, a)
        # Legacy schema without anchors still rejects someone else's collected evidence.
        a = self.analysis(); a.pop("schema_version")
        a["findings"][1]["evidence_ids"] = [self.evidence["alpha"]]; a["findings"][1]["ad_ids"] = ["100011"]
        with self.assertRaises(ValueError): report.build(self.project, a)

    def test_single_study_report_rejects_other_studys_evidence(self):
        a = self.analysis()
        for key in ("studies", "synthesis_id", "schema_version"): a.pop(key)
        a["coverage"] = [a["coverage"][1]]; a["findings"] = [a["findings"][1]]
        a["findings"][0]["evidence_ids"] = [self.evidence["alpha"]]; a["findings"][0]["ad_ids"] = []
        with self.assertRaises(ValueError): report.build(self.project, a)

    def test_synthesis_requires_study_versions_and_approved_plans(self):
        a = self.analysis(); a["findings"][0].pop("study_version")
        with self.assertRaises(ValueError): report.build(self.project, a)
        a = self.analysis(); a["coverage"].pop()
        with self.assertRaises(ValueError): report.build(self.project, a)
        a = self.analysis(); a["studies"] = [self.versions["alpha"]]
        with self.assertRaises(ValueError): report.build(self.project, a)
        p, _ = study("study-c", "gamma", "30003", "x"); research.propose(self.project, p)  # proposed, never approved
        a = self.analysis(); a["studies"].append(research.current(self.project, approved=False)["version"])
        with self.assertRaises(ValueError): report.build(self.project, a)

    def test_failed_build_writes_nothing(self):
        a = self.analysis(); a["findings"][1]["anchors"][0]["quote"] = "Выдуманная цитата"
        with self.assertRaises(ValueError): report.build(self.project, a)
        self.assertFalse(core.confined(self.project, "reports/fixture-synthesis").exists())

    def test_pinned_history_is_read_only(self):
        with research.pinned(self.project, self.versions["alpha"]) as record:
            self.assertEqual(research.current(self.project)["plan"]["id"], "study-a")
            with self.assertRaises(ValueError): research.reserve(self.project, "alpha", "ads", "scrapecreators", {"x": 1}, 1)
            with self.assertRaises(ValueError): research.current(self.project, approved=False)
        self.assertEqual(research.current(self.project)["plan"]["id"], "study-b")
        changed = core.read_json(core.confined(self.project, f"research/plans/{self.versions['alpha']}.json"))
        changed["plan"]["geo"] = ["ALL"]; core.write_json(core.confined(self.project, f"research/plans/{self.versions['alpha']}.json"), changed)
        with self.assertRaises(ValueError): research.approved_record(self.project, self.versions["alpha"])

    def test_v2_comments_without_media_id_render(self):
        ev = core.evidence(self.project, "Synthetic comment", "text", "https://example.org/c")
        plan_record = research.current(self.project)
        social = copy.deepcopy(plan_record)
        social["plan"]["competitors"][0]["modules"] = {"social": {"sources": ["tikhub"]}}
        index = {"profiles": [], "posts": {}, "comments": {"ABC:1": [{"id": "1", "post_code": "ABC", "text": "где купить?", "observed_at": "t", "evidence_id": ev["id"]}]}, "pagination": {}, "warnings": [], "duplicate_occurrences": 0}
        import instagram
        with patch.object(research, "current", return_value=social), patch.object(instagram, "verify_index", return_value=index), patch.object(instagram, "approved_rows", return_value=[]):
            text = "\n".join(report_sections.sections(self.project, {}, {}))
        self.assertIn("к публикации ABC", text)


if __name__ == "__main__": unittest.main()
