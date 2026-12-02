"""Authorized isolated WP/Woo integration drills; no commercial-provider calls."""
from functools import lru_cache
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'tests/real_wordpress')]
from common_autofix import CommonAutoFix, Snapshot, canonical, unchanged
from verified_external_backups import VerifiedExternalBackups
from woo_run import WooRepairTests


@lru_cache(maxsize=1)
def security_packages():
    """Fixed official source revisions only; bounded development fixture download."""
    import tarfile
    revisions = ('c15e2199d7199a311a2ae7039a317dcf64de336b',
                 'ab6e1a2c7fd4b4c2e351d43b9dc4faa8c1bc8bf9')
    packages = []
    with tempfile.TemporaryDirectory(prefix='fg-cf7-sources-') as directory:
        root = Path(directory)
        def git(*args):
            return subprocess.run(['git', '-C', directory, *args], check=True,
                                  capture_output=True, timeout=90)
        git('init', '--quiet')
        for revision in revisions:
            git('fetch', '--quiet', '--depth=1',
                'https://github.com/rocklobster-in/contact-form-7.git', revision)
            if git('rev-parse', 'FETCH_HEAD').stdout.decode().strip() != revision:
                raise ValueError('Official security source revision mismatch')
            path = root/'source.tar'
            with path.open('wb') as output:
                subprocess.run(['git', '-C', directory, 'archive', '--format=tar', revision],
                               stdout=output, check=True, timeout=30)
            if path.stat().st_size > 16*1024*1024:
                raise ValueError('Security fixture source budget')
            files = {}; total = 0
            with tarfile.open(path, 'r:') as archive:
                for member in archive:
                    if member.isdir():
                        continue
                    name = Path(member.name)
                    if (not member.isfile() or name.is_absolute() or '..' in name.parts
                            or len(files) >= 4096):
                        raise ValueError('Unsupported official source member')
                    total += member.size
                    if total > 16*1024*1024:
                        raise ValueError('Security fixture expansion budget')
                    with archive.extractfile(member) as source:
                        files[member.name] = source.read()
            packages.append(files)
    return packages


class LocalFulfillment:
    """Contract-defined local side-effect service, persistent SQL; no payment API."""
    def __init__(self, path):
        self.path = path
        self.drop_next = False
        self.reject_next = False
        self.posts = 0
        with sqlite3.connect(path) as db:
            db.execute('CREATE TABLE IF NOT EXISTS effects(event TEXT PRIMARY KEY, payload TEXT NOT NULL)')
        self.start()
    def start(self, port=0):
        service = self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_POST(self):
                raw = self.rfile.read(int(self.headers['Content-Length'])).decode()
                key = self.headers.get('Idempotency-Key') or uuid.uuid4().hex
                service.posts += 1
                if service.reject_next:
                    service.reject_next = False
                    self.send_response(503); self.end_headers(); return
                with sqlite3.connect(service.path) as db:
                    old = db.execute('SELECT payload FROM effects WHERE event=?', (key,)).fetchone()
                    if old and old[0] != raw:
                        self.send_response(409); self.end_headers(); return
                    db.execute('INSERT OR IGNORE INTO effects VALUES(?,?)', (key,raw))
                if service.drop_next:
                    service.drop_next = False
                    self.close_connection = True
                    self.connection.shutdown(socket.SHUT_RDWR)
                    self.connection.close()
                    return
                self.send_response(200); self.end_headers(); self.wfile.write(b'{"accepted":true}')
            def do_GET(self):
                key = self.path.removeprefix('/status/')
                with sqlite3.connect(service.path) as db:
                    found = db.execute('SELECT 1 FROM effects WHERE event=?', (key,)).fetchone()
                self.send_response(200 if found else 404); self.end_headers()
                self.wfile.write(b'{"accepted":true}' if found else b'{}')
        self.server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
        self.port = self.server.server_port
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
    def stop(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(5)
    def restart(self):
        port = self.port
        self.stop(); self.start(port)
    def count(self):
        with sqlite3.connect(self.path) as db:
            return db.execute('SELECT COUNT(*) FROM effects').fetchone()[0]


class PracticalRepairs(WooRepairTests):
    def package_case(self, force=False, security=False):
        from run import RealWordPress
        from test_common_autofix import ObjectStore
        if security:
            packages = security_packages()
            resource = 'contact-form-7'
            old_observation = ['5.3.1', 'report\tname.txt']
            new_observation = ['5.3.2', 'reportname.txt']
            summary = 'Contact Form 7 official security update 5.3.1 to 5.3.2'
            self.assertIn(b'Version: 5.3.1', packages[0]['wp-contact-form-7.php'])
            self.assertIn(b'Version: 5.3.2', packages[1]['wp-contact-form-7.php'])
        else:
            packages = []
            for key in ('FG_HELLO_OLD', 'FG_HELLO_NEW'):
                root = Path(os.environ[key])
                packages.append({name:(root/name).read_bytes() for name in ('hello.php','readme.txt')})
            resource = 'hello-dolly'
            old_observation = ['1.6', False]; new_observation = ['1.7.2', True]
            summary = 'Hello Dolly 1.6 to 1.7.2, complete verified package'
        preflight = RealWordPress('fg-package-preflight.test', shared_database_port=self.fixture.db_port)
        self.addCleanup(preflight.close)
        for site in (preflight, self.fixture):
            plugin = site.wp/'wp-content/plugins'/resource
            plugin.mkdir()
            self.addCleanup(shutil.rmtree, plugin, ignore_errors=True)
            for name, value in packages[0].items():
                target = plugin/name; target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(value)
            site.wpcli('plugin','activate',resource)
            self.addCleanup(site.wpcli, 'plugin','deactivate',resource)
        def observe(site):
            if security:
                # Benign filename only: no upload, executable content or exploit.
                return json.loads(site.wpcli('eval', 'echo json_encode(array(WPCF7_VERSION,wpcf7_antiscript_file_name("report\\tname.txt")));'))
            # Real WordPress plugin loader/core header parser and actual CSS callback.
            return json.loads(site.wpcli('eval', "require_once ABSPATH.'wp-admin/includes/plugin.php';ob_start();dolly_css();$css=ob_get_clean();echo json_encode(array(get_plugin_data(WP_PLUGIN_DIR.'/hello-dolly/hello.php')['Version'],strpos($css,'.block-editor-page #dolly')!==false));"))
        self.assertEqual(observe(preflight), old_observation)
        self.assertEqual(observe(self.fixture), old_observation)
        for name, value in packages[1].items():
            target = preflight.wp/'wp-content/plugins'/resource/name
            target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(value)
        self.assertEqual(observe(preflight), new_observation)
        from package_directory_adapter import PackageDirectoryAdapter
        from package_external_backup import VerifiedPackageBackups
        package_root=Path(self.temp.name)
        staging=package_root/'package-staging';staging.mkdir(mode=0o700)
        adapter = PackageDirectoryAdapter(self.fixture.wp/'wp-content/plugins'/resource,staging,
                                         origin=self.fixture.site_url,resource=resource)
        candidate_adapter=PackageDirectoryAdapter(preflight.wp/'wp-content/plugins'/resource,staging,
                                         origin=preflight.site_url,resource=resource)
        candidate_tar=package_root/'candidate.tar'
        candidate_adapter.export(candidate_adapter.read(candidate_adapter.target).content,candidate_tar)
        candidate=adapter.register_archive(candidate_tar)
        original = adapter.read(adapter.target)
        key = os.urandom(32)
        backups = VerifiedPackageBackups(package_root,adapter.origin,ObjectStore(),lambda _:key,
                                          exporter=adapter.export,importer=adapter.register_archive,key_id='ephemeral-package')
        newer = []
        save = backups.create_backup
        def after_backup(*args):
            identifier = save(*args)
            newer.append(self.fixture.wpcli('post','create','--post_status=publish','--post_title=Newer synthetic content','--porcelain'))
            return identifier
        backups.create_backup = after_backup
        def verify(before,written,phase):
            expected = old_observation if phase == 'rollback' else new_observation
            self.assertEqual(observe(self.fixture), expected)
            self.assertEqual(self.fixture.wpcli('post','get',newer[0],'--field=post_title'),'Newer synthetic content')
            return phase == 'rollback' or not force
        engine = CommonAutoFix(Path(self.temp.name)/'package-plans.sqlite',backups,adapter,verify,
                               authorize=lambda a,s,t:a==7 and s=='s'*43 and t==adapter.target)
        identity = {'actor':7,'session':'s'*43}
        evidence = {'same_version_preflight':True,'package_source':'official-pinned-source-revisions'}
        if security:
            evidence['security_advisory'] = 'https://contactform7.com/2020/12/17/contact-form-7-532/'
        plan = engine.propose(adapter.target,candidate,evidence,**identity)
        with self.assertRaises(PermissionError): engine.approve(plan['plan_id'],**identity)
        if not force:
            from wordpress_package_ui import render_wordpress_package_ui
            tokens=[];approve=engine.approve
            def capture(*args,**kwargs):
                token=approve(*args,**kwargs);tokens.append(token);return token
            engine.approve=capture
            from streamlit.testing.v1 import AppTest
            from types import ModuleType
            context={'engine':engine,'identity':identity,'target':adapter.target,'candidate':candidate,
                     'evidence':{**evidence,'separate_wordpress_preflight':True},
                     'summary':summary}
            module_name='fg_package_context_'+uuid.uuid4().hex
            module=ModuleType(module_name);module.context=context;sys.modules[module_name]=module
            try:
                code=('import streamlit as st\nfrom '+module_name+' import context\n'
                      'from wordpress_package_ui import render_wordpress_package_ui\n'
                      'render_wordpress_package_ui(st,context=context)\n')
                app=AppTest.from_string(code,default_timeout=90).run()
                self.assertEqual(list(app.exception),[])
                next(button for button in app.button if button.label=='Review plugin update').click().run()
                self.assertEqual(list(app.exception),[])
                self.assertTrue(next(button for button in app.button if button.label=='Apply approved plugin update').disabled)
                self.assertEqual(adapter.read(adapter.target),original)
                next(box for box in app.checkbox if box.label=='I approve this exact plugin package update').check().run()
                next(button for button in app.button if button.label=='Apply approved plugin update').click().run()
                self.assertEqual(list(app.exception),[])
                result=context['result'];token=tokens[0];plan['plan_id']=context['plan']
                app.run();self.assertEqual(list(app.exception),[])
                self.assertEqual(len(tokens),1,'A UI rerender must not approve or apply again')
            finally:sys.modules.pop(module_name,None)
        else:
            token = engine.approve(plan['plan_id'],confirmed=True,**identity)
            result = engine.apply(plan['plan_id'],token,**identity)
        self.assertEqual(result['status'],'rolled_back' if force else 'applied')
        self.assertEqual(backups.get_backup(result['backup_id'])['content'],original.content)
        self.assertEqual(adapter.read(adapter.target).content,original.content if force else candidate)
        self.assertEqual(engine.apply(plan['plan_id'],token,**identity),result)

    def test_wp008_official_package_update(self): self.package_case()
    def test_wp008_complete_package_rollback_preserves_new_post(self): self.package_case(True)
    def test_wp008_security_package_update_with_benign_filename_check(self): self.package_case(security=True)
    def test_wp008_security_package_rollback_preserves_new_post(self): self.package_case(True, security=True)

    def fulfillment_case(self, force=False, before_commit=False):
        service = LocalFulfillment(Path(self.temp.name)/('effects-'+uuid.uuid4().hex+'.sqlite'))
        self.addCleanup(service.stop)
        endpoint = 'http://127.0.0.1:'+str(service.port)
        common = "$url='"+endpoint+"';$body=wp_json_encode(array('order'=>$id));"
        old = "function fg_fulfill($event,$id){"+common+"$r=wp_remote_post($url.'/fulfill',array('body'=>$body,'timeout'=>2));return !is_wp_error($r)&&wp_remote_retrieve_response_code($r)===200;}"
        new = """function fg_fulfill($event,$id){global $wpdb;$t=$wpdb->prefix.'fg_local_fulfillment';"""+common+"""
$key=hash('sha256',$event);$insert=$wpdb->query($wpdb->prepare("INSERT IGNORE INTO $t(event,status) VALUES(%s,'sending')",$key));
if($insert===false){return false;}
if($insert!==1){$state=$wpdb->get_var($wpdb->prepare("SELECT status FROM $t WHERE event=%s",$key));if($state==='done'){return true;}
$r=wp_remote_get($url.'/status/'.$key,array('timeout'=>2));if(is_wp_error($r)){return false;}
$code=wp_remote_retrieve_response_code($r);
if($code===200){return $wpdb->update($t,array('status'=>'done'),array('event'=>$key))!==false;}
if($code!==404||$state!=='sending'){return false;}}
$r=wp_remote_post($url.'/fulfill',array('body'=>$body,'headers'=>array('Idempotency-Key'=>$key),'timeout'=>2));
if(is_wp_error($r)||wp_remote_retrieve_response_code($r)!==200){return false;}
return $wpdb->update($t,array('status'=>'done'),array('event'=>$key))!==false;}"""
        retained_orders = []
        def setup(site):
            self.install(site)
            # Keep WP_HTTP_BLOCK_EXTERNAL. Admit only this trusted ephemeral
            # loopback service; the filter denies every other URL in this fixture.
            allow = site.wp/'wp-content/mu-plugins/fg-local-fulfillment-only.php'
            allow.write_text("<?php define('WP_ACCESSIBLE_HOSTS','127.0.0.1');add_filter('pre_http_request',function($pre,$args,$url){return preg_match('~^"+endpoint+"/(fulfill|status/[a-f0-9]{64})$~D',$url)?$pre:new WP_Error('fg_local_only','Only fixed local fixture service allowed');},-999,3);")
            self.addCleanup(allow.unlink, missing_ok=True)
            site.wpcli('eval',"global $wpdb;$wpdb->query('CREATE TABLE IF NOT EXISTS '.$wpdb->prefix.'fg_local_fulfillment(event CHAR(64) PRIMARY KEY,status VARCHAR(16) NOT NULL)');")
        def probe(site):
            event = uuid.uuid4().hex
            before = service.count()
            id = site.wpcli('eval',"$o=wc_create_order();$o->set_total(17);$o->save();echo $o->get_id();")
            retained_orders.append((site, id))
            call = "echo fg_fulfill('"+event+"',"+id+")?'yes':'no';"
            if not force:
                if before_commit:
                    service.reject_next = True
                else:
                    service.drop_next = True
            first = site.wpcli('eval',call)
            if not force:
                service.restart()  # committed side effect survives lost ACK + service death
            second = site.wpcli('eval',call)
            third = site.wpcli('eval',call)  # fresh PHP processes; no in-memory-only dedup
            delta = service.count()-before
            self.assertEqual(site.wpcli('eval',"echo (int)wc_get_order("+id+")->get_total();"),'17')
            return delta == 1 and second == 'yes' and third == 'yes' and (force or first == 'no')
        self.common_plugin_repair('<?php '+old,'<?php '+new,probe,prepare_site=setup,
                                  force_rollback=force,probe_before_forced_rollback=True)
        for site, order_id in retained_orders:
            self.assertEqual(site.wpcli('eval',"echo (int)wc_get_order("+order_id+")->get_total();"),'17')

    def test_woo005_local_lost_ack_restart_and_duplicate_repair(self): self.fulfillment_case()
    def test_woo005_retry_before_remote_commit(self): self.fulfillment_case(before_commit=True)
    def test_woo005_source_rollback_preserves_synthetic_orders(self): self.fulfillment_case(True)


if __name__ == '__main__':
    import io,time
    stream=io.StringIO();started=time.monotonic()
    selected=os.environ.get('FG_PRACTICAL_CASES','all')
    if selected not in ('all','woo005','wp008'):raise ValueError('Fixed nonempty practical suite required')
    names=[name for name in PracticalRepairs.__dict__ if name.startswith('test_') and (selected=='all' or name.startswith('test_'+selected+'_'))]
    result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.TestSuite(PracticalRepairs(n) for n in names))
    print(stream.getvalue())
    proof={'schema':'filip-guard-practical-wp-woo-v1','tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'passed':result.wasSuccessful(),'test_names':names,'seconds':round(time.monotonic()-started,3),'source_sha256':sha256(Path(__file__).read_bytes()).hexdigest(),'production_active':False,'real_ai_calls':0,'external_smtp_messages':0,'commercial_provider_calls':0,'scope':'Official Hello Dolly and Contact Form 7 source packages; benign filename sanitization security regression only, no executable upload; actual WooCommerce with contract-defined local HTTP service, no commercial exactly-once claim.'}
    print('FG_PRACTICAL_PROOF='+json.dumps(proof,sort_keys=True))
    if os.environ.get('FG_PRACTICAL_PROOF'):Path(os.environ['FG_PRACTICAL_PROOF']).write_text(json.dumps(proof,indent=2)+'\n')
    raise SystemExit(0 if result.wasSuccessful() else 1)
