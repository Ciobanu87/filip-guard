import hashlib, hmac, sqlite3, unittest
from contextlib import closing
from unittest.mock import patch
from quality009_failure_lab import SCOPE, SLOT, canonical, digest, inspect_synthetic, _select_only

KEY = b'synthetic-only-test-key-not-a-secret'
BASE = 'a'*64
REQ = 'b'*64
RUN = 1
NOW = 100

def fixture(state='failed', diagnostic=True, receipt=False, bad_digest=False, duplicate=False, raw=None, extra_schema=False):
    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript('CREATE TABLE meta(environment,run,baseline); CREATE TABLE calls(model,case_id,turn,request_digest,state,input_tokens,output_tokens,response_digest); CREATE TABLE failure_diagnostics(model,case_id,turn,request_digest,body,body_digest); CREATE TABLE response_store(model,case_id,turn,request_digest,response_digest,body,body_digest);')
        db.execute('INSERT INTO meta VALUES (?,?,?)', ('synthetic-only',RUN,BASE))
        resp='c'*64 if receipt else None
        db.execute('INSERT INTO calls VALUES (?,?,?,?,?,?,?,?)', (*SLOT,REQ,state,10,20,resp))
        if diagnostic:
            raw = raw if raw is not None else '{"stage":"http","code":"http_error","http_status":400,"provider_code":"json_validate_failed","raw":"PRIVATE_TEST_MARKER","nonce":"PRIVATE_TEST_MARKER"}'
            row=(*SLOT,REQ,raw,'bad' if bad_digest else digest(raw.encode()))
            db.execute('INSERT INTO failure_diagnostics VALUES (?,?,?,?,?,?)',row)
            if duplicate: db.execute('INSERT INTO failure_diagnostics VALUES (?,?,?,?,?,?)',row)
        if receipt:
            body='PRIVATE_TEST_MARKER'
            db.execute('INSERT INTO response_store VALUES (?,?,?,?,?,?,?)',(*SLOT,REQ,resp,body,digest(body.encode())))
        if extra_schema: db.execute('CREATE TABLE extra(value)')
        db.commit()
        return db.serialize()

def signed(snapshot, **changes):
    claims={'scope':SCOPE,'actor':'synthetic-operator','run':RUN,'baseline':BASE,'snapshot_sha256':digest(snapshot),'model':SLOT[0],'case_id':SLOT[1],'turn':SLOT[2],'expires':NOW+60}
    claims.update(changes)
    return claims,hmac.new(KEY,canonical(claims),hashlib.sha256).hexdigest()

def inspect(snapshot, claims=None, mac=None, **changes):
    if claims is None: claims,mac=signed(snapshot)
    args={'lab_key':KEY,'now':NOW,'expected_run':RUN,'expected_baseline':BASE};args.update(changes)
    return inspect_synthetic(snapshot,claims,mac,**args)

class TestLab(unittest.TestCase):
    def test_exact_allowlist(self):
        snapshot=fixture(); old=digest(snapshot); r=inspect(snapshot)
        self.assertEqual(r['provider_code'],'json_validate_failed');self.assertEqual(r['http_status'],400);self.assertFalse(r['cause_confirmed']);self.assertNotIn('PRIVATE_TEST_MARKER',str(r));self.assertEqual(old,digest(snapshot))
    def test_untrusted_fields_redacted(self):
        r=inspect(fixture(raw='{"stage":"PRIVATE_TEST_MARKER","code":"PRIVATE_TEST_MARKER","provider_code":"PRIVATE_TEST_MARKER","http_status":true}'))
        self.assertEqual(r['stage'],'unknown');self.assertEqual(r['code'],'unknown');self.assertNotIn('provider_code',r);self.assertNotIn('http_status',r)
    def test_wrong_signature_before_read(self):
        snapshot=fixture(); claims,mac=signed(snapshot)
        with patch('quality009_failure_lab._read',side_effect=AssertionError) as reader:
            self.assertEqual(inspect(snapshot,claims,'0'*64)['status'],'STOP');reader.assert_not_called()
    def test_expired(self):
        s=fixture();c,m=signed(s,expires=NOW);self.assertEqual(inspect(s,c,m)['status'],'STOP')
    def test_wrong_scope_actor_slot_run_baseline(self):
        s=fixture()
        for field,value in [('scope','other'),('actor','other'),('turn',2),('case_id','other'),('run',2),('baseline','d'*64)]:
            with self.subTest(field=field):
                c,m=signed(s,**{field:value});self.assertEqual(inspect(s,c,m)['status'],'STOP')
    def test_snapshot_substitution(self):
        s=fixture();c,m=signed(s);self.assertEqual(inspect(fixture(diagnostic=False),c,m)['reason'],'SNAPSHOT_BINDING_REJECTED')
    def test_missing_evidence(self):
        r=inspect(fixture(state='reserved',diagnostic=False));self.assertFalse(r['diagnostic_present']);self.assertFalse(r['receipt_present']);self.assertFalse(r['cause_confirmed'])
    def test_corrupt_diagnostic(self): self.assertEqual(inspect(fixture(bad_digest=True))['reason'],'DIAGNOSTIC_INTEGRITY_REJECTED')
    def test_duplicate_diagnostic(self): self.assertEqual(inspect(fixture(duplicate=True))['reason'],'EVIDENCE_CONFLICT')
    def test_duplicate_json(self): self.assertEqual(inspect(fixture(raw='{"stage":"http","stage":"json"}'))['reason'],'INVALID_DIAGNOSTIC')
    def test_receipt_private(self):
        r=inspect(fixture(state='received',diagnostic=False,receipt=True));self.assertTrue(r['receipt_integrity']);self.assertNotIn('PRIVATE_TEST_MARKER',str(r))
    def test_extra_schema(self): self.assertEqual(inspect(fixture(extra_schema=True))['reason'],'SCHEMA_REJECTED')
    def test_sqlite_write_denied(self):
        with closing(sqlite3.connect(':memory:')) as db:
            db.deserialize(fixture());db.set_authorizer(_select_only)
            with self.assertRaises(sqlite3.DatabaseError): db.execute('DELETE FROM calls')
            with self.assertRaises(sqlite3.DatabaseError): db.execute('ATTACH DATABASE ":memory:" AS other')
    def test_malformed_snapshot(self): self.assertEqual(inspect(b'corrupt')['status'],'STOP')

if __name__=='__main__': unittest.main()
