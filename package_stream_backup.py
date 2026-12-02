"""Bounded streaming authenticated backup of binary package archives.

The caller supplies a private staging directory and an independently trusted
32-byte key. This primitive does not authorize or apply site changes.
"""
import os
import struct
import tempfile
from hashlib import sha256
from hmac import compare_digest
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b'FG-PACKAGE-1\x00'
CHUNK = 1024 * 1024
MAX_BYTES = 512 * CHUNK

def _limit(limit):
    if type(limit) is not int or not 0 < limit <= MAX_BYTES:
        raise ValueError('Invalid package budget')

def _cipher(key):
    if type(key) is not bytes or len(key) != 32:
        raise ValueError('Invalid backup key')
    return AESGCM(key)

def _read_exact(source, count):
    data = source.read(count)
    if len(data) != count:
        raise ValueError('Truncated package backup')
    return data

def encrypt_package(source, destination, key, *, limit=MAX_BYTES):
    """Write authenticated chunks and a mandatory authenticated end marker."""
    _limit(limit)
    cipher = _cipher(key)
    prefix = os.urandom(8)
    header = MAGIC + prefix
    digest = sha256()
    total = index = 0
    destination.write(header)
    while True:
        block = source.read(CHUNK)
        if not block:
            break
        total += len(block)
        if total > limit:
            raise ValueError('Package exceeds budget')
        digest.update(block)
        frame = struct.pack('>II', index, len(block))
        destination.write(frame)
        destination.write(cipher.encrypt(prefix + frame[:4], block, header + frame))
        index += 1
    frame = struct.pack('>II', index, 0)
    destination.write(frame)
    destination.write(cipher.encrypt(prefix + frame[:4], b'', header + frame))
    return {'size': total, 'sha256': digest.hexdigest()}

def restore_package(source, destination, key, receipt, *, limit=MAX_BYTES):
    """Publish only a fully authenticated and independently matched archive.

    Destination must not exist; its parent must be private and trusted.
    """
    _limit(limit)
    cipher = _cipher(key)
    header = _read_exact(source, len(MAGIC) + 8)
    if not header.startswith(MAGIC):
        raise ValueError('Invalid package header')
    prefix = header[len(MAGIC):]
    destination = Path(destination)
    digest = sha256()
    total = index = 0
    fd, temporary = tempfile.mkstemp(prefix='.fg-package-', dir=destination.parent)
    try:
        with os.fdopen(fd, 'wb') as output:
            while True:
                frame = _read_exact(source, 8)
                number, length = struct.unpack('>II', frame)
                if number != index or length > CHUNK or total + length > limit:
                    raise ValueError('Invalid package frame')
                block = cipher.decrypt(prefix + frame[:4], _read_exact(source, length + 16), header + frame)
                if length == 0:
                    if source.read(1):
                        raise ValueError('Unexpected trailing data')
                    break
                output.write(block)
                digest.update(block)
                total += length
                index += 1
            if total != receipt['size'] or not compare_digest(digest.hexdigest(), receipt['sha256']):
                raise ValueError('Package receipt mismatch')
            output.flush()
            os.fsync(output.fileno())
        os.link(temporary, destination)
    finally:
        os.unlink(temporary)
    return {'size': total, 'sha256': digest.hexdigest()}
