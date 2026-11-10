"""smr-web adapter: conversion and push against a local 127.0.0.1 stub only."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import smr_web  # noqa: E402

SECRET = "sess-SECRET-1234567890"
FM = 'title: "Заголовок статьи"\ndescription: Описание статьи для сайта\ncategory: AI\n'


def draft(body="## Первый\n\nТекст раздела.\n", fm=FM, intro="Короткое вступление статьи.", h1="# Заголовок статьи"):
    parts = []
    if fm is not None:
        parts.append("---\n" + fm + "---\n")
    parts.append(h1 + "\n\n")
    if intro:
        parts.append(intro + "\n\n")
    parts.append(body)
    return "".join(parts)


def errs(text, slug="my-post"):
    payload, e = smr_web.build_payload(text, slug)
    return e


class ConvertTests(unittest.TestCase):
    def test_happy_path(self):
        text = draft("## Раздел один\n\nАбзац с **жирным**, *курсивом*, `кодом` и [ссылкой](https://a.b/c).\n\n"
                     "### Подзаголовок\n\n- один\n- два\n\n1. раз\n2. два\n\n> врезка\n\n"
                     "## Раздел два\n\nПочта [мне](mailto:a@b.c) и [тут](/rel/path).\n",
                     intro="Вступление с **жирным** и [ссылкой](https://x.y) для excerpt.")
        payload, e = smr_web.build_payload(text, "my-post")
        self.assertEqual(e, [])
        self.assertEqual(payload["status"], "draft")
        self.assertEqual(payload["slug"], "my-post")
        self.assertEqual(payload["title"], "Заголовок статьи")
        self.assertEqual(payload["excerpt"], "Вступление с жирным и ссылкой для excerpt.")
        self.assertEqual(payload["category"], "AI")
        self.assertEqual(payload["readingMinutes"], 1)
        self.assertEqual([s["title"] for s in payload["sections"]], ["Раздел один", "Раздел два"])
        self.assertIn("### Подзаголовок", payload["sections"][0]["body"])
        self.assertTrue(payload["sections"][0]["body"].startswith("Абзац"))

    def test_title_from_h1_and_frontmatter_excerpt(self):
        fm = "description: Описание статьи для сайта\ncategory: NOTES\nexcerpt: 'Готовое краткое описание'\nreading_minutes: 7\nauthor: x\n"
        payload, e = smr_web.build_payload(draft(fm=fm, intro=""), "abc")
        self.assertEqual(e, [])
        self.assertEqual(payload["title"], "Заголовок статьи")
        self.assertEqual(payload["excerpt"], "Готовое краткое описание")
        self.assertEqual(payload["readingMinutes"], 7)

    def test_no_frontmatter_is_missing_fields(self):
        e = errs(draft(fm=None))
        self.assertTrue(any("description" in x for x in e))
        self.assertTrue(any("category" in x for x in e))

    def test_reading_minutes_computed_and_clamped(self):
        body = "## Раздел\n\n" + " ".join(["слово"] * 361) + "\n"
        payload, e = smr_web.build_payload(draft(body), "abc")
        self.assertEqual(payload["readingMinutes"], 3)
        self.assertEqual(smr_web.build_payload(draft(FM and "## Раздел\n\nx\n"), "abc")[0]["readingMinutes"], 1)

    def test_title_mismatch(self):
        e = errs(draft(h1="# Другой заголовок"))
        self.assertTrue(any("H1 отличается" in x for x in e))

    def test_intro_rules(self):
        e = errs(draft(intro="Первый абзац.\n\nВторой абзац."))
        self.assertTrue(any("вступление" in x and "H2" in x for x in e))
        fm = FM + "excerpt: Уже есть краткое описание\n"
        e = errs(draft(fm=fm))
        self.assertTrue(any("excerpt" in x and "H2" in x for x in e))
        e = errs(draft(intro="- список\n- не абзац"))
        self.assertTrue(any("вступление" in x for x in e))
        e = errs(draft(intro=""))
        self.assertTrue(any("excerpt отсутствует" in x for x in e))

    def test_text_before_h1(self):
        e = errs("Текст до заголовка\n\n" + draft())
        self.assertTrue(any("до заголовка H1" in x for x in e))

    def test_unsupported_constructs_with_line_numbers(self):
        cases = {
            "#### Глубоко": "заголовки уровня 4",
            "# Второй": "второй H1",
            "| a | b |": "таблицы",
            "![alt](x.png)": "изображения",
            "<div>html</div>": "HTML",
            "```\ncode\n```": "блоки кода",
            "~~~\ncode\n~~~": "блоки кода",
            "- a\n  - вложенный": "вложенные",
            "1. a\n   1. вложенный": "вложенные",
            "[x](javascript:alert(1))": "схема ссылки",
            "[x](ftp://h/f)": "схема ссылки",
        }
        for snippet, needle in cases.items():
            text = draft("## Раздел\n\n" + snippet + "\n")
            line = text.split("\n").index(snippet.split("\n")[0]) + 1
            e = errs(text)
            hit = [x for x in e if needle in x]
            self.assertTrue(hit, (snippet, e))
            self.assertTrue(any(x.startswith("строка ") for x in hit))
            self.assertTrue(any(f"строка {line + (1 if snippet.startswith('- a') or snippet.startswith('1. a') else 0)}:" in x or f"строка {line}:" in x for x in hit), (snippet, hit))

    def test_inline_code_does_not_trigger_html(self):
        payload, e = smr_web.build_payload(draft("## Раздел\n\nИспользуйте `<div>` и `![x]`.\n"), "abc")
        self.assertEqual(e, [])

    def test_all_errors_collected(self):
        e = errs(draft("## Раздел\n\n| a |\n\n![i](x)\n\n#### h\n"))
        self.assertGreaterEqual(len(e), 3)

    def test_limits(self):
        long_body = "## Раздел\n\n" + "а" * 20001 + "\n"
        self.assertTrue(any("текст раздела" in x for x in errs(draft(long_body))))
        ok, e = smr_web.build_payload(draft("## Раздел\n\n" + "а" * 20000 + "\n"), "abc")
        self.assertEqual(e, [])
        self.assertTrue(any("заголовок раздела" in x for x in errs(draft("## А\n\nтекст\n"))))
        self.assertTrue(any("заголовок раздела" in x for x in errs(draft("## " + "а" * 121 + "\n\nтекст\n"))))
        self.assertTrue(any("текст раздела" in x for x in errs(draft("## Раздел\n\n## Второй\n\nтекст\n"))))
        self.assertTrue(any("title" in x for x in errs(draft(h1="# Ab").replace("Заголовок статьи", "Ab"))))
        self.assertTrue(any("title" in x for x in errs(draft(fm=FM.replace("Заголовок статьи", "а" * 181), h1="# " + "а" * 181))))
        self.assertTrue(any("description" in x for x in errs(draft(fm=FM.replace("Описание статьи для сайта", "коротко")))))
        self.assertTrue(any("description" in x for x in errs(draft(fm=FM.replace("Описание статьи для сайта", "а" * 321)))))
        self.assertTrue(any("excerpt" in x for x in errs(draft(intro="Мало"))))
        self.assertTrue(any("excerpt" in x for x in errs(draft(intro="а" * 501))))
        sections = "".join(f"## Раздел {i}\n\nтекст\n\n" for i in range(25))
        self.assertTrue(any("не более 24" in x for x in errs(draft(sections))))
        sections = "".join(f"## Раздел {i}\n\nтекст\n\n" for i in range(24))
        self.assertEqual(errs(draft(sections)), [])

    def test_enum_slug_reading_and_zero_sections(self):
        self.assertTrue(any("category" in x for x in errs(draft(fm=FM.replace("AI", "SPORT")))))
        for bad in ("Bad_Slug", "a", "ab", "a--b", "-a", "а" * 3, "a" * 121):
            self.assertTrue(any("slug" in x for x in errs(draft(), bad)), bad)
        self.assertEqual(errs(draft(), "a" * 120), [])
        for bad in ("0", "121", "abc", "2.5"):
            self.assertTrue(any("reading_minutes" in x for x in errs(draft(fm=FM + f"reading_minutes: {bad}\n"))), bad)
        self.assertTrue(any("нет ни одного раздела" in x for x in errs(draft(""))))

    def test_trim_before_length_checks(self):
        fm = FM.replace("Описание статьи для сайта", '"   коротко   "')
        self.assertTrue(any("description" in x for x in errs(draft(fm=fm))))
        payload, e = smr_web.build_payload(draft("##   Раздел   \n\n   текст   \n"), "abc")
        self.assertEqual(payload["sections"][0], {"title": "Раздел", "body": "текст"})


class _State:
    def __init__(self):
        self.articles = []
        self.requests = []
        self.post_status = 201
        self.post_body = {}
        self.delay = 0.0
        self.store = True
        self.mutate = None
        self.list_status = 200


def make_server(state):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except OSError:
                pass

        def do_POST(self):
            data = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            state.requests.append(("POST", self.path, dict(self.headers), data))
            if state.store and state.post_status == 201:
                art = json.loads(data)
                art["id"] = "id-1"
                if state.mutate:
                    state.mutate(art)
                state.articles.append(art)
            if state.delay:
                time.sleep(state.delay)
            self._send(state.post_status, state.post_body)

        def do_GET(self):
            state.requests.append(("GET", self.path, dict(self.headers), b""))
            self._send(state.list_status, {"articles": state.articles})

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


PAYLOAD = {"title": "Заголовок статьи", "slug": "my-post", "description": "Описание статьи", "excerpt": "Краткое описание",
           "category": "AI", "readingMinutes": 1, "status": "draft",
           "sections": [{"title": "Первый", "body": "т"}, {"title": "Второй", "body": "т"}]}


class PushTests(unittest.TestCase):
    def setUp(self):
        self.state = _State()
        self.srv = make_server(self.state)
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def push(self):
        return smr_web.push_draft(PAYLOAD, self.base, SECRET)

    def test_201_and_verify(self):
        code, msg = self.push()
        self.assertEqual(code, 0, msg)
        self.assertIn("id-1", msg)
        self.assertIn(self.base + "/admin/materials", msg)
        post, get = self.state.requests
        self.assertEqual((post[0], post[1]), ("POST", "/api/admin/materials"))
        self.assertEqual(post[2]["Cookie"], "admin_session=" + SECRET)
        self.assertEqual(post[2]["Origin"], self.base)
        self.assertEqual(post[2]["Content-Type"], "application/json")
        self.assertEqual(json.loads(post[3].decode("utf-8")), PAYLOAD)
        self.assertEqual(get[0], "GET")
        self.assertEqual(get[2]["Cookie"], "admin_session=" + SECRET)
        self.assertNotIn(SECRET, msg)

    def test_409(self):
        self.state.post_status = 409
        code, msg = self.push()
        self.assertEqual(code, 3)
        self.assertIn("уже существует", msg)
        self.assertIn("не перезаписано", msg)
        self.assertEqual(len(self.state.requests), 1)

    def test_401_403(self):
        for status in (401, 403):
            self.state.post_status = status
            code, msg = self.push()
            self.assertEqual(code, 4)
            self.assertNotIn(SECRET, msg)

    def test_400_with_error_text(self):
        self.state.post_status = 400
        self.state.post_body = {"error": "slug invalid"}
        code, msg = self.push()
        self.assertEqual(code, 5)
        self.assertIn("slug invalid", msg)
        self.state.post_status = 500
        self.state.post_body = {}
        self.assertEqual(self.push()[0], 5)

    def test_verify_mismatch(self):
        def swap(a):
            a["sections"] = list(reversed(a["sections"]))
        self.state.mutate = swap
        code, msg = self.push()
        self.assertEqual(code, 5)
        self.assertIn("не совпадают", msg)

    def test_status_mismatch(self):
        self.state.mutate = lambda a: a.update(status="published")
        self.assertEqual(self.push()[0], 5)

    def test_timeout_then_readback_found(self):
        self.state.delay = 1.0
        old = smr_web.TIMEOUT
        smr_web.TIMEOUT = 0.3
        try:
            code, msg = self.push()
        finally:
            smr_web.TIMEOUT = old
        self.assertEqual(code, 0, msg)
        self.assertIn("найден", msg)
        self.assertEqual([r[0] for r in self.state.requests], ["POST", "GET"])

    def test_timeout_then_readback_not_found(self):
        self.state.delay = 1.0
        self.state.store = False
        old = smr_web.TIMEOUT
        smr_web.TIMEOUT = 0.3
        try:
            code, msg = self.push()
        finally:
            smr_web.TIMEOUT = old
        self.assertEqual(code, 5)
        self.assertIn("не найден", msg)

    def test_connection_refused_readback(self):
        self.srv.shutdown()
        self.srv.server_close()
        code, msg = self.push()
        self.assertEqual(code, 5)
        self.setUp()  # tearDown needs a live server

    def test_https_refusal(self):
        for base in ("http://example.com", "http://192.168.1.5:3000", "ftp://127.0.0.1"):
            code, msg = smr_web.push_draft(PAYLOAD, base, SECRET)
            self.assertEqual(code, 2, base)
            self.assertNotIn(SECRET, msg)
        self.assertEqual(smr_web.check_push_config("http://[::1]:3000", SECRET), None)
        self.assertEqual(smr_web.check_push_config("http://admin.localhost", SECRET), None)
        self.assertEqual(smr_web.check_push_config("https://admin.bysmr.uz", SECRET), None)
        self.assertEqual(self.state.requests, [])

    def test_missing_session(self):
        self.assertEqual(smr_web.push_draft(PAYLOAD, self.base, "")[0], 2)


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = Path(self.tmp.name)
        self.draft = self.cwd / "draft.md"
        self.draft.write_text(draft(), encoding="utf-8")
        self.state = _State()
        self.srv = make_server(self.state)
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def run_cli(self, *args, env=None):
        e = {k: v for k, v in os.environ.items() if not k.startswith("SMR_WEB")}
        e.update(env or {})
        return subprocess.run([sys.executable, str(ROOT / "tools/publish.py"), *args], cwd=self.cwd, env=e,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)

    def out_file(self):
        return self.cwd / "ready-for-publication/my-post.smr-web.json"

    def test_writes_json(self):
        r = self.run_cli("--adapter", "smr-web", "--slug", "my-post", "draft.md")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("my-post.smr-web.json", r.stdout)
        raw = self.out_file().read_text(encoding="utf-8")
        self.assertIn("Заголовок статьи", raw)  # ensure_ascii=False
        self.assertIn('\n  "title"', raw)
        self.assertEqual(json.loads(raw)["status"], "draft")

    def test_conversion_error_exit_2(self):
        self.draft.write_text(draft("## Раздел\n\n| a |\n"), encoding="utf-8")
        r = self.run_cli("--adapter", "smr-web", "--slug", "my-post", "draft.md")
        self.assertEqual(r.returncode, 2)
        self.assertIn("строка", r.stderr)
        self.assertFalse(self.out_file().exists())

    def test_published_rejected(self):
        r = self.run_cli("--adapter", "smr-web", "--slug", "my-post", "--status", "published", "draft.md")
        self.assertEqual(r.returncode, 2)
        self.assertFalse(self.out_file().exists())

    def test_manual_unchanged(self):
        r = self.run_cli("--adapter", "manual", "--slug", "my-post", "--status", "draft", "draft.md")
        self.assertEqual(r.returncode, 0)
        self.assertTrue((self.cwd / "ready-for-publication/my-post.md").exists())

    def test_push_ok_and_secret_never_printed(self):
        r = self.run_cli("--adapter", "smr-web", "--slug", "my-post", "--push", "--base-url", self.base, "draft.md",
                         env={"SMR_WEB_ADMIN_SESSION": SECRET})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(SECRET, r.stdout + r.stderr)
        self.assertIn("/admin/materials", r.stdout)
        self.assertNotIn(SECRET, self.out_file().read_text(encoding="utf-8"))

    def test_push_base_url_from_env_and_errors(self):
        r = self.run_cli("--adapter", "smr-web", "--slug", "my-post", "--push", "draft.md",
                         env={"SMR_WEB_ADMIN_SESSION": SECRET, "SMR_WEB_BASE_URL": self.base})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.state.post_status = 409
        r = self.run_cli("--adapter", "smr-web", "--slug", "my-post", "--push", "--base-url", self.base, "draft.md",
                         env={"SMR_WEB_ADMIN_SESSION": SECRET})
        self.assertEqual(r.returncode, 3)
        self.assertNotIn(SECRET, r.stdout + r.stderr)

    def test_push_https_refusal_and_no_session(self):
        r = self.run_cli("--adapter", "smr-web", "--slug", "my-post", "--push", "--base-url", "http://example.com", "draft.md",
                         env={"SMR_WEB_ADMIN_SESSION": SECRET})
        self.assertEqual(r.returncode, 2)
        self.assertNotIn(SECRET, r.stdout + r.stderr)
        self.assertEqual(self.state.requests, [])
        r = self.run_cli("--adapter", "smr-web", "--slug", "my-post", "--push", "--base-url", self.base, "draft.md")
        self.assertEqual(r.returncode, 2)

    def test_push_rejected_for_other_adapters(self):
        r = self.run_cli("--adapter", "manual", "--slug", "my-post", "--push", "draft.md")
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
