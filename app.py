"""Local educational logistics application. Python standard library only."""
import argparse
import hashlib
import hmac
import json
import secrets
import sqlite3
import time
import math
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).parent
DB = ROOT / 'logistics.db'

class Connection(sqlite3.Connection):
    def __exit__(self, *args):
        try:
            return super().__exit__(*args)
        finally:
            self.close()

def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

def connect():
    c = sqlite3.connect(DB, timeout=10, factory=Connection)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    return c

def password_hash(password, salt):
    return hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 200000).hex()

def seed():
    with connect() as c:
        c.executescript((ROOT / 'schema.sql').read_text())
        # Non-destructive migration for an existing v2 demo database.
        columns = {row['name'] for row in c.execute('PRAGMA table_info(orders)')}
        if 'delivery_zone' not in columns:
            c.execute("ALTER TABLE orders ADD COLUMN delivery_zone TEXT NOT NULL DEFAULT 'Kowloon Bay'")
        columns = {row['name'] for row in c.execute('PRAGMA table_info(shipments)')}
        for name, sql_type in [('distance_km', 'REAL'), ('weight_kg', 'REAL'), ('service_type', 'TEXT')]:
            if name not in columns:
                c.execute(f'ALTER TABLE shipments ADD COLUMN {name} {sql_type}')
        for username, role, name in [('alice','customer','Alice Customer'),('bob','customer','Bob Customer'),('dispatch','dispatcher','Dispatch Officer'),('courier','courier','Courier One'),('courier2','courier','Courier Two')]:
            salt = secrets.token_hex(16)
            c.execute('INSERT OR IGNORE INTO users(username,salt,password_hash,role,name) VALUES(?,?,?,?,?)', (username,salt,password_hash('DemoPass123!',salt),role,name))
        c.executemany('INSERT OR IGNORE INTO products(id,sku,name,stock) VALUES(?,?,?,?)', [(1,'BOX-A','Office supplies box',30),(2,'BOX-B','Household goods box',20)])

class Error(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message

def require(condition, status, message):
    if not condition:
        raise Error(status, message)

def integer(value):
    require(type(value) is int and value > 0, 400, 'A positive integer is required')
    return value

def text_field(data, key, limit=500):
    value = data.get(key)
    require(isinstance(value,str) and 0 < len(value.strip()) <= limit,400,f'{key} is required (maximum {limit} characters)')
    return value.strip()

# Approximate illustrative zone centroids (not precise addresses or live road data).
DEMO_ZONES = {
    'Central': (22.2819, 114.1589),
    'Tsim Sha Tsui': (22.2966, 114.1722),
    'Mong Kok': (22.3193, 114.1694),
    'Kowloon Bay': (22.3248, 114.2134),
    'Kwun Tong': (22.3119, 114.2258),
    'Kwai Chung': (22.3622, 114.1344),
    'Tsuen Wan': (22.3716, 114.1147),
    'Sha Tin': (22.3872, 114.1953),
}

def valid_number(value, low, high, name):
    require(not isinstance(value, bool) and isinstance(value, (int, float))
            and math.isfinite(value) and low <= value <= high,
            400, f'{name} must be between {low} and {high}')
    return float(value)

def distance_km(a, b):
    # Haversine great-circle distance; this is not actual road-routing distance.
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat, dlon = lat2-lat1, lon2-lon1
    h = math.sin(dlat/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
    return 6371.0088*2*math.asin(min(1, math.sqrt(h)))

def route_length(origin, stops):
    current = DEMO_ZONES[origin]
    total = 0.0
    for stop in stops:
        nxt = DEMO_ZONES[stop['zone']]
        total += distance_km(current, nxt)
        current = nxt
    return total

def optimized_stop_order(origin, stops):
    # Deterministic nearest neighbour followed by 2-opt local improvement.
    remaining = list(stops)
    path = []
    current = DEMO_ZONES[origin]
    while remaining:
        best = min(remaining, key=lambda x: (distance_km(current, DEMO_ZONES[x['zone']]), x['shipment_id']))
        path.append(best)
        remaining.remove(best)
        current = DEMO_ZONES[best['zone']]
    while len(path) >= 3:
        changed = False
        for i in range(len(path)-1):
            for j in range(i+2,len(path)+1):
                candidate = path[:i]+list(reversed(path[i:j]))+path[j:]
                if route_length(origin, candidate) + 1e-9 < route_length(origin, path):
                    path=candidate
                    changed=True
        if not changed:
            break
    return path

def ai_estimate(c, shipment_id, user):
    record = c.execute('''SELECT s.*,o.customer_id FROM shipments s
         JOIN orders o ON o.id=s.order_id WHERE s.id=?''',(shipment_id,)).fetchone()
    require(record is not None,404,'Shipment not found')
    require(user['role']=='dispatcher' or
            (user['role']=='customer' and record['customer_id']==user['id']) or
            (user['role']=='courier' and record['courier_id']==user['id']),403,'Shipment access denied')
    if record['status']=='assigned':
        return {'prediction_status':'not_dispatched', 'message':'AI prediction is available after the first In transit event.'}
    if record['status']=='delivered':
        return {'prediction_status':'completed','message':'Shipment has been delivered; no active ETA is shown.'}
    if record['status']=='exception':
        return {'prediction_status':'unavailable','message':'Delivery exception is active; ETA is temporarily unavailable.'}
    event=c.execute("SELECT created FROM events WHERE shipment_id=? AND status='in_transit' ORDER BY id LIMIT 1",(shipment_id,)).fetchone()
    if event is None or record['distance_km'] is None or record['weight_kg'] is None or not record['service_type']:
        return {'prediction_status':'unavailable','message':'Dispatch features are missing for this shipment.'}
    dispatch_time=datetime.fromisoformat(event['created'])
    hong_kong_time=dispatch_time.astimezone(timezone(timedelta(hours=8)))
    data={'distance_km':record['distance_km'],'weight_kg':record['weight_kg'],
          'service_type':record['service_type'],'dispatch_hour':hong_kong_time.hour,
          'dispatch_weekday':hong_kong_time.weekday()}
    try:
        from ai_module.predictor import get_predictor, PredictionUnavailableError
        prediction=get_predictor().predict(data)
    except Exception:
        # Core shipment operations must never be blocked by the optional AI service.
        return {'prediction_status':'unavailable','message':'AI model unavailable: check the optional AI dependencies/model artifact.'}
    hours=prediction['predicted_duration_hours']
    return {**prediction,'shipment_id':shipment_id,
            'estimated_delivery_utc':(dispatch_time+timedelta(hours=hours)).isoformat(timespec='seconds'),
            'estimate_basis':'Total estimated duration from first In transit event; not live time remaining.',
            'disclaimer':'Synthetic-data prototype. Not a real-world delivery guarantee.'}

def eta_estimate():
    # New deterministic demonstration estimate, not a preserved historical model.
    return (datetime.now(timezone.utc)+timedelta(hours=24)).isoformat(timespec='seconds')

def api(method, path, data=None, token=''):
    data = data or {}
    with connect() as c:
        if method == 'POST' and path == '/api/login':
            u = c.execute('SELECT * FROM users WHERE username=?',(text_field(data,'username',50),)).fetchone()
            pw = text_field(data,'password',200)
            require(u is not None and hmac.compare_digest(u['password_hash'],password_hash(pw,u['salt'])),401,'Invalid credentials')
            session = secrets.token_urlsafe(32)
            c.execute('INSERT INTO sessions VALUES(?,?,?)',(session,u['id'],time.time()+3600))
            return {'token':session,'role':u['role'],'name':u['name']}
        u = c.execute('SELECT u.* FROM users u JOIN sessions s ON s.user_id=u.id WHERE s.token=? AND s.expires>?',(token,time.time())).fetchone()
        require(u is not None,401,'Please sign in')
        role = u['role']
        if method == 'POST' and path == '/api/logout':
            c.execute('DELETE FROM sessions WHERE token=?',(token,))
            return {'ok':True}
        if method == 'GET' and path == '/api/dashboard':
            products = [dict(x) for x in c.execute('SELECT * FROM products')]
            query = 'SELECT o.*,u.name AS customer,s.id AS shipment_id,s.courier_id,s.status AS shipment_status,s.eta,s.proof FROM orders o JOIN users u ON u.id=o.customer_id LEFT JOIN shipments s ON s.order_id=o.id'
            params = ()
            if role == 'customer':
                query += ' WHERE o.customer_id=?'; params=(u['id'],)
            elif role == 'courier':
                query += ' WHERE s.courier_id=?'; params=(u['id'],)
            orders = [dict(x) for x in c.execute(query+' ORDER BY o.id DESC',params)]
            for o in orders:
                o['items']=[dict(x) for x in c.execute('SELECT i.*,p.name FROM order_items i JOIN products p ON p.id=i.product_id WHERE order_id=?',(o['id'],))]
                o['events']=[dict(x) for x in c.execute('SELECT * FROM events WHERE shipment_id=? ORDER BY id',(o['shipment_id'],))]
            couriers = [dict(x) for x in c.execute("SELECT id,name FROM users WHERE role='courier'")] if role=='dispatcher' else []
            movements = [dict(x) for x in c.execute('SELECT * FROM inventory_movements ORDER BY id DESC')] if role=='dispatcher' else []
            return {'role':role,'name':u['name'],'products':products,'orders':orders,'couriers':couriers,'movements':movements,'demo_zones':list(DEMO_ZONES)}
        if method == 'POST' and path == '/api/ai/estimate':
            sid=integer(data.get('shipment_id'))
            return ai_estimate(c,sid,u)
        if method == 'POST' and path == '/api/routes/optimize':
            require(role=='dispatcher',403,'Dispatcher role required')
            cid=integer(data.get('courier_id'))
            require(c.execute("SELECT id FROM users WHERE id=? AND role='courier'",(cid,)).fetchone() is not None,
                    400,'Invalid courier')
            origin=text_field(data,'origin_zone',50)
            require(origin in DEMO_ZONES,400,'Invalid origin zone')
            rows=c.execute("""SELECT s.id shipment_id, s.order_id, o.delivery_zone zone
                 FROM shipments s JOIN orders o ON o.id=s.order_id
                 WHERE s.courier_id=? AND s.status IN ('assigned','in_transit','exception')
                 ORDER BY s.id""",(cid,)).fetchall()
            stops=[dict(row) for row in rows]
            require(2 <= len(stops) <= 20,400,'Route demo needs 2 to 20 active shipments assigned to this courier')
            # Sorting the persisted shipment IDs forms the unoptimized baseline.
            baseline=route_length(origin,stops)
            optimized=optimized_stop_order(origin,stops)
            after=route_length(origin,optimized)
            if baseline <= after + 1e-9:
                optimized=stops
                after=baseline
            return {'algorithm':'nearest-neighbour + 2-opt heuristic',
                    'distance_basis':'Approximate zone-centroid straight-line distances, not road distances or traffic',
                    'origin_zone':origin,'stop_count':len(stops),'baseline_km':round(baseline,2),
                    'optimized_km':round(after,2),
                    'distance_reduction_percent':round(max(0,(baseline-after)/baseline)*100,1) if baseline else 0,
                    'original_stops':stops,'suggested_stops':optimized,
                    'notice':'Suggested order only. It does not modify courier assignments, actual shipment status or navigation.'}
        # Serialize stock and workflow changes so read-check-write operations are atomic.
        c.execute('BEGIN IMMEDIATE')
        if method == 'POST' and path == '/api/orders':
            require(role=='customer',403,'Customer role required')
            address=text_field(data,'address')
            zone=text_field(data,'delivery_zone',50)
            require(zone in DEMO_ZONES,400,'Invalid demo delivery zone')
            items=data.get('items')
            require(isinstance(items,list) and 0<len(items)<=20,400,'Provide 1 to 20 order items')
            parsed={}
            for item in items:
                require(isinstance(item,dict),400,'Invalid item')
                pid,qty=integer(item.get('product_id')),integer(item.get('quantity'))
                require(pid not in parsed,400,'Duplicate product')
                p=c.execute('SELECT stock FROM products WHERE id=?',(pid,)).fetchone()
                require(p is not None,404,'Product not found')
                require(p['stock']>=qty,409,'Insufficient stock')
                parsed[pid]=qty
            oid=c.execute("INSERT INTO orders(customer_id,address,delivery_zone,status,created) VALUES(?,?,?,'placed',?)",(u['id'],address,zone,now())).lastrowid
            for pid,qty in parsed.items():
                c.execute('INSERT INTO order_items VALUES(?,?,?)',(oid,pid,qty))
                c.execute('UPDATE products SET stock=stock-? WHERE id=?',(qty,pid))
                c.execute('INSERT INTO inventory_movements(product_id,order_id,actor_id,delta,reason,created) VALUES(?,?,?,?,?,?)',(pid,oid,u['id'],-qty,'order allocation',now()))
            return {'order_id':oid}
        if method == 'POST' and path == '/api/cancel':
            oid=integer(data.get('order_id'))
            o=c.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone()
            require(o is not None,404,'Order not found')
            require(role=='dispatcher' or (role=='customer' and o['customer_id']==u['id']),403,'Order access denied')
            require(o['status']=='placed',409,'Only placed orders can be cancelled')
            c.execute("UPDATE orders SET status='cancelled' WHERE id=?",(oid,))
            for item in c.execute('SELECT * FROM order_items WHERE order_id=?',(oid,)).fetchall():
                c.execute('UPDATE products SET stock=stock+? WHERE id=?',(item['quantity'],item['product_id']))
                c.execute('INSERT INTO inventory_movements(product_id,order_id,actor_id,delta,reason,created) VALUES(?,?,?,?,?,?)',(item['product_id'],oid,u['id'],item['quantity'],'cancellation release',now()))
            return {'ok':True}
        if method == 'POST' and path == '/api/shipments':
            require(role=='dispatcher',403,'Dispatcher role required')
            oid,cid=integer(data.get('order_id')),integer(data.get('courier_id'))
            distance=valid_number(data.get('distance_km'),1,60,'distance_km')
            weight=valid_number(data.get('weight_kg'),0.1,25,'weight_kg')
            service=text_field(data,'service_type',20).lower()
            require(service in ('standard','express'),400,'service_type must be standard or express')
            o=c.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone()
            require(o is not None,404,'Order not found')
            require(o['status']=='placed',409,'Order must be placed')
            require(c.execute("SELECT id FROM users WHERE id=? AND role='courier'",(cid,)).fetchone() is not None,400,'Invalid courier')
            sid=c.execute("INSERT INTO shipments(order_id,courier_id,status,eta,distance_km,weight_kg,service_type) VALUES(?,?,'assigned',?,?,?,?)",(oid,cid,eta_estimate(),distance,weight,service)).lastrowid
            c.execute("UPDATE orders SET status='dispatched' WHERE id=?",(oid,))
            c.execute('INSERT INTO events(shipment_id,actor_id,status,note,created) VALUES(?,?,?,?,?)',(sid,u['id'],'assigned','Courier assigned',now()))
            return {'shipment_id':sid}
        if method == 'POST' and path == '/api/tracking':
            require(role=='courier',403,'Courier role required')
            sid=integer(data.get('shipment_id'))
            s=c.execute('SELECT * FROM shipments WHERE id=?',(sid,)).fetchone()
            require(s is not None,404,'Shipment not found')
            require(s['courier_id']==u['id'],403,'Assigned courier required')
            status=text_field(data,'status',30)
            transitions={'assigned':{'in_transit'},'in_transit':{'exception','delivered'},'exception':{'in_transit'},'delivered':set()}
            require(status in transitions[s['status']],409,'Invalid shipment transition')
            note=text_field(data,'note')
            proof=text_field(data,'proof',200) if status=='delivered' else None
            c.execute('UPDATE shipments SET status=?,proof=? WHERE id=?',(status,proof,sid))
            c.execute('INSERT INTO events(shipment_id,actor_id,status,note,created) VALUES(?,?,?,?,?)',(sid,u['id'],status,note,now()))
            if status=='delivered':
                c.execute("UPDATE orders SET status='completed' WHERE id=?",(s['order_id'],))
            return {'ok':True}
        if method == 'POST' and path == '/api/stock':
            require(role=='dispatcher',403,'Dispatcher role required')
            pid,qty=integer(data.get('product_id')),integer(data.get('quantity'))
            require(c.execute('SELECT id FROM products WHERE id=?',(pid,)).fetchone() is not None,404,'Product not found')
            reason=text_field(data,'reason',200)
            c.execute('UPDATE products SET stock=stock+? WHERE id=?',(qty,pid))
            c.execute('INSERT INTO inventory_movements(product_id,actor_id,delta,reason,created) VALUES(?,?,?,?,?)',(pid,u['id'],qty,reason,now()))
            return {'ok':True}
        raise Error(404,'Endpoint not found')

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.handle_request('GET')
    def do_POST(self):
        self.handle_request('POST')
    def handle_request(self,method):
        try:
            if self.path=='/api/health' and method=='GET':
                body=json.dumps({'application':'group25-logistics','version':'3.0-ai-transport'}).encode(); content='application/json'; status=200
            elif self.path=='/' and method=='GET':
                body=(ROOT/'index.html').read_bytes(); content='text/html; charset=utf-8'; status=200
            else:
                require(self.path.startswith('/api/'),404,'Not found')
                size=int(self.headers.get('Content-Length','0'))
                require(0<=size<=16384,413,'Request too large')
                data=json.loads(self.rfile.read(size)) if size else {}
                require(isinstance(data,dict),400,'JSON object required')
                auth=self.headers.get('Authorization','')
                result=api(method,self.path,data,auth.removeprefix('Bearer '))
                body=json.dumps(result).encode(); content='application/json'; status=200
        except Error as e:
            body=json.dumps({'error':e.message}).encode(); content='application/json'; status=e.status
        except (ValueError,TypeError):
            body=b'{"error":"Invalid request"}'; content='application/json'; status=400
        except Exception:
            import traceback
            traceback.print_exc()
            body=b'{"error":"Internal server error"}'; content='application/json'; status=500
        self.send_response(status)
        self.send_header('Content-Type',content)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.end_headers(); self.wfile.write(body)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--seed',action='store_true')
    parser.add_argument('--port',type=int,default=8000)
    parser.add_argument('--db',type=Path,default=DB,help='SQLite database path')
    args=parser.parse_args()
    DB = args.db.resolve()
    seed()
    if not args.seed:
        import sys
        try:
            server = ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
        except OSError as exc:
            print(f'Cannot start on port {args.port}: {exc}. Stop the existing server or choose --port 8001.',file=sys.stderr)
            sys.exit(1)
        print(f'Group25 Logistics v3 (AI transport) running at http://127.0.0.1:{server.server_port}',flush=True)
        print(f'Database: {DB}',flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
