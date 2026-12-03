"""Read-only architecture inventory plus isolated synthetic headless probes.

No framework migration, cloud connection, credentials or provider requests.
Run from the repository with: python tools/audit_ui_independence.py > report.json
"""
import ast
from collections import deque
from hashlib import sha256
import importlib.metadata as metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ROOTS = ('common_autofix','code_investigator','repair_investigation_loop',
         'guard_application','guard_application_configuration','customer_auth','customer_sites',
         'customer_recovery','monitoring_service','monitoring_configuration',
         'verified_external_backups','package_external_backup','isolated_code_adapter',
         'public_scan_workflow','contextual_advisor','website_scanner','link_resolver',
         'operations_alerting','operations_healthchecks','infrastructure_configuration')


def inventory():
    paths = {p.stem:p for p in ROOT.glob('*.py') if not p.stem.startswith('test_')}
    trees = {name:ast.parse(path.read_text()) for name,path in paths.items()}
    imports = {}; state = []; contracts = []; dynamic = []
    for name,tree in trees.items():
        parents = {child:parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
        records = []
        for node in ast.walk(tree):
            if isinstance(node,ast.Call) and (
                    isinstance(node.func,ast.Name) and node.func.id=='__import__'
                    or isinstance(node.func,ast.Attribute) and node.func.attr in ('import_module','gateway_factory','package_context_factory')):
                dynamic.append({'file':paths[name].name,'line':node.lineno,'call':ast.unparse(node.func),
                    'literal_module':node.args[0].value if node.args and isinstance(node.args[0],ast.Constant)
                        and isinstance(node.args[0].value,str) else None})
            if isinstance(node,(ast.Import,ast.ImportFrom)):
                names = [a.name for a in node.names] if isinstance(node,ast.Import) else [node.module or '']
                ancestors = []; parent = parents.get(node)
                while parent is not None:
                    if not isinstance(parent,ast.Module):ancestors.append(type(parent).__name__)
                    parent = parents.get(parent)
                for module in names:
                    records.append({'module':module,'line':node.lineno,'guards':ancestors})
            if isinstance(node,ast.Attribute) and node.attr in ('session_state','secrets','rerun','cache_data','cache_resource'):
                state.append({'file':paths[name].name,'line':node.lineno,'attribute':ast.unparse(node)})
        imports[name] = records
        for cls in (node for node in tree.body if isinstance(node,ast.ClassDef)):
            if cls.name not in ('GuardApplication','CustomerAuth','CustomerSites','CommonAutoFix','InvestigationLoop'):
                continue
            for method in cls.body:
                if isinstance(method,(ast.FunctionDef,ast.AsyncFunctionDef)) and not method.name.startswith('_'):
                    contracts.append({'file':paths[name].name,'line':method.lineno,'class':cls.name,
                        'method':method.name,'arguments':ast.unparse(method.args)})
    reachable = set()
    pending = list(ROOTS)
    while pending:
        name = pending.pop()
        if name in reachable or name not in imports:continue
        reachable.add(name)
        pending.extend(i['module'].split('.')[0] for i in imports[name]
                       if i['module'].split('.')[0] in paths)
    streamlit_paths = {}
    for start in ROOTS:
        queue = deque([(start,[])])
        seen = set(); found = []
        while queue:
            name,chain = queue.popleft()
            if name in seen or name not in imports:continue
            seen.add(name)
            for record in imports[name]:
                module = record['module'].split('.')[0]
                link = {'file':paths[name].name,'line':record['line'],'imports':record['module'],'guards':record['guards']}
                if module == 'streamlit':found.append(chain+[link])
                elif module in paths:queue.append((module,chain+[link]))
        streamlit_paths[start] = found
    direct_ui = sorted(name for name,records in imports.items()
                       if any(r['module'].split('.')[0]=='streamlit' for r in records))
    external = sorted({r['module'].split('.')[0] for name in reachable for r in imports[name]
                       if r['module'].split('.')[0] not in paths})
    packages = {}
    for dist in ('streamlit','requests','beautifulsoup4','cryptography','boto3','fastapi','uvicorn','pydantic'):
        try:
            d=metadata.distribution(dist)
            packages[dist]={'version':d.version,'requires':d.requires or [],
                            'declared_in_project':dist in ('streamlit','requests','beautifulsoup4','cryptography','boto3')}
        except metadata.PackageNotFoundError:packages[dist]={'installed':False}
    node = shutil.which('node')
    node_version = subprocess.check_output([node,'--version'],text=True).strip() if node else None
    return {'schema':'filip-guard-ui-independence-audit-v1',
        'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'method':'AST across all root production modules, including nested imports; dynamic import/factory behavior is not statically proven exhaustive.',
        'roots':ROOTS,'root_non_test_module_count':len(paths),'reachable_module_count':len(reachable),
        'classification_note':'Root non-test modules include laboratory and validation entrypoints; this count is not a production feature count.',
        'reachable_imports':{name:imports[name] for name in sorted(reachable)},
        'source_hashes':{paths[name].name:sha256(paths[name].read_bytes()).hexdigest() for name in sorted(paths)},
        'direct_streamlit_modules':direct_ui,'streamlit_transitive_paths':streamlit_paths,
        'ui_adapter_modules':sorted(name for name in paths if name.endswith('_ui') or name=='app'),
        'dynamic_import_and_factory_sites':dynamic,
        'ui_state_references':state,'public_contracts':contracts,'external_import_roots':external,
        'local_dependencies':packages,
        'local_host':{'architecture':platform.machine(),'python':platform.python_version(),
            'libc':platform.libc_ver(),'logical_cpu_count':os.cpu_count(),
            'disk_free_bytes':shutil.disk_usage(ROOT).free,'node_version':node_version,'is_oracle_probe':False},
        'migration_files_present':{name:(ROOT/name).exists() for name in ('package.json','package-lock.json','pnpm-lock.yaml','uv.lock','pyproject.toml')},
        'migration_started':False}


def headless_probe():
    code = '''import importlib,importlib.abc,io,json,sys,unittest
class DenyStreamlit(importlib.abc.MetaPathFinder):
 def find_spec(self,fullname,path=None,target=None):
  if fullname=='streamlit' or fullname.startswith('streamlit.'):
   raise ImportError('Streamlit intentionally unavailable in architecture probe')
sys.meta_path.insert(0,DenyStreamlit())
roots=json.loads(sys.argv[1])
for name in roots:importlib.import_module(name)
suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(name) for name in (
 'test_guard_application.UnifiedFlowTests.test_scanner_advisor_exact_proposal_backup_apply_restore_monitoring_and_alerts',
 'test_guard_application.UnifiedFlowTests.test_customer_and_site_isolation_with_identical_wordpress_ids',
 'test_infrastructure_configuration.ManagedBackupConfigurationTests.test_file_configuration_remains_default',
 'test_infrastructure_configuration.ManagedBackupConfigurationTests.test_explicit_managed_secrets_reach_existing_adapter_without_file_or_network'))
log=io.StringIO();result=unittest.TextTestRunner(stream=log,verbosity=0).run(suite)
proof={'root_imports_passed':True,'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'passed':result.wasSuccessful(),'streamlit_loaded':any(x=='streamlit' or x.startswith('streamlit.') for x in sys.modules),'scope':'Synthetic SQLite-backed business facade; no real WordPress/provider or ASGI/Next implementation.'}
if not result.wasSuccessful():proof['diagnostic']=log.getvalue()[-2000:]
print(json.dumps(proof));sys.exit(0 if result.wasSuccessful() else 1)
'''
    result = subprocess.run([sys.executable,'-c',code,json.dumps(ROOTS)],cwd=ROOT,
                            capture_output=True,text=True,timeout=60)
    if result.stdout.strip():
        try:return json.loads(result.stdout)
        except ValueError:pass
    return {'passed':False,'exit_code':result.returncode,'diagnostic':result.stderr[-2000:]}


if __name__ == '__main__':
    report=inventory();report['headless_probe']=headless_probe()
    print(json.dumps(report,ensure_ascii=False,separators=(',',':')))
