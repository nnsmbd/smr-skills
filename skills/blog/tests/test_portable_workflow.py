"""Проверки отключённых веток и честной локальной передачи без сетевых действий."""
import importlib.util
import contextlib
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), TOOLS / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


structure = load("structure-check")
publish = load("publish")


class PortableWorkflow(unittest.TestCase):
    def test_short_article_without_optional_features(self):
        self.assertEqual(structure.check_structure("# Ответ\n\nПроверьте запись в своём журнале.", {}), [])

    def test_disabled_cta_does_not_use_stale_url(self):
        cfg = {"cta": {"enabled": False, "url": "https://example.com/gift"}}
        self.assertEqual(structure.check_structure("# Ответ\n\nПолезное действие.", cfg), [])

    def test_enabled_telegram_requires_actual_link(self):
        cfg = {"telegram": {"enabled": True, "transfer_audience": True, "channel_url": "https://t.me/example"}}
        article = "# Ответ\n\nПолучите материал: [Канал](https://t.me/example)."
        self.assertEqual(structure.check_structure(article, cfg), [])
        self.assertTrue(structure.check_structure("# Ответ\n\nhttps://t.me/example", cfg))

    def test_h2_and_sources_are_project_requirements(self):
        cfg = {"tools": {"structure": {"require_h2": True, "require_sources_section": True}}}
        self.assertEqual(len(structure.check_structure("# Ответ\n\nДействие.", cfg)), 2)

    def test_lookalike_domain_is_not_internal(self):
        cfg = {"project": {"domain": "example.com"}, "tools": {"structure": {"min_internal_links": 1}}}
        self.assertTrue(structure.check_structure("# Ответ\n\n[Источник](https://example.com.evil.test/a)", cfg))
        self.assertEqual(structure.check_structure("# Ответ\n\n[Материал](https://example.com/a)", cfg), [])

    def test_manual_export_preserves_local_only_state(self):
        previous = Path.cwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp)
                draft = Path("draft.md")
                draft.write_text("---\nstatus: published\n---\n\n# Ответ\n\nДействие.")
                self.assertEqual(publish.publish_manual("answer", "ready_for_publication", str(draft)), 0)
                saved = Path("ready-for-publication/answer.md").read_text()
                self.assertIn("status: ready_for_publication", saved)
                self.assertNotIn("status: published", saved)
                self.assertEqual(publish.publish_manual("false-publish", "published", str(draft)), 2)
                self.assertFalse(Path("ready-for-publication/false-publish.md").exists())
                self.assertEqual(publish.publish_manual("../escape", "draft", str(draft)), 2)
                self.assertFalse(Path("escape.md").exists())
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(publish.publish_manual("local-draft", "draft", str(draft)), 0)
                self.assertNotIn("опубликуйте", output.getvalue())
                self.assertIn("Черновик готов", output.getvalue())
            finally:
                os.chdir(previous)


if __name__ == "__main__":
    unittest.main()
