"""The original audio pack: every mood and effect exists, is well formed and is audible.

These are the sounds the renderer spends, so they are tested like any other asset: the right
files, 48 kHz stereo, no clipping, no NaN, and the effects actually move (a whoosh that does
not sweep is the hiss the owner rejected).
"""
import contextlib
import io
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

import make_audio  # noqa: E402


def load(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path)) as f:
        assert f.getnchannels() == 2, f'{path.name} is not stereo'
        assert f.getframerate() == 48_000, f'{path.name} is not 48 kHz'
        n = f.getnframes()
        a = np.frombuffer(f.readframes(n), dtype='<i2').astype(np.float32) / 32768
    return a.reshape(-1, 2), f.getframerate()


@pytest.fixture(scope='module')
def pack(tmp_path_factory):
    out = tmp_path_factory.mktemp('pack')
    with contextlib.redirect_stdout(io.StringIO()):
        make_audio.main(['--out', str(out), '--bed-seconds', '6'])
    return out


def test_pack_files_exist(pack):
    for m in make_audio.MOODS:
        assert (pack / f'bed-{m}.mp3').exists()
    for name in make_audio.EFFECTS:
        assert (pack / f'{name}.wav').exists()


def test_whoosh_sweeps_not_hiss(pack):
    x, sr = load(pack / 'whoosh.wav')
    mono = x.mean(axis=1)
    assert len(mono) / sr <= 0.6, 'the whoosh must be short, or every cut hisses'
    q = max(1, len(mono) // 4)
    cents = []
    for i in range(4):
        seg = mono[i * q:(i + 1) * q]
        rms = float(np.sqrt(np.mean(seg ** 2)))
        if rms < 0.001:
            continue
        spec = np.abs(np.fft.rfft(seg))
        cents.append(int((spec * np.fft.rfftfreq(len(seg), 1 / sr)).sum() / max(1e-9, spec.sum())))
    assert len(cents) >= 3 and cents[0] > 1.3 * cents[-1], f'no downward sweep: {cents}'


def test_effects_not_silent_or_clipping(pack):
    for name in make_audio.EFFECTS:
        x, _ = load(pack / f'{name}.wav')
        peak = float(np.abs(x).max())
        assert 0.05 < peak <= 0.96, f'{name} peak {peak:.2f}'
        assert np.isfinite(x).all(), f'{name} has NaN'


def test_reverb_tail_is_audible_and_clean():
    out = make_audio.reverb(np.full(48_000, 0.2, dtype=np.float32))
    assert out[:2400].max() > 0.03
    assert np.isfinite(out).all()
    assert out[2400:-2400].min() > 0.01, 'reverb lost the tail'


def test_beds_are_distinct_and_audible(pack):
    """Five moods that sound the same are one mood; decode the MP3s and compare."""
    import imageio_ffmpeg
    import subprocess
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    hashes, peaks = set(), []
    for m in make_audio.MOODS:
        wav = pack / f'bed-{m}-check.wav'
        subprocess.run([ff, '-v', 'error', '-y', '-i', str(pack / f'bed-{m}.mp3'), str(wav)], check=True)
        x, _ = load(wav)
        hashes.add(hash(x[4800:4800 + 96000, 0].tobytes()))
        peaks.append(float(np.abs(x).max()))
    assert len(hashes) == len(make_audio.MOODS), 'two moods produced identical audio'
    assert all(0.3 < p <= 0.96 for p in peaks), peaks
