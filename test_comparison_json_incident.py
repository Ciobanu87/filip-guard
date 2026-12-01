"""Replay the owner's retained error contract without contacting Groq."""
import json
import unittest
from unittest.mock import Mock,patch
from advisor_groq import comparison_exchange
from advisor_diagnostics import AdvisorFailure
from operations_controlled_comparison import public_incident_diagnostic

class JsonIncidentTests(unittest.TestCase):
    def test_both_models_stop_once_close_socket_and_retain_provider_rejection(self):
        error={'error':{'code':'json_validate_failed','type':'invalid_request_error','message':'private-provider-text'}}
        raw=json.dumps(error).encode()
        wire=b'HTTP/1.1 400 Bad Request\r\nContent-Type: application/json\r\nContent-Length: '+str(len(raw)).encode()+b'\r\n\r\n'+raw
        for model in ('openai/gpt-oss-120b','openai/gpt-oss-20b'):
            connection=Mock();connection.recv.side_effect=[wire,b'']
            body=json.dumps({'model':model,'reasoning_effort':'high','stream':False,'max_completion_tokens':4096}).encode()
            with patch('advisor_groq.create_verified_connection',return_value=connection) as connect:
                with self.assertRaises(AdvisorFailure) as caught:
                    comparison_exchange(body,'gsk_'+'synthetic'*6,10)
            connect.assert_called_once();connection.sendall.assert_called_once();connection.close.assert_called_once()
            diagnostic=public_incident_diagnostic(caught.exception.diagnostic)
            self.assertEqual(diagnostic,dict(code='http_error',stage='http',http_status=400,
                provider_code='json_validate_failed',provider_type='invalid_request_error'))
            self.assertNotIn('private-provider-text',json.dumps(diagnostic))

    def test_private_fields_and_unknown_free_text_never_reach_checkpoint(self):
        value=public_incident_diagnostic({'code':'secret-text','stage':'secret-text',
            'provider_code':'secret-text','provider_type':'secret-text','quota_metadata':{'remaining':3},'headers':'secret-text'})
        self.assertEqual(value,{'code':'unknown','stage':'unknown'})
