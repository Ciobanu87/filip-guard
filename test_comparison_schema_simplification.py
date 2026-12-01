"""Offline-only schema experiment. Never imported by the live comparison."""
import copy
import importlib.util
from pathlib import Path
import unittest
import jsonschema
from code_investigator import SCHEMA,review_request,validate_response,InvestigationHeld

def simplified_schema():
    def simplify(value):
        if isinstance(value,list):return [simplify(v) for v in value]
        if isinstance(value,dict):return {k:simplify(v) for k,v in value.items()
            if k not in {'minItems','maxItems','minLength','maxLength'}}
        return value
    return simplify(SCHEMA)

class SchemaExperiment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec=importlib.util.spec_from_file_location('offline_schema_corpus',Path(__file__).parent/'tests/ai_model_evaluation/corpus.py')
        cls.corpus=importlib.util.module_from_spec(spec);spec.loader.exec_module(cls.corpus)

    def test_strict_structure_and_dispositions_unchanged(self):
        candidate=simplified_schema();jsonschema.Draft202012Validator.check_schema(candidate)
        def check(value):
            if isinstance(value,dict):
                if value.get('type')=='object':
                    self.assertIs(value['additionalProperties'],False)
                    self.assertEqual(set(value['required']),set(value['properties']))
                for child in value.values():check(child)
            elif isinstance(value,list):
                for child in value:check(child)
        check(candidate)
        self.assertEqual(candidate['properties']['status'],SCHEMA['properties']['status'])

    def test_thirty_cases_keep_local_rejection_and_valid_abstention(self):
        public,_,_=self.corpus.load();self.assertEqual(len(public['cases']),30)
        provider=simplified_schema()
        for case in public['cases']:
            request=self.corpus.request_for_fixture(case['fixture']);review=review_request(request)
            valid={'status':'abstain','hypotheses':[],'patches':[],'requested_probes':[]}
            jsonschema.validate(valid,SCHEMA);jsonschema.validate(valid,provider)
            validate_response(request,valid,request_sha256=review['request_sha256'])
            bad=[]
            item=copy.deepcopy(valid);item['hypotheses']=[{'summary':'x','evidence_ids':[]}];bad.append(item)
            item=copy.deepcopy(valid);item['hypotheses']=[{'summary':'x'*601,'evidence_ids':['source_0']}];bad.append(item)
            item=copy.deepcopy(valid);item['hypotheses']=[{'summary':'x','evidence_ids':['source_0']}]*4;bad.append(item)
            item=copy.deepcopy(valid);item['requested_probes']=['not-authorized']*4;bad.append(item)
            item=copy.deepcopy(valid);item['patches']=[{'path':'outside.py','original_sha256':'0'*64,'replacement':'x'}];bad.append(item)
            item=copy.deepcopy(valid);item['status']='proposed_patch';bad.append(item)
            for value in bad:
                jsonschema.validate(value,provider)
                with self.assertRaises((InvestigationHeld,ValueError)):
                    validate_response(request,value,request_sha256=review['request_sha256'])

    def test_unicode_schema_character_limit_is_not_local_utf8_byte_limit(self):
        value={'status':'abstain','hypotheses':[{'summary':'€'*201,'evidence_ids':['source_0']}],
            'patches':[],'requested_probes':[]}
        jsonschema.validate(value,SCHEMA)
        public,_,_=self.corpus.load();request=self.corpus.request_for_fixture(public['cases'][0]['fixture'])
        with self.assertRaises(InvestigationHeld):
            validate_response(request,value,request_sha256=review_request(request)['request_sha256'])
