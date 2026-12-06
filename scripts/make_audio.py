"""Original music beds and sound effects, synthesised from scratch.

Zero budget means no library music and no sample packs, so every bed here is additive and
subtractive synthesis in numpy: chord progressions, a bass line, an arpeggio, a soft kick
and hats, a pad and a shimmer, then a light reverb. Nothing is sampled from a third party,
which keeps the rights manifest trivially clean for every episode.

The point of the moods is that a bed is *music*, not a drone: each one has a tempo, a key,
a progression and a rhythmic pulse, so the edit can cut on the beat and duck under speech.

    python scripts/make_audio.py                 # every mood + every effect
    python scripts/make_audio.py --only tense    # one mood
    python scripts/make_audio.py --out production/04-xyz/audio

Outputs 48 kHz stereo WAV (and MP3 next to it when ffmpeg is available).
"""
from __future__ import annotations

import argparse
import math
import subprocess
import wave
from pathlib import Path

import numpy as np

SR = 48000
ROOT = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------- moods
# Semitone offsets are from the root midi note. `prog` is one chord per bar; each chord is
# written as scale degrees so a mood can be transposed by changing `root` alone.
MOODS = {
    'mystery': dict(bpm=74, root=45, bars=8, prog=[[0, 3, 7, 10], [-2, 3, 5, 10], [-4, 0, 3, 7], [-5, 2, 5, 9]],
                    kick=[1, 0, 0, 0, 0, 0, 1, 0], hat=0.10, arp=0.16, pad=0.30, bass=0.30, shimmer=0.10,
                    cutoff=1800, swing=0.0, comment='slow minor, suspended: the default bed'),
    'tense': dict(bpm=96, root=43, bars=8, prog=[[0, 3, 7, 10], [0, 3, 7, 10], [-1, 3, 6, 10], [-2, 2, 5, 8]],
                  kick=[1, 0, 0, 1, 0, 0, 1, 0], hat=0.16, arp=0.20, pad=0.22, bass=0.34, shimmer=0.06,
                  cutoff=2600, swing=0.06, comment='driving, for the reveal section'),
    'hope': dict(bpm=84, root=48, bars=8, prog=[[0, 4, 7, 11], [-3, 0, 4, 7], [-5, 2, 5, 9], [-1, 2, 7, 11]],
                 kick=[1, 0, 0, 0, 1, 0, 0, 0], hat=0.12, arp=0.18, pad=0.26, bass=0.26, shimmer=0.16,
                 cutoff=3200, swing=0.0, comment='major-ish and open, for the closing beat'),
    'dark': dict(bpm=62, root=41, bars=8, prog=[[0, 3, 7, 10], [-2, 1, 5, 8], [-4, 0, 3, 7], [-5, 2, 5, 8]],
                 kick=[1, 0, 0, 0, 0, 0, 0, 0], hat=0.06, arp=0.10, pad=0.34, bass=0.36, shimmer=0.04,
                 cutoff=1200, swing=0.0, comment='low and sparse, for the outage / danger beat'),
    'upbeat': dict(bpm=112, root=50, bars=8, prog=[[0, 4, 7, 11], [2, 5, 9, 12], [-3, 0, 4, 7], [-1, 2, 5, 9]],
                   kick=[1, 0, 1, 0, 1, 0, 1, 0], hat=0.18, arp=0.22, pad=0.18, bass=0.30, shimmer=0.12,
                   cutoff=3600, swing=0.08, comment='bright and quick, for a list or a montage'),
}


def hz(semi: float, root: int) -> float:
    return 440.0 * 2 ** ((root + semi - 69) / 12)


# ---------------------------------------------------------------- dsp helpers
def env_ar(n: int, attack: float, release: float, hold: float = 0.0) -> np.ndarray:
    """Linear attack, sustain, exponential release; lengths in seconds."""
    a = max(1, int(attack * SR))
    r = max(1, int(release * SR))
    e = np.ones(n, dtype=np.float32)
    a = min(a, n)
    e[:a] = np.linspace(0, 1, a, dtype=np.float32)
    if r < n:
        e[-r:] *= np.exp(-np.linspace(0, 6, r, dtype=np.float32))
    return e


def lowpass(x: np.ndarray, cutoff: float, order: int = 2) -> np.ndarray:
    """Zero-phase FFT low-pass with a smooth (Butterworth-like) rolloff."""
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    spec /= np.sqrt(1 + (f / max(1.0, cutoff)) ** (2 * order))
    return np.fft.irfft(spec, n=len(x)).astype(np.float32)


def highpass(x: np.ndarray, cutoff: float, order: int = 2) -> np.ndarray:
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    spec *= (f / max(1.0, cutoff)) ** order / np.sqrt(1 + (f / max(1.0, cutoff)) ** (2 * order))
    return np.fft.irfft(spec, n=len(x)).astype(np.float32)


def reverb(x: np.ndarray, mix: float = 0.22, decay: float = 0.6) -> np.ndarray:
    """Cheap Schroeder reverb: four parallel feedback combs plus one allpass.

    The combs run as a block recursion (y[i] += g * y[i-k] over k-sized blocks) so the whole
    bed stays vectorised instead of looping sample by sample.
    """
    out = np.zeros_like(x)
    for d, g in ((0.0297, decay), (0.0371, decay * 0.97), (0.0411, decay * 0.94), (0.0437, decay * 0.91)):
        k = max(1, int(d * SR))
        y = x.astype(np.float32, copy=True)
        for start in range(k, len(x), k):
            end = min(start + k, len(x))
            y[start:end] += g * y[start - k:end - k]
        out += y
    out /= 4.0
    k = max(1, int(0.005 * SR))
    ap = out.copy()
    ap[k:] -= 0.5 * out[:-k]
    ap[:-k] += 0.5 * out[k:]
    return (x * (1 - mix) + ap * mix).astype(np.float32)


def saw(freq: np.ndarray, harmonics: int = 8) -> np.ndarray:
    out = np.zeros_like(freq)
    for h in range(1, harmonics + 1):
        out += np.sin(freq * h * 2 * np.pi) / h
    return out


def pluck(freq: float, dur: float, bright: float = 0.5) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    x = np.zeros(n, dtype=np.float32)
    for h, a in ((1, 1.0), (2, bright * 0.5), (3, bright * 0.3), (4, bright * 0.18)):
        x += a * np.sin(2 * np.pi * freq * h * t)
    return x * np.exp(-t * (3.0 + 6.0 * (1 - bright)))


# ---------------------------------------------------------------- instruments
def kick(dur=0.34) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    f = 46 + 90 * np.exp(-t * 28)
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)).astype(np.float32)


def hat(dur=0.06) -> np.ndarray:
    rng = np.random.default_rng(7)
    x = rng.standard_normal(int(dur * SR)).astype(np.float32)
    x = highpass(x, 6000, 2)
    return x * np.exp(-np.arange(len(x), dtype=np.float32) / SR * 90)


def bed(mood: str, duration: float, seed: int = 3) -> np.ndarray:
    """A loopable stereo bed: pad, bass, arpeggio, kick and hats, then reverb."""
    m = MOODS[mood]
    rng = np.random.default_rng(seed)
    beat = 60.0 / m['bpm']
    bar = beat * 4
    total = int(duration * SR)
    n_bars = max(1, int(math.ceil(duration / bar)))
    L = np.zeros(total, dtype=np.float32)
    R = np.zeros(total, dtype=np.float32)

    def add(sig: np.ndarray, at: float, gain: float, pan: float = 0.0) -> None:
        i = int(at * SR)
        if i >= total:
            return
        seg = sig[:total - i]
        L[i:i + len(seg)] += seg * gain * math.sqrt(0.5 * (1 - pan))
        R[i:i + len(seg)] += seg * gain * math.sqrt(0.5 * (1 + pan))

    for b in range(n_bars):
        chord = m['prog'][b % len(m['prog'])]
        t0 = b * bar
        # pad: the whole chord, detuned, slow attack, filtered
        n = int(bar * SR)
        t = np.arange(n, dtype=np.float32) / SR
        pad = np.zeros(n, dtype=np.float32)
        for semi in chord:
            for det in (-0.06, 0.0, 0.07):
                f = hz(semi, m['root'] + 12)
                pad += saw((f * (1 + det / 12)) * t, 6) / 3
        pad = lowpass(pad / len(chord), m['cutoff']) * env_ar(n, 0.9, 1.2)
        add(pad, t0, m['pad'])
        # bass: root on the kick pattern, an octave below
        root = chord[0]
        for k, on in enumerate(m['kick']):
            if on:
                add(pluck(hz(root - 12, m['root']), beat * 1.6, 0.25), t0 + k * beat * 0.5, m['bass'])
                add(kick(), t0 + k * beat * 0.5, 0.85)
        # arpeggio: chord tones on eighth notes, ping-ponging between the speakers
        steps = int(bar / (beat * 0.5))
        for s in range(steps):
            if rng.random() < 0.22:
                continue
            semi = chord[(s + b) % len(chord)] + 12
            at = t0 + s * beat * 0.5 + rng.uniform(-m['swing'], m['swing']) * beat
            add(pluck(hz(semi, m['root']), beat * 0.9, 0.6), at, m['arp'], pan=(-0.6 if s % 2 else 0.6))
        # hats on the off-beats
        for s in range(1, steps, 2):
            add(hat(), t0 + s * beat * 0.5, m['hat'], pan=0.25)
        # shimmer: two high partials with a slow tremolo, wide in stereo
        sh = (np.sin(2 * np.pi * hz(chord[2] + 24, m['root']) * t) *
              (0.5 + 0.5 * np.sin(2 * np.pi * 0.13 * t + b))).astype(np.float32)
        add(sh, t0, m['shimmer'], pan=-0.8)
        add(sh, t0, m['shimmer'] * 0.8, pan=0.8)

    x = np.stack([reverb(L), reverb(R)], axis=1)
    x = x[:total]
    peak = float(np.max(np.abs(x))) or 1.0
    return (x / peak * 0.9).astype(np.float32)


# ---------------------------------------------------------------- effects
def whoosh(dur: float = 0.42, down: bool = True) -> np.ndarray:
    """A short swept band-pass noise: the classic transition air, not a rumble.

    A one-pole low-pass on white noise (what the old effect was) sounds like a long hiss
    because its band never moves. Here a resonant band sweeps from ~5 kHz down to ~500 Hz in
    under half a second and the amplitude envelope decays with it, so it reads as one
    discrete piece of air crossing the frame.
    """
    n = int(dur * SR)
    rng = np.random.default_rng(11)
    noise = rng.standard_normal(n).astype(np.float32)
    out = np.zeros(n, dtype=np.float32)
    band = np.zeros(n, dtype=np.float32)
    y1 = y2 = 0.0
    for i in range(n):
        u = i / max(1, n - 1)
        fc = (5200 - 4600 * u) if down else (500 + 4700 * u)
        w = 2 * math.pi * fc / SR
        # state-variable band-pass, updated per sample
        y1 += w * (noise[i] - y1 - w * y2)
        y2 += w * y1
        band[i] = y1 * 3.0
    e = np.exp(-np.linspace(0, 5.5, n, dtype=np.float32)) * np.minimum(1, np.linspace(0, 8, n))
    out = band * e
    pan = np.linspace(-0.7, 0.7, n, dtype=np.float32)
    L = out * np.sqrt(0.5 * (1 - pan))
    R = out * np.sqrt(0.5 * (1 + pan))
    st = np.stack([L, R], axis=1)
    peak = float(np.max(np.abs(st))) or 1.0
    return (st / peak * 0.9).astype(np.float32)


def impact(dur: float = 0.9) -> np.ndarray:
    """Sub boom with a short transient: the hit under a number reveal."""
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    f = 32 + 60 * np.exp(-t * 16)
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 4.2)
    rng = np.random.default_rng(5)
    click = highpass(rng.standard_normal(n).astype(np.float32), 900, 2) * np.exp(-t * 220) * 0.5
    body = np.sin(2 * np.pi * 180 * t) * np.exp(-t * 12) * 0.35
    x = (sub * 0.9 + click + body).astype(np.float32)
    st = np.stack([x, x], axis=1)
    return (st / (float(np.max(np.abs(st))) or 1.0) * 0.95).astype(np.float32)


def riser(dur: float = 2.6) -> np.ndarray:
    """Rising air plus a rising tone: the run-up into a reveal."""
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    u = t / dur
    rng = np.random.default_rng(9)
    noise = rng.standard_normal(n).astype(np.float32)
    band = np.zeros(n, dtype=np.float32)
    y1 = y2 = 0.0
    for i in range(n):
        fc = 300 + 5200 * (i / n) ** 1.6
        w = 2 * math.pi * fc / SR
        y1 += w * (noise[i] - y1 - w * y2)
        y2 += w * y1
        band[i] = y1 * 2.6
    f = 180 * 2 ** (u * 2.2)
    tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.35
    x = (band * u ** 1.4 + tone * u ** 2).astype(np.float32)
    st = np.stack([x, np.roll(x, 90)], axis=1)
    return (st / (float(np.max(np.abs(st))) or 1.0) * 0.92).astype(np.float32)


def ding(dur: float = 1.1) -> np.ndarray:
    """Bright inharmonic bell: marks a callout without a boom."""
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    x = np.zeros(n, dtype=np.float32)
    for ratio, a, d in ((1.0, 1.0, 2.4), (2.76, 0.5, 3.4), (5.4, 0.25, 4.6), (8.93, 0.12, 6.0)):
        x += a * np.sin(2 * np.pi * 880 * ratio * t) * np.exp(-t * d)
    st = np.stack([x, x * 0.92], axis=1)
    return (st / (float(np.max(np.abs(st))) or 1.0) * 0.8).astype(np.float32)


def swell(dur: float = 1.6) -> np.ndarray:
    """Reverse-cymbal swell: grows into a cut instead of sounding after it."""
    n = int(dur * SR)
    rng = np.random.default_rng(13)
    x = highpass(rng.standard_normal(n).astype(np.float32), 2500, 2)
    x *= np.linspace(0, 1, n, dtype=np.float32) ** 2.4
    st = np.stack([x, x], axis=1)
    return (st / (float(np.max(np.abs(st))) or 1.0) * 0.8).astype(np.float32)


def tick(dur: float = 0.05) -> np.ndarray:
    """A tiny click: the alternative to a whoosh on a hard cut."""
    n = int(dur * SR)
    rng = np.random.default_rng(3)
    x = highpass(rng.standard_normal(n).astype(np.float32), 3000, 2)
    x *= np.exp(-np.arange(n, dtype=np.float32) / SR * 320)
    st = np.stack([x, x], axis=1)
    return (st / (float(np.max(np.abs(st))) or 1.0) * 0.7).astype(np.float32)


# ---------------------------------------------------------------- output
EFFECTS = {
    'whoosh': whoosh,
    'whoosh-up': lambda: whoosh(down=False),
    'impact': impact,
    'riser': riser,
    'ding': ding,
    'swell': swell,
    'tick': tick,
}


def write_wav(path: Path, x: np.ndarray) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (np.clip(x, -1, 1) * 32767).astype('<i2')
    with wave.open(str(path), 'wb') as f:
        f.setparams((2, 2, SR, 0, 'NONE', 'not compressed'))
        f.writeframes(data.tobytes())
    return path


def to_mp3(wav: Path) -> Path | None:
    try:
        import imageio_ffmpeg
        ff = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001 - optional convenience only
        return None
    out = wav.with_suffix('.mp3')
    r = subprocess.run([ff, '-v', 'error', '-y', '-i', str(wav), '-b:a', '192k', str(out)],
                       capture_output=True, text=True)
    return out if r.returncode == 0 else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description='Synthesise the original music beds and effects.')
    ap.add_argument('--out', default=str(ROOT / 'audio'), help='output directory (default: audio/)')
    ap.add_argument('--bed-seconds', type=int, default=64, help='length of each bed in seconds')
    ap.add_argument('--only', default='', help='comma separated: moods and effects to rebuild')
    args = ap.parse_args(argv)

    only = {x.strip() for x in args.only.split(',') if x.strip()}
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    moods = [m for m in MOODS if not only or m in only]
    effects = [e for e in EFFECTS if not only or e in only]
    for mood in moods:
        wav = out / f'bed-{mood}.wav'
        write_wav(wav, bed(mood, args.bed_seconds))
        to_mp3(wav)
        wav.unlink()
        print(f'  bed-{mood}: {MOODS[mood]["comment"]} ({args.bed_seconds}s, {MOODS[mood]["bpm"]} bpm)')
    for name in effects:
        x = EFFECTS[name]()
        write_wav(out / f'{name}.wav', x)
        print(f'  {name}: {len(x) / SR:.2f}s')
    print(f'{len(moods) + len(effects)} files -> {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
