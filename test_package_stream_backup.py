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

    def test_receipt_type_and_private_destination_fail_before_publication(self):
        data=b'archive';key=os.urandom(32);encrypted=io.BytesIO()
        receipt=encrypt_package(io.BytesIO(data),encrypted,key)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);target=root/'target'
            for invalid in ({**receipt,'size':True},{**receipt,'sha256':'bad'},{**receipt,'extra':True}):
                with self.assertRaises(ValueError):restore_package(io.BytesIO(encrypted.getvalue()),target,key,invalid)
                self.assertFalse(target.exists())
            root.chmod(0o755)
            with self.assertRaises(ValueError):restore_package(io.BytesIO(encrypted.getvalue()),target,key,receipt)
            root.chmod(0o700)

    def test_legacy_archive_remains_recoverable(self):
        import struct,hashlib
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from package_stream_backup import LEGACY_MAGIC
        key=os.urandom(32);prefix=os.urandom(8);header=LEGACY_MAGIC+prefix;data=b'legacy source'
        frame=struct.pack('>II',0,len(data));end=struct.pack('>II',1,0);cipher=AESGCM(key)
        raw=header+frame+cipher.encrypt(prefix+frame[:4],data,header+frame)+end+cipher.encrypt(prefix+end[:4],b'',header+end)
        with tempfile.TemporaryDirectory() as directory:
            target=Path(directory)/'restore'
            restore_package(io.BytesIO(raw),target,key,{'size':len(data),'sha256':hashlib.sha256(data).hexdigest()})
            self.assertEqual(target.read_bytes(),data)

    def test_fragmented_input_has_bounded_ciphertext_overhead(self):
        from package_stream_backup import MAGIC
        class Fragmented(io.BytesIO):
            def read(self,n):return super().read(min(n,7))
        data=b'x'*(CHUNK+17);encrypted=io.BytesIO()
        receipt=encrypt_package(Fragmented(data),encrypted,os.urandom(32))
        self.assertEqual(receipt['size'],len(data))
        # Header + two data frames + the authenticated end marker.
        self.assertEqual(len(encrypted.getvalue()),len(MAGIC)+24+len(data)+3*24)
