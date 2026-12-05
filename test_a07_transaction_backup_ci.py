"""End-to-end synthetic A07 regression tests using real encryption."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'lab' / 'foundation'))
from a07_transaction_lab import initialize, apply, recover, capture
from a07_backup_bridge import export_transaction_snapshot, restore_transaction_snapshot, verify_snapshot

class A07BackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.parent = Path(self.tmp.name)
        self.root = self.parent / 'source'
        self.root.mkdir(mode=0o700)
        initialize(self.root)
        self.key = os.urandom(32)
        self.bundle = self.parent / 'bundle'
        self.scope = 'synthetic-a07'

    def export(self):
        return export_transaction_snapshot(self.root, self.bundle, self.key, self.scope)

    def restore(self, receipt, key=None):
        return restore_transaction_snapshot(self.bundle, self.parent / 'restored',
            self.key if key is None else key, self.scope,
            expected_manifest_sha256=receipt['manifest_sha256'])

    def test_roundtrip(self):
        apply(self.root, 'one')
        apply(self.root, 'two')
        receipt = self.export()
        self.assertTrue(receipt['verified'])
        result = self.restore(receipt)
        self.assertFalse(result['runtime_resume_authorized'])
        self.assertEqual(verify_snapshot(self.parent / 'restored'), 2)

    def test_pending_blocks_backup_then_recovery(self):
        def interrupt(stage):
            if stage == 'a.db':
                raise InterruptedError('synthetic interruption')
        with self.assertRaises(InterruptedError):
            apply(self.root, 'one', interrupt)
        with self.assertRaises(RuntimeError):
            self.export()
        self.assertFalse(self.bundle.exists())
        self.assertEqual(recover(self.root), 1)
        self.assertEqual(recover(self.root), 1)
        self.restore(self.export())
        self.assertEqual(verify_snapshot(self.parent / 'restored'), 1)

    def test_interrupted_publication_never_overwrites_or_resumes(self):
        """An incomplete target is not a trusted backup, even after restart."""
        from unittest.mock import patch
        import state_segmented_backup_lab as segmented
        original = segmented.os.replace
        count = [0]

        def interrupted(src, dst):
            count[0] += 1
            if count[0] == 2:
                raise InterruptedError('synthetic publication interruption')
            return original(src, dst)

        with patch.object(segmented.os, 'replace', side_effect=interrupted):
            with self.assertRaises(InterruptedError):
                self.export()
        self.assertTrue(self.bundle.is_dir())
        self.assertFalse((self.bundle / 'COMPLETE').exists())
        with self.assertRaises(FileExistsError):
            self.export()
        self.assertFalse((self.bundle / 'COMPLETE').exists())

    def test_missing_receipt_and_tampered_cross_database_state_fail_closed(self):
        """Matching checkpoint markers alone must not mask corrupt business history."""
        apply(self.root, 'one')
        with __import__('sqlite3').connect(self.root / 'b.db') as db:
            db.execute('DELETE FROM receipts WHERE id=?', ('one',))
        with self.assertRaisesRegex(RuntimeError, 'receipt'):
            self.export()
        self.assertFalse(self.bundle.exists())

    def test_cross_database_writer_held_during_capture(self):
        """The transaction barrier stops any cooperating writer until copies exist."""
        import threading
        import time
        entered = threading.Event()
        release = threading.Event()
        outcome = []

        def hold_writer():
            from a07_transaction_lab import lock
            with lock(self.root):
                entered.set()
                release.wait(timeout=3)

        t = threading.Thread(target=hold_writer, daemon=True)
        t.start()
        self.assertTrue(entered.wait(timeout=2))
        try:
            with self.assertRaises(TimeoutError):
                export_transaction_snapshot(self.root, self.bundle, self.key,
                                            self.scope, timeout=0.03)
            self.assertFalse(self.bundle.exists())
        finally:
            release.set()
            t.join(timeout=3)
        receipt = self.export()
        self.assertTrue(receipt['verified'])

    def test_same_length_invalid_completion_marker(self):
        receipt = self.export()
        marker = self.bundle / 'COMPLETE'
        marker.write_bytes(b'X' * len(marker.read_bytes()))
        with self.assertRaisesRegex(ValueError, 'invalid completion marker'):
            self.restore(receipt)
        self.assertFalse((self.parent / 'restored').exists())

    def test_publication_intent_recovers_lost_receipt(self):
        import state_segmented_backup_lab as s
        from unittest.mock import patch
        from a07_backup_bridge import export_transaction_snapshot
        intent = self.parent / 'intent.enc'
        original = s._publish
        def lose_receipt(stage, destination, marker):
            original(stage, destination, marker)
            raise InterruptedError('lost receipt')
        with patch.object(s, '_publish', side_effect=lose_receipt):
            with self.assertRaises(InterruptedError):
                export_transaction_snapshot(self.root, self.bundle, self.key, self.scope,
                                            publication_intent=intent)
        recovered = s.recover_from_publication_intent(self.bundle, intent, self.key, self.scope)
        self.assertTrue(recovered['verified'])
        self.assertFalse(recovered['runtime_resume_authorized'])
        from cryptography.exceptions import InvalidTag
        with self.assertRaises(InvalidTag):
            s.recover_from_publication_intent(self.bundle, intent, self.key, 'synthetic-other')
        data = bytearray(intent.read_bytes())
        data[-1] ^= 1
        intent.write_bytes(data)
        with self.assertRaises(InvalidTag):
            s.recover_from_publication_intent(self.bundle, intent, self.key, self.scope)

    def test_authenticated_intent_does_not_authorize_partial_backup(self):
        import state_segmented_backup_lab as s
        from unittest.mock import patch
        intent = self.parent / 'partial-intent.enc'
        original = s.os.replace
        count = [0]
        def interrupt(src, dst):
            count[0] += 1
            if count[0] == 2:
                raise InterruptedError('partial publication')
            return original(src, dst)
        with patch.object(s.os, 'replace', side_effect=interrupt):
            with self.assertRaises(InterruptedError):
                export_transaction_snapshot(self.root, self.bundle, self.key,
                                            self.scope, publication_intent=intent)
        self.assertTrue(intent.is_file())
        self.assertFalse((self.bundle / 'COMPLETE').exists())
        before = {p.name: p.read_bytes() for p in self.bundle.iterdir()}
        with self.assertRaises((ValueError, FileNotFoundError)):
            s.recover_from_publication_intent(self.bundle, intent, self.key, self.scope)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.bundle.iterdir()})

    def test_wrong_key(self):
        receipt = self.export()
        from cryptography.exceptions import InvalidTag
        with self.assertRaises(InvalidTag):
            self.restore(receipt, os.urandom(32))
        self.assertFalse((self.parent / 'restored').exists())

    def test_tampered_part(self):
        receipt = self.export()
        part = self.bundle / 'part-0000.enc'
        data = bytearray(part.read_bytes())
        data[-1] ^= 1
        part.write_bytes(data)
        from cryptography.exceptions import InvalidTag
        with self.assertRaises(InvalidTag):
            self.restore(receipt)
        self.assertFalse((self.parent / 'restored').exists())

if __name__ == '__main__':
    unittest.main()
