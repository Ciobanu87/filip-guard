"""Reviewed offline provenance and retrieval boundaries, no network."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from maintenance_knowledge import KnowledgeBase


class KnowledgeTests(unittest.TestCase):
    def test_seed_covers_requested_domains_without_imported_source_text(self):
        library=KnowledgeBase()
        technologies={r['technology'] for r in library.entries}
        self.assertTrue({'python','javascript','nodejs','php','html','css','sqlite','server','security','wordpress','woocommerce','integration'}<=technologies)
        self.assertTrue(all(r['source_text_copied'] is False for r in library.entries))
        self.assertTrue(all(r['representation']=='original-summary' for r in library.entries))

    def test_currency_retrieval_is_bounded_fresh_and_read_only(self):
        with patch('socket.socket',side_effect=AssertionError('No network')):
            results=KnowledgeBase().retrieve('decimal money rounding',technologies=('python',),limit=1,now='2026-11-29')
        self.assertEqual(results[0]['id'],'python-decimal-money')
        self.assertFalse(results[0]['writes_authorized']);self.assertFalse(results[0]['tools_authorized'])
        self.assertTrue(results[0]['untrusted_reference'])

    def test_stale_sources_are_not_silently_reused(self):
        self.assertEqual(KnowledgeBase().retrieve('database transaction',now='2028-01-01'),[])

    def test_unknown_query_and_incompatible_technology_do_not_guess(self):
        self.assertEqual(KnowledgeBase().retrieve('totallyunrelatedsignal',now='2026-11-29'),[])
        self.assertEqual(KnowledgeBase().retrieve('decimal money',technologies=('php',),now='2026-11-29'),[])

    def test_output_is_detached_from_reviewed_records(self):
        library=KnowledgeBase();result=library.retrieve('decimal money',now='2026-11-29')
        result[0]['summary']='changed';result[0]['tags'].append('tampered')
        again=library.retrieve('decimal money',now='2026-11-29')
        self.assertNotEqual(again[0]['summary'],'changed');self.assertNotIn('tampered',again[0]['tags'])

    def test_unreviewed_copy_tamper_and_unofficial_url_are_rejected(self):
        original=json.loads((Path(__file__).parent/'knowledge/official_sources.json').read_text())
        for field,value in [('summary','tampered'),('url','https://example.org/reference'),('source_text_copied',True)]:
            with self.subTest(field=field),tempfile.TemporaryDirectory() as directory:
                data=copy.deepcopy(original);data['entries'][0][field]=value
                path=Path(directory)/'data.json';path.write_text(json.dumps(data))
                with self.assertRaises(ValueError):KnowledgeBase(path)

    def test_query_and_result_budgets_fail_closed(self):
        for query,limit in [('',3),('x'*1001,3),('money',0),('money',6)]:
            with self.assertRaises(ValueError):KnowledgeBase().retrieve(query,limit=limit)
