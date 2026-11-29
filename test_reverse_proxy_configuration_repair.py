"""Actual loopback reverse-proxy route repair in a disposable lab only.

No external network, customer host, nginx/systemd command or provider call.
Only the existing JSON configuration adapter is used by the common engine.
"""
import http.client
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from common_autofix import CommonAutoFix,canonical
from isolated_data_adapters import IsolatedJSONConfigurationAdapter
from maintenance_benchmark import EphemeralCiphertextStore
from verified_external_backups import VerifiedExternalBackups


def request(port,path):
    connection=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
    try:
        connection.request('GET',path,headers={'Connection':'close'})
        response=connection.getresponse();body=response.read(4097)
        if len(body)>4096:raise ValueError('Bounded synthetic response required')
        return response.status,json.loads(body)
    finally:connection.close()


class ProxyConfigurationRepairTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        self.database=self.root/'orders.sqlite'
        with sqlite3.connect(self.database) as db:
            db.execute('CREATE TABLE orders(id INTEGER PRIMARY KEY,kind TEXT)')
            db.execute("INSERT INTO orders VALUES(1,'order')")
        database=self.database
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def send(self,status,value):
                body=canonical(value).encode();self.send_response(status)
                self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)))
                self.send_header('Connection','close');self.end_headers();self.wfile.write(body)
        class Good(Handler):
            def do_GET(self):
                if self.path!='/api/orders':return self.send(404,{'error':'missing-route'})
                with sqlite3.connect(database) as db:rows=db.execute('SELECT id,kind FROM orders ORDER BY id').fetchall()
                self.send(200,{'orders':[list(r) for r in rows]})
        class Wrong(Handler):
            def do_GET(self):self.send(404,{'error':'wrong-upstream'})
        self.good=self.server(Good);self.wrong=self.server(Wrong)
        self.good_port=self.good.server_port;self.wrong_port=self.wrong.server_port
        self.original=canonical({'api_port':self.wrong_port})
        self.path=self.root/'site_config.json';self.path.write_text(self.original);self.path.chmod(0o600)
        self.adapter=IsolatedJSONConfigurationAdapter(self.root)
        self.proxy=self.proxy_for(self.path)
        self.identity={'actor':7,'session':'s'*43}
    def server(self,handler):
        server=ThreadingHTTPServer(('127.0.0.1',0),handler);server.daemon_threads=True
        thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.02},daemon=True);thread.start()
        def close():
            server.shutdown();server.server_close();thread.join(timeout=3)
            self.assertFalse(thread.is_alive())
        self.addCleanup(close)
        return server
    def proxy_for(self,path):
        allowed={self.good.server_port,self.wrong.server_port}
        class Proxy(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_GET(handler):
                if handler.path=='/':status,value=200,{'site':'available'}
                elif handler.path=='/api/orders':
                    settings=json.loads(path.read_text())
                    if set(settings)!={'api_port'} or type(settings['api_port']) is not int or settings['api_port'] not in allowed:
                        status,value=503,{'error':'unadmitted-upstream'}
                    else:status,value=request(settings['api_port'],'/api/orders')
                else:status,value=404,{'error':'missing-route'}
                body=canonical(value).encode();handler.send_response(status)
                handler.send_header('Content-Type','application/json');handler.send_header('Content-Length',str(len(body)))
                handler.send_header('Connection','close');handler.end_headers();handler.wfile.write(body)
        return self.server(Proxy)
    def execute(self,*,force_rollback=False):
        self.assertEqual(request(self.proxy.server_port,'/api/orders'),(404,{'error':'wrong-upstream'}))
        self.assertEqual(request(self.proxy.server_port,'/'),(200,{'site':'available'}))
        candidate=canonical({'api_port':self.good_port})
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'site_config.json';path.write_text(candidate);path.chmod(0o600)
            preflight=self.proxy_for(path)
            self.assertEqual(request(preflight.server_port,'/api/orders'),(200,{'orders':[[1,'order']]}))
            # Stop this fixture before its temporary configuration is removed.
            preflight.shutdown()
        key=os.urandom(32)
        backups=VerifiedExternalBackups(self.root/'backups.sqlite',self.root/'receipts.sqlite',self.adapter.origin,
            EphemeralCiphertextStore(),lambda key_id:key,key_id='synthetic-proxy-config')
        checks=[];new_transactions=[False]
        def verify(before,written,phase):
            self.assertEqual(request(self.proxy.server_port,'/'),(200,{'site':'available'}));checks.append(phase)
            if phase=='rollback':
                return self.path.read_text()==self.original and request(self.proxy.server_port,'/api/orders')[0]==404
            if not new_transactions[0]:
                # Arrive after encrypted config backup and the conditional write.
                with sqlite3.connect(self.database) as db:db.execute("INSERT INTO orders VALUES(2,'reservation'),(3,'payment')")
                new_transactions[0]=True
            if force_rollback:return False
            return request(self.proxy.server_port,'/api/orders')==(200,{'orders':[[1,'order'],[2,'reservation'],[3,'payment']]})
        engine=CommonAutoFix(self.root/'plans.sqlite',backups,self.adapter,verify,
            authorize=lambda a,s,t:a==7 and s=='s'*43 and t==self.adapter.target)
        plan=engine.propose(self.adapter.target,candidate,{'cause':'API route points at the wrong fixed lab upstream',
            'separate_loopback_preflight':True,'production':False},**self.identity)
        with self.assertRaises(PermissionError):engine.approve(plan['plan_id'],**self.identity)
        token=engine.approve(plan['plan_id'],confirmed=True,**self.identity)
        result=engine.apply(plan['plan_id'],token,**self.identity)
        self.assertEqual(result['status'],'rolled_back' if force_rollback else 'applied')
        self.assertEqual(backups.get_backup(result['backup_id'])['content'],self.original)
        with sqlite3.connect(self.database) as db:
            self.assertEqual(db.execute('SELECT id,kind FROM orders ORDER BY id').fetchall(),[(1,'order'),(2,'reservation'),(3,'payment')])
        self.assertEqual(request(self.proxy.server_port,'/'),(200,{'site':'available'}))
        self.assertEqual(engine.apply(plan['plan_id'],token,**self.identity),result)
        self.assertTrue(checks)
        return result
    def test_ops001_proxy_route_repair_preserves_frontend_and_new_transactions(self):
        self.execute()
    def test_ops001_failed_postcheck_restores_route_without_deleting_new_transactions(self):
        self.execute(force_rollback=True)

if __name__=='__main__':unittest.main()
