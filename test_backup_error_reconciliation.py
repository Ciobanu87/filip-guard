"""Additional offline failure paths; never constructs a provider or reruns lab repairs."""
import io
import unittest
from unittest.mock import Mock
from external_backup_store import S3ObjectStore, ObjectStoreError


class BackupErrorReconciliationTests(unittest.TestCase):
    def test_read_failure_after_partial_bytes_closes_once_without_retry(self):
        body = Mock()
        body.read.side_effect = [b'ab', OSError('synthetic-private-diagnostic')]
        client = Mock()
        client.get_object.return_value = {'Body': body, 'ContentLength': 4}
        with self.assertRaises(ObjectStoreError) as caught:
            S3ObjectStore(client, 'fixture-bucket')._get('fixture')
        self.assertNotIn('synthetic-private-diagnostic', str(caught.exception))
        body.close.assert_called_once_with()
        client.get_object.assert_called_once()
        self.assertEqual(body.read.call_count, 2)
        client.put_object.assert_not_called()

    def test_complete_payload_with_failed_close_never_returns_success(self):
        body = Mock()
        body.read.side_effect = [b'ab', b'']
        body.close.side_effect = OSError('synthetic-private-diagnostic')
        client = Mock()
        client.get_object.return_value = {'Body': body, 'ContentLength': 2}
        with self.assertRaises(ObjectStoreError) as caught:
            S3ObjectStore(client, 'fixture-bucket')._get('fixture')
        self.assertNotIn('synthetic-private-diagnostic', str(caught.exception))
        body.close.assert_called_once_with()
        client.get_object.assert_called_once()

    def test_invalid_length_types_close_before_read_without_retry(self):
        for length in (True, False, '2', 2.0, -1, 0):
            with self.subTest(length=length):
                body = Mock()
                client = Mock()
                client.get_object.return_value = {'Body': body, 'ContentLength': length}
                with self.assertRaises(ObjectStoreError):
                    S3ObjectStore(client, 'fixture-bucket')._get('fixture')
                body.read.assert_not_called()
                body.close.assert_called_once_with()
                client.get_object.assert_called_once()

    def test_nonbytes_stream_chunk_rejected_and_closed(self):
        for chunk in ('ab', bytearray(b'ab'), None):
            with self.subTest(chunk=chunk):
                body = Mock()
                body.read.return_value = chunk
                client = Mock()
                client.get_object.return_value = {'Body': body, 'ContentLength': 2}
                with self.assertRaises(ObjectStoreError):
                    S3ObjectStore(client, 'fixture-bucket')._get('fixture')
                body.close.assert_called_once_with()
                body.read.assert_called_once()
                client.get_object.assert_called_once()

    def test_invalid_falsy_eof_marker_cannot_certify_complete_payload(self):
        for marker in (None, '', bytearray(), False, 0):
            with self.subTest(marker=marker):
                body = Mock()
                body.read.side_effect = [b'ab', marker]
                client = Mock()
                client.get_object.return_value = {'Body': body, 'ContentLength': 2}
                with self.assertRaises(ObjectStoreError):
                    S3ObjectStore(client, 'fixture-bucket')._get('fixture')
                body.close.assert_called_once_with()
                client.get_object.assert_called_once()

    def test_exact_bytes_eof_accepts_chunked_complete_payload(self):
        body = Mock()
        body.read.side_effect = [b'a', b'b', b'']
        client = Mock()
        client.get_object.return_value = {'Body': body, 'ContentLength': 2}
        self.assertEqual(S3ObjectStore(client, 'fixture-bucket')._get('fixture'), b'ab')
        body.close.assert_called_once_with()
        client.get_object.assert_called_once()
