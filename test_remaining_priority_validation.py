"""Offline preflight and SQLite checks; no plugin update/provider repair claims."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from common_autofix import canonical
from isolated_data_adapters import IsolatedSQLiteIndexAdapter, IsolatedSQLiteSettingsAdapter


class PriorityValidationTests(unittest.TestCase):
    def test_wp008_existing_package_gate_rejects_truncation_before_activation(self):
        # Reuse the pinned WooCommerce package gate. This does not identify a
        # vulnerable plugin/version or validate a successful package update.
        sys.path.insert(0, str(Path(__file__).parent/'tests/real_wordpress'))
        try:
            from woo_run import WooRepairTests
        finally:
            sys.path.pop(0)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'wp-content/mu-plugins').mkdir(parents=True)
            (root/'wp-content/plugins').mkdir()
            archive = root/'truncated.zip'
            archive.write_bytes(b'PK synthetic truncated package')
            site = SimpleNamespace(wp=root, wpcli=Mock())
            with patch.dict(os.environ, {'FG_WOO_ARCHIVE': str(archive)}):
                with self.assertRaises(ValueError):
                    WooRepairTests('runTest').install(site)
            site.wpcli.assert_not_called()
            self.assertEqual(list((root/'wp-content/plugins').iterdir()), [])

    def test_wp008_same_size_changed_package_rejected_before_extraction(self):
        sys.path.insert(0, str(Path(__file__).parent/'tests/real_wordpress'))
        try:
            from woo_run import WooRepairTests
        finally:
            sys.path.pop(0)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'wp-content/mu-plugins').mkdir(parents=True)
            (root/'wp-content/plugins').mkdir()
            archive = root/'wrong-hash.zip'
            with archive.open('wb') as stream:
                stream.truncate(16848204)
            site = SimpleNamespace(wp=root, wpcli=Mock())
            with patch.dict(os.environ, {'FG_WOO_ARCHIVE': str(archive)}):
                with self.assertRaises(ValueError):
                    WooRepairTests('runTest').install(site)
            site.wpcli.assert_not_called()
            self.assertEqual(list((root/'wp-content/plugins').iterdir()), [])

    def test_woo005_local_receipt_uniqueness_under_concurrent_duplicate_delivery(self):
        with tempfile.TemporaryDirectory() as directory:
            adapter = IsolatedSQLiteIndexAdapter.create_fixture(Path(directory))
            snapshot = adapter.read(adapter.target)
            adapter.compare_and_swap(snapshot, canonical({'unique_receipts': True,
                                     'transaction_lookup': False}), operation_id='synthetic')
            def deliver(index):
                try:
                    with sqlite3.connect(adapter.path, timeout=5) as db:
                        db.execute('INSERT INTO integration_receipts VALUES(?,?,?,?)',
                                   (index, 'synthetic-provider', 'same-event', 'synthetic'))
                    return True
                except sqlite3.IntegrityError:
                    return False
            with ThreadPoolExecutor(max_workers=8) as pool:
                accepted = list(pool.map(deliver, range(1,17)))
            self.assertEqual(sum(accepted), 1)
            with sqlite3.connect(adapter.path) as db:
                # Identical ID at another provider remains distinct.
                db.execute("INSERT INTO integration_receipts VALUES(100,'other-provider','same-event','synthetic')")
            reopened = IsolatedSQLiteIndexAdapter(Path(directory))
            with sqlite3.connect(reopened.path) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM integration_receipts').fetchone()[0], 2)
            # This proves a local receipt constraint, not remote fulfillment.

    def test_database_recovery_rejects_invalid_revision_without_mutating_rows(self):
        for version in (0, -1, 'unknown', 1.5):
            with self.subTest(version=version), tempfile.TemporaryDirectory() as directory:
                adapter = IsolatedSQLiteSettingsAdapter.create_fixture(Path(directory), {'booking_enabled': False})
                original = adapter.read(adapter.target)
                with sqlite3.connect(adapter.path) as db:
                    db.execute('UPDATE lab_revision SET version=?', (version,))
                    db.execute("INSERT INTO protected_transactions VALUES(1,'order','newer synthetic order')")
                with self.assertRaises(PermissionError):
                    adapter.read(adapter.target)
                with self.assertRaises(PermissionError):
                    adapter.compare_and_swap(original, canonical({'booking_enabled': True}), operation_id='blocked')
                with sqlite3.connect(adapter.path) as db:
                    self.assertEqual(db.execute('SELECT * FROM protected_transactions').fetchall(),
                                     [(1, 'order', 'newer synthetic order')])

    def test_valid_revision_survives_reopen_and_settings_change(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            adapter = IsolatedSQLiteSettingsAdapter.create_fixture(root, {'booking_enabled': False})
            old = adapter.read(adapter.target)
            changed = adapter.compare_and_swap(old, canonical({'booking_enabled': True}), operation_id='synthetic')
            self.assertEqual(IsolatedSQLiteSettingsAdapter(root).read(adapter.target), changed)
