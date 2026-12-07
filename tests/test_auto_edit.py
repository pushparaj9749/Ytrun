"""Automatic editing must respect the 3-second rule after the exact frame plan, not just on
paper: transitions and xfade slack stretch a shot list by up to ten percent once it is fitted
to the narration, which is how episode 04's first render stopped on a 3.04 s shot."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

import render_long as RL  # noqa: E402
import render_short as RS  # noqa: E402


@pytest.mark.parametrize('dur', [20, 24.5, 29.9, 30.4, 37.3, 37.9, 46, 50.8, 60, 75, 90])
@pytest.mark.parametrize('nvideo', [0, 1, 3, 5])
def test_long_auto_shots_stay_under_three_seconds(dur, nvideo):
    RS.MAX_STILL = 3.0
    kinds = {f's{i}': 'video' if i < nvideo else 'image' for i in range(5)}
    shots = RL.auto_shots(dur, list(kinds), seed=3, kinds=kinds)
    durs = RS.fit_durations(shots, dur)
    nframes, _ = RS.frame_plan(shots, durs, dur)
    assert max(nframes) / RS.FPS <= RS.MAX_STILL + 1e-6
    # the edit must also vary: no three consecutive shots share length, move and transition
    triples = list(zip(shots, shots[1:], shots[2:]))
    assert not any(a['dur'] == b['dur'] == c['dur'] and a.get('move') == b.get('move') == c.get('move')
                   and a['x'] == b['x'] == c['x'] for a, b, c in triples)


@pytest.mark.parametrize('dur', [20, 30, 44, 55, 90])
def test_short_auto_shots_stay_under_three_seconds(dur):
    RS.MAX_STILL = 3.0
    slots = {f's{i}': {'status': 'ok', 'kind': 'video' if i == 0 else 'image'} for i in range(5)}
    shots = RS.auto_shots_short({'key': 'k', 'pool': list(slots)}, dur, slots)
    durs = RS.fit_durations(shots, dur)
    nframes, _ = RS.frame_plan(shots, durs, dur)
    assert max(nframes) / RS.FPS <= RS.MAX_STILL + 1e-6
    assert shots[0]['x'] == 'cut', 'the first frame is the hook: no transition into it'
    moving = sum(1 for s in shots[1:] if s['x'] != 'cut')
    assert moving <= len(shots) / 2, 'hard cuts dominate; effects need silence to matter'


def test_auto_shots_refuse_without_footage():
    with pytest.raises(RuntimeError):
        RS.auto_shots_short({'key': 'k', 'pool': ['missing']}, 30, {'missing': {'status': 'error'}})
