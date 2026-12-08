import concurrent.futures
import tempfile
import unittest
from pathlib import Path
import app

class LogisticsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.old=app.DB; app.DB=Path(self.tmp.name)/'test.db'; app.seed()
        self.tokens={x:app.api('POST','/api/login',{'username':x,'password':'DemoPass123!'})['token'] for x in ['alice','bob','dispatch','courier','courier2']}
    def tearDown(self):
        app.DB=self.old; self.tmp.cleanup()
    def call(self,user,path,data=None):
        return app.api('POST' if data is not None else 'GET','/api/'+path,data,self.tokens[user])
    def order(self,qty=2):
        return self.call('alice','orders',{'address':'Demo address','delivery_zone':'Mong Kok','items':[{'product_id':1,'quantity':qty}]})['order_id']
    def ship(self):
        oid=self.order(); sid=self.call('dispatch','shipments',{'order_id':oid,'courier_id':4,'distance_km':18.5,'weight_kg':2.0,'service_type':'standard'})['shipment_id'];return oid,sid
    def update(self,sid,status,**kw):
        return self.call('courier','tracking',{'shipment_id':sid,'status':status,'note':'Demo event',**kw})
    def error(self,code,fn):
        with self.assertRaises(app.Error) as ctx: fn()
        self.assertEqual(code,ctx.exception.status)
    def test_01_login_invalid(self):
        self.error(401,lambda:app.api('POST','/api/login',{'username':'alice','password':'wrong'}))
    def test_02_unauthenticated(self):
        self.error(401,lambda:app.api('GET','/api/dashboard'))
    def test_03_order_allocates_stock(self):
        self.order();self.assertEqual(28,self.call('alice','dashboard')['products'][0]['stock'])
    def test_04_insufficient_stock_atomic(self):
        self.error(409,lambda:self.order(31));self.assertEqual([],self.call('alice','dashboard')['orders'])
    def test_05_negative_quantity(self):
        self.error(400,lambda:self.order(-1))
    def test_06_customer_privacy(self):
        self.order();self.assertEqual([],self.call('bob','dashboard')['orders'])
    def test_07_customer_cannot_dispatch(self):
        oid=self.order();self.error(403,lambda:self.call('alice','shipments',{'order_id':oid,'courier_id':4,'distance_km':18.5,'weight_kg':2.0,'service_type':'standard'}))
    def test_08_cancel_restores_stock_once(self):
        oid=self.order();self.call('alice','cancel',{'order_id':oid});self.error(409,lambda:self.call('alice','cancel',{'order_id':oid}));self.assertEqual(30,self.call('alice','dashboard')['products'][0]['stock'])
    def test_09_other_customer_cannot_cancel(self):
        oid=self.order();self.error(403,lambda:self.call('bob','cancel',{'order_id':oid}))
    def test_10_duplicate_dispatch(self):
        oid,sid=self.ship();self.error(409,lambda:self.call('dispatch','shipments',{'order_id':oid,'courier_id':4,'distance_km':18.5,'weight_kg':2.0,'service_type':'standard'}))
    def test_11_wrong_courier(self):
        oid,sid=self.ship();self.error(403,lambda:self.call('courier2','tracking',{'shipment_id':sid,'status':'in_transit','note':'x'}));self.assertEqual([],self.call('courier2','dashboard')['orders'])
    def test_12_cannot_skip_transit(self):
        oid,sid=self.ship();self.error(409,lambda:self.update(sid,'delivered',proof='Recipient'))
    def test_13_full_delivery(self):
        oid,sid=self.ship();self.update(sid,'in_transit');self.update(sid,'delivered',proof='Demo recipient');o=self.call('alice','dashboard')['orders'][0];self.assertEqual('completed',o['status']);self.assertEqual(3,len(o['events']));self.assertEqual('Demo recipient',o['proof'])
    def test_14_exception_recovery(self):
        oid,sid=self.ship();self.update(sid,'in_transit');self.update(sid,'exception');self.update(sid,'in_transit');self.update(sid,'delivered',proof='Recipient');self.assertEqual(5,len(self.call('alice','dashboard')['orders'][0]['events']))
    def test_15_proof_required(self):
        oid,sid=self.ship();self.update(sid,'in_transit');self.error(400,lambda:self.update(sid,'delivered'));self.assertEqual('dispatched',self.call('alice','dashboard')['orders'][0]['status'])
    def test_16_terminal_delivery(self):
        oid,sid=self.ship();self.update(sid,'in_transit');self.update(sid,'delivered',proof='Recipient');self.error(409,lambda:self.update(sid,'in_transit'))
    def test_17_restock_ledger(self):
        self.call('dispatch','stock',{'product_id':1,'quantity':5,'reason':'receipt'});d=self.call('dispatch','dashboard');self.assertEqual(35,d['products'][0]['stock']);self.assertEqual(5,d['movements'][0]['delta'])
    def test_18_restock_role(self):
        self.error(403,lambda:self.call('alice','stock',{'product_id':1,'quantity':1,'reason':'x'}))
    def test_19_logout_revokes(self):
        self.call('alice','logout',{});self.error(401,lambda:self.call('alice','dashboard'))
    def test_20_expired_session(self):
        with app.connect() as c:c.execute('UPDATE sessions SET expires=0')
        self.error(401,lambda:self.call('alice','dashboard'))
    def test_21_duplicate_product(self):
        self.error(400,lambda:self.call('alice','orders',{'address':'x','delivery_zone':'Mong Kok','items':[{'product_id':1,'quantity':1}]*2}))
    def test_22_multi_item_rollback(self):
        self.error(409,lambda:self.call('alice','orders',{'address':'x','delivery_zone':'Mong Kok','items':[{'product_id':1,'quantity':1},{'product_id':2,'quantity':100}]}));self.assertEqual(30,self.call('alice','dashboard')['products'][0]['stock'])
    def test_23_invalid_courier(self):
        oid=self.order();self.error(400,lambda:self.call('dispatch','shipments',{'order_id':oid,'courier_id':1}))
    def test_24_concurrent_stock(self):
        def place(_):
            try:self.order(20);return 'ok'
            except app.Error as e:return e.status
        with concurrent.futures.ThreadPoolExecutor(2) as pool:r=list(pool.map(place,range(2)))
        self.assertEqual(1,r.count('ok'));self.assertEqual(1,r.count(409));self.assertEqual(10,self.call('alice','dashboard')['products'][0]['stock'])
    def test_25_eta_baseline(self):
        from datetime import datetime,timezone
        delta=(datetime.fromisoformat(app.eta_estimate())-datetime.now(timezone.utc)).total_seconds();self.assertTrue(86398<delta<=86400)
    def test_26_cancel_dispatched_rejected(self):
        oid,sid=self.ship();self.error(409,lambda:self.call('dispatch','cancel',{'order_id':oid}))
    def test_27_boolean_quantity_rejected(self):
        self.error(400,lambda:self.order(True))
    def test_28_unknown_product(self):
        self.error(404,lambda:self.call('alice','orders',{'address':'x','delivery_zone':'Mong Kok','items':[{'product_id':999,'quantity':1}]}))

if __name__=='__main__':unittest.main(verbosity=2)
