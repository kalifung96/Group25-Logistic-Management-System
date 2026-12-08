"""Run against a fresh local demo server; creates fictional demonstration records."""
import json
import argparse
import urllib.request
import urllib.error
from pathlib import Path

parser=argparse.ArgumentParser(description='HTTP checks against a running Group25 v3 server')
parser.add_argument('--base-url',default='http://127.0.0.1:8000')
parser.add_argument('--output',type=Path,default=Path(__file__).resolve().parents[1]/'evidence/http-smoke-v3.json')
args=parser.parse_args()
base=args.base_url.rstrip('/')
evidence=[]
def call(path,data=None,token='',expected=200):
    req=urllib.request.Request(base+path,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json','Authorization':'Bearer '+token})
    try:
        with urllib.request.urlopen(req,timeout=10) as r:code,body=r.status,r.read()
    except urllib.error.HTTPError as e:code,body=e.code,e.read()
    except urllib.error.URLError as e:
        raise SystemExit(f'Cannot connect to {base}: {e.reason}. Start app.py on the same port, or run python3 verify.py.')
    if code!=expected:
        raise SystemExit(f'{base}{path}: expected {expected}, received {code}: {body.decode()}. Check the app.py terminal traceback.')
    evidence.append({'method':'POST' if data is not None else 'GET','path':path,'status':code,'body':json.loads(body) if path.startswith('/api/') else 'HTML served'})
    return json.loads(body) if path.startswith('/api/') else body

health=call('/api/health')
assert health.get('application')=='group25-logistics' and health.get('version')=='3.0-ai-transport', 'Wrong server or old version; start the v3 app'
call('/')
call('/api/dashboard',expected=401)
tokens={u:call('/api/login',{'username':u,'password':'DemoPass123!'})['token'] for u in ['alice','dispatch','courier']}
oid=call('/api/orders',{'address':'FICTIONAL demo address','delivery_zone':'Mong Kok','items':[{'product_id':1,'quantity':2}]},tokens['alice'])['order_id']
sid=call('/api/shipments',{'order_id':oid,'courier_id':4,'distance_km':18.5,'weight_kg':2.0,'service_type':'standard'},tokens['dispatch'])['shipment_id']
call('/api/tracking',{'shipment_id':sid,'status':'in_transit','note':'HTTP demonstration transit'},tokens['courier'])
ai=call('/api/ai/estimate',{'shipment_id':sid},tokens['alice'])
assert ai.get('prediction_status')=='available',f'AI prediction missing: {ai}'
# At least two stops assigned to one courier are needed for the route demo.
second=call('/api/orders',{'address':'FICTIONAL stop B','delivery_zone':'Tsuen Wan','items':[{'product_id':1,'quantity':1}]},tokens['alice'])['order_id']
second_sid=call('/api/shipments',{'order_id':second,'courier_id':4,'distance_km':9.0,'weight_kg':1.0,'service_type':'express'},tokens['dispatch'])['shipment_id']
route=call('/api/routes/optimize',{'courier_id':4,'origin_zone':'Kowloon Bay'},tokens['dispatch'])
assert route['stop_count']==2 and route['optimized_km']<=route['baseline_km']+0.01
for status in ['exception','in_transit','delivered']:
    call('/api/tracking',{'shipment_id':sid,'status':status,'note':'HTTP demonstration '+status,'proof':'Fictional Recipient'},tokens['courier'])
d=call('/api/dashboard',token=tokens['alice'])
assert any(o['id']==oid and o['status']=='completed' for o in d['orders'])
call('/api/tracking',{'shipment_id':sid,'status':'in_transit','note':'replay'},tokens['courier'],409)
call('/api/logout',{},tokens['alice'])
call('/api/dashboard',token=tokens['alice'],expected=401)
# Tokens are secrets even in a demonstration; redact before saving evidence.
for row in evidence:
    if isinstance(row['body'],dict) and 'token' in row['body']:row['body']['token']='[REDACTED]'
out=args.output
out.parent.mkdir(parents=True,exist_ok=True)
out.write_text(json.dumps({'base_url':base,'requests_passed':len(evidence),'records':evidence},indent=2))
print(f'{len(evidence)} HTTP checks passed; full exception recovery and delivery confirmed')
