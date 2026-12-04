"""Credential-free candidate ranking; fixture data is never presented as live trends."""
from datetime import datetime, timezone
from difflib import SequenceMatcher
import json
import math
from .db import normalize_topic

WEIGHTS = {'viral_performance': .35, 'freshness': .25, 'audience_interest': .20,
           'niche_relevance': .15, 'production_feasibility': .05}


def parse_time(value):
    dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if dt.tzinfo is None:
        raise ValueError('published_at needs a timezone')
    return dt.astimezone(timezone.utc)


def near_duplicate(a, b, threshold=.88):
    return SequenceMatcher(None, normalize_topic(a), normalize_topic(b)).ratio() >= threshold


class FixtureProvider:
    """A JSON array of explicitly simulated records, with no network access."""
    label = 'fixture'
    def __init__(self, path):
        self.path = path
    def discover(self):
        with open(self.path, encoding='utf-8') as f:
            data = json.load(f)
        if not isinstance(data, list): raise ValueError('fixture must be a JSON array')
        return data


def rank(records, now, prior_titles=(), weights=None):
    """Score supplied candidate signals; no inferred virality without baseline data.

    Candidate ratings interest, relevance and feasibility are supplied 0..1 estimates,
    not viewer analytics. Insufficient baseline makes viral performance unknown and
    candidate ineligible rather than giving it an invented score.
    """
    if now.tzinfo is None: raise ValueError('now must include timezone')
    weights = WEIGHTS if weights is None else weights
    if set(weights) != set(WEIGHTS) or any(type(v) not in (float, int) or not math.isfinite(v) or v < 0 for v in weights.values()) or not math.isclose(sum(weights.values()), 1):
        raise ValueError('invalid trend scoring weights')
    ranked = []
    for record in records:
        title = record.get('title', '')
        published = parse_time(record['published_at'])
        days = (now - published).total_seconds() / 86400
        if days < 0 or days > 30: continue
        views = record.get('views')
        baseline = record.get('channel_baseline_views_per_day')
        sample = record.get('baseline_sample_size', 0)
        def valid(x): return type(x) in (int, float) and math.isfinite(x)
        if not valid(views) or views < 0: raise ValueError('views must be nonnegative')
        per_day = views / max(days, 1)
        sufficient = valid(baseline) and baseline > 0 and type(sample) is int and sample >= 3
        ratio = per_day / baseline if sufficient else None
        component = {'viral_performance': min(ratio / 3, 1) if ratio is not None else None,
                     'freshness': max(0.0, 1 - days / 30)}
        for key in ('audience_interest', 'niche_relevance', 'production_feasibility'):
            value = record.get(key)
            if not valid(value) or not 0 <= value <= 1: raise ValueError(f'{key} must be 0..1')
            component[key] = value
        duplicate = any(near_duplicate(title, previous) for previous in prior_titles)
        eligible = sufficient and not duplicate
        score = round(sum(component[k] * w for k, w in weights.items()) * 100, 2) if sufficient else None
        ranked.append({'title': title, 'video_id': record.get('video_id'), 'channel_name': record.get('channel_name'),
            'channel_id': record.get('channel_id'), 'video_url': record.get('video_url'),
            'published_at': record['published_at'], 'views': views, 'likes': record.get('likes'),
            'comments': record.get('comments'), 'duration_seconds': record.get('duration_seconds'),
            'views_per_day': round(per_day, 2), 'baseline_ratio': round(ratio, 2) if ratio is not None else None,
            'baseline_sample_size': sample, 'score': score, 'components': component,
            'eligible': eligible, 'duplicate': duplicate,
            'reason': 'insufficient channel baseline' if not sufficient else ('near duplicate' if duplicate else 'baseline and candidate signals available'),
            'source_type': record.get('source_type', 'fixture')})
    return sorted(ranked, key=lambda x: (not x['eligible'], -(x['score'] if x['score'] is not None else -1)))
