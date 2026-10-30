"""Dedicated IMAP/SMTP adapter. Credentials come from environment, never the package."""
from __future__ import annotations
import argparse
from email import policy
from email.parser import BytesParser
from email.message import EmailMessage
from email.utils import getaddresses, parsedate_to_datetime
import datetime as dt
from html.parser import HTMLParser
import imaplib
import json
import os
from pathlib import Path
import re
import smtplib
import ssl
from urllib.parse import urlparse
from core import append_event, confined, evidence, load_config, now, read_json, require_permission, safe_url, store, write_json, verify_report

class Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.links = []
    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links += [v for k, v in attrs if k == "href" and v]

def parse_message(raw, expected_recipient, sender_domains, allowed_link_hosts, not_before=None, allow_local_http=False):
    message = BytesParser(policy=policy.default).parsebytes(raw)
    sender = getaddresses(message.get_all("From", []))
    recipients = getaddresses(message.get_all("To", []) + message.get_all("Delivered-To", []))
    if not any(address.lower() == expected_recipient.lower() for _, address in recipients):
        raise ValueError("Message is not addressed to the dedicated research identity")
    if len(sender) != 1 or sender[0][1].rsplit("@", 1)[-1].lower() not in sender_domains:
        raise ValueError("Unexpected sender domain")
    date = parsedate_to_datetime(message["Date"]) if message.get("Date") else None
    if not_before and (not date or date.tzinfo is None or date < not_before):
        raise ValueError("Stale/missing message date: not evidence for the current registration")
    texts, urls = [], []
    for part in message.walk():
        if part.get_content_disposition() == "attachment" or part.get_content_maintype() != "text":
            continue
        content = part.get_content()
        if isinstance(content, str):
            texts.append(content)
            if part.get_content_type() == "text/html":
                parser = Links(); parser.feed(content); urls += parser.links
    body = "\n".join(texts)
    urls += re.findall(r"https?://[^\s<>\"']+", body)
    allowed, rejected = [], []
    for url in dict.fromkeys(urls):
        url = url.rstrip(".,)")
        parsed = urlparse(url)
        safe_scheme = parsed.scheme == "https" or (allow_local_http and parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost"})
        if safe_scheme and not parsed.username and not parsed.password and parsed.hostname in allowed_link_hosts:
            allowed.append(url)
        else:
            try:
                rejected.append(safe_url(url))
            except ValueError:
                rejected.append("unsupported or credential-bearing URL")
    codes = re.findall(r"(?:code|код|otp|verification)[^\d\n]{0,30}(\d{4,8})\b", body, re.I)
    return {"subject": str(message.get("Subject", "")), "sender": sender[0][1], "date": date.isoformat() if date else None,
            "text": body, "verification_urls": allowed, "rejected_urls": rejected, "codes": list(dict.fromkeys(codes)),
            "sender_authentication": "Header filtering only; this is not proof of sender authenticity. Check provider authentication headers and expected funnel context."}

def credentials(config):
    mail = config["email"]
    if not mail.get("enabled") or not mail.get("dedicated_account_confirmed"):
        raise ValueError("A separately authorized research mailbox is required")
    username, password = os.getenv(mail["username_env"]), os.getenv(mail["password_env"])
    if not username or not password:
        raise ValueError("Mailbox environment credentials are missing; do not put them into the config")
    return mail, username, password

def fetch(project, flow_id, since, allowed_hosts, limit=20):
    config = load_config(project)
    mail, username, password = credentials(config)
    require_permission(config, "mail_read", mail["imap_host"], flow_id)
    expected = config["identity"]["email"]
    if not expected:
        raise ValueError("The recipient must confirm the actual dedicated email address")
    if not 1 <= limit <= 20:
        raise ValueError("Read at most 20 recent emails per run")
    not_before = dt.datetime.fromisoformat(since.replace("Z", "+00:00"))
    if not_before.tzinfo is None:
        raise ValueError("--since requires a timezone")
    for host in allowed_hosts:
        require_permission(config, "confirm_email", "https://" + host, flow_id)
    from research import action_scope, reserve, finish
    competitor, module, source = action_scope(project, "mail_read", mail["imap_host"], flow_id)
    request_key, _, fresh = reserve(project, competitor, module, source, {"flow": flow_id, "since": since, "limit": limit, "allowed_hosts": sorted(allowed_hosts)})
    if not fresh: raise ValueError("Mailbox step already attempted; inspect local evidence")
    fetched = []
    with imaplib.IMAP4_SSL(mail["imap_host"], int(mail.get("imap_port", 993)), ssl_context=ssl.create_default_context(), timeout=30) as client:
        client.login(username, password)
        status, _ = client.select(mail.get("mailbox", "INBOX"), readonly=True)
        if status != "OK":
            raise ValueError("Could not select the dedicated mailbox")
        sender_domains = mail.get("expected_sender_domains", [])
        if not sender_domains or any(not re.fullmatch(r"[a-z0-9.-]+", domain) for domain in sender_domains):
            raise ValueError("Configure exact expected sender domains before mailbox access")
        matching_uids = set()
        for domain in sender_domains:
            status, data = client.uid("search", None, "SINCE", not_before.strftime("%d-%b-%Y"), "FROM", '"@' + domain + '"')
            if status != "OK":
                raise ValueError("Mailbox filtered search failed")
            matching_uids.update(data[0].split())
        for uid in sorted(matching_uids, key=int)[-limit:]:
            status, records = client.uid("fetch", uid, "(BODY.PEEK[])")
            if status != "OK":
                continue
            raw = next((r[1] for r in records if isinstance(r, tuple)), None)
            if raw is None or len(raw) > 2_000_000:
                continue
            try:
                parsed = parse_message(raw, expected, mail["expected_sender_domains"], allowed_hosts, not_before)
            except ValueError:
                continue
            record = evidence(project, raw, "email", "", "Dedicated mailbox message; private local evidence")
            private_path = confined(project, "mail/" + uid.decode() + "-" + record["id"] + ".json")
            write_json(private_path, {"uid": uid.decode(), **parsed, "evidence_id": record["id"]})
            fetched.append({"uid": uid.decode(), "evidence_id": record["id"], "private_file": str(private_path),
                            "verification_links": len(parsed["verification_urls"]), "codes": len(parsed["codes"])})
    finish(project, request_key, "ok", matched=len(fetched))
    append_event(project, {"type": "mail_read", "flow_id": flow_id, "matched_messages": len(fetched)})
    return {"matched": fetched, "account_created": False, "links_followed": False}

def send_report(project, report_path, subject):
    config = load_config(project)
    mail, username, password = credentials(config)
    recipient = config["delivery"].get("email_to", "")
    if config["delivery"].get("mode") != "email" or not recipient:
        raise ValueError("Owner email delivery is not configured")
    require_permission(config, "deliver_email", recipient)
    report = Path(report_path).resolve()
    accepted = verify_report(project, report)
    message = EmailMessage()
    message["From"] = config["identity"]["email"]
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(report.read_text(encoding="utf-8"))
    with smtplib.SMTP_SSL(mail["smtp_host"], int(mail.get("smtp_port", 465)), context=ssl.create_default_context(), timeout=30) as client:
        client.login(username, password)
        rejected = client.send_message(message)
    if rejected:
        raise ValueError("SMTP rejected one or more recipients")
    receipt = {"type": "report_email", "at": now(), "report": str(report.relative_to(store(project))),
               "report_sha256": accepted["sha256"], "provider_accepted": True, "recipient_read": "unverified"}
    append_event(project, receipt)
    return receipt

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("read"); p.add_argument("--flow", required=True); p.add_argument("--since", required=True); p.add_argument("--link-host", action="append", default=[]); p.add_argument("--limit", type=int, default=20)
    p = sub.add_parser("send-report"); p.add_argument("--report", required=True); p.add_argument("--subject", default="Конкурентная разведка: результаты исследования")
    args = parser.parse_args()
    try:
        result = fetch(args.project, args.flow, args.since, args.link_host, args.limit) if args.command == "read" else send_report(args.project, args.report, args.subject)
        print(json.dumps(result, ensure_ascii=False, indent=2)); return 0
    except Exception as exc:
        # Providers can include tokens/credentials/message bodies in error text.
        print(json.dumps({"error_type": type(exc).__name__, "action": args.command, "completed": False, "detail": "Check configuration/authorization/provider locally; no credential or message body is printed."})); return 1

if __name__ == "__main__":
    raise SystemExit(main())
