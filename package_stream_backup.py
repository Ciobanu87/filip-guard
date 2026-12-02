"""Bounded streaming authenticated backup of binary package archives.

The caller supplies a private staging directory and an independently trusted
32-byte key. This primitive does not authorize or apply site changes.
"""
import os
import struct
import tempfile
import re
import stat
from hashlib import sha256
from hmac import compare_digest
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes

LEGACY_MAGIC = b'FG-PACKAGE-1\x00'
MAGIC = b'FG-PACKAGE-2\x00'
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
    chunks = []
    remaining = count
    while remaining:
        data = source.read(remaining)
        if type(data) is not bytes or not data or len(data) > remaining:
            raise ValueError('Truncated or invalid package backup')
        chunks.append(data)
        remaining -= len(data)
    return b''.join(chunks)

def _read_block(source):
    # Coalesce short reads: encryption overhead stays one tag/frame per MiB,
    # rather than growing with the number of source read() calls.
    buffer=bytearray()
    while len(buffer)<CHUNK:
        data=source.read(CHUNK-len(buffer))
        if type(data) is not bytes or len(data)>CHUNK-len(buffer):
            raise ValueError('Invalid package input stream')
        if not data:break
        buffer.extend(data)
    return bytes(buffer)

def _write_all(destination, data):
    view = memoryview(data)
    while view:
        written = destination.write(view)
        if type(written) is not int or not 0 < written <= len(view):
            raise ValueError('Incomplete package backup write')
        view = view[written:]

def _receipt(receipt, limit):
    if (type(receipt) is not dict or set(receipt) != {'size', 'sha256'}
            or type(receipt['size']) is not int or not 0 <= receipt['size'] <= limit
            or type(receipt['sha256']) is not str
            or not re.fullmatch('[0-9a-f]{64}', receipt['sha256'])):
        raise ValueError('Invalid trusted package receipt')

def _private_parent(destination):
    destination = Path(destination).absolute()
    if any(p.is_symlink() for p in (destination, *destination.parents)):
        raise ValueError('Symlinked package destination')
    parent = destination.parent
    info = parent.stat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ValueError('Private owned package staging directory required')
    if destination.exists():
        raise FileExistsError('Package destination already exists')
    return destination

def encrypt_package(source, destination, key, *, limit=MAX_BYTES):
    """Write authenticated chunks and a mandatory authenticated end marker."""
    _limit(limit)
    _cipher(key)
    salt = os.urandom(16)
    cipher = AESGCM(HKDF(algorithm=hashes.SHA256(), length=32, salt=salt, info=b'FG-PACKAGE-2').derive(key))
    prefix = os.urandom(8)
    header = MAGIC + salt + prefix
    digest = sha256()
    total = index = 0
    _write_all(destination, header)
    while True:
        block = _read_block(source)
        if type(block) is not bytes or len(block) > CHUNK:
            raise ValueError('Invalid package input stream')
        if block == b'':
            break
        total += len(block)
        if total > limit:
            raise ValueError('Package exceeds budget')
        digest.update(block)
        frame = struct.pack('>II', index, len(block))
        _write_all(destination, frame)
        _write_all(destination, cipher.encrypt(prefix + frame[:4], block, header + frame))
        index += 1
    frame = struct.pack('>II', index, 0)
    _write_all(destination, frame)
    _write_all(destination, cipher.encrypt(prefix + frame[:4], b'', header + frame))
    return {'size': total, 'sha256': digest.hexdigest()}

def restore_package(source, destination, key, receipt, *, limit=MAX_BYTES):
    """Publish only a fully authenticated and independently matched archive.

    Destination must not exist; its parent must be private and trusted.
    """
    _limit(limit)
    cipher = _cipher(key)
    _receipt(receipt, limit)
    destination = _private_parent(destination)
    magic = _read_exact(source, len(MAGIC))
    if magic == MAGIC:
        salt = _read_exact(source, 16)
        cipher = AESGCM(HKDF(algorithm=hashes.SHA256(), length=32, salt=salt, info=b'FG-PACKAGE-2').derive(key))
        prefix = _read_exact(source, 8)
        header = magic + salt + prefix
    elif magic == LEGACY_MAGIC:
        prefix = _read_exact(source, 8)
        header = magic + prefix
    else:
        raise ValueError('Invalid package header')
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
                    end = source.read(1)
                    if type(end) is not bytes or end != b'':
                        raise ValueError('Unexpected trailing data')
                    break
                _write_all(output, block)
                digest.update(block)
                total += length
                index += 1
            if total != receipt['size'] or not compare_digest(digest.hexdigest(), receipt['sha256']):
                raise ValueError('Package receipt mismatch')
            output.flush()
            os.fsync(output.fileno())
        os.link(temporary, destination)
        parent_fd=os.open(destination.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(parent_fd)
        finally:os.close(parent_fd)
    finally:
        os.unlink(temporary)
    return {'size': total, 'sha256': digest.hexdigest()}
