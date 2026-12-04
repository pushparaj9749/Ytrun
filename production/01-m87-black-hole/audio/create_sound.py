"""Create original deterministic synthesis beds and SFX; no external samples.

Draft mix references, not a mastered soundtrack. Use with Python 3; optionally
encode the temporary WAVs with FFmpeg. No third-party audio is incorporated.
"""
import math
import random
import struct
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RATE = 24000


def output(name, seconds, sample):
    path = ROOT / name
    with wave.open(str(path), 'wb') as f:
        f.setparams((1, 2, RATE, 0, 'NONE', 'not compressed'))
        buffer = bytearray()
        for i in range(int(seconds * RATE)):
            t = i / RATE
            value = max(-1., min(1., sample(t, seconds)))
            buffer.extend(struct.pack('<h', int(value * 32767)))
            if len(buffer) >= 65536:
                f.writeframesraw(buffer); buffer.clear()
        f.writeframesraw(buffer)
    return path


def ambient(t, length):
    fade = min(1, t/3, (length-t)/3)
    chords = [(110, 130.81, 164.81), (98, 123.47, 146.83), (87.31, 110, 130.81), (98, 123.47, 146.83)]
    notes = chords[int(t//15) % len(chords)]
    slow = .60 + .25*math.sin(2*math.pi*.08*t)
    tones = sum(math.sin(2*math.pi*f*t + .12*math.sin(2*math.pi*.11*t)) for f in notes)/3
    low = math.sin(2*math.pi*55*t) * (.5 + .5*math.sin(2*math.pi*.11*t))
    return fade * (.13 * slow * tones + .055 * low)


def make_whoosh():
    random.seed(47)
    state = [0.0]
    def sound(t, length):
        state[0] = .92*state[0] + .08*random.uniform(-1,1)
        return state[0] * math.sin(math.pi*t/length) * .9
    return sound


def hit(t, length):
    return .35 * math.exp(-5*t) * math.sin(2*math.pi*(72*t - 18*t*t))


if __name__ == '__main__':
    for args in [('mystery-bed.wav', 60, ambient), ('whoosh.wav', 1.2, make_whoosh()), ('soft-impact.wav', 1.5, hit)]:
        print(output(*args))
