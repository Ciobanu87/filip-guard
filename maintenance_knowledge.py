"""Offline reviewed technical references; retrieved text is evidence, never authority.

Seed entries contain original short summaries, not mirrored documentation. A new
source requires explicit review, provenance, rights metadata and a freshness
window. Retrieval performs no network access or automatic content updates.
"""
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

OFFICIAL_HOSTS=frozenset(('docs.python.org','nodejs.org','www.php.net','www.sqlite.org',
    'developer.mozilla.org','developer.wordpress.org','developer.woocommerce.com',
    'nginx.org','cheatsheetseries.owasp.org','www.rfc-editor.org'))
FIELDS={'id','technology','tags','title','summary','url','reviewed_on','expires_on',
        'representation','source_text_copied','source_license','summary_sha256'}


def _tokens(text):return set(re.findall(r'[a-z0-9_-]{2,}',text.lower()))


class KnowledgeBase:
    def __init__(self,path=None):
        path=Path(path) if path is not None else Path(__file__).parent/'knowledge/official_sources.json'
        if path.is_symlink() or path.stat().st_size>256000:raise ValueError('Bounded reviewed knowledge file required')
        data=json.loads(path.read_text())
        if type(data) is not dict or set(data)!={'schema','entries'} or data['schema']!=1:
            raise ValueError('Knowledge schema rejected')
        if type(data['entries']) is not list or not 1<=len(data['entries'])<=200:
            raise ValueError('Knowledge size rejected')
        self.entries=[];seen=set()
        for record in data['entries']:
            if type(record) is not dict or set(record)!=FIELDS:raise ValueError('Knowledge fields rejected')
            if (type(record['id']) is not str or not re.fullmatch('[a-z][a-z0-9-]{2,63}',record['id'])
                or record['id'] in seen):raise ValueError('Unique knowledge identity required')
            seen.add(record['id'])
            for key,limit in (('technology',40),('title',160),('summary',1200),('url',500),('source_license',120)):
                if type(record[key]) is not str or not 1<=len(record[key])<=limit:raise ValueError('Bounded knowledge text required')
            url=urlsplit(record['url'])
            if (url.scheme!='https' or url.hostname not in OFFICIAL_HOSTS or url.username or url.password
                or url.port not in (None,443) or url.query or url.fragment):raise ValueError('Reviewed official source required')
            if (record['representation']!='original-summary' or record['source_text_copied'] is not False
                or sha256(record['summary'].encode()).hexdigest()!=record['summary_sha256']):
                raise ValueError('Original reviewed summary and digest required')
            if (type(record['tags']) is not list or not 1<=len(record['tags'])<=12
                or any(type(tag) is not str or not re.fullmatch('[a-z0-9_-]{2,40}',tag) for tag in record['tags'])):
                raise ValueError('Knowledge tags rejected')
            reviewed=date.fromisoformat(record['reviewed_on']);expires=date.fromisoformat(record['expires_on'])
            if not 1<=(expires-reviewed).days<=366:raise ValueError('Reviewed freshness window required')
            self.entries.append(json.loads(json.dumps(record)))

    def retrieve(self,query,*,technologies=(),limit=3,now=None):
        if (type(query) is not str or not 1<=len(query)<=1000 or type(limit) is not int or not 1<=limit<=5
            or not isinstance(technologies,(tuple,list)) or len(technologies)>8
            or any(type(t) is not str or len(t)>40 for t in technologies)):
            raise ValueError('Bounded knowledge query required')
        today=date.today() if now is None else date.fromisoformat(now) if type(now) is str else now
        words=_tokens(query);matches=[]
        for record in self.entries:
            if not date.fromisoformat(record['reviewed_on'])<=today<date.fromisoformat(record['expires_on']):continue
            if technologies and record['technology'] not in technologies:continue
            score=len(words&_tokens(' '.join([record['title'],record['summary'],*record['tags']])))
            if not score:continue
            matches.append((score,record['id'],record))
        matches.sort(key=lambda item:(-item[0],item[1]))
        return [{**json.loads(json.dumps(record)),'retrieval_score':score,
                 'untrusted_reference':True,'writes_authorized':False,'tools_authorized':False}
                for score,_,record in matches[:limit]]
