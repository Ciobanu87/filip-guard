import io
import os
import tempfile
import unittest
from pathlib import Path
from package_stream_backup import CHUNK, encrypt_package, restore_package

class PackageStreamTests(unittest.TestCase):
    def test_binary_multichunk_and_corruption(self):
        data = os.urandom(3 * CHUNK + 19)
        key = os.urandom(32)
        encrypted = io.BytesIO()
        receipt = encrypt_package(io.BytesIO(data), encrypted, key)
        raw = encrypted.getvalue()
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'package'
            restore_package(io.BytesIO(raw), target, key, receipt)
            self.assertEqual(target.read_bytes(), data)
            for damaged in (raw[:-1], raw + b'x', raw[:40] + bytes([raw[40]^1]) + raw[41:]):
                missing = Path(directory) / 'missing'
                with self.assertRaises(Exception):
                    restore_package(io.BytesIO(damaged), missing, key, receipt)
                self.assertFalse(missing.exists())
            with self.assertRaises(FileExistsError):
                restore_package(io.BytesIO(raw), target, key, receipt)
            self.assertEqual(target.read_bytes(), data)

    def test_budget(self):
        with self.assertRaises(ValueError):
            encrypt_package(io.BytesIO(b'ab'), io.BytesIO(), os.urandom(32), limit=1)
