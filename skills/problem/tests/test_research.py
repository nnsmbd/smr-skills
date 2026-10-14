"""Artificial evidence only; these fixtures are not customer research."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


r = module("research", ROOT / "scripts/research.py")
i = module("install", ROOT / "scripts/install.py")


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.workspace = Path(self.temp.name) / "project"
        r.init_workspace(self.workspace)
        self.config = r.read_json(self.workspace / "project.json")
        self.config["timezone"] = "UTC"

    def message(self, mid="1", author="a", text="Не могу получить результат", when="2025-01-15T12:00:00Z", name="Одинаковое имя", **kwargs):
        return {"message_id": mid, "author_id": author, "author_name": name, "occurred_at": when, "text": text, **kwargs}

    def source(self, sid, rows, **kwargs):
        path = self.workspace / (sid + ".json")
        r.write_json(path, rows)
        source = {"id": sid, "format": "json", "files": [str(path)], "authorization": "confirmed",
                  "coverage": "partial", "audience": "clients", **kwargs}
        self.config["sources"].append(source)
        return source

    def ingest(self):
        r.write_json(self.workspace / "project.json", self.config)
        return r.ingest(self.workspace)

    def problem(self, evidence, **kwargs):
        return {"problem_id": "result-blocked", "title": "Результат недоступен", "summary": "Люди столкнулись с препятствием", "evidence": evidence, **kwargs}

    def validate(self, problems, period="p1", since="2025-01-01", until="2025-01-31", **kwargs):
        path = self.workspace / "problems.json"
        r.write_json(path, {"problems": problems})
        return r.validate(self.workspace, path, period, since, until, **kwargs)

    def evidence(self, ids, text="Не могу получить результат"):
        return [{"evidence_id": eid, "quote": text} for eid in ids]

    def test_ten_messages_are_one_person_and_same_names_are_two(self):
        self.source("support", [self.message(str(n), "a") for n in range(10)] + [self.message("other", "b")])
        self.ingest()
        result = self.validate([self.problem(self.evidence(["support:" + str(n) for n in range(10)]))])
        self.assertEqual(result["problems"][0]["computed"]["dated_messages"], 10)
        self.assertEqual(result["problems"][0]["computed"]["period_people"]["total_people_exact"], 1)
        self.assertEqual(result["period_authors"]["total_people_exact"], 2)

    def test_identity_map_joins_same_person_across_sources(self):
        self.source("support", [self.message("1", "account-7")])
        self.source("chat", [self.message("1", "user-8")])
        self.config["identity_map"] = [{"person_id": "same-person", "basis": "Recipient-confirmed account link", "aliases": [{"source_id": "support", "author_id": "account-7"}, {"source_id": "chat", "author_id": "user-8"}]}]
        self.ingest()
        count = self.validate([self.problem(self.evidence(["support:1", "chat:1"]))])["period_authors"]
        self.assertEqual(count["total_people_exact"], 1)
        self.assertFalse(count["cross_source_identity_unresolved"])

    def test_unresolved_sources_have_interval_and_no_fake_exact_count(self):
        self.source("support", [self.message()])
        self.source("chat", [self.message()])
        self.ingest()
        count = self.validate([self.problem(self.evidence(["support:1", "chat:1"]))])["period_authors"]
        self.assertIsNone(count["total_people_exact"])
        self.assertEqual((count["people_lower_bound"], count["people_upper_bound"]), (1, 2))

    def test_global_confirmed_namespace_counts_shared_ids(self):
        self.source("a", [self.message()], identity_namespace="verified-provider")
        self.source("b", [self.message()], identity_namespace="verified-provider")
        self.ingest()
        self.assertEqual(self.validate([])["period_authors"]["total_people_exact"], 1)

    def test_repeated_exports_and_duplicate_evidence_do_not_inflate(self):
        source = self.source("support", [self.message(), self.message()])
        source["files"].append(source["files"][0])
        receipt = self.ingest()
        self.assertEqual(receipt["messages"], 1)
        self.assertEqual(receipt["sources"][0]["counts"]["duplicates_removed"], 3)
        result = self.validate([self.problem(self.evidence(["support:1", "support:1"]))])
        self.assertEqual(result["problems"][0]["computed"]["dated_messages"], 1)

    def test_conflicting_export_versions_stop(self):
        self.source("s", [self.message(), self.message(text="Теперь работает")])
        with self.assertRaises(r.ResearchError):
            self.ingest()

    def test_missing_ids_preserve_uncertainty_across_changed_exports(self):
        source = self.source("s", [self.message(mid=None)])
        later = self.workspace / "later.json"
        r.write_json(later, [self.message(mid=None), self.message(mid=None, text="Другое сообщение")])
        source["files"].append(str(later))
        receipt = self.ingest()
        self.assertEqual(receipt["messages"], 3)
        self.assertEqual(receipt["possible_duplicates_without_ids"], 1)
        self.assertEqual(receipt["sources"][0]["counts"]["missing_message_id"], 3)

    def test_unknown_author_is_not_hash_or_display_name(self):
        self.source("s", [self.message("1", None), self.message("2", None)])
        self.ingest()
        count = self.validate([])["period_authors"]
        self.assertEqual(count["identified_author_identities"], 0)
        self.assertIsNone(count["total_people_exact"])
        self.assertEqual((count["people_lower_bound"], count["people_upper_bound"]), (1, 2))

    def test_unknown_date_cited_but_excluded_from_period_frequency(self):
        self.source("s", [self.message(when=None)])
        self.ingest()
        result = self.validate([self.problem(self.evidence(["s:1"]))])
        self.assertEqual(result["messages_in_period"], 0)
        self.assertEqual(result["problems"][0]["computed"]["undated_messages"], 1)
        self.assertEqual(result["problems"][0]["computed"]["period_people"]["total_people_exact"], 0)

    def test_naive_timezone_unknown_and_explicit_offset_changes_day(self):
        self.config["timezone"] = "Europe/Paris"
        self.source("s", [self.message("1", when="2025-01-15T12:00:00"), self.message("2", when="2025-01-31T23:30:00Z")])
        self.ingest()
        result = self.validate([])
        self.assertEqual(result["messages_in_period"], 0)
        self.assertEqual(result["undated_messages"], 1)

    def test_empty_and_partial_sources_are_reported(self):
        self.source("empty", [])
        receipt = self.ingest()
        self.assertEqual(receipt["messages"], 0)
        self.assertTrue(receipt["sources"][0]["empty_or_unavailable_export"])
        self.assertEqual(receipt["sources"][0]["coverage"], "partial")
        self.assertEqual(self.validate([])["problems"], [])

    def test_fabricated_quote_unknown_id_and_out_of_period_fail(self):
        self.source("s", [self.message(), self.message("2", when="2025-02-15")])
        self.ingest()
        for evidence in (self.evidence(["s:1"], "Выдуманная цитата"), self.evidence(["s:missing"]), self.evidence(["s:2"])):
            with self.subTest(evidence=evidence), self.assertRaises(r.ResearchError):
                self.validate([self.problem(evidence)])

    def test_staff_not_counted_as_customer(self):
        self.source("s", [self.message(role="staff")], audience="mixed")
        self.ingest()
        self.assertEqual(self.validate([])["period_authors"]["total_people_exact"], 0)
        with self.assertRaises(r.ResearchError):
            self.validate([self.problem(self.evidence(["s:1"]))])

    def test_csv_field_mapping_and_bom(self):
        path = self.workspace / "input.csv"
        path.write_text("\ufeffid,sender,body,day\n1,u1,Результат недоступен,2025-01-15\n", encoding="utf-8")
        self.config["sources"] = [{"id": "csv", "format": "csv", "files": [str(path)], "authorization": "confirmed", "coverage": "complete", "audience": "clients", "fields": {"message_id": "id", "author_id": "sender", "text": "body", "occurred_at": "day"}}]
        self.assertEqual(self.ingest()["messages"], 1)
        self.assertEqual(self.validate([])["messages_in_period"], 1)

    def test_telegram_text_parts_chat_id_and_service_records(self):
        source = self.source("tg", {"id": "chat77", "messages": [{"type": "service", "id": 0}, {"type": "message", "id": 1, "from_id": "user1", "from": "Имя", "date": "2025-01-15T12:00:00", "text": ["Не могу ", {"type": "bold", "text": "получить результат"}]}]}, format="telegram-json", telegram_chat_id="chat77", timezone="UTC")
        receipt = self.ingest()
        self.assertEqual(receipt["messages"], 1)
        self.assertEqual(receipt["sources"][0]["counts"]["service_records"], 1)
        self.validate([self.problem(self.evidence(["tg:1"]))])
        source["telegram_chat_id"] = "wrong"
        with self.assertRaises(r.ResearchError):
            self.ingest()

    def test_changes_cite_their_problem_evidence(self):
        self.source("s", [self.message()])
        self.ingest()
        change = {"change_id": "change-a", "target": "product", "proposal": "Уточнить шаг", "hypothesis": "Устранит препятствие", "measure": "Повторный разбор аналогичных обращений", "evidence_ids": ["other:2"]}
        with self.assertRaises(r.ResearchError):
            self.validate([self.problem(self.evidence(["s:1"]), proposed_changes=[change])])
        change["evidence_ids"] = ["s:1"]
        self.assertEqual(len(self.validate([self.problem(self.evidence(["s:1"]), proposed_changes=[change])])["problems"]), 1)

    def test_history_does_not_close_absent_problems_and_requires_result(self):
        self.source("s", [self.message()])
        self.ingest()
        self.validate([self.problem(self.evidence(["s:1"]))], save=True)
        prior = self.workspace / "periods/p1.json"
        result = self.validate([], "p2", previous=prior, save=True)
        self.assertEqual(result["history"][0]["status"], "not_observed")
        verification = self.workspace / "verification.md"
        verification.write_text("Artificial test: owner decision after verified result, no business outcome claimed", encoding="utf-8")
        r.write_json(self.workspace / "decisions.json", {"decisions": [{"problem_id": "result-blocked", "status": "closed", "decided_at": "2025-01-20", "rationale": "Explicit test decision", "verification_path": str(verification), "verification_sha256": r.digest(verification.read_bytes())}]})
        result = self.validate([], "p3", previous=prior)
        self.assertEqual(result["history"][0]["status"], "closed")
        self.assertEqual(self.validate([self.problem(self.evidence(["s:1"]))], "p4", previous=prior)["history"][0]["status"], "closed")
        r.write_json(self.workspace / "s.json", [self.message(when="2025-01-25")])
        self.ingest()
        self.assertEqual(self.validate([self.problem(self.evidence(["s:1"]))], "p5", previous=prior)["history"][0]["status"], "signal_after_closure")
        verification.write_text("Changed", encoding="utf-8")
        with self.assertRaises(r.ResearchError):
            self.validate([], "p6", previous=prior)

    def test_period_preservation_and_repeat_is_idempotent(self):
        self.source("s", [self.message()])
        self.ingest()
        first = [self.problem(self.evidence(["s:1"]))]
        self.validate(first, save=True)
        self.validate(first, save=True)
        with self.assertRaises(r.ResearchError):
            self.validate([], save=True)

    def test_init_preserves_config_and_skill_cannot_hold_mutable_state(self):
        self.config["business"]["product"] = "Recipient project"
        r.write_json(self.workspace / "project.json", self.config)
        r.init_workspace(self.workspace)
        self.assertEqual(r.read_json(self.workspace / "project.json")["business"]["product"], "Recipient project")
        with self.assertRaises(r.ResearchError):
            r.init_workspace(ROOT / "private-data")

    def test_install_current_client_backup_preserves_custom_files(self):
        skills = Path(self.temp.name).resolve() / "selected-client/skills"
        first = i.install("codex", skills)
        target = Path(first["installed"])
        custom = target / "recipient-config.json"
        custom.write_text('{"keep":"recipient"}', encoding="utf-8")
        old_skill = target / "SKILL.md"
        old_skill.write_text("Previous recipient copy", encoding="utf-8")
        second = i.install("codex", skills)
        self.assertEqual(custom.read_text(), '{"keep":"recipient"}')
        self.assertEqual((Path(second["backup"]) / "SKILL.md").read_text(), "Previous recipient copy")
        self.assertFalse((Path(self.temp.name) / ".hermes").exists())
        self.assertTrue((target / "SKILL.md").read_text().startswith("---"))

    def test_source_without_authorization_is_not_read(self):
        self.source("s", [self.message()], authorization="pending")
        with self.assertRaises(r.ResearchError):
            self.ingest()


if __name__ == "__main__":
    unittest.main()
