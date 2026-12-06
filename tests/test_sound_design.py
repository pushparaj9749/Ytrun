"""The sound-design policy: effects are spent where the picture moves, never on every cut.

The owner's complaint was that a whoosh on all 26 cuts of a 62-second Short is a continuous
hiss. These tests pin the fix so a later edit cannot quietly bring it back.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

import render_short as RS  # noqa: E402

REPORT = ROOT / 'production' / '03-voyager-light-day' / 'final' / 'render-report.json'
PLAN = ROOT / 'production' / '03-voyager-light-day' / 'shorts.json'


def test_every_transition_except_cut_has_an_effect():
    assert 'cut' not in RS.TRANSITION_SFX
    assert set(RS.TRANSITION_SFX) == set(RS.TRANSITIONS) - {'cut'}


def test_every_effect_used_by_a_transition_exists_in_the_pack():
    for kind in RS.TRANSITION_SFX.values():
        assert kind in RS.SFX_FILES, kind
    for kind in ('impact', 'riser', 'swell'):
        assert kind in RS.SFX_FILES, kind


def test_effects_are_varied_not_one_sound():
    assert len(set(RS.TRANSITION_SFX.values())) >= 4


def test_bed_is_selected_by_mood():
    assert 'mystery' in RS.BED_MOODS and len(RS.BED_MOODS) >= 4


@pytest.mark.skipif(not (REPORT.exists() and PLAN.exists()), reason='render report not present')
def test_rendered_short_does_not_whoosh_on_every_cut():
    report = json.loads(REPORT.read_text(encoding='utf-8'))['shorts'][0]
    plan = json.loads(PLAN.read_text(encoding='utf-8'))['shorts'][0]
    moving = sum(1 for sh in plan['shots'][1:] if sh.get('x', 'cut') != 'cut')
    sfx = report['sfx']
    whooshes = [e for e in sfx if e['kind'] in ('whoosh', 'whoosh-up')]
    # one air effect per moving transition at most; hard cuts carry none
    assert len(whooshes) <= moving, (len(whooshes), moving)
    assert len(whooshes) < len(plan['shots']) / 2, 'a whoosh on most cuts is a hiss again'
    # the opening grows into the first cut instead of starting with a hit
    assert sfx[0]['kind'] == 'swell' and sfx[0]['at'] < 1.0
    # every callout lands on an impact
    impacts = {e['at'] for e in sfx if e['kind'] == 'impact'}
    assert all(c['at'] in impacts for c in report['callouts'])
    assert report['max_still_s'] <= RS.MAX_STILL + 0.01
