"""Common-engine contract tests; encrypted external store is an isolated fixture."""
from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from common_autofix import CommonAutoFix, Snapshot, RevisionConflict, unchanged
from verified_external_backups import VerifiedExternalBackups


class ObjectStore:
    def __init__(self):
        self.objects = {}
    def put(self, identifier, content):
        self.objects[identifier] = content
    def get(self, identifier):
        return self.objects[identifier]


class Adapter:
    name = 'isolated-code-fixture-v1'
    def __init__(self):
        self.current = Snapshot('https://code.test', 'code', 'app.py', 'old source', '1')
        self.writes = []
    def read(self, target):
        if target != self.current.target:
            raise PermissionError('Wrong target')
        return self.current
    def compare_and_swap(self, expected, content, *, operation_id):
        unchanged(expected, self.current)
        self.current = replace(expected, content=content,
                               revision=str(int(expected.revision) + 1))
        self.writes.append(operation_id)
        return self.current


class CommonAutoFixTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.store = ObjectStore()
        self.backups = VerifiedExternalBackups(self.root/'backup.sqlite',
            self.root/'receipts.sqlite', 'https://code.test', self.store,
            lambda key_id: b'k' * 32, key_id='fixture-v1')
        self.adapter = Adapter()
        self.allowed = True
        self.verifier = lambda original, written, phase: True
        self.authorize = lambda actor, session, target: self.allowed and actor == 7
        self.engine = self.new_engine()
        self.identity = {'actor': 7, 'session': 's' * 43, 'now': 100}

    def new_engine(self):
        return CommonAutoFix(self.root/'engine.sqlite', self.backups, self.adapter,
            lambda *args: self.verifier(*args), authorize=self.authorize)

    def proposed(self):
        return self.engine.propose(self.adapter.current.target, 'new source',
            {'failure': 'isolated acceptance assertion', 'test_sha256': 'a' * 64},
            **self.identity)['plan_id']

    def approved(self):
        plan = self.proposed()
        token = self.engine.approve(plan, confirmed=True, **self.identity)
        return plan, token

    def apply(self, plan, token, engine=None, **identity):
        return (engine or self.engine).apply(plan, token, **(self.identity | identity))

    def test_default_missing_authorizer_and_plaintext_backups_fail_closed(self):
        with self.assertRaises(ValueError):
            CommonAutoFix(self.root/'missing.sqlite', self.backups, self.adapter, self.verifier)
        from backup import BackupManager
        with self.assertRaises(ValueError):
            CommonAutoFix(self.root/'plain.sqlite', BackupManager(self.root/'plain-backup.sqlite'),
                          self.adapter, self.verifier, authorize=self.authorize)

    def test_approval_is_explicit_and_backup_is_ciphertext_before_write(self):
        plan = self.proposed()
        with self.assertRaises(PermissionError):
            self.engine.approve(plan, **self.identity)
        self.assertFalse(self.store.objects)
        token = self.engine.approve(plan, confirmed=True, **self.identity)
        compare = self.adapter.compare_and_swap
        def checked(*args, **kwargs):
            self.assertTrue(self.store.objects)
            for data in self.store.objects.values():
                self.assertNotIn(b'old source', data)
            return compare(*args, **kwargs)
        with patch.object(self.adapter, 'compare_and_swap', side_effect=checked):
            result = self.apply(plan, token)
        self.assertEqual(result['status'], 'applied')
        self.assertEqual(self.backups.get_backup(result['backup_id'])['content'], 'old source')
        self.assertEqual(self.adapter.current.content, 'new source')

    def test_replay_after_restart_returns_saved_result_without_write(self):
        plan, token = self.approved()
        result = self.apply(plan, token)
        self.assertEqual(self.apply(plan, token, self.new_engine()), result)
        self.assertEqual(len(self.adapter.writes), 1)

    def test_wrong_session_user_token_and_resource_cannot_approve_or_write(self):
        plan, token = self.approved()
        for identity in ({'actor': 8}, {'session': 'x' * 43}):
            with self.assertRaises(PermissionError):
                self.apply(plan, token, **identity)
        with self.assertRaises(PermissionError):
            self.apply(plan, 'forged')
        self.assertFalse(self.adapter.writes)

    def test_changed_evidence_or_patch_after_approval_fails_before_backup(self):
        for field in ('evidence', 'proposed_content', 'original'):
            with self.subTest(field=field):
                plan, token = self.approved()
                with self.engine.db() as db:
                    payload = json.loads(db.execute('SELECT payload FROM common_repair_plans '
                        'WHERE plan_id=?', (plan,)).fetchone()[0])
                    if field == 'evidence':payload[field] = {'invented': True}
                    elif field == 'original':payload[field]['revision'] = '99'
                    else:payload[field] = 'unapproved source'
                    db.execute('UPDATE common_repair_plans SET payload=? WHERE plan_id=?',
                               (json.dumps(payload), plan))
                with patch.object(self.backups, 'create_backup') as backup:
                    with self.assertRaises((PermissionError, RevisionConflict)):
                        self.apply(plan, token)
                    backup.assert_not_called()
        self.assertFalse(self.adapter.writes)

    def test_adapter_change_is_refused_without_network_or_backup(self):
        plan, token = self.approved()
        self.adapter.name = 'different-adapter'
        with patch.object(self.adapter, 'read') as read:
            with self.assertRaises(PermissionError):self.apply(plan, token)
            read.assert_not_called()

    def test_corrupted_encrypted_backup_prevents_mutation_and_is_not_retried(self):
        plan, token = self.approved()
        with patch.object(self.store, 'get', return_value=b'corrupt'):
            result = self.apply(plan, token)
        self.assertEqual(result['status'], 'preparing_backup')
        with patch.object(self.backups, 'create_backup') as backup:
            self.assertEqual(self.apply(plan, token, self.new_engine()), result)
            backup.assert_not_called()
        self.assertFalse(self.adapter.writes)

    def test_unknown_backup_effect_blocks_new_plan_after_restart(self):
        plan,token=self.approved();create=self.backups.create_backup
        def lost_receipt(*args,**kwargs):
            create(*args,**kwargs)
            raise TimeoutError('synthetic lost receipt')
        with patch.object(self.backups,'create_backup',side_effect=lost_receipt) as upload:
            result=self.apply(plan,token)
            self.assertEqual(result['status'],'preparing_backup');self.assertIsNone(result['backup_id'])
            from common_autofix import backup_resource_id
            from hashlib import sha256
            # Use the exact retained plan payload, not a caller-declared resource.
            with self.engine.db() as db:
                import json
                payload=json.loads(db.execute('SELECT payload FROM common_repair_plans WHERE plan_id=?',(plan,)).fetchone()[0])
            evidence=self.backups.reconcile_operation(plan,site_url=payload['target']['origin'],resource_id=backup_resource_id(payload['target']),content_hash=sha256(payload['original']['content'].encode()).hexdigest())
            self.assertEqual(evidence['status'],'confirmed_effect');self.assertFalse(evidence['hold_release_authorized'])
            self.assertEqual(self.apply(plan,token,self.new_engine()),result)
            other,other_token=self.approved()
            with self.assertRaises(PermissionError):self.apply(other,other_token,self.new_engine())
            self.assertEqual(upload.call_count,1)
        self.assertFalse(self.adapter.writes)

    def test_process_death_during_backup_remains_held_across_restart(self):
        plan, token = self.approved()
        with patch.object(self.backups, 'create_backup', side_effect=SystemExit):
            with self.assertRaises(SystemExit):self.apply(plan, token)
        with patch.object(self.backups, 'create_backup') as backup:
            result = self.apply(plan, token, self.new_engine())
            backup.assert_not_called()
        self.assertEqual(result['status'], 'preparing_backup')
        self.assertFalse(self.adapter.writes)

    def test_process_death_after_write_never_replays_uncertain_operation(self):
        plan, token = self.approved()
        compare = self.adapter.compare_and_swap
        def crashed(*args, **kwargs):
            compare(*args, **kwargs)
            raise SystemExit()
        with patch.object(self.adapter, 'compare_and_swap', side_effect=crashed):
            with self.assertRaises(SystemExit):self.apply(plan, token)
        result = self.apply(plan, token, self.new_engine())
        self.assertEqual(result['status'], 'applying')
        self.assertEqual(len(self.adapter.writes), 1)

    def test_expiry_during_backup_keeps_hold_and_retains_backup_reference(self):
        plan, token = self.approved()
        clock = [100]
        read = self.backups.get_backup
        def expired(*args):
            result = read(*args)
            clock[0] = 500
            return result
        with patch('common_autofix.time.time', side_effect=lambda: clock[0]), \
                patch.object(self.backups, 'get_backup', side_effect=expired):
            with self.assertRaises(PermissionError):
                self.apply(plan, token, now=None)
        result = self.engine.status(plan, **self.identity)
        self.assertEqual(result['status'], 'preparing_backup')
        self.assertIsNotNone(result['backup_id'])
        self.assertFalse(self.adapter.writes)

    def test_revocation_during_backup_stops_write(self):
        plan, token = self.approved()
        read = self.backups.get_backup
        def revoked(*args):
            result = read(*args)
            self.allowed = False
            return result
        with patch.object(self.backups, 'get_backup', side_effect=revoked):
            with self.assertRaises(PermissionError):self.apply(plan, token)
        self.assertFalse(self.adapter.writes)

    def test_lost_write_response_is_unknown_and_never_auto_rolled_back(self):
        plan, token = self.approved()
        compare = self.adapter.compare_and_swap
        def lost(*args, **kwargs):
            compare(*args, **kwargs)
            raise TimeoutError()
        with patch.object(self.adapter, 'compare_and_swap', side_effect=lost):
            result = self.apply(plan, token)
        self.assertEqual(result['status'], 'outcome_unknown')
        self.assertEqual(len(self.adapter.writes), 1)

    def test_failed_verifier_uses_conditional_verified_rollback(self):
        plan, token = self.approved()
        self.verifier = lambda original, written, phase: phase == 'rollback'
        result = self.apply(plan, token)
        self.assertEqual(result['status'], 'rolled_back')
        self.assertEqual(self.adapter.current.content, 'old source')
        self.assertEqual(len(self.adapter.writes), 2)

    def test_later_edit_during_successful_verification_wins(self):
        plan, token = self.approved()
        def edited(original, written, phase):
            self.adapter.compare_and_swap(written, 'editor source', operation_id='editor')
            return True
        self.verifier = edited
        result = self.apply(plan, token)
        self.assertEqual(result['status'], 'rollback_conflict')
        self.assertEqual(self.adapter.current.content, 'editor source')
        self.assertEqual(len(self.adapter.writes), 2)

    def test_failed_independent_rollback_check_stays_unverified(self):
        plan, token = self.approved()
        self.verifier = lambda *args: False
        result = self.apply(plan, token)
        self.assertEqual(result['status'], 'rollback_unverified')
        self.assertTrue(result['requires_intervention'])

    def test_new_authenticated_session_can_review_but_not_replay_uncertain_write(self):
        plan, token = self.approved()
        with patch.object(self.adapter, 'compare_and_swap', side_effect=TimeoutError):
            result = self.apply(plan, token)
        review = self.engine.recovery_review(plan, actor=7, session='n' * 43)
        self.assertFalse(review['automatic_retry_allowed'])
        self.assertFalse(review['operation_outcome_proven'])
        self.assertEqual(review['recorded_status'], result['status'])
        with self.assertRaises(PermissionError):
            self.apply(plan, token, session='n' * 43)

    def test_concurrent_preparation_claim_prevents_duplicate_external_backup(self):
        plan, token = self.approved()
        entered, release = threading.Event(), threading.Event()
        create = self.backups.create_backup
        def blocked(*args,**kwargs):
            entered.set()
            if not release.wait(5):raise RuntimeError('Fixture coordination timeout')
            return create(*args,**kwargs)
        with patch.object(self.backups, 'create_backup', side_effect=blocked) as backup, \
                ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(self.apply, plan, token)
            self.assertTrue(entered.wait(5))
            try:
                second = self.apply(plan, token, self.new_engine())
                self.assertEqual(second['status'], 'preparing_backup')
            finally:release.set()
            self.assertEqual(first.result(timeout=5)['status'], 'applied')
            self.assertEqual(backup.call_count, 1)
        self.assertEqual(len(self.adapter.writes), 1)

    def test_foreign_write_receipt_never_authorizes_automatic_rollback(self):
        plan, token = self.approved()
        compare = self.adapter.compare_and_swap
        def foreign(*args, **kwargs):
            return replace(compare(*args, **kwargs), resource='other.py')
        with patch.object(self.adapter, 'compare_and_swap', side_effect=foreign):
            result = self.apply(plan, token)
        self.assertEqual(result['status'], 'outcome_unknown')
        self.assertEqual(len(self.adapter.writes), 1)

    def test_later_edit_during_rollback_verification_cannot_report_restored(self):
        plan, token = self.approved()
        def edited(original, written, phase):
            if phase == 'apply':return False
            self.adapter.compare_and_swap(written, 'editor source', operation_id='editor')
            return True
        self.verifier = edited
        result = self.apply(plan, token)
        self.assertEqual(result['status'], 'rollback_conflict')
        self.assertEqual(self.adapter.current.content, 'editor source')


if __name__ == '__main__':
    unittest.main()

