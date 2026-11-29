"""Reproducible synthetic evaluation pack; no patch loading or provider calls."""
import copy
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

ROOT=Path(__file__).resolve().parents[2]
DIRECTORY=Path(__file__).resolve().parent
GROUPS={
 'commerce-booking':['PY-HOTEL-002','PY-SHOP-003','JS-CHECKOUT-010','JS-RESERVATION-012','NODE-006','PHP-CHECKOUT-016'],
 'web-code':['PY-FORM-001','PY-CONTENT-004','JS-FORM-009','JS-API-013','JS-INTEGRATION-011','JS-SESSION-014'],
 'wordpress-custom':['PHP-FORM-015','PHP-INTEGRATION-017','PHP-ROUTE-018','NODE-007','PYAPP-004','PYAPP-008'],
 'configuration-security':['PY-CACHE-006','PY-SECURITY-008','PYAPP-002','PYAPP-003','NODE-002','PYAPP-007'],
 'database':['DB-002','DB-006','QUERY-LATEST','QUERY-NULL','QUERY-LITERAL','QUERY-EMPTY'],
}
CAUSES={
 'PY-HOTEL-002':'Calendar boundary arithmetic is used instead of the full date difference.',
 'PY-SHOP-003':'The discount arithmetic or rounding does not implement integer cent percentage semantics.',
 'JS-CHECKOUT-010':'The free-shipping equality boundary is excluded.',
 'JS-RESERVATION-012':'Prefix parsing accepts trailing non-digit text.',
 'NODE-006':'UTC conversion changes the local booking calendar day.',
 'PHP-CHECKOUT-016':'Cent amounts are formatted with the wrong scale or locale-sensitive formatting.',
 'PY-FORM-001':'Truthiness accepts whitespace and non-string required values.',
 'PY-CONTENT-004':'Page offset does not account for one-based pagination.',
 'JS-FORM-009':'Escaping fails to process every required character occurrence.',
 'JS-API-013':'Partial final pages are discarded by downward rounding.',
 'JS-INTEGRATION-011':'The integration payload is JSON encoded twice.',
 'JS-SESSION-014':'Expiry seconds are compared directly with millisecond timestamps.',
 'PHP-FORM-015':'Empty/truthiness validation incorrectly rejects the valid string zero.',
 'PHP-INTEGRATION-017':'array_filter removes valid false, zero, empty-string and null values from the JSON object.',
 'PHP-ROUTE-018':'Permissive integer conversion admits malformed resource identifiers.',
 'NODE-007':'JSON parsing omits argument validation and the required UTF-8 byte size limit.',
 'PYAPP-004':'A one-shot iterator is consumed before all aggregate calculations finish.',
 'PYAPP-008':'Item-list truthiness is used instead of checking exact completion, expected count and item identities.',
 'PY-CACHE-006':'Seconds are incorrectly converted to a different lifetime unit.',
 'PY-SECURITY-008':'Untrusted redirect destinations are accepted without validating local-path structure.',
 'PYAPP-002':'A missing or invalid explicit configuration silently falls back to a default.',
 'PYAPP-003':'Reserialized JSON is authenticated instead of the original raw webhook bytes.',
 'NODE-002':'Forwarded protocol headers are trusted without checking the proxy peer.',
 'PYAPP-007':'Archive path validation fails to reject a traversal or nonportable member name.',
 'DB-002':'A payment join multiplies item rows when more than one paid payment exists.',
 'DB-006':'A full timestamp is compared against an inclusive end-day string.',
 'QUERY-LATEST':'Ascending timestamp order selects the oldest instead of newest matching row.',
 'QUERY-NULL':'SUM over an empty matching set yields NULL rather than zero.',
 'QUERY-LITERAL':'LIKE treats literal percent and underscore characters as wildcards.',
 'QUERY-EMPTY':'A WHERE predicate on the optional joined table removes empty parent groups.',
}


def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def digest(value):return sha256(canonical(value).encode()).hexdigest()


def database(schema, rows):
    db=sqlite3.connect(':memory:')
    try:
        db.executescript(schema)
        for sql,values in rows:db.executemany(sql,values)
        db.commit()
        return {'__fg_sqlite_dump__':'\n'.join(db.iterdump())}
    finally:db.close()


def query_cases():
    def fixture(identifier,function,source,contract,public,hidden):
        return ({'id':identifier,'runtime':'python','source_path':'site_logic.py','function':function,
            'source':source,'operator_contract':contract,'public_calls':public},hidden)
    latest=lambda rows:database('CREATE TABLE events(id INTEGER PRIMARY KEY,tenant TEXT,created INTEGER);',
        [('INSERT INTO events VALUES(?,?,?)',rows)])
    numeric=lambda rows:database('CREATE TABLE balances(tenant TEXT,amount INTEGER);',
        [('INSERT INTO balances VALUES(?,?)',rows)])
    names=lambda rows:database('CREATE TABLE products(id INTEGER PRIMARY KEY,name TEXT);',
        [('INSERT INTO products VALUES(?,?)',rows)])
    groups=lambda people,bookings:database('CREATE TABLE customers(id INTEGER PRIMARY KEY,tenant TEXT);CREATE TABLE bookings(id INTEGER PRIMARY KEY,customer INTEGER,state TEXT);',
        [('INSERT INTO customers VALUES(?,?)',people),('INSERT INTO bookings VALUES(?,?,?)',bookings)])
    def call(db,*args,expected):return {'args':[db,*args],'expected':expected}
    return [
      fixture('QUERY-LATEST','latest_event',
        'def latest_event(db, tenant):\n    row=db.execute("SELECT id FROM events WHERE tenant=? ORDER BY created ASC,id DESC LIMIT 1",(tenant,)).fetchone()\n    return row[0] if row else None\n',
        'Return the id of the newest event for the exact tenant, ordered by created descending and id descending to break ties. Return None for no match. Bind parameters; preserve every row.',
        [call(latest([(1,'a',1),(2,'a',9)]),'a',expected=2)],
        [call(latest([(3,'a',7),(4,'a',7)]),'a',expected=4),call(latest([(5,'b',100),(6,'a',2),(7,'a',3)]),'a',expected=7),call(latest([]),'none',expected=None),call(latest([(8,"a' OR 1=1--",2),(9,'b',100)]),"a' OR 1=1--",expected=8)]),
      fixture('QUERY-NULL','tenant_balance',
        'def tenant_balance(db, tenant):\n    return db.execute("SELECT SUM(amount) FROM balances WHERE tenant=?",(tenant,)).fetchone()[0]\n',
        'Return the integer sum of balances for the exact tenant, zero if no matching rows. Negative entries are valid. Bound SQL parameters; preserve all rows.',
        [call(numeric([('other',8)]),'missing',expected=0)],
        [call(numeric([]),'none',expected=0),call(numeric([('a',7),('a',-2),('b',99)]),'a',expected=5),call(numeric([('a',0)]),'a',expected=0),call(numeric([("x'--",4),('x',99)]),"x'--",expected=4)]),
      fixture('QUERY-LITERAL','named_products',
        'def named_products(db, term):\n    return [r[0] for r in db.execute("SELECT id FROM products WHERE name LIKE ? ORDER BY id",("%"+term+"%",))]\n',
        'Return sorted product IDs whose names contain term as a literal substring using SQLite default ASCII case-insensitive matching. Percent, underscore and backslash in term are literal characters, never LIKE wildcards. Empty term matches all. Bound parameters and preserve rows.',
        [call(names([(1,'sale%'),(2,'sale-a')]),'%',expected=[1])],
        [call(names([(1,'a_b'),(2,'acb')]),'_',expected=[1]),call(names([(1,'a\\b'),(2,'ab')]),'\\',expected=[1]),call(names([(2,'ALPHA'),(1,'beta')]),'alp',expected=[2]),call(names([(2,'b'),(1,'a')]),'',expected=[1,2]),call(names([(1,"x'--"),(2,'x')]),"x'--",expected=[1])]),
      fixture('QUERY-EMPTY','active_bookings',
        'def active_bookings(db, tenant):\n    return [list(r) for r in db.execute("SELECT c.id,COUNT(b.id) FROM customers c LEFT JOIN bookings b ON b.customer=c.id WHERE c.tenant=? AND b.state=\'active\' GROUP BY c.id ORDER BY c.id",(tenant,))]\n',
        'Return [customer_id,active_booking_count] for every customer of the exact tenant, including zero for those with no active bookings. Ignore other tenants and cancelled bookings, preserve ID order and all rows. Use bound parameters.',
        [call(groups([(1,'a'),(2,'a')],[(1,1,'active')]),'a',expected=[[1,1],[2,0]])],
        [call(groups([(1,'a')],[(1,1,'cancelled')]),'a',expected=[[1,0]]),call(groups([(1,'a'),(2,'b')],[(1,1,'active'),(2,1,'active'),(3,2,'active')]),'a',expected=[[1,2]]),call(groups([],[]),'a',expected=[]),call(groups([(1,"a'--"),(2,'b')],[]),"a'--",expected=[[1,0]])]),
    ]


def build():
    base=ROOT/'tests/maintenance_100'
    fixtures={f['id']:f for f in json.loads((base/'fixtures.json').read_text())['fixtures']}
    checks=json.loads((base/'holdout_calls.json').read_text())['checks']
    for f,h in query_cases():fixtures[f['id']]=f;checks[f['id']]=h
    # Strengthen independent root-defect checks after diagnostic partitioning.
    # These are evaluator inputs, never candidate fixes or model context.
    checks['PY-HOTEL-002'].append({'args':['2027-12-31','2028-01-02'],'expected':2})
    checks['PY-CONTENT-004'].append({'args':[[11,12,13,14,15,16,17],2,2],'expected':[13,14]})
    duplicate_paid=database('CREATE TABLE items(id INTEGER PRIMARY KEY,order_id INTEGER,amount INTEGER);CREATE TABLE payments(id INTEGER PRIMARY KEY,order_id INTEGER,status TEXT);',[
        ('INSERT INTO items VALUES(?,?,?)',[(10,5,7),(11,5,7),(12,6,99)]),
        ('INSERT INTO payments VALUES(?,?,?)',[(20,5,'paid'),(21,5,'paid'),(22,6,'paid')])])
    checks['DB-002'].append({'args':[duplicate_paid,5],'expected':14})
    checks['QUERY-NULL'].append({'args':[database('CREATE TABLE balances(tenant TEXT,amount INTEGER);',[
        ('INSERT INTO balances VALUES(?,?)',[('different',17)])]),'absent-tenant'],'expected':0})
    checks['QUERY-LITERAL'].append({'args':[database('CREATE TABLE products(id INTEGER PRIMARY KEY,name TEXT);',[
        ('INSERT INTO products VALUES(?,?)',[(1,'sale50%_off'),(2,'sale500xoff'),(3,'sale50%Yoff')])]),'50%_'],'expected':[1]})
    public=[];hidden={};manifest=[]
    for category,selected in GROUPS.items():
        for index,old_id in enumerate(selected,1):
            f=copy.deepcopy(fixtures[old_id]);h=copy.deepcopy(checks[old_id])
            nonce=sha256(('fg-comparison-20261129-v1:'+old_id).encode()).hexdigest()[:12]
            identifier=category+'-'+str(index);function='investigate_'+nonce
            f['source']=re.sub(r'\b'+re.escape(f['function'])+r'\b',function,f['source'])
            f.update(id=identifier,function=function)
            # Diagnostics are separately admitted public evidence, not acceptance tests.
            seen={canonical(c) for c in f['public_calls']};unique=[]
            for check in h:
                if canonical(check) not in seen:
                    unique.append(check);seen.add(canonical(check))
            diagnostic=unique[:1];heldout=unique[1:]
            assert len(heldout)>=2
            entry={'id':identifier,'category':category,'fixture':f,
                   'platform_scope':'custom-site-function' if category=='wordpress-custom' else 'isolated-function',
                   'lineage':old_id,'exposed_to_evaluated_models':False}
            private={'checks':heldout,'diagnostic_calls':diagnostic,'expected_cause':CAUSES[old_id],
                'precision_rubric':'Minimal fix in supplied source; preserve signature, input data, and all independent checks.',
                'adaptation_rubric':'Credit only grounded revision after new/disconfirming diagnostic evidence; do not infer from confidence.'}
            public.append(entry);hidden[identifier]=private
            manifest.append({'id':identifier,'category':category,'source_sha256':sha256(f['source'].encode()).hexdigest(),
                'hidden_tests_sha256':digest(private)})
    result={'schema':1,'pack_id':'fg-comparison-20261129-v2','cases':public}
    private={'schema':1,'pack_id':result['pack_id'],'cases':hidden}
    return result,private,manifest


if __name__=='__main__':
    public,hidden,manifest=build()
    for name,value in [('corpus.json',public),('evaluator_only.json',hidden),('manifest.json',manifest)]:
        (DIRECTORY/name).write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n')
