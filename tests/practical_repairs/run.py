"""Four actual WP/Woo local integration drills, not commercial-provider validation."""
import ctypes
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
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


class FixedHelloPackage:
    """Test-only complete two-file package; never exposed as a product adapter."""
    name = 'trusted-hello-two-file-lab-v1'
    def __init__(self, path, origin):
        self.path, self.origin = path, origin
        if not origin.endswith('.test') or path.name != 'hello-dolly':
            raise PermissionError('Fixed disposable plugin only')
    @property
    def target(self):
        return {'origin': self.origin, 'kind': 'lab-plugin-package', 'resource': 'hello-dolly'}
    def read(self, target):
        if target != self.target: raise PermissionError('Wrong package')
        if self.path.is_symlink() or set(p.name for p in self.path.iterdir()) != {'hello.php','readme.txt'}:
            raise PermissionError('Exact two-file package required')
        data = {}
        for p in self.path.iterdir():
            if p.is_symlink() or not p.is_file(): raise PermissionError('Regular package files only')
            data[p.name] = p.read_text()
        content = canonical(data)
        return Snapshot(self.origin, 'lab-plugin-package', 'hello-dolly', content, sha256(content.encode()).hexdigest())
    def compare_and_swap(self, expected, content, *, operation_id):
        data = json.loads(content)
        if set(data) != {'hello.php','readme.txt'} or any(type(v) is not str for v in data.values()):
            raise PermissionError('Fixed trusted package manifest only')
        unchanged(expected, self.read(self.target))
        stage = Path(tempfile.mkdtemp(prefix='fg-hello-stage-', dir=self.path.parent))
        try:
            for name, value in data.items():
                (stage/name).write_text(value)
                (stage/name).chmod(0o600)
            # Both directories are on one filesystem. Linux RENAME_EXCHANGE
            # exchanges the whole package in one syscall, never a mixed pair.
            unchanged(expected, self.read(self.target))
            libc = ctypes.CDLL(None, use_errno=True)
            rename = libc.renameat2
            rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
            rename.restype = ctypes.c_int
            if rename(-100, os.fsencode(stage), -100, os.fsencode(self.path), 2):
                raise OSError(ctypes.get_errno(), 'Atomic lab package exchange failed')
            return self.read(self.target)
        finally:
            shutil.rmtree(stage)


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
    def package_case(self, force=False):
        from run import RealWordPress
        from test_common_autofix import ObjectStore
        packages = []
        for key in ('FG_HELLO_OLD', 'FG_HELLO_NEW'):
            root = Path(os.environ[key])
            packages.append({name:(root/name).read_text() for name in ('hello.php','readme.txt')})
        self.assertIn('Version: 1.6', packages[0]['hello.php'])
        self.assertIn('Version: 1.7.2', packages[1]['hello.php'])
        candidate = canonical(packages[1])
        preflight = RealWordPress('fg-package-preflight.test', shared_database_port=self.fixture.db_port)
        self.addCleanup(preflight.close)
        for site in (preflight, self.fixture):
            plugin = site.wp/'wp-content/plugins/hello-dolly'
            plugin.mkdir()
            self.addCleanup(shutil.rmtree, plugin, ignore_errors=True)
            for name, value in packages[0].items(): (plugin/name).write_text(value)
            site.wpcli('plugin','activate','hello-dolly')
            self.addCleanup(site.wpcli, 'plugin','deactivate','hello-dolly')
        def observe(site):
            # Real WordPress plugin loader/core header parser and actual CSS callback.
            return json.loads(site.wpcli('eval', "require_once ABSPATH.'wp-admin/includes/plugin.php';ob_start();dolly_css();$css=ob_get_clean();echo json_encode(array(get_plugin_data(WP_PLUGIN_DIR.'/hello-dolly/hello.php')['Version'],strpos($css,'.block-editor-page #dolly')!==false));"))
        self.assertEqual(observe(preflight), ['1.6',False])
        self.assertEqual(observe(self.fixture), ['1.6',False])
        for name, value in packages[1].items():
            (preflight.wp/'wp-content/plugins/hello-dolly'/name).write_text(value)
        self.assertEqual(observe(preflight), ['1.7.2',True])
        from package_directory_adapter import PackageDirectoryAdapter
        from package_external_backup import VerifiedPackageBackups
        package_root=Path(self.temp.name)
        staging=package_root/'package-staging';staging.mkdir(mode=0o700)
        adapter = PackageDirectoryAdapter(self.fixture.wp/'wp-content/plugins/hello-dolly',staging,
                                         origin=self.fixture.site_url,resource='hello-dolly')
        candidate_adapter=PackageDirectoryAdapter(preflight.wp/'wp-content/plugins/hello-dolly',staging,
                                         origin=preflight.site_url,resource='hello-dolly')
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
            expected = ['1.6',False] if phase == 'rollback' else ['1.7.2',True]
            self.assertEqual(observe(self.fixture), expected)
            self.assertEqual(self.fixture.wpcli('post','get',newer[0],'--field=post_title'),'Newer synthetic content')
            return phase == 'rollback' or not force
        engine = CommonAutoFix(Path(self.temp.name)/'package-plans.sqlite',backups,adapter,verify,
                               authorize=lambda a,s,t:a==7 and s=='s'*43 and t==adapter.target)
        identity = {'actor':7,'session':'s'*43}
        plan = engine.propose(adapter.target,candidate,{'same_version_preflight':True,'package_source':'official-pinned-hello-revisions'},**identity)
        with self.assertRaises(PermissionError): engine.approve(plan['plan_id'],**identity)
        if not force:
            from wordpress_package_ui import render_wordpress_package_ui
            tokens=[];approve=engine.approve
            def capture(*args,**kwargs):
                token=approve(*args,**kwargs);tokens.append(token);return token
            engine.approve=capture
            class UI:
                def expander(self,*args,**kwargs):return self
                def __enter__(self):return self
                def __exit__(self,*args):pass
                def caption(self,*args):pass
                def write(self,*args):pass
                def json(self,*args):pass
                def checkbox(self,*args,**kwargs):return True
                def button(self,label,**kwargs):return label=='Apply approved plugin update'
            context={'engine':engine,'identity':identity,'target':adapter.target,'candidate':candidate,
                     'evidence':{'separate_wordpress_preflight':True},'plan':plan['plan_id'],
                     'summary':'Hello Dolly 1.6 to 1.7.2, complete verified package'}
            result=render_wordpress_package_ui(UI(),context=context);token=tokens[0]
        else:
            token = engine.approve(plan['plan_id'],confirmed=True,**identity)
            result = engine.apply(plan['plan_id'],token,**identity)
        self.assertEqual(result['status'],'rolled_back' if force else 'applied')
        self.assertEqual(backups.get_backup(result['backup_id'])['content'],original.content)
        self.assertEqual(adapter.read(adapter.target).content,original.content if force else candidate)
        self.assertEqual(engine.apply(plan['plan_id'],token,**identity),result)

    def test_wp008_official_package_update(self): self.package_case()
    def test_wp008_complete_package_rollback_preserves_new_post(self): self.package_case(True)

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
    proof={'schema':'filip-guard-practical-wp-woo-v1','tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'passed':result.wasSuccessful(),'test_names':names,'seconds':round(time.monotonic()-started,3),'source_sha256':sha256(Path(__file__).read_bytes()).hexdigest(),'production_active':False,'real_ai_calls':0,'external_smtp_messages':0,'commercial_provider_calls':0,'scope':'Official two-file plugin source package and actual WooCommerce with contract-defined local HTTP service only; no vulnerability or commercial exactly-once claim.'}
    print('FG_PRACTICAL_PROOF='+json.dumps(proof,sort_keys=True))
    if os.environ.get('FG_PRACTICAL_PROOF'):Path(os.environ['FG_PRACTICAL_PROOF']).write_text(json.dumps(proof,indent=2)+'\n')
    raise SystemExit(0 if result.wasSuccessful() else 1)
