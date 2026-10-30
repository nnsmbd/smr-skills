"""Credential checks use only synthetic tokens and isolated private files."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import credentials

class Credentials(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/'private/credentials.env'
        self.env=patch.dict(os.environ,{'RECON_CREDENTIALS_FILE':str(self.path)},clear=True);self.env.start()
    def tearDown(self):self.env.stop();self.temp.cleanup()
    def test_private_roundtrip_and_status_never_exposes_values(self):
        credentials.set_key('scrapecreators','synthetic-scrape-secret')
        credentials.set_key('tikhub','synthetic-tikhub-secret')
        self.assertEqual(credentials.get_key('scrapecreators'),'synthetic-scrape-secret')
        self.assertEqual(credentials.get_key('tikhub'),'synthetic-tikhub-secret')
        self.assertNotIn('synthetic-',str(credentials.key_status('scrapecreators')))
        self.assertEqual(self.path.stat().st_mode & 0o777,0o600)
        self.assertEqual(self.path.parent.stat().st_mode & 0o777,0o700)
    def test_environment_takes_precedence_and_old_name_is_supported(self):
        credentials.set_key('scrapecreators','synthetic-file-secret')
        with patch.dict(os.environ,{'SCRAPECREATORS_API_KEY':'synthetic-env-secret'}):
            self.assertEqual(credentials.get_key('scrapecreators'),'synthetic-env-secret')
            self.assertEqual(credentials.key_status('scrapecreators')['source'],'environment')
    def test_missing_key_fails_without_printing_other_provider(self):
        credentials.set_key('scrapecreators','synthetic-file-secret')
        with self.assertRaises(ValueError) as ctx:credentials.get_key('tikhub')
        self.assertNotIn('synthetic-',str(ctx.exception))
    def test_world_readable_file_is_rejected(self):
        credentials.set_key('scrapecreators','synthetic-file-secret');self.path.chmod(0o644)
        with self.assertRaises(ValueError):credentials.get_key('scrapecreators')
    def test_symlinks_are_rejected(self):
        credentials.set_key('scrapecreators','synthetic-file-secret')
        other=self.path.parent/'link.env';other.symlink_to(self.path)
        with self.assertRaises(ValueError):credentials.read_private(other)
    def test_parser_never_executes_shell_substitution(self):
        marker=self.path.parent/'should-not-exist'
        value='$(touch '+str(marker)+')'
        self.path.parent.mkdir();self.path.write_text('RECON_TIKHUB_API_KEY='+__import__('shlex').quote(value)+'\n');self.path.chmod(0o600)
        self.assertEqual(credentials.get_key('tikhub'),value)
        self.assertFalse(marker.exists())
    def test_duplicate_variables_and_invalid_lines_are_rejected(self):
        self.path.parent.mkdir();self.path.write_text('RECON_TIKHUB_API_KEY=a\nRECON_TIKHUB_API_KEY=b\n');self.path.chmod(0o600)
        with self.assertRaises(ValueError):credentials.read_private(self.path)
        self.path.write_text('execute this shell command\n')
        with self.assertRaises(ValueError):credentials.read_private(self.path)

    def test_default_tikhub_file_is_separate_and_loaded_without_environment(self):
        with patch.dict(os.environ,{},clear=True), patch.object(credentials.Path,'home',return_value=Path(self.temp.name)):
            credentials.set_key('scrapecreators','synthetic-scrape-default')
            credentials.set_key('tikhub','synthetic-tikhub-default')
            self.assertEqual(credentials.get_key('scrapecreators'),'synthetic-scrape-default')
            self.assertEqual(credentials.get_key('tikhub'),'synthetic-tikhub-default')
            self.assertEqual(Path(credentials.key_status('tikhub')['source']).name,'tikhub.env')
            self.assertNotIn('synthetic-scrape-default',credentials.provider_paths('tikhub')[0].read_text())

    def test_empty_tikhub_template_keeps_compatibility_with_common_file(self):
        with patch.dict(os.environ,{},clear=True), patch.object(credentials.Path,'home',return_value=Path(self.temp.name)):
            common=credentials.credentials_path();common.parent.mkdir(parents=True)
            common.write_text('RECON_TIKHUB_API_KEY=synthetic-old-common\n');common.chmod(0o600)
            dedicated=credentials.provider_paths('tikhub')[0]
            dedicated.write_text('RECON_TIKHUB_API_KEY=\n');dedicated.chmod(0o600)
            self.assertEqual(credentials.get_key('tikhub'),'synthetic-old-common')

if __name__=='__main__':unittest.main()
