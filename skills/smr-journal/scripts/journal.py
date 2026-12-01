#!/usr/bin/env python3
"""SMR Journal state CLI.

One data structure for Claude Code and Codex: plain JSON/Markdown files in a
private Git working base. The script records facts and enforces gates; it never
publishes, deploys, posts to Telegram or creates schedules by itself.

Python 3.9+, standard library only. Run `journal.py -h` for commands.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import urllib.request
from pathlib import Path

SCHEMA_VERSION = 1
CONFIG_FILE = Path(os.environ.get("SMR_JOURNAL_CONFIG", "~/.config/smr-journal/config.json")).expanduser()

FORMATS = ("case", "guide", "experiment", "note")
DEPTH_BY_FORMAT = {"note": "light", "guide": "standard", "experiment": "standard", "case": "full"}
CATEGORIES = ("AI", "DEVELOPMENT", "SYSTEMS", "MARKETING", "PRODUCT", "NOTES")
TOPIC_BASIS = ("own_experience", "owner_input", "external_research")
TOPIC_KIND = ("ready_experience", "proposed_experiment")
CLAIM_TYPES = ("FACT", "OBSERVATION", "CALCULATED", "USER_CLAIM", "HYPOTHESIS", "EXPERIMENT_PROPOSAL")
CLAIM_STATUS = ("verified", "unverified", "limited", "removed")
MAX_TOPICS_PER_RUN = 5

# Gates in route order. "topic" lives on the topic record, the rest on the article.
ARTICLE_GATES = ("draft", "concepts", "visuals", "site", "telegram")
GATE_LABEL = {
    "topic": "GATE 1 · тема",
    "draft": "GATE 2 · текст",
    "concepts": "GATE 3 · концепции визуалов",
    "visuals": "GATE 4 · готовые визуалы",
    "site": "GATE 5 · публикация на сайте",
    "telegram": "GATE 6 · публикация в Telegram",
}
DECISIONS = ("approve", "reject", "revise", "park")

WEB_FRONTMATTER_KEYS = (
    "title", "slug", "status", "category", "publishedAt", "updatedAt", "readingMinutes",
    "description", "excerpt", "cover", "coverAlt", "spoilers", "aliases",
)
WEB_REQUIRED_KEYS = ("title", "slug", "status", "category", "readingMinutes", "description", "excerpt")
UNCONFIRMED_MARKERS = ("[НУЖНО ПОДТВЕРДИТЬ", "[TODO", "TODO:", "[ПРОВЕРИТЬ")


class JournalError(Exception):
    """User-facing error: printed without a traceback, exit code 2."""


# ---------------------------------------------------------------- helpers

def now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def today() -> str:
    return dt.date.today().isoformat()


def read_json(path: Path, default=None):
    if not path.exists():
        if default is None:
            raise JournalError(f"Нет файла: {path}")
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_files(paths) -> str | None:
    """Stable hash of several files (name + bytes). None if nothing exists."""
    digest = hashlib.sha256()
    found = False
    for path in sorted(Path(p) for p in paths):
        if path.is_file():
            found = True
            digest.update(path.name.encode())
            digest.update(b"\0")
            digest.update(path.read_bytes())
    return digest.hexdigest() if found else None


def slug_ok(slug: str) -> bool:
    return bool(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug)) and 3 <= len(slug) <= 120


STOPWORDS = {"как", "что", "для", "это", "или", "при", "про", "без", "его", "мой", "моя", "the", "and", "how", "with"}


def words(text: str) -> set:
    return {w for w in re.findall(r"[a-zа-яё0-9]+", text.lower().replace("ё", "е"))
            if len(w) > 2 and w not in STOPWORDS}


# ---------------------------------------------------------------- base

def resolve_base(arg: str | None) -> Path:
    if arg:
        return Path(arg).expanduser().resolve()
    if os.environ.get("SMR_JOURNAL_BASE"):
        return Path(os.environ["SMR_JOURNAL_BASE"]).expanduser().resolve()
    if CONFIG_FILE.exists():
        base = json.loads(CONFIG_FILE.read_text(encoding="utf-8")).get("base")
        if base:
            return Path(base).expanduser().resolve()
    raise JournalError(
        "Рабочая база не выбрана. Расположение требует решения владельца "
        "(см. references/state.md → «Где хранить базу»). После решения: "
        "journal.py init --base <путь в приватном Git-репозитории> --remember"
    )


def require_base(base: Path) -> dict:
    meta = base / "journal.json"
    if not meta.exists():
        raise JournalError(f"{base} не инициализирована: journal.py init --base {base}")
    return read_json(meta)


BASE_GITIGNORE = """# SMR Journal working base: never commit secrets or raw private data.
private/
raw/
*.env
.env*
*.key
*.pem
cookies*
*.tmp
"""

BASE_README = """# SMR Journal — рабочая база

Создано `smr-journal/scripts/journal.py init`. Структура и правила: `references/state.md` в скилле.

- `topics/` — карточки тем, источники и решения владельца.
- `runs/` — запуски поиска тем и собранные сигналы.
- `articles/<slug>/` — состояние этапов, исследование, реестр фактов, версии текста и визуалов, история публикаций.
- `decisions.jsonl` — журнал решений владельца (одобрил / отклонил / почему).
- `private/` — в Git не попадает: сырые выгрузки и чувствительные материалы.
"""


def cmd_init(args) -> None:
    base = Path(args.base).expanduser().resolve()
    base.mkdir(parents=True, exist_ok=True)
    for sub in ("topics", "runs", "articles", "private"):
        (base / sub).mkdir(exist_ok=True)
    if not (base / "journal.json").exists():
        write_json(base / "journal.json", {
            "schema_version": SCHEMA_VERSION,
            "created_at": now(),
            "discovery": {"auto": {"enabled": False, "approved": None, "schedule_id": None}},
        })
    if not (base / "sources.json").exists():
        write_json(base / "sources.json", {"sources": []})
    if not (base / ".gitignore").exists():
        (base / ".gitignore").write_text(BASE_GITIGNORE, encoding="utf-8")
    if not (base / "README.md").exists():
        (base / "README.md").write_text(BASE_README, encoding="utf-8")
    (base / "decisions.jsonl").touch()
    if args.remember:
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps({"base": str(base)}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    in_git = subprocess.run(["git", "-C", str(base), "rev-parse", "--is-inside-work-tree"],
                            capture_output=True, text=True).returncode == 0
    print(f"База готова: {base}")
    if not in_git:
        print("ВНИМАНИЕ: папка не внутри Git-репозитория. По спецификации база хранится в приватном Git.")


def cmd_where(args) -> None:
    base = resolve_base(args.base)
    require_base(base)
    print(base)


# ---------------------------------------------------------------- decisions log

def log_decision(base: Path, entry: dict) -> None:
    entry = {"at": now(), **entry}
    with (base / "decisions.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def cmd_decisions(args) -> None:
    base = resolve_base(args.base)
    require_base(base)
    lines = (base / "decisions.jsonl").read_text(encoding="utf-8").splitlines()
    for line in lines[-args.last:]:
        item = json.loads(line)
        target = item.get("slug") or item.get("topic")
        reason = f" — {item['reason']}" if item.get("reason") else ""
        print(f"{item['at'][:10]} {item['gate']:<9} {item['decision']:<8} {target}{reason}")
    if not lines:
        print("Решений пока нет.")


# ---------------------------------------------------------------- sources & scan

def cmd_sources_add(args) -> None:
    base = resolve_base(args.base)
    require_base(base)
    data = read_json(base / "sources.json", {"sources": []})
    path = args.path if args.kind == "github" else str(Path(args.path).expanduser())
    if args.kind == "github" and not re.fullmatch(r"[\w.-]+/[\w.-]+", path):
        raise JournalError("github: путь вида owner/repo")
    if any(s["path"] == path for s in data["sources"]):
        raise JournalError(f"Источник уже есть: {path}")
    data["sources"].append({"kind": args.kind, "path": path, "label": args.label or Path(path).name,
                            "access": args.access, "added_at": now()})
    write_json(base / "sources.json", data)
    print(f"Источник добавлен: {args.kind} · {path}")


def git_signals(path: Path, since: str, limit: int) -> list:
    proc = subprocess.run(
        ["git", "-C", str(path), "log", f"--since={since}", f"-n{limit}", "--no-merges",
         "--date=short", "--pretty=format:%ad %s"],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        return [f"(git недоступен: {proc.stderr.strip()[:120]})"]
    return proc.stdout.splitlines()


def github_signals(repo: str, days: int, limit: int) -> list:
    """Commit subjects straight from GitHub via the authenticated `gh` CLI: no clone, no code."""
    if not shutil.which("gh"):
        return ["(gh не установлен — GitHub-источник не прочитан)"]
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    proc = subprocess.run(
        ["gh", "api", f"repos/{repo}/commits?since={since}&per_page={min(limit, 100)}",
         "--jq", '.[] | (.commit.author.date[0:10] + " " + (.commit.message | split("\\n")[0]))'],
        capture_output=True, text=True, timeout=60,
    )
    if proc.returncode != 0:
        return [f"(GitHub недоступен: {proc.stderr.strip()[:120]})"]
    return [line for line in proc.stdout.splitlines() if not line.split(" ", 1)[-1].startswith("Merge ")]


def recent_files(path: Path, days: int, limit: int) -> list:
    cutoff = dt.datetime.now().timestamp() - days * 86400
    items = []
    for file in path.rglob("*"):
        if file.is_file() and not any(part.startswith(".") for part in file.relative_to(path).parts):
            if file.stat().st_mtime >= cutoff and file.suffix.lower() in (".md", ".txt", ".json"):
                items.append((file.stat().st_mtime, file))
    items.sort(reverse=True)
    return [f"{dt.date.fromtimestamp(m).isoformat()} {f.relative_to(path)}" for m, f in items[:limit]]


def github_articles(repo: str) -> list:
    """Journal articles on the default branch of smr-web on GitHub (titles and statuses only)."""
    proc = subprocess.run(["gh", "api", f"repos/{repo}/contents/content/journal", "--jq", ".[] | .path"],
                          capture_output=True, text=True, timeout=60) if shutil.which("gh") else None
    if not proc or proc.returncode != 0:
        return [{"slug": "?", "title": "(статьи на GitHub не прочитаны)", "status": "unknown"}]
    result = []
    for path in proc.stdout.split():
        if not path.endswith(".md"):
            continue
        raw = subprocess.run(["gh", "api", f"repos/{repo}/contents/{path}", "-H", "Accept: application/vnd.github.raw"],
                             capture_output=True, text=True, timeout=60)
        front, _ = split_frontmatter(raw.stdout)
        result.append({"slug": Path(path).stem, "title": front.get("title", ""), "status": front.get("status", "")})
    return result


def resolve_web(value: str | None):
    """--web is a local smr-web checkout or a GitHub repo `owner/repo`."""
    if not value:
        return None
    path = Path(value).expanduser()
    if not path.exists() and re.fullmatch(r"[\w.-]+/[\w.-]+", value):
        return value
    return path


def published_articles(web) -> list:
    if not web:
        return []
    if isinstance(web, str):
        return github_articles(web)
    journal = web / "content" / "journal"
    result = []
    for file in sorted(journal.glob("*.md")):
        front, _ = split_frontmatter(file.read_text(encoding="utf-8"))
        result.append({"slug": file.stem, "title": front.get("title", ""), "status": front.get("status", "")})
    return result


def cmd_scan(args) -> None:
    """Compact signal digest for the agent: subjects and file names only, no diffs or contents."""
    base = resolve_base(args.base)
    require_base(base)
    sources = read_json(base / "sources.json", {"sources": []})["sources"]
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = [f"# Сигналы для поиска тем · {now()}", "",
           f"Окно: {args.days} дн. Это сырьё для редакционного суждения, а не список тем.", ""]
    missing = []
    for src in sources:
        path = Path(src["path"]).expanduser()
        out.append(f"## {src['label']} ({src['kind']}, доступ: {src['access']})")
        if src["kind"] == "github":
            lines = github_signals(src["path"], args.days, args.limit)
            if any(line.startswith("(") for line in lines):
                missing.append(src["label"])
            out += [f"- {line}" for line in lines] or ["- (нет коммитов в окне)"]
        elif not path.exists():
            missing.append(src["label"])
            out.append("- (путь недоступен в этой среде)")
        elif src["kind"] == "repo":
            out += [f"- {line}" for line in git_signals(path, f"{args.days} days ago", args.limit)] or ["- (нет коммитов в окне)"]
        else:
            out += [f"- {line}" for line in recent_files(path, args.days, args.limit)] or ["- (нет изменённых файлов в окне)"]
        out.append("")
    web = resolve_web(args.web)
    if web:
        out.append("## Уже в журнале (smr-web)")
        out += [f"- {a['slug']} · {a['status']} · {a['title']}" for a in published_articles(web)] or ["- (статей нет)"]
        out.append("")
    topics = load_topics(base)
    if topics:
        out.append("## Уже предложенные / решённые темы")
        out += [f"- {t['id']} · {t.get('status')} · {t['title']}" for t in topics]
        out.append("")
    out.append("## Пробелы")
    if not sources:
        out.append("- Источники не настроены. Отсутствие сигналов ≠ отсутствие опыта: спросить владельца коротко.")
    for label in missing:
        out.append(f"- {label}: недоступен — не делать выводов о работе по этому источнику.")
    path = base / "runs" / f"{stamp}-signals.md"
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(path)


# ---------------------------------------------------------------- topics & runs

def load_topics(base: Path) -> list:
    return [read_json(p) for p in sorted((base / "topics").glob("*.json"))]


def topic_path(base: Path, topic_id: str) -> Path:
    return base / "topics" / f"{topic_id}.json"


def validate_card(card: dict) -> list:
    problems = []
    for key in ("title", "why_interesting", "reader_value", "basis", "kind", "form"):
        if not str(card.get(key, "")).strip():
            problems.append(f"нет поля {key}")
    if card.get("basis") and card["basis"] not in TOPIC_BASIS:
        problems.append(f"basis ∈ {TOPIC_BASIS}")
    if card.get("kind") and card["kind"] not in TOPIC_KIND:
        problems.append(f"kind ∈ {TOPIC_KIND}")
    if card.get("form") and card["form"] not in FORMATS:
        problems.append(f"form ∈ {FORMATS}")
    for key in ("evidence", "missing", "sources"):
        if not isinstance(card.get(key, []), list):
            problems.append(f"{key} — список")
    for item in card.get("evidence", []):
        if not isinstance(item, dict) or "artifact" not in item or "confirmed" not in item:
            problems.append("evidence: элементы вида {artifact, confirmed}")
            break
    if card.get("kind") == "proposed_experiment" and any(e.get("confirmed") for e in card.get("evidence", [])
                                                          if isinstance(e, dict) and e.get("result")):
        problems.append("предлагаемый эксперимент не может иметь подтверждённого результата")
    for key in ("score", "rating", "weight"):
        if key in card:
            problems.append(f"поле {key} не утверждено спецификацией — убрать")
    return problems


def cmd_run_open(args) -> None:
    base = resolve_base(args.base)
    require_base(base)
    run_id = "run-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    write_json(base / "runs" / f"{run_id}.json", {
        "id": run_id, "mode": args.mode, "opened_at": now(), "status": "open",
        "signals": args.signals, "proposed": [], "gaps": [], "questions": [], "note": "",
    })
    print(run_id)


def cmd_topic_add(args) -> None:
    base = resolve_base(args.base)
    require_base(base)
    run_file = base / "runs" / f"{args.run}.json"
    run = read_json(run_file)
    if run["status"] != "open":
        raise JournalError(f"{args.run} уже закрыт")
    if len(run["proposed"]) >= MAX_TOPICS_PER_RUN:
        raise JournalError(f"В одном запуске не больше {MAX_TOPICS_PER_RUN} тем. Оставь лучшие, слабые не добавляй.")
    card = read_json(Path(args.file))
    problems = validate_card(card)
    if problems:
        raise JournalError("Карточка темы не прошла проверку: " + "; ".join(problems))
    topic_id = card.get("id") or "t-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S%f")[:-3]
    if topic_path(base, topic_id).exists():
        raise JournalError(f"Тема {topic_id} уже существует")
    record = {**card, "id": topic_id, "run": args.run, "status": "proposed", "created_at": now(), "gate": None}
    write_json(topic_path(base, topic_id), record)
    run["proposed"].append(topic_id)
    write_json(run_file, run)
    print(topic_id)


def cmd_run_close(args) -> None:
    base = resolve_base(args.base)
    require_base(base)
    run_file = base / "runs" / f"{args.run}.json"
    run = read_json(run_file)
    if not run["proposed"] and not args.note:
        raise JournalError("Запуск без тем: укажи --note, почему достойных тем нет (честный результат 0).")
    run.update({"status": "closed", "closed_at": now(), "gaps": args.gap or [],
                "questions": args.question or [], "note": args.note or ""})
    write_json(run_file, run)
    print(f"{args.run}: предложено тем — {len(run['proposed'])}")


def cmd_dupes(args) -> None:
    """Show overlapping topics/articles. The agent judges; overlap is a hint, not a rating."""
    base = resolve_base(args.base)
    require_base(base)
    query = words(args.title)
    if not query:
        raise JournalError("Пустой заголовок")
    candidates = [(t["id"], t.get("status", ""), t["title"]) for t in load_topics(base)]
    candidates += [(a["slug"], "web:" + a["status"], a["title"]) for a in published_articles(resolve_web(args.web))]
    hits = []
    for ident, status, title in candidates:
        common = query & words(title)
        if common:
            hits.append((len(common) / len(query | words(title)), ident, status, title, sorted(common)))
    hits.sort(reverse=True)
    if not hits:
        print("Пересечений по словам нет. Смысловой дубль всё равно оценить по сути.")
    for overlap, ident, status, title, common in hits[:args.top]:
        print(f"{overlap:.2f}  {ident} [{status}] {title}  · общие: {', '.join(common)}")


def cmd_topics(args) -> None:
    base = resolve_base(args.base)
    require_base(base)
    for t in load_topics(base):
        if args.status and t.get("status") != args.status:
            continue
        print(f"{t['id']} · {t.get('status')} · {t['form']} · {t['kind']} · {t['title']}")


# ---------------------------------------------------------------- articles

def article_dir(base: Path, slug: str) -> Path:
    return base / "articles" / slug


def load_state(base: Path, slug: str) -> dict:
    return read_json(article_dir(base, slug) / "state.json")


def save_state(base: Path, slug: str, state: dict) -> None:
    state["updated_at"] = now()
    write_json(article_dir(base, slug) / "state.json", state)


def gate_artifact_files(base: Path, slug: str, gate: str, state: dict) -> list:
    folder = article_dir(base, slug)
    if gate == "draft":
        return [folder / "draft.md"]
    if gate == "concepts":
        return [folder / "visuals" / "concepts.md"]
    if gate == "visuals":
        placement = folder / "visuals" / "placement.json"
        extra = [placement] if placement.exists() else []
        return sorted((folder / "visuals" / "final").glob("*")) + extra
    if gate == "telegram":
        return [folder / "telegram.md"]
    if gate == "site":
        web = state.get("web")
        if not web:
            return []
        return web_files(Path(web), slug)
    return []


def gate_sha(base: Path, slug: str, gate: str, state: dict) -> str | None:
    if gate == "site":
        web = state.get("web")
        return web_build_sha(Path(web), slug) if web else None
    return sha256_files(gate_artifact_files(base, slug, gate, state))


def gate_valid(base: Path, slug: str, gate: str, state: dict) -> bool:
    record = state["gates"].get(gate)
    if not record or record["decision"] != "approve":
        return False
    if gate == "visuals" and record.get("not_applicable"):
        return True
    return record.get("sha") == gate_sha(base, slug, gate, state)


def concept_count(base: Path, slug: str) -> int | None:
    path = article_dir(base, slug) / "visuals" / "concepts.md"
    if not path.exists():
        return None
    match = re.search(r"^count:\s*(\d+)\s*$", path.read_text(encoding="utf-8"), re.M)
    return int(match.group(1)) if match else None


def cmd_article_start(args) -> None:
    base = resolve_base(args.base)
    require_base(base)
    topic = read_json(topic_path(base, args.topic))
    gate = topic.get("gate") or {}
    if gate.get("decision") != "approve":
        raise JournalError("Тема не утверждена владельцем (GATE 1). Черновики по невыбранным темам запрещены.")
    if not slug_ok(args.slug):
        raise JournalError("slug: латиница, цифры и дефисы, 3–120 символов")
    folder = article_dir(base, args.slug)
    if (folder / "state.json").exists():
        raise JournalError(f"Статья {args.slug} уже начата: journal.py status --slug {args.slug}")
    fmt = args.format or topic["form"]
    if fmt not in FORMATS:
        raise JournalError(f"format ∈ {FORMATS}")
    (folder / "visuals" / "final").mkdir(parents=True, exist_ok=True)
    (folder / "versions").mkdir(exist_ok=True)
    write_json(folder / "claims.json", {"claims": []})
    (folder / "research.md").write_text(f"# Исследование · {topic['title']}\n\n", encoding="utf-8")
    state = {
        "schema_version": SCHEMA_VERSION, "slug": args.slug, "topic": topic["id"], "title": topic["title"],
        "format": fmt, "depth": args.depth or DEPTH_BY_FORMAT[fmt], "category": args.category,
        "web": None, "gates": {}, "checks": {}, "publications": {}, "telegram_planned": True,
        "history": [{"at": now(), "event": "started"}], "created_at": now(),
    }
    save_state(base, args.slug, state)
    topic["status"] = "in_work"
    topic["slug"] = args.slug
    write_json(topic_path(base, topic["id"]), topic)
    print(folder)


# ---------------------------------------------------------------- claims

def claims_problems(base: Path, slug: str) -> list:
    data = read_json(article_dir(base, slug) / "claims.json", {"claims": []})
    problems = []
    for claim in data["claims"]:
        if claim.get("type") not in CLAIM_TYPES or claim.get("status") not in CLAIM_STATUS:
            problems.append(f"{claim.get('id', '?')}: type/status вне словаря")
            continue
        if claim.get("material") and claim["status"] == "unverified":
            problems.append(f"{claim['id']}: существенное утверждение не подтверждено — {claim.get('text', '')[:80]}")
        if claim["type"] in ("HYPOTHESIS", "EXPERIMENT_PROPOSAL") and claim["status"] == "verified" and claim.get("as_result"):
            problems.append(f"{claim['id']}: гипотеза подана как результат")
        if claim["status"] == "verified" and not claim.get("source"):
            problems.append(f"{claim['id']}: verified без источника")
    draft = article_dir(base, slug) / "draft.md"
    if draft.exists():
        text = draft.read_text(encoding="utf-8")
        for marker in UNCONFIRMED_MARKERS:
            if marker in text:
                problems.append(f"в тексте остался маркер «{marker}»")
    return problems


def cmd_claims_check(args) -> None:
    base = resolve_base(args.base)
    problems = claims_problems(base, args.slug)
    if problems:
        print("Блокеры фактов:")
        for item in problems:
            print(f"- {item}")
        sys.exit(1)
    print("Факты: блокеров нет.")


# ---------------------------------------------------------------- gates

def prerequisites(base: Path, slug: str, gate: str, state: dict) -> list:
    missing = []
    order = ["draft", "concepts", "visuals"]
    for previous in order[: order.index(gate)] if gate in order else order:
        if not gate_valid(base, slug, previous, state):
            missing.append(GATE_LABEL[previous])
    if gate == "draft":
        draft = article_dir(base, slug) / "draft.md"
        if not draft.exists() or not draft.read_text(encoding="utf-8").strip():
            missing.append("draft.md пуст")
    if gate == "concepts" and concept_count(base, slug) is None:
        missing.append("visuals/concepts.md со строкой «count: N»")
    if gate == "visuals":
        if concept_count(base, slug) == 0:
            missing.append("концепции утверждены без изображений — GATE 4 не применяется")
        elif not list((article_dir(base, slug) / "visuals" / "final").glob("*")):
            missing.append("нет файлов в visuals/final/")
    if gate == "site":
        if claims_problems(base, slug):
            missing.append("неподтверждённые существенные факты (claims check)")
        build = state["checks"].get("build")
        if not build or build.get("result") != "ok" or build.get("sha") != gate_sha(base, slug, "site", state):
            missing.append("сборка не проверена на текущей версии (journal.py check)")
        preview = state["checks"].get("preview")
        if not preview or preview.get("result") != "ok" or preview.get("sha") != gate_sha(base, slug, "site", state):
            missing.append("предпросмотр на сайте не подтверждён для текущей версии")
    if gate == "telegram":
        site = state["publications"].get("site") or {}
        if site.get("status") != "live":
            missing.append("статья не опубликована и не проверена на сайте")
        telegram = article_dir(base, slug) / "telegram.md"
        if not telegram.exists() or not telegram.read_text(encoding="utf-8").strip():
            missing.append("telegram.md пуст")
    return missing


def cmd_decide(args) -> None:
    base = resolve_base(args.base)
    require_base(base)
    decision = args.decision
    if decision == "approve" and not (args.quote or "").strip():
        raise JournalError("Одобрение записывается только с цитатой владельца (--quote). Молчание ≠ согласие.")
    if decision in ("reject", "revise", "park") and not (args.reason or "").strip():
        raise JournalError("Для отказа/доработки укажи причину (--reason) — это обучает будущий отбор.")

    if args.gate == "topic":
        topic = read_json(topic_path(base, args.topic))
        record = {"decision": decision, "at": now(), "quote": args.quote, "reason": args.reason}
        topic["gate"] = record
        topic["status"] = {"approve": "selected", "reject": "rejected", "revise": "proposed", "park": "parked"}[decision]
        topic.setdefault("history", []).append(record)
        write_json(topic_path(base, topic["id"]), topic)
        log_decision(base, {"gate": "topic", "topic": topic["id"], "decision": decision,
                            "quote": args.quote, "reason": args.reason, "title": topic["title"]})
        print(f"{GATE_LABEL['topic']}: {decision} · {topic['title']}")
        return

    slug = args.slug
    state = load_state(base, slug)
    if decision == "approve":
        missing = prerequisites(base, slug, args.gate, state)
        if missing:
            raise JournalError(f"{GATE_LABEL[args.gate]} нельзя одобрить: " + "; ".join(missing))
    if decision == "approve" and args.gate == "draft" and claims_problems(base, slug):
        print("Предупреждение: в реестре есть неподтверждённые существенные факты — до публикации их нужно закрыть.")
    sha = gate_sha(base, slug, args.gate, state)
    if decision == "approve" and not sha:
        raise JournalError("Нет артефакта для одобрения")
    record = {"decision": decision, "sha": sha, "at": now(), "quote": args.quote, "reason": args.reason}
    state["gates"][args.gate] = record
    state["history"].append({"at": now(), "event": f"gate:{args.gate}:{decision}", "sha": sha})
    if decision == "approve" and args.gate in ("draft", "concepts", "visuals", "telegram"):
        snapshot(base, slug, args.gate, state, sha)
    save_state(base, slug, state)
    log_decision(base, {"gate": args.gate, "slug": slug, "decision": decision,
                        "quote": args.quote, "reason": args.reason})
    print(f"{GATE_LABEL[args.gate]}: {decision} · {slug}")


def snapshot(base: Path, slug: str, gate: str, state: dict, sha: str) -> None:
    """Keep the exact approved version next to the working copy."""
    target = article_dir(base, slug) / "versions" / f"{gate}-{sha[:12]}"
    if target.exists():
        return
    target.mkdir(parents=True)
    for path in gate_artifact_files(base, slug, gate, state):
        if path.is_file():
            shutil.copy2(path, target / path.name)


def cmd_visuals_none(args) -> None:
    """Record GATE 4 as not applicable after the owner approved 'no images' concepts."""
    base = resolve_base(args.base)
    state = load_state(base, args.slug)
    if concept_count(base, args.slug) != 0 or not gate_valid(base, args.slug, "concepts", state):
        raise JournalError("Только после утверждённых концепций со строкой «count: 0».")
    state["gates"]["visuals"] = {"decision": "approve", "not_applicable": True, "sha": None,
                                 "at": now(), "quote": None, "reason": "изображения не нужны по утверждённой концепции"}
    save_state(base, args.slug, state)
    print("GATE 4: не применяется (0 изображений).")


def cmd_telegram_skip(args) -> None:
    base = resolve_base(args.base)
    state = load_state(base, args.slug)
    state["telegram_planned"] = False
    state["history"].append({"at": now(), "event": "telegram:skipped", "reason": args.reason})
    save_state(base, args.slug, state)
    log_decision(base, {"gate": "telegram", "slug": args.slug, "decision": "skip", "reason": args.reason})
    print("Telegram-анонс для статьи не планируется.")


# ---------------------------------------------------------------- smr-web: assemble & check

def split_frontmatter(text: str):
    text = text.replace("\r\n", "\n")
    match = re.match(r"^---\n([\s\S]*?)\n---\n?([\s\S]*)$", text)
    if not match:
        return {}, text
    fields = {}
    for line in match.group(1).split("\n"):
        if line.strip() and ":" in line:
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip()
    return fields, match.group(2)


def web_md(web: Path, slug: str) -> Path:
    return web / "content" / "journal" / f"{slug}.md"


def web_images_dir(web: Path, slug: str) -> Path:
    return web / "public" / "blog" / "articles" / slug


def web_files(web: Path, slug: str) -> list:
    return [web_md(web, slug)] + sorted(web_images_dir(web, slug).glob("*"))


def normalized_md(text: str) -> bytes:
    """Article bytes without status/publishedAt: flipping them at publish time keeps GATE 5 valid."""
    return re.sub(r"^(status|publishedAt):.*\n", "", text, flags=re.M).encode()


def web_build_sha(web: Path, slug: str) -> str | None:
    md = web_md(web, slug)
    if not md.exists():
        return None
    digest = hashlib.sha256(normalized_md(md.read_text(encoding="utf-8")))
    for image in sorted(web_images_dir(web, slug).glob("*")):
        if image.is_file():
            digest.update(image.name.encode() + b"\0" + image.read_bytes())
    return digest.hexdigest()


def git_dirty(web: Path, paths) -> list:
    proc = subprocess.run(["git", "-C", str(web), "status", "--porcelain", "--", *[str(p) for p in paths]],
                          capture_output=True, text=True)
    return [line for line in proc.stdout.splitlines() if line.strip()]


def cmd_assemble(args) -> None:
    base = resolve_base(args.base)
    state = load_state(base, args.slug)
    web = Path(args.web).expanduser().resolve()
    if not (web / "lib" / "journal-files.ts").exists():
        raise JournalError(f"{web} не похож на smr-web (нет lib/journal-files.ts)")
    for gate in ("draft", "concepts", "visuals"):
        if not gate_valid(base, args.slug, gate, state):
            raise JournalError(f"Сборка только из утверждённого: {GATE_LABEL[gate]} не действует для текущих файлов")
    target = web_md(web, args.slug)
    last = state.get("assembled_sha")
    if target.exists() and web_build_sha(web, args.slug) != last:
        raise JournalError(f"{target} уже существует и отличается от последней сборки — чужая правка не перезаписывается")
    draft = (article_dir(base, args.slug) / "draft.md").read_text(encoding="utf-8")
    front, _ = split_frontmatter(draft)
    if front.get("slug") != args.slug:
        raise JournalError("draft.md: slug во frontmatter должен совпадать с адресом статьи")
    if front.get("status") != "draft":
        raise JournalError("draft.md: до GATE 5 статус только draft")
    draft = apply_placement(draft, args.slug, article_dir(base, args.slug) / "visuals")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(draft if draft.endswith("\n") else draft + "\n", encoding="utf-8")
    images = sorted((article_dir(base, args.slug) / "visuals" / "final").glob("*"))
    if images:
        dest = web_images_dir(web, args.slug)
        dest.mkdir(parents=True, exist_ok=True)
        for image in images:
            shutil.copy2(image, dest / image.name)
    state["web"] = str(web)
    state["assembled_sha"] = web_build_sha(web, args.slug)
    state["history"].append({"at": now(), "event": "assembled", "sha": state["assembled_sha"]})
    save_state(base, args.slug, state)
    print(f"Собрано в {target} ({len(images)} изобр.)")


def apply_placement(draft: str, slug: str, visuals: Path) -> str:
    """Put the approved images into the article at assembly time.

    `visuals/placement.json` belongs to GATE 4, not to the text: placing a
    cover or a scheme no longer changes draft.md and no longer resets GATE 2.

        {"cover": {"file": "cover.webp", "alt": "…"},
         "inline": [{"after": "<exact line of draft.md>", "file": "scheme.webp",
                     "alt": "…", "caption": "…"}]}
    """
    path = visuals / "placement.json"
    if not path.exists():
        return draft
    placement = read_json(path)
    final = visuals / "final"
    url = lambda name: f"/blog/articles/{slug}/{name}"
    text = draft.replace("\r\n", "\n")

    def need(name: str) -> None:
        if not (final / name).is_file():
            raise JournalError(f"placement.json: нет файла visuals/final/{name}")

    cover = placement.get("cover")
    if cover:
        need(cover["file"])
        front, _ = split_frontmatter(text)
        if front.get("cover") and front["cover"] != url(cover["file"]):
            raise JournalError("Обложка задана и в draft.md, и в placement.json по-разному — оставить одно место")
        if not front.get("cover"):
            lines = [f"cover: {url(cover['file'])}", f"coverAlt: {cover['alt']}"]
            text = re.sub(r"\n---\n", "\n" + "\n".join(lines) + "\n---\n", text, count=1)

    for item in placement.get("inline", []):
        need(item["file"])
        caption = f' "{item["caption"]}"' if item.get("caption") else ""
        image = f"![{item['alt']}]({url(item['file'])}{caption})"
        if url(item["file"]) in text:
            continue
        rows = text.split("\n")
        hits = [i for i, row in enumerate(rows) if row.strip() == item["after"].strip()]
        if len(hits) != 1:
            raise JournalError(f"placement.json: строка «{item['after'][:60]}» должна встречаться в тексте ровно один раз (найдено {len(hits)})")
        rows[hits[0]:hits[0] + 1] = [rows[hits[0]], "", image]
        text = "\n".join(rows)
    return text


def cmd_sync_from_web(args) -> None:
    """Bring an owner's edit made on the site (admin editor) back into the base.

    The admin commits straight to smr-web main. Without this, the next
    `assemble` refuses (the site differs from the last assembly) and the
    base keeps an outdated draft. Only commits made by the admin editor are
    taken as the owner's decision; anything else needs his explicit words.
    """
    base = resolve_base(args.base)
    state = load_state(base, args.slug)
    web = Path(args.web or state.get("web") or "").expanduser().resolve()
    md = web_md(web, args.slug)
    if not md.exists():
        raise JournalError(f"нет {md}")
    rel = md.relative_to(web)
    proc = subprocess.run(["git", "-C", str(web), "log", "-1", "--format=%h%x00%s", "--", str(rel)],
                          capture_output=True, text=True)
    if proc.returncode or "\0" not in proc.stdout:
        raise JournalError("Не удалось прочитать историю файла в smr-web (git log)")
    commit, subject = proc.stdout.strip().split("\0", 1)
    if git_dirty(web, [md]):
        raise JournalError("Файл статьи в smr-web изменён и не закоммичен — синхронизировать можно только коммит")
    from_admin = "правка из админки" in subject

    text = md.read_text(encoding="utf-8")
    text = re.sub(r"^(publishedAt|updatedAt):.*\n", "", text, flags=re.M)
    text = re.sub(r"^status:.*$", "status: draft", text, count=1, flags=re.M)
    draft_path = article_dir(base, args.slug) / "draft.md"
    if draft_path.read_text(encoding="utf-8") == text:
        print("Черновик уже совпадает с сайтом.")
        return
    draft_path.write_text(text, encoding="utf-8")
    state["web"] = str(web)
    state["assembled_sha"] = web_build_sha(web, args.slug)
    state["history"].append({"at": now(), "event": "synced-from-web", "commit": commit, "admin": from_admin})
    save_state(base, args.slug, state)
    if from_admin:
        quote = f"правка владельца в админке сайта, коммит {commit}: {subject}"
        for gate in ("draft", "site"):
            sha = gate_sha(base, args.slug, gate, state)
            state["gates"][gate] = {"decision": "approve", "sha": sha, "at": now(), "quote": quote,
                                    "reason": None, "source": "admin"}
            state["history"].append({"at": now(), "event": f"gate:{gate}:approve", "sha": sha, "source": "admin"})
            log_decision(base, {"gate": gate, "slug": args.slug, "decision": "approve", "quote": quote, "source": "admin"})
        snapshot(base, args.slug, "draft", state, state["gates"]["draft"]["sha"])
        save_state(base, args.slug, state)
        print(f"Синхронизировано с {commit} (админка): текст и сайт записаны как одобренные владельцем.")
    else:
        print(f"Синхронизировано с {commit} ({subject}). Это не правка из админки — "
              "текст нужно заново показать владельцу (GATE 2).")


def image_size(path: Path):
    data = path.read_bytes()[:64]
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", data[16:24])
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        chunk = data[12:16]
        if chunk == b"VP8X":
            return 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
        if chunk == b"VP8 ":
            return struct.unpack("<H", data[26:28])[0] & 0x3FFF, struct.unpack("<H", data[28:30])[0] & 0x3FFF
        if chunk == b"VP8L":
            bits = int.from_bytes(data[21:25], "little")
            return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if data[:3] == b"\xff\xd8\xff":
        return None  # JPEG accepted; size not parsed
    raise JournalError(f"{path.name}: неизвестный формат изображения")


def static_web_problems(web: Path, slug: str, allow_placeholders: bool) -> list:
    problems = []
    md = web_md(web, slug)
    if not md.exists():
        return [f"нет {md}"]
    text = md.read_text(encoding="utf-8")
    front, body = split_frontmatter(text)
    if not front:
        return ["нет блока frontmatter ---"]
    for key in front:
        if key not in WEB_FRONTMATTER_KEYS:
            problems.append(f"неизвестное поле frontmatter: {key}")
    for key in WEB_REQUIRED_KEYS:
        if not front.get(key):
            problems.append(f"нет поля {key}")
    if front.get("slug") != slug:
        problems.append("slug ≠ имя файла")
    if front.get("category") and front["category"] not in CATEGORIES:
        problems.append(f"category ∈ {CATEGORIES}")
    if front.get("status") == "published" and not front.get("publishedAt"):
        problems.append("published без publishedAt")
    if body.strip() and not body.lstrip().startswith("## "):
        problems.append("текст до первого «## раздела»")
    refs = re.findall(r"^!\[([^\]\n]*)\]\(\s*([^\s)\"]*)", body, re.M)
    if "cover" in front or "coverAlt" in front:
        refs.append((front.get("coverAlt", ""), front.get("cover", "")))
    images = web_images_dir(web, slug)
    for alt, src in refs:
        if not src:
            if not allow_placeholders:
                problems.append(f"плейсхолдер вместо картинки: «{alt[:60]}»")
            continue
        if not alt.strip():
            problems.append(f"{src}: пустой alt")
        if src.startswith(f"/blog/articles/{slug}/"):
            file = images / src.rsplit("/", 1)[1]
            if not file.exists():
                problems.append(f"картинка не найдена: {src}")
            elif file.stat().st_size > 600_000:
                problems.append(f"{file.name}: {file.stat().st_size // 1024} КБ — сжать")
        elif src.startswith("/"):
            if not (web / "public" / src.lstrip("/")).exists():
                problems.append(f"файл не найден в public: {src}")
        elif not src.startswith("https://"):
            problems.append(f"адрес картинки должен быть /путь или https: {src}")
    for label, href in re.findall(r"(?<!!)\[([^\]\n]+)\]\(([^)\s]+)\)", body):
        if href.startswith("http://"):
            problems.append(f"ссылка без https: {href}")
        elif not re.match(r"(https://|/|#|mailto:)", href):
            problems.append(f"странная ссылка: {href}")
    for marker in UNCONFIRMED_MARKERS:
        if marker in text:
            problems.append(f"маркер «{marker}» в тексте")
    for image in sorted(images.glob("*")) if images.exists() else []:
        if image.suffix.lower() == ".pdf":
            # файл для скачивания (плашка :::download), не картинка
            if image.read_bytes()[:5] != b"%PDF-":
                problems.append(f"{image.name}: не похож на PDF")
            continue
        try:
            image_size(image)
        except JournalError as error:
            problems.append(str(error))
    return problems


def parser_check(web: Path, slug: str) -> tuple:
    """Run the site's own parser (lib/journal-files.ts) when node_modules are present."""
    if not (web / "node_modules" / ".bin" / "tsx").exists():
        return None, "node_modules/tsx нет — парсер сайта не запускался"
    script = (
        "import { readFileSync } from 'fs';"
        "import { parseJournalFile } from './lib/journal-files';"
        f"const file = {json.dumps(f'{slug}.md')};"
        "try { const e = parseJournalFile(readFileSync('content/journal/' + file, 'utf8'), file);"
        "console.log(JSON.stringify({ok: true, sections: e.sections.length})); }"
        "catch (err) { console.log(JSON.stringify({ok: false, error: String(err.message || err)})); }"
    )
    proc = subprocess.run([str(web / "node_modules" / ".bin" / "tsx"), "-e", script],
                          cwd=web, capture_output=True, text=True, timeout=120)
    try:
        result = json.loads(proc.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        return False, f"парсер не отработал: {proc.stderr.strip()[:200]}"
    return result["ok"], result.get("error") or f"разделов: {result['sections']}"


def cmd_check(args) -> None:
    base = resolve_base(args.base)
    state = load_state(base, args.slug)
    web = Path(args.web or state.get("web") or "").expanduser().resolve()
    problems = static_web_problems(web, args.slug, args.allow_placeholders)
    parsed, note = (None, "пропущен (--no-parser)") if args.no_parser else parser_check(web, args.slug)
    if parsed is False:
        problems.append(f"парсер сайта: {note}")
    result = "ok" if not problems else "fail"
    state["web"] = str(web)
    state["checks"]["build"] = {"result": result, "sha": web_build_sha(web, args.slug), "at": now(),
                                "problems": problems, "parser": note}
    save_state(base, args.slug, state)
    print(f"Сборка: {result}. Парсер сайта: {note}")
    for item in problems:
        print(f"- {item}")
    if problems:
        sys.exit(1)


def cmd_check_record(args) -> None:
    """Record a check performed by the agent (browser preview, live page) for the current build."""
    base = resolve_base(args.base)
    state = load_state(base, args.slug)
    sha = gate_sha(base, args.slug, "site", state)
    state["checks"][args.kind] = {"result": args.result, "sha": sha, "at": now(), "note": args.note}
    save_state(base, args.slug, state)
    print(f"{args.kind}: {args.result}")


# ---------------------------------------------------------------- publication

def cmd_publish_prepare(args) -> None:
    base = resolve_base(args.base)
    state = load_state(base, args.slug)
    if not gate_valid(base, args.slug, "site", state):
        raise JournalError("Нет действующего разрешения GATE 5 на текущую сборку. Публикация не разрешена.")
    web = Path(state["web"])
    md = web_md(web, args.slug)
    text = md.read_text(encoding="utf-8")
    date = args.date or today()
    text = re.sub(r"^status:.*$", "status: published", text, count=1, flags=re.M)
    if re.search(r"^publishedAt:.*$", text, re.M):
        text = re.sub(r"^publishedAt:.*$", f"publishedAt: {date}", text, count=1, flags=re.M)
    else:
        text = re.sub(r"^(status: published)$", f"\\1\npublishedAt: {date}", text, count=1, flags=re.M)
    md.write_text(text, encoding="utf-8")
    if not gate_valid(base, args.slug, "site", state):
        raise JournalError("После смены статуса сборка отличается от одобренной — остановка")
    state["assembled_sha"] = web_build_sha(web, args.slug)
    state["publications"]["site"] = {"status": "prepared", "at": now(), "publishedAt": date}
    save_state(base, args.slug, state)
    files = " ".join(str(p.relative_to(web)) for p in web_files(web, args.slug))
    print(f"Готово к коммиту: {files}")
    dirty_other = [l for l in git_dirty(web, ["."]) if f"{args.slug}" not in l]
    if dirty_other:
        print("В smr-web есть посторонние незакоммиченные изменения — коммитить только файлы статьи.")


def cmd_publish_record(args) -> None:
    base = resolve_base(args.base)
    state = load_state(base, args.slug)
    if args.target == "site" and args.status == "live" and not gate_valid(base, args.slug, "site", state):
        raise JournalError("live без действующего GATE 5 — запись отклонена")
    if args.target == "telegram" and args.status == "posted" and not gate_valid(base, args.slug, "telegram", state):
        raise JournalError("posted без действующего GATE 6 — запись отклонена")
    if args.target == "site" and args.status == "live":
        live = state["checks"].get("live") or {}
        if live.get("result") != "ok":
            raise JournalError("live записывается после проверки реальной страницы (journal.py verify-live)")
    entry = {"status": args.status, "at": now(), "url": args.url, "commit": args.commit, "note": args.note}
    state["publications"][args.target] = {**state["publications"].get(args.target, {}), **entry}
    state["history"].append({"at": now(), "event": f"publish:{args.target}:{args.status}"})
    save_state(base, args.slug, state)
    if args.status == "live" and args.target == "site":
        topic = read_json(topic_path(base, state["topic"]))
        topic["status"] = "published"
        write_json(topic_path(base, topic["id"]), topic)
    print(f"{args.target}: {args.status}")


def fetch(url: str, timeout: int = 20):
    request = urllib.request.Request(url, headers={"User-Agent": "smr-journal-check"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.status, response.read()


def cmd_verify_live(args) -> None:
    base = resolve_base(args.base)
    state = load_state(base, args.slug)
    web = Path(state["web"])
    front, body = split_frontmatter(web_md(web, args.slug).read_text(encoding="utf-8"))
    problems = []
    try:
        status, html = fetch(args.url)
        page = html.decode("utf-8", "replace")
        if status != 200:
            problems.append(f"страница: HTTP {status}")
        if front.get("title", "")[:24] not in page:
            problems.append("заголовок статьи не найден на странице")
        if "blog-image-placeholder" in page and not args.allow_placeholders:
            problems.append("на странице остались плейсхолдеры")
        origin = re.match(r"https?://[^/]+", args.url).group(0)
        for src in sorted(set(re.findall(rf"/blog/articles/{re.escape(args.slug)}/[\w.-]+", page))):
            code, _ = fetch(origin + src)
            if code != 200:
                problems.append(f"{src}: HTTP {code}")
    except Exception as error:  # noqa: BLE001 — network failure is a recorded result, not a crash
        problems.append(f"проверка недоступна: {error}")
    result = "ok" if not problems else "fail"
    state["checks"]["live"] = {"result": result, "url": args.url, "at": now(), "problems": problems}
    save_state(base, args.slug, state)
    print(f"Живая страница: {result}")
    for item in problems:
        print(f"- {item}")
    if problems:
        sys.exit(1)


# ---------------------------------------------------------------- auto discovery

def cmd_auto(args) -> None:
    base = resolve_base(args.base)
    meta = require_base(base)
    auto = meta["discovery"]["auto"]
    if args.action == "configure":
        if not (args.quote or "").strip():
            raise JournalError("Параметры расписания записываются только с цитатой владельца (--quote)")
        auto["approved"] = {"schedule": args.schedule, "channel": args.channel, "budget": args.budget,
                            "quote": args.quote, "at": now()}
        auto["enabled"] = False
        auto["schedule_id"] = None
    elif args.action == "record-schedule":
        if not auto.get("approved"):
            raise JournalError("Сначала configure с утверждёнными владельцем параметрами")
        auto["schedule_id"] = args.schedule_id
        auto["enabled"] = True
    elif args.action == "disable":
        auto["enabled"] = False
    meta["discovery"]["auto"] = auto
    write_json(base / "journal.json", meta)
    if auto.get("enabled"):
        print(f"Автопоиск: включён, расписание {auto['schedule_id']} ({auto['approved']['schedule']})")
    elif auto.get("approved"):
        print("Автопоиск: параметры утверждены, расписание ещё не создано")
    else:
        print("Автопоиск: не настроен (частота, время, канал и бюджет не утверждены)")


# ---------------------------------------------------------------- status / resume

def next_action(base: Path, slug: str, state: dict) -> str:
    def last(gate):
        return state["gates"].get(gate) or {}

    folder = article_dir(base, slug)
    if not gate_valid(base, slug, "draft", state):
        if last("draft").get("decision") in ("reject", "revise"):
            return f"Переработать текст по замечанию владельца («{last('draft').get('reason')}») и показать заново → GATE 2"
        if last("draft").get("decision") == "approve":
            return "Текст изменён после одобрения — показать актуальную версию на повторное GATE 2"
        draft = folder / "draft.md"
        if not draft.exists() or not draft.read_text(encoding="utf-8").strip():
            return "Исследование (research.md, claims.json), затем черновик draft.md через writer"
        problems = claims_problems(base, slug)
        if problems:
            return "Разобрать факты перед показом текста: " + "; ".join(problems[:3])
        return "Показать черновик владельцу → GATE 2"
    if not gate_valid(base, slug, "concepts", state):
        if last("concepts").get("decision") in ("reject", "revise"):
            return f"Новые визуальные концепции по замечанию («{last('concepts').get('reason')}») → GATE 3"
        if concept_count(base, slug) is None:
            return "Референсы и визуальные концепции (visuals/concepts.md, строка count: N) → GATE 3"
        return "Показать концепции владельцу → GATE 3"
    if not gate_valid(base, slug, "visuals", state):
        if concept_count(base, slug) == 0:
            return "Изображения не нужны: journal.py visuals-none"
        if last("visuals").get("decision") in ("reject", "revise"):
            return f"Переделать изображения по замечанию («{last('visuals').get('reason')}»); концепция остаётся утверждённой → GATE 4"
        if not list((folder / "visuals" / "final").glob("*")):
            return "Сделать изображения по утверждённым концепциям в visuals/final/"
        return "Показать готовые визуалы владельцу → GATE 4"
    site = state["publications"].get("site") or {}
    if site.get("status") != "live":
        if not state.get("web") or not web_md(Path(state["web"]), slug).exists():
            return "Собрать статью в smr-web: journal.py assemble --web <путь>"
        build = state["checks"].get("build") or {}
        current = gate_sha(base, slug, "site", state)
        if build.get("result") != "ok" or build.get("sha") != current:
            return "Проверить сборку: journal.py check"
        preview = state["checks"].get("preview") or {}
        if preview.get("result") != "ok" or preview.get("sha") != current:
            return "Открыть предпросмотр (npm run dev → ai.localhost:3000/<slug>) и записать check-record preview"
        if not gate_valid(base, slug, "site", state):
            return "Попросить отдельное разрешение на публикацию сайта → GATE 5"
        if site.get("status") in (None, ""):
            return "journal.py publish-prepare, затем коммит файлов статьи и деплой smr-web"
        return f"Сайт: {site['status']}. Задеплоить, затем verify-live и publish-record site live"
    if state.get("telegram_planned", True):
        telegram = state["publications"].get("telegram") or {}
        if telegram.get("status") == "posted":
            return "Готово"
        if not gate_valid(base, slug, "telegram", state):
            if not (folder / "telegram.md").exists():
                return "Написать Telegram-анонс (telegram.md) через writer → GATE 6"
            return "Показать анонс и попросить отдельное разрешение на Telegram → GATE 6"
        return "Опубликовать анонс доступным способом и записать publish-record telegram"
    return "Готово"


def cmd_status(args) -> None:
    base = resolve_base(args.base)
    meta = require_base(base)
    slugs = [args.slug] if args.slug else sorted(p.name for p in (base / "articles").iterdir() if (p / "state.json").exists())
    if not args.slug:
        proposed = [t for t in load_topics(base) if t.get("status") == "proposed"]
        auto = meta["discovery"]["auto"]
        print(f"База: {base}")
        print(f"Автопоиск: {'включён' if auto.get('enabled') else 'не активен'}")
        print(f"Темы ждут решения владельца (GATE 1): {len(proposed)}")
        for topic in proposed:
            print(f"  - {topic['id']} · {topic['title']}")
    for slug in slugs:
        state = load_state(base, slug)
        gates = " ".join(
            f"{g}:{'✓' if gate_valid(base, slug, g, state) else (state['gates'].get(g) or {}).get('decision', '—')}"
            for g in ARTICLE_GATES
        )
        print(f"\n[{slug}] {state['title']} · {state['format']} · проверка: {state['depth']}")
        print(f"  {gates}")
        print(f"  Дальше: {next_action(base, slug, state)}")
    if not slugs and not args.slug:
        print("Статей в работе нет.")


# ---------------------------------------------------------------- CLI

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="journal.py", description="SMR Journal: состояние и проверки")
    parser.add_argument("--base", help="рабочая база (иначе SMR_JOURNAL_BASE или ~/.config/smr-journal)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init"); p.add_argument("--base", dest="base", required=True)
    p.add_argument("--remember", action="store_true"); p.set_defaults(func=cmd_init)
    sub.add_parser("where").set_defaults(func=cmd_where)
    p = sub.add_parser("status"); p.add_argument("--slug"); p.set_defaults(func=cmd_status)
    p = sub.add_parser("decisions"); p.add_argument("--last", type=int, default=20); p.set_defaults(func=cmd_decisions)

    p = sub.add_parser("sources-add"); p.add_argument("--kind", choices=("repo", "github", "notes", "articles", "telegram"), required=True)
    p.add_argument("--path", required=True); p.add_argument("--label"); p.add_argument("--access", default="private")
    p.set_defaults(func=cmd_sources_add)
    p = sub.add_parser("scan"); p.add_argument("--days", type=int, default=30); p.add_argument("--limit", type=int, default=40)
    p.add_argument("--web"); p.set_defaults(func=cmd_scan)

    p = sub.add_parser("run-open"); p.add_argument("--mode", choices=("manual", "auto"), default="manual")
    p.add_argument("--signals"); p.set_defaults(func=cmd_run_open)
    p = sub.add_parser("topic-add"); p.add_argument("--run", required=True); p.add_argument("--file", required=True)
    p.set_defaults(func=cmd_topic_add)
    p = sub.add_parser("run-close"); p.add_argument("--run", required=True); p.add_argument("--note")
    p.add_argument("--gap", action="append"); p.add_argument("--question", action="append"); p.set_defaults(func=cmd_run_close)
    p = sub.add_parser("dupes"); p.add_argument("--title", required=True); p.add_argument("--web")
    p.add_argument("--top", type=int, default=5); p.set_defaults(func=cmd_dupes)
    p = sub.add_parser("topics"); p.add_argument("--status"); p.set_defaults(func=cmd_topics)

    p = sub.add_parser("decide"); p.add_argument("gate", choices=("topic",) + ARTICLE_GATES)
    p.add_argument("decision", choices=DECISIONS); p.add_argument("--topic"); p.add_argument("--slug")
    p.add_argument("--quote"); p.add_argument("--reason"); p.set_defaults(func=cmd_decide)

    p = sub.add_parser("article-start"); p.add_argument("--topic", required=True); p.add_argument("--slug", required=True)
    p.add_argument("--format", choices=FORMATS); p.add_argument("--depth", choices=("light", "standard", "full"))
    p.add_argument("--category", choices=CATEGORIES); p.set_defaults(func=cmd_article_start)
    p = sub.add_parser("claims-check"); p.add_argument("--slug", required=True); p.set_defaults(func=cmd_claims_check)
    p = sub.add_parser("visuals-none"); p.add_argument("--slug", required=True); p.set_defaults(func=cmd_visuals_none)
    p = sub.add_parser("telegram-skip"); p.add_argument("--slug", required=True); p.add_argument("--reason", required=True)
    p.set_defaults(func=cmd_telegram_skip)

    p = sub.add_parser("assemble"); p.add_argument("--slug", required=True); p.add_argument("--web", required=True)
    p.set_defaults(func=cmd_assemble)
    p = sub.add_parser("sync-from-web"); p.add_argument("--slug", required=True); p.add_argument("--web")
    p.set_defaults(func=cmd_sync_from_web)
    p = sub.add_parser("check"); p.add_argument("--slug", required=True); p.add_argument("--web")
    p.add_argument("--allow-placeholders", action="store_true"); p.add_argument("--no-parser", action="store_true")
    p.set_defaults(func=cmd_check)
    p = sub.add_parser("check-record"); p.add_argument("--slug", required=True)
    p.add_argument("--kind", choices=("preview",), required=True); p.add_argument("--result", choices=("ok", "fail"), required=True)
    p.add_argument("--note", required=True); p.set_defaults(func=cmd_check_record)

    p = sub.add_parser("publish-prepare"); p.add_argument("--slug", required=True); p.add_argument("--date")
    p.set_defaults(func=cmd_publish_prepare)
    p = sub.add_parser("publish-record"); p.add_argument("--slug", required=True)
    p.add_argument("--target", choices=("site", "telegram"), required=True)
    p.add_argument("--status", choices=("live", "failed", "not_deployed", "posted", "not_posted"), required=True)
    p.add_argument("--url"); p.add_argument("--commit"); p.add_argument("--note"); p.set_defaults(func=cmd_publish_record)
    p = sub.add_parser("verify-live"); p.add_argument("--slug", required=True); p.add_argument("--url", required=True)
    p.add_argument("--allow-placeholders", action="store_true"); p.set_defaults(func=cmd_verify_live)

    p = sub.add_parser("auto"); p.add_argument("action", choices=("status", "configure", "record-schedule", "disable"))
    p.add_argument("--schedule"); p.add_argument("--channel"); p.add_argument("--budget"); p.add_argument("--quote")
    p.add_argument("--schedule-id"); p.set_defaults(func=cmd_auto)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except JournalError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
