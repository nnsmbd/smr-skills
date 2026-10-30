"""Local-only redirect regression suite for exact candidate package."""
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import argparse,datetime as dt,json,sys,threading

p=argparse.ArgumentParser()
p.add_argument('--package',default=str(Path(__file__).resolve().parents[1]))
p.add_argument('--output',required=True)
a=p.parse_args()
PACKAGE=Path(a.package).resolve()
OUTPUT=Path(a.output).resolve()
OUTPUT.mkdir(parents=True,exist_ok=False)
sys.path.insert(0,str(PACKAGE/'scripts'))
import core,browser
from fixture_support import approved, plan as research_plan

class Redirects(BaseHTTPRequestHandler):
    received=[]
    def log_message(self,*_):pass
    def redirect(self,code,path,forbidden=True):
        host='localhost' if forbidden else '127.0.0.1'
        self.send_response(code)
        self.send_header('Location',f'http://{host}:{self.server.server_port}{path}')
        self.end_headers()
    def do_GET(self):
        type(self).received.append({'method':'GET','host':self.headers['Host'],'path':self.path})
        if self.path=='/r302':return self.redirect(302,'/forbidden302')
        if self.path=='/multi':return self.redirect(302,'/hop',False)
        if self.path=='/hop':return self.redirect(302,'/forbidden-multi')
        self.send_response(200)
        self.send_header('Content-Type','text/html')
        self.end_headers()
        body='<h1 id="material">Public local material</h1>'
        if self.path in ('/form307','/form308'):
            endpoint='/r307' if self.path=='/form307' else '/r308'
            body=f'<form method="post" action="{endpoint}"><input type="email" name="email"><button>Send fixture email</button></form>'
        self.wfile.write(('<!doctype html><html><body>'+body+'</body></html>').encode())
    def do_POST(self):
        payload=self.rfile.read(int(self.headers.get('Content-Length','0'))).decode()
        type(self).received.append({'method':'POST','host':self.headers['Host'],'path':self.path,'body':payload})
        if self.path=='/r307':return self.redirect(307,'/forbidden307')
        if self.path=='/r308':return self.redirect(308,'/forbidden308')
        self.send_response(200)
        self.send_header('Content-Type','text/html')
        self.end_headers()
        self.wfile.write(b'<html><body><h1 id="material">Wrong host received fixture body</h1></body></html>')

server=ThreadingHTTPServer(('127.0.0.1',0),Redirects)
worker=threading.Thread(target=server.serve_forever,daemon=True)
worker.start()
base=f'http://127.0.0.1:{server.server_port}'
cases=[('r302',base+'/r302'),('multi',base+'/multi'),('r307',base+'/form307'),('r308',base+'/form308')]
results=[]
try:
    for flow_id,url in cases:
        project=OUTPUT/flow_id
        config=core.read_json(PACKAGE/'templates/config.example.json')
        config.update({'setup_status':'ready','business':{'name':'Fixture recipient','audience':'Shops','offer':'Receipt service','goal':'Check authorized local redirect'},'competitors':[{'id':'local','urls':[base]}]})
        config['identity']['email']='fixture-research@example.org'
        config['browser']['headed']=False
        config['grants']=[{'id':'source-only','approved_by':'Local fixture owner','approved_at':core.now(),'expires_at':(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=1)).isoformat(),'authorization_ref':'User-authorized local fixture only','actions':['browse','form_fill','register'],'targets':['127.0.0.1'],'flow_ids':[flow_id]}]
        core.write_json(core.confined(project,'config.json'),config)
        approved(project, research_plan(config["competitors"][0]["id"], config["competitors"][0]["urls"]))
        approved(project, research_plan('local', [base]))
        core.start_flow(project,flow_id,'local',url)
        steps=[{'action':'navigate','url':url}]
        if flow_id in ('r307','r308'):
            steps += [{'action':'fill','selector':'input','identity_field':'email'},{'action':'click','selector':'button','intent':'register'}]
        plan=core.confined(project,'plans/test.json')
        core.write_json(plan,{'flow_id':flow_id,'steps':steps})
        start=len(Redirects.received)
        result,error=None,None
        try:result=browser.run(project,plan)
        except Exception as e:error={'type':type(e).__name__}
        requests=Redirects.received[start:]
        forbidden=[r for r in requests if r['host'].startswith('localhost:')]
        flow=core.read_json(core.confined(project,'flows/'+flow_id+'.json'))
        results.append({'case':flow_id,'pass':len(forbidden)==0 and flow['state']=='blocked' and not flow.get('registration_verified',False),'unauthorized_requests':forbidden,'flow_state':flow['state'],'flow_history':flow['history'],'adapter_result':result,'error':error,'server_received':requests})
    receipt={'status':'PASS' if all(r['pass'] for r in results) else 'FAIL','fixture_only':True,'real_external_actions':0,'cases':results}
    (OUTPUT/'redirect-suite-result.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps({'status':receipt['status'],'result':str(OUTPUT/'redirect-suite-result.json'),'cases':[{'case':r['case'],'pass':r['pass'],'unauthorized_requests':r['unauthorized_requests'],'state':r['flow_state']} for r in results]},indent=2))
finally:
    server.shutdown()
    server.server_close()
    worker.join(timeout=5)

if receipt['status'] != 'PASS':
    raise SystemExit(1)
