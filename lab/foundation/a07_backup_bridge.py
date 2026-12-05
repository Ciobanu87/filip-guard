"""Synthetic-only bridge to the existing segmented encrypted backup API."""
import os
import sqlite3
import tempfile
import time
import uuid
from pathlib import Path
from contextlib import closing
from a07_transaction_lab import lock, capture_locked


def export_transaction_snapshot(root, destination, key, scope, timeout=2, *, publication_intent=None):
    from state_segmented_backup_lab import export_synthetic_snapshot, _private_directory
    root = _private_directory(root)
    parent = _private_directory(Path(destination).parent)
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        snapshot = Path(tmp)
        with lock(root, timeout):
            capture_locked(root)
            generation, stamp = uuid.uuid4().hex, time.time_ns()
            for name in ('a', 'b', 'journal'):
                source = root / (name + '.db')
                target = snapshot / (name + '.sqlite')
                fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(fd)
                with closing(sqlite3.connect(source.as_uri()+'?mode=ro', uri=True)) as src, closing(sqlite3.connect(target)) as dst:
                    src.backup(dst)
                    with dst:
                        dst.execute('CREATE TABLE fg_snapshot_checkpoint(generation TEXT, captured_at_ns INTEGER)')
                        dst.execute('INSERT INTO fg_snapshot_checkpoint VALUES (?,?)', (generation, stamp))
            verify_snapshot(snapshot)
        return export_synthetic_snapshot(snapshot, destination, key, scope, publication_intent=publication_intent)


def verify_snapshot(snapshot):
    snapshot = Path(snapshot).absolute()
    def read(name, query):
        with closing(sqlite3.connect((snapshot/(name+'.sqlite')).as_uri()+'?mode=ro', uri=True)) as c:
            return c.execute(query).fetchall()
    ops = read('journal', 'SELECT id,before_n,done FROM operations ORDER BY before_n')
    if any(done != 1 or before != i for i, (_,before,done) in enumerate(ops)):
        raise RuntimeError('invalid journal history')
    expected = sorted((op,before+1) for op,before,_ in ops)
    for name in ('a','b'):
        if read(name,'SELECT n FROM state') != [(len(ops),)] or read(name,'SELECT id,target FROM receipts ORDER BY id') != expected:
            raise RuntimeError('snapshot receipt mismatch')
    return len(ops)


def restore_transaction_snapshot(bundle, destination, key, scope, *, expected_manifest_sha256):
    """Verify semantic history before publishing a review-only restoration."""
    from state_segmented_backup_lab import restore_synthetic_snapshot, _private_directory, _publish
    parent = _private_directory(Path(destination).parent)
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        stage = Path(tmp)/'restored'
        result = restore_synthetic_snapshot(bundle, stage, key, scope,
            expected_manifest_sha256=expected_manifest_sha256)
        verify_snapshot(stage)
        (stage/'FG-RESTORE-REVIEW-REQUIRED').unlink()
        _publish(stage, destination, 'FG-RESTORE-REVIEW-REQUIRED')
        return result
