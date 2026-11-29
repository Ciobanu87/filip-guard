"""Trusted safety assessment, separate from model output and user approval.

Only disposable .test resources are admitted at this development stage.
This is not a production admission implementation or a downtime permission.
"""
from dataclasses import dataclass
from hashlib import sha256
from urllib.parse import urlsplit

@dataclass(frozen=True)
class SafetyAssessment:
    original_revision: str
    candidate_sha256: str
    isolated_tests_passed: bool
    regression_checks_passed: bool
    critical_workflows_preserved: bool
    recovery_feasible: bool
    impact: str
    outcome_known: bool


def enforce(original,candidate,assessment):
    if type(assessment) is not SafetyAssessment:
        raise PermissionError('Independent safety assessment required')
    if (assessment.original_revision!=original.revision or
            assessment.candidate_sha256!=sha256(candidate.encode()).hexdigest()):
        raise PermissionError('Safety assessment does not bind this change')
    flags=('isolated_tests_passed','regression_checks_passed',
           'critical_workflows_preserved','recovery_feasible','outcome_known')
    if any(getattr(assessment,key) is not True for key in flags):
        raise PermissionError('Insufficient independent safety evidence')
    if assessment.impact!='no-interruption':
        raise PermissionError('Continuity impact requires a separate authorized procedure')


def laboratory_only(original):
    host=urlsplit(original.origin).hostname or ''
    if not host.endswith('.test'):
        raise PermissionError('Real resource execution remains disabled')
