"""End-to-end synthetic A07 regression tests using real encryption."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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
