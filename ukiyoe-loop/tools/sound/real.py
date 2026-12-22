"""本物の楽器の録音(samples/*.npz)を鳴らす。

録音を土台にし、撥が皮を打つ音・爪の音・息・腹に響く低音は instruments.py の計算の音をうすく重ねる。
すり、押し手、しゃくり、揺りは、録音の速さをなめらかに変えて作る。同じ音が続くときは、隣の高さの録音を
借りて毎回ちがう音にする(機械のくり返しに聞こえないように)。
"""
import numpy as np

import instruments as I
from instruments import ROOT, SR, T, fade, noise, rng, sweep

_z = {p.stem: np.load(p) for p in sorted((ROOT / "samples").glob("*.npz"))}
_c, _turn = {}, {}


def get(name, m):
    """録音を1音。出だしの無音を切り、大きさをそろえる"""
    if (name, m) not in _c:
        x = _z[name][str(m)].mean(1).astype(float)
        a = np.abs(x)
        i = np.flatnonzero(a > a.max() * (.08 if "shaku" not in name else .02))[0]
        x = x[max(0, i - int(.0008 * SR)):]
        _c[name, m] = x / (np.abs(x).max() + 1e-9)
    return _c[name, m]


def tune(name, m):
    """録音そのものの音程のずれ(比)。合わせて鳴らすために測っておく"""
    if (name, m, "t") not in _c:
        hz = 440 * 2 ** ((m - 69) / 12)
        s = get(name, m)[int(.2 * SR):int(.9 * SR)]
        F = np.abs(np.fft.rfft(s * np.hanning(len(s)), 1 << 18))
        w = np.fft.rfftfreq(1 << 18, 1 / SR)
        q = (w > hz * .975) & (w < hz * 1.025)
        _c[name, m, "t"] = float(np.clip(w[q][F[q].argmax()] / hz, .985, 1.015))
    return _c[name, m, "t"]


def read(x, pos):
    """なめらかな読み出し(4点の曲線補間)。終わりより先は無音"""
    i = pos.astype(int)
    u = pos - i
    p = np.concatenate([[0.], x, np.zeros(4)])
    i = np.minimum(i, len(x)) + 1
    a, b, c, d = p[i - 1], p[i], p[np.minimum(i + 1, len(p) - 1)], p[np.minimum(i + 2, len(p) - 1)]
    return b + .5 * u * (c - a + u * (2 * a - 5 * b + 4 * c - d + u * (3 * (b - c) + d - a)))


def note(name, f, dur, spread=1, lo=30, hi=96):
    """f = 高さの動き(1サンプルごと)"""
    m = 69 + 12 * np.log2(float(f[-1]) / 440)
    k = _turn[name] = _turn.get(name, 0) + 1
    m = int(np.clip(round(m) + (0, 1, -1)[k % 3] * spread, lo, hi))
    r = f / (440 * 2 ** ((m - 69) / 12) * tune(name, m))
    return read(get(name, m), np.concatenate([[0], np.cumsum(r)[:-1]]))


def soft(y, vel, f):
    """弱く弾いた音は、高い響きが少ない"""
    c = min(16000, f * 3 + 1500 + 13000 * np.clip(vel, 0, 1) ** 1.6)
    F = np.fft.rfft(y, len(y) + 2048)
    w = np.fft.rfftfreq(len(y) + 2048, 1 / SR)
    return np.fft.irfft(F / np.sqrt(1 + (w / c) ** 4))[:len(y)]


def koto(f, vel=.8, dur=4.0, bend=(), vib=0.):
    fc = I.curve(f, dur, bend, vib)
    y = note("MusyngKite_koto", fc, dur) + .55 * note("FluidR3_GM_koto", fc * 1.0006, dur)
    y = soft(y / (np.abs(y).max() + 1e-9), vel, f)
    t = T(dur)
    y = y + sweep(noise(len(t)) * np.exp(-t * 420), 3400, 1.2) * .22 * vel
    return fade(y * vel * 1.15, .0003, .3)


def shamisen(f, vel=.8, dur=1.6, bend=(), vib=0., down=True):
    fc = I.curve(f, dur, bend or [(0, .22), (.05, 0)], vib)
    y = note("FluidR3_GM_shamisen", fc, dur) + .30 * note("MusyngKite_shamisen", fc, dur)
    y = soft(y / (np.abs(y).max() + 1e-9), min(1, vel + .15), f)
    t = T(dur)
    k = 1. if down else .35
    skin = (np.sin(2 * np.pi * (300 + 90 * np.exp(-t * 60)) * t) * np.exp(-t * 48) * .55 + np.sin(2 * np.pi * 640 * t) * np.exp(-t * 80) * .25
            + sweep(noise(len(t)) * np.exp(-t * 210), 1900, .9) * .45) * k
    return fade((y * 1.15 + skin * (.25 + .45 * vel)) * vel * .85, .0004, .15)


def shaku(notes, vel=.7, tail=.3):
    """録音の尺八で、ひとつながりの節を吹く。音の変わり目は短く重ねてつなぐ"""
    n = int((sum(d for _, d, _, _ in notes) + tail) * SR) + 1
    out = np.zeros(n)
    x = int(.045 * SR)
    pos = 0
    for i, (hz, d, vib, scoop) in enumerate(notes):
        last = i == len(notes) - 1
        m = min(n - pos, int((d + (tail if last else .045)) * SR))
        t = np.arange(m) / SR
        v = vib * np.sin(2 * np.pi * (4.6 + .4 * np.sin(t)) * t) * np.clip((t - .5) / .6, 0, 1)
        f = hz * 2 ** ((v * .22 + scoop * np.exp(-t * 13)) / 12)
        y = note("FluidR3_GM_shakuhachi", f, d, 0) + .45 * note("MusyngKite_shakuhachi", f * 1.0008, d, 0)
        e = (.84 + .16 * np.sin(np.pi * np.clip(t / d, 0, 1))) * (1 + .10 * v)
        if i:
            e *= np.sin(np.pi / 2 * np.clip(np.arange(m) / x, 0, 1))
        r = int((tail if last else .045) * SR)
        e[-r:] *= np.cos(np.linspace(0, np.pi / 2, r)) ** (1.6 if last else 1)
        nz = noise(m) * (.10 + .55 * np.exp(-t * 22))
        y = y + (sweep(nz, f, 8) * 1.2 + sweep(nz, 3600, .8) * .16) * .5
        out[pos:pos + m] += y * e
        pos += int(d * SR)
    return fade(out / (np.abs(out).max() + 1e-9) * vel, .002, .05)


def _taiko(semi, vel, dur):
    """録音の太鼓。semi = 録音の高さをずらす量(低いほど大きな太鼓に聞こえる)"""
    t = T(dur)
    m = 45 + int(rng.integers(-2, 3))
    r = np.full(len(t), 2 ** ((semi - (m - 45)) / 12)) * (1 + .03 * vel * np.exp(-t * 10))
    p = np.concatenate([[0], np.cumsum(r)[:-1]])
    y = read(get("MusyngKite_taiko_drum", m), p) * .75 + read(get("FluidR3_GM_taiko_drum", m), p) * .75
    return soft(y, vel, 200)


_odaiko, _nagado = I.odaiko, I.nagado


def odaiko(vel=1., dur=3.6):
    y = _taiko(1, vel, dur) * 1.0 + .42 * _odaiko(1., dur)
    return fade(np.tanh(y * (.8 + .4 * vel)) * vel * .95, .0005, .4)


def nagado(vel=.8, dur=1.8):
    y = _taiko(7, vel, dur) * 1.0 + .35 * _nagado(1., dur)
    return fade(np.tanh(y * 1.1) * vel * .82, .0005, .2)
