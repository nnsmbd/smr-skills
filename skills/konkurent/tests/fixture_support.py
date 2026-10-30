"""Synthetic approval helper; never imports user state or credentials."""
import datetime as dt
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import core
import research

def plan(competitor="fixture", urls=None, max_credits=8, mode="adaptive"):
    return {"schema_version": 2, "id": "fixture-study", "mode": mode, "fixture_only": True,
            "brief": {"business": "Учебная лавка", "audience": "Покупатели подарков", "offer": "Подарочные наборы", "goal": "Понять, как объяснять состав и доставку"},
            "geo": ["UZ"], "period": {"label": "Учебный снимок на дату запуска"},
            "budget": {"expected_credits": 3, "max_credits": max_credits},
            "sources": {"scrapecreators": {"docs_checked_at": dt.datetime.now(dt.timezone.utc).date().isoformat(), "docs_url": "https://docs.scrapecreators.com/v1/facebook/adlibrary/company/ads/", "request_credit_ceiling": 1}},
            "deliverable": "Один REPORT.md с примерами, гипотезами и границами проверки",
            "competitors": [{"id": competitor, "name": "Учебный конкурент", "type": "прямой", "reason": "Похожее предложение и GEO", "identity": {"confidence": "confirmed", "verification_ref": "synthetic-control", "urls": urls or ["https://example.org/"], "page_id": "10001", "expected_handles": ["fixture_shop"], "queries": ["Учебный конкурент"]}, "targets": ["example.org", "imap.example.org", "127.0.0.1", "@fixture"], "modules": {"ads": {"depth": "scan", "sources": ["scrapecreators"], "max_units": 8, "max_pages": 4, "operations": ["companies", "company_ads", "details"]}, "funnel": {"depth": "sample", "sources": ["browser", "mail", "telegram"], "max_units": 20}}}]}

def prepare_business(project, proposal):
    path = core.confined(project, "research/business/current.json")
    if not path.exists() or core.read_json(path)["brief"] != proposal["brief"]:
        ev = core.evidence(project, __import__("json").dumps(proposal["brief"], ensure_ascii=False), "text", "https://example.org/brief", "Synthetic owner brief, not a real interview")
        research.record_business(project, proposal["brief"], [ev["id"]])

def approved(project, proposal=None):
    proposal = proposal or plan()
    prepare_business(project, proposal)
    record = research.propose(project, proposal)
    research.approve(project, record["version"], record["digest"], "Synthetic test owner", "fixture-only-explicit-decision")
    return record

def ads_page(items, cursor=None, count=2, charge=1):
    import json
    return json.dumps({"success": True, "credits_charged": charge, "count": count, "cursor": cursor, "results": items}, ensure_ascii=False).encode()

def ad(identifier="20001", body="Состав набора и срок доставки до заказа", format="IMAGE", **changes):
    value = {"ad_archive_id": identifier, "page_id": "10001", "is_active": True, "start_date": 1700000000, "end_date": 1700000001, "publisher_platform": ["facebook", "instagram"], "snapshot": {"body": {"text": body}, "title": "Подарок без лишних вопросов", "cta_text": "Подробнее", "link_url": "https://example.org/gifts", "display_format": format, "images": [{"original_image_url": "https://media.example.org/image.jpg?expires=fixture"}], "videos": [], "cards": []}}
    value.update(changes)
    return value
