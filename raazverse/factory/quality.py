"""Gate evaluation, not an automated verifier of claims or licences."""
from .config import MANDATORY_GATES, publish_policy


def evaluate(settings, gate_results, script_score, environ=None):
    """All configured gates must be literal True. Missing/unknown is failure."""
    required = MANDATORY_GATES | set(settings['quality']['mandatory_gates'])
    failed = sorted(name for name in required if gate_results.get(name) is not True)
    threshold = settings['quality']['min_script_score']
    if type(script_score) not in (int, float) or not threshold <= script_score <= 100:
        failed.append('script_score')
    policy = publish_policy(settings, environ)
    return {'quality_passed': not failed, 'failed_gates': failed,
            'policy_eligible': policy['eligible'],
            'publishable': False,
            'reason': 'Publishing not implemented; policy and quality alone do not publish.'}
