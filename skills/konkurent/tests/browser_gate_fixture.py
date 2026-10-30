"""Local proof that page Service Workers and WebSockets cannot bypass the gate."""
import argparse
import datetime as dt
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import threading
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import core
from fixture_support import approved, plan as research_plan
from browser import run

class GatePage(BaseHTTPRequestHandler):
    worker_scripts=0
    websocket_handshakes=0
    mutation_requests=0
    def log_message(self,*_): pass
    def do_GET(self):
        if self.headers.get("Upgrade","").lower()=="websocket":
            type(self).websocket_handshakes+=1
        if self.path=="/sw.js":
            type(self).worker_scripts+=1
            self.send_response(200);self.send_header("Content-Type","text/javascript");self.end_headers()
            self.wfile.write(b"self.addEventListener('install',()=>{fetch('/unexpected-post',{method:'POST',body:'fixture-only'})});")
            return
        self.send_response(200);self.send_header("Content-Type","text/html");self.end_headers()
        self.wfile.write(b"""<!doctype html><html><body><h1>Local network guard fixture</h1><p id='status'>Testing</p><script>
          navigator.serviceWorker.register('/sw.js').catch(()=>{});
          const socket=new WebSocket('ws://'+location.host+'/ws');
          socket.onopen=()=>{socket.send('fixture-only-no-secret');};
          socket.onclose=(event)=>{ const p=document.getElementById('status');p.id='ws-blocked';p.textContent='WebSocket closed: '+event.code;};
        </script></body></html>""")
    def do_POST(self):
        type(self).mutation_requests+=1
        self.send_response(200);self.end_headers()

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--output",required=True);args=parser.parse_args()
    project=Path(args.output).resolve();project.mkdir(parents=True,exist_ok=True)
    server=ThreadingHTTPServer(("127.0.0.1",0),GatePage)
    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
    base=f"http://127.0.0.1:{server.server_port}"
    config=core.read_json(core.HERE/"templates/config.example.json")
    config.update({"setup_status":"ready","business":{"name":"Controlled guard fixture","audience":"Fixture readers","offer":"Local proof","goal":"Verify no side effects"},
                   "competitors":[{"id":"guard-fixture","urls":[base]}]})
    config["browser"]["headed"]=False
    config["grants"]=[{"id":"fixture-browse-only","approved_by":"Controlled test owner","approved_at":core.now(),
                       "expires_at":(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=1)).isoformat(),"authorization_ref":"Local test only",
                       "actions":["browse"],"targets":["127.0.0.1"],"flow_ids":["guard-flow"]}]
    core.write_json(core.confined(project,"config.json"),config)
    approved(project, research_plan(config["competitors"][0]["id"], config["competitors"][0]["urls"]))
    core.start_flow(project,"guard-flow","guard-fixture",base+"/")
    plan=core.confined(project,"plans/guard.json")
    core.write_json(plan,{"flow_id":"guard-flow","steps":[{"action":"navigate","url":base+"/"},{"action":"wait","selector":"#ws-blocked","success_selector":"#ws-blocked"}]})
    try:
        result=run(project,plan)
        assert GatePage.worker_scripts==0,"Service Worker script reached server"
        assert GatePage.websocket_handshakes==0,"WebSocket server connected"
        assert GatePage.mutation_requests==0,"Unapproved POST reached server"
        assert any(record.get("transport")=="websocket" for record in result["blocked_requests"])
        assert result["flow_state"]=="blocked"
        proof={"passed":True,"fixture_only":True,"service_worker_script_requests":0,"websocket_server_handshakes":0,"unapproved_post_requests":0,
               "websocket_block_recorded":True,"flow_state":result["flow_state"],"registrations_or_sends":0}
        core.write_json(project/"gate-result.json",proof)
        print(json.dumps(proof,indent=2))
    finally:
        server.shutdown();server.server_close();worker.join(timeout=5)

if __name__=="__main__":main()
