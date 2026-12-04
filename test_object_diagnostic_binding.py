"""New metadata/origin counterexamples, private disposable journal only."""
import copy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import test_groq_object_profile as fixtures
from advisor_groq_object_profile import prepare_profile,review_offline_response,OBJECT,STRICT
from code_investigator import InvestigationHeld
from quality_object_diagnostic import prepare_diagnostic,verify_stored_receipt,digest,CASE,MODEL,TURN,authority_baseline_sha256

class MetadataFindingsTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.ObjectProfileTests();self.f.setUp();self.addCleanup(self.f.doCleanups)

    def test_dot_counterexamples_and_wrong_optional_types_refused_for_both_modes(self):
        changes=[lambda d:d.update(object='chat.completion.chunk'),
            lambda d:d.update(object=None),lambda d:d.pop('object'),
            lambda d:d['choices'][0].update(index=1),lambda d:d['choices'][0].update(index=True),
            lambda d:d['choices'][0].pop('index'),lambda d:d['choices'][0]['message'].update(audio={}),
            lambda d:d['choices'][0]['message'].update(reasoning='hidden text'),
            lambda d:d.update(created=True),lambda d:d.update(id=7),
            lambda d:d.update(service_tier={}),lambda d:d.update(system_fingerprint=[]),
            lambda d:d.update(x_groq={'seed':True}),lambda d:d.update(unreviewed={}),
            lambda d:d['usage'].update(total_time=float('inf')),
            lambda d:d['usage'].update(prompt_tokens_details={'cached_tokens':1001})]
        for change in changes:
            for profile in (STRICT,OBJECT):
                p=prepare_profile(self.f.request,profile=profile,offline_object_enabled=True);d=self.f.envelope();change(d)
                with self.subTest(profile=profile,change=changes.index(change)),self.assertRaises(InvestigationHeld):
                    review_offline_response(self.f.request,p,json.dumps(d).encode(),offline_object_enabled=True)

    def test_known_harmless_optional_metadata_accepted_without_authority(self):
        for profile in (STRICT,OBJECT):
            p=prepare_profile(self.f.request,profile=profile,offline_object_enabled=True);d=self.f.envelope()
            d.update(id='chatcmpl-synthetic',created=1700000000,system_fingerprint='fp_synthetic',service_tier='on_demand',x_groq={'id':'req_synthetic','seed':42})
            d['choices'][0].update(logprobs=None);d['choices'][0]['message'].update(audio=None,reasoning=None,annotations=[])
            d['usage'].update(total_time=.5,prompt_tokens_details={'cached_tokens':100},completion_tokens_details={'reasoning_tokens':50})
            result=review_offline_response(self.f.request,p,json.dumps(d).encode(),offline_object_enabled=True)
            self.assertFalse(result['durable_provider_receipt']);self.assertFalse(result['writes_authorized'])

class AuthorityBindingTests(unittest.TestCase):
    def setUp(self):
        f=fixtures.ObjectProfileTests();f.setUp();self.addCleanup(f.doCleanups)
        self.request=replace(f.request,target_id=CASE);self.plan=prepare_diagnostic(self.request);c=self.plan['contract']
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'original.sqlite'
        self.before=[(MODEL,'historical-'+str(i),1,'a'*64,1000+i,'failed',None,None,None) for i in range(14)]
        self.anchor=None;origin={k:c[k] for k in ('model','case_id','turn','profile','profile_sha256','body_sha256','request_sha256')}
        origin.update(scope_sha256=self.plan['scope_sha256'],authority_before_sha256=self.anchor,raw_response_sha256='b'*64,exchange_nonce='c'*64)
        candidate=copy.deepcopy(f.good);self.report={'status':'received-awaiting-client-ack','model':MODEL,'case_id':CASE,'turn':TURN,
            'origin':origin,'candidate':candidate,'usage':{'prompt_tokens':1000,'completion_tokens':100,'total_tokens':1100},'writes_authorized':False}
        self.report['response_sha256']=digest({k:self.report[k] for k in ('origin','candidate','usage')})
        with sqlite3.connect(self.path) as db:
            db.execute('CREATE TABLE calls(model,case_id,turn,digest,started,state,input_tokens,output_tokens,response_digest)')
            db.execute('CREATE TABLE response_store(model,case_id,turn,body,body_digest)')
            db.executemany('INSERT INTO calls VALUES(?,?,?,?,?,?,?,?,?)',self.before)
            db.execute('INSERT INTO calls VALUES(?,?,?,?,?,?,?,?,?)',(MODEL,CASE,TURN,c['body_sha256'],2000,'received',1000,100,self.report['response_sha256']))
        self.path.chmod(0o600);self.store(self.report)
        with sqlite3.connect(self.path) as db:
            db.execute('CREATE TABLE binding(manifest)');db.execute('INSERT INTO binding VALUES(?)',(c['manifest_sha256'],))
            db.execute('CREATE TABLE failure_diagnostics(model,case_id,turn,body)')
            self.anchor=authority_baseline_sha256(db)
        self.report['origin']['authority_before_sha256']=self.anchor
        self.report['response_sha256']=digest({k:self.report[k] for k in ('origin','candidate','usage')})
        with sqlite3.connect(self.path) as db:db.execute('UPDATE calls SET response_digest=? WHERE turn=3',(self.report['response_sha256'],))
        self.store(self.report)

    def store(self,report):
        body=json.dumps(report,sort_keys=True,separators=(',',':'),ensure_ascii=False)
        with sqlite3.connect(self.path) as db:
            db.execute('DELETE FROM response_store')
            db.execute('INSERT INTO response_store VALUES(?,?,?,?,?)',(MODEL,CASE,TURN,body,sha256(body.encode()).hexdigest()))

    def verify(self,report=None,anchor=None):return verify_stored_receipt(self.path,self.request,self.report if report is None else report,expected_authority_before_sha256=self.anchor if anchor is None else anchor)

    def test_exact_persisted_receipt_read_only_no_inference_write_or_next_case_authority(self):
        before=self.path.read_bytes()
        with patch('socket.socket',side_effect=AssertionError('No network')):
            result=self.verify()
        self.assertTrue(result['authority_binding_verified']);self.assertEqual(result['exam_attempts_consumed'],4)
        for flag in ('writes_authorized','inference_authorized','next_case_authorized'):self.assertFalse(result[flag])
        self.assertEqual(self.path.read_bytes(),before)

    def test_same_bytes_profile_echo_or_offline_output_is_not_receipt_provenance(self):
        forged=copy.deepcopy(self.report);forged['origin']['profile']=STRICT
        with self.assertRaises(InvestigationHeld):self.verify(forged)
        with sqlite3.connect(self.path) as db:db.execute('DELETE FROM response_store')
        with self.assertRaises(InvestigationHeld):self.verify()

    def test_durable_profile_body_scope_slot_response_and_baseline_mismatch_stay_held(self):
        for field,value in (('profile_sha256','f'*64),('body_sha256','f'*64),('scope_sha256','f'*64),
                ('request_sha256','f'*64),('turn',2),('model','openai/gpt-oss-20b'),('raw_response_sha256','f'*64)):
            bad=copy.deepcopy(self.report);bad['origin'][field]=value;self.store(bad)
            with self.subTest(field=field),self.assertRaises(InvestigationHeld):self.verify(bad)
        self.store(self.report)
        with self.assertRaises(InvestigationHeld):self.verify(anchor='f'*64)
        with self.assertRaises(InvestigationHeld):verify_stored_receipt(self.path,self.request,self.report,expected_authority_before_sha256=None)
        with sqlite3.connect(self.path) as db:db.execute("UPDATE calls SET state='failed' WHERE turn=3")
        with self.assertRaises(InvestigationHeld):self.verify()

    def test_corruption_unsafe_mode_and_source_substitution_rejected(self):
        with sqlite3.connect(self.path) as db:db.execute("UPDATE response_store SET body_digest=?",('f'*64,))
        with self.assertRaises(InvestigationHeld):self.verify()
        self.store(self.report);self.path.chmod(0o644)
        with self.assertRaises(InvestigationHeld):self.verify()
        self.path.chmod(0o600)
        with self.assertRaises(InvestigationHeld):verify_stored_receipt(self.path,replace(self.request,target_id='wrong'),self.report,expected_authority_before_sha256=self.anchor)

    def test_history_includes_old_receipts_diagnostics_and_manifest_not_only_call_count(self):
        with sqlite3.connect(self.path) as db:
            db.execute('INSERT INTO failure_diagnostics VALUES(?,?,?,?)',(MODEL,'historical-1',1,'changed-old-diagnostic'))
        with self.assertRaises(InvestigationHeld):self.verify()
        with sqlite3.connect(self.path) as db:
            db.execute('DELETE FROM failure_diagnostics')
            db.execute('UPDATE binding SET manifest=?',('f'*64,))
        with self.assertRaises(InvestigationHeld):self.verify()

    def test_concurrent_journal_write_cannot_mix_history_and_receipt_snapshots(self):
        import quality_object_diagnostic as module
        with sqlite3.connect(self.path) as db:db.execute('PRAGMA journal_mode=WAL')
        original=module.authority_baseline_sha256
        def concurrent_writer(reader):
            anchor=original(reader)
            with sqlite3.connect(self.path) as other:
                other.execute('DELETE FROM response_store')
            return anchor
        # A writer commits after history is checked but before receipt selection.
        # Verification must see the complete prior snapshot, not mix the two.
        with patch.object(module,'authority_baseline_sha256',side_effect=concurrent_writer):
            self.assertTrue(self.verify()['authority_binding_verified'])
        # A later read sees the actual deletion and correctly refuses the claim.
        with self.assertRaises(InvestigationHeld):self.verify()

    def test_single_diagnostic_is_exact120b_case2_turn3_and_disabled_even_with_environment_flags(self):
        with patch.dict('os.environ',{'FG_QUALITY_EXAM_AUTHORIZED':'1','FG_OCI_COMPARISON_AUTHORIZED':'1'}):
            p=prepare_diagnostic(self.request)
        self.assertEqual(p['contract']['model'],MODEL);self.assertEqual(p['contract']['turn'],3)
        self.assertEqual(p['contract']['maximum_new_calls'],1);self.assertEqual(p['contract']['maximum_exam_attempts'],4)
        for flag in ('live_enabled','owner_inference_approved','ready_for_live_execution','next_case_authorized'):self.assertFalse(p[flag])

if __name__=='__main__':unittest.main()
