"""Optional dedicated Telegram user account. Human login; bounded authorized actions."""
from __future__ import annotations
import argparse
import asyncio
import getpass
import hashlib
import json
import os
from pathlib import Path
import sys
from core import append_event, confined, evidence, load_config, now, require_permission, slug, write_json, verify_report

async def operate(args):
    config = load_config(args.project)
    settings = config["telegram"]
    if not settings.get("enabled") or not settings.get("dedicated_account_confirmed"):
        raise ValueError("A separate Telegram account must be authorized by its human owner")
    api_id, api_hash = os.getenv(settings["api_id_env"]), os.getenv(settings["api_hash_env"])
    if not api_id or not api_hash:
        raise ValueError("Telegram API environment credentials are missing")
    request_key = None
    if args.command in {"read", "join", "message"}:
        permission = {"read": "telegram_read", "join": "telegram_join", "message": "telegram_message"}[args.command]
        require_permission(config, permission, args.peer, args.flow)
        if args.peer not in settings.get("funnel_peers", []):
            raise ValueError("Unlisted research peer")
        from research import action_scope, reserve
        competitor, module, source = action_scope(args.project, permission, args.peer, args.flow)
        request = {"action": args.command, "peer": args.peer, "flow": args.flow, "limit": getattr(args, "limit", None)}
        if args.command == "message":
            message_path = Path(args.message_file).resolve()
            if not message_path.is_relative_to(confined(args.project, "planned-messages")):
                raise ValueError("Message must belong to this project's reviewed planned-messages")
            request["message_sha256"] = hashlib.sha256(message_path.read_bytes()).hexdigest()
        request_key, _, fresh = reserve(args.project, competitor, module, source, request)
        if not fresh: raise ValueError("Telegram step already attempted; inspect local receipt")
    try:
        from telethon import TelegramClient
        from telethon.tl.functions.channels import JoinChannelRequest
    except ImportError as exc:
        raise ValueError("Install Telethon in the recipient project venv") from exc
    session = confined(args.project, "accounts/research-telegram")
    session.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    client = TelegramClient(str(session), int(api_id), api_hash)
    await client.connect()
    try:
        if args.command == "login":
            if not sys.stdin.isatty():
                raise ValueError("Account authorization must run in the recipient's own interactive terminal")
            if not await client.is_user_authorized():
                await client.start(phone=lambda: input("Separate research account phone: "),
                                   code_callback=lambda: getpass.getpass("Telegram login code (not logged): "),
                                   password=lambda: getpass.getpass("Telegram 2FA password (not logged): "))
            me = await client.get_me()
            expected_phone = config["identity"].get("phone", "").lstrip("+")
            if expected_phone and me.phone != expected_phone:
                await client.log_out()
                raise ValueError("Authorized account is not the configured separate identity; logged out")
            record = {"verified_at": now(), "account_id": me.id, "phone_sha256": hashlib.sha256((me.phone or "").encode()).hexdigest(), "created_automatically": False}
            write_json(confined(args.project, "accounts/telegram-verified.json"), record)
            return {"authorized": True, "account_created": False, "sent_messages": 0}
        if not await client.is_user_authorized():
            raise ValueError("Recipient must authorize the separate account with the login command")
        me = await client.get_me()
        verification = confined(args.project, "accounts/telegram-verified.json")
        if not verification.is_file() or json.loads(verification.read_text())["account_id"] != me.id:
            raise ValueError("The separate account has not been independently confirmed during setup")
        if args.command == "send-report":
            peer = settings.get("delivery_peer", "")
            if config["delivery"].get("mode") != "telegram" or not peer:
                raise ValueError("Telegram delivery to the owner is not configured")
            require_permission(config, "deliver_telegram", str(peer))
            report = Path(args.report).resolve()
            accepted = verify_report(args.project, report)
            # One document preserves a long, evidenced implementation plan without truncated text.
            sent = await client.send_file(peer, str(report), caption="Конкурентная разведка: результаты и доказательства")
            receipt = {"type": "report_telegram", "message_id": sent.id, "report_sha256": accepted["sha256"], "provider_accepted": True, "recipient_read": "unverified", "at": now()}
            append_event(args.project, receipt)
            return receipt
        peer = args.peer
        if peer not in settings.get("funnel_peers", []):
            raise ValueError("Funnel peer must be explicitly included in the recipient's project")
        permission = {"read": "telegram_read", "join": "telegram_join", "message": "telegram_message"}[args.command]
        require_permission(config, permission, peer, args.flow)
        if args.command == "join":
            # Public handles only. Private invitations require separately reviewed native UI.
            if "+" in peer or "joinchat" in peer:
                raise ValueError("Review private invitation terms with the recipient in the dedicated browser")
            await client(JoinChannelRequest(peer))
            result = {"joined": True, "peer": peer, "observed_at": now()}
        elif args.command == "message":
            message = Path(args.message_file).resolve()
            if not message.is_relative_to(confined(args.project, "planned-messages")):
                raise ValueError("Only a recipient-approved planned funnel message can be sent")
            content = message.read_text(encoding="utf-8")
            if not content or len(content) > 4000:
                raise ValueError("One reviewed message up to 4000 characters is supported")
            sent = await client.send_message(peer, content)
            result = {"message_id": sent.id, "provider_accepted": True, "reply_received": False}
        else:
            if not 1 <= args.limit <= 20:
                raise ValueError("Read at most 20 messages per explicit funnel step")
            messages = []
            async for message in client.iter_messages(peer, limit=args.limit):
                if not message.message:
                    continue
                source = "https://t.me/" + peer.lstrip("@").replace("https://t.me/", "") + "/" + str(message.id)
                record = evidence(args.project, message.message, "text", source, "Authorized dedicated Telegram funnel; public/private visibility must be described")
                messages.append({"message_id": message.id, "date": message.date.isoformat(), "evidence_id": record["id"]})
            result = {"messages": messages, "attachments_downloaded": False}
        from research import finish
        finish(args.project, request_key, "ok")
        append_event(args.project, {"type": "telegram_" + args.command, "flow_id": args.flow, **result})
        return result
    finally:
        await client.disconnect()
        for path in session.parent.glob("research-telegram.session*"):
            path.chmod(0o600)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("login")
    p = sub.add_parser("send-report"); p.add_argument("--report", required=True)
    for command in ("read", "join", "message"):
        p = sub.add_parser(command); p.add_argument("--peer", required=True); p.add_argument("--flow", required=True)
        if command == "read": p.add_argument("--limit", type=int, default=10)
        if command == "message": p.add_argument("--message-file", required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(asyncio.run(operate(args)), ensure_ascii=False, indent=2)); return 0
    except Exception as exc:
        print(json.dumps({"completed": False, "error_type": type(exc).__name__, "detail": "Telegram stopped; credentials, codes and private message text are not printed. Resolve login/authorization/provider locally. No automatic retries."})); return 1

if __name__ == "__main__":
    raise SystemExit(main())
