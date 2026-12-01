"""Scenario tests for scripts/journal.py. Test data only: no production, no Telegram.

Run: python3 -m unittest discover -s skills/smr-journal/tests
"""
from __future__ import annotations

import contextlib
import http.server
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
import journal  # noqa: E402

# Smallest valid WebP (1x1, VP8L) — enough for format/size checks.
WEBP_1PX = bytes.fromhex(
    "524946461a000000574542505650384c0d0000002f0000001007101111888808"
    "0000"
)

ARTICLE = """---
title: Как я собрал систему поиска тем
slug: {slug}
status: draft
category: AI
readingMinutes: 4
description: Как устроен поиск тем для журнала и что из этого вышло.
excerpt: Разбор системы поиска тем для журнала SMR на реальной работе.
cover: /blog/articles/{slug}/cover.webp
coverAlt: Схема потока тем
---

## Задача

Нужно находить темы из реальной работы.

![Схема потока](/blog/articles/{slug}/cover.webp "Поток тем")

## Вывод

Работает на реальных данных. [Подробнее](https://ai.bysmr.uz)
"""


def card(**overrides) -> dict:
    data = json.loads((SKILL / "templates" / "topic-card.json").read_text(encoding="utf-8"))
    data.update(overrides)
    return data


class JournalCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="smr-journal-test-"))
        self.base = self.tmp / "base"
        self.web = self.tmp / "web"
        (self.web / "lib").mkdir(parents=True)
        (self.web / "lib" / "journal-files.ts").write_text("// fixture", encoding="utf-8")
        (self.web / "content" / "journal").mkdir(parents=True)
        (self.web / "content" / "journal" / "task-tr4cker.md").write_text(
            "---\ntitle: Как Telegram-бот задач вырос в личную операционную систему\nslug: task-tr4cker\n"
            "status: published\n---\n\n## Раздел\n\nТекст.\n", encoding="utf-8")
        os.environ["SMR_JOURNAL_CONFIG"] = str(self.tmp / "config.json")
        journal.CONFIG_FILE = Path(os.environ["SMR_JOURNAL_CONFIG"])
        self.run_ok("init", "--base", str(self.base))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # helpers -------------------------------------------------------------
    def call(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = journal.main(["--base", str(self.base), *argv] if argv[0] != "init" else list(argv))
            except SystemExit as exit_:
                code = exit_.code
        return code, out.getvalue() + err.getvalue()

    def run_ok(self, *argv) -> str:
        code, output = self.call(*argv)
        self.assertEqual(code, 0, output)
        return output

    def run_fail(self, *argv, expect=2) -> str:
        code, output = self.call(*argv)
        self.assertEqual(code, expect, output)
        return output

    def add_topic(self, run, **overrides) -> str:
        path = self.tmp / f"card-{len(list(self.tmp.glob('card-*')))}.json"
        path.write_text(json.dumps(card(**overrides), ensure_ascii=False), encoding="utf-8")
        return self.run_ok("topic-add", "--run", run, "--file", str(path)).strip()

    def article(self, slug="sistema-tem") -> str:
        run = self.run_ok("run-open").strip()
        topic = self.add_topic(run, title="Система поиска тем для журнала")
        self.run_ok("run-close", "--run", run)
        self.run_ok("decide", "topic", "approve", "--topic", topic, "--quote", "берём эту")
        self.run_ok("article-start", "--topic", topic, "--slug", slug)
        return slug

    def folder(self, slug):
        return self.base / "articles" / slug

    def write_draft(self, slug, text=None):
        (self.folder(slug) / "draft.md").write_text(text or ARTICLE.format(slug=slug), encoding="utf-8")

    def through_visuals(self, slug):
        self.write_draft(slug)
        self.run_ok("decide", "draft", "approve", "--slug", slug, "--quote", "текст ок")
        (self.folder(slug) / "visuals" / "concepts.md").write_text("count: 1\n\n## 1. Обложка\n", encoding="utf-8")
        self.run_ok("decide", "concepts", "approve", "--slug", slug, "--quote", "концепция ок")
        (self.folder(slug) / "visuals" / "final" / "cover.webp").write_bytes(WEBP_1PX)
        self.run_ok("decide", "visuals", "approve", "--slug", slug, "--quote", "картинка ок")

    def ready_for_site_gate(self, slug):
        self.through_visuals(slug)
        self.run_ok("assemble", "--slug", slug, "--web", str(self.web))
        self.run_ok("check", "--slug", slug, "--no-parser")
        self.run_ok("check-record", "--slug", slug, "--kind", "preview", "--result", "ok", "--note", "fixture")

    def state(self, slug):
        return json.loads((self.folder(slug) / "state.json").read_text(encoding="utf-8"))


class DiscoveryScenarios(JournalCase):
    def test_suitable_topics_are_recorded_up_to_five(self):
        run = self.run_ok("run-open").strip()
        for index in range(5):
            self.add_topic(run, title=f"Тема номер {index}")
        out = self.run_fail("topic-add", "--run", run, "--file", str(next(self.tmp.glob("card-*"))))
        self.assertIn("не больше 5", out)
        self.assertIn("предложено тем — 5", self.run_ok("run-close", "--run", run))

    def test_zero_topics_requires_an_honest_reason(self):
        run = self.run_ok("run-open").strip()
        self.assertIn("--note", self.run_fail("run-close", "--run", run))
        self.assertIn("предложено тем — 0",
                      self.run_ok("run-close", "--run", run, "--note", "в источниках только рутинные задачи"))

    def test_insufficient_information_records_gaps_and_questions(self):
        signals = Path(self.run_ok("scan", "--web", str(self.web)).strip())
        text = signals.read_text(encoding="utf-8")
        self.assertIn("Отсутствие сигналов ≠ отсутствие опыта", text)
        self.assertIn("task-tr4cker", text)
        run = self.run_ok("run-open").strip()
        self.run_ok("run-close", "--run", run, "--note", "мало данных",
                    "--gap", "GitHub не подключён", "--question", "Над чем работал на этой неделе?")
        saved = json.loads((self.base / "runs" / f"{run}.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["questions"], ["Над чем работал на этой неделе?"])

    def test_card_rejects_scores_and_fake_experiment_results(self):
        run = self.run_ok("run-open").strip()
        bad = self.tmp / "bad.json"
        bad.write_text(json.dumps(card(score=87), ensure_ascii=False), encoding="utf-8")
        self.assertIn("не утверждено", self.run_fail("topic-add", "--run", run, "--file", str(bad)))
        bad.write_text(json.dumps(card(kind="proposed_experiment", evidence=[
            {"artifact": "x", "confirmed": True, "result": "CTR вырос"}]), ensure_ascii=False), encoding="utf-8")
        self.assertIn("эксперимент", self.run_fail("topic-add", "--run", run, "--file", str(bad)))

    def test_rejected_topic_cannot_become_a_draft(self):
        run = self.run_ok("run-open").strip()
        topic = self.add_topic(run)
        self.run_fail("decide", "topic", "reject", "--topic", topic)  # reason required
        self.run_ok("decide", "topic", "reject", "--topic", topic, "--reason", "слишком рутинно")
        self.assertIn("не утверждена", self.run_fail("article-start", "--topic", topic, "--slug", "rutina"))
        self.assertIn("слишком рутинно", self.run_ok("decisions"))

    def test_unselected_topic_cannot_become_a_draft(self):
        run = self.run_ok("run-open").strip()
        topic = self.add_topic(run)
        self.run_fail("article-start", "--topic", topic, "--slug", "bez-vybora")

    def test_duplicates_are_found_in_topics_and_site(self):
        self.article()
        out = self.run_ok("dupes", "--title", "Telegram-бот как личная операционная система", "--web", str(self.web))
        self.assertIn("task-tr4cker", out)

    def test_github_source_is_validated_and_missing_gh_is_a_gap(self):
        self.run_fail("sources-add", "--kind", "github", "--path", "not a repo")
        self.run_ok("sources-add", "--kind", "github", "--path", "nnsmbd/smr-web", "--label", "smr-web")
        original = journal.shutil.which
        journal.shutil.which = lambda name: None
        try:
            signals = Path(self.run_ok("scan").strip()).read_text(encoding="utf-8")
        finally:
            journal.shutil.which = original
        self.assertIn("gh не установлен", signals)
        self.assertIn("smr-web: недоступен", signals)

    def test_auto_discovery_is_not_active_without_approved_schedule(self):
        self.assertIn("не настроен", self.run_ok("auto", "status"))
        self.run_fail("auto", "record-schedule", "--schedule-id", "x")
        self.run_fail("auto", "configure", "--schedule", "пн 9:00")  # no owner quote
        out = self.run_ok("auto", "configure", "--schedule", "пн 9:00", "--channel", "chat", "--budget", "low",
                          "--quote", "по понедельникам в 9")
        self.assertIn("расписание ещё не создано", out)


class GateScenarios(JournalCase):
    def test_topic_approved_but_text_rejected(self):
        slug = self.article()
        self.run_fail("decide", "draft", "approve", "--slug", slug, "--quote", "ок")  # empty draft
        self.write_draft(slug)
        self.run_fail("decide", "draft", "approve", "--slug", slug)  # no quote
        self.run_ok("decide", "draft", "revise", "--slug", slug, "--reason", "мало конкретики")
        self.assertIn("мало конкретики", self.run_ok("status", "--slug", slug))
        self.run_fail("decide", "concepts", "approve", "--slug", slug, "--quote", "ок")

    def test_approval_is_bound_to_the_exact_version(self):
        slug = self.article()
        self.write_draft(slug)
        self.run_ok("decide", "draft", "approve", "--slug", slug, "--quote", "ок")
        self.write_draft(slug, ARTICLE.format(slug=slug) + "\nНовый абзац.\n")
        self.assertIn("повторное GATE 2", self.run_ok("status", "--slug", slug))
        versions = list((self.folder(slug) / "versions").iterdir())
        self.assertEqual(len(versions), 1)

    def test_visual_concept_rejected(self):
        slug = self.article()
        self.write_draft(slug)
        self.run_ok("decide", "draft", "approve", "--slug", slug, "--quote", "ок")
        (self.folder(slug) / "visuals" / "concepts.md").write_text("count: 1\n", encoding="utf-8")
        self.run_ok("decide", "concepts", "reject", "--slug", slug, "--reason", "слишком абстрактно")
        self.assertIn("Новые визуальные концепции", self.run_ok("status", "--slug", slug))
        self.run_fail("decide", "visuals", "approve", "--slug", slug, "--quote", "ок")

    def test_concept_approved_but_image_rejected(self):
        slug = self.article()
        self.write_draft(slug)
        self.run_ok("decide", "draft", "approve", "--slug", slug, "--quote", "ок")
        (self.folder(slug) / "visuals" / "concepts.md").write_text("count: 1\n", encoding="utf-8")
        self.run_ok("decide", "concepts", "approve", "--slug", slug, "--quote", "ок")
        (self.folder(slug) / "visuals" / "final" / "cover.webp").write_bytes(WEBP_1PX)
        self.run_ok("decide", "visuals", "reject", "--slug", slug, "--reason", "артефакты на краях")
        status = self.run_ok("status", "--slug", slug)
        self.assertIn("концепция остаётся утверждённой", status)
        self.assertIn("concepts:✓", status)
        self.run_fail("assemble", "--slug", slug, "--web", str(self.web))

    def test_no_images_needed(self):
        slug = self.article()
        self.write_draft(slug, ARTICLE.format(slug=slug).replace(
            f"cover: /blog/articles/{slug}/cover.webp\ncoverAlt: Схема потока тем\n", "").replace(
            f'![Схема потока](/blog/articles/{slug}/cover.webp "Поток тем")\n', ""))
        self.run_ok("decide", "draft", "approve", "--slug", slug, "--quote", "ок")
        (self.folder(slug) / "visuals" / "concepts.md").write_text("count: 0\nНе нужны: короткая заметка\n", encoding="utf-8")
        self.run_ok("decide", "concepts", "approve", "--slug", slug, "--quote", "без картинок")
        self.run_ok("visuals-none", "--slug", slug)
        self.run_ok("assemble", "--slug", slug, "--web", str(self.web))
        self.run_ok("check", "--slug", slug, "--no-parser")

    def test_resume_in_new_session_reads_state_from_disk(self):
        slug = self.article()
        self.through_visuals(slug)
        # A new session: only the base on disk, resolved through the remembered config.
        self.run_ok("init", "--base", str(self.base), "--remember")
        code, out = 0, ""
        out_io = io.StringIO()
        with contextlib.redirect_stdout(out_io):
            code = journal.main(["status"])
        out = out_io.getvalue()
        self.assertEqual(code, 0, out)
        self.assertIn("Собрать статью в smr-web", out)
        self.assertIn("draft:✓ concepts:✓ visuals:✓", out)


class PublicationScenarios(JournalCase):
    def test_unverified_material_claim_blocks_publication(self):
        slug = self.article()
        claims = {"claims": [{"id": "c1", "text": "Конверсия выросла на 40%", "type": "FACT",
                              "material": True, "status": "unverified"}]}
        (self.folder(slug) / "claims.json").write_text(json.dumps(claims, ensure_ascii=False), encoding="utf-8")
        self.write_draft(slug)
        self.assertIn("не подтверждено", self.run_fail("claims-check", "--slug", slug, expect=1))
        self.assertIn("Разобрать факты", self.run_ok("status", "--slug", slug))
        self.ready_for_site_gate(slug)
        self.assertIn("неподтверждённые", self.run_fail("decide", "site", "approve", "--slug", slug, "--quote", "публикуй"))
        claims["claims"][0].update(status="verified", source="ads-export 2026-11, строка 12")
        (self.folder(slug) / "claims.json").write_text(json.dumps(claims, ensure_ascii=False), encoding="utf-8")
        self.run_ok("decide", "site", "approve", "--slug", slug, "--quote", "публикуй")

    def test_unconfirmed_marker_in_text_is_a_blocker(self):
        slug = self.article()
        self.write_draft(slug, ARTICLE.format(slug=slug) + "\n[НУЖНО ПОДТВЕРДИТЬ: цифра]\n")
        self.run_fail("claims-check", "--slug", slug, expect=1)

    def test_publication_not_allowed(self):
        slug = self.article()
        self.ready_for_site_gate(slug)
        self.assertIn("GATE 5", self.run_fail("publish-prepare", "--slug", slug))
        self.run_fail("publish-record", "--slug", slug, "--target", "site", "--status", "live")
        self.assertIn("status: draft", (self.web / "content" / "journal" / f"{slug}.md").read_text(encoding="utf-8"))
        self.assertIn("разрешение на публикацию сайта", self.run_ok("status", "--slug", slug))
        # Telegram cannot be approved before the site is live.
        (self.folder(slug) / "telegram.md").write_text("Анонс", encoding="utf-8")
        self.run_fail("decide", "telegram", "approve", "--slug", slug, "--quote", "постим")

    def test_publication_allowed_but_deploy_unavailable(self):
        slug = self.article()
        self.ready_for_site_gate(slug)
        self.run_ok("decide", "site", "approve", "--slug", slug, "--quote", "публикуй")
        self.run_ok("publish-prepare", "--slug", slug, "--date", "2026-11-13")
        text = (self.web / "content" / "journal" / f"{slug}.md").read_text(encoding="utf-8")
        self.assertIn("status: published\npublishedAt: 2026-11-13", text)
        self.assertTrue(journal.gate_valid(self.base, slug, "site", self.state(slug)), "flip keeps GATE 5")
        self.run_ok("publish-record", "--slug", slug, "--target", "site", "--status", "not_deployed",
                    "--note", "нет SSH-ключа в среде")
        # Live check unreachable → failure is recorded, not a crash; live is refused.
        self.run_fail("verify-live", "--slug", slug, "--url", "http://127.0.0.1:9/nothing", expect=1)
        self.run_fail("publish-record", "--slug", slug, "--target", "site", "--status", "live")
        self.assertIn("not_deployed", self.run_ok("status", "--slug", slug))

    def test_full_route_with_live_check_and_telegram_gate(self):
        slug = self.article()
        self.ready_for_site_gate(slug)
        self.run_ok("decide", "site", "approve", "--slug", slug, "--quote", "публикуй")
        self.run_ok("publish-prepare", "--slug", slug)
        site = self.tmp / "site"
        (site / "blog" / "articles" / slug).mkdir(parents=True)
        (site / "blog" / "articles" / slug / "cover.webp").write_bytes(WEBP_1PX)
        (site / slug).write_text(
            f'<h1>Как я собрал систему поиска тем</h1><img src="/blog/articles/{slug}/cover.webp">', encoding="utf-8")
        handler = lambda *a, **k: http.server.SimpleHTTPRequestHandler(*a, directory=str(site), **k)  # noqa: E731
        http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/{slug}"
            self.run_ok("verify-live", "--slug", slug, "--url", url)
        finally:
            server.shutdown()
            server.server_close()
        self.run_ok("publish-record", "--slug", slug, "--target", "site", "--status", "live", "--url", url)
        self.assertIn("Telegram-анонс", self.run_ok("status", "--slug", slug))
        (self.folder(slug) / "telegram.md").write_text("Анонс статьи", encoding="utf-8")
        self.run_fail("publish-record", "--slug", slug, "--target", "telegram", "--status", "posted")
        self.run_ok("decide", "telegram", "approve", "--slug", slug, "--quote", "постим")
        self.run_ok("publish-record", "--slug", slug, "--target", "telegram", "--status", "posted", "--url", "https://t.me/bysmruz/1")
        self.assertIn("Готово", self.run_ok("status", "--slug", slug))

    def test_placement_adds_images_without_touching_draft(self):
        slug = self.article("razmeshchenie")
        plain = ARTICLE.format(slug=slug).replace(
            "cover: /blog/articles/{0}/cover.webp\ncoverAlt: Схема потока тем\n".format(slug), "").replace(
            '![Схема потока](/blog/articles/{0}/cover.webp "Поток тем")\n\n'.format(slug), "")
        self.write_draft(slug, plain)
        self.run_ok("decide", "draft", "approve", "--slug", slug, "--quote", "текст ок")
        draft_sha = self.state(slug)["gates"]["draft"]["sha"]
        (self.folder(slug) / "visuals" / "concepts.md").write_text("count: 2\n", encoding="utf-8")
        self.run_ok("decide", "concepts", "approve", "--slug", slug, "--quote", "концепции ок")
        final = self.folder(slug) / "visuals" / "final"
        (final / "cover.webp").write_bytes(WEBP_1PX)
        (final / "scheme.webp").write_bytes(WEBP_1PX)
        placement = self.folder(slug) / "visuals" / "placement.json"
        placement.write_text(json.dumps({
            "cover": {"file": "cover.webp", "alt": "Поток тем"},
            "inline": [{"after": "Нужно находить темы из реальной работы.", "file": "scheme.webp",
                        "alt": "Схема", "caption": "Как идут темы"}]}, ensure_ascii=False), encoding="utf-8")
        self.run_ok("decide", "visuals", "approve", "--slug", slug, "--quote", "картинки ок")
        self.run_ok("assemble", "--slug", slug, "--web", str(self.web))
        built = (self.web / "content" / "journal" / f"{slug}.md").read_text(encoding="utf-8")
        self.assertIn(f"cover: /blog/articles/{slug}/cover.webp\ncoverAlt: Поток тем\n---", built)
        self.assertIn(f'реальной работы.\n\n![Схема](/blog/articles/{slug}/scheme.webp "Как идут темы")', built)
        self.assertEqual(self.state(slug)["gates"]["draft"]["sha"], draft_sha)
        self.assertTrue(journal.gate_valid(self.base, slug, "draft", self.state(slug)))
        # placement is part of GATE 4: moving a picture needs the owner again
        placement.write_text(json.dumps({"cover": {"file": "scheme.webp", "alt": "x"}}), encoding="utf-8")
        self.assertIn("GATE 4", self.run_fail("assemble", "--slug", slug, "--web", str(self.web)))

    def test_placement_line_must_be_unique(self):
        text = "---\ntitle: T\nslug: s\n---\n\n## A\n\nстрока\n\n## B\n\nстрока\n"
        visuals = self.tmp / "v"
        (visuals / "final").mkdir(parents=True)
        (visuals / "final" / "x.webp").write_bytes(WEBP_1PX)
        (visuals / "placement.json").write_text(json.dumps(
            {"inline": [{"after": "строка", "file": "x.webp", "alt": "x"}]}), encoding="utf-8")
        with self.assertRaises(journal.JournalError):
            journal.apply_placement(text, "s", visuals)

    def git_web(self, *args):
        subprocess.run(["git", "-C", str(self.web), *args], check=True, capture_output=True)

    def test_admin_edit_on_site_syncs_back_as_owner_decision(self):
        slug = self.article("sinhron")
        self.ready_for_site_gate(slug)
        self.run_ok("decide", "site", "approve", "--slug", slug, "--quote", "публикуем")
        self.git_web("init", "-q")
        self.git_web("-c", "user.email=t@t", "-c", "user.name=t", "add", "-A")
        self.git_web("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "content(journal): base")
        md = self.web / "content" / "journal" / f"{slug}.md"
        md.write_text(md.read_text(encoding="utf-8").replace("coverAlt: Схема потока тем",
                      "coverAlt: Схема потока тем\nspoilers: систему"), encoding="utf-8")
        self.git_web("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qam",
                     f"content(journal): {slug} — правка из админки (@smr4ngel)")
        out = self.run_ok("sync-from-web", "--slug", slug, "--web", str(self.web))
        self.assertIn("админка", out)
        draft = (self.folder(slug) / "draft.md").read_text(encoding="utf-8")
        self.assertIn("spoilers: систему", draft)
        self.assertIn("status: draft", draft)
        state = self.state(slug)
        self.assertEqual(state["gates"]["draft"]["source"], "admin")
        self.assertTrue(journal.gate_valid(self.base, slug, "draft", state))
        self.assertTrue(journal.gate_valid(self.base, slug, "site", state))

    def test_non_admin_edit_on_site_needs_the_owner_again(self):
        slug = self.article("chuzhaya")
        self.ready_for_site_gate(slug)
        self.git_web("init", "-q")
        md = self.web / "content" / "journal" / f"{slug}.md"
        md.write_text(md.read_text(encoding="utf-8").replace("Текст", "Текст"), encoding="utf-8")
        md.write_text(md.read_text(encoding="utf-8") + "\nДобавка.\n", encoding="utf-8")
        self.git_web("-c", "user.email=t@t", "-c", "user.name=t", "add", "-A")
        self.git_web("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "fix: hand edit")
        self.assertIn("GATE 2", self.run_ok("sync-from-web", "--slug", slug, "--web", str(self.web)))
        self.assertFalse(journal.gate_valid(self.base, slug, "draft", self.state(slug)))

    def test_assemble_does_not_overwrite_foreign_edits(self):
        slug = self.article()
        self.through_visuals(slug)
        self.run_ok("assemble", "--slug", slug, "--web", str(self.web))
        target = self.web / "content" / "journal" / f"{slug}.md"
        target.write_text(target.read_text(encoding="utf-8") + "\nПравка руками.\n", encoding="utf-8")
        self.assertIn("чужая правка", self.run_fail("assemble", "--slug", slug, "--web", str(self.web)))

    def test_check_finds_broken_images_placeholders_and_links(self):
        slug = self.article()
        self.through_visuals(slug)
        self.run_ok("assemble", "--slug", slug, "--web", str(self.web))
        target = self.web / "content" / "journal" / f"{slug}.md"
        target.write_text(target.read_text(encoding="utf-8")
                          + "\n![Нет файла](/blog/articles/" + slug + "/missing.webp)\n![Пусто]()\n[ссылка](http://x.uz)\n",
                          encoding="utf-8")
        out = self.run_fail("check", "--slug", slug, "--no-parser", expect=1)
        for needle in ("картинка не найдена", "плейсхолдер", "без https"):
            self.assertIn(needle, out)


@unittest.skipUnless(os.environ.get("SMR_WEB"), "SMR_WEB=<smr-web checkout> to run the real site parser")
class RealParser(unittest.TestCase):
    def test_site_parser_accepts_template_article(self):
        web = Path(os.environ["SMR_WEB"])
        slug = "smr-journal-parser-fixture"
        target = web / "content" / "journal" / f"{slug}.md"
        self.assertFalse(target.exists())
        target.write_text(ARTICLE.format(slug=slug), encoding="utf-8")
        try:
            ok, note = journal.parser_check(web, slug)
        finally:
            target.unlink()
        self.assertTrue(ok, note)


if __name__ == "__main__":
    unittest.main()
