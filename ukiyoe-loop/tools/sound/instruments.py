"""和楽器と自然の音。録音に近づけるため、振動のしかたから計算する。

samples/(公開しない置き場)に本物の録音があるときは、弦・笛・太鼓はそちらを使う。
"""
import ctypes
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SR = 48000
_lib = ctypes.CDLL(str(ROOT / "work" / "bin" / "string.so"))
_d = ctypes.c_double
_p = np.ctypeslib.ndpointer(np.float64, flags="C")
_lib.pluck.argtypes = [_p, ctypes.c_int, _d, _p, _d, _d, _d, _d, _d, _d, ctypes.c_int]
_lib.body.argtypes = [_p, _p, ctypes.c_int, _d, _p, _p, _p, ctypes.c_int]
_lib.flute.argtypes = [_p, ctypes.c_int, _d, _p, _p, _p, ctypes.c_int]
_lib.sweep.argtypes = [_p, _p, ctypes.c_int, _d, _p, _p]
rng = np.random.default_rng(1831)


def T(dur):
    return np.arange(int(dur * SR)) / SR


def noise(n):
    return rng.standard_normal(n)


def fade(y, a=.002, b=.03):
    n, m = max(1, int(a * SR)), max(1, int(b * SR))
    y[:n] *= np.linspace(0, 1, n)
    y[-m:] *= np.linspace(1, 0, m) ** 2
    return y


def sweep(x, f, q):
    n = len(x)
    o = np.zeros(n)
    _lib.sweep(np.ascontiguousarray(x), o, n, SR, np.ascontiguousarray(np.broadcast_to(np.clip(f, 20, 20000), n) * 1.0), np.ascontiguousarray(np.broadcast_to(q, n) * 1.0))
    return o


def body(x, modes, dry):
    o = np.zeros(len(x))
    m = np.array(modes, float).T.copy()
    _lib.body(np.ascontiguousarray(x), o, len(x), SR, *[np.ascontiguousarray(v) for v in m], len(modes))
    return dry * x + o


def curve(f, dur, bend=(), vib=0., rate=5.2, start=.25):
    """高さの動き。bend は (秒, 半音) の列"""
    t = T(dur)
    s = np.zeros(len(t))
    if bend:
        bx, by = zip(*bend)
        s = np.interp(t, bx, by)
        k = np.hanning(int(.05 * SR))
        s = np.convolve(np.pad(s, len(k) // 2, "edge"), k / k.sum(), "valid")[:len(t)]
    if vib:
        s = s + vib * np.sin(2 * np.pi * rate * t) * np.clip((t - start) / .3, 0, 1)
    return f * 2 ** (s / 12)


def _pluck(f, pos, hard, t60, damp, buzz, stiff):
    y = np.zeros(len(f))
    _lib.pluck(y, len(f), SR, np.ascontiguousarray(f), pos, hard, t60, damp, buzz, stiff, int(rng.integers(1, 1 << 20)))
    return y


# 箏:桐の長い胴。やわらかく伸びる
KOTO = [(98, 9, .55), (176, 11, .60), (262, 13, .42), (392, 14, .40), (560, 15, .30), (840, 14, .24), (1270, 11, .20), (2100, 8, .16), (3600, 5, .12)]
# 三味線:皮を張った小さな胴。打つような出だし
SHAMI = [(215, 7, .50), (365, 8, .85), (545, 9, .65), (790, 9, .60), (1150, 8, .55), (1720, 7, .48), (2600, 6, .40), (4200, 4, .30)]


def koto(f, vel=.8, dur=4.0, bend=(), vib=0.):
    fc = curve(f, dur, bend, vib)
    t60 = np.clip(5.2 * (220 / f) ** .45, 1.6, 7)
    y = _pluck(fc, .13, .50 + .42 * vel, t60, .16, .10, .10) + .55 * _pluck(fc * 1.0009, .10, .4 + .4 * vel, t60 * 1.5, .20, 0, .10)
    y = body(y, KOTO, .55)
    t = T(dur)
    nail = sweep(noise(len(t)) * np.exp(-t * 420), 3400, 1.2) * .35 * vel          # 象牙の爪が弦を離れる音
    y = y / (np.abs(y).max() + 1e-9) + nail
    return fade(y * vel, .0005, .3)


def shamisen(f, vel=.8, dur=1.6, bend=(), vib=0., down=True):
    b = [(0, .22), (.05, 0)] if not bend else bend                                 # 撥で強く弾くと、出だしがわずかに高い
    fc = curve(f, dur, b, vib)
    t60 = np.clip(2.6 * (220 / f) ** .35, 1.1, 3.2)
    y = _pluck(fc, .09, .75 + .25 * vel, t60, .10, .55 + .5 * vel, .06) + .4 * _pluck(fc * .9993, .16, .8, t60 * .8, .15, .3, .06)
    y /= np.abs(y).max() + 1e-9
    y = body(y, SHAMI, .40)
    y /= np.abs(y).max() + 1e-9
    t = T(dur)
    k = 1. if down else .4
    skin = (np.sin(2 * np.pi * (300 + 90 * np.exp(-t * 60)) * t) * np.exp(-t * 48) * .55 + np.sin(2 * np.pi * 640 * t) * np.exp(-t * 80) * .25
            + sweep(noise(len(t)) * np.exp(-t * 210), 1900, .9) * .55 + noise(len(t)) * np.exp(-t * 1500) * .25) * k      # 撥が皮を打つ
    return fade((y + skin * (.45 + .55 * vel)) * vel * .8, .0004, .15)


def biwa(f, vel=.9, dur=3.0, bend=()):
    """琵琶。低い弦を大きな撥で打ちおろす、うなる音"""
    fc = curve(f, dur, bend or [(0, .35), (.08, 0)])
    y = _pluck(fc, .07, 1, 3.4, .20, 1.5, .08) + .5 * _pluck(fc * 1.002, .2, .9, 2.6, .26, 1.0, .08)
    y = body(y / (np.abs(y).max() + 1e-9), [(130, 8, .8), (240, 8, .7), (420, 8, .5), (900, 7, .4), (1900, 6, .35), (3300, 5, .3)], .5)
    t = T(dur)
    y = y / np.abs(y).max() + sweep(noise(len(t)) * np.exp(-t * 130), 1300, .8) * .8
    return fade(y * vel, .0004, .3)


def shaku(notes, vel=.7, tail=.25):
    """尺八のひとつながりの節。notes = [(高さ, 秒, 揺り, 入りのしゃくり半音), ...]"""
    f, p, a = [], [], []
    for i, (hz, d, vib, scoop) in enumerate(notes):
        t = T(d)
        v = vib * np.sin(2 * np.pi * (4.6 + .5 * np.sin(t)) * t) * np.clip((t - .35) / .5, 0, 1)
        f.append(hz * 2 ** ((v * .35 + scoop * np.exp(-t * 13)) / 12))
        att = 1 - np.exp(-t * (26 if i == 0 else 60))
        e = (.80 + .20 * np.exp(-t * 6)) * (1 + .10 * v) * (.82 + .18 * np.sin(np.pi * np.clip(t / d, 0, 1)))
        p.append(e * (att if i == 0 else .78 + .22 * att))
        a.append(.16 + .55 * np.exp(-t * 22) + .06 * np.abs(v))
    n = int(tail * SR)
    f.append(np.full(n, f[-1][-1]))
    p.append(p[-1][-1] * np.linspace(1, 0, n) ** 1.5)
    a.append(np.full(n, .3))
    f, p, a = map(np.concatenate, (f, p, a))
    k = np.hanning(int(.045 * SR))
    f = np.convolve(np.pad(f, len(k) // 2, "edge"), k / k.sum(), "valid")[:len(p)]
    t = np.arange(len(p)) / SR
    ph = 2 * np.pi * np.cumsum(f) / SR
    # 息の量で倍音が増える。管の中の息の音は、鳴っている高さのまわりに集まる
    y = np.zeros(len(p))
    for h, g, pw in ((1, 1, 1), (2, .42, 1.6), (3, .20, 2.2), (4, .07, 2.8), (5, .045, 3.2), (6, .02, 3.6)):
        y += g * p ** pw * np.sin(h * ph + .3 * h * np.sin(2 * np.pi * .7 * t))
    nz = noise(len(p))
    br = sweep(nz * p * a, f * 1.0, 9) * 1.5 + sweep(nz * p * a, f * 2.0, 7) * .9 + sweep(nz * p * a, 3600, .8) * .20
    y = y * (1 + .05 * sweep(noise(len(p)), 14, .7)) + br * 1.1
    return fade(y / np.abs(y).max() * vel, .004, .05)


MODES = [(1, 1, 1), (1.593, .72, 1.5), (2.135, .50, 2.1), (2.295, .42, 2.3), (2.653, .32, 2.9), (2.917, .26, 3.4), (3.155, .20, 3.9), (3.5, .15, 4.6), (3.598, .14, 4.9), (4.06, .10, 6), (4.6, .07, 7.5)]


def drum(f0, vel, dur, decay, glide, edge=.3, slap=.5):
    """皮の響き。強く打つほど、音が高い所から落ち、高い響きが増える"""
    t = T(dur)
    y = np.zeros(len(t))
    g = 1 + glide * vel * np.exp(-t * 9) + .5 * glide * vel * np.exp(-t * 45)
    for r, a, dk in MODES:
        a = a * (edge + (1 - edge) * vel) ** (r - 1) * rng.uniform(.75, 1.25)
        for df, s in ((1, .7), (1 + rng.uniform(.002, .008), .3)):                  # 表と裏の皮がわずかにずれて、うなる
            y += s * a * np.sin(2 * np.pi * np.cumsum(f0 * r * df * g) / SR + rng.uniform(0, .5)) * np.exp(-decay * dk * t)
    n = noise(len(t))
    y += slap * vel * (sweep(n * np.exp(-t * 70), 420, .7) * 1.4 + sweep(n * np.exp(-t * 190), 1500, .7) * .8)
    return y * np.minimum(1, t * 1500)


def odaiko(vel=1., dur=3.6):
    """大太鼓。腹にくる低い鳴りと、木の胴の響き"""
    t = T(dur)
    y = drum(rng.uniform(63, 65), vel, dur, 1.55, .20, .25, .55)
    y += 1.0 * np.sin(2 * np.pi * np.cumsum(41 + 26 * np.exp(-t * 16)) / SR) * np.exp(-t * 2.4)
    y = np.tanh(y * (.75 + .9 * vel)) / .9                                          # 強打のひずみが、小さなスピーカーでも「ドン」と聞こえる芯になる
    y = body(y, [(148, 8, .60), (236, 9, .60), (331, 10, .42), (520, 9, .22)], .80)
    y += vel * .55 * sweep(noise(len(t)) * np.exp(-t * 48), 260, .9)
    return fade(y * vel / 1.35, .0006, .4)


def nagado(vel=.8, dur=1.8):
    """中くらいの長胴太鼓"""
    y = np.tanh(drum(rng.uniform(96, 99), vel, dur, 3.4, .16, .35, .7) * 1.3)
    return fade(body(y, [(210, 9, .3), (410, 10, .2)], .85) * vel / 1.2, .0005, .2)


def shime(vel=.7, dur=.55):
    """締太鼓。固く締めた皮の、甲高い「テン」"""
    t = T(dur)
    y = drum(rng.uniform(338, 344), vel, dur, 15, .05, .5, .9) + sweep(noise(len(t)) * np.exp(-t * 90), 3000, .8) * .35 * vel
    return fade(y * vel * .36, .0003, .1)


def wood(vel, fs, dk, click=.5, dur=.35):
    t = T(dur)
    y = sum(a * np.sin(2 * np.pi * f * rng.uniform(.995, 1.005) * t) * np.exp(-t * d * dk) for f, a, d in fs)
    y += click * sweep(noise(len(t)) * np.exp(-t * 700), 4200, .7)
    return fade(y * vel, .0002, .05)


def ka(vel=.7):
    return .42 * wood(vel, [(790, .8, 60), (1240, 1, 75), (1980, .7, 95), (3100, .4, 130), (4700, .2, 170)], 1.)


def ki(vel=.8):
    """拍子木。樫の木どうしを打つ、澄んだ「チョン」"""
    return .5 * wood(vel, [(1480, .5, 22), (2210, 1, 26), (2236, .6, 24), (3890, .55, 42), (5720, .3, 60)], 1., .6, .6)


def tsuke(vel=.8):
    """付け打ち。見得に合わせ、板を木で打つ「バタッ」"""
    t = T(.3)
    return fade((.5 * wood(vel, [(520, .9, 55), (905, 1, 62), (1430, .7, 80), (2500, .5, 110)], 1., 1.2, .3) + .4 * vel * sweep(noise(len(t)) * np.exp(-t * 120), 700, .8)), .0002, .05)


def rin(f=1180, vel=.4, dur=5.):
    """おりん。澄んで長く残る"""
    t = T(dur)
    y = sum(a * np.sin(2 * np.pi * f * r * t + p) * np.exp(-t * d) * (1 + .25 * np.sin(2 * np.pi * b * t)) for r, a, d, b, p in
            ((1, 1, .7, 1.3, 0), (1.003, .6, .8, 0, 1), (2.71, .55, 1.5, 2.1, .4), (5.15, .28, 3.2, 0, 2), (8.2, .12, 6, 0, 1)))
    return fade(y * vel * .4, .0015, .8)


def bonsho(vel=.6, dur=9.):
    """遠くの寺の鐘。うなりながら消える"""
    t = T(dur)
    y = sum(a * np.sin(2 * np.pi * f * t + p) * np.exp(-t * d) * (1 + .35 * np.sin(2 * np.pi * b * t + p)) for f, a, d, b, p in
            ((83, .8, .28, .55, 0), (166, 1, .35, .8, 1), (199, .5, .6, 1.1, 2), (249, .45, .8, 0, .5), (333, .5, 1.0, 1.4, 1.5), (446, .25, 1.6, 0, 3), (612, .2, 2.4, 0, 2), (880, .1, 4, 0, 1)))
    y += sweep(noise(len(t)) * np.exp(-t * 30), 260, .8) * .8
    return fade(y * vel * .4, .004, 2.)


def kane(vel=.5):
    """当り鉦の「チキ」"""
    t = T(.5)
    y = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in ((1870, .6, 18), (2930, 1, 22), (4410, .8, 30), (6120, .5, 45), (7900, .3, 60)))
    return fade(y * vel * .28, .0003, .1)


# ───────── 自然と、手しごとの音 ─────────
def env(dur, pts):
    x, y = zip(*pts)
    return np.interp(T(dur), x, y)


def lowpass(x, f, q=.7):
    """帯域を引いて、低い側だけを残す"""
    n = len(x)
    F = np.fft.rfft(x, 2 * n)
    w = np.fft.rfftfreq(2 * n, 1 / SR)
    return np.fft.irfft(F / np.sqrt(1 + (w / f) ** 4), 2 * n)[:n]


def wave_crash(dur=6., vel=1.):
    """波が巻いて、崩れ、泡になって引いていく"""
    t = T(dur)
    n = len(t)
    a = noise(n)
    hit = .02
    boom = lowpass(noise(n), 95) * np.exp(-t * 1.9) * np.minimum(1, t / .03) * 7.0
    boom += np.sin(2 * np.pi * np.cumsum(34 + 30 * np.exp(-t * 7)) / SR) * np.exp(-t * 2.6) * 1.1
    roar = sweep(a, 260 + 900 * np.exp(-t * 1.6), .55) * np.exp(-t * 1.05) * np.minimum(1, t / hit) * 1.6
    spray = sweep(noise(n), 2600 + 3200 * np.exp(-t * .8), .5) * (np.exp(-t * 1.5) * .75 + .20 * np.exp(-((t - 1.7) / 1.1) ** 2)) * np.minimum(1, t / .05)
    # 泡:細かい破裂の集まり
    m = (rng.random(n) < (.010 * np.exp(-((t - 1.3) / 1.3) ** 2) + .002 * np.exp(-t * .4))) * rng.exponential(1, n)
    fizz = sweep(m, 4200, 1.4) * 1.2 + sweep(m, 7600, 1.2) * .7
    slow = 1 + .25 * lowpass(noise(n), 5) / (np.std(lowpass(noise(n), 5)) + 1e-9)
    return fade((boom + (roar + spray) * np.clip(slow, .3, 2) + fizz * .5) * vel * .30, .004, 1.2)


def wave_swell(dur, vel=1.):
    """波が沖からせり上がる。だんだん低く重く、最後に高く"""
    t = T(dur)
    u = t / dur
    y = sweep(noise(len(t)), 150 + 420 * u ** 2 + 60 * np.sin(t * 2.1), .7) * u ** 1.6 * 1.7 + sweep(noise(len(t)), 900 + 3400 * u ** 3, .6) * u ** 3.2 * .8 + lowpass(noise(len(t)), 80) * u * 4
    return fade(y * vel * .28, .2, .06)


def sea(dur, vel=.3, slow=.11):
    t = T(dur)
    s = .55 + .45 * np.sin(2 * np.pi * slow * t + 1) * np.sin(2 * np.pi * slow * .37 * t + 2)
    y = sweep(noise(len(t)), 340 + 260 * s, .5) * s + sweep(noise(len(t)), 2200, .5) * s ** 3 * .35
    return fade(y * vel * .3, .8, .8)


def wind(dur, vel=.5, gusts=(), low=300, high=900):
    """風。突風のところで高くうなり、木の枝がひゅうと鳴る"""
    t = T(dur)
    n = len(t)
    s = lowpass(noise(n), .8)
    s = s / (np.std(s) + 1e-9) * .18 + .45
    for at, w, g in gusts:
        s = s + g * np.exp(-((t - at) / w) ** 2)
    s = np.clip(s, .05, 1.8)
    y = sweep(noise(n), low + (high - low) * s, .9) * s ** 1.5 + sweep(noise(n), 1.7 * (low + (high - low) * s) + 200, 11) * s ** 2.4 * .42 + lowpass(noise(n), 160) * s * 1.6
    rust = sweep(noise(n), 5200, .6) * np.clip(s - .5, 0, 2) ** 1.6 * (.6 + .4 * lowpass(noise(n), 22) / .02 * .02) * .34      # 草がざわめく
    return fade((y + rust) * vel * .34, .5, .7)


def rain(dur, vel=.5, heavy=.6):
    """雨。細かい雨音の上に、近くの粒が橋や笠を打つ"""
    t = T(dur)
    n = len(t)
    y = sweep(noise(n), 6200, .35) * .30 + sweep(noise(n), 1500, .4) * .22 * heavy + lowpass(noise(n), 300) * .5 * heavy
    k = int(dur * (90 + 260 * heavy))
    for f, q, g in ((1500, 9, 1.), (2600, 8, .9), (4200, 6, .8), (780, 11, .9)):
        m = np.zeros(n)
        m[rng.integers(0, n, k // 3)] = rng.exponential(1, k // 3) * rng.choice([-1, 1], k // 3)
        y += sweep(m, f * (1 + .3 * lowpass(noise(n), 3) * 8), q) * g * 3.2
    return fade(y * vel * .30, .4, .6)


def thunder(dur=7., vel=1., near=1.):
    """雷。近いと裂ける音が先に来て、あとから腹に響く"""
    t = T(dur)
    n = len(t)
    y = np.zeros(n)
    if near > .3:
        for _ in range(int(16 * near)):                                             # 空を裂く、いくつもの破裂
            at = rng.exponential(.10)
            e = np.where(t < at, 0, np.exp(-(t - at) * rng.uniform(26, 80)))
            y += sweep(noise(n) * e, rng.uniform(900, 4200), .7) * rng.uniform(.3, 1) * near * 1.1
        y += noise(n) * np.exp(-t * 55) * .9 * near
    roll = np.zeros(n)
    for _ in range(10):
        at, w = rng.uniform(.0, dur * .5), rng.uniform(.15, .7)
        roll += rng.uniform(.3, 1) * np.where(t < at, np.exp(-((t - at) / .07) ** 2), np.exp(-(t - at) / w))
    roll = roll * np.exp(-t * .5) + np.exp(-t * 1.4) * 1.3 * near
    y += lowpass(noise(n), 110) * roll * 6.5 + sweep(noise(n), 210, .6) * roll * .9 * (.4 + near)
    y += np.sin(2 * np.pi * np.cumsum(30 + 22 * np.exp(-t * 3)) / SR) * np.exp(-t * 1.5) * near * 1.2
    return fade(np.tanh(y * .8) * vel * .62, .002, 1.5)


def brush(dur, vel=.6, dry=.6):
    """太い筆が紙を走る「ザッ、シャーッ」"""
    t = T(dur)
    u = t / dur
    n = len(t)
    fib = np.abs(sweep(noise(n), 85 + 120 * np.sin(np.pi * u), 1.2))                 # 紙の目に毛がひっかかる
    y = sweep(noise(n), 900 + 2600 * np.sin(np.pi * u ** .7) + 1500 * dry * u, .8) * np.sin(np.pi * np.clip(u, 0, 1) ** .55) ** 1.2 * (.45 + 1.6 * fib)
    y += sweep(noise(n), 6000, .6) * dry * u ** 1.5 * (1 - u) * 2.2 * (.3 + 1.6 * fib)
    y += lowpass(noise(n), 260) * np.exp(-t * 16) * 5
    return fade(y * vel * .55, .006, .05)


def paper(vel=.5, dur=.5):
    """紙がひるがえる「パラッ」"""
    t = T(dur)
    n = len(t)
    m = np.zeros(n)
    k = 26
    at = np.sort(rng.beta(1.3, 2.4, k)) * dur * .9
    m[(at * SR).astype(int)] = rng.exponential(1, k) * np.exp(-at * 4)
    y = sweep(m, 2300, 1.1) * 5 + sweep(m, 4900, 1.) * 4 + sweep(noise(n), 3300, .7) * np.exp(-((t - .12) / .11) ** 2) * .5
    return fade(y * vel * .35, .002, .05)


def baren(dur=.42, vel=.5):
    """ばれんで紙をこする「シュッ、シュッ」"""
    t = T(dur)
    u = t / dur
    y = sweep(noise(len(t)), 1500 + 1300 * np.sin(np.pi * u), 1.1) * np.sin(np.pi * u) ** 1.5 * (1 + .35 * np.sin(2 * np.pi * 46 * t))
    return fade(y * vel * .42, .01, .04)


def stamp(vel=.9):
    """版木に紙が当たる、重い「トン」"""
    t = T(.7)
    y = np.sin(2 * np.pi * np.cumsum(86 + 70 * np.exp(-t * 40)) / SR) * np.exp(-t * 11) + .6 * np.sin(2 * np.pi * 233 * t) * np.exp(-t * 30) + .4 * np.sin(2 * np.pi * 517 * t) * np.exp(-t * 55)
    y += sweep(noise(len(t)) * np.exp(-t * 85), 900, .7) * .9
    return fade(y * vel * .6, .0006, .1)


def gate(dur=1.6, vel=.8):
    """重い木戸が敷居をすべる「ゴロゴロ」と、わずかなきしみ"""
    t = T(dur)
    u = t / dur
    n = len(t)
    sp = np.sin(np.pi * np.clip(u, 0, 1) ** .8)
    ph = np.cumsum(9 + 26 * sp) / SR
    knock = np.maximum(0, np.sin(2 * np.pi * ph)) ** 14
    y = lowpass(noise(n), 210) * (1.5 + 5 * knock) * sp * 1.7 + sweep(noise(n), 620, .8) * sp * (.18 + .9 * knock)
    ck = np.maximum(0, np.sin(2 * np.pi * np.cumsum(54 + 34 * u + 9 * np.sin(t * 7)) / SR)) ** 20
    y += sweep(ck, 940 + 260 * u, 9) * np.exp(-((u - .25) / .2) ** 2) * 1.6
    return fade(y * vel * .42, .03, .10)


def thud(vel=.8):
    """木戸が柱に当たって止まる"""
    t = T(.6)
    y = np.sin(2 * np.pi * np.cumsum(74 + 50 * np.exp(-t * 30)) / SR) * np.exp(-t * 13) + sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in ((172, .7, 22), (318, .5, 30), (540, .35, 45), (905, .2, 60)))
    return fade((y + sweep(noise(len(t)) * np.exp(-t * 60), 800, .7) * .7) * vel * .55, .0005, .1)


def step_snow(vel=.4):
    """雪を踏む「ギュッ」"""
    t = T(.34)
    n = len(t)
    e = np.exp(-((t - .06) / .035) ** 2) + .7 * np.exp(-((t - .17) / .05) ** 2)
    g = (rng.random(n) < .05) * rng.exponential(1, n)
    return fade((sweep(g, 1900, 1.6) * 1.5 + sweep(g, 3600, 1.2) + sweep(noise(n), 700, .8) * .3) * e * vel * .5, .004, .05)


def geta(vel=.4):
    """橋板を歩く足音"""
    f = rng.uniform(.9, 1.1)
    return .5 * wood(vel, [(205 * f, 1, 34), (410 * f, .7, 44), (690 * f, .5, 60), (1220 * f, .25, 90)], 1., .25, .3)


def lap(vel=.4):
    """舟べりをたたく小さな水音"""
    t = T(.7)
    y = np.zeros(len(t))
    for _ in range(rng.integers(3, 6)):
        at, f = rng.uniform(0, .35), rng.uniform(380, 950)
        d = np.maximum(t - at, 0)
        y += np.where(t < at, 0, np.sin(2 * np.pi * np.cumsum(f * (1 + 1.6 * d)) / SR) * np.exp(-d * 26) * np.minimum(1, d * 300)) * rng.uniform(.3, 1)
    y += sweep(noise(len(t)), 700, .8) * np.exp(-((t - .15) / .12) ** 2) * .6
    return fade(y * vel * .4, .01, .1)


def suzumushi(dur, vel=.2):
    """鈴虫。秋の夜の「リーン、リーン」"""
    t = T(dur)
    y = np.zeros(len(t))
    for f0, per, ph, g in ((4080, 1.55, .0, 1.), (4270, 1.72, .6, .6), (3890, 1.9, 1.1, .4)):
        u = ((t + ph) % per) / per
        e = np.clip(u / .12, 0, 1) * np.clip((.74 - u) / .25, 0, 1)
        tr = .5 + .5 * np.sin(2 * np.pi * 27 * t + ph)
        y += g * np.sin(2 * np.pi * f0 * t + .5 * np.sin(2 * np.pi * 27 * t)) * e * tr ** 1.6
    return fade(y * vel * .12, .4, .5)


def shimmer(dur=1.6, vel=.4):
    """金の粉が散る、細かなきらめき"""
    t = T(dur)
    y = np.zeros(len(t))
    for _ in range(46):
        at, f = dur * rng.beta(1.2, 2.4) * .8, rng.uniform(3200, 9800)
        d = np.maximum(t - at, 0)
        y += np.where(t < at, 0, np.sin(2 * np.pi * f * d) * np.exp(-d * rng.uniform(9, 30)) * np.minimum(1, d * 700)) * rng.exponential(.5)
    return fade(y * vel * .10, .002, .2)


def voice(name, vel=.9):
    """人の掛け声(sounds/ に置いてある声)"""
    p = ROOT / "sounds" / f"kakegoe-{name}.wav"
    if not p.exists():
        return np.zeros(10)
    with wave.open(str(p)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16) / 32768
        r = w.getframerate()
    n = int(len(x) * SR / r)
    return np.interp(np.arange(n) * r / SR, np.arange(len(x)), x) * vel
