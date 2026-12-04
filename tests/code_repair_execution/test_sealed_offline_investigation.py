"""One sealed synthetic fixture: real sandbox/AutoFix, scripted provider only.

The provider input is blind to held-out checks. The author of this test knows
the reference solution, so this is expressly NOT an independent AI blind exam.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import resource
import sqlite3
import tempfile
import time
import unittest

from code_repair_lab import test_source, investigation
from common_autofix import CommonAutoFix
from isolated_code_adapter import IsolatedCodeAdapter
from repair_investigation_loop import Evaluation, InvestigationLoop, SimulationTranscriptProvider
from verified_external_backups import VerifiedExternalBackups


class SealedOfflineInvestigationTests(unittest.TestCase):
    def test_sealed_fixture_runs_through_actual_sandbox_approval_backup_and_recovery(self):
        fixtures = Path(__file__).resolve().parents[1]/'offline_investigation'
        manifest = json.loads((fixtures/'manifest.json').read_text())
        phases = []
        scenario = 'preflight'
        def verify_seal():
            for name, digest in manifest['files'].items():
                path = Path(__file__) if name == 'evaluator' else fixtures/name
                self.assertEqual(sha256(path.read_bytes()).hexdigest(), digest)
        def measured(name, callback):
            verify_seal(); began = time.perf_counter()
            result = callback()
            phases.append({'phase': name, 'scenario': scenario, 'seconds': round(time.perf_counter()-began, 6),
                'parent_cumulative_peak_rss_kib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                'children_cumulative_peak_rss_kib': resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss})
            verify_seal()
            return result
        verify_seal()
        case = json.loads((fixtures/'public.json').read_text())
        oracle = json.loads((fixtures/'oracle.json').read_text())
        response = json.loads((fixtures/'transcript.json').read_text())
        baseline = measured('baseline', lambda: test_source(case['source'], case['public_checks']))
        self.assertFalse(baseline['passed']); self.assertEqual(baseline['tests'], 2)
        self.assertEqual(baseline['failures'], 1); self.assertEqual(baseline['errors'], 0)
        request = investigation(case, baseline)
        provider = SimulationTranscriptProvider([response])
        def evaluate(source, checks, label):
            result = measured(label, lambda: test_source(source, checks))
            self.assertGreater(result['tests'], 0)
            return Evaluation(result['passed'], result['tests'],
                              () if result['passed'] else ('observed-boundary',))
        def reproduced(r):
            return Evaluation(baseline['passed'], baseline['tests'],
                              ('arrival-boundary',) if baseline['failures'] or baseline['errors'] else ())
        loop = InvestigationLoop(provider, reproduce=reproduced,
            probes={'reproduce': reproduced},
            evaluate_candidate=lambda req, patches: evaluate(patches[0]['replacement'], case['public_checks'], 'public-preflight'),
            independent_acceptance=lambda req, patches: evaluate(patches[0]['replacement'], oracle['independent_checks'], 'hidden-preflight'),
            authorize=lambda req: req.target_id == case['id'])
        result = measured('investigation-control', lambda: loop.run(request))
        self.assertEqual(result['status'], 'accepted-proposal')
        self.assertFalse(result['fresh_inference_performed'])
        self.assertFalse(result['root_cause_verified'])
        self.assertFalse(result['autonomous_repair_demonstrated'])
        def decoded_strings(value):
            # Compare decoded text too: JSON escaping must not hide a leaked
            # multiline acceptance program from the separation assertion.
            pending = [value]; texts = []
            while pending:
                item = pending.pop()
                if type(item) is dict: pending.extend(item.values())
                elif type(item) is list: pending.extend(item)
                elif type(item) is str:
                    texts.append(item)
                    try: decoded = json.loads(item)
                    except (ValueError, TypeError): continue
                    if type(decoded) in (dict, list): pending.append(decoded)
            return texts
        sent = decoded_strings(provider.requests)
        negative_control = [{'content': json.dumps({'nested': oracle['independent_checks']})}]
        self.assertIn(oracle['independent_checks'], decoded_strings(negative_control))
        for secret in (oracle['canary'], oracle['independent_checks'], oracle['reference_source']):
            for text in sent: self.assertNotIn(secret, text)
        candidate = result['proposal']['patches'][0]['replacement']
        self.assertEqual(candidate, oracle['reference_source'])
        self.assertEqual(sum(a != b for a,b in zip(case['source'].splitlines(), candidate.splitlines())), 1)
        outcomes = []
        for force_rollback in (False, True):
            scenario = 'forced-rollback' if force_rollback else 'apply'
            with tempfile.TemporaryDirectory(prefix='fg-sealed-investigation-') as directory:
                root = Path(directory)
                path = root/'site_logic.py'; path.write_text(case['source']); path.chmod(0o600)
                adapter = IsolatedCodeAdapter(root)
                objects = root/'ciphertext'; objects.mkdir(mode=0o700)
                class Store:
                    def put(self, key, value): (objects/key).write_bytes(value)
                    def get(self, key): return (objects/key).read_bytes()
                key = os.urandom(32)
                backups = VerifiedExternalBackups(root/'backups.sqlite', root/'receipts.sqlite',
                    adapter.origin, Store(), lambda key_id: key, key_id='ephemeral-sealed')
                dbpath = root/'bookings.sqlite'
                with sqlite3.connect(dbpath) as db:
                    db.execute('CREATE TABLE bookings(id INTEGER PRIMARY KEY, label TEXT)')
                    db.execute("INSERT INTO bookings VALUES(1,'existing synthetic reservation')")
                save = backups.create_backup
                def after_backup(*args, **kwargs):
                    # Preserve the exact durable operation identity injected by
                    # CommonAutoFix while this fixture adds an unrelated newer
                    # transaction after the verified backup boundary.
                    identifier = measured('encrypted-backup-readback', lambda: save(*args, **kwargs))
                    with sqlite3.connect(dbpath) as db:
                        db.execute("INSERT INTO bookings VALUES(2,'newer synthetic reservation')")
                    return identifier
                backups.create_backup = after_backup
                def verify(before, written, phase):
                    with sqlite3.connect(dbpath) as db:
                        self.assertEqual(db.execute('SELECT COUNT(*) FROM bookings').fetchone()[0], 2)
                    if phase == 'rollback':
                        self.assertEqual(written.content, case['source'])
                        return not measured('rollback-reproduction', lambda: test_source(written.content, case['public_checks']))['passed']
                    accepted = measured('postwrite-independent', lambda: test_source(written.content, oracle['independent_checks']))['passed']
                    return accepted and not force_rollback
                identity = {'actor':7, 'session':'s'*43}
                engine = CommonAutoFix(root/'repairs.sqlite', backups, adapter, verify,
                    authorize=lambda a,s,t: a == 7 and s == 's'*43 and t == adapter.target)
                plan = engine.propose(adapter.target, candidate,
                    {'request_sha256':result['proposal']['request_sha256'],
                     'fixture_sha256':manifest['files']['public.json'],
                     'oracle_sha256':manifest['files']['oracle.json'], 'simulation_only':True}, **identity)
                self.assertEqual(path.read_text(), case['source'])
                with self.assertRaises(PermissionError): engine.approve(plan['plan_id'], **identity)
                token = engine.approve(plan['plan_id'], confirmed=True, **identity)
                outcome = measured('apply-and-verify-or-rollback', lambda: engine.apply(plan['plan_id'], token, **identity))
                self.assertEqual(outcome['status'], 'rolled_back' if force_rollback else 'applied')
                self.assertEqual(backups.get_backup(outcome['backup_id'])['content'], case['source'])
                self.assertEqual(path.read_text(), case['source'] if force_rollback else candidate)
                with sqlite3.connect(dbpath) as db:
                    self.assertEqual(db.execute('SELECT label FROM bookings ORDER BY id').fetchall(),
                        [('existing synthetic reservation',), ('newer synthetic reservation',)])
                self.assertEqual(engine.apply(plan['plan_id'], token, **identity), outcome)
                self.assertGreater(len(list(objects.iterdir())), 0)
                outcomes.append(outcome['status'])
        proof = {'schema':'filip-guard-sealed-offline-flow-v1', 'passed':True,
            'fixture_id':case['id'], 'sealed_hashes':manifest['files'], 'phases':phases,
            'baseline_tests':2, 'baseline_failures':1, 'outcomes':outcomes,
            'provider_input_blind_to_oracle':True, 'provider_scripted':True,
            'evaluator_author_independent':False, 'fresh_inference_performed':False,
            'intelligence_demonstrated':False, 'newer_reservations_preserved':True,
            'sandbox_child_address_space_limit_mib':256,
            'memory_scope':'Cumulative parent/children high-water RSS sampled after each phase; not isolated phase peaks or combined server RSS.',
            'production_active':False, 'external_provider_calls':0,
            'simulated_provider_calls':provider.calls, 'catalogue_cases_closed':0}
        print('FG_SEALED_OFFLINE_PROOF='+json.dumps(proof, sort_keys=True), flush=True)
