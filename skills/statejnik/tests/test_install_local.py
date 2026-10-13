"""Observable clean/update installs; no real client home or external providers."""
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
SPEC = importlib.util.spec_from_file_location("statejnik_install_local", ROOT / "tools/install-local.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class LocalInstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name).resolve()
        self.source = self.base / "source"
        shutil.copytree(ROOT, self.source, ignore=shutil.ignore_patterns("node_modules", "__pycache__", "*.pyc"))
        (self.source / "LICENSE.txt").write_text("Лицензия на использование «Статейник»\n\nВерсия: 2.0.1\nВыдано: Fixture Recipient <fixture@example.invalid>\nДата: 2026-10-06T00:00:00.000Z\nTracking ID: FIXTURE-LOCAL-ONLY\n")
        self.project = self.base / "project"
        self.project.mkdir()
        self.destination = self.base / "skills/statejnik"

    def tearDown(self):
        self.tmp.cleanup()

    def run_install(self):
        return MODULE.install(self.source, self.project, self.destination)

    def old_skill(self):
        self.destination.mkdir(parents=True)
        (self.destination / "SKILL.md").write_text("---\nname: statejnik\n---\nOld recipient skill\n")
        (self.destination / "notes.txt").write_text("Recipient custom material\n")

    def test_clean_install_flat_skill_and_draft_defaults(self):
        result = self.run_install()
        self.assertTrue((self.destination / "SKILL.md").is_file())
        self.assertFalse((self.destination / "statejnik").exists())
        self.assertEqual((self.destination / "LICENSE.txt").read_bytes(), (self.source / "LICENSE.txt").read_bytes())
        cfg = MODULE.load_config(str(self.project / ".statejnik/config.yaml"))
        self.assertEqual(cfg["setup"]["status"], "draft")
        self.assertEqual(cfg["cms"]["adapter"], "manual")
        self.assertEqual(cfg["publishing"]["mode"], "manual")
        self.assertFalse(cfg["telegram"]["enabled"])
        self.assertFalse(cfg["video"]["enabled"])
        self.assertFalse(cfg["image"]["enabled"])
        self.assertFalse(result["autopilot_finished"])
        self.assertFalse(result["dependencies_verified"])

    def test_upgrade_preserves_config_bytes_and_entire_old_skill(self):
        self.old_skill()
        config = self.project / ".statejnik/config.yaml"
        config.parent.mkdir()
        answers = b'audience:\n  profile: "known reader"\nvoice:\n  source: "voice-samples"\n'
        config.write_bytes(answers)
        before = MODULE.tree_digest(self.destination)
        result = self.run_install()
        backup = Path(result["backup_path"])
        self.assertEqual(config.read_bytes(), answers)
        self.assertEqual((backup / "config.yaml").read_bytes(), answers)
        self.assertEqual(MODULE.tree_digest(backup / "skill"), before)
        self.assertTrue(result["existing_answers_preserved"])
        self.assertFalse((self.destination / "notes.txt").exists())

    def test_migrates_only_recognized_legacy_answers(self):
        self.old_skill()
        answers = b'audience:\n  profile: "known legacy reader"\nvoice:\n  source: "samples"\n'
        (self.destination / "config.yaml").write_bytes(answers)
        foreign = self.project / "config.yaml"
        foreign.write_text('application:\n  mode: "production"\n')
        result = self.run_install()
        self.assertEqual((self.project / ".statejnik/config.yaml").read_bytes(), answers)
        self.assertEqual(foreign.read_text(), 'application:\n  mode: "production"\n')
        self.assertTrue(result["legacy_config_source"].endswith("skill/config.yaml"))

    def test_conflicting_legacy_settings_stop_before_replacement(self):
        self.old_skill()
        (self.destination / "config.yaml").write_text('audience:\n  profile: "old"\nvoice:\n  source: "old"\n')
        (self.project / "config.yaml").write_text('audience:\n  profile: "project"\nvoice:\n  source: "project"\n')
        before = MODULE.tree_digest(self.destination)
        with self.assertRaisesRegex(ValueError, "different legacy"):
            self.run_install()
        self.assertEqual(MODULE.tree_digest(self.destination), before)
        self.assertFalse((self.project / ".statejnik").exists())

    def test_changed_package_file_stops_without_losing_old_skill(self):
        self.old_skill()
        before = MODULE.tree_digest(self.destination)
        (self.source / "SKILL.md").write_text("Changed package")
        with self.assertRaises(ValueError):
            self.run_install()
        self.assertEqual(MODULE.tree_digest(self.destination), before)

    def test_unresolved_or_missing_personal_license_stops(self):
        (self.source / "LICENSE.txt").write_text("Issued to {{recipientName}}")
        with self.assertRaisesRegex(ValueError, "not resolved"):
            self.run_install()
        (self.source / "LICENSE.txt").unlink()
        with self.assertRaisesRegex(ValueError, "required"):
            self.run_install()
        self.assertFalse(self.destination.exists())

    def test_unlisted_private_material_is_not_installed(self):
        (self.source / ".env").write_text("FIXTURE_ONLY=not-a-real-secret\n")
        (self.source / "config.yaml").write_text("Unlisted source settings\n")
        self.run_install()
        self.assertFalse((self.destination / ".env").exists())
        self.assertFalse((self.destination / "config.yaml").exists())

    def test_license_for_old_version_cannot_install_new_package(self):
        (self.source / "LICENSE.txt").write_text("Лицензия\nВерсия: 2.0.0\nВыдано: Fixture Recipient\n")
        with self.assertRaisesRegex(ValueError, "different package version"):
            self.run_install()
        self.assertFalse(self.destination.exists())

    def test_similar_semvers_or_body_mentions_do_not_authorize_this_version(self):
        for version in ("2.0.10", "12.0.1", "2.0.1-pre", "2.0.1+build"):
            with self.subTest(version=version):
                (self.source / "LICENSE.txt").write_text("Лицензия\nВерсия: " + version + "\nСправка: установщик проверяет 2.0.1\n")
                with self.assertRaisesRegex(ValueError, "different package version"):
                    self.run_install()
                self.assertFalse(self.destination.exists())

    def test_duplicate_license_version_fields_are_rejected(self):
        (self.source / "LICENSE.txt").write_text("Версия: 2.0.1\nВерсия: 2.0.10\n")
        with self.assertRaisesRegex(ValueError, "different package version"):
            self.run_install()
        self.assertFalse(self.destination.exists())

    def test_symlinked_source_file_is_rejected(self):
        real = self.base / "real-skill.md"
        shutil.copyfile(self.source / "SKILL.md", real)
        (self.source / "SKILL.md").unlink()
        (self.source / "SKILL.md").symlink_to(real)
        with self.assertRaisesRegex(ValueError, "symlinks"):
            self.run_install()
        self.assertFalse(self.destination.exists())

    def test_project_write_symlinks_are_rejected(self):
        self.old_skill()
        before = MODULE.tree_digest(self.destination)
        outside = self.base / "outside"
        outside.mkdir()
        marker = outside / "marker"
        marker.write_text("Unchanged outside fixture")
        scoped = self.project / ".statejnik"
        for name in ("scope", "config.yaml", "install-backups", "install-receipt.json"):
            with self.subTest(name=name):
                if scoped.exists():
                    shutil.rmtree(scoped)
                if name == "scope":
                    scoped.symlink_to(outside, target_is_directory=True)
                else:
                    scoped.mkdir()
                    (scoped / name).symlink_to(outside if name == "install-backups" else marker)
                with self.assertRaisesRegex(ValueError, "symlinks"):
                    self.run_install()
                self.assertEqual(marker.read_text(), "Unchanged outside fixture")
                self.assertEqual(MODULE.tree_digest(self.destination), before)
                if scoped.is_symlink():
                    scoped.unlink()

    def test_failed_new_directory_rename_restores_old_skill(self):
        self.old_skill()
        before = MODULE.tree_digest(self.destination)
        original_rename = Path.rename

        def fail_staging(path, target):
            if path.name.startswith(".statejnik-install-"):
                raise OSError("Simulated staging rename failure")
            return original_rename(path, target)

        with patch.object(Path, "rename", fail_staging):
            with self.assertRaisesRegex(OSError, "Simulated"):
                self.run_install()
        self.assertEqual(MODULE.tree_digest(self.destination), before)
        self.assertFalse((self.project / ".statejnik/config.yaml").exists())

    def test_failed_config_creation_restores_old_skill(self):
        self.old_skill()
        before = MODULE.tree_digest(self.destination)
        original_open = Path.open
        config = self.project / ".statejnik/config.yaml"

        def fail_config(path, *args, **kwargs):
            if path == config and args and args[0] == "xb":
                raise OSError("Simulated config creation failure")
            return original_open(path, *args, **kwargs)

        with patch.object(Path, "open", fail_config):
            with self.assertRaisesRegex(OSError, "Simulated"):
                self.run_install()
        self.assertEqual(MODULE.tree_digest(self.destination), before)
        self.assertFalse(config.exists())

    def test_profile_parent_symlink_resolves_physical_destination(self):
        real_parent = self.base / "physical-skills"
        real_parent.mkdir()
        profile = self.base / "profile-skills"
        profile.symlink_to(real_parent, target_is_directory=True)
        self.destination = profile / "statejnik"
        result = self.run_install()
        self.assertEqual(result["skill_path"], str(real_parent / "statejnik"))
        self.assertTrue((real_parent / "statejnik/SKILL.md").is_file())


if __name__ == "__main__":
    unittest.main()
