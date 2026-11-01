"""Regressions for defects met in the first real staged FMCG study (anonymized shapes, synthetic values)."""
import datetime as dt
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import instagram
import media
import research
from fixture_support import approved
from test_instagram import social_plan, post, profile_payload, factory

NEW = int(dt.datetime(2026, 9, 1, tzinfo=dt.timezone.utc).timestamp())
OLD = int(dt.datetime(2026, 2, 1, tzinfo=dt.timezone.utc).timestamp())


def v2_page(items, token):
    # instagram_v2.fetch_user_posts nests items under data.data and pages with pagination_token.
    return {"code": 200, "data": {"data": {"items": items}, "pagination_token": token}}


def dated(code, stamp, **extra):
    node = post(code, str(abs(hash(code)) % 10**6)); node["taken_at_timestamp"] = stamp; node.update(extra)
    return node


class FieldRegressions(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.project = Path(self.temp.name)
        self.p = social_plan(); self.p["period"].update(start_date="2026-05-01", end_date="2026-10-31")
        self.p["competitors"][0]["modules"]["social"].update(max_pages=5, max_posts=50, max_comments=6, max_comments_per_post=2)
        approved(self.project, self.p); self.calls = []
    def tearDown(self): self.temp.cleanup()

    def backend(self, pages, comments=None):
        def handler(request):
            import httpx
            self.calls.append(request.url.path)
            if request.url.path.endswith("fetch_user_info_by_username_v2"): return httpx.Response(200, json=profile_payload(items=[]))
            if request.url.path.endswith("fetch_post_comments"): return httpx.Response(200, json={"code": 200, "data": {"data": {"items": comments}, "pagination_token": "more"}})
            return httpx.Response(200, json=pages[sum(c.endswith("fetch_user_posts") for c in self.calls) - 1])
        return factory(handler)

    def test_listing_stops_at_period_start_but_not_on_an_old_pinned_post(self):
        pages = [v2_page([dated("PINNEDOLD", OLD), dated("NEWA", NEW)], "p2"), v2_page([dated("NEWB", NEW), dated("OLDER", OLD)], "p3"), v2_page([dated("NEVER", OLD)], None)]
        result = instagram.collect(self.project, "fixture", "posts", sdk_factory=self.backend(pages))
        self.assertEqual(sum(c.endswith("fetch_user_posts") for c in self.calls), 2)  # page 3 is outside the period
        self.assertTrue(result["pagination_complete"]); self.assertIn("Period start reached", result["stop_reason"])
        self.assertEqual(set(instagram.summary(self.project, "fixture")["posts"]), {"NEWA", "NEWB"})

    def test_both_view_counters_are_kept_with_their_field_names(self):
        instagram.collect(self.project, "fixture", "posts", sdk_factory=self.backend([v2_page([dated("REEL", NEW, play_count=54800, ig_play_count=47000)], None)]))
        metrics = instagram.summary(self.project, "fixture")["posts"]["REEL"][-1]["metrics"]
        self.assertEqual((metrics["plays"]["value"], metrics["ig_plays"]["value"]), (54800, 47000))
        instagram.verify_index(self.project, "fixture")

    def test_comment_sample_is_spread_across_posts(self):
        instagram.collect(self.project, "fixture", "posts", sdk_factory=self.backend([v2_page([dated("NEWA", NEW)], None)]))
        comments = [{"id": str(80000 + i), "text": f"Вопрос {i}: где купить?"} for i in range(5)]
        result = instagram.collect(self.project, "fixture", "comments", media_id="NEWA", sdk_factory=self.backend([], comments))
        self.assertEqual(result["comments"], 2); self.assertIn("per-post", result["stop_reason"])

    def test_tag_only_comments_are_not_consumer_text(self):
        self.assertEqual(instagram.comment_signal("@a @b @c"), "tag_only")
        self.assertEqual(instagram.comment_signal("🔥🔥😍"), "emoji_or_symbols")
        self.assertEqual(instagram.comment_signal("Narxi qancha?"), "text")

    def test_expired_signed_cdn_link_is_refused_before_any_reservation(self):
        self.p["competitors"][0]["modules"]["creative"] = {"depth": "x", "sources": ["media"], "max_units": 2, "media_hosts": ["media.example.org"]}
        approved(self.project, self.p)
        expired = "https://media.example.org/fixture.mp4?oe=" + format(int(dt.datetime(2026, 1, 1).timestamp()), "X")
        node = post(); node["video_url"] = expired
        def handler(request):
            import httpx
            return httpx.Response(200, json=profile_payload(items=[node]))
        instagram.request(self.project, "fixture", "profile", {"username": "fixture_shop"}, sdk_factory=factory(handler))
        with self.assertRaisesRegex(ValueError, "expired"): media.download(self.project, "fixture", "UZ", "SYNTHONE", expired, source="instagram", transport=lambda *_: b"")
        self.assertFalse([r for r in research.ledger(self.project)["requests"].values() if r["source"] == "media"])

    def test_frame_schedule_scales_with_duration_within_the_approved_ceiling(self):
        self.assertEqual(len(media.frame_times(30, 3)), 3)
        self.assertEqual(len(media.frame_times(30, 40)), 16)  # every ~2 s
        self.assertEqual(len(media.frame_times(120, 40)), 40)
        self.assertEqual(media.frame_times(1.0, 40), [0.0, 0.375, 0.75])  # short clip: still start/middle/end, never empty


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Local ffmpeg required")
class VideoEvidence(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.project = Path(self.temp.name)
        p = social_plan(); p["competitors"][0]["modules"]["creative"] = {"depth": "x", "sources": ["media"], "max_units": 3, "media_hosts": ["media.example.org"], "max_frames": 10}
        approved(self.project, p)
        def handler(request):
            import httpx
            return httpx.Response(200, json=profile_payload())
        instagram.request(self.project, "fixture", "profile", {"username": "fixture_shop"}, sdk_factory=factory(handler))
        clip = self.project / "clip.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=green:s=96x64:d=8", "-f", "lavfi", "-i", "sine=frequency=500:duration=8", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-y", str(clip)], check=True, capture_output=True)
        self.row = media.download(self.project, "fixture", "UZ", "SYNTHONE", "https://media.example.org/fixture.mp4", source="instagram", transport=lambda *_: clip.read_bytes())
        self.key = next(k for k, r in research.ledger(self.project)["requests"].items() if r["source"] == "media")
        self.inspection = self.row["inspection"]
    def tearDown(self): self.temp.cleanup()

    def whisper(self, body):
        script = self.project / "whisper"; script.write_text("#!/bin/sh\n" + body); script.chmod(script.stat().st_mode | stat.S_IEXEC)
        (self.project / "model.bin").write_bytes(b"m")
        return {"KONKURENT_WHISPER_BIN": str(script), "KONKURENT_WHISPER_MODEL": str(self.project / "model.bin")}

    def test_more_frames_and_a_contact_sheet_that_counts_as_seeing_them_all(self):
        self.assertEqual(len(self.inspection["frame_evidence_ids"]), 5)
        sheet = self.inspection["sheet_evidence_id"]
        saved = media.review(self.project, self.key, {"evidence_ids": [sheet], "reviewed_by": "agent", "view_scope": "sampled_frames", "observations": ["Зелёный фон"]})
        covered = media.verified_review(self.project, self.key)["covered_evidence_ids"]
        self.assertTrue(set(self.inspection["frame_evidence_ids"]) <= set(covered))
        with self.assertRaises(ValueError): media.review(self.project, self.key, {"evidence_ids": self.inspection["frame_evidence_ids"][:2], "reviewed_by": "agent", "view_scope": "sampled_frames", "observations": ["x"]})

    def test_speech_claims_need_a_local_transcript_with_explicit_language(self):
        env = self.whisper("out=''; while [ $# -gt 0 ]; do [ \"$1\" = -of ] && out=$2; shift; done\nprintf 'Mazali va foydali' > \"$out.txt\"\n")
        old = dict(os.environ); os.environ.update(env)
        try:
            with self.assertRaisesRegex(ValueError, "language"): media.transcribe(self.project, self.key, "")
            with self.assertRaises(ValueError): media.review(self.project, self.key, {"evidence_ids": self.inspection["frame_evidence_ids"], "reviewed_by": "agent", "view_scope": "sampled_frames", "observations": ["x"], "audio_claims": ["говорит «вкусно»"]})
            transcript = media.transcribe(self.project, self.key, "uz")
            self.assertEqual(transcript["status"], "asr_approximate")
            media.review(self.project, self.key, {"evidence_ids": self.inspection["frame_evidence_ids"], "reviewed_by": "agent", "view_scope": "sampled_frames", "observations": ["x"], "audio_claims": ["«Mazali»"], "audio_scope": "asr_transcript", "audio_evidence_ids": [transcript["evidence_id"]]})
            audio = Path(self.temp.name) / ".recon" / self.inspection["audio_path"]
            audio.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "audio changed"): media.verified_review(self.project, self.key)
        finally: os.environ.clear(); os.environ.update(old)

    def test_missing_local_asr_is_reported_not_faked(self):
        old = dict(os.environ); os.environ["KONKURENT_WHISPER_BIN"] = str(self.project / "absent"); os.environ.pop("KONKURENT_WHISPER_MODEL", None)
        try:
            with self.assertRaisesRegex(ValueError, "Local whisper"): media.transcribe(self.project, self.key, "uz")
        finally: os.environ.clear(); os.environ.update(old)


if __name__ == "__main__": unittest.main()
