"""Deterministic concurrent session touches; expiry/clock protection retained."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import customer_auth
from customer_auth import CustomerAuth,AuthenticationError


class SessionCapacityRaceTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.auth=CustomerAuth(Path(temporary.name)/'accounts.sqlite',session_ttl=120,idle_ttl=30)
        self.auth.register('capacity','Synthetic-capacity-password')
        self.token=self.auth.login('capacity','Synthetic-capacity-password',now=100)
    def delayed(self,clock_values,intervening):
        ready=threading.Event();release=threading.Event();original=self.auth.db
        main=threading.get_ident();clock=iter(clock_values);instant=customer_auth.instant
        @contextmanager
        def held():
            if threading.get_ident()!=main:
                ready.set()
                if not release.wait(3):raise AssertionError('Test synchronization failed')
            with original() as db:yield db
        def now(value=None):return instant(value) if value is not None else next(clock)
        with patch.object(self.auth,'db',side_effect=held),patch('customer_auth.instant',side_effect=now),ThreadPoolExecutor(1) as pool:
            request=pool.submit(self.auth.resolve,self.token)
            try:
                self.assertTrue(ready.wait(2));intervening()
            finally:release.set()
            return request.result(timeout=3)
    def test_reordered_valid_touch_uses_clock_after_sqlite_admission(self):
        principal=self.delayed([101,103],lambda:self.auth.resolve(self.token,now=102))
        self.assertEqual(principal.username,'capacity')
        with self.auth.db() as db:
            self.assertEqual(db.execute('SELECT last_seen FROM customer_sessions').fetchone()[0],103)
    def test_session_expiring_while_waiting_does_not_get_an_extension(self):
        with self.assertRaises(AuthenticationError):self.delayed([110,131],lambda:None)
        with self.auth.db() as db:
            self.assertEqual(db.execute('SELECT last_seen FROM customer_sessions').fetchone()[0],100)
    def test_revocation_while_waiting_is_still_enforced(self):
        with self.assertRaises(AuthenticationError):self.delayed([101,103],lambda:self.auth.logout(self.token))
    def test_explicit_backwards_clock_is_still_rejected(self):
        self.auth.resolve(self.token,now=105)
        with self.assertRaises(AuthenticationError):self.auth.resolve(self.token,now=104)
    def test_real_clock_reversal_is_still_rejected(self):
        self.auth.resolve(self.token,now=105)
        with patch('customer_auth.time.time',return_value=104):
            with self.assertRaises(AuthenticationError):self.auth.resolve(self.token)


if __name__=='__main__':unittest.main()
