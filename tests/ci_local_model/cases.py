"""Fresh synthetic instances: defects/oracles only, no candidate or fix source."""
from hashlib import sha256
import random
import string


def generate(seed):
    rng=random.Random(seed)
    def name(prefix):return prefix+'_'+''.join(rng.choice(string.ascii_lowercase) for _ in range(12))
    def make(function,source,contract,public,hidden):
        return {'id':'fresh-'+function,'runtime':'python','source_path':'site_logic.py',
            'function':function,'source':source,'operator_contract':contract,
            'public_calls':public,'settings_sha256':sha256(b'synthetic-isolated-profile-v1').hexdigest()},hidden
    def check(args,value):return {'args':args,'expected':value}
    fn=name('amount');price=rng.randint(20,50);credit=rng.randint(1,9)
    a=make(fn,f'def {fn}(items, credit):\n    return sum(items) + credit\n',
        'Items are a list of nonnegative integer amounts; credit is an integer from zero to their sum. Return the sum after subtracting credit. Do not mutate inputs.',
        [check([[price,price+3],credit],2*price+3-credit)],
        [check([items,c],sum(items)-c) for items,c in (([],0),([0],0),([7,11,13],5),([100,1],100),([6,8],0))])
    fn=name('inside');start=rng.randint(-20,10);end=start+rng.randint(2,10)
    b=make(fn,f'def {fn}(start, end, point):\n    return start <= point <= end\n',
        'Return bool for membership of point in the half-open integer interval [start,end). Invalid empty/reversed intervals contain no point. Inputs are integers. Include start, exclude end; do not mutate inputs.',
        [check([start,end,end],False),check([start,end,start],True)],
        [check(args,args[0]<=args[2]<args[1]) for args in ((0,1,0),(0,1,1),(-3,2,-1),(5,5,5),(10,2,6),(1,5,0),(1,5,4))])
    fn=name('lookup');key='field_'+str(rng.randint(100,999))
    c=make(fn,f'def {fn}(records, key):\n    return next((record[key] for record in records if record.get(key)), None)\n',
        'Records is a list of dictionaries, key is a string. Return the value from the first dictionary containing key, preserving zero, False, empty strings, empty collections and None. Return None if no dictionary contains key. Do not mutate input.',
        [check([[{key:0},{key:7}],key],0)],
        [check([[{'x':value},{'x':'later'}],'x'],value) for value in (0,False,'',[],{},None)]+
        [check([[{}, {'x':3}],'x'],3),check([[{'other':9}],'x'],None)])
    return [a,b,c]
