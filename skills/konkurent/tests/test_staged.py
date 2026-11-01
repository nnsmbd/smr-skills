"""Staged study regression modelled on the first real FMCG run: one study id per brand, a stop after every stage,
evidence carried from earlier stages into one checked final report. Synthetic data, official SDK with mock transport."""
import copy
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
import ads
import core
import instagram
import media
import report
import research
from fixture_support import plan, prepare_business, ad, ads_page

STAMP = int(dt.datetime(2026, 9, 1, tzinfo=dt.timezone.utc).timestamp())
OLD = int(dt.datetime(2026, 3, 1, tzinfo=dt.timezone.utc).timestamp())
FFMPEG = shutil.which("ffmpeg") and shutil.which("ffprobe")


def social(**extra):
    return {"depth": "все публикации периода, комментарии к выбранным", "sources": ["tikhub"], "max_units": 20, "operations": ["profile", "posts", "comments", "details"], "max_pages": 4, "page_size": 12, "max_posts": 200, "max_comments": 50, "max_comments_per_post": 20, "comment_sort": "popular", **extra}


def ads_module():
    return {"depth": "вся активная выдача", "sources": ["scrapecreators"], "max_units": 6, "max_pages": 3, "operations": ["company_ads"]}


def company(cid, name, role, page_id, handle=None, priority="key"):
    c = {"id": cid, "name": name, "type": research.ROLES[role], "role": role, "reason": "Учебный выбор", "identity": {"confidence": "confirmed", "verification_ref": "synthetic", "urls": [f"https://{cid}.example.org/"], "page_id": page_id}, "targets": [], "modules": {"ads": ads_module()}}
    if handle: c["identity"]["instagram_username"] = handle; c["modules"]["social"] = social()
    if role != "own": c["relevance"] = {"priority": priority, "why": "Та же полка и цена", "product_fit": "Батончик 40–60 г, протеиновый"}
    return c


def stage_plan(number, collect, operations=None):
    p = plan(); p["id"] = "bar-study"; p["period"] = {"label": "01.05–31.10.2026", "start_date": "2026-05-01", "end_date": "2026-10-31"}
    p["budget"].update(expected_usd="0.020", max_usd="0.100")
    p["sources"]["tikhub"] = {"docs_checked_at": dt.datetime.now(dt.timezone.utc).date().isoformat(), "docs_url": "https://github.com/TikHub/TikHub-API-Python-SDK", "sdk_version": "2.2.0", "max_request_usd": {op: "0.001" for op in instagram.METHODS}}
    own = company("own-bar", "Наш батончик", "own", "10001", "own_bar")
    competitors = [own]
    if number >= 3:
        direct = company("direct-bar", "Прямой батончик", "direct", "20002", "direct_bar")
        direct["modules"]["creative"] = {"depth": "все креативы объявлений и все видео", "sources": ["media"], "max_units": 10, "media_hosts": ["media.example.org"], "max_bytes": 5_000_000, "max_frames": 8}
        competitors += [direct, company("foreign-bar", "Зарубежный батончик", "foreign", "30003", priority="reference")]
    p["competitors"] = competitors
    p["stage"] = {"number": number, "collect": collect, **({"operations": operations} if operations else {})}
    return p


def post(code, owner, stamp=STAMP, caption="Без сахара, 20 г белка", video=True):
    return {"id": "3" + str(abs(hash(code)) % 10**6), "shortcode": code, "__typename": "GraphVideo" if video else "GraphImage", "is_video": video, "owner": {"username": owner, "id": "7" + owner[:3].encode().hex()}, "taken_at_timestamp": stamp,
            "edge_media_to_caption": {"edges": [{"node": {"text": caption}}]}, "edge_liked_by": {"count": 40}, "edge_media_to_comment": {"count": 3}, "play_count": 1150, "ig_play_count": 1000, "video_url": f"https://media.example.org/{code}.mp4", "display_url": f"https://media.example.org/{code}.png"}


def tikhub(handle, posts, comments=None):
    def handler(request):
        import httpx
        path, params = request.url.path, dict(request.url.params)
        if path.endswith("fetch_user_info_by_username_v2"):
            return httpx.Response(200, json={"code": 200, "data": {"username": handle, "id": "7" + handle[:3].encode().hex(), "full_name": handle, "edge_followed_by": {"count": 900}, "edge_owner_to_timeline_media": {"count": 40, "edges": []}}})
        if path.endswith("fetch_user_posts"):
            return httpx.Response(200, json={"code": 200, "data": {"data": {"items": posts}, "pagination_token": "older"}})
        return httpx.Response(200, json={"code": 200, "data": {"data": {"items": comments or []}, "pagination_token": None}})
    def build():
        import httpx
        from tikhub import TikHub
        return TikHub(api_key="synthetic-not-real-token", max_retries=0, parse_response=False, transport=httpx.MockTransport(handler))
    return build


class Staged(unittest.TestCase):
    """Stage gates: proposals, requests and acceptance."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.project = Path(self.temp.name)
        prepare_business(self.project, stage_plan(2, ["ads", "social"]))
    def tearDown(self): self.temp.cleanup()

    def approve(self, p):
        record = research.propose(self.project, p)
        research.approve(self.project, record["version"], record["digest"], "Synthetic owner", "fixture-decision")
        return record

    def close_stage(self, text="Сделано и найдено"):
        receipt, _ = research.checkpoint(self.project, text)
        return research.accept_stage(self.project, receipt["stage"], receipt["summary_sha256"], "Synthetic owner", "fixture-stage-ok")

    def test_first_stage_must_be_two_and_stages_cannot_be_skipped(self):
        with self.assertRaises(ValueError): research.propose(self.project, stage_plan(4, ["ads"]))
        self.approve(stage_plan(2, ["ads", "social"]))
        with self.assertRaises(ValueError): research.propose(self.project, stage_plan(3, ["social"]))  # stage 2 not reported/accepted
        self.close_stage()
        with self.assertRaises(ValueError): research.propose(self.project, stage_plan(4, ["ads"]))  # skips stage 3
        skipping = stage_plan(4, ["ads"]); skipping["stage"]["skipped"] = [{"number": 3, "reason": "Конкуренты утверждены владельцем заранее"}]
        self.assertEqual(self.approve(skipping)["plan"]["stage"]["number"], 4)

    def test_stage_two_studies_only_our_brand_and_every_competitor_is_explained(self):
        early = stage_plan(3, ["ads"]); early["stage"]["number"] = 2
        with self.assertRaises(ValueError): research.propose(self.project, early)
        unexplained = stage_plan(3, ["social"]); unexplained["competitors"][1].pop("relevance")
        with self.assertRaises(ValueError): research.validate_plan(unexplained)
        no_own = stage_plan(3, ["social"]); no_own["competitors"][0]["role"] = "direct"; no_own["competitors"][0]["relevance"] = {"priority": "key", "why": "x", "product_fit": "y"}
        with self.assertRaises(ValueError): research.validate_plan(no_own)

    def test_requests_outside_the_stage_are_blocked_before_any_call(self):
        self.approve(stage_plan(2, ["social"]))
        calls = []
        result = ads.collect(self.project, "own-bar", "UZ", transport=lambda *_: calls.append(1) or (200, ads_page([ad(page_id="10001")])))
        self.assertFalse(calls); self.assertFalse(result["pagination_complete"]); self.assertIn("does not collect ads", result["stop_reason"])
        self.assertFalse(research.ledger(self.project)["requests"])

    def test_checkpoint_stops_requests_until_owner_accepts_current_report(self):
        self.approve(stage_plan(2, ["ads", "social"]))
        ads.collect(self.project, "own-bar", "UZ", transport=lambda *_: (200, ads_page([ad(identifier="100011", page_id="10001")])))
        receipt, text = research.checkpoint(self.project, "## Сделано\nСобрана реклама нашего бренда.")
        self.assertIn("Запросов: 1, успешно: 1", text); self.assertIn("заблокированы до решения владельца", text)
        with self.assertRaises(ValueError): instagram.request(self.project, "own-bar", "profile", {"username": "own_bar"}, sdk_factory=tikhub("own_bar", []))
        with self.assertRaises(ValueError): research.accept_stage(self.project, 2, "0" * 64, "Synthetic owner", "stale")
        core.confined(self.project, receipt["report_path"]).write_text("подменённый отчёт")
        with self.assertRaises(ValueError): research.accept_stage(self.project, 2, receipt["summary_sha256"], "Synthetic owner", "changed")
        receipt, _ = research.checkpoint(self.project, "## Сделано\nСобрана реклама нашего бренда.")
        research.accept_stage(self.project, 2, receipt["summary_sha256"], "Synthetic owner", "fixture-stage-ok")
        with self.assertRaises(ValueError): research.checkpoint(self.project, "ещё раз")
        self.assertEqual(self.approve(stage_plan(3, ["social"], {"social": ["profile"]}))["plan"]["stage"]["number"], 3)

    def test_stage_operations_narrow_a_module(self):
        self.approve(stage_plan(2, ["ads", "social"])); self.close_stage()
        self.approve(stage_plan(3, ["social"], {"social": ["profile"]}))
        instagram.request(self.project, "direct-bar", "profile", {"username": "direct_bar"}, sdk_factory=tikhub("direct_bar", []))
        result = instagram.collect(self.project, "direct-bar", "posts", sdk_factory=tikhub("direct_bar", [post("DPOST1", "direct_bar")]))
        self.assertIn("allows only profile", result["stop_reason"]); self.assertEqual(result["posts"], 0)

    def test_failed_requests_are_listed_in_the_stage_report(self):
        self.approve(stage_plan(2, ["ads", "social"]))
        def broken(request):
            import httpx
            return httpx.Response(400, json={"code": 400, "message": "provider error"})
        def build():
            import httpx
            from tikhub import TikHub
            return TikHub(api_key="synthetic-not-real-token", max_retries=0, parse_response=False, transport=httpx.MockTransport(broken))
        with self.assertRaises(ValueError) as stopped: instagram.request(self.project, "own-bar", "profile", {"username": "own_bar"}, sdk_factory=build)
        self.assertIn("HTTP 400", str(stopped.exception))
        _, text = research.checkpoint(self.project, "## Сделано\nПопытка профиля.")
        self.assertIn("Ошибка: own-bar / social / tikhub", text); self.assertIn("HTTP 400", text)


@unittest.skipUnless(FFMPEG, "Local ffmpeg required for the video part of the control scenario")
class ControlScenario(unittest.TestCase):
    """Stages 2→6 end to end, then the final report must prove every required block."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.project = Path(self.temp.name)
        prepare_business(self.project, stage_plan(2, ["ads", "social"]))
        self.whisper = self.project / "fake-whisper"
        self.whisper.write_text("#!/bin/sh\n# Writes a transcript only when the language was set explicitly.\nout=''; lang=''\nwhile [ $# -gt 0 ]; do case $1 in -of) out=$2; shift;; -l) lang=$2; shift;; esac; shift; done\n[ \"$lang\" = uz ] && printf 'Shakarsiz, yigirma gramm oqsil' > \"$out.txt\"\n")
        self.whisper.chmod(self.whisper.stat().st_mode | stat.S_IEXEC)
        (self.project / "model.bin").write_bytes(b"synthetic")
        self.env = {"KONKURENT_WHISPER_BIN": str(self.whisper), "KONKURENT_WHISPER_MODEL": str(self.project / "model.bin")}
        self.run_stages()
    def tearDown(self): self.temp.cleanup()

    def stage(self, number, collect, operations=None, summary="Сделано, найдено, проблемы, что дальше"):
        record = research.propose(self.project, stage_plan(number, collect, operations))
        research.approve(self.project, record["version"], record["digest"], "Synthetic owner", f"fixture-stage-{number}-plan")
        return record

    def accept(self):
        receipt, _ = research.checkpoint(self.project, "## Сделано\nУчебный этап.")
        research.accept_stage(self.project, receipt["stage"], receipt["summary_sha256"], "Synthetic owner", f"fixture-stage-{receipt['stage']}-ok")

    def run_stages(self):
        ev = {}
        self.stage(2, ["ads", "social"])
        ads.collect(self.project, "own-bar", "UZ", transport=lambda *_: (200, ads_page([ad(identifier="100011", page_id="10001", body="Протеиновый батончик без сахара")])))
        instagram.collect(self.project, "own-bar", "posts", sdk_factory=tikhub("own_bar", [post("OWN1", "own_bar", caption="Перекус после спорта", video=False), post("OWNOLD", "own_bar", stamp=OLD)]))
        self.accept()
        self.stage(3, ["social"], {"social": ["profile"]})
        instagram.request(self.project, "direct-bar", "profile", {"username": "direct_bar"}, sdk_factory=tikhub("direct_bar", []))
        self.accept()
        self.stage(4, ["ads", "creative"])
        ads.collect(self.project, "direct-bar", "UZ", transport=lambda *_: (200, ads_page([ad(identifier="200021", page_id="20002", body="Без сахара. 20 г белка"), ad(identifier="200022", page_id="20002", body="Без сахара — вкус как десерт"), ad(identifier="200023", page_id="20002", body="Скидка 20% в Telegram")], count=3)))
        ads.collect(self.project, "foreign-bar", "UZ", transport=lambda *_: (200, ads_page([], count=0)))
        import io
        from PIL import Image
        png = io.BytesIO(); Image.new("RGB", (40, 30), "yellow").save(png, format="PNG")
        self.ad_media = {}
        for ad_id in ("200021", "200022", "200023"):  # every ad creative is reviewed, not a sample
            row = media.download(self.project, "direct-bar", "UZ", ad_id, "https://media.example.org/image.jpg?expires=fixture", transport=lambda *_: png.getvalue())
            key = next(k for k, r in research.ledger(self.project)["requests"].items() if r["source"] == "media" and r.get("asset_id") == ad_id)
            media.review(self.project, key, {"evidence_ids": [row["inspection"]["image_evidence_id"]], "reviewed_by": "agent", "view_scope": "image", "observations": ["Жёлтый фон, продукт по центру"]})
            self.ad_media[ad_id] = (key, row["inspection"]["image_evidence_id"])
        self.accept()
        self.stage(5, ["social", "creative"])
        instagram.collect(self.project, "direct-bar", "posts", sdk_factory=tikhub("direct_bar", [post("DPOST1", "direct_bar"), post("DPOST2", "direct_bar", caption="Розыгрыш: отметь друга", video=False), post("DOLD", "direct_bar", stamp=OLD)]))
        comments = [{"id": "80001", "text": "Narxi qancha? Qayerda sotiladi?", "comment_like_count": 5}, {"id": "80002", "text": "@friend1 @friend2"}]
        instagram.collect(self.project, "direct-bar", "comments", media_id="DPOST1", sdk_factory=tikhub("direct_bar", [], comments))
        clip = self.project / "clip.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=orange:s=96x64:d=6", "-f", "lavfi", "-i", "sine=frequency=330:duration=6", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-y", str(clip)], check=True, capture_output=True)
        row = media.download(self.project, "direct-bar", "UZ", "DPOST1", "https://media.example.org/DPOST1.mp4", source="instagram", transport=lambda *_: clip.read_bytes())
        self.media_key = next(k for k, r in research.ledger(self.project)["requests"].items() if r["source"] == "media" and r.get("asset_id") == "DPOST1")
        old = dict(os.environ); os.environ.update(self.env)
        try: self.transcript = media.transcribe(self.project, self.media_key, "uz")
        finally: os.environ.clear(); os.environ.update(old)
        inspection = research.ledger(self.project)["requests"][self.media_key]["inspection"]
        self.sheet = inspection["sheet_evidence_id"]
        os.environ.update(self.env)
        try: media.review(self.project, self.media_key, {"evidence_ids": [self.sheet], "reviewed_by": "agent", "view_scope": "sampled_frames", "observations": ["Оранжевый фон всё видео; продукт крупно"], "audio_claims": ["Озвучка: без сахара"], "audio_scope": "asr_transcript", "audio_evidence_ids": [self.transcript["evidence_id"]]})
        finally: os.environ.clear(); os.environ.update(old)
        self.accept()
        self.stage(6, [])

    def receipt(self, competitor, operation=None, source=None):
        rows = [r for r in research.ledger(self.project)["requests"].values() if r["competitor"] == competitor and r["status"] == "ok" and (operation is None or r["request"].get("operation") == operation) and (source is None or r["source"] == source)]
        return rows[0]["evidence_id"]

    def finding(self, competitor, block, kind, anchors, **extra):
        return {"competitor": competitor, "block": block, "kind": kind, "title": f"{block}: учебный вывод", "observation": "Учебный факт", "interpretation": "Учебная интерпретация", "alternative": "Другое объяснение", "business_meaning": "Что это значит для нас", "confidence": "medium", "unknowns": ["Продажи неизвестны"], "anchors": anchors, "evidence_ids": sorted({a["evidence_id"] for a in anchors}), **extra}

    def analysis(self):
        own_ads, own_posts = self.receipt("own-bar", "company_ads"), self.receipt("own-bar", "posts")
        direct_ads, direct_profile = self.receipt("direct-bar", "company_ads"), self.receipt("direct-bar", "profile")
        direct_posts, direct_comments = self.receipt("direct-bar", "posts"), self.receipt("direct-bar", "comments")
        foreign_ads = self.receipt("foreign-bar", "company_ads")
        text = lambda eid, pointer, quote: {"evidence_id": eid, "pointer": pointer, "quote": quote}
        caption = "/data/data/items/0/edge_media_to_caption/edges/0/node/text"
        findings = [
            self.finding("own-bar", "own", "observation", [text(own_ads, "/results/0/snapshot/body/text", "без сахара")], ad_ids=["100011"]),
            self.finding("own-bar", "audience", "observation", [text(own_posts, caption, "после спорта")], post_codes=["OWN1"]),
            self.finding("own-bar", "own", "own_problem", [text(own_posts, caption, "Перекус")]),
            self.finding("direct-bar", "competitors", "observation", [text(direct_profile, "/data/username", "direct_bar")]),
            self.finding("direct-bar", "ads", "pattern", [text(direct_ads, "/results/0/snapshot/body/text", "Без сахара"), text(direct_ads, "/results/1/snapshot/body/text", "Без сахара")], sample={"matched": 2, "of": 3, "unit": "объявления"}, ad_ids=["200021", "200022"]),
            self.finding("foreign-bar", "ads", "observation", [text(foreign_ads, "/count", "0")], absence={"module": "ads", "country": "UZ"}),
            self.finding("direct-bar", "instagram", "observation", [text(direct_posts, caption, "20 г белка")], post_codes=["DPOST1"]),
            self.finding("direct-bar", "video", "observation", [{"kind": "visual", "request_key": self.media_key, "evidence_id": self.sheet, "detail": "Продукт крупно на оранжевом фоне", "view_scope": "sampled_frames"}, {"kind": "transcript", "request_key": self.media_key, "evidence_id": self.transcript["evidence_id"], "quote": "Shakarsiz"}]),
            self.finding("direct-bar", "consumers", "observation", [text(direct_comments, "/data/data/items/0/text", "Narxi qancha?")]),
            self.finding("direct-bar", "comparison", "opportunity", [text(direct_ads, "/results/2/snapshot/body/text", "Скидка 20%")]),
        ]
        coverage = [{"competitor": c, "module": m, "status": "observed", "detail": "Учебная выборка", "evidence_ids": [e]} for c, m, e in (("own-bar", "ads", own_ads), ("own-bar", "social", own_posts), ("direct-bar", "ads", direct_ads), ("direct-bar", "social", direct_posts), ("direct-bar", "creative", self.sheet), ("foreign-bar", "ads", foreign_ads))]
        samples = [{"competitor": "own-bar", "unit": "ads", "population": 1, "selected": 1, "reviewed": 1, "method": "вся выдача", "strata": ["все"]},
                   {"competitor": "own-bar", "unit": "posts", "population": 1, "selected": 1, "reviewed": 1, "method": "все публикации периода", "strata": ["все"]},
                   {"competitor": "direct-bar", "unit": "ads", "population": 3, "selected": 3, "reviewed": 3, "method": "вся выдача", "strata": ["все"]},
                   {"competitor": "direct-bar", "unit": "posts", "population": 2, "selected": 2, "reviewed": 2, "method": "все публикации периода", "strata": ["видео", "фото"]},
                   {"competitor": "direct-bar", "unit": "comments", "population": 2, "selected": 2, "reviewed": 2, "method": "popular", "strata": ["текст", "отметки"]},
                   {"competitor": "direct-bar", "unit": "videos", "population": 1, "selected": 1, "reviewed": 1, "method": "все видео периода", "strata": ["все"]},
                   {"competitor": "direct-bar", "unit": "creatives", "population": 3, "selected": 3, "reviewed": 3, "method": "креативы всех объявлений", "strata": ["все"]},
                   {"competitor": "foreign-bar", "unit": "ads", "population": 0, "selected": 0, "reviewed": 0, "method": "вся выдача", "strata": ["все"]}]
        return {"schema_version": 3, "coverage": coverage, "findings": findings, "samples": samples, "hypotheses": [], "limitations": ["Учебная выборка; продажи конкурентов неизвестны"]}

    def build(self, analysis=None):
        old = dict(os.environ); os.environ.update(self.env)
        try: return report.build(self.project, analysis or self.analysis())
        finally: os.environ.clear(); os.environ.update(old)

    def test_full_staged_study_yields_one_complete_checked_report(self):
        path = self.build()
        text = path.read_text()
        self.assertEqual(path.parent.name, "bar-study")
        self.assertIn("Статус: полное исследование", text)
        for heading in ("## Этапы исследования", "## Кого и зачем исследовали", "## Охват материалов", "## Проверенность блоков", "## Подтверждённые паттерны", "## Проблемы нашего бренда", "## Возможности", "**Альтернативное объяснение.**", "Встречается: 2 из 3", "автоматическая расшифровка, приблизительно", "ig_play_count", "только отметки друзей 1"):
            self.assertIn(heading, text)
        self.assertNotIn("OWNOLD", text); self.assertNotIn("DOLD", text)  # outside the approved period
        self.assertNotIn("Импорт прежнего формата", text)  # schema 3 anchors are checked; no legacy warning
        record = core.read_json(core.confined(self.project, "reports/index.json"))["reports/bar-study/REPORT.md"]
        self.assertTrue(record["research_complete"]); self.assertEqual(record["stage"], 6)
        self.assertEqual(set(record["blocks"]), {"own", "audience", "competitors", "ads", "instagram", "consumers", "video", "comparison"})
        core.verify_report(self.project, path)

    def test_missing_block_or_gap_keeps_the_report_partial(self):
        a = self.analysis(); a["findings"] = [f for f in a["findings"] if f["block"] != "video"]
        text = self.build(a).read_text()
        self.assertIn("частичное исследование", text); self.assertIn("«Видео» без подтверждённого вывода", text)
        self.assertFalse(core.read_json(core.confined(self.project, "reports/index.json"))["reports/bar-study/REPORT.md"]["research_complete"])
        a = self.analysis(); a["coverage"][4]["status"] = "partial"
        self.assertIn("неполный охват источников: 1", self.build(a).read_text())

    def test_claims_that_overreach_the_evidence_are_rejected(self):
        cases = []
        a = self.analysis(); a["findings"][4]["anchors"] = a["findings"][4]["anchors"][:1]; cases.append(a)  # pattern from one example
        a = self.analysis(); a["findings"][4]["sample"] = {"matched": 1, "of": 3, "unit": "объявления"}; cases.append(a)
        a = self.analysis(); a["findings"][8]["anchors"] = [{"evidence_id": self.receipt("direct-bar", "comments"), "pointer": "/data/data/items/1/text", "quote": "@friend1 @friend2"}]; a["findings"][8]["evidence_ids"] = [self.receipt("direct-bar", "comments")]; cases.append(a)  # giveaway tags as demand
        a = self.analysis(); a["findings"][8]["anchors"] = a["findings"][6]["anchors"]; a["findings"][8]["evidence_ids"] = a["findings"][6]["evidence_ids"]; cases.append(a)  # brand caption as consumer voice
        a = self.analysis(); a["findings"][7]["anchors"] = a["findings"][6]["anchors"]; a["findings"][7]["evidence_ids"] = a["findings"][6]["evidence_ids"]; cases.append(a)  # video claim without frames/transcript
        a = self.analysis(); a["findings"][0].pop("alternative"); cases.append(a)
        a = self.analysis(); a["findings"][3]["kind"] = "own_problem"; cases.append(a)  # competitor fact labelled as our problem
        a = self.analysis(); a["findings"][4]["sales_verified"] = True; cases.append(a)
        a = self.analysis(); a["samples"][3]["selected"] = 50; a["samples"][3]["population"] = 50; cases.append(a)  # more posts than collected
        a = self.analysis(); a["samples"].pop(); cases.append(a)  # unexplained sample
        a = self.analysis(); a["findings"][6]["post_codes"] = ["NOTCOLLECTED"]; cases.append(a)
        a = self.analysis(); a["findings"][7]["anchors"][1]["quote"] = "слов нет в расшифровке"; cases.append(a)
        for case in cases:
            with self.assertRaises((ValueError, KeyError)): self.build(case)

    def test_absence_needs_a_complete_error_free_collection(self):
        a = self.analysis(); a["findings"][5]["absence"] = {"module": "ads", "country": "KZ"}
        with self.assertRaisesRegex(ValueError, "approved GEO"): self.build(a)
        a = self.analysis(); a["findings"][4]["absence"] = {"module": "ads", "country": "UZ"}  # direct has ads
        with self.assertRaisesRegex(ValueError, "zero ads"): self.build(a)

    def test_errors_cannot_be_reported_as_observed_coverage(self):
        book = research.ledger(self.project)
        key = next(k for k, r in book["requests"].items() if r["competitor"] == "direct-bar" and r["module"] == "ads")
        book["requests"]["synthetic-failure"] = {**book["requests"][key], "status": "error", "error_type": "HTTPError"}
        core.write_json(core.confined(self.project, "research/ledger.json"), book)
        with self.assertRaisesRegex(ValueError, "failed requests; mark coverage partial"): self.build()
        a = self.analysis(); a["coverage"][2]["status"] = "partial"
        self.assertIn("запросов с ошибкой или без результата: 1", self.build(a).read_text())

    def test_evidence_from_earlier_stages_stays_bound_to_its_company(self):
        a = self.analysis(); f = a["findings"][4]
        own = self.receipt("own-bar", "company_ads")
        f["anchors"][1] = {"evidence_id": own, "pointer": "/results/0/snapshot/body/text", "quote": "без сахара"}; f["evidence_ids"].append(own)
        with self.assertRaises(ValueError): self.build(a)

    def test_required_blocks_come_from_the_plan_not_from_what_was_collected(self):
        # Instagram planned for the foreign reference but never collected: the report must show the gap.
        p = stage_plan(6, []); p["competitors"][2]["identity"]["instagram_username"] = "foreign_bar"; p["competitors"][2]["modules"]["social"] = social()
        record = research.propose(self.project, p); research.approve(self.project, record["version"], record["digest"], "Synthetic owner", "fixture-revision")
        a = self.analysis(); a["coverage"].append({"competitor": "foreign-bar", "module": "social", "status": "not_checked", "detail": "Не собрано"})
        text = self.build(a).read_text()
        self.assertIn("частичное исследование", text); self.assertIn("Зарубежный батончик: направление «social» в плане, но данных не собрано", text)

    def test_a_block_is_closed_only_by_evidence_of_its_kind(self):
        ads_anchor = self.analysis()["findings"][4]["anchors"][:1]
        key, image = self.ad_media["200021"]
        for index, anchors in ((6, ads_anchor), (8, ads_anchor), (7, [{"kind": "visual", "request_key": key, "evidence_id": image, "detail": "Жёлтый фон", "view_scope": "image"}])):
            a = self.analysis(); a["findings"][index]["anchors"] = anchors; a["findings"][index]["evidence_ids"] = sorted({x["evidence_id"] for x in anchors})
            with self.assertRaises(ValueError): self.build(a)  # Instagram from Ads, consumers from Ads, video from an image
        a = self.analysis(); a["findings"][4].update(kind="observation", anchors=self.analysis()["findings"][6]["anchors"], evidence_ids=self.analysis()["findings"][6]["evidence_ids"])
        with self.assertRaisesRegex(ValueError, "ads evidence"): self.build(a)

    def test_every_video_and_creative_is_accounted_for(self):
        a = self.analysis(); a["samples"][5].update(reviewed=0)
        text = self.build(a).read_text()
        self.assertIn("разобрано 0 из 1 (видео)", text); self.assertIn("частичное исследование", text)
        a = self.analysis(); a["samples"][5].update(population=30, selected=30, reviewed=1)  # agreed 30, reviewed only what exists in media reviews
        self.assertIn("разобрано 1 из 30 (видео)", self.build(a).read_text())
        a = self.analysis(); a["samples"][6].update(population=2, selected=2, reviewed=2)  # fewer creatives than ads collected
        with self.assertRaisesRegex(ValueError, "the tool collected 3"): self.build(a)
        a = self.analysis(); a["samples"][5].update(population=31, selected=31, reviewed=1, unavailable=30)
        with self.assertRaisesRegex(ValueError, "unavailable"): self.build(a)
        a["samples"][5]["unavailable_reason"] = "ссылки истекли"
        self.assertIn("полное исследование", self.build(a).read_text())


class Reopen(unittest.TestCase):
    """An accepted stage is never reopened by an ordinary new plan version."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.project = Path(self.temp.name)
        prepare_business(self.project, stage_plan(2, ["ads", "social"]))
        self.approve(stage_plan(2, ["ads", "social"]))
        ads.collect(self.project, "own-bar", "UZ", transport=lambda *_: (200, ads_page([ad(identifier="100011", page_id="10001")])))
        self.close()
    def tearDown(self): self.temp.cleanup()
    def approve(self, p):
        record = research.propose(self.project, p)
        research.approve(self.project, record["version"], record["digest"], "Synthetic owner", "fixture-decision")
    def close(self):
        receipt, _ = research.checkpoint(self.project, "## Сделано")
        return research.accept_stage(self.project, receipt["stage"], receipt["summary_sha256"], "Synthetic owner", "fixture-stage-ok")

    def test_accepted_stage_blocks_requests_and_ordinary_revisions(self):
        with self.assertRaisesRegex(ValueError, "Stage 2 is"): research.reserve(self.project, "own-bar", "ads", "scrapecreators", {"operation": "company_ads", "params": {"x": 1}}, 1)
        with self.assertRaisesRegex(ValueError, "accepted; propose the next stage or reopen"): research.propose(self.project, stage_plan(2, ["ads", "social"]))

    def test_explicit_reopen_is_approved_closed_and_accepted_again_before_the_next_stage(self):
        p = stage_plan(2, ["ads", "social"]); p["stage"]["reopen"] = {"reason": "Владелец попросил добавить второй GEO"}
        record = research.propose(self.project, p)
        self.assertIn("Повторное открытие уже принятого этапа 2", research.proposal_text(record))
        research.approve(self.project, record["version"], record["digest"], "Synthetic owner", "fixture-reopen")
        research.reserve(self.project, "own-bar", "ads", "scrapecreators", {"operation": "company_ads", "params": {"x": 2}}, 1)  # collection reopened
        with self.assertRaisesRegex(ValueError, "not accepted"): research.propose(self.project, stage_plan(3, ["social"], {"social": ["profile"]}))
        book = research.ledger(self.project)
        for row in book["requests"].values():
            if row["status"] == "pending": row.update(status="error", error_type="SyntheticStop")
        core.write_json(core.confined(self.project, "research/ledger.json"), book)
        self.close()
        self.assertTrue(list(core.confined(self.project, "research/stages/bar-study/history").glob("2-*.json")))
        self.approve(stage_plan(3, ["social"], {"social": ["profile"]}))

    def test_reopen_needs_a_reason_and_only_the_latest_accepted_stage(self):
        p = stage_plan(2, ["ads", "social"]); p["stage"]["reopen"] = {"reason": " "}
        with self.assertRaises(ValueError): research.propose(self.project, p)
        self.approve(stage_plan(3, ["social"], {"social": ["profile"]}))
        p = stage_plan(2, ["ads", "social"]); p["stage"]["reopen"] = {"reason": "назад"}
        with self.assertRaisesRegex(ValueError, "Only the latest accepted stage"): research.propose(self.project, p)
        p = stage_plan(3, ["social"]); p["stage"]["reopen"] = {"reason": "не принят"}
        with self.assertRaisesRegex(ValueError, "Only the latest accepted stage"): research.propose(self.project, p)


class QuickScan(unittest.TestCase):
    """A Quick Ads Scan without stages needs only the blocks of its own plan."""
    def test_quick_ads_scan_does_not_require_instagram_or_video(self):
        temp = tempfile.TemporaryDirectory(); project = Path(temp.name)
        try:
            p = plan(); p["mode"] = "quick"; p["competitors"][0]["modules"].pop("funnel")
            prepare_business(project, p); record = research.propose(project, p); research.approve(project, record["version"], record["digest"], "Synthetic owner", "fixture-quick")
            ads.collect(project, "fixture", "UZ", transport=lambda *_: (200, ads_page([ad(identifier="200021"), ad(identifier="200022")])))
            eid = next(r["evidence_id"] for r in research.ledger(project)["requests"].values())
            anchors = [{"evidence_id": eid, "pointer": f"/results/{i}/snapshot/body/text", "quote": "Состав набора"} for i in (0, 1)]
            analysis = {"schema_version": 3, "coverage": [{"competitor": "fixture", "module": "ads", "status": "observed", "detail": "Вся выдача", "evidence_ids": [eid]}],
                        "samples": [{"competitor": "fixture", "unit": "ads", "population": 2, "selected": 2, "reviewed": 2, "method": "вся выдача", "strata": ["все"]}],
                        "findings": [{"competitor": "fixture", "block": "ads", "kind": "pattern", "title": "Состав в каждом объявлении", "observation": "Факт.", "interpretation": "И.", "alternative": "А.", "business_meaning": "З.", "confidence": "medium", "unknowns": ["Продажи"], "anchors": anchors, "evidence_ids": [eid], "sample": {"matched": 2, "of": 2, "unit": "объявления"}}],
                        "hypotheses": [], "limitations": ["Только активная реклама"]}
            text = report.build(project, analysis).read_text()
            self.assertIn("Статус: полное исследование", text); self.assertIn("| Meta Ads |", text)
            self.assertNotIn("| Instagram |", text); self.assertNotIn("| Видео |", text); self.assertNotIn("Импорт прежнего формата", text)
        finally: temp.cleanup()


if __name__ == "__main__": unittest.main()
