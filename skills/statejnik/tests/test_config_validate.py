"""Meaningful branch tests; no requests to personal/live destinations."""
import copy
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import _config

spec = importlib.util.spec_from_file_location("config_validate", ROOT / "tools/config-validate.py")
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)


class BranchTests(unittest.TestCase):
    def setUp(self):
        self.cfg = _config._mini_yaml((ROOT / "config.example.yaml").read_text(encoding="utf-8"))

    def test_example_is_draft_without_external_actions(self):
        result = validator.validate(self.cfg, demo=True)
        self.assertEqual(result["errors"], [])
        self.assertTrue(result["effective"]["base_article"])
        self.assertTrue(result["effective"]["setup_required"])
        for branch in ("telegram", "video", "face", "automatic_publication", "cta"):
            self.assertFalse(result["effective"][branch])

    def test_disabled_branches_ignore_incomplete_optional_values(self):
        self.cfg["telegram"]["value"]["status"] = "unavailable"
        self.cfg["image"]["face"]["use"] = True
        self.cfg["video"]["channels"] = ["not-a-link"]
        result = validator.validate(self.cfg)
        self.assertTrue(result["effective"]["base_article"])
        self.assertFalse(result["effective"]["face"])
        self.assertFalse(result["effective"]["video"])

    def test_telegram_needs_real_description_source_and_route(self):
        self.cfg["telegram"].update(enabled=True, transfer_audience=True,
                                    channel_url="https://example.com/channel")
        self.cfg["telegram"]["value"].update(kind="gift", status="confirmed")
        result = validator.validate(self.cfg)
        self.assertFalse(result["effective"]["telegram"])
        self.assertTrue(result["effective"]["base_article"])
        self.cfg["telegram"]["value"].update(description="Шаблон планирования",
                                             url="https://example.com/resource",
                                             source="Ответ владельца")
        self.assertTrue(validator.validate(self.cfg)["effective"]["telegram"])
        self.cfg["telegram"]["value"]["status"] = "unavailable"
        self.assertFalse(validator.validate(self.cfg)["effective"]["telegram"])

    def test_verified_telegram_requires_a_check_timestamp(self):
        self.cfg["telegram"].update(enabled=True, transfer_audience=True,
                                    channel_url="https://example.com/channel")
        self.cfg["telegram"]["value"].update(kind="digest", status="verified",
                                             description="Подборки", source="Пост",
                                             url="https://example.com/resources")
        self.assertFalse(validator.validate(self.cfg)["effective"]["telegram"])
        self.cfg["telegram"]["value"]["checked_at"] = "2026-10-06T10:00:00Z"
        self.assertTrue(validator.validate(self.cfg)["effective"]["telegram"])

    def test_video_catalog_must_have_recorded_refresh(self):
        self.cfg["video"].update(enabled=True, channels=["https://example.com/videos"], no_match="ask")
        self.assertFalse(validator.validate(self.cfg)["effective"]["video"])
        self.cfg["video"]["catalog_refreshed_at"] = "2026-10-06T10:00:00Z"
        result = validator.validate(self.cfg)
        self.assertTrue(result["effective"]["video"])
        self.assertEqual(result["effective"]["video_no_match"], "ask")
        self.cfg["video"]["embedding"] = False
        self.assertFalse(validator.validate(self.cfg)["effective"]["video"])

    def test_missing_face_falls_back_to_cover_without_face(self):
        self.cfg["image"].update(enabled=True, tool="test-image-tool")
        self.cfg["image"]["face"].update(use=True, consent_confirmed=True)
        result = validator.validate(self.cfg)
        self.assertTrue(result["effective"]["image_generation"])
        self.assertFalse(result["effective"]["face"])
        self.assertTrue(result["effective"]["base_article"])
        self.cfg["image"]["face"]["reference"] = "./provided-face.jpg"
        self.assertTrue(validator.validate(self.cfg)["effective"]["face"])

    def test_adaptive_has_no_word_quota_and_range_checks_real_bounds(self):
        result = validator.validate(self.cfg)
        self.assertEqual(result["effective"]["length_mode"], "adaptive")
        self.assertIsNone(self.cfg["article"]["length"]["min_words"])
        self.cfg["article"]["length"].update(mode="range", min_words=900, max_words=400)
        self.assertTrue(validator.validate(self.cfg)["errors"])
        self.cfg["article"]["length"].update(min_words=None, max_words=400)
        self.assertEqual(validator.validate(self.cfg)["errors"], [])

    def test_legacy_keys_remain_effective_and_explicit_false_overrides(self):
        legacy = {"audience": {"profile": "Редакторы"}, "voice": {}, "cms": {"adapter": "manual"},
                  "cta": {"offer": "Каталог", "url": "https://example.com/catalog"},
                  "image": {"tool": "test-image-tool"}}
        result = validator.validate(legacy)
        self.assertTrue(result["effective"]["cta"])
        self.assertTrue(result["effective"]["image_generation"])
        legacy["cta"]["enabled"] = False
        self.assertFalse(validator.validate(legacy)["effective"]["cta"])

    def test_automatic_needs_each_saved_condition_and_rejects_demo(self):
        self.cfg["setup"]["status"] = "ready"
        self.cfg["cms"]["adapter"] = "custom"
        self.cfg["publishing"].update(mode="automatic", adapter_verified=True,
                                      authorization_ref="./approved-publication.txt")
        # Само переименование пустого шаблона/ready не даёт права на внешний выпуск.
        self.assertFalse(validator.validate(self.cfg)["effective"]["automatic_publication"])
        self.cfg["audience"]["profile"] = "Редакторы"
        self.cfg["project"]["domain"] = "fixture-owned-domain"
        self.assertTrue(validator.validate(self.cfg)["effective"]["automatic_publication"])
        self.assertFalse(validator.validate(self.cfg, demo=True)["effective"]["automatic_publication"])
        for field, invalid in (("authorization_ref", ""), ("adapter_verified", False)):
            changed = copy.deepcopy(self.cfg)
            changed["publishing"][field] = invalid
            result = validator.validate(changed)
            self.assertFalse(result["effective"]["automatic_publication"])
            self.assertTrue(result["effective"]["base_article"])
        self.cfg["setup"]["status"] = "draft"
        self.assertFalse(validator.validate(self.cfg)["effective"]["automatic_publication"])


class ConfigLoaderTests(unittest.TestCase):
    def test_fallback_reads_comments_quotes_lists_and_url_fragments(self):
        raw = '\n'.join(['project:', '  own_sources: ["https://example.com/a#part", "./one, two.md"] # list',
                          'voice:', '  forbidden:', '    - "слово # в строке" # comment',
                          'setup:', '  status: "draft" # comment'])
        cfg = _config._mini_yaml(raw)
        self.assertEqual(cfg["project"]["own_sources"], ["https://example.com/a#part", "./one, two.md"])
        self.assertEqual(cfg["voice"]["forbidden"], ["слово # в строке"])
        self.assertEqual(cfg["setup"]["status"], "draft")

    def test_explicit_missing_path_never_uses_another_profile(self):
        with tempfile.TemporaryDirectory() as root, patch("os.getcwd", return_value=root):
            scoped = Path(root) / ".statejnik"
            scoped.mkdir()
            (scoped / "config.yaml").write_text("setup:\n  status: ready\n")
            self.assertIsNone(_config.find_config(str(Path(root) / "missing.yaml")))
            self.assertEqual(_config.find_config(), str(scoped / "config.yaml"))

    def test_unrelated_root_config_is_ignored_but_legacy_is_found(self):
        with tempfile.TemporaryDirectory() as root, patch("os.getcwd", return_value=root):
            target = Path(root) / "config.yaml"
            target.write_text("server:\n  port: 4000\n")
            self.assertIsNone(_config.find_config())
            target.write_text("audience:\n  profile: Reader\nvoice:\n  source: ''\n")
            self.assertEqual(_config.find_config(), str(target))


if __name__ == "__main__":
    unittest.main()
