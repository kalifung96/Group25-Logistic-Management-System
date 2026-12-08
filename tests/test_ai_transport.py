"""Regression tests for newly restored ETA predictor and bounded route-planning demo."""
import tempfile
import unittest
from pathlib import Path
import app

class AITransportTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old=app.DB
        app.DB=Path(self.tmp.name)/'test.db'
        app.seed()
        self.tokens={name:app.api('POST','/api/login',{'username':name,'password':'DemoPass123!'})['token'] for name in ('alice','bob','dispatch','courier','courier2')}

    def tearDown(self):
        app.DB=self.old
        self.tmp.cleanup()

    def request(self, user, endpoint, data):
        return app.api('POST','/api/'+endpoint,data,self.tokens[user])

    def order(self, zone='Mong Kok'):
        return self.request('alice','orders',{'address':'Fictional '+zone, 'delivery_zone':zone,
           'items':[{'product_id':1,'quantity':1}]})['order_id']

    def dispatch(self, oid, *, distance=18.5, weight=2.0, service='standard', courier_id=4):
        return self.request('dispatch','shipments',{'order_id':oid,'courier_id':courier_id,'distance_km':distance,
               'weight_kg':weight,'service_type':service})['shipment_id']

    def update(self, sid, status, **extra):
        return self.request('courier','tracking',{'shipment_id':sid,'status':status,'note':'Fictional status update',**extra})

    def error(self, status, callback):
        with self.assertRaises(app.Error) as ctx: callback()
        self.assertEqual(status,ctx.exception.status)

    def test_29_route_requires_dispatcher(self):
        self.error(403,lambda:self.request('alice','routes/optimize',{'courier_id':4,'origin_zone':'Kowloon Bay'}))

    def test_30_route_requires_two_active_shipments(self):
        self.dispatch(self.order())
        self.error(400,lambda:self.request('dispatch','routes/optimize',{'courier_id':4,'origin_zone':'Kowloon Bay'}))

    def test_31_route_optimizes_or_preserves_baseline(self):
        for zone in ('Tsuen Wan','Central','Sha Tin','Mong Kok'):
            self.dispatch(self.order(zone))
        result=self.request('dispatch','routes/optimize',{'courier_id':4,'origin_zone':'Kowloon Bay'})
        self.assertEqual(result['stop_count'],4)
        self.assertLessEqual(result['optimized_km'],result['baseline_km'])
        self.assertEqual({x['shipment_id'] for x in result['original_stops']},
                         {x['shipment_id'] for x in result['suggested_stops']})
        self.assertIn('not road distances',result['distance_basis'])

    def test_32_route_rejects_bad_zone(self):
        self.error(400,lambda:self.order('Not a zone'))

    def test_33_dispatch_requires_model_inputs(self):
        oid=self.order()
        self.error(400,lambda:self.request('dispatch','shipments',{'order_id':oid,'courier_id':4}))
        self.error(400,lambda:self.dispatch(oid,distance=999))
        self.error(400,lambda:self.dispatch(oid,service='overnight'))

    def test_34_eta_not_shown_before_first_transit(self):
        sid=self.dispatch(self.order())
        result=self.request('alice','ai/estimate',{'shipment_id':sid})
        self.assertEqual('not_dispatched',result['prediction_status'])

    def test_35_eta_real_trained_model_returns_prediction(self):
        sid=self.dispatch(self.order())
        self.update(sid,'in_transit')
        result=self.request('alice','ai/estimate',{'shipment_id':sid})
        self.assertEqual('available',result['prediction_status'])
        self.assertGreater(result['predicted_duration_hours'],0.2)
        self.assertLess(result['predicted_duration_hours'],10)
        self.assertIn('Synthetic-data',result['disclaimer'])
        self.assertIn('not live time remaining',result['estimate_basis'])
        self.assertEqual('eta-v3-retrained-synthetic',result['model_version'])

    def test_36_eta_customer_privacy_and_courier_isolation(self):
        sid=self.dispatch(self.order())
        self.error(403,lambda:self.request('bob','ai/estimate',{'shipment_id':sid}))
        self.error(403,lambda:self.request('courier2','ai/estimate',{'shipment_id':sid}))

    def test_37_eta_failure_does_not_block_orders(self):
        sid=self.dispatch(self.order())
        self.update(sid,'in_transit')
        from ai_module import predictor
        old=predictor._default_predictor
        try:
            predictor._default_predictor=predictor.Predictor(Path(self.tmp.name)/'missing-model.joblib')
            result=self.request('alice','ai/estimate',{'shipment_id':sid})
            self.assertEqual('unavailable',result['prediction_status'])
            self.assertIn('model unavailable',result['message'].lower())
            self.assertEqual('dispatched',app.api('GET','/api/dashboard',None,self.tokens['alice'])['orders'][0]['status'])
        finally:
            predictor._default_predictor=old

    def test_39_v2_schema_migration_preserves_existing_orders(self):
        import sqlite3
        old_schema=(Path(app.__file__).parent/'schema.sql').read_text()
        old_schema=old_schema.replace("delivery_zone TEXT NOT NULL DEFAULT 'Kowloon Bay', ",'')
        old_schema=old_schema.replace(', distance_km REAL, weight_kg REAL, service_type TEXT','')
        with sqlite3.connect(app.DB) as c:
            c.execute('DROP TABLE IF EXISTS inventory_movements')
            c.execute('DROP TABLE IF EXISTS events')
            c.execute('DROP TABLE IF EXISTS shipments')
            c.execute('DROP TABLE IF EXISTS order_items')
            c.execute('DROP TABLE IF EXISTS orders')
            c.executescript(old_schema)
            c.execute("INSERT INTO orders(customer_id,address,status,created) VALUES (1,'old-demo-address','placed','2026-11-10')")
        app.seed()
        with app.connect() as c:
            row=c.execute("SELECT delivery_zone,address FROM orders WHERE address='old-demo-address'").fetchone()
            self.assertEqual('Kowloon Bay',row['delivery_zone'])
            self.assertEqual('old-demo-address',row['address'])
            names={r['name'] for r in c.execute('PRAGMA table_info(shipments)')}
            self.assertTrue({'distance_km','weight_kg','service_type'}.issubset(names))

    def test_40_route_rejects_unknown_origin(self):
        self.error(400,lambda:self.request('dispatch','routes/optimize',{'courier_id':4,'origin_zone':'Narnia'}))

    def test_38_eta_hides_active_prediction_after_completion(self):
        sid=self.dispatch(self.order())
        self.update(sid,'in_transit')
        self.update(sid,'delivered',proof='Fictional recipient')
        result=self.request('alice','ai/estimate',{'shipment_id':sid})
        self.assertEqual('completed',result['prediction_status'])

if __name__=='__main__':unittest.main()
