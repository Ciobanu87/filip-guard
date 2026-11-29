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

if __name__=='__main__':
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,args=['--disable-background-networking'])
        try:
            results=[execute(browser,c) for c in CASES]
            recovered=execute(browser,CASES[1],rollback=True)
            print(json.dumps({'browser_repairs':results,'forced_recovery':recovered,
                'external_model_calls':0,'production_active':False,'synthetic_transactions_only':True}))
        finally:browser.close()
