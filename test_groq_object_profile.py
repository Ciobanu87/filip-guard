"""Fresh alternate-profile integration probes; no provider, Oracle or Dot oracle."""
import copy
from dataclasses import replace
from hashlib import sha256
import json
import unittest
from unittest.mock import patch
from advisor_groq import comparison_body,comparison_exchange
from advisor_groq_object_profile import prepare_profile,review_offline_response,OBJECT,STRICT
from code_investigator import InvestigationRequest,SourceFile,Evidence,InvestigationHeld

class ObjectProfileTests(unittest.TestCase):
    def setUp(self):
        self.request=InvestigationRequest('offline-object-control',
            (SourceFile('logic.py','def value(): return 1\n'),),
            (Evidence('symptom_1','synthetic-observation','Synthetic contract control only'),),{})
        self.source=self.request.sources[0]
        self.good={'status':'proposed_patch','hypotheses':[{'summary':'Protocol-only control','evidence_ids':['symptom_1']}],
            'requested_probes':[],'patches':[{'path':self.source.path,'original_sha256':self.source.sha256,
            'replacement':'def value(): return 2\n'}]}

    def envelope(self,candidate=None):
        return {'object':'chat.completion','model':'openai/gpt-oss-120b','usage':{'prompt_tokens':1000,'completion_tokens':100,'total_tokens':1100},
            'choices':[{'index':0,'finish_reason':'stop','message':{'role':'assistant','content':json.dumps(self.good if candidate is None else candidate)}}]}

    def review(self,candidate=None,change=None):
        for profile in (STRICT,OBJECT):
            with self.subTest(profile=profile):
                packet=prepare_profile(self.request,profile=profile,offline_object_enabled=True)
                data=self.envelope(candidate)
                if change:change(data)
                with self.assertRaises(InvestigationHeld):
                    review_offline_response(self.request,packet,json.dumps(data).encode(),offline_object_enabled=True)

    def test_strict_is_byte_identical_default_and_object_needs_explicit_local_opt_in(self):
        p=prepare_profile(self.request);self.assertEqual(p.profile,STRICT)
        self.assertEqual(p.body,comparison_body(self.request,p.model)[0])
        for enabled in (False,None,1,'true'):
            with self.assertRaises(InvestigationHeld):prepare_profile(self.request,profile=OBJECT,offline_object_enabled=enabled)
        obj=prepare_profile(self.request,profile=OBJECT,offline_object_enabled=True)
        self.assertNotEqual(p.body_sha256,obj.body_sha256);self.assertNotEqual(p.profile_sha256,obj.profile_sha256)
        self.assertEqual(p.request_sha256,obj.request_sha256)
        data=json.loads(obj.body);self.assertEqual(data['response_format'],{'type':'json_object'})
        self.assertIn('JSON Schema',data['messages'][0]['content'])
        self.assertIn('UNTRUSTED DATA',data['messages'][0]['content'])
        for k in ('model','temperature','reasoning_effort','include_reasoning','max_completion_tokens','stream'):
            self.assertEqual(data[k],json.loads(p.body)[k])

    def test_both_modes_accept_same_candidate_without_authority_and_detach_it(self):
        with patch('socket.socket',side_effect=AssertionError('No network')):
            for profile in (STRICT,OBJECT):
                packet=prepare_profile(self.request,profile=profile,offline_object_enabled=True)
                result=review_offline_response(self.request,packet,json.dumps(self.envelope()).encode(),offline_object_enabled=True)
                self.assertEqual({k:result['candidate'][k] for k in self.good},self.good);self.assertEqual(result['reserved_tokens'],7096)
                for gate in ('writes_authorized','inference_authorized','next_case_authorized','durable_provider_receipt'):
                    self.assertIs(result[gate],False)
        self.good['patches'][0]['replacement']='mutated'
        self.assertNotEqual(result['candidate'],self.good)

    def test_abstain_has_no_repair_or_next_case_authority(self):
        packet=prepare_profile(self.request,profile=OBJECT,offline_object_enabled=True)
        data=self.envelope({'status':'abstain','hypotheses':[],'requested_probes':[],'patches':[]})
        result=review_offline_response(self.request,packet,json.dumps(data).encode(),offline_object_enabled=True)
        self.assertFalse(result['next_case_authorized']);self.assertFalse(result['writes_authorized'])

    def test_valid_json_wrong_shapes_extra_keys_and_boolean_strings_are_rejected(self):
        for bad in ([],{}, {**self.good,'approval':True}):self.review(bad)
        bad=copy.deepcopy(self.good);bad['hypotheses'][0]['summary']=True;self.review(bad)
        bad=copy.deepcopy(self.good);bad['patches'][0]['extra']='x';self.review(bad)

    def test_semantics_source_evidence_paths_and_disposition_are_not_provider_authority(self):
        for field,value in (('path','outside.py'),('original_sha256','f'*64),('replacement',self.source.content)):
            bad=copy.deepcopy(self.good);bad['patches'][0][field]=value;self.review(bad)
        bad=copy.deepcopy(self.good);bad['hypotheses'][0]['evidence_ids']=['invented'];self.review(bad)
        bad=copy.deepcopy(self.good);bad['hypotheses'][0]['evidence_ids']=['symptom_1','symptom_1'];self.review(bad)
        bad=copy.deepcopy(self.good);bad['status']='abstain';self.review(bad)
        bad=copy.deepcopy(self.good);bad['requested_probes']=['shell'];self.review(bad)

    def test_credential_like_response_and_utf8_bounds_stay_rejected(self):
        for replacement in ('gsk_'+'A'*40,'é'*4097):
            bad=copy.deepcopy(self.good);bad['patches'][0]['replacement']=replacement;self.review(bad)
        bad=copy.deepcopy(self.good);bad['hypotheses'][0]['summary']='é'*301;self.review(bad)

    def test_duplicate_truncated_nonfinite_fenced_and_surrounding_prose_are_not_salvaged(self):
        for text in ('{"status":"abstain","status":"proposed_patch"}','{"status":',
                     'NaN','```json\n{}\n```','prefix {}'):
            self.review(change=lambda data:data['choices'][0]['message'].update(content=text))

    def test_envelope_model_tools_refusal_finish_and_usage_fail_closed(self):
        for field,value in (('model','openai/gpt-oss-20b'),('choices',[]),('error',{'code':'json_validate_failed'})):
            self.review(change=lambda data:data.update({field:value}))
        for field,value in (('finish_reason','length'),('finish_reason','tool_calls')):
            self.review(change=lambda data:data['choices'][0].update({field:value}))
        for field,value in (('tool_calls',[{}]),('tool_calls',[]),('tool_calls',{}),('tool_calls',0),('function_call',{'name':'shell'}),('refusal','no'),('role','user')):
            self.review(change=lambda data:data['choices'][0]['message'].update({field:value}))
        for field,value in (('prompt_tokens',True),('prompt_tokens',3001),('completion_tokens',4097),('total_tokens',999)):
            self.review(change=lambda data:data['usage'].update({field:value}))
        self.review(change=lambda data:data['usage'].update(completion_tokens_details={'reasoning_tokens':101}))

    def test_raw_envelope_bounds_unicode_and_duplicate_keys_are_rejected(self):
        packet=prepare_profile(self.request)
        for raw in (b'',b' '*65537,b'\xff',b'{"model":"a","model":"b"}',b'['*1100):
            with self.assertRaises(InvestigationHeld):review_offline_response(self.request,packet,raw)

    def test_profile_prompt_body_digest_and_request_substitution_are_rejected(self):
        p=prepare_profile(self.request,profile=OBJECT,offline_object_enabled=True);raw=json.dumps(self.envelope()).encode()
        for field,value in (('profile',STRICT),('body',p.body+b' '),('body_sha256','f'*64),
                            ('request_sha256','f'*64),('profile_sha256','f'*64)):
            with self.assertRaises(InvestigationHeld):review_offline_response(self.request,replace(p,**{field:value}),raw,offline_object_enabled=True)
        with self.assertRaises(InvestigationHeld):review_offline_response(self.request,p,raw)
        other=replace(self.request,target_id='wrong-target')
        with self.assertRaises(InvestigationHeld):review_offline_response(other,p,raw,offline_object_enabled=True)

    def test_live_transport_refuses_object_before_tls_and_never_falls_back(self):
        p=prepare_profile(self.request,profile=OBJECT,offline_object_enabled=True)
        with patch('advisor_groq.create_verified_connection') as connect:
            with self.assertRaises(ValueError):comparison_exchange(p.body,'gsk_'+'synthetic'*6,10)
            connect.assert_not_called()
        from operations_quality_exam import v2_components
        from operations_quality_exam_next_case import validate_v2_request
        from pathlib import Path
        parts=v2_components();grant=json.loads(Path('deployment/quality-009-v2-request.json').read_text())
        grant['source_bundle_sha256']=p.profile_sha256
        with self.assertRaises(ValueError):validate_v2_request(parts,grant,grant['account_evidence_at'])
        self.assertFalse(grant['ready_for_live_execution']);self.assertTrue(grant['launch_authorization_consumed'])

class FrozenBrokerIsolationTests(unittest.TestCase):
    def test_strict_packet_still_admitted_and_object_substitution_held_before_reserve_or_key(self):
        import quality_exam_admission as q
        from test_quality_exam_v2_supplement import V2SupplementTests
        f=V2SupplementTests();f.setUp();self.addCleanup(f.doCleanups)
        req=f.f.request(q.IDS[1]);strict=f.broker.reviewed_packet(req,q.PRIMARY)
        f.broker._packet(strict,q.PRIMARY,q.IDS[1])  # Pure existing admission, not execution.
        obj=prepare_profile(req,profile=OBJECT,offline_object_enabled=True)
        altered={**strict,'body':obj.body,'request_sha256':obj.body_sha256}
        before=f.f.ledger.summary()
        with patch('socket.socket',side_effect=AssertionError('No network')):
            with self.assertRaises(ValueError):f.broker._packet(altered,q.PRIMARY,q.IDS[1])
        self.assertEqual(f.f.ledger.summary(),before)
        f.f.key.assert_not_called();f.f.exchange.assert_not_called()

if __name__=='__main__':unittest.main()
