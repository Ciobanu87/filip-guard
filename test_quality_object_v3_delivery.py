"""New regressions only: last hop, recipient confirmation, loss and zero-call ACK."""
import copy
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock,patch
import operations_quality_object_v3 as op
import quality_object_v3_delivery as delivery
from advisor_groq_object_profile import canonical
import test_quality_object_v3 as fixture

class PrivateDeliveryTests(unittest.TestCase):
    def setUp(self):
        endpoint=patch.dict(os.environ,{'GITHUB_ACTIONS':'false'});endpoint.start();self.addCleanup(endpoint.stop)
        self.f=fixture.LiveV3Tests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.prior=copy.deepcopy(self.f.proof);self.report=self.f.call('execute')
        self.baseline=self.prior['authority_before_sha256'];self.c=self.f.c
        self.f.key.reset_mock();self.f.exchange.reset_mock()

    def wire(self):return canonical(self.report).encode()

    def receive(self,root,wire=None):
        return delivery.receive(io.BytesIO(self.wire() if wire is None else wire),self.c,self.baseline,
            directory=root,expected_receipt_sha256=self.report['receipt_sha256'])

    def test_interrupted_or_changed_transfer_never_delivered_or_acknowledged(self):
        with tempfile.TemporaryDirectory() as root:
            for wire in (self.wire()[:-1],b'',self.wire().replace(b'abstain',b'unknown')):
                with self.assertRaises((ValueError,UnicodeError)):self.receive(root,wire)
                self.assertEqual(list(Path(root).iterdir()),[])
        self.assertEqual(self.f.snapshot()['calls'][-1][5],'received')
        self.f.key.assert_not_called();self.f.exchange.assert_not_called()

    def test_transfer_disconnect_even_after_json_chunk_never_publishes_or_acks(self):
        stream=Mock();stream.read.side_effect=[self.wire(),ConnectionError('Disconnected before EOF')]
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ConnectionError):delivery.receive(stream,self.c,self.baseline,directory=root)
            self.assertEqual(list(Path(root).iterdir()),[])
        self.assertEqual(self.f.snapshot()['calls'][-1][5],'received')
        self.f.key.assert_not_called();self.f.exchange.assert_not_called()

    def test_runner_and_transfer_loss_then_private_recovery_same_bytes_before_separate_ack(self):
        with tempfile.TemporaryDirectory() as runner,tempfile.TemporaryDirectory() as operator:
            cache=Path(runner)/'cache';cache.write_bytes(self.wire());shutil.rmtree(runner)
            self.f.proof=op.receipt_access_proof(self.prior,self.c);self.f.f.f.now+=86400
            restored=self.f.call('recover');self.assertEqual(restored,self.report)
            path=self.receive(operator);raw=delivery.read_private(path)
            self.assertEqual(raw,canonical(self.report['receipt']).encode());self.assertEqual(sha256(raw).hexdigest(),self.report['receipt_sha256'])
            self.assertEqual(path.stat().st_mode & 0o777,0o600)
            self.assertEqual(self.f.snapshot()['calls'][-1][5],'received')
            self.f.proof['response_sha256']=self.report['receipt']['response_sha256']
            with self.assertRaises(ValueError):self.f.call('ack')
            confirmed=delivery.confirmation(self.c,self.report,self.baseline,path,authenticated_message_sha256='e'*64)
            self.f.proof['operator_delivery']=confirmed;self.f.call('ack')
            # Even loss of the ACK response cannot destroy receipt or justify AI.
            self.assertEqual(self.f.call('recover'),self.report);self.f.call('ack')
            self.assertEqual(self.f.snapshot()['calls'][-1][5],'complete')
        self.f.key.assert_not_called();self.f.exchange.assert_not_called()

    def test_runner_cannot_certify_recipient_custody_and_recovery_workflow_cannot_deliver(self):
        with tempfile.TemporaryDirectory() as root,patch.dict(os.environ,{'GITHUB_ACTIONS':'true'}):
            with self.assertRaises(ValueError):self.receive(root)
            dispatch=Mock()
            with self.assertRaises(ValueError):op.recover(dispatch=dispatch)
            dispatch.assert_not_called()

    def test_native_ack_rejects_inference_proof_and_unconfirmed_or_different_receipt(self):
        self.f.proof=copy.deepcopy(self.prior);self.f.proof['response_sha256']=self.report['receipt']['response_sha256']
        with self.assertRaises(ValueError):self.f.call('ack')
        self.f.proof=self.f.confirmed_operator_proof(self.report,self.prior)
        for field,value in (('receipt_sha256','f'*64),('received_bytes_sha256','f'*64),('response_sha256','f'*64),
                            ('confirmation_sha256',None),('operator','runner')):
            before=copy.deepcopy(self.f.proof);self.f.proof['operator_delivery'][field]=value
            with self.assertRaises(ValueError):self.f.call('ack')
            self.f.proof=before
        self.f.proof['operator_delivery'].update(receipt_sha256='f'*64,received_bytes_sha256='f'*64)
        with self.assertRaises(ValueError):self.f.call('ack')
        self.assertEqual(self.f.snapshot()['calls'][-1][5],'received')
        self.f.key.assert_not_called();self.f.exchange.assert_not_called()

    def test_explicit_ack_lost_reply_is_not_retried_and_has_no_recovery_or_ai_side_effect(self):
        proof=self.f.confirmed_operator_proof(self.report,self.prior)
        with tempfile.TemporaryDirectory() as root:
            grant=Path(root)/'grant';grant.write_text(json.dumps(proof));events=[]
            def dispatch(command,raw):
                b=json.loads(raw);events.append(b['action']);self.f.proof=b['proof'];self.f.call('ack')
                raise TimeoutError('Lost ACK reply')
            env={'FG_QUALITY_RECEIPT_AUTHORIZED':'1','GITHUB_REPOSITORY':'Ciobanu87/filip-guard','GITHUB_REF':'refs/heads/filip-guard-development'}
            with patch.dict(os.environ,env),patch('operations_quality_object_v3.time.time',return_value=self.f.f.f.now):
                with self.assertRaises(TimeoutError):op.acknowledge(grant,dispatch=dispatch,clock=lambda:self.f.f.f.now)
            self.assertEqual(events,['ack']);self.assertEqual(self.f.snapshot()['calls'][-1][5],'complete')
            self.f.proof=proof;self.assertEqual(self.f.call('recover'),self.report)
        self.f.key.assert_not_called();self.f.exchange.assert_not_called()

    def test_receiver_partial_write_failure_does_not_publish_or_authorize_ack(self):
        with tempfile.TemporaryDirectory() as root,patch('quality_object_v3_delivery.os.fsync',side_effect=OSError('Interrupted save')):
            with self.assertRaises(OSError):self.receive(root)
            self.assertEqual(list(Path(root).iterdir()),[])
        self.assertEqual(self.f.snapshot()['calls'][-1][5],'received')

    def test_private_recipient_readback_rejects_replaced_bytes_or_public_permissions(self):
        with tempfile.TemporaryDirectory() as root:
            path=self.receive(root);path.chmod(0o644)
            with self.assertRaises(ValueError):delivery.confirmation(self.c,self.report,self.baseline,path,authenticated_message_sha256='e'*64)
            path.chmod(0o600);path.write_bytes(b'changed')
            with self.assertRaises(ValueError):delivery.confirmation(self.c,self.report,self.baseline,path,authenticated_message_sha256='e'*64)

    def test_receipt_only_ssh_scope_works_without_inference_flags_and_denies_execute_before_scan(self):
        from operations_oracle_ssh_probe import run_pinned_command
        proof=op.receipt_access_proof(self.prior,self.c)
        env={'FG_QUALITY_RECEIPT_AUTHORIZED':'1','GITHUB_REPOSITORY':'Ciobanu87/filip-guard','GITHUB_REF':'refs/heads/filip-guard-development',
             'FG_OCI_HOST':'8.8.8.8','FG_OCI_HOST_ED25519_SHA256':'synthetic','FG_OCI_SSH_PRIVATE_KEY':'-----BEGIN PRIVATE KEY-----\n'+'x'*130}
        runner=Mock(side_effect=[Mock(returncode=0,stdout='synthetic-keyscan'),Mock(returncode=0,stdout=b'{"status":"synthetic-only"}')])
        body=canonical({'action':'recover','proof':proof}).encode()
        with patch('operations_oracle_ssh_probe.pinned_known_host',return_value='synthetic-pinned-host'):
            result=run_pinned_command('synthetic-command',env,runner,operation='quality-receipt-only',input_data=body,timeout=100)
        self.assertEqual(json.loads(result)['status'],'synthetic-only');self.assertEqual(runner.call_count,2)
        runner.reset_mock()
        with self.assertRaises(ValueError):run_pinned_command('never-run',env,runner,operation='quality-receipt-only',input_data=canonical({'action':'execute','proof':proof}).encode(),timeout=100)
        runner.assert_not_called()

if __name__=='__main__':unittest.main()
