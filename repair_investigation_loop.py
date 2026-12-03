"""Bounded local investigation, evidence gathering and patch revision.

This orchestrator has no credential/model factory and grants no mutation
authority. The existing code-investigator response/evidence/hash contract is
reused. Trusted callbacks own reproduction and isolated evaluation. Independent
acceptance failures hold instead of exposing hidden expectations to the model.
Explicit local-model calls require trusted persistent admission; cloud calls remain disabled.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import math
import re
import time

from code_investigator import (CodeInvestigator, Evidence, InvestigationHeld,
                               InvestigationRequest, review_request, PrimaryReserveInvestigationExchange,
                               investigation_time_budget)


def _reference(kind,record):
    """Normalize trusted retrieval formats without promoting text to authority."""
    if type(record) is not dict:raise InvestigationHeld('Reference shape rejected')
    provenance={}
    if set(record)=={'id','summary'}:
        identifier,summary=record['id'],record['summary']
        provenance={'representation':'caller-reviewed-summary'}
    elif kind=='knowledge':
        from maintenance_knowledge import FIELDS,OFFICIAL_HOSTS
        from urllib.parse import urlsplit
        if (set(record)!=FIELDS|{'retrieval_score','untrusted_reference','writes_authorized','tools_authorized'}
                or record.get('untrusted_reference') is not True
                or record.get('writes_authorized') is not False
                or record.get('tools_authorized') is not False
                or record.get('source_text_copied') is not False
                or record.get('representation')!='original-summary'):
            raise InvestigationHeld('Reviewed knowledge reference required')
        url=urlsplit(record['url'])
        if (url.scheme!='https' or url.hostname not in OFFICIAL_HOSTS or url.username or url.password
                or url.port not in (None,443) or url.query or url.fragment
                or sha256(record['summary'].encode()).hexdigest()!=record['summary_sha256']):
            raise InvestigationHeld('Reference provenance rejected')
        identifier,summary=record['id'],record['summary']
        provenance={key:record[key] for key in ('url','reviewed_on','expires_on','summary_sha256','source_license')}
    elif kind=='memory':
        expected={'memory_id','technology','category','cause','conditions','lesson','reviewed',
                  'untrusted_reference','writes_authorized','requires_fresh_diagnosis','root_cause_verified'}
        failure_fields={'outcome','reuse_as_success_allowed'}
        if (set(record) not in (expected,expected|failure_fields)
                or (failure_fields<=set(record) and (record['outcome']!='validated-failure' or record['reuse_as_success_allowed'] is not False))
                or record['reviewed'] is not True
                or record['untrusted_reference'] is not True or record['writes_authorized'] is not False
                or record['requires_fresh_diagnosis'] is not True or record['root_cause_verified'] is not False):
            raise InvestigationHeld('Reviewed scoped memory reference required')
        identifier=record['memory_id'];summary=record['cause']+' '+record['lesson']
        provenance={key:record[key] for key in ('technology','category','conditions','reviewed','root_cause_verified')}
        if 'outcome' in record:
            provenance.update(outcome=record['outcome'],reuse_as_success_allowed=False)
    else:raise InvestigationHeld('Reference kind rejected')
    if (type(identifier) is not str or not re.fullmatch('[A-Za-z0-9_-]{1,96}',identifier)
            or type(summary) is not str or not 1<=len(summary.encode())<=1200):
        raise InvestigationHeld('Reference bounds rejected')
    text=json.dumps({'id':identifier,'summary':summary,'provenance':provenance},sort_keys=True)
    if len(text.encode())>2000:raise InvestigationHeld('Reference context too large')
    return identifier,text,provenance


@dataclass(frozen=True)
class Evaluation:
    passed: bool
    tests: int
    failed_checks: tuple = ()
    diagnostics: tuple = ()


def _identifier(value):
    if type(value) is not str or not re.fullmatch(r'[a-z][a-z0-9_-]{0,63}', value):
        raise InvestigationHeld('Bounded non-sensitive diagnostic identifier required')
    return value


def _evaluation(value):
    if (type(value) is not Evaluation or type(value.passed) is not bool
            or type(value.tests) is not int or not 1 <= value.tests <= 10000
            or type(value.failed_checks) is not tuple or len(value.failed_checks) > 8
            or type(value.diagnostics) is not tuple or len(value.diagnostics) > 4
            or (value.passed and (not value.tests or value.failed_checks or value.diagnostics))):
        raise InvestigationHeld('Trusted bounded evaluation report required')
    for item in value.failed_checks + value.diagnostics:
        _identifier(item)
    return {'passed': value.passed, 'tests': value.tests,
            'failed_checks': list(value.failed_checks),
            'diagnostics': list(value.diagnostics)}


def _detached(value):
    return json.loads(json.dumps(value, allow_nan=False))


class SimulationTranscriptProvider:
    """Captured simulation responses only; never a repair recipe or model claim.

    A transcript may demonstrate loop control, not general model intelligence.
    Product logic has no case-specific patch lookup. Real providers cannot be
    selected by an environment flag or supplied in this transcript.
    """
    name = 'simulation-transcript'
    model = 'captured-response-contract'
    simulation_only = True

    def __init__(self, responses):
        if type(responses) not in (list, tuple) or not 1 <= len(responses) <= 8:
            raise ValueError('Bounded response transcript required')
        if len(json.dumps(responses).encode()) > 128000:
            raise ValueError('Transcript exceeds simulation budget')
        self.responses = _detached(list(responses))
        self.calls = 0
        self.requests = []

    def generate(self, messages, schema, *, timeout, max_output_tokens):
        if self.calls >= len(self.responses):
            raise InvestigationHeld('Simulation transcript exhausted')
        self.requests.append(_detached(messages))
        result = _detached(self.responses[self.calls])
        self.calls += 1
        return result


class InvestigationLoop:
    """Provider-neutral local loop ending at a validated *proposal*.

    ``authorize(request)`` is required before and after every callback. Probes
    are trusted callables selected from an exact registry, never model commands.
    Knowledge/memory callbacks receive only a caller-selected bounded query and
    return reviewed summaries, not scripts. Retrieved text remains untrusted.
    This object is for one sequential run; no cross-tenant cache is created.
    """
    def __init__(self, provider, *, reproduce, probes, evaluate_candidate,
                 independent_acceptance, authorize, knowledge=None, memory=None,
                 max_model_calls=4, max_probe_calls=3, max_seconds=60,
                 clock=time.monotonic, local_inference_authorized=False,
                 call_admission=None, lab_profile=None, reviewed_exchange=None):
        if lab_profile is not None and not callable(lab_profile):
            raise InvestigationHeld('Trusted lab profile callback required')
        self.lab_profile = lab_profile
        # A trusted controller may supply already reviewed response data from
        # a separately admitted broker. This never creates a provider, obtains
        # a credential or grants network/write authority.
        self.reviewed_exchange = reviewed_exchange
        self.exchange_mode = reviewed_exchange is not None
        self.routed_mode = type(reviewed_exchange) is PrimaryReserveInvestigationExchange
        if self.routed_mode and not callable(lab_profile):
            raise InvestigationHeld('Measured matching lab profile required before routed inference')
        self.local_mode = local_inference_authorized is True
        if self.local_mode and not callable(lab_profile):
            raise InvestigationHeld('Measured matching lab profile required before local inference')
        if self.exchange_mode:
            if (provider is not None or not callable(reviewed_exchange)
                    or local_inference_authorized is not False or call_admission is not None
                    or max_model_calls>3 or max_probe_calls>2):
                raise InvestigationHeld('Separately admitted read-only comparison exchange required')
            self.investigator = None
        elif self.local_mode:
            from code_investigator import LocalInvestigationAdmission
            if type(call_admission) is not LocalInvestigationAdmission or call_admission.provider is not provider:
                raise InvestigationHeld('Existing shared-ledger local admission required')
            # Exact opt-in local adapter and trusted persistent admission only.
            self.investigator = CodeInvestigator(provider,
                local_inference_authorized=True, call_admission=call_admission)
        else:
            if (getattr(provider, 'simulation_only', None) is not True
                    or not callable(getattr(provider, 'generate', None))
                    or local_inference_authorized is not False or call_admission is not None):
                raise InvestigationHeld('Explicit simulation or authorized local inference required')
            self.investigator = CodeInvestigator(provider, fixture_provider=True)
        if (not all(callable(item) for item in (reproduce, evaluate_candidate,
                                               independent_acceptance, authorize, clock))
                or type(probes) is not dict or len(probes) > 8
                or any(not callable(callback) for callback in probes.values())
                or any(callback is not None and not callable(callback)
                       for callback in (knowledge, memory))):
            raise ValueError('Trusted callbacks and authorization required')
        for key in probes:
            _identifier(key)
        if (type(max_model_calls) is not int or not 1 <= max_model_calls <= 8
                or type(max_probe_calls) is not int or not 0 <= max_probe_calls <= 8
                or type(max_seconds) is not int or not 1 <= max_seconds <= (240 if self.exchange_mode else 120)):
            raise ValueError('Bounded simulation budgets required')
        self.provider = provider
        self.reproduce, self.probes = reproduce, dict(probes)
        self.evaluate, self.independent = evaluate_candidate, independent_acceptance
        self.authorize = authorize
        self.knowledge, self.memory = knowledge, memory
        self.max_calls, self.max_probes = max_model_calls, max_probe_calls
        self.max_seconds, self.clock = max_seconds, clock

    def run(self, request, *, context_query=''):
        report = {'status': 'held', 'reason': 'not-started', 'model_calls': 0,
                  'probe_calls': 0, 'candidate_evaluations': 0,
                  'schema_validated_candidates': 0, 'attempts': [],
                  'knowledge_contexts': 0, 'memory_contexts': 0,
                  'references': [],
                  'changes_applied': False, 'writes_authorized': False,
                  'requires_explicit_approval': True, 'root_cause_verified': False,
                  'inference_mode': ('guarded-primary-reserve-exchange' if self.routed_mode else
                                     'reviewed-comparison-exchange' if self.exchange_mode else
                                     'authorized-local-model' if self.local_mode else 'local-simulation'),
                  'fresh_inference_performed': False,
                  'autonomous_repair_demonstrated': False,
                  'external_provider_calls': 0}
        began = self.clock()
        profile_digest = None
        probe_results = {}  # Per-run evidence only; never shared across tenants.

        def guarded(function, *args):
            with investigation_time_budget(began+self.max_seconds, self.clock):
                return function(*args)
        evaluated_candidates = set()

        def checkpoint():
            nonlocal profile_digest
            if guarded(self.authorize, request) is not True:
                raise PermissionError('Investigation authorization unavailable')
            if self.lab_profile is not None:
                measured = guarded(self.lab_profile, request)
                if type(measured) is not str or not re.fullmatch('[0-9a-f]{64}',measured):
                    raise InvestigationHeld('Lab compatibility not demonstrated')
                if profile_digest is not None and measured != profile_digest:
                    raise InvestigationHeld('Lab profile changed during investigation')
                profile_digest = measured
            elapsed = self.clock() - began
            if not math.isfinite(elapsed) or not 0 <= elapsed < self.max_seconds:
                raise TimeoutError('Investigation time budget exhausted')

        def callback(function, *args):
            checkpoint()
            value = guarded(function, *args)
            checkpoint()
            return value

        def finish(status, reason, **extra):
            return _detached({**report, 'status': status, 'reason': reason, **extra})

        try:
            checkpoint()
            review_request(request)  # Reuse exact existing bounded input contract.
            if len(request.observations) > 6:
                return finish('held', 'initial-context-budget')
            if (type(context_query) is not str or len(context_query.encode()) > 512
                    or '\x00' in context_query):
                return finish('held', 'invalid-context-query')
            if set(request.probes) != set(self.probes):
                return finish('held', 'probe-registry-mismatch')
            dynamic = []
            if profile_digest is not None:
                dynamic.append(Evidence('lab_profile_1','trusted-lab-profile-digest',profile_digest))
            for kind, retrieve, limit in (('knowledge', self.knowledge, 2),
                                           ('memory', self.memory, 1)):
                if retrieve is None or not context_query:
                    continue
                records = callback(retrieve, context_query)
                if type(records) not in (list, tuple) or len(records) > 10:
                    return finish('held', 'retrieval-contract-invalid')
                for number, record in enumerate(records[:limit]):
                    identifier,text,provenance=_reference(kind,record)
                    dynamic.append(Evidence(kind + '_' + str(number),
                        kind + '-untrusted-reference', text))
                    report['references'].append({'kind':kind,'id':identifier,'provenance':provenance})
                    report[kind + '_contexts'] += 1
            baseline = _evaluation(callback(self.reproduce, request))
            report['baseline'] = baseline
            if baseline['passed']:
                return finish('no-reproduced-defect', 'baseline-already-passes')
            dynamic.append(Evidence('baseline_1', 'trusted-reproduction-summary',
                json.dumps(baseline, sort_keys=True)))
            investigator = self.investigator
            for number in range(self.max_calls):
                checkpoint()
                # Original evidence is never silently rewritten. Only bounded
                # recent gathered context is retained when the context grows.
                room = 12 - len(request.observations)
                current = InvestigationRequest(request.target_id, request.sources,
                    request.observations + tuple(dynamic[-room:]), dict(request.probes))
                current_envelope = review_request(current)
                report['model_calls'] += 1  # Reserve before an uncertain call.
                if self.exchange_mode:
                    # Revalidate the response independently at this boundary;
                    # callback self-assessments never certify cause or safety.
                    from code_investigator import validate_response
                    exchange = callback(self.reviewed_exchange, current)
                    if (type(exchange) is not dict or set(exchange)!={'request_sha256','response'}
                            or exchange['request_sha256']!=current_envelope['request_sha256']):
                        raise InvestigationHeld('Reviewed exchange binding rejected')
                    proposal = validate_response(current,exchange['response'],
                        request_sha256=current_envelope['request_sha256'])
                else:
                    proposal = callback(investigator.investigate, current)
                if self.local_mode:
                    report['fresh_inference_performed'] = True
                step = {'attempt': number + 1,
                        'request_sha256': current_envelope['request_sha256'],
                        'response_status': proposal['status']}
                report['attempts'].append(step)
                if proposal['status'] == 'abstain':
                    return finish('abstained', 'model-abstained')
                if proposal['status'] == 'needs_probe':
                    requested = proposal['requested_probes']
                    if report['probe_calls'] + len(requested) > self.max_probes:
                        return finish('exhausted', 'probe-budget')
                    for probe_id in requested:
                        report['probe_calls'] += 1
                        result = _evaluation(callback(self.probes[probe_id], request))
                        if probe_results.get(probe_id) == result:
                            return finish('held', 'probe-returned-no-new-evidence')
                        probe_results[probe_id] = result
                        dynamic.append(Evidence('probe_' + str(report['probe_calls']),
                            'trusted-probe-summary', json.dumps(result, sort_keys=True)))
                    continue
                report['schema_validated_candidates'] += 1
                patches = _detached(proposal['patches'])
                # Retry only on a different candidate or changed trusted probe results.
                # Sources and baseline are fixed for the run; generated feedback
                # changes the model request, not the evaluation inputs.
                evaluation_identity = sha256(json.dumps({
                    'patches': sorted(patches, key=lambda patch: patch['path']),
                    'probes': probe_results,
                }, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
                if evaluation_identity in evaluated_candidates:
                    return finish('held', 'candidate-already-evaluated')
                evaluated_candidates.add(evaluation_identity)
                report['candidate_evaluations'] += 1
                evaluation = _evaluation(callback(self.evaluate, request, _detached(patches)))
                step['candidate_evaluation'] = evaluation
                if not evaluation['passed']:
                    dynamic.append(Evidence('feedback_' + str(report['candidate_evaluations']),
                        'candidate-failure-summary', json.dumps(evaluation, sort_keys=True)))
                    continue
                independent = _evaluation(callback(self.independent, request, _detached(patches)))
                # Only counts/status are returned for held-out tests. Neither
                # check IDs nor expected data is fed back to the provider.
                step['independent_acceptance'] = {
                    'passed': independent['passed'], 'tests': independent['tests']}
                if not independent['passed']:
                    return finish('held', 'independent-acceptance-failed')
                checkpoint()
                return finish('accepted-proposal', 'isolated-checks-passed',
                    proposal=proposal, reviewed_request=current_envelope['request'],
                    independent_acceptance=step['independent_acceptance'])
            return finish('exhausted', 'model-call-budget')
        except PermissionError:
            return finish('held', 'authorization-unavailable')
        except TimeoutError:
            return finish('exhausted', 'time-budget')
        except InvestigationHeld as error:
            from code_investigator import CONTRACT_FAILURE_CODES
            if report['model_calls'] and getattr(error,'local_inference_completed',False) is True:
                report['fresh_inference_performed']=True
            code=getattr(error,'safe_code',None)
            extra={'contract_failure_code':code} if code in set(CONTRACT_FAILURE_CODES.values())|{'contract_invalid'} else {}
            return finish('held', 'input-or-response-contract-invalid',**extra)
        except Exception:
            # Never return raw provider/test/retrieval errors, secrets or traces.
            return finish('held', 'callback-failed-or-invalid')
