"""Real, disposable WordPress REST tests. Requires local PHP/WP-CLI and a SQL DB.

Never point this runner at an existing WordPress installation. It copies a clean
WordPress source tree, creates its own database and generated test credentials,
starts loopback HTTP/TLS servers, and destroys resources on exit. No public site.
"""
from contextlib import ExitStack,contextmanager
from datetime import datetime, timedelta, timezone
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import re
import shutil
import socket
import socketserver
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backup import BackupManager
from wordpress_autofix_engine import AutoFixEngine
from wordpress_rest_gateway import WordPressRESTGateway, WordPressRESTAuthenticationError, WordPressRESTError
from wordpress_revision_guard import RevisionMismatchError


def php_quote(value):
    return "'" + str(value).replace('\\', '\\\\').replace("'", "\\'") + "'"


class RealWordPress:
    def __init__(self, hostname='fgwp.test', shared_database_port=None):
        if not re.fullmatch(r'[a-z0-9-]+\.test', hostname):
            raise ValueError('Only isolated .test fixture hostnames are allowed')
        self.hostname = hostname
        self.site_url = 'https://' + hostname
        self.shared_database_port = shared_database_port
        self.stack = ExitStack()
        try:
            self._setup()
        except BaseException:
            self.stack.close()
            raise

    def _setup(self):
        self.temp = self.stack.enter_context(tempfile.TemporaryDirectory(prefix='fg-real-wp-'))
        self.root = Path(self.temp)
        self.php = os.environ.get('FG_WP_PHP_BINARY', 'php')
        self.php_args = [self.php]
        if os.environ.get('FG_WP_PHP_INI'):
            self.php_args += ['-c', os.environ['FG_WP_PHP_INI']]
        self.php_args += ['-d', 'opcache.enable_cli=0']
        self.cli = os.environ['FG_WP_CLI']
        self.wp = self.root / 'wordpress'
        shutil.copytree(os.environ['FG_WP_SOURCE'], self.wp)
        if (self.wp / 'wp-config.php').exists():
            raise RuntimeError('Only a clean WordPress source tree is allowed')
        self.database = 'fg_test_' + secrets.token_hex(6)
        self.db_port = shared_port = self.shared_database_port
        if shared_port is None:
            self.db_port = int(os.environ.get('FG_WP_DB_PORT', '3306'))
        if os.environ.get('FG_WP_DB_SERVER') and shared_port is None:
            self.start_database()
        self.create_database()
        self.configure_wordpress()
        self.wpcli('core', 'install', '--url=' + self.site_url, '--title=FILIP GUARD isolated fixture',
                   '--admin_user=fg-admin', '--admin_email=fixture@example.invalid',
                   '--admin_password=' + secrets.token_urlsafe(32), '--skip-email')
        self.wpcli('option', 'update', 'permalink_structure', '/%postname%/')
        plugin = self.wp / 'wp-content/plugins/filip-guard-companion'
        plugin.mkdir()
        shutil.copyfile(ROOT / 'wordpress_companion/filip-guard-companion.php', plugin / 'filip-guard-companion.php')
        self.wpcli('plugin', 'activate', 'filip-guard-companion')
        observer = self.wp / 'wp-content/mu-plugins'
        observer.mkdir(exist_ok=True)
        (observer / 'fg-fixture-observer.php').write_text((ROOT / 'tests/real_wordpress/observer.php').read_text())
        self.editor_id = int(self.wpcli('user', 'create', 'fg-editor', 'editor@example.invalid',
                                      '--role=editor', '--user_pass=' + secrets.token_urlsafe(24), '--porcelain'))
        self.subscriber_id = int(self.wpcli('user', 'create', 'fg-subscriber', 'subscriber@example.invalid',
                                          '--role=subscriber', '--user_pass=' + secrets.token_urlsafe(24), '--porcelain'))
        self.admin_id = int(self.wpcli('user', 'get', 'fg-admin', '--field=ID'))
        self.admin_password = self.wpcli('user', 'application-password', 'create', 'fg-admin', 'FG owner fixture', '--porcelain')
        self.editor_password = self.wpcli('user', 'application-password', 'create', 'fg-editor', 'FG integration', '--porcelain')
        self.subscriber_password = self.wpcli('user', 'application-password', 'create', 'fg-subscriber', 'FG integration', '--porcelain')
        self.start_servers()
        self.inject_fault = []
        self.write_seen = False
        self.request_count = 0

    def command(self, args, *, input=None):
        result = subprocess.run(args, input=input, text=True, capture_output=True, timeout=60)
        if result.returncode:
            # Deliberately omit command/arguments: they may contain test secrets.
            raise RuntimeError('Local fixture command failed; diagnostic: ' + result.stderr[-400:].replace(
                getattr(self, 'editor_password', 'unused-marker'), '[redacted]'))
        return result.stdout.strip()

    def wpcli(self, *args):
        return self.command(self.php_args + [self.cli, '--path=' + str(self.wp), '--skip-themes', '--no-color'] + list(args))

    def start_database(self):
        port_socket = socket.socket()
        port_socket.bind(('127.0.0.1', 0))
        self.db_port = port_socket.getsockname()[1]
        port_socket.close()
        log = self.stack.enter_context(open(self.root / 'database.log', 'w'))
        process = subprocess.Popen([os.environ['FG_WP_DB_SERVER'], '--no-defaults',
            '--basedir=' + os.environ['FG_WP_DB_BASEDIR'], '--datadir=' + os.environ['FG_WP_DB_DATADIR'],
            '--socket=', '--bind-address=127.0.0.1', '--port=' + str(self.db_port),
            '--pid-file=' + str(self.root / 'database.pid'), '--skip-log-bin'], stdout=log, stderr=log)
        self.stack.callback(self.stop_process, process)
        for _ in range(100):
            if process.poll() is not None:
                raise RuntimeError('Isolated SQL server failed to start')
            try:
                with socket.create_connection(('127.0.0.1', self.db_port), timeout=.2):
                    return
            except OSError:
                time.sleep(.1)
        raise RuntimeError('Isolated SQL server startup timeout')

    @staticmethod
    def stop_process(process):
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

    def create_database(self):
        script = self.root / 'database.php'
        script.write_text('''<?php
$p=json_decode(stream_get_contents(STDIN),true);
$d=new mysqli('127.0.0.1',$p['user'],$p['password'],'',$p['port']);
if(!$d->query('CREATE DATABASE `'.$p['database'].'` CHARACTER SET utf8mb4')){exit(2);}
''')
        self.db_user = os.environ.get('FG_WP_DB_USER', 'root')
        self.db_password = os.environ.get('FG_WP_DB_PASSWORD', '')
        self.command(self.php_args + [str(script)], input=json.dumps(dict(user=self.db_user,
            password=self.db_password, port=self.db_port, database=self.database)))
        self.stack.callback(self.drop_database)

    def drop_database(self):
        script = self.root / 'drop-database.php'
        script.write_text("<?php $p=json_decode(stream_get_contents(STDIN),true); $d=new mysqli('127.0.0.1',$p['user'],$p['password'],'',$p['port']); $d->query('DROP DATABASE `'.$p['database'].'`');")
        self.command(self.php_args + [str(script)], input=json.dumps(dict(user=self.db_user,
            password=self.db_password, port=self.db_port, database=self.database)))

    def configure_wordpress(self):
        constants = dict(DB_NAME=self.database, DB_USER=self.db_user, DB_PASSWORD=self.db_password,
            DB_HOST='127.0.0.1:' + str(self.db_port), DB_CHARSET='utf8mb4', DB_COLLATE='',
            WP_HOME=self.site_url, WP_SITEURL=self.site_url, WP_ENVIRONMENT_TYPE='staging')
        for key in ('AUTH_KEY','SECURE_AUTH_KEY','LOGGED_IN_KEY','NONCE_KEY','AUTH_SALT','SECURE_AUTH_SALT','LOGGED_IN_SALT','NONCE_SALT'):
            constants[key] = secrets.token_urlsafe(48)
        text = '<?php\n' + ''.join('define(' + php_quote(k) + ',' + php_quote(v) + ');\n' for k,v in constants.items())
        text += "define('FILIP_GUARD_TEST_REPAIRS',true);\ndefine('WP_HTTP_BLOCK_EXTERNAL',true);\ndefine('DISABLE_WP_CRON',true);\ndefine('WP_DEBUG',false);\n$table_prefix='wp_';\ndefine('ABSPATH',__DIR__.'/');\nrequire_once ABSPATH.'wp-settings.php';\n"
        path = self.wp / 'wp-config.php'
        path.write_text(text)
        path.chmod(0o600)

    def start_servers(self):
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, self.hostname)])
        now = datetime.now(timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=1))
            .not_valid_after(now+timedelta(hours=2)).add_extension(x509.SubjectAlternativeName([x509.DNSName(self.hostname)]),False)
            .add_extension(x509.BasicConstraints(ca=True,path_length=0),True).sign(key,hashes.SHA256()))
        certfile,keyfile=self.root/'fixture.crt',self.root/'fixture.key'
        certfile.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        keyfile.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
        keyfile.chmod(0o600)
        raw_socket=socket.socket();raw_socket.bind(('127.0.0.1',0));self.http_port=raw_socket.getsockname()[1];raw_socket.close()
        router=self.root/'router.php'
        proof_file=self.wp/'.well-known/filip-guard-verification.txt'
        router.write_text("<?php $_SERVER['HTTPS']='on'; $_SERVER['SERVER_PORT']='443'; "
            "if ($_SERVER['REQUEST_URI']==='/.well-known/filip-guard-verification.txt' && is_file("+php_quote(proof_file)+")) return false; "
            "require "+php_quote(self.wp/'index.php')+";\n")
        log=self.stack.enter_context(open(self.root/'php-server.log','w'))
        self.php_server_command = self.php_args + ['-S', '127.0.0.1:' + str(self.http_port), '-t', str(self.wp), str(router)]
        self.php_server_log = log
        self.restart_php_server()
        fixture=self
        class Proxy(BaseHTTPRequestHandler):
            protocol_version='HTTP/1.1'
            def do_GET(self): self.forward()
            def do_POST(self): self.forward()
            def log_message(self,*args): pass
            def forward(self):
                fixture.request_count += 1
                body=self.rfile.read(int(self.headers.get('Content-Length','0')))
                upstream=http.client.HTTPConnection('127.0.0.1',fixture.http_port,timeout=15)
                try:
                    upstream.request(self.command,self.path,body=body,
                        headers={**dict(self.headers),'Host':fixture.hostname,'Connection':'close'})
                    response=upstream.getresponse(); data=response.read()
                    self.send_response(response.status)
                    for k,v in response.getheaders():
                        if k.lower() not in ('content-length','connection','transfer-encoding','server','date'):
                            self.send_header(k,v)
                    self.send_header('Content-Length',str(len(data)))
                    self.send_header('Connection','close'); self.end_headers(); self.wfile.write(data)
                finally:
                    upstream.close()
        server=ThreadingHTTPServer(('127.0.0.1',0),Proxy)
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.load_cert_chain(certfile,keyfile)
        server.socket=context.wrap_socket(server.socket,server_side=True)
        self.tls_port=server.server_address[1]
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.stack.callback(server.server_close);self.stack.callback(server.shutdown)
        self.client_context=ssl.create_default_context(cafile=str(certfile))
        for _ in range(100):
            try:
                with socket.create_connection(('127.0.0.1',self.http_port),timeout=.2):break
            except OSError:time.sleep(.05)

    def restart_php_server(self):
        # Configuration constants are boot-time settings. Use a fresh PHP process
        # instead of depending on a running server's opcode/stat cache refresh.
        previous = getattr(self, 'php_server', None)
        if previous is not None:
            self.stop_process(previous)
        process = subprocess.Popen(self.php_server_command,
                                   stdout=self.php_server_log, stderr=self.php_server_log)
        self.php_server = process
        self.stack.callback(self.stop_process, process)
        for _ in range(100):
            if process.poll() is not None:
                raise RuntimeError('Isolated PHP server failed to restart')
            try:
                with socket.create_connection(('127.0.0.1', self.http_port), timeout=.2):
                    return
            except OSError:
                time.sleep(.05)
        raise RuntimeError('Isolated PHP server restart timeout')

    def connector(self, hostname, timeout=15):
        if hostname != self.hostname: raise ValueError('Unexpected local fixture hostname')
        raw=socket.create_connection(('127.0.0.1',self.tls_port),timeout=timeout)
        connection = self.client_context.wrap_socket(raw,server_hostname=hostname)
        fixture = self
        class FaultSocket:
            buffered = None
            fault = None
            def settimeout(self, timeout): connection.settimeout(timeout)
            def getpeercert(self, *args, **kwargs): return connection.getpeercert(*args, **kwargs)
            def close(self): connection.close()
            def sendall(self, wire):
                header, _, body = wire.partition(b'\r\n\r\n')
                method, path, _ = header.split(b'\r\n', 1)[0].decode().split(' ')
                if fixture.inject_fault:
                    candidate = fixture.inject_fault[0]
                    resource = path.startswith('/wp-json/filip-guard/v1/resources/')
                    matches = ((candidate in ('write_drop', 'write_truncate') and method == 'POST')
                        or (candidate == 'verification_drop' and method == 'GET' and resource and fixture.write_seen)
                        or (candidate == 'rollback_drop' and method == 'POST' and b':rollback' in body))
                    if matches:
                        self.fault = fixture.inject_fault.pop(0)
                if method == 'POST' and path.startswith('/wp-json/filip-guard/'):
                    fixture.write_seen = True
                connection.sendall(wire)
            def recv(self, size):
                if self.fault:
                    pieces = []
                    while True:
                        piece = connection.recv(65536)
                        if not piece: break
                        pieces.append(piece)
                    data = b''.join(pieces)
                    fault, self.fault = self.fault, None
                    if fault != 'write_truncate':
                        raise TimeoutError('Simulated connection loss after real WordPress response')
                    self.buffered = data[:-8]
                if self.buffered is not None:
                    data, self.buffered = self.buffered[:size], self.buffered[size:]
                    return data
                return connection.recv(size)
        return FaultSocket()

    def gateway(self, subscriber=False, wrong=False, owner=False):
        if owner: provider=lambda:('fg-admin',self.admin_password)
        elif subscriber: provider=lambda:('fg-subscriber',self.subscriber_password)
        elif wrong: provider=lambda:('fg-editor','fictitious-invalid-password')
        else: provider=lambda:('fg-editor',self.editor_password)
        return WordPressRESTGateway(self.site_url,provider)

    def post(self):
        return int(self.wpcli('post','create','--post_type=post','--post_status=publish',
            '--post_title=Fixture post','--post_author='+str(self.editor_id),'--post_content=<p>Original</p>','--porcelain'))

    def close(self): self.stack.close()


class RealWordPressTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture=RealWordPress()
        cls.addClassCleanup(cls.fixture.close)
        cls.network=patch('wordpress_secure_https.create_verified_connection',side_effect=cls.fixture.connector)
        cls.network.start();cls.addClassCleanup(cls.network.stop)

    def setUp(self):
        self.fixture.inject_fault=[]; self.fixture.write_seen=False
        self.post_id=self.fixture.post()
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.gateway=self.fixture.gateway()
        self.engine=AutoFixEngine(Path(self.temp.name)/'engine.sqlite',BackupManager(Path(self.temp.name)/'backup.sqlite'),self.gateway)
        self.session=dict(user_id=self.fixture.editor_id,session_id=secrets.token_urlsafe(32))

    def snapshot(self):
        return self.gateway.read_authorized('https://fgwp.test','post',self.post_id,self.fixture.editor_id)

    def approved(self):
        plan=self.engine.propose(site_url='https://fgwp.test',resource_type='post',resource_id=self.post_id,
            proposed_content='<p>Updated</p>',**self.session)['plan_id']
        return plan,self.engine.approve(plan,confirmed=True,**self.session)

    def test_real_streamlit_user_journey_scan_repair_restore_and_monitor(self):
        from streamlit.testing.v1 import AppTest
        from customer_auth import CustomerAuth
        from customer_sites import CustomerSites
        from guard_application import GuardApplication
        from monitoring_service import MonitoringService
        from monitoring_scan import SecureMonitoringScan
        from contextual_advisor import ContextualAdvisor
        from test_contextual_advisor import SimulatedProvider
        from test_verified_external_backups import MemoryStore
        root=Path(self.temp.name)
        destination=int(self.fixture.wpcli('post','create','--post_type=page','--post_status=publish',
            '--post_title=Verified destination','--post_name=verified-destination','--post_content=<h1>Destination</h1>','--porcelain'))
        replacement=self.fixture.wpcli('eval',f'echo get_permalink({destination});')
        missing=self.fixture.site_url+'/missing-ui-destination/'
        original='<h1>Source</h1><a href="'+missing+'">Destination</a>'
        source=int(self.fixture.wpcli('post','create','--post_type=post','--post_status=publish',
            '--post_title=UI source','--post_content='+original,'--porcelain'))
        source_url=self.fixture.wpcli('eval',f'echo get_permalink({source});')
        master=secrets.token_bytes(32)
        auth=CustomerAuth(root/'ui-accounts.sqlite')
        store=MemoryStore()  # Explicitly simulated external provider; AES-GCM archive is real.
        sites=CustomerSites(auth,root/'ui-sites',lambda _:master,active_key_id='ui-test',
            object_store=store,gateway_factory=WordPressRESTGateway)
        scanner=SecureMonitoringScan(min_gap=0.05,max_seconds=30)
        monitor=MonitoringService(sites,root/'ui-monitor.sqlite',scanner=scanner)
        app=GuardApplication(sites,monitor,authorized_test_origins=[self.fixture.site_url],
            scanner=scanner,simulated_storage=True,allow_registration=True)
        simulated_advisor=ContextualAdvisor(root/'ui-model-ledger.sqlite',SimulatedProvider())
        with patch('guard_application_ui.configured_guard_application',return_value=app),patch('contextual_advisor.configured_advisor',return_value=simulated_advisor):
            at=AppTest.from_file(str(ROOT/'app.py'),default_timeout=90).run()
            def run():
                at.run();self.assertEqual(list(at.exception),[])
                self.assertFalse(list(at.error),[x.value for x in at.error])
            def text(label,value):next(x for x in at.text_input if x.label==label).set_value(value)
            def click(label):next(x for x in at.button if x.label==label).click();run()
            next(x for x in at.checkbox if x.label=='Create an account').check();run()
            text('Account username','ui-customer');text('Account password','Generated-test-account-password')
            click('Create account')
            text('WordPress username','fg-admin');text('WordPress Application Password',self.fixture.admin_password)
            click('Authorize site')
            session=at.session_state['fg_customer_session'];site=sites.list_sites(session)[0]['site_id']
            next(x for x in at.selectbox if x.label=='Page to scan').set_value(source_url)
            next(x for x in at.number_input if x.label=='Maximum pages for this scan').set_value(1)
            click('Scan authorized site')
            click('Analyze context with AI')
            self.assertEqual(app.advice(session,site)['status'],'model-assisted')
            self.assertTrue(all(x['autofix'] is False for x in app.advice(session,site)['recommendations']))
            self.assertTrue(app.proposals(session,site,app.scan_record(session,site)['scan_id']))
            next(x for x in at.selectbox if x.label=='Replacement page').set_value(replacement)
            click('Prepare exact repair proposal')
            self.assertTrue(next(x for x in at.button if x.label=='Approve and apply test change').disabled)
            next(x for x in at.checkbox if x.label=='I approve exactly this change').check();run()
            click('Approve and apply test change')
            history=app.history(session,site);repair=next(x for x in history if x['kind']=='repair')
            self.assertEqual(repair['repair']['result']['status'],'applied')
            self.assertTrue(store.objects)
            click('Recheck changed page')
            self.assertNotIn(missing,[x['link'] for x in app.scan_record(session,site)['report']['broken']])
            click('Review rollback')
            next(x for x in at.checkbox if x.label=='I approve exactly this change').check();run()
            click('Approve and apply test change')
            actual=self.fixture.wpcli('post','get',str(source),'--field=post_content')
            self.assertEqual(actual,original)
            next(x for x in at.checkbox if x.label=='Enable periodic monitoring').check()
            next(x for x in at.number_input if x.label=='Maximum pages per check').set_value(1)
            click('Save monitoring settings')
            result=monitor.run_once();self.assertEqual(result['status'],'complete');run()
            self.assertFalse(result['repairs_authorized']);self.assertTrue(monitor.history(session,site))
            self.assertTrue(monitor.notifications(session))
            click('Sign out')
            next(x for x in at.checkbox if x.label=='Create an account').uncheck();run()
            text('Account username','ui-customer');text('Account password','Generated-test-account-password');click('Sign in')
            self.assertEqual(len(app.history(at.session_state['fg_customer_session'],site)),2)
            if os.environ.get('FG_UI_PROOF_PATH'):
                Path(os.environ['FG_UI_PROOF_PATH']).write_text(json.dumps({
                    'status':'passed','wordpress':'real','database':'real MySQL',
                    'entrypoint':'app.py','journey':['register','authorize','scan','advisor','diff','explicit approval',
                        'encrypted verified backup','REST write','verify','explicit rollback','monitor','notifications','new login'],
                    'model_inference':'simulated-contract-only','external_object_store':'simulated','email':'not sent','production':'disabled'},indent=2))

    def test_real_auth_and_permissions(self):
        self.assertEqual(self.snapshot().content,'<p>Original</p>')
        with self.assertRaises(WordPressRESTAuthenticationError):
            self.fixture.gateway(wrong=True).read_authorized('https://fgwp.test','post',self.post_id,self.fixture.editor_id)
        with self.assertRaises(PermissionError):
            self.fixture.gateway(subscriber=True).read_authorized('https://fgwp.test','post',self.post_id,self.fixture.subscriber_id)

    def common_plugin_repair(self, original, candidate, check, *, force_rollback=False, theme_source=False, prepare_site=None, json_configuration=False, after_backup=None, rollback_check=None, probe_before_forced_rollback=False):
        """Two actual disposable WordPress sites: preflight and repair target."""
        from common_autofix import CommonAutoFix
        from isolated_code_adapter import IsolatedCodeAdapter
        from isolated_data_adapters import IsolatedJSONConfigurationAdapter
        from verified_external_backups import VerifiedExternalBackups
        if not hasattr(type(self), 'code_preflight'):
            type(self).code_preflight = RealWordPress('fg-preflight.test', shared_database_port=self.fixture.db_port)
            type(self).addClassCleanup(type(self).code_preflight.close)
        preflight = type(self).code_preflight
        preflight.fg_repair_post_id = preflight.post()
        self.fixture.fg_repair_post_id = self.post_id
        paths = []
        for site in (preflight, self.fixture):
            site.fg_repair_path = site.wpcli('eval', 'echo wp_parse_url(get_permalink('+str(site.fg_repair_post_id)+'),PHP_URL_PATH);')
            if prepare_site is not None:prepare_site(site)
            if theme_source:
                previous=site.wpcli('option','get','stylesheet')
                parent=site.wp/'wp-content/themes/fg-parent-lab'
                child=site.wp/'wp-content/themes/fg-child-lab'
                parent.mkdir();child.mkdir()
                self.addCleanup(shutil.rmtree,parent,ignore_errors=True)
                self.addCleanup(shutil.rmtree,child,ignore_errors=True)
                self.addCleanup(site.wpcli,'theme','activate',previous)
                (parent/'style.css').write_text('/* Theme Name: FG disposable parent */')
                (parent/'index.php').write_text('<?php ?><!doctype html><html><body><?php while(have_posts()):the_post(); ?><article><?php the_content(); ?></article><?php endwhile; ?></body></html>')
                (child/'style.css').write_text('/*\nTheme Name: FG disposable child\nTemplate: fg-parent-lab\n*/')
                site.wpcli('theme','activate','fg-child-lab')
                root=child
            else:
                root = site.wp/'wp-content/mu-plugins'
            old_mode = root.stat().st_mode & 0o777
            root.chmod(0o700)
            self.addCleanup(root.chmod, old_mode)
            path = root/('site_config.json' if json_configuration else 'functions.php' if theme_source else 'fg-generated-code.php')
            self.addCleanup(lambda path=path: path.unlink(missing_ok=True))
            path.write_text(original); path.chmod(0o600)
            paths.append(path)
        # Reused servers must load the defective source afresh too. Otherwise
        # a previous candidate can make the baseline spuriously look repaired.
        for site in (preflight,self.fixture):site.restart_php_server()
        self.assertFalse(check(preflight), 'Same defect must reproduce in preflight')
        self.assertFalse(check(self.fixture), 'Target defect must reproduce')
        paths[0].write_text(candidate)
        # A separate installation must also observe the newly loaded code, not
        # a long-lived PHP worker's cached source/opcode state.
        preflight.restart_php_server()
        self.assertTrue(check(preflight), 'Separate real WordPress preflight must pass: '+getattr(preflight,'fg_check_failure',''))
        adapter = (IsolatedJSONConfigurationAdapter(paths[1].parent,origin=self.fixture.site_url)
            if json_configuration else IsolatedCodeAdapter(paths[1].parent, origin=self.fixture.site_url,
                resource_name=paths[1].name, resource_kind='php-source'))
        class Store:
            def __init__(self): self.objects={}
            def put(self,k,v): self.objects[k]=v
            def get(self,k): return self.objects[k]
        key = os.urandom(32)
        root = Path(self.temp.name)
        backups = VerifiedExternalBackups(root/'common-backups.sqlite',root/'common-receipts.sqlite',
            adapter.origin,Store(),lambda key_id:key,key_id='ephemeral-real-wp-code')
        if after_backup is not None:
            save=backups.create_backup
            def save_then_legitimate_change(*args,**kwargs):
                # This test hook must remain transparent to the durable D01
                # operation binding; it only injects a later legitimate edit.
                identifier=save(*args,**kwargs);after_backup(self.fixture);return identifier
            backups.create_backup=save_then_legitimate_change
        def verify(before,written,phase):
            self.fixture.restart_php_server()
            if phase == 'rollback':
                accepted=rollback_check(self.fixture) if rollback_check is not None else not check(self.fixture)
                return written.content == original and accepted
            accepted=check(self.fixture) if not force_rollback or probe_before_forced_rollback else False
            return not force_rollback and accepted
        engine = CommonAutoFix(root/'common-repairs.sqlite',backups,adapter,verify,
            authorize=lambda a,s,t:a==7 and s=='s'*43 and t==adapter.target)
        identity={'actor':7,'session':'s'*43}
        plan=engine.propose(adapter.target,candidate,{'same_version_preflight':True,
            'wordpress_source':'same-pinned-disposable-fixture','synthetic_only':True},**identity)
        with self.assertRaises(PermissionError): engine.approve(plan['plan_id'],**identity)
        token=engine.approve(plan['plan_id'],confirmed=True,**identity)
        outcome=engine.apply(plan['plan_id'],token,**identity)
        self.assertEqual(outcome['status'],'rolled_back' if force_rollback else 'applied')
        self.assertEqual(backups.get_backup(outcome['backup_id'])['content'],original)
        self.assertEqual(paths[1].read_text(),original if force_rollback else candidate)
        if force_rollback and rollback_check is not None:self.assertTrue(rollback_check(self.fixture))
        else:self.assertEqual(check(self.fixture),not force_rollback)
        self.assertEqual(engine.apply(plan['plan_id'],token,**identity),outcome)

    @staticmethod
    def lab_owner_request(site,path):
        # Select this separate installation's pinned fixture certificate/socket;
        # the ordinary class-wide connector belongs to the primary test site.
        with patch('wordpress_secure_https.create_verified_connection',side_effect=site.connector):
            return site.gateway(owner=True)._request(path)

    @staticmethod
    def lab_http(site,path):
        connection=http.client.HTTPConnection('127.0.0.1',site.http_port,timeout=10)
        try:
            connection.request('GET',path,headers={'Host':site.hostname,'Connection':'close'})
            response=connection.getresponse()
            return response.status,response.read()
        finally:connection.close()

    def fatal_plugin_case(self, *, force_rollback=False):
        prefix="<?php add_filter('pre_wp_mail','__return_false'); "
        original=prefix+"add_filter('the_content',function($content){return fg_removed_vendor_formatter($content);});"
        candidate=prefix+"add_filter('the_content',function($content){return function_exists('fg_removed_vendor_formatter') ? fg_removed_vendor_formatter($content) : $content;});"
        def check(site):
            status,body=self.lab_http(site,site.fg_repair_path)
            return status==200 and b'Original' in body and b'critical error' not in body.lower()
        self.common_plugin_repair(original,candidate,check,force_rollback=force_rollback)

    def test_catalogue_wp001_real_plugin_fatal_repaired_after_separate_site_preflight(self):
        self.fatal_plugin_case()

    def test_catalogue_wp001_failed_postcheck_restores_original_plugin_without_replay(self):
        self.fatal_plugin_case(force_rollback=True)

    def removed_child_theme_hook_case(self, *, force_rollback=False):
        # Explicitly optional retired helper: unrelated theme/post behavior must survive.
        original="<?php add_filter('pre_wp_mail','__return_false'); add_action('after_setup_theme',function(){fg_retired_optional_theme_setup();});"
        candidate="<?php add_filter('pre_wp_mail','__return_false'); add_action('after_setup_theme',function(){if(function_exists('fg_retired_optional_theme_setup')){fg_retired_optional_theme_setup();}});"
        def check(site):
            status,body=self.lab_http(site,site.fg_repair_path)
            if status!=200 or b'Original' not in body or b'critical error' in body.lower():return False
            if site.wpcli('option','get','stylesheet')!='fg-child-lab':return False
            status,body=self.lab_http(site,'/wp-json/wp/v2/posts/'+str(site.fg_repair_post_id))
            return status==200 and json.loads(body).get('id')==site.fg_repair_post_id
        self.common_plugin_repair(original,candidate,check,force_rollback=force_rollback,theme_source=True)

    def test_catalogue_wp002_child_theme_removed_optional_hook_repaired_without_replacing_theme(self):
        self.removed_child_theme_hook_case()

    def test_catalogue_wp002_child_theme_failed_postcheck_restores_exact_source(self):
        self.removed_child_theme_hook_case(force_rollback=True)

    def test_catalogue_wp014_actual_rest_permission_repaired_and_roles_verified(self):
        prefix="<?php add_filter('pre_wp_mail','__return_false'); "
        def source(permission):
            return prefix+"add_action('rest_api_init',function(){register_rest_route('fg-lab/v1','/private',array('methods'=>'GET','callback'=>function(){return array('private'=>'synthetic-admin-setting');},'permission_callback'=>"+permission+"));});"
        def check(site):
            status,body=self.lab_http(site,'/wp-json/fg-lab/v1/private')
            if status not in (401,403) or b'synthetic-admin-setting' in body:return False
            for actor,expected in ((site.admin_id,'200'),(site.editor_id,'403'),(site.subscriber_id,'403')):
                actual=site.wpcli('eval',"wp_set_current_user("+str(actor)+");echo rest_do_request('/fg-lab/v1/private')->get_status();")
                if actual.strip()!=expected:return False
            return True
        self.common_plugin_repair(source("'__return_true'"),
            source("function(){return current_user_can('manage_options');}"),check)

    def blocked_rest_case(self, *, force_rollback=False):
        # A local plugin rule wrongly blocks public REST routes. Removing that
        # blanket override must preserve WordPress/private-route permissions.
        prefix="<?php add_filter('pre_wp_mail','__return_false'); "
        prefix+="add_action('rest_api_init',function(){register_rest_route('fg-lab/v1','/restricted',array('methods'=>'GET','callback'=>function(){return array('private'=>'synthetic');},'permission_callback'=>function(){return current_user_can('manage_options');}));});"
        original=prefix+"add_filter('rest_authentication_errors',function($result){return new WP_Error('fg_blanket_rule','blocked',array('status'=>403));},99);"
        candidate=prefix+"add_filter('rest_authentication_errors',function($result){return $result;},99);"
        def check(site):
            status,body=self.lab_http(site,'/wp-json/wp/v2/posts/'+str(site.fg_repair_post_id))
            if status!=200:return False
            post=json.loads(body)
            if post.get('id')!=site.fg_repair_post_id or 'Original' not in post.get('content',{}).get('rendered',''):return False
            status,body=self.lab_http(site,'/wp-json/fg-lab/v1/restricted')
            return status in (401,403) and b'"private":"synthetic"' not in body
        self.common_plugin_repair(original,candidate,check,force_rollback=force_rollback)

    def test_catalogue_wp012_blanket_rest_rule_repaired_without_opening_private_route(self):
        self.blocked_rest_case()

    def test_catalogue_wp012_failed_postcheck_restores_original_rule(self):
        self.blocked_rest_case(force_rollback=True)

    def permalink_rules_case(self, *, force_rollback=False):
        # A plugin incorrectly prepends a catch-all 404 rule to the persisted
        # WordPress rules. Fix the source filter, without rewriting URL/options
        # or flushing customer rules as an unapproved application side effect.
        prefix="<?php add_filter('pre_wp_mail','__return_false'); "
        original=prefix+"add_filter('option_rewrite_rules',function($rules){return array('^(.+?)/?$'=>'index.php?error=404')+(is_array($rules)?$rules:array());});"
        candidate=prefix+"add_filter('option_rewrite_rules',function($rules){return $rules;});"

        def prepare(site):
            page=int(site.wpcli('post','create','--post_type=page','--post_status=publish',
                '--post_title=Synthetic preserved page','--post_content=<p>Synthetic preserved page</p>','--porcelain'))
            site.fg_preserved_page_path=site.wpcli('eval','echo wp_parse_url(get_permalink('+str(page)+'),PHP_URL_PATH);')
            site.wpcli('rewrite','flush')
            site.fg_original_rewrite_rules=site.wpcli('eval','global $wpdb;echo hash("sha256",$wpdb->get_var("SELECT option_value FROM {$wpdb->options} WHERE option_name=\'rewrite_rules\'"));')

        def check(site):
            status,body=self.lab_http(site,site.fg_repair_path)
            if status!=200 or b'Original' not in body:return False
            status,body=self.lab_http(site,site.fg_preserved_page_path)
            if status!=200 or b'Synthetic preserved page' not in body:return False
            status,_=self.lab_http(site,'/fg-definitely-missing-route-'+str(site.fg_repair_post_id)+'/')
            if status!=404:return False
            digest=site.wpcli('eval','global $wpdb;echo hash("sha256",$wpdb->get_var("SELECT option_value FROM {$wpdb->options} WHERE option_name=\'rewrite_rules\'"));')
            return digest==site.fg_original_rewrite_rules

        self.common_plugin_repair(original,candidate,check,
            force_rollback=force_rollback,prepare_site=prepare)

    def test_catalogue_wp003_permalink_rule_repair_preserves_pages_and_persisted_rules(self):
        self.permalink_rules_case()

    def test_catalogue_wp003_failed_postcheck_restores_plugin_without_rewriting_options(self):
        self.permalink_rules_case(force_rollback=True)

    def home_host_configuration_case(self, *, force_rollback=False):
        # Actual canonical redirect loop caused by a mismatched configured home
        # host behind the fixture proxy, which forwards a fixed upstream Host. Never follow external URLs.
        from urllib.parse import urlsplit
        original=json.dumps({'home_prefix':'www'},sort_keys=True)
        candidate=json.dumps({'home_prefix':'none'},sort_keys=True)
        def prepare(site):
            path=site.wp/'wp-content/mu-plugins/fg-home-host-profile.php'
            path.write_text("<?php add_filter('option_home',function($value){$settings=json_decode(file_get_contents(__DIR__.'/site_config.json'),true);if(!in_array($settings['home_prefix'],array('www','none'),true)){status_header(503);exit;}return $settings['home_prefix']==='www'?preg_replace('~://~','://www.',WP_HOME,1):WP_HOME;},99);")
            path.chmod(0o600);self.addCleanup(lambda:path.unlink(missing_ok=True))
        def check(site):
            path=site.fg_repair_path;locations=[]
            for attempt in range(3):
                connection=http.client.HTTPConnection('127.0.0.1',site.http_port,timeout=10)
                try:
                    connection.request('GET',path,headers={'Host':site.hostname,'Connection':'close'})
                    response=connection.getresponse();status=response.status
                    location=response.getheader('Location');body=response.read()
                finally:connection.close()
                if status==200:return not locations and b'Original' in body
                if status not in (301,302,307,308) or type(location) is not str:return False
                target=urlsplit(location)
                if target.scheme not in ('http','https') or target.hostname not in (site.hostname,'www.'+site.hostname) or len(location)>2048:
                    raise AssertionError('Fixture redirect escaped admitted origin')
                locations.append(location);path=target.path+('?' +target.query if target.query else '')
            self.assertEqual(len(set(locations)),1,'Defect must reproduce an actual bounded redirect cycle')
            self.assertEqual(urlsplit(locations[0]).hostname,'www.'+site.hostname)
            site.fg_home_loop_reproduced=True
            return False
        self.common_plugin_repair(original,candidate,check,force_rollback=force_rollback,
            prepare_site=prepare,json_configuration=True)
        self.assertTrue(self.fixture.fg_home_loop_reproduced)
        self.assertTrue(type(self).code_preflight.fg_home_loop_reproduced)

    def test_catalogue_wp004_home_host_redirect_loop_repaired_without_changing_content(self):
        self.home_host_configuration_case()

    def test_catalogue_wp004_failed_postcheck_restores_original_configuration(self):
        self.home_host_configuration_case(force_rollback=True)

    def block_serialization_case(self,*,force_rollback=False):
        old="<?php function fg_serialize_block_fixture($attrs,$html){return '<!-- wp:paragraph '.stripslashes(wp_json_encode($attrs)).' -->'.$html.'<!-- /wp:paragraph -->';}"
        new="<?php function fg_serialize_block_fixture($attrs,$html){return serialize_block(array('blockName'=>'core/paragraph','attrs'=>$attrs,'innerBlocks'=>array(),'innerHTML'=>$html,'innerContent'=>array($html)));}"
        def check(site):
            value=site.wpcli('eval',"$attrs=array('metadata'=>array('name'=>'Synthetic quote \"A\" and Unicode Ștefan 東京'));$html='<p>Retained &amp; Unicode Ștefan 東京</p>';$source=fg_serialize_block_fixture($attrs,$html);$blocks=parse_blocks($source);echo count($blocks)===1&&$blocks[0]['blockName']==='core/paragraph'&&$blocks[0]['attrs']===$attrs&&$blocks[0]['innerHTML']===$html&&serialize_blocks($blocks)===$source&&render_block($blocks[0])==='<p class=\"wp-block-paragraph\">Retained &amp; Unicode Ștefan 東京</p>'?'verified':'failed';")
            # This tests the real core PHP parser/serializer/renderer. It does
            # not admit live block-post writes or claim editor-JavaScript support.
            unchanged=site.wpcli('post','get',str(site.fg_repair_post_id),'--field=post_content')
            self.assertEqual(unchanged,'<p>Original</p>')
            return value=='verified'
        self.common_plugin_repair(old,new,check,force_rollback=force_rollback,probe_before_forced_rollback=True)
    def test_catalogue_wp009_core_block_serialization_preserves_quoted_metadata(self):
        self.block_serialization_case()
    def test_catalogue_wp009_source_rollback_preserves_existing_post_content(self):
        self.block_serialization_case(force_rollback=True)

    def autoload_configuration_case(self, *, force_rollback=False):
        from hashlib import sha256
        prefix="<?php add_filter('pre_wp_mail','__return_false');add_action('rest_api_init',function(){register_rest_route('fg-lab/v1','/autoload',array('methods'=>'GET','permission_callback'=>function(){return current_user_can('manage_options');},'callback'=>function($r){$id=(int)$r->get_param('post');$name='fg_autoload_'.$id;if($id<1||get_option($name,false)===false){return new WP_Error('fg_missing_option','Missing fixture',array('status'=>404));}wp_set_option_autoload_values(array($name=>"
        suffix="));return array('updated'=>true);}));});"
        original=prefix+'true'+suffix;candidate=prefix+'false'+suffix
        def prepare(site):
            name='fg_autoload_'+str(site.fg_repair_post_id);payload='synthetic-option-payload-'*2048
            site.wpcli('option','add',name,payload,'--autoload=yes')
            site.fg_autoload_expected=sha256(payload.encode()).hexdigest()
            self.addCleanup(site.wpcli,'option','delete',name)
        def after_backup(site):
            payload='legitimate-new-value-after-backup-'*1024
            site.wpcli('option','update','fg_autoload_'+str(site.fg_repair_post_id),payload)
            site.fg_autoload_expected=sha256(payload.encode()).hexdigest()
        def state(site):
            name='fg_autoload_'+str(site.fg_repair_post_id)
            actual=site.wpcli('eval','echo hash("sha256",get_option('+php_quote(name)+'));')
            loaded=site.wpcli('eval','$all=wp_load_alloptions();echo array_key_exists('+php_quote(name)+',$all)?"loaded":"excluded";')
            return actual==site.fg_autoload_expected,loaded
        def check(site):
            _,result=self.lab_owner_request(site,'/wp-json/fg-lab/v1/autoload?post='+str(site.fg_repair_post_id))
            return result=={'updated':True} and state(site)==(True,'excluded')
        def rollback(site):
            self.lab_owner_request(site,'/wp-json/fg-lab/v1/autoload?post='+str(site.fg_repair_post_id))
            return state(site)==(True,'loaded')
        self.common_plugin_repair(original,candidate,check,force_rollback=force_rollback,
            prepare_site=prepare,after_backup=after_backup,rollback_check=rollback,probe_before_forced_rollback=True)

    def test_catalogue_wp005_autoload_growth_repair_preserves_option_payload(self):
        self.autoload_configuration_case()

    def test_catalogue_wp005_rollback_preserves_option_value_changed_after_backup(self):
        self.autoload_configuration_case(force_rollback=True)

    def scheduled_publication_case(self, *, force_rollback=False):
        prefix="<?php add_filter('pre_wp_mail','__return_false');"
        original=prefix+"add_action('init',function(){remove_action('publish_future_post','check_and_publish_future_post',10);},99);"
        candidate=prefix+"add_action('init',function(){$id=(int)get_option('fg_fixture_cron_target',0);if($id>0&&get_post_status($id)==='future'&&get_post_time('U',true,$id)<=time()&&!wp_next_scheduled('publish_future_post',array($id))){wp_schedule_single_event(time()-1,'publish_future_post',array($id));}},99);"
        def prepare(site):
            due=int(site.wpcli('post','create','--post_type=post','--post_status=future','--post_date=2099-12-01 10:00:00',
                '--post_title=Synthetic scheduled publication','--post_content=<p>Synthetic scheduled content</p>','--porcelain'))
            later=int(site.wpcli('post','create','--post_type=post','--post_status=future','--post_date=2099-12-02 10:00:00',
                '--post_title=Synthetic future control','--post_content=<p>Keep scheduled</p>','--porcelain'))
            site.fg_due_post=due;site.fg_later_post=later
            site.wpcli('option','update','fg_fixture_cron_target',str(due))
            site.wpcli('eval',"global $wpdb;$wpdb->update($wpdb->posts,array('post_date'=>'2001-01-01 10:00:00','post_date_gmt'=>'2001-01-01 10:00:00'),array('ID'=>"+str(due)+"));clean_post_cache("+str(due)+");wp_clear_scheduled_hook('publish_future_post',array("+str(due)+"));wp_schedule_single_event(time()-5,'publish_future_post',array("+str(due)+"));")
            self.addCleanup(site.wpcli,'post','delete',str(due),str(later),'--force')
            self.addCleanup(site.wpcli,'option','delete','fg_fixture_cron_target')
        def check(site):
            # Execute only this due hook using core dispatch semantics. The lab
            # has DISABLE_WP_CRON; no HTTP cron spawn or operating-system cron.
            value=site.wpcli('eval',"$id="+str(site.fg_due_post)+";$args=array($id);$at=wp_next_scheduled('publish_future_post',$args);if($at!==false&&$at<=time()){wp_unschedule_event($at,'publish_future_post',$args);do_action_ref_array('publish_future_post',$args);}echo get_post_status($id);")
            if value!='publish':return False
            status,body=self.lab_http(site,'/wp-json/wp/v2/posts/'+str(site.fg_due_post))
            if status!=200 or b'Synthetic scheduled content' not in body:return False
            if site.wpcli('post','get',str(site.fg_later_post),'--field=post_status')!='future':return False
            return site.wpcli('eval',"echo wp_next_scheduled('publish_future_post',array("+str(site.fg_later_post)+"))>time()?'scheduled':'missing';")=='scheduled'
        self.common_plugin_repair(original,candidate,check,force_rollback=force_rollback,
            prepare_site=prepare,rollback_check=check,probe_before_forced_rollback=True)

    def test_catalogue_wp006_due_publication_repaired_without_publishing_future_control(self):
        self.scheduled_publication_case()

    def test_catalogue_wp006_source_rollback_preserves_legitimate_published_content(self):
        self.scheduled_publication_case(force_rollback=True)

    def missing_plugin_table_case(self, *, force_rollback=False):
        prefix="<?php add_filter('pre_wp_mail','__return_false');add_action('rest_api_init',function(){register_rest_route('fg-lab/v1','/events',array('methods'=>'GET','permission_callback'=>function(){return current_user_can('manage_options');},'callback'=>function($r){global $wpdb;$id=(int)$r->get_param('post');if($id<1||!get_post($id)){return new WP_Error('fg_missing_post','Missing fixture',array('status'=>404));}$table=$wpdb->prefix.'fg_events_'.$id;"
        detect="$wpdb->get_var($wpdb->prepare('SHOW TABLES LIKE %s',$wpdb->esc_like($table)))!==$table"
        old="if("+detect+"){return new WP_Error('fg_missing_migration','Missing plugin table',array('status'=>500));}"
        new="if("+detect+"){$wpdb->query(\"CREATE TABLE IF NOT EXISTS {$table} (id BIGINT PRIMARY KEY,kind VARCHAR(32) NOT NULL,payload TEXT NOT NULL)\");}"
        suffix="$rows=$wpdb->get_results(\"SELECT id,kind,payload FROM {$table} ORDER BY id\",ARRAY_A);if(!is_array($rows)||$wpdb->last_error){return new WP_Error('fg_table_error','Unverified plugin table',array('status'=>500));}return array('events'=>$rows);}));});"
        def prepare(site):
            table='wp_fg_events_'+str(site.fg_repair_post_id)
            self.addCleanup(site.wpcli,'eval','global $wpdb;$wpdb->query("DROP TABLE IF EXISTS '+table+'");')
            site.fg_events_inserted=False
        def check(site):
            path='/wp-json/fg-lab/v1/events?post='+str(site.fg_repair_post_id)
            try:_,result=self.lab_owner_request(site,path)
            except WordPressRESTError:return False
            if not site.fg_events_inserted:
                if result!={'events':[]}:return False
                table='wp_fg_events_'+str(site.fg_repair_post_id)
                site.wpcli('eval','global $wpdb;$wpdb->query("INSERT INTO '+table+' VALUES(1,\'order\',\'synthetic existing\'),(2,\'payment\',\'legitimate after source backup\')");')
                site.fg_events_inserted=True
                _,result=self.lab_owner_request(site,path)
            return result=={'events':[{'id':'1','kind':'order','payload':'synthetic existing'},
                                     {'id':'2','kind':'payment','payload':'legitimate after source backup'}]}
        # Source-only rollback must retain the now-populated table. Dropping it
        # would erase newer legitimate events and is deliberately never attempted.
        self.common_plugin_repair(prefix+old+suffix,prefix+new+suffix,check,force_rollback=force_rollback,
            prepare_site=prepare,rollback_check=check,probe_before_forced_rollback=True)

    def test_catalogue_wp011_missing_plugin_table_repaired_preserving_new_events(self):
        self.missing_plugin_table_case()

    def test_catalogue_wp011_source_rollback_never_drops_table_with_new_transactions(self):
        self.missing_plugin_table_case(force_rollback=True)

    def smtp_configuration_case(self, *, force_rollback=False):
        # A local SMTP protocol receiver, never an external mail provider. The
        # refused port stays bound so the defective configuration cannot reach
        # another local service. All recipients and payloads are synthetic.
        class Receiver(socketserver.StreamRequestHandler):
            def handle(handler):
                handler.connection.settimeout(5)
                handler.wfile.write(b'220 fg-synthetic.local ESMTP\r\n')
                while True:
                    line=handler.rfile.readline(2048)
                    if not line:return
                    command=line.split(b' ',1)[0].strip().upper()
                    if command in (b'EHLO',b'HELO'):
                        handler.wfile.write(b'250-fg-synthetic.local\r\n250 SIZE 65536\r\n')
                    elif command==b'RCPT':
                        handler.wfile.write(b'250 OK\r\n' if b'<fixture@example.invalid>' in line.lower() else b'550 Synthetic recipient only\r\n')
                    elif command in (b'MAIL',b'RSET',b'NOOP'):
                        handler.wfile.write(b'250 OK\r\n')
                    elif command==b'DATA':
                        handler.wfile.write(b'354 End with dot\r\n')
                        message=bytearray()
                        while True:
                            part=handler.rfile.readline(2048)
                            if not part or len(message)+len(part)>65536:return
                            if part==b'.\r\n':break
                            message.extend(part)
                        handler.server.messages.append(bytes(message))
                        handler.wfile.write(b'250 Stored synthetic message\r\n')
                    elif command==b'QUIT':
                        handler.wfile.write(b'221 Bye\r\n');return
                    else:handler.wfile.write(b'502 Unsupported\r\n')

        receiver=socketserver.ThreadingTCPServer(('127.0.0.1',0),Receiver)
        receiver.messages=[]
        self.addCleanup(receiver.server_close)
        threading.Thread(target=receiver.serve_forever,daemon=True).start()
        self.addCleanup(receiver.shutdown)
        refused=socket.socket();refused.bind(('127.0.0.1',0));self.addCleanup(refused.close)
        prefix="<?php add_action('phpmailer_init',function($m){$m->isSMTP();$m->Host='127.0.0.1';$m->SMTPAuth=false;$m->SMTPAutoTLS=false;$m->SMTPSecure='';$m->Timeout=2;$m->Port="
        suffix=";});add_action('rest_api_init',function(){register_rest_route('fg-lab/v1','/mail',array('methods'=>'GET','permission_callback'=>'__return_true','callback'=>function(){return array('delivered'=>wp_mail('fixture@example.invalid','FG synthetic SMTP acceptance','Synthetic contact only.'));}));});"
        original=prefix+str(refused.getsockname()[1])+suffix
        candidate=prefix+str(receiver.server_address[1])+suffix

        def check(site):
            count=len(receiver.messages)
            status,body=self.lab_http(site,'/wp-json/fg-lab/v1/mail')
            if status!=200 or json.loads(body)!={'delivered':True}:return False
            if len(receiver.messages)!=count+1:return False
            message=receiver.messages[-1]
            return (b'To: fixture@example.invalid' in message
                and b'Subject: FG synthetic SMTP acceptance' in message
                and b'Synthetic contact only.' in message)

        self.common_plugin_repair(original,candidate,check,force_rollback=force_rollback)

    def test_catalogue_wp015_smtp_configuration_repaired_with_local_delivery_receipt(self):
        self.smtp_configuration_case()

    def test_catalogue_wp015_failed_postcheck_restores_original_smtp_configuration(self):
        self.smtp_configuration_case(force_rollback=True)

    def cached_form_nonce_case(self, *, force_rollback=False, bypass_validation=False):
        # A cached fragment contains an editor's nonce. It cannot authorize a
        # guest's contact request. Repair only the disposable plugin source;
        # never alter the cached evidence, user sessions or saved submissions.
        prefix = """<?php add_filter('pre_wp_mail','__return_false');
add_action('rest_api_init',function(){
register_rest_route('fg-lab/v1','/contact-form',array('methods'=>'GET',
'permission_callback'=>'__return_true','callback'=>function($r){
$id=(int)$r->get_param('post');$action='fg_contact_'.$id;
$nonce=get_option('fg_cached_contact_'.$id,'');
"""
        suffix = """return array('nonce'=>$nonce);}));
register_rest_route('fg-lab/v1','/contact-submit',array('methods'=>'POST',
'permission_callback'=>'__return_true','callback'=>function($r){
$id=(int)$r->get_param('post');
if(!wp_verify_nonce((string)$r->get_param('nonce'),'fg_contact_'.$id)){
return new WP_Error('fg_nonce','Invalid contact nonce',array('status'=>403));}
$message=trim((string)$r->get_param('message'));
if($message===''){return new WP_Error('fg_message','Message required',array('status'=>422));}
return array('accepted'=>true,'message'=>$message,'post'=>$id);}));});
"""
        original = prefix + suffix
        candidate = prefix + "if(!wp_verify_nonce($nonce,$action)){$nonce=wp_create_nonce($action);}" + suffix
        if bypass_validation:
            candidate = candidate.replace("if(!wp_verify_nonce((string)$r->get_param('nonce'),'fg_contact_'.$id))", "if(false)")

        def prepare(site):
            identifier = site.fg_repair_post_id
            nonce = site.wpcli('eval', 'wp_set_current_user('+str(site.editor_id)+');echo wp_create_nonce('+php_quote('fg_contact_'+str(identifier))+');')
            site.wpcli('option','update','fg_cached_contact_'+str(identifier),nonce)
            # Existing synthetic commercial records are unrelated resources.
            site.wpcli('option','update','fg_contact_protected_'+str(identifier),'synthetic-order-reservation-payment')

        def check(site):
            identifier = site.fg_repair_post_id
            def reject(stage):
                site.fg_check_failure=stage
                return False
            cached = site.wpcli('option','get','fg_cached_contact_'+str(identifier))
            status, body = self.lab_http(site,'/wp-json/fg-lab/v1/contact-form?post='+str(identifier))
            if status != 200: return reject('form-http-status')
            nonce = json.loads(body).get('nonce')
            if not isinstance(nonce,str) or not nonce: return reject('form-nonce-type')

            def submit(value, message='Synthetic contact'):
                connection=http.client.HTTPConnection('127.0.0.1',site.http_port,timeout=10)
                try:
                    payload={'post':identifier,'message':message}
                    if value is not None: payload['nonce']=value
                    connection.request('POST','/wp-json/fg-lab/v1/contact-submit',
                        body=json.dumps(payload),headers={'Host':site.hostname,
                        'Content-Type':'application/json','Connection':'close'})
                    response=connection.getresponse()
                    return response.status,json.loads(response.read())
                finally: connection.close()

            # A patch which merely disables CSRF validation must fail preflight.
            for invalid in (None,'forged-synthetic-nonce',cached):
                status, result=submit(invalid)
                if status != 403 or result.get('code') != 'fg_nonce': return reject('invalid-nonce-admitted')
            status, result=submit(nonce)
            if status != 200 or result != {'accepted':True,'message':'Synthetic contact','post':identifier}: return reject('valid-contact-rejected-'+str(status))
            status, result=submit(nonce,'   ')
            if status != 422 or result.get('code') != 'fg_message': return reject('empty-message-admitted')
            return (site.wpcli('option','get','fg_cached_contact_'+str(identifier))==cached
                and site.wpcli('option','get','fg_contact_protected_'+str(identifier))=='synthetic-order-reservation-payment')

        self.common_plugin_repair(original,candidate,check,
            force_rollback=force_rollback,prepare_site=prepare)

    def test_catalogue_wp007_cached_form_nonce_repaired_without_disabling_validation(self):
        self.cached_form_nonce_case()

    def test_catalogue_wp007_failed_postcheck_restores_source_without_changing_cached_evidence(self):
        self.cached_form_nonce_case(force_rollback=True)

    def test_catalogue_wp007_nonce_bypass_candidate_rejected_before_target_write(self):
        with self.assertRaisesRegex(AssertionError,'Separate real WordPress preflight must pass'):
            self.cached_form_nonce_case(bypass_validation=True)

    def repeated_query_case(self, *, force_rollback=False, misleading_metric=False):
        prefix="<?php add_filter('pre_wp_mail','__return_false'); "
        before="add_action('rest_api_init',function(){register_rest_route('fg-lab/v1','/summary',array('methods'=>'GET','permission_callback'=>'__return_true','callback'=>function($request){global $wpdb;$n=max(1,min(5,(int)$request->get_param('repeats')));$start=$wpdb->num_queries;$counts=array();"
        after="return array('counts'=>$counts,'queries'=>$wpdb->num_queries-$start);}));});"
        query="$wpdb->get_var(\"SELECT COUNT(*) FROM {$wpdb->posts} WHERE post_status='publish' AND post_type='post'\")"
        original=prefix+before+"for($i=0;$i<$n;$i++){$counts[]=(int)"+query+";}"+after
        candidate=prefix+before+"$count=(int)"+query+";for($i=0;$i<$n;$i++){$counts[]=$count;}"+after
        if misleading_metric:
            candidate=original.replace("'queries'=>$wpdb->num_queries-$start", "'queries'=>1")
        def check(site):
            expected=int(site.wpcli('eval',"global $wpdb;echo (int)$wpdb->get_var(\"SELECT COUNT(*) FROM {$wpdb->posts} WHERE post_status='publish' AND post_type='post'\");"))
            for repeat in (1,3,5):
                proof=site.wp/'wp-content/fg-lab-query-count.json'
                proof.unlink(missing_ok=True)
                status,body=self.lab_http(site,'/wp-json/fg-lab/v1/summary?repeats='+str(repeat))
                if status!=200:return False
                result=json.loads(body)
                if result.get('counts')!=[expected]*repeat or result.get('queries')!=1:return False
                if not proof.exists() or json.loads(proof.read_text()).get('queries')!=1:return False
            status,body=self.lab_http(site,site.fg_repair_path)
            return status==200 and b'Original' in body
        self.common_plugin_repair(original,candidate,check,force_rollback=force_rollback)

    def test_catalogue_wp016_repeated_mysql_reads_repaired_with_same_response(self):
        self.repeated_query_case()

    def test_catalogue_wp016_failed_postcheck_restores_original_query_behavior(self):
        self.repeated_query_case(force_rollback=True)

    def test_query_metric_spoof_without_actual_repair_is_rejected_before_application(self):
        with patch('common_autofix.CommonAutoFix.propose',side_effect=AssertionError('No application plan allowed')) as propose:
            with self.assertRaisesRegex(AssertionError,'Separate real WordPress preflight must pass'):
                self.repeated_query_case(misleading_metric=True)
        propose.assert_not_called()

    def unsupported_image_metadata_case(self, *, force_rollback=False):
        import base64
        image=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/lWQAAAAASUVORK5CYII=')
        def prepare(site):
            sample=site.wp/'wp-content/fg-lab-image.png'
            sample.write_bytes(image);self.addCleanup(sample.unlink,missing_ok=True)
        prefix="<?php declare(strict_types=1); add_filter('pre_wp_mail','__return_false'); require_once ABSPATH.'wp-admin/includes/image.php'; "
        before="add_action('rest_api_init',function(){register_rest_route('fg-lab/v1','/image',array('methods'=>'GET','permission_callback'=>'__return_true','callback'=>function($request){$paths=array('valid'=>WP_CONTENT_DIR.'/fg-lab-image.png','unsupported'=>ABSPATH.'readme.html','missing'=>WP_CONTENT_DIR.'/fg-lab-absent-image.png');$kind=$request->get_param('kind');if(!is_string($kind)||!isset($paths[$kind])){return new WP_Error('bad_kind','Invalid fixture kind',array('status'=>400));}$file=$paths[$kind];"
        after="return array('supported'=>true,'title'=>strtoupper($metadata['title']));}));});"
        original=prefix+before+"$metadata=wp_read_image_metadata($file);"+after
        guard="if(!is_file($file)||!wp_getimagesize($file)){return new WP_Error('unsupported_media','Unsupported image input',array('status'=>415));}$metadata=wp_read_image_metadata($file);if(!is_array($metadata)||!isset($metadata['title'])||!is_string($metadata['title'])){return new WP_Error('unsupported_metadata','Unsupported metadata',array('status'=>415));}"
        candidate=prefix+before+guard+after
        def check(site):
            for kind in ('unsupported','missing'):
                status,body=self.lab_http(site,'/wp-json/fg-lab/v1/image?kind='+kind)
                if status!=415 or json.loads(body).get('code')!='unsupported_media':return False
            status,body=self.lab_http(site,'/wp-json/fg-lab/v1/image?kind=valid')
            if status!=200 or json.loads(body)!={'supported':True,'title':''}:return False
            status,body=self.lab_http(site,'/wp-json/fg-lab/v1/image?kind=unknown')
            if status!=400:return False
            if (site.wp/'wp-content/fg-lab-image.png').read_bytes()!=image:return False
            status,body=self.lab_http(site,site.fg_repair_path)
            return status==200 and b'Original' in body
        self.common_plugin_repair(original,candidate,check,force_rollback=force_rollback,prepare_site=prepare)

    def test_catalogue_wp013_unsupported_image_metadata_repaired_preserving_valid_image(self):
        self.unsupported_image_metadata_case()

    def test_catalogue_wp013_failed_postcheck_restores_original_source(self):
        self.unsupported_image_metadata_case(force_rollback=True)

    def test_real_approved_engine_write_backup_and_verification(self):
        plan,token=self.approved();result=self.engine.apply(plan,token,**self.session)
        self.assertEqual(result['status'],'applied')
        self.assertEqual(self.snapshot().content,'<p>Updated</p>')
        self.assertEqual(self.engine.backups.get_backup(result['backup_id'])['content'],'<p>Original</p>')
        self.assertEqual(self.engine.apply(plan,token,**self.session),result)

    def test_real_edit_during_public_verification_preserves_later_revision(self):
        plan,token=self.approved()
        def verify(plan_id,original,written,phase):
            self.fixture.wpcli('post','update',str(self.post_id),'--post_content=<p>Later editor</p>')
            return True
        self.engine.post_write_verifier=verify
        result=self.engine.apply(plan,token,**self.session)
        self.assertEqual(result['status'],'rollback_conflict')
        self.assertTrue(result['requires_intervention'])
        self.assertEqual(self.snapshot().content,'<p>Later editor</p>')
        self.assertEqual(self.engine.backups.get_backup(result['backup_id'])['content'],'<p>Original</p>')
        self.assertEqual(self.engine.apply(plan,token,**self.session),result)

    def test_real_revisions_and_core_save_hooks(self):
        before = int(self.fixture.wpcli('eval', f'echo count(wp_get_post_revisions({self.post_id}));'))
        self.fixture.wpcli('option', 'delete', 'fg_fixture_events')
        plan, token = self.approved()
        result = self.engine.apply(plan, token, **self.session)
        self.assertEqual(result['status'], 'applied')
        after = int(self.fixture.wpcli('eval', f'echo count(wp_get_post_revisions({self.post_id}));'))
        self.assertGreater(after, before, 'AutoFix must create a native WordPress content revision')
        events = json.loads(self.fixture.wpcli('option', 'get', 'fg_fixture_events', '--format=json'))
        for name in ('post_updated', 'save_post', 'wp_after_insert_post'):
            self.assertIn(name, [event['hook'] for event in events if event['id'] == self.post_id])

    def test_real_plugin_side_effect_is_not_reported_as_verified(self):
        plan, token = self.approved()
        self.fixture.wpcli('option', 'update', 'fg_fixture_mutate_post', str(self.post_id))
        result = self.engine.apply(plan, token, **self.session)
        self.assertEqual(result['status'], 'outcome_unknown')
        title = self.fixture.wpcli('post', 'get', str(self.post_id), '--field=post_title')
        self.assertEqual(title, 'Fixture plugin changed title')

    def test_real_metadata_hook_change_holds_resource_across_new_workspace(self):
        self.fixture.wpcli('post','meta','update',str(self.post_id),'fg_fixture_side_effect','original')
        plan,token=self.approved()
        self.fixture.wpcli('option','update','fg_fixture_mutate_meta_post',str(self.post_id))
        with patch('operations_events.record') as alert:
            result=self.engine.apply(plan,token,**self.session)
            alert.assert_called_once_with('autofix','failed',plan)
        self.assertEqual(result['status'],'outcome_unknown')
        self.assertTrue(result['requires_intervention'])
        self.assertEqual(self.snapshot().content,'<p>Updated</p>')
        self.assertEqual(self.fixture.wpcli('post','meta','get',str(self.post_id),'fg_fixture_side_effect'),'unapproved-hook-change')
        count=self.fixture.request_count
        self.assertEqual(self.engine.apply(plan,token,**self.session),result)
        self.assertEqual(self.fixture.request_count,count)
        other=AutoFixEngine(Path(self.temp.name)/'metadata-second-workspace.sqlite',self.engine.backups,self.gateway)
        second=other.propose(site_url=self.fixture.site_url,resource_type='post',resource_id=self.post_id,
            proposed_content='<p>Another repair</p>',**self.session)['plan_id']
        approval=other.approve(second,confirmed=True,**self.session)
        self.assertEqual(other.apply(second,approval,**self.session)['status'],'outcome_unknown')
        self.assertEqual(self.snapshot().content,'<p>Updated</p>')

    def test_real_bounded_recursive_hook_cannot_certify_metadata_side_effects(self):
        self.fixture.wpcli('post','meta','update',str(self.post_id),'fg_fixture_recursions','0')
        plan,token=self.approved()
        self.fixture.wpcli('option','update','fg_fixture_recurse_post',str(self.post_id))
        self.addCleanup(self.fixture.wpcli,'option','delete','fg_fixture_recurse_post')
        result=self.engine.apply(plan,token,**self.session)
        self.assertEqual(result['status'],'outcome_unknown')
        self.assertEqual(self.fixture.wpcli('post','meta','get',str(self.post_id),'fg_fixture_recursions'),'3')
        self.assertEqual(self.snapshot().content,'<p>Updated</p>')

    def test_real_race_at_the_sql_condition(self):
        plan, token = self.approved()
        self.fixture.wpcli('option', 'update', 'fg_fixture_sql_race', str(self.post_id))
        result = self.engine.apply(plan, token, **self.session)
        self.assertEqual(result['status'], 'conflict')
        self.assertEqual(self.snapshot().content, '<p>Original</p>')
        self.assertEqual(self.fixture.wpcli('post', 'get', str(self.post_id), '--field=post_title'), 'Concurrent at SQL')

    def test_real_write_lost_or_incomplete_response_never_replays(self):
        for fault in ('write_drop', 'write_truncate'):
            with self.subTest(fault=fault):
                self.post_id = self.fixture.post()
                plan, token = self.approved()
                self.fixture.inject_fault = [fault]
                result = self.engine.apply(plan, token, **self.session)
                self.assertEqual(result['status'], 'outcome_unknown')
                self.assertIsNone(result['changes_applied'])
                self.assertEqual(self.snapshot().content, '<p>Updated</p>')
                count = self.fixture.request_count
                self.assertEqual(self.engine.apply(plan, token, **self.session), result)
                self.assertEqual(self.fixture.request_count, count)

    def test_real_verification_disconnect_triggers_verified_rollback(self):
        plan, token = self.approved()
        self.fixture.inject_fault = ['verification_drop']
        result = self.engine.apply(plan, token, **self.session)
        self.assertEqual(result['status'], 'rolled_back')
        self.assertEqual(self.snapshot().content, '<p>Original</p>')

    def test_real_restore_lost_reply_is_explicitly_unverified(self):
        plan, token = self.approved()
        self.fixture.inject_fault = ['verification_drop', 'rollback_drop']
        result = self.engine.apply(plan, token, **self.session)
        self.assertEqual(result['status'], 'rollback_unverified')
        self.assertTrue(result['requires_intervention'])
        # A separate read can recover evidence, but the lost receipt was not success.
        self.assertEqual(self.snapshot().content, '<p>Original</p>')

    def test_real_rollback_does_not_overwrite_later_wordpress_edit(self):
        plan, token = self.approved()
        self.fixture.inject_fault = ['verification_drop']
        compare = self.gateway.compare_and_swap
        def late_edit(*args, **kwargs):
            if kwargs['operation_id'].endswith(':rollback'):
                self.fixture.wpcli('post', 'update', str(self.post_id), '--post_content=<p>Later native edit</p>')
            return compare(*args, **kwargs)
        with patch.object(self.gateway, 'compare_and_swap', side_effect=late_edit):
            result = self.engine.apply(plan, token, **self.session)
        self.assertEqual(result['status'], 'rollback_conflict')
        self.assertEqual(self.snapshot().content, '<p>Later native edit</p>')

    def test_real_permission_revocation_before_application(self):
        plan, token = self.approved()
        self.fixture.wpcli('user', 'set-role', str(self.fixture.editor_id), 'subscriber')
        try:
            with self.assertRaises(PermissionError):
                self.engine.apply(plan, token, **self.session)
        finally:
            self.fixture.wpcli('user', 'set-role', str(self.fixture.editor_id), 'editor')
        self.assertEqual(self.snapshot().content, '<p>Original</p>')

    def test_real_draft_page_and_wrong_resource_type(self):
        page_id = int(self.fixture.wpcli('post', 'create', '--post_type=page', '--post_status=draft',
            '--post_title=Fixture page', '--post_author=' + str(self.fixture.editor_id),
            '--post_content=<p>Original page</p>', '--porcelain'))
        with self.assertRaises(WordPressRESTError):
            self.gateway.read_authorized('https://fgwp.test', 'post', page_id, self.fixture.editor_id)
        plan = self.engine.propose(site_url='https://fgwp.test', resource_type='page', resource_id=page_id,
            proposed_content='<p>Updated page</p>', **self.session)['plan_id']
        token = self.engine.approve(plan, confirmed=True, **self.session)
        result = self.engine.apply(plan, token, **self.session)
        self.assertEqual(result['status'], 'applied')
        self.assertEqual(self.gateway.read_authorized('https://fgwp.test', 'page', page_id,
            self.fixture.editor_id).content, '<p>Updated page</p>')

    def test_real_disabled_and_production_gates(self):
        config = self.fixture.wp / 'wp-config.php'
        original = config.read_text()
        cases = (
            ('disabled', original.replace("define('FILIP_GUARD_TEST_REPAIRS',true)",
                                          "define('FILIP_GUARD_TEST_REPAIRS',false)"), False, 'staging'),
            ('production', original.replace("'staging'", "'production'"), True, 'production'),
        )
        for mode, text, enabled, environment in cases:
            with self.subTest(mode=mode):
                config.write_text(text)
                self.fixture.restart_php_server()
                try:
                    _, effective = self.gateway._request('/wp-json/fg-fixture/v1/runtime')
                    self.assertEqual(effective['enabled'], enabled, effective)
                    self.assertEqual(effective['environment'], environment, effective)
                    with self.assertRaises(PermissionError):
                        self.snapshot()
                finally:
                    config.write_text(original)
                    self.fixture.restart_php_server()
        self.assertEqual(self.snapshot().content, '<p>Original</p>')

    def test_real_untrusted_tls_certificate_rejected_before_http_credentials(self):
        count = self.fixture.request_count
        def untrusted(hostname, timeout=15):
            raw = socket.create_connection(('127.0.0.1', self.fixture.tls_port), timeout=timeout)
            try:
                return ssl.create_default_context().wrap_socket(raw, server_hostname=hostname)
            except BaseException:
                raw.close()
                raise
        with patch('wordpress_secure_https.create_verified_connection', side_effect=untrusted):
            with self.assertRaises(WordPressRESTError):
                self.snapshot()
        self.assertEqual(self.fixture.request_count, count)

    def test_real_read_only_compatibility_inventory_is_owner_only_and_not_authority(self):
        owner=self.fixture.gateway(owner=True)
        before=owner.read_authorized(self.fixture.site_url,'post',self.post_id,self.fixture.admin_id)
        with self.assertRaises(PermissionError):
            self.gateway.assess_compatibility(self.fixture.site_url,'post',self.post_id,self.fixture.editor_id)
        path=f'/wp-json/filip-guard/v1/resources/post/{self.post_id}/compatibility'
        _,data=owner._request(path)
        evidence=data['evidence']
        self.assertRegex(evidence['theme_sha256'],'^[0-9a-f]{64}$')
        self.assertIn('fg-fixture-observer.php',evidence['mu_plugins'])
        result=owner.assess_compatibility(self.fixture.site_url,'post',self.post_id,self.fixture.admin_id,
            reviewed_theme_sha256=evidence['theme_sha256'])
        self.assertIn('mu-or-dropin-profile-review',result['blockers'])
        self.assertFalse(result['production_write_authorized']);self.assertFalse(result['live_compatibility_proven'])
        self.assertEqual(before,owner.read_authorized(self.fixture.site_url,'post',self.post_id,self.fixture.admin_id))
        self.assertNotIn('password',json.dumps(evidence).lower())

    @contextmanager
    def production_fixture(self):
        # Production software branch on a disposable .test host only.
        from test_wordpress_production import artifacts
        from hashlib import sha256
        config=self.fixture.wp/'wp-config.php';saved=config.read_text()
        observer=self.fixture.wp/'wp-content/mu-plugins/fg-fixture-observer.php'
        observer_data=observer.read_bytes();old_theme=self.fixture.wpcli('option','get','stylesheet')
        theme=self.fixture.wp/'wp-content/themes/fg-production-fixture';theme.mkdir(exist_ok=True)
        (theme/'style.css').write_text('/* Theme Name: FG disposable classic fixture */')
        (theme/'index.php').write_text('<?php ?><!doctype html><html><head><title>Fixture</title><meta name="description" content="Fixture"></head><body><?php while(have_posts()):the_post(); ?><article id="post-<?php the_ID(); ?>"><?php the_content(); ?></article><?php endwhile; ?></body></html>')
        try:
            observer.unlink();self.fixture.wpcli('theme','activate','fg-production-fixture')
            self.fixture.wpcli('post','update',str(self.post_id),'--post_content=<h1>Source</h1><p><a href="/fg-production-missing/">Broken</a></p>')
            destination=int(self.fixture.wpcli('post','create','--post_type=page','--post_status=publish',
                '--post_title=Production destination','--post_content=<h1>Destination</h1>','--porcelain'))
            source_url=self.fixture.wpcli('eval','echo get_permalink('+str(self.post_id)+');')
            destination_url=self.fixture.wpcli('eval','echo get_permalink('+str(destination)+');')
            owner=self.fixture.gateway(owner=True)
            _,inventory=owner._request(f'/wp-json/filip-guard/v1/resources/post/{self.post_id}/compatibility')
            evidence=inventory['evidence']
            known_core={'_edit_lock','_edit_last','_wp_old_slug','_wp_page_template','_thumbnail_id','_wp_old_date','_wp_desired_post_slug','_pingme','_encloseme','_trackbackme'}
            self.assertFalse(set(evidence['metadata_keys'])-known_core,'Unexpected fixture metadata keys: '+repr(evidence['metadata_keys']))
            root=Path(self.temp.name);path,receipt_path,doc,receipt,write,commit=artifacts(root,self.fixture.site_url)
            for key in ('wp_version','theme_sha256','companion_sha256'):doc[key]=receipt[key]=evidence[key]
            doc['resources']=[dict(kind='post',id=self.post_id)]
            receipt_path.chmod(0o600);receipt_path.write_text(json.dumps(receipt));receipt_path.chmod(0o400)
            doc['validation_sha256']=sha256(receipt_path.read_bytes()).hexdigest();write()
            text=saved.replace("'staging'","'production'")
            text=text.replace("require_once ABSPATH.'wp-settings.php';",
                "define('FILIP_GUARD_PRODUCTION_REPAIRS',true);\ndefine('FILIP_GUARD_PRODUCTION_POLICY_JSON',"+php_quote(path.read_text())+");\nrequire_once ABSPATH.'wp-settings.php';")
            config.write_text(text);self.fixture.restart_php_server()
            yield root,path,receipt_path,commit,source_url,destination_url,destination
        finally:
            config.write_text(saved);observer.write_bytes(observer_data)
            self.fixture.wpcli('theme','activate',old_theme);self.fixture.restart_php_server()

    def test_real_production_profile_refuses_arbitrary_content_and_unadmitted_resource(self):
        with self.production_fixture() as (_,path,receipt_path,commit,source,destination,page_id):
            from wordpress_production import ProductionWordPressGateway
            from wordpress_production_policy import read_production_policy
            provider=lambda:read_production_policy(path,receipt_path,commit)
            gateway=ProductionWordPressGateway(self.fixture.site_url,lambda:('fg-admin',self.fixture.admin_password),provider)
            original=gateway.read_authorized(self.fixture.site_url,'post',self.post_id,self.fixture.admin_id)
            # Ordinary trusted REST gateway intentionally reaches server defense.
            owner=self.fixture.gateway(owner=True)
            for content in ('<p>Unrelated replacement</p>','<h1>Source</h1><p><a href="https://other.test/new">Broken</a></p>'):
                with self.assertRaises(PermissionError):owner.compare_and_swap(original,content,self.fixture.admin_id,operation_id=secrets.token_hex(16))
            with self.assertRaises(PermissionError):owner.read_authorized(self.fixture.site_url,'page',page_id,self.fixture.admin_id)
            self.assertEqual(original,gateway.read_authorized(self.fixture.site_url,'post',self.post_id,self.fixture.admin_id))

    def test_real_production_candidate_full_flow_uses_public_verification_and_reviewed_restore(self):
        with self.production_fixture() as (root,path,receipt_path,commit,source,destination,_):
            from customer_auth import CustomerAuth
            from monitoring_service import MonitoringService
            from wordpress_production import ProductionCustomerSites,ProductionWordPressGateway,ProductionGuardApplication
            from wordpress_production_policy import read_production_policy
            from test_verified_external_backups import MemoryStore
            provider=lambda:read_production_policy(path,receipt_path,commit)
            auth=CustomerAuth(root/'production-accounts.sqlite');auth.register('owner','Disposable-owner-password')
            token=auth.login('owner','Disposable-owner-password');store=MemoryStore()
            sites=ProductionCustomerSites(auth,root/'production-sites',lambda _:b'p'*32,active_key_id='fixture',object_store=store,
                gateway_factory=lambda origin,credentials:ProductionWordPressGateway(origin,credentials,provider),policy_provider=provider)
            monitor=MonitoringService(sites,root/'production-monitor.sqlite')
            app=ProductionGuardApplication(sites,monitor,policy_provider=provider)
            site=app.connect(token,self.fixture.site_url,'fg-admin',self.fixture.admin_password)['site_id']
            scan=app.scan(token,site,start_url=source,page_limit=1)
            proposal=next(p for p in app.proposals(token,site,scan['scan_id']) if p['resource_id']==self.post_id)
            review=app.prepare_repair(token,site,scan['scan_id'],proposal['issue_key'],self.post_id,destination)
            applied=app.approve_and_apply(token,site,review['plan_id'],confirmed=True)
            self.assertEqual(applied['status'],'applied');self.assertTrue(store.objects)
            restore=app.prepare_restore(token,site,review['plan_id'])
            self.assertEqual(app.approve_and_apply(token,site,restore['plan_id'],confirmed=True)['status'],'applied')
            self.assertIn('/fg-production-missing/',sites.read_resource(token,site,'post',self.post_id).content)

    def test_real_site_ownership_requires_administrative_capability(self):
        with self.assertRaises(PermissionError):
            self.gateway.verify_site_owner()
        self.assertEqual(self.fixture.gateway(owner=True).verify_site_owner(), self.fixture.admin_id)

    def test_real_two_customers_two_wordpress_sites_and_verified_backup_gate(self):
        from customer_auth import CustomerAuth, AuthenticationError
        from customer_sites import CustomerSites
        from test_verified_external_backups import MemoryStore
        other = RealWordPress('fgwp-two.test', shared_database_port=self.fixture.db_port)
        self.addCleanup(other.close)
        def connector(hostname, timeout=15):
            target = self.fixture if hostname == self.fixture.hostname else other
            return target.connector(hostname, timeout)
        with patch('wordpress_secure_https.create_verified_connection', side_effect=connector):
            root = Path(self.temp.name)
            auth = CustomerAuth(root / 'customers.sqlite')
            auth.register('alice', 'Alice-real-fixture-password')
            auth.register('bob', 'Bob-real-fixture-password')
            alice = auth.login('alice', 'Alice-real-fixture-password')
            bob = auth.login('bob', 'Bob-real-fixture-password')
            master = secrets.token_bytes(32)
            simulated_store = MemoryStore()
            service = CustomerSites(auth, root / 'workspaces', lambda _: master,
                active_key_id='real-fixture-ephemeral', object_store=simulated_store,
                gateway_factory=WordPressRESTGateway)
            site_a = service.connect(alice, self.fixture.site_url, 'fg-admin', self.fixture.admin_password)['site_id']
            site_b = service.connect(bob, other.site_url, 'fg-admin', other.admin_password)['site_id']
            post_b = other.post()
            plans = []
            for token, site_id, post_id in ((alice, site_a, self.post_id), (bob, site_b, post_b)):
                plan = service.propose(token, site_id, 'post', post_id, '<p>Customer reviewed replacement</p>')['plan_id']
                approval = service.approve(token, site_id, plan, confirmed=True)
                plans.append((plan, approval))
            with self.assertRaises(PermissionError):
                service.review(bob, site_a, plans[0][0])
            with self.assertRaises(PermissionError):
                service.apply(bob, site_b, plans[1][0], plans[0][1])
            simulated_store.fail = 'corrupt'
            from wordpress_encrypted_backup import EncryptedBackupError
            with self.assertRaises(EncryptedBackupError):
                service.apply(alice, site_a, *plans[0])
            self.assertEqual(self.snapshot().content, '<p>Original</p>')
            simulated_store.fail = None
            held=service.apply(alice,site_a,*plans[0])
            self.assertEqual(held['status'],'preparing_backup')
            self.assertTrue(held['requires_intervention']);self.assertFalse(held['changes_applied'])
            self.assertEqual(self.snapshot().content,'<p>Original</p>')
            # The unresolved backup is scoped to Alice's resource, not Bob's.
            applied=service.apply(bob,site_b,*plans[1])
            self.assertEqual(applied['status'],'applied')
            self.assertEqual(service.get_backup(bob,site_b,applied['backup_id'])['content'],'<p>Original</p>')
            with self.assertRaises(PermissionError):
                service.get_backup(alice,site_a,applied['backup_id'])
            auth.logout(alice)
            with self.assertRaises(AuthenticationError):
                service.apply(alice, site_a, *plans[0])

    def test_real_monitoring_reads_public_html_without_credentials_or_repairs(self):
        from customer_auth import CustomerAuth
        from customer_sites import CustomerSites
        from monitoring_service import MonitoringService
        root=Path(self.temp.name)
        auth=CustomerAuth(root/'monitor-accounts.sqlite')
        auth.register('monitor-customer','Real-monitor-fixture-password')
        token=auth.login('monitor-customer','Real-monitor-fixture-password')
        directory=CustomerSites(auth,root/'monitor-sites',lambda _:secrets.token_bytes(32),
                                gateway_factory=WordPressRESTGateway)
        site=directory.connect(token,self.fixture.site_url,'fg-admin',self.fixture.admin_password)['site_id']
        monitor=MonitoringService(directory,root/'monitoring.sqlite')
        monitor.configure(token,site,enabled=True,interval_seconds=900,page_limit=1,max_requests=1)
        with patch.object(directory,'_credentials',side_effect=AssertionError('Monitoring cannot read secrets')), \
             patch.object(directory,'apply',side_effect=AssertionError('Monitoring cannot repair')):
            result=monitor.run_once()
        self.assertEqual(result['status'],'complete')
        self.assertFalse(result['repairs_authorized'])
        history=monitor.history(token,site)
        self.assertEqual(history[0]['report']['rows'][0]['http_status'],200)
        self.assertEqual(history[0]['requests'],1)
        self.assertEqual(monitor.run_once()['status'],'idle')
        monitor.configure(token,site,enabled=False)
        self.assertEqual(monitor.run_once()['status'],'idle')

    def test_real_public_guard_modules_use_wordpress_html_json_and_verified_tls_without_repairs(self):
        from customer_auth import CustomerAuth
        from customer_sites import CustomerSites
        from monitoring_service import MonitoringService
        root=Path(self.temp.name);auth=CustomerAuth(root/'guard-accounts.sqlite')
        auth.register('guard-owner','Real-guard-owner-password');token=auth.login('guard-owner','Real-guard-owner-password')
        master=secrets.token_bytes(32)
        directory=CustomerSites(auth,root/'guard-sites',lambda _:master,gateway_factory=WordPressRESTGateway)
        site=directory.connect(token,self.fixture.site_url,'fg-admin',self.fixture.admin_password)['site_id']
        monitor=MonitoringService(directory,root/'guard-monitor.sqlite')
        monitor.configure_modules(token,site,{'website':False,'commerce':{'paths':['/']},
            'api':{'paths':['/wp-json/'],'required_keys':['name'],'json_equals':{'name':'FILIP GUARD isolated fixture'}},
            'infrastructure':{'warn_days':1}})
        monitor.configure(token,site,enabled=True,page_limit=1,max_requests=6)
        before=self.snapshot()
        with patch.object(directory,'_credentials',side_effect=AssertionError('Guards cannot read WordPress credentials')), \
             patch('guard_network.create_verified_connection',side_effect=self.fixture.connector), \
             patch('guard_network.resolve_public_ips',side_effect=OSError('Fixture has no public DNS')):
            result=monitor.run_once()
        self.assertFalse(result['repairs_authorized']);self.assertEqual(self.snapshot(),before)
        checks=monitor.history(token,site)[0]['report']['module_checks']
        self.assertTrue(any(c['module']=='commerce' and c['status']=='pass' for c in checks),json.dumps(checks))
        self.assertTrue(any(c['module']=='api' and c['code']=='json-contract' and c['status']=='pass' for c in checks))
        self.assertTrue(any(c['code']=='tls-expiry' and c['status'] in ('pass','fail') and c['evidence'] for c in checks))
        self.assertTrue(any(c['code']=='dns' and c['status']=='unknown' for c in checks))
        self.assertTrue(all(c['autofix'] is False for c in checks))

    def test_real_domain_file_proof_grants_only_read_only_resource_without_wordpress_login(self):
        from customer_auth import CustomerAuth
        from customer_sites import CustomerSites
        from guard_assets import GuardAssetDirectory
        root=Path(self.temp.name);auth=CustomerAuth(root/'proof-accounts.sqlite')
        auth.register('domain-owner','Real-domain-owner-password');token=auth.login('domain-owner','Real-domain-owner-password')
        wordpress=CustomerSites(auth,root/'proof-sites',None)
        directory=GuardAssetDirectory(wordpress)
        proof=directory.begin_proof(token,self.fixture.site_url,'api')
        observed=[];read=directory.reader
        def observed_read(origin):
            status,kind,body=read(origin)
            observed.append({'http_status':status,'content_type':kind,'body_matches':body.strip()==proof['token'].encode()})
            return status,kind,body
        directory.reader=observed_read
        target=self.fixture.wp/'.well-known/filip-guard-verification.txt';target.parent.mkdir(exist_ok=True)
        target.write_text(proof['token'])
        try:
            with patch.object(wordpress,'_credentials',side_effect=AssertionError('No WordPress credentials required')):
                try:asset=directory.confirm_proof(token,self.fixture.site_url,proof['token'])
                except PermissionError:self.fail('Fixture proof verification failed; safe diagnostics: '+json.dumps(observed))
            self.assertEqual(directory.list_sites(token)[0]['site_id'],asset['site_id'])
            self.assertEqual(asset['guard_kind'],'api')
            with self.assertRaises(PermissionError):directory.confirm_proof(token,self.fixture.site_url,proof['token'])
        finally:target.unlink()

    def test_real_conditional_restore_and_idempotency(self):
        original=self.snapshot()
        updated=self.gateway.compare_and_swap(original,'<p>Updated</p>',self.fixture.editor_id,operation_id=secrets.token_hex(16))
        operation=secrets.token_hex(16)
        restored=self.gateway.compare_and_swap(updated,original.content,self.fixture.editor_id,operation_id=operation)
        self.assertEqual(restored.content,original.content)
        self.assertEqual(self.gateway.compare_and_swap(updated,original.content,self.fixture.editor_id,operation_id=operation),restored)

    def test_real_concurrent_edit_is_preserved(self):
        original=self.snapshot()
        self.fixture.wpcli('post','update',str(self.post_id),'--post_title=Concurrent title')
        with self.assertRaises(RevisionMismatchError):
            self.gateway.compare_and_swap(original,'<p>Updated</p>',self.fixture.editor_id,operation_id=secrets.token_hex(16))
        self.assertEqual(self.snapshot().content,original.content)


    def test_real_resource_hold_blocks_new_workspace_after_server_receipt_loss(self):
        plugin=self.fixture.wp/'wp-content/mu-plugins/fg-audit-pending-receipt.php'
        plugin.write_text("<?php add_filter('pre_update_option',function($value,$name,$old){if(str_starts_with($name,'fg_cas_') && is_array($value) && ($value['state']??'')==='complete'){return $old;}return $value;},10,3);")
        self.addCleanup(lambda:plugin.unlink(missing_ok=True))
        first,token=self.approved()
        result=self.engine.apply(first,token,**self.session)
        self.assertEqual(result['status'],'outcome_unknown')
        self.assertEqual(self.snapshot().content,'<p>Updated</p>')
        plugin.unlink()
        # Separate Python journal, fresh snapshot and independent operation ID.
        other=AutoFixEngine(Path(self.temp.name)/'second-workspace.sqlite',self.engine.backups,self.gateway)
        plan=other.propose(site_url='https://fgwp.test',resource_type='post',resource_id=self.post_id,
            proposed_content='<p>Second intervention</p>',**self.session)['plan_id']
        approval=other.approve(plan,confirmed=True,**self.session)
        held=other.apply(plan,approval,**self.session)
        self.assertEqual(held['status'],'outcome_unknown')
        self.assertEqual(self.snapshot().content,'<p>Updated</p>')



def main():
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(RealWordPressTests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__=='__main__': raise SystemExit(main())

