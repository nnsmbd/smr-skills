"""Transport doubles verify permission/filter/receipt behavior without network."""
import datetime as dt
from pathlib import Path
import sys
from unittest.mock import patch
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import core
import mail
import test_workflow as workflow

class Transport(unittest.TestCase):
    ev = workflow.Workflow.ev
    tearDown = workflow.Workflow.tearDown
    def setUp(self):
        workflow.Workflow.setUp(self)
        self.config["identity"]["email"]="research@example.org"
        self.config["email"].update({"enabled":True,"dedicated_account_confirmed":True,"imap_host":"imap.example.org","smtp_host":"smtp.example.org","expected_sender_domains":["example.org"]})
        self.config["delivery"].update({"mode":"email","email_to":"owner@example.org"})
        self.config["grants"][0]["actions"] += ["mail_read","deliver_email"]
        self.config["grants"][0]["targets"] += ["imap.example.org","owner@example.org"]
        core.write_json(core.confined(self.project,"config.json"),self.config)
        core.start_flow(self.project,"fixture-flow","fixture","https://example.org/")

    def test_imap_search_is_filtered_readonly_bounded_and_no_secrets_in_result(self):
        class IMAP:
            commands=[]
            def __init__(self,*a,**kw): pass
            def __enter__(self): return self
            def __exit__(self,*a): pass
            def login(self,*a): pass
            def select(self,name,readonly):
                self.commands.append(("select",name,readonly)); return "OK",[]
            def uid(self,command,*args):
                self.commands.append((command,*args))
                if command=="search": return "OK",[b"1 2"]
                return "OK",[(b"BODY",workflow.message())]
        with patch.dict("os.environ",{"RECON_EMAIL_USERNAME":"research@example.org","RECON_EMAIL_PASSWORD":"fixture-only-not-a-real-password"}), patch.object(mail.imaplib,"IMAP4_SSL",IMAP):
            result=mail.fetch(self.project,"fixture-flow",(dt.datetime.now(dt.timezone.utc)-dt.timedelta(minutes=1)).isoformat(),["example.org"],1)
        self.assertEqual(len(result["matched"]),1)
        self.assertIn(("select","INBOX",True),IMAP.commands)
        search=next(c for c in IMAP.commands if c[0]=="search")
        self.assertIn("SINCE",search); self.assertIn("FROM",search); self.assertIn('"@example.org"',search)
        fetched=[c for c in IMAP.commands if c[0]=="fetch"]
        self.assertEqual(fetched,[("fetch",b"2","(BODY.PEEK[])")])
        self.assertNotIn("private-fixture-token",str(result)); self.assertNotIn("123456",str(result))

    def test_smtp_only_sends_validated_report_to_authorized_owner(self):
        record=self.ev()
        idea={"hypothesis":"Fixture hypothesis","why_for_business":"Fixture audience","business_context":"Fixture interview","evidence_ids":[record["id"]],"implementation":"Fixture plan","metric":"Count","baseline":0,"target":1,"test_window":"Fixture","cost":0,"risk":"Fixture only"}
        report=core.build_report(self.project,[dict(idea,title=str(i)) for i in range(3)],"1 fixture","No live analysis")
        class SMTP:
            messages=[]
            def __init__(self,*a,**kw): pass
            def __enter__(self): return self
            def __exit__(self,*a): pass
            def login(self,*a): pass
            def send_message(self,message): self.messages.append(message); return {}
        with patch.dict("os.environ",{"RECON_EMAIL_USERNAME":"research@example.org","RECON_EMAIL_PASSWORD":"fixture-only-not-a-real-password"}), patch.object(mail.smtplib,"SMTP_SSL",SMTP):
            result=mail.send_report(self.project,report,"Fixture report")
            self.assertTrue(result["provider_accepted"]); self.assertEqual(result["recipient_read"],"unverified")
            self.assertEqual(SMTP.messages[0]["To"],"owner@example.org")
            report.write_text("Changed after validation")
            with self.assertRaises(ValueError): mail.send_report(self.project,report,"Changed")
            self.config["grants"] = []
            core.write_json(core.confined(self.project,"config.json"),self.config)
            with self.assertRaises(ValueError): mail.send_report(self.project,report,"Unauthorized")
        self.assertEqual(len(SMTP.messages),1)

if __name__ == "__main__": unittest.main()
