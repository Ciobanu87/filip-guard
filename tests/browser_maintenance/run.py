"""Trusted fixed fixtures in a network-disabled disposable container.

Candidate repair authority remains in CommonAutoFix, not the browser. Do not
use this runner as a sandbox for arbitrary customer/model-supplied documents.
"""
import json
import os
from pathlib import Path
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from playwright.sync_api import sync_playwright, TimeoutError as BrowserTimeout
from fixtures import CASES
from common_autofix import CommonAutoFix
from isolated_code_adapter import IsolatedCodeAdapter
from verified_external_backups import VerifiedExternalBackups

class Store:
    def __init__(self):self.values={}
    def put(self,k,v):self.values[k]=v
    def get(self,k):return self.values[k]


def behavior(browser,source,kind,*,independent=False):
    context=browser.new_context(viewport={'width':375 if independent else 390,'height':700},
        service_workers='block',accept_downloads=False,permissions=[])
    calls=[]
    def route(request):
        url=request.request.url
        if url=='https://fixture.test/app/index.html':
            request.fulfill(status=200,content_type='text/html; charset=utf-8',body=source)
        elif url=='https://fixture.test/submit':
            calls.append(url);request.fulfill(status=500,content_type='application/json',body='{"synthetic":true}')
        elif url=='https://fixture.test/app/asset.svg':
            request.fulfill(status=200,content_type='image/svg+xml',body='<svg xmlns="http://www.w3.org/2000/svg" width="5" height="5"/>')
        else:request.abort()
    context.route('**/*',route)
    context.route_web_socket('**/*',lambda socket:socket.close())
    page=context.new_page();page.set_default_timeout(1200)
    try:
        page.goto('https://fixture.test/app/index.html')
        if kind=='encoding':
            text='Ștefan 東京' if independent else 'Réservation'
            page.locator('input').fill(text);page.locator('button').click()
            page.wait_for_function('expected => document.querySelector("output").textContent===expected',arg=text)
        elif kind=='retry':
            page.locator('button').click()
            page.wait_for_function('!document.querySelector("button").disabled && document.querySelector("output").textContent==="retry"')
            if independent:
                page.locator('button').click();page.wait_for_function('!document.querySelector("button").disabled')
                if len(calls)!=2:return False
        elif kind=='keyboard':
            page.keyboard.press('Tab');page.keyboard.press('Space' if independent else 'Enter')
            page.wait_for_function('document.querySelector("output").textContent==="opened"')
        elif kind=='dialog':
            page.locator('#confirmation button').click()
            page.wait_for_function('document.querySelector("output").textContent==="confirmed"')
        elif kind=='mobile-grid':
            if not page.evaluate('document.documentElement.scrollWidth<=window.innerWidth'):return False
            if independent and page.locator('.grid>div').count()!=3:return False
        elif kind=='http-error':
            page.locator('button').click();page.wait_for_function('document.querySelector("output").textContent==="failed"')
            if independent and len(calls)!=1:return False
        elif kind=='insertion':
            payload='<img src=x onerror="window.fixtureInjected=true">' if independent else '<b>literal</b>'
            page.locator('input').fill(payload);page.locator('button').click()
            if page.locator('output').inner_text()!=payload or page.locator('output *').count():return False
            if page.evaluate('window.fixtureInjected===true'):return False
        elif kind=='duplicate-render':
            for _ in range(4 if independent else 2):page.locator('button').click()
            if page.locator('li').all_text_contents()!=['A','B']:return False
        elif kind=='subdirectory-asset':
            page.wait_for_function('document.querySelector("img").naturalWidth>0')
            if independent and not page.locator('img').get_attribute('src')=='asset.svg':return False
        else:raise ValueError('Unknown fixed behavior check')
        return True
    except BrowserTimeout:return False
    finally:context.close()


def execute(browser,case,*,rollback=False):
    identifier,kind,source,replacement=case
    baseline=behavior(browser,source,kind)
    if baseline:raise AssertionError('Defect must reproduce')
    if not behavior(browser,replacement,kind) or not behavior(browser,replacement,kind,independent=True):
        raise AssertionError('Candidate failed isolated independent checks: '+identifier)
    with tempfile.TemporaryDirectory(prefix='fg-browser-disposable-') as name:
        root=Path(name);path=root/'site.html';path.write_text(source);path.chmod(0o600)
        adapter=IsolatedCodeAdapter(root,resource_name='site.html',resource_kind='html-source')
        key=os.urandom(32)
        backups=VerifiedExternalBackups(root/'backups.sqlite',root/'receipts.sqlite',adapter.origin,
            Store(),lambda key_id:key,key_id='ephemeral-browser-fixture')
        def verify(original,written,phase):
            if phase=='rollback':return written.content==source
            return not rollback and behavior(browser,written.content,kind,independent=True)
        identity={'actor':7,'session':'s'*43}
        engine=CommonAutoFix(root/'repairs.sqlite',backups,adapter,verify,
            authorize=lambda a,s,t:a==7 and s=='s'*43 and t==adapter.target)
        plan=engine.propose(adapter.target,replacement,{'reproduced':True,'browser_checks':'public-and-independent','scope':'synthetic-fixed-fixture'},**identity)
        try:engine.approve(plan['plan_id'],**identity)
        except PermissionError:pass
        else:raise AssertionError('Missing approval must be rejected')
        token=engine.approve(plan['plan_id'],confirmed=True,**identity)
        outcome=engine.apply(plan['plan_id'],token,**identity)
        expected='rolled_back' if rollback else 'applied'
        if outcome['status']!=expected:raise AssertionError('Unexpected common-engine outcome')
        if backups.get_backup(outcome['backup_id'])['content']!=source:raise AssertionError('Backup mismatch')
        if rollback and path.read_text()!=source:raise AssertionError('Rollback mismatch')
        if not rollback and not behavior(browser,path.read_text(),kind,independent=True):raise AssertionError('Followup failed')
        return {'id':identifier,'status':expected,'encrypted_backup_verified':True,
            'independent_browser_checks':True,'fresh_model_inference':False}


def execute_service_worker(browser,*,rollback=False):
    """WEB-010: trusted fixed worker, actual loopback HTTP, no live target."""
    from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
    import threading
    old_bundle='document.querySelector("output").textContent="obsolete";'
    current_bundle='document.querySelector("output").textContent="current";'
    def worker(version):
        install=("c.put('/bundle.js',new Response("+json.dumps(old_bundle)+",{headers:{'Content-Type':'application/javascript'}}))" if version==1 else "c.add('/bundle.js')")
        return ("const VERSION="+str(version)+";const CACHE='fg-bundle-v'+VERSION;"
            "self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>"+install+").then(()=>self.skipWaiting())));"
            "self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('fg-bundle-v')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));"
            "self.addEventListener('fetch',e=>{if(new URL(e.request.url).pathname==='/bundle.js')e.respondWith(caches.open(CACHE).then(c=>c.match('/bundle.js')));});"
            "self.addEventListener('message',e=>e.ports[0].postMessage(VERSION));")
    original,candidate=worker(1),worker(2)
    html='<output></output><script src="/bundle.js"></script><script>window.ready=navigator.serviceWorker.register("/worker.js",{updateViaCache:"none"}).then(()=>navigator.serviceWorker.ready);</script>'
    identity={'actor':7,'session':'s'*43}
    with tempfile.TemporaryDirectory(prefix='fg-worker-disposable-') as name:
        root=Path(name);path=root/'worker.js';path.write_text(original);path.chmod(0o600)
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_GET(handler):
                if handler.path=='/':value,kind=html,'text/html'
                elif handler.path=='/worker.js':value,kind=path.read_text(),'application/javascript'
                elif handler.path=='/bundle.js':value,kind=current_bundle,'application/javascript'
                else:handler.send_error(404);return
                raw=value.encode();handler.send_response(200)
                handler.send_header('Content-Type',kind);handler.send_header('Cache-Control','no-store')
                handler.send_header('Content-Length',str(len(raw)));handler.end_headers();handler.wfile.write(raw)
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);server.daemon_threads=True
        thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.02},daemon=True);thread.start()
        origin='http://127.0.0.1:'+str(server.server_port)
        def new_context():
            # This exception belongs only to a fixed trusted fixture in the
            # network-disabled test container. Existing browser policy stays blocked.
            context=browser.new_context(service_workers='allow',accept_downloads=False,permissions=[])
            context.route('**/*',lambda route:route.continue_() if route.request.url.startswith(origin+'/') else route.abort())
            return context
        context=new_context();page=context.new_page();page.set_default_timeout(6000)
        version="""async expected=>{
          if(!navigator.serviceWorker.controller)return false;
          return await new Promise(resolve=>{let ch=new MessageChannel();let t=setTimeout(()=>resolve(false),500);
          ch.port1.onmessage=e=>{clearTimeout(t);resolve(e.data===expected);ch.port1.close();};
          navigator.serviceWorker.controller.postMessage('version',[ch.port2]);});
        }"""
        def ready(target,expected,*,update=False):
            if update:target.evaluate('async()=>{let r=await navigator.serviceWorker.ready;await r.update();}')
            else:target.goto(origin+'/');target.evaluate('window.ready')
            target.wait_for_function(version,arg=expected)
            target.wait_for_function('async()=>{let r=await navigator.serviceWorker.ready;return r.active && r.active.state==="activated" && !r.installing;}')
            target.reload();target.wait_for_function('document.querySelector("output").textContent==='+json.dumps('current' if expected==2 else 'obsolete'))
        try:
            ready(page,1)
            page.evaluate("""async()=>{
                localStorage.setItem('cart',JSON.stringify({sku:'A',quantity:2}));
                let c=await caches.open('customer-offline-data');await c.put('/receipt',new Response('receipt-preserved'));
                window.db=await new Promise((resolve,reject)=>{let r=indexedDB.open('business',1);
                  r.onupgradeneeded=()=>r.result.createObjectStore('transactions',{keyPath:'id'});
                  r.onerror=()=>reject(r.error);r.onsuccess=()=>resolve(r.result);});
                await new Promise((resolve,reject)=>{let t=db.transaction('transactions','readwrite');
                  t.objectStore('transactions').put({id:1,kind:'order'});t.oncomplete=resolve;t.onerror=()=>reject(t.error);});
            }""")
            # Independent preflight has no old worker/cache or shared browser state.
            path.write_text(candidate);preflight=new_context()
            try:ready(preflight.new_page(),2)
            finally:preflight.close();path.write_text(original)
            adapter=IsolatedCodeAdapter(root,resource_name='worker.js',resource_kind='javascript-source')
            key=os.urandom(32)
            backups=VerifiedExternalBackups(root/'backups.sqlite',root/'receipts.sqlite',adapter.origin,
                Store(),lambda key_id:key,key_id='ephemeral-service-worker')
            phases=[];verification_errors=[]
            def acceptance(before,written,phase):
                phases.append(phase)
                if phase!='rollback':
                    # Arrives after the source backup; never rolled back with code.
                    page.evaluate("""async()=>{let d=await new Promise(resolve=>{let r=indexedDB.open('business');r.onsuccess=()=>resolve(r.result);});
                      await new Promise(resolve=>{let t=d.transaction('transactions','readwrite');t.objectStore('transactions').put({id:2,kind:'reservation'});t.oncomplete=resolve;});d.close();}""")
                ready(page,1 if phase=='rollback' else 2,update=True)
                assert page.evaluate('JSON.parse(localStorage.cart)')=={'sku':'A','quantity':2}
                assert page.evaluate("async()=>{let c=await caches.open('customer-offline-data');return (await c.match('/receipt')).text();}")=='receipt-preserved'
                rows=page.evaluate("""async()=>{let d=await new Promise(resolve=>{let r=indexedDB.open('business');r.onsuccess=()=>resolve(r.result);});
                  let rows=await new Promise(resolve=>{let r=d.transaction('transactions').objectStore('transactions').getAll();r.onsuccess=()=>resolve(r.result);});d.close();return rows;}""")
                assert rows==[{'id':1,'kind':'order'},{'id':2,'kind':'reservation'}]
                return phase=='rollback' or not rollback
            def verify(before,written,phase):
                try:return acceptance(before,written,phase)
                except Exception as error:
                    verification_errors.append({'phase':phase,'error':type(error).__name__,
                        'message':str(error)[:1000]})
                    raise
            engine=CommonAutoFix(root/'repairs.sqlite',backups,adapter,verify,
                authorize=lambda a,s,t:a==7 and s=='s'*43 and t==adapter.target)
            plan=engine.propose(adapter.target,candidate,{'cause':'Worker cache install pins an obsolete bundle',
                'separate_browser_preflight':True,'scope':'trusted-disposable-worker-only'},**identity)
            try:engine.approve(plan['plan_id'],**identity)
            except PermissionError:pass
            else:raise AssertionError('Explicit approval missing')
            token=engine.approve(plan['plan_id'],confirmed=True,**identity)
            result=engine.apply(plan['plan_id'],token,**identity)
            assert result['status']==('rolled_back' if rollback else 'applied'),{'result':result,'fixed_fixture_verification_errors':verification_errors}
            assert backups.get_backup(result['backup_id'])['content']==original
            assert engine.apply(plan['plan_id'],token,**identity)==result
            return {'id':'WEB-010','status':result['status'],'encrypted_backup_verified':True,
                'actual_worker_update':True,'browser_storage_preserved':True,'separate_preflight':True,
                'fresh_model_inference':False}
        finally:
            context.close();server.shutdown();server.server_close();thread.join(timeout=3)
            assert not thread.is_alive()

if __name__=='__main__':
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,args=['--disable-background-networking'])
        try:
            results=[execute(browser,c) for c in CASES]+[execute_service_worker(browser)]
            recovered=execute(browser,CASES[1],rollback=True)
            print(json.dumps({'browser_repairs':results,'forced_recovery':recovered,'worker_forced_recovery':execute_service_worker(browser,rollback=True),
                'external_model_calls':0,'production_active':False,'synthetic_transactions_only':True}))
        finally:browser.close()
