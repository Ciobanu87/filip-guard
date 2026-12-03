"""Encode NEW exact public bodies with the already pinned three CI artifacts.

No CI configuration change, model weights, provider/key access or Oracle. Artifact
acquisition is HTTPS; encoding itself is offline. This is not a Groq renderer.
"""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_ai_comparison_corpus import module
import quality_exam_admission as q


@unittest.skipUnless(os.environ.get('GITHUB_ACTIONS')=='true' and sys.version_info[:2]==(3,11)
    and os.environ.get('GITHUB_REPOSITORY')=='Ciobanu87/filip-guard'
    and os.environ.get('GITHUB_REF')=='refs/heads/filip-guard-development',
                     'Use existing free CPython 3.11 CI for the pinned cp311 artifacts')
class QualityExamInputMeasurementTests(unittest.TestCase):
    def test_measure_three_frozen_dot_packets_with_existing_offline_encoder(self):
        budget=module('budget')
        root=Path(__file__).resolve().parent
        config=q.prepare((root/'reports/quality-009-dot-public-handoff-20261203.json').read_bytes())
        previous=list(sys.path)
        try:
            with tempfile.TemporaryDirectory(prefix='fg-quality-tokenizer-') as tmp:
                with patch.dict(os.environ,{'FG_TOKENIZER_ACQUISITION_APPROVED':'three-pinned-artifacts-ci-only'}):
                    provenance=budget.acquire_approved_tokenizer(Path(tmp)/'approved')
                with patch('socket.socket',side_effect=AssertionError('Encoding must remain offline')):
                    encoder=budget.offline_harmony_encoder(Path(tmp)/'approved/o200k_base.tiktoken')
                    def count(text):return len(encoder.encode(text,disallowed_special=()))
                    measurements=[];v2_measurements=[]
                    from advisor_groq import comparison_body
                    from code_investigator import SourceFile,Evidence,InvestigationRequest
                    for case,row in config['cases'].items():
                        r=row['envelope']['request']
                        req=InvestigationRequest(case,tuple(SourceFile(s['path'],s['content']) for s in r['sources']),
                            tuple(Evidence(e['evidence_id'],e['kind'],e['text']) for e in r['observations']),r['available_probes'])
                        body,_=comparison_body(req,q.PRIMARY,profile='frozen-v1');payload=json.loads(body)
                        measurements.append({'case_id':case,'payload_sha256':row['body_sha256'],'body_bytes':len(body),
                            'body_json_text_tokens':count(body.decode()),
                            'system_content_tokens':count(payload['messages'][0]['content']),
                            'user_content_tokens':count(payload['messages'][1]['content']),
                            'response_format_json_tokens':count(q.canonical(payload['response_format']))})
                        from hashlib import sha256
                        modern,_=comparison_body(req,q.PRIMARY,profile='documented-v2')
                        self.assertNotEqual(sha256(modern).hexdigest(),row['body_sha256'])
                        v2_measurements.append({'case_id':case,'payload_sha256':sha256(modern).hexdigest(),
                            'body_bytes':len(modern),'body_json_text_tokens':count(modern.decode())})
                self.assertEqual(len(measurements),3)
                self.assertTrue(all(m['body_json_text_tokens']<3000 for m in measurements))
                self.assertEqual(len(v2_measurements),3)
                self.assertTrue(all(m['body_json_text_tokens']<3000 for m in v2_measurements))
                print('FG_QUALITY_TOKEN_PROOF='+json.dumps({'scope_sha256':config['sha256'],
                    'measurements':measurements,'rank_sha256':budget.O200K_RANKS_SHA256,
                    'artifacts':provenance['artifacts'],'encoding_network_calls':0,'inference_calls':0,
                    'full_groq_prompt_renderer_verified':False,'admission_input_reservation_per_call':3000,
                    'completion_cap_including_reasoning':4096,'three_call_reservation':21288},sort_keys=True),flush=True)
                print('FG_QUALITY_V2_TOKEN_PROOF='+json.dumps({'wire_profile':'documented-v2',
                    'measurements':v2_measurements,'rank_sha256':budget.O200K_RANKS_SHA256,
                    'full_groq_prompt_renderer_verified':False,'inference_authorized':False,
                    'encoding_network_calls':0,'inference_calls':0},sort_keys=True),flush=True)
        finally:
            sys.path[:]=previous
