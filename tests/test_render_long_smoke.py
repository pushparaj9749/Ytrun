"""End-to-end smoke test of the generic long-form renderer on a tiny synthetic episode.

It is slow (two scenes of real encoding), so it runs only when RAAZ_SMOKE=1 is set:

    RAAZ_SMOKE=1 python -m pytest tests/test_render_long_smoke.py -q

The episode is built in a temp directory: a sine-tone "narration" per scene, a testsrc
video and a generated image as the two footage slots, a two-scene script, callouts and a
planned riser. Nothing here touches a real episode.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

import render_long as RL  # noqa: E402
import render_short as RS  # noqa: E402

pytestmark = pytest.mark.skipif(os.environ.get('RAAZ_SMOKE') != '1', reason='set RAAZ_SMOKE=1 to run')

TEXTS = [
    'July 2024. Mars par ek rover ruk jaata hai. Uske saamne ek pathar hai, laal rang ka, '
    'aur us par chhote chhote kaale dhabbe. Scientists ne inhe cheetah ke dhabbe naam diya.',
    'Aaj tak Mars par mila sabse strong zindagi ka ishara isi pathar ke andar hai. '
    'Lekin thahriye, is kahani ka asli raaz pathar mein nahi, uske aas paas hai.',
]


def _ff():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


@pytest.fixture
def episode(tmp_path):
    ep = tmp_path / 'production' / '99-smoke'
    (ep / 'voice').mkdir(parents=True)
    (ep / 'broll').mkdir()
    ff = _ff()
    for i in range(2):
        subprocess.run([ff, '-v', 'error', '-y', '-f', 'lavfi', '-i', f'sine=frequency={200 + 40 * i}:duration=4.5',
                        '-q:a', '9', str(ep / 'voice' / f's0{i}.mp3')], check=True)
    vid = ep / 'broll' / 'test-video.mp4'
    subprocess.run([ff, '-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc=size=1280x720:rate=30',
                    '-t', '6', '-pix_fmt', 'yuv420p', str(vid)], check=True)
    from PIL import Image
    img = ep / 'broll' / 'test-image.png'
    Image.new('RGB', (1600, 900), (40, 60, 110)).save(img)
    (ep / 'broll' / 'manifest.json').write_text(json.dumps({'slots': [
        {'slot': 'rover-video', 'status': 'ok', 'kind': 'video', 'local_landscape': str(vid),
         'local_vertical': str(vid), 'credit': 'TEST FOOTAGE', 'nasa_id': 'test-1'},
        {'slot': 'rock-image', 'status': 'ok', 'kind': 'image', 'local_landscape': str(img),
         'local_vertical': str(img), 'credit': 'TEST IMAGE', 'nasa_id': 'test-2'},
    ]}), encoding='utf-8')
    script = '# smoke\n\n' + '\n\n'.join(
        f'## Scene {i + 1}\n\n[NARRATOR]\n{t}\n\n[NOTES]\nsmoke' for i, t in enumerate(TEXTS))
    (ep / 'script.md').write_text(script, encoding='utf-8')
    (ep / 'scenes.json').write_text(json.dumps({
        'episode': '99-smoke', 'mood': 'tense', 'tail_pad': 0.4, 'max_still': 3.0,
        'scenes': [
            {'n': 0, 'voice': 's00.mp3', 'heading': 'Cheeyava falls',
             'callouts': [{'text': 'CHEETAH KE DHABBE', 'at_text': 'cheetah ke dhabbe', 'dur': 1.5}]},
            {'n': 1, 'voice': 's01.mp3', 'heading': 'The real secret',
             'callouts': [], 'sfx': [{'kind': 'riser', 'at_text': 'asli raaz', 'lead': 1.2}]},
        ]}), encoding='utf-8')
    return ep


def test_long_renders_end_to_end(episode):
    plan = RL.load_scenes(episode)
    slots = RS.manifest_slots(episode)
    before = (RS.W, RS.H)
    result = RL.build_long(episode, plan, slots)
    assert (RS.W, RS.H) == before, 'the renderer must restore the portrait size it borrowed'
    out = ROOT / result['output']
    assert out.exists() and out.stat().st_size > 50_000
    expected = sum(s['dur'] for s in result['scenes'])
    assert abs(result['duration_s'] - expected) < 0.01
    info = subprocess.run([_ff(), '-hide_banner', '-i', str(out)], capture_output=True, text=True).stderr
    import re
    m = re.search(r'Duration: (\d+):(\d+):(\d+\.\d+)', info)
    dur = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    assert abs(dur - expected) < 0.35, (dur, expected)
    assert '1920x1080' in info
    assert result['captions'] == 'estimated' and result['mood'] == 'tense'
    assert result['max_still_s'] <= 3.0
    assert result['missing_slots'] == []
    assert result['callouts'] and result['callouts'][0]['at'] > 0
    kinds = [e['kind'] for e in result['sfx']]
    assert 'riser' in kinds and 'whoosh' in kinds and 'impact' in kinds
    assert (episode / 'final' / 'qc' / 'long-sheet.jpg').exists()
    # each scene's captions must be that scene's words, in scene order (a swapped index
    # once put scene two's text under scene one)
    ass = (episode / 'captions' / 'long-ESTIMATED.ass').read_text(encoding='utf-8').splitlines()
    cues = [ln.split(',', 9) for ln in ass if ln.startswith('Dialogue:')]
    scene1 = [c for c in cues if float(RS._parse_ts(c[1])) < result['scenes'][0]['dur']]
    scene2 = [c for c in cues if float(RS._parse_ts(c[1])) >= result['scenes'][0]['dur']]
    assert scene1 and all('July 2024' in c[9] or 'rover' in c[9] or 'dhabbe' in c[9] or 'pathar' in c[9]
                          or 'Scientists' in c[9] for c in scene1), [c[9] for c in scene1]
    assert scene2 and all(('Mars par mila' in c[9]) or ('raaz' in c[9]) or ('thahriye' in c[9]) or ('ishara' in c[9])
                          or ('kahani' in c[9]) or ('aas paas' in c[9]) for c in scene2), [c[9] for c in scene2]
    assert not list((episode / 'final' / '_long').glob('*.mp4')), 'intermediate scene files must be cleaned up'
