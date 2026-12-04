"""Configuration loading and fail-closed publication policy."""
import json
import math
import os
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[2] / 'config' / 'settings.json'
MANDATORY_GATES = frozenset({'research_evidence', 'factual_accuracy', 'originality',
    'duplicate_detection', 'copyright_licensing', 'audio_video_integrity',
    'thumbnail_metadata', 'upload_recovery'})


def load_settings(path=DEFAULT):
    with open(path, encoding='utf-8') as f:
        settings = json.load(f)
    if not isinstance(settings, dict):
        raise ValueError('Settings must be an object')
    try:
        auto = settings['automation']
        if type(auto['testing_mode']) is not bool or type(auto['auto_publish']) is not bool:
            raise ValueError('automation flags must be booleans')
        if not isinstance(settings['channel']['name'], str) or not settings['channel']['name'].strip():
            raise ValueError('channel name required')
        for name in ('short', 'long'):
            fmt = settings['formats'][name]
            lo, hi = fmt['min_seconds'], fmt['max_seconds']
            if type(lo) is not int or type(hi) is not int or not 0 < lo <= hi:
                raise ValueError('invalid duration range')
        weights = settings['topic_scoring_weights']
        if not isinstance(weights, dict) or not weights or any(type(x) not in (int, float) or not math.isfinite(x) or x < 0 for x in weights.values()) or not math.isclose(sum(weights.values()), 1.0):
            raise ValueError('topic scoring weights must be non-negative and sum to 1')
        gates = settings['quality']['mandatory_gates']
        if not isinstance(gates, list) or any(not isinstance(x, str) for x in gates) or not MANDATORY_GATES.issubset(gates):
            raise ValueError('all baseline quality gates are mandatory')
        threshold = settings['quality']['min_script_score']
        if type(threshold) not in (int, float) or not math.isfinite(threshold) or not 0 <= threshold <= 100:
            raise ValueError('invalid score threshold')
        if type(settings['research']['min_independent_sources_per_important_claim']) is not int or settings['research']['min_independent_sources_per_important_claim'] < 2:
            raise ValueError('at least two independent sources required')
        for key in ('database_path', 'artifact_dir'):
            if not isinstance(settings['storage'][key], str) or not settings['storage'][key].strip():
                raise ValueError('storage paths required')
        if type(settings['retries']['max_attempts']) is not int or settings['retries']['max_attempts'] < 1:
            raise ValueError('max_attempts must be positive')
    except (KeyError, TypeError) as e:
        raise ValueError(f'missing or invalid settings: {e}') from e
    return settings


def publish_policy(settings, environ=None):
    """Return policy eligibility only; there is no upload implementation.

    AUTO_PUBLISH must be explicitly true, configuration must allow it, and
    testing must be disabled. Missing or malformed env values fail closed.
    """
    env = os.environ if environ is None else environ
    auto = settings['automation']
    enabled = (env.get('AUTO_PUBLISH', '').strip().lower() == 'true'
               and auto.get('auto_publish') is True and auto.get('testing_mode') is False)
    return {'eligible': enabled, 'reason': ('policy prerequisites met; publisher not implemented' if enabled else
            'publishing disabled: AUTO_PUBLISH, configuration, or testing mode blocks it')}
