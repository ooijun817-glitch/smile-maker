"""映像にぴったり合う、くり返し用の音楽と効果音を作る。

    python3 tools/make_music.py [出力.wav]

- 物差しは映像と同じ「拍」(1拍=28コマ=0.4667秒、1周=224拍)。カメラの寄り、見得、版の一打、扉、稲妻、
  波の崩れる瞬間と、音の一打が同じ拍に乗る(拍の位置は tools/render/director.py と対になっている)
- 楽器と自然の音は tools/sound/instruments.py
- 終わりにはみ出した音は始まりへ回し込み、残響も「輪」としてかけるので、つなぎ目が分からない
"""
import json
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent / "sound"))
import instruments as I  # noqa: E402
from instruments import SR, T, lowpass, rng  # noqa: E402

if any((Path(__file__).resolve().parents[1] / "samples").glob("*.npz")) and "--synth" not in sys.argv:      # 本物の録音があれば、そちらで弾く
    import real
    I.koto, I.shamisen, I.shaku, I.odaiko, I.nagado = real.koto, real.shamisen, real.shaku, real.odaiko, real.nagado

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "ios" / "HokusaiLoop" / "hokusai-music.wav"
SC = json.loads((ROOT / "tools" / "render" / "scenes.json").read_text())
B = SC["beat"] / SC["fps"]                        # 1拍の秒数
L = round(SC["total"] / SC["fps"] * SR)
BUS = {k: np.zeros((2, L), np.float32) for k in ("drum", "string", "wind", "fx", "bed", "voice")}
MIYAKO, YO = (0, 1, 5, 7, 8), (0, 2, 5, 7, 9)     # 都節(かげりのある音階)と、陽音階(明るい音階)


def hz(d, scale=MIYAKO, root=146.83):
    o, s = divmod(d, 5)
    return root * 2 ** (o + scale[s] / 12)


def put(bus, y, beat, pan=0., g=1.):
    """y を beat 拍目から置く。1周を越えた分は始まりへ回す"""
    i = round(beat * B * SR) % L
    a = np.float32(g * np.cos((pan + 1) * np.pi / 4) * 1.414)
    b = np.float32(g * np.sin((pan + 1) * np.pi / 4) * 1.414)
    y = y.astype(np.float32)
    while len(y):
        n = min(len(y), L - i)
        BUS[bus][0, i:i + n] += y[:n] * a
        BUS[bus][1, i:i + n] += y[:n] * b
        y, i = y[n:], 0


def wide(bus, f, beat, g=1.):
    """左右で少し違う音を鳴らし、広がりを出す"""
    put(bus, f(), beat, -.85, g * .7)
    put(bus, f(), beat, .85, g * .7)


_cache = {}


def hit(name, vel):
    """同じ打楽器でも、一打ごとに少しずつ違う音にする"""
    q = round(np.clip(vel, .1, 1.2) * 8) / 8
    k = (name, q, int(rng.integers(4)))
    if k not in _cache:
        _cache[k] = getattr(I, name)(q)
    return _cache[k]


KIT = {"O": ("odaiko", 1., 0), "o": ("odaiko", .55, 0), "N": ("nagado", .9, -.25), "n": ("nagado", .5, -.25), "X": ("shime", .85, .3), "x": ("shime", .42, .3),
       "K": ("ka", .8, -.4), "k": ("ka", .45, -.4), "C": ("kane", .7, .5), "c": ("kane", .4, .5)}


def pat(a, b, p, vel=1., swell=0., step=.25):
    """a〜b 拍を、16分音符ごとの文字で打つ。| は区切り(読みやすさのため)"""
    p = p.replace("|", "").replace(" ", "")
    n = round((b - a) / step)
    for i in range(n):
        for ch in p[i % len(p)]:
            if ch in KIT:
                nm, v, pan = KIT[ch]
                v *= vel * (1 + swell * i / max(1, n - 1)) * (1.06 if i % 4 == 0 else .92) * rng.uniform(.93, 1.05)
                put("drum", hit(nm, v), a + i * step + rng.normal(0, .004), pan)


def roll(a, b, v0, v1, name="nagado", start=.5, end=.125, pan=.3):
    """だんだん速く、強く"""
    t, i = a, 0
    while t < b - .02:
        u = (t - a) / (b - a)
        put("drum", hit(name, v0 + (v1 - v0) * u ** 1.3), t, pan * (1 if i % 2 else -1))
        t += start * (end / start) ** u
        i += 1


def koto(a, notes, step=.5, vel=.6, scale=MIYAKO, grow=0., pan=-.25, dur=3.6):
    """箏の節。None は休み、(段, 半音) は押し手、(段, 段, …) の三つ以上は和音"""
    for i, d in enumerate(notes):
        if d is None:
            continue
        v = vel * (1 + grow * i / len(notes)) * rng.uniform(.9, 1.06) * (1.05 if i % 2 == 0 else .92)
        t = a + i * step + rng.normal(0, .010)
        if isinstance(d, tuple) and len(d) == 2:
            put("string", I.koto(hz(d[0], scale), v, dur, [(0, 0), (.16, 0), (.34, d[1]), (1.2, d[1]), (1.6, 0)], .12), t, pan)
        elif isinstance(d, tuple):
            for j, e in enumerate(d):
                put("string", I.koto(hz(e, scale), v * .8, dur), t + j * .035, pan + .06 * j)
        else:
            put("string", I.koto(hz(d, scale), v, dur), t, pan + .02 * (d - 8))


def gliss(a, d0, d1, dur=1., vel=.5, scale=MIYAKO):
    """箏を端からさらさらと掻き上げる(下げる)"""
    ds = list(range(d0, d1 + (1 if d1 > d0 else -1), 1 if d1 > d0 else -1))
    for i, d in enumerate(ds):
        u = i / (len(ds) - 1)
        put("string", I.koto(hz(d, scale), vel * (.6 + .5 * u), 3.), a + dur * u ** .8, -.6 + 1.0 * u)


def sham(a, notes, step=.25, vel=.7, scale=MIYAKO, grow=0., pan=.18):
    """三味線の節。強い拍は撥を打ちおろし、裏はすくう。('s', 段, 半音) はすり"""
    for i, d in enumerate(notes):
        if d is None:
            continue
        v = vel * (1 + grow * i / len(notes)) * rng.uniform(.9, 1.06) * (1.06 if i % 4 == 0 else .88)
        t = a + i * step + rng.normal(0, .005)
        if isinstance(d, tuple) and d[0] == "s":
            put("string", I.shamisen(hz(d[1], scale), v, 1.8, [(0, .2), (.10, 0), (.28, d[2]), (.6, d[2])], .1), t, pan)
        elif isinstance(d, tuple):
            for j, e in enumerate(d):
                put("string", I.shamisen(hz(e, scale), v * .85, 1.8), t + j * .02, pan)
        else:
            put("string", I.shamisen(hz(d, scale), v, 1.4, down=i % 2 == 0), t, pan)


def shaku(a, notes, vel=.5, scale=MIYAKO, pan=.05):
    """尺八。notes = [(段, 拍, 揺り, しゃくり)]"""
    put("wind", I.shaku([(hz(d, scale), n * B, vib, sc) for d, n, vib, sc in notes], vel), a, pan)


def biwa(a, d, vel=.8, dur=3.2):
    put("string", I.biwa(hz(d), vel, dur), a, -.1)


def big(a, vel=1.):
    """大きな一打:大太鼓を重ねる"""
    put("drum", hit("odaiko", vel), a, -.12)
    put("drum", hit("odaiko", vel * .9), a + .012, .12)
    put("drum", hit("nagado", vel * .8), a, 0)


def bari(a, vel=1.):
    """見得:付け打ちの「バーッ、タ、リ」"""
    put("drum", I.tsuke(vel), a, .45, 1.1)
    put("drum", I.tsuke(vel * .8), a + .16, .45, 1.1)
    big(a, vel)


def crack(a, vel, sec=1.6):
    """近い雷の、空気が裂ける「バリバリッ」。小さなスピーカーでも聞こえる高さの芯"""
    for p in (-.6, .6):
        t = T(sec)
        tear = np.repeat(rng.uniform(.15, 1., int(sec * 70) + 2), SR // 70)[:len(t)]
        y = I.noise(len(t)) * tear * (np.exp(-t * 3.2) + 1.4 * np.exp(-t * 26))
        put("fx", I.fade(I.sweep(y, 700 + 1700 * np.exp(-t * 5), .6) * vel * .9, .0005, .3), a, p)


# ════════ 0〜8 大波:崩れ落ちる ════════
wide("fx", lambda: I.wave_crash(6.5, 1.25), 0)
big(0, 1.15); biwa(0, -5, 1.); koto(0, [(5, 7, 10, 12)], vel=.95); sham(0, [(0, 5)], vel=1.)
pat(1, 8, "O..x K.x. o.x. K.xx", .9)
pat(4, 8, "...c .... .... ..c.", .7)
sham(2, [5, 5, 7, 8, 7, 5, 7, 5, 8, 10, 8, 7, 8, 7, 5, None, 10, 10, 12, 13, 12, 10, 8, 10], .25, .72)
koto(4, [15, None, 14, 12, 13, None, 12, 10], .5, .6)
# ════════ 8〜20 波が立ち上がり(12拍で砕け)、赤富士へ ════════
wide("fx", lambda: I.wave_swell(4.2 * B, 1.1), 7.9)
pat(8, 11.5, "O.x.K.x.o.x.KKxx", .85, .25)
sham(8, [5, 5, 7, 5, 8, 7, 8, 10, 8, 10, 12, 10, 13, 12, 13, 15], .25, .66, grow=.45)
put("voice", I.voice("yoo", .8), 9.2, -.1)
wide("fx", lambda: I.wave_crash(5.5, 1.15), 12); big(12, 1.1); big(14, .8); koto(12, [(5, 8, 12, 15)], vel=.9); biwa(12, -5, .9)
put("voice", I.voice("ha1", .85), 12.05, .1, 1.4)
pat(12.5, 20, "..xx K.x. o.xc K.x. O..x K.x. o.x. K...", .82, -.35)
koto(14, [16, 15, 13, 12, 10, 8, 7, 5], .25, .6)
sham(16, [10, 8, 7, 8, 5, None, 7, 8, 10, None, 8, None, 7, None, None, None], .25, .55, grow=-.3)
# ════════ 20〜28 赤富士:夏の夜明け ════════
big(20, .8); put("fx", I.rin(1174.7, .45), 20, .2); koto(20, [(5, 10, 12, 14)], vel=.7, scale=YO)
shaku(20.5, [(10, 2., .5, -1.6), (12, 1., .2, 0), (14, 2.5, .8, 0), (12, .5, 0, 0), (10, 1.4, .6, 0)], .52, YO)
koto(21, [None, 7, 9, 10, None, 12, 10, 9, None, 7, 9, 12, None, 14], .5, .42, YO)
# 20拍で藍一色の夜になり、22.6拍から頂に朝日が当たって、すそ野まで下りる
put("fx", I.bonsho(.75), 20, -.15); put("fx", I.brush(1.5 * B, .45, .5), 19.5, 0, 1.1)
pat(20, 23, ".... .... n... .... .... ....", .5)
gliss(22.4, 3, 20, 1.7, .40, YO); wide("fx", lambda: I.shimmer(3.2, 1.1), 22.8); put("fx", I.rin(880, .5, 6.), 23, .1)
roll(22.5, 23.9, .15, .6, "nagado", .5, .125); big(24, .9); koto(24, [(5, 7, 10, 12, 14)], vel=.85, scale=YO); biwa(24, -5, .6)
koto(24.5, [14, 15, 17, 19, 17, 19, 20], .5, .5, YO, grow=.4)
pat(24.25, 28, "..x o..x ..xx O.x. n.xx O.x. nxxx", .78, .3)
wide("fx", lambda: I.shimmer(2.4, .7), 25.6)
put("bed", I.wind(9 * B, .30), 19.3, 0)
# ════════ 28〜40 山が鳳凰に変わる(33拍で翼を広げる) ════════
pat(28, 32, "O.x.n.x.o.xxn.xx", .72, .45); koto(28, [5, 7, 8, 10, 12, 13, 15, 17], .5, .5, grow=.7)
sham(30, [5, 7, 8, 10, 8, 10, 12, 13, 12, 13, 15, 17], .25, .55, grow=.7)
wide("fx", lambda: I.wind(3.2, .9, [(1.3, .5, 1.1)], 260, 1200), 30.6, 1.2)
put("fx", I.paper(.9, .7), 32.8, -.5); put("fx", I.paper(.9, .6), 33.2, .5)
big(33, 1.05); gliss(32.4, 5, 24, 1.1, .55); wide("fx", lambda: I.shimmer(2.6, .8), 33.1); put("voice", I.voice("iyaa", .75), 32.7, .1)
pat(33.5, 40, "..xx KKx. o.xc KKx. O.xx K.x. o.x. K.xx", .85)
sham(34, [15, 13, 15, 12, 13, 10, 12, 10, 8, 10, 12, 13, 12, 10, 8, 10, ("s", 12, 1), None, 10, 8, 7, 8, 10, None], .25, .66)
# ════════ 40〜48 鳳凰(42拍で灯りが落ち、羽の目がひとつずつ光る) ════════
big(40, .9); koto(40, [19, 17, 15, 14], .25, .6); sham(41, [12, 10, 8, 7], .25, .6)
put("fx", I.thunder(4., .45, 0), 41.8, 0); big(42, 1.1); biwa(42, -10, 1., 5.); wide("fx", lambda: I.shimmer(3., 1.8), 42.0); put("fx", I.rin(587.3, .8, 6.), 42, 0); koto(42, [(0, 5, 10)], vel=.9)
put("fx", I.brush(1.3 * B, .5, .9), 42.0, 0)
for j, d in enumerate((12, 13, 15, 17, 18, 20, 22, 23, 25)):                       # 羽の目:43拍から半拍ごと
    put("fx", I.rin(hz(d), .30 + .02 * j, 3.5), 43 + j * .5, (-.6, .1, .6, -.3, .3, -.5, .5, 0, .2)[j])
    put("string", I.koto(hz(d), .45, 3.), 43 + j * .5, -.2)
pat(43, 48, "O... .... n... .... o... .... n... ..n.", .7)
shaku(44, [(7, 1.5, .3, -1.), (8, .5, 0, 0), (7, 2., .9, 0)], .40)
for b, v in ((38.5, .7), (40, .9), (41, .7)):                                     # 羽ばたき
    wide("fx", lambda: I.wind(1.1, v, [(.35, .16, 1.3)], 180, 900), b - .55, 1.3); put("fx", I.paper(v * .6, .4), b, .4)
# ════════ 48〜60 目へ吸い込まれ(52〜55)、写楽の顔へ(56) ════════
wide("fx", lambda: I.shimmer(2., .8), 48.3); biwa(48, -5, .8)
pat(48, 51, "o...x...o...x.x.", .6, .3)
roll(51, 55.6, .35, 1.05, "nagado", .5, .11); roll(52.5, 55.6, .3, .9, "shime", .5, .125, .5)
sham(51, [0, None, 0, None, 1, None, 0, None, 5, None, 5, 6, 5, 6, 7, 6, 8, 8, 9], .25, .55, grow=.8)
put("fx", I.wave_swell(3.9 * B, .75), 51.7, 0); wide("fx", lambda: I.wind(2.2 * B, .9, [(1.7 * B, .30, 1.4)], 200, 1900), 53.6, 1.2)
wide("fx", lambda: I.wind(1.0, .7, [(.35, .13, 1.3)], 300, 1500), 58.45, 1.1); wide("fx", lambda: I.wind(1.0, .7, [(.35, .13, 1.3)], 300, 1700), 62.3, 1.1)      # 手もとへ、顔へ、視線が走る
big(56, 1.15); put("drum", I.ki(1.), 56, .3); biwa(56, -5, 1., 4.); koto(56, [(2, 5, 8, 11)], vel=.9); sham(56, [(1, 5, 8)], vel=1.)
put("drum", I.ki(.7), 57.5, .3); put("drum", I.ki(.55), 58.25, .3); put("drum", I.ki(.45), 58.75, .3); put("drum", I.ki(.35), 59.1, .3); put("drum", I.ki(.3), 59.4, .3)
# ════════ 60〜72 写楽の見得(64・66・68) ════════
big(60, .85); put("voice", I.voice("iyaa", .9), 62.0, -.1)                  # 見得への溜め
sham(60.5, [("s", 7, 1), None, None, None, 5, None, 7, 8, None, 7, 5, None], .25, .7)
pat(60, 63.5, "o... ..k. o... k.kk", .7)
roll(62.6, 63.9, .3, .8, "ka", .25, .09, .5)
bari(64, 1.05); sham(64, [(5, 10)], vel=1.); biwa(64, -5, .8)
bari(66, 1.1); sham(66, [(6, 11)], vel=1.)
bari(68, 1.25); biwa(68, -10, 1., 5.); sham(68, [(5, 8, 13)], vel=1.05); put("voice", I.voice("nipponichi", .9), 69.4, .55, 1.1)      # 大向う:見得が極まったあとの、客席の声
for i, v in enumerate((.9, .8, .7, .6, .5, .42, .36, .3, .26, .22, .18, .15)):      # 付けの刻みが、遠のいていく
    put("drum", I.tsuke(v), 68.9 + .30 * i * (1 - .02 * i), .45, .7)
# ════════ 72〜84 筆の三振り、円相、輪の中の大波 ════════
for i, (v, p) in enumerate(((.95, -.3), (.95, .3), (1.05, -.1))):
    put("fx", I.brush(1.15 * B * 1.3, v, .8), 71.95 + i, p, .96); put("drum", hit("odaiko", .6 + .1 * i), 72 + i, 0); put("drum", hit("ka", .5), 72 + i, .3)
shaku(75.2, [(5, 2., .5, -2.), (7, .5, 0, 0), (8, 2.2, 1., 0), (7, 1., .3, 0)], .46)
put("fx", I.stamp(.55), 76.9, -.1); put("fx", I.brush(3.3 * B, .95, .9), 76.9, .15, .75)       # 円相をひと息で
koto(77, [None, None, 12, None, None, 10, None, None], .5, .4)
put("fx", I.rin(880, .5, 6.), 80, 0); gliss(80, 5, 17, 1.4, .34)
wide("fx", lambda: I.wave_swell(1.9 * B, .8), 80.2); wide("fx", lambda: I.wave_crash(3.4, .75), 82); big(82, .85); koto(82, [(7, 10, 12, 15)], vel=.7)
# ════════ 84〜94 摺り:一打ごとに版が重なり、楽器もひとつずつ重なる ════════
wide("fx", lambda: I.wind(2.4 * B, .8, [(.45, .35, .9)], 300, 1500), 83.9, 1.2)
for i in range(7):
    put("fx", I.paper(.6, .4), 84.05 + .24 * i, (-1) ** i * .5)
for i, b in enumerate((86, 87, 88, 89, 90, 91)):
    k = (.60, .66, .74, .84, .97, 1.22)[i]; put("fx", I.stamp(1.), b, (-1) ** i * .12, 2.0 * k); put("fx", I.paper(.35, .3), b - .32, .3)
    put("fx", I.baren(.30 * B * 1.4, .6), b + .30, .2); put("fx", I.baren(.26 * B * 1.4, .5), b + .58, -.2)
    put("drum", hit("odaiko", .45 + .12 * i), b, 0); put("drum", I.tsuke(1.2), b, (-1) ** i * .2, 1.25 * k)      # 版木が当たる、乾いた木の音
big(86, .5); put("drum", I.ki(.55), 86, 0); put("drum", hit("ka", .8), 86, -.2); big(91, .9)                                    # 一枚目、墨の版
pat(87, 94, "..x. ..x. ..xx x.x.", .7, .5)
sham(88, [5, None, 5, 7, 8, None, 7, 5, 7, 8, 10, 8, 10, 12, 10, 12, 13, 12, 13, 15, 13, 15, 17, 15], .25, .5, grow=.7)
koto(89, [12, 14, 15, 17, 15, 17, 19, 20, 19, 20], .5, .42, grow=.7)
shaku(90, [(12, 1., .2, -1.), (13, .5, 0, 0), (15, 2.2, .8, 0)], .46)
pat(91, 94, "..c. .cc. c.c. c.cc", .8, .4); roll(92, 93.9, .35, .95, "nagado", .5, .125)
# ════════ 94〜116 江尻:突風(97.2・101.2)、洗馬へ ════════
big(94, 1.05); koto(94, [(5, 8, 12)], vel=.8); put("voice", I.voice("sore", .85), 94.6, -.2, 1.4)
wide("bed", lambda: I.wind(17 * B, .85, [(3.0, .7, .9), (6.2 * B + 1.0, .8, 1.0), (13 * B, .9, .4)], 280, 1050), 92.6, 1.1)
for i in range(16):
    put("fx", I.paper(rng.uniform(.4, .9), rng.uniform(.35, .6)), 96.6 + (i // 8) * 4 + (i % 8) * .22, rng.uniform(-.8, .8))
pat(94.5, 104, "K.xx o.x. KKx. O.xx K.xo ..x. KKxx", .88)
for j, k in enumerate((10, 12, 11, 13, 12)):
    sham(95 + 1.75 * j, [k, k + 2, k + 1, k + 3, k + 2, k, k - 1], .25, .68)
koto(98, [17, 15, 14, 15, 12, 14, 12, 10, 12, 10, 8, 10], .5, .5)
pat(104, 112, "O.x. K.x. o.x. ..x. o... ..x. o... ....", .75, -.45)
sham(104, [10, 8, 7, 8, 5, None, 7, None, 8, 7, 5, None, 3, None, 5, None], .25, .5, grow=-.4)
koto(107, [12, None, 10, None, 8, None, (7, 1), None, None, 5, 7, 8, 10, None, 12, None], .5, .42)
# 109〜111拍:大きな紙が、画面いっぱいに吹き抜ける
wide("fx", lambda: I.wind(3.4 * B, 1.1, [(1.55 * B, .34, 1.6)], 260, 1700), 108.4, 1.5)
for b, v, p in ((109.15, 1., -.8), (109.4, .9, -.5), (109.7, 1., -.1), (110.05, .9, .3), (110.4, 1., .6), (110.7, .8, .85)):
    put("fx", I.paper(v, .7), b, p, 1.5)
big(110, .85)
# ════════ 116〜136 洗馬の月:虫の声と水音。やがて雪へ ════════
put("bed", I.suzumushi(20 * B, 1.), 111.5, .4); put("bed", I.suzumushi(18 * B, .7), 113, -.6)
put("bed", I.sea(24 * B, .30, .16), 111, 0)
for b in (114.2, 116.5, 118.7, 120.4, 122.6, 124.8, 126.9):
    put("fx", I.lap(rng.uniform(.5, .9)), b, rng.uniform(-.3, .6))
put("drum", hit("odaiko", .45), 116, 0)
put("fx", I.rin(1318.5, .32, 6.), 119, .15); wide("fx", lambda: I.shimmer(3.5, .55), 119.2); gliss(118.6, 17, 7, 1.6, .24)       # 月が光りだす
shaku(116.2, [(7, 2.5, .8, -2.), (8, .75, 0, 0), (10, 2.25, 1., 0), (8, .5, 0, 0), (7, 1.5, .4, 0), (5, 2.5, 1., 0)], .56)
koto(117, [None, 15, None, None, 14, None, 12, None, None, (13, 1), None, 12, None, 10, None, None, 8, None, 10, 12], .5, .42)
pat(116, 128, "o... .... .... .... n... .... .... ....", .5)
put("fx", I.bonsho(.40), 124, -.3)
shaku(127.5, [(12, 1.5, .5, -1.), (10, 1., .2, 0), (8, 2.5, 1., 0)], .38)
wide("bed", lambda: I.wind(20 * B, .24, [(4, 2, .3), (9, 2, .2)], 200, 520), 127)
# ════════ 136〜148 蒲原の雪:音が吸われる静けさ ════════
put("fx", I.bonsho(.28), 136, .2)
for i, b in enumerate(np.arange(133, 143.6, 1.0)):
    put("fx", I.step_snow(.55 if i % 2 else .7), b + .02, .15 + .15 * (i % 2)); put("fx", I.step_snow(.3), b + .42, .5)
for b, d in ((131, 20), (132.5, 17), (134, 18), (135.5, 22), (137, 15), (138.5, 20), (139.5, 17), (141, 18), (142.5, 13)):
    put("string", I.koto(hz(d), .30, 4.), b, rng.uniform(-.6, .4))
shaku(137, [(5, 2.5, .7, -2.), (6, 1., .3, 0), (5, 2.5, 1.1, 0)], .27)
for i, d in enumerate((12, 15, 17, 20, 13, 18)):                                    # 窓に、ひとつずつ灯がともる
    put("fx", I.rin(hz(d), .19, 3.5), 137 + i * .5, (0, .25, .4, .6, -.6, -.4)[i]); put("string", I.koto(hz(d), .42, 3.5), 137 + i * .5, .1)
wide("bed", lambda: I.wind(7.5 * B, .95, [(2.4 * B, .38, .9), (4.6 * B, .32, .75)], 240, 1250), 138, 1.25)                     # 雪の突風
# 木戸:144拍で拍子木とともに細く開き、145〜147でゴロゴロと引かれる
put("drum", I.ki(1.), 143, .2); put("drum", I.ki(1.1), 144, .2); put("fx", I.thud(.7), 144, 0)
wide("fx", lambda: I.gate(1.95 * B, 1.1), 145.0, 1.2); put("fx", I.thud(1.), 146.95, -.7); put("fx", I.thud(1.), 147.0, .7)
roll(146, 147.9, .3, .8, "shime", .5, .125)
gliss(147, 5, 20, .95, .5, YO)
# ════════ 148〜168 日本橋の朝:行列が来る(168で夕立) ════════
big(148, 1.); koto(148, [(5, 9, 12, 15)], vel=.8, scale=YO); put("voice", I.voice("ha1", .8), 148.05, 0, 1.4); put("fx", I.rin(1174.7, .3), 148, .3)
pat(148, 160, "O..x N.xc n.x. N.xc o..x N.x. nxx. NcxC", .85)
sham(149, [10, 12, 14, 12, 10, 9, 10, None, 12, 14, 15, 14, 12, None, 10, 9, 10, 12, 10, 9, 7, 9, 10, None, 12, 12, 14, 15, 17, 15, 14, 12, 14, None, 12, 10, 9, 10, 12, None], .25, .66, YO)
koto(150, [15, None, 17, 15, 14, None, 12, 14, 15, None, 14, 12, 10, None, 12, 14, 15, 17, 19, None], .5, .5, YO)
shaku(152, [(15, 1., .2, -1.), (14, .5, 0, 0), (12, 1.5, .5, 0), (14, 1., 0, 0), (15, .5, 0, 0), (17, 2.5, .8, 0)], .46, YO)
for i, b in enumerate(np.arange(148.5, 163, .5)):
    put("fx", I.geta(rng.uniform(.4, .75)), b + rng.normal(0, .03), rng.uniform(-.5, .5))
pat(160, 163.5, "O..x N.x. n.x. N...", .75, -.3)
koto(160, [(13, 1), None, 12, None, 10, None, 8], .5, .5)
put("fx", I.thunder(6., .75, .1), 162.6, -.3); biwa(164, -5, .9); big(164, .9)                     # 空が暗くなる
wide("bed", lambda: I.wind(7 * B, .6, [(1.6, .8, .8)]), 162.5); shaku(164.5, [(6, 1.2, .3, -2.), (5, 1.8, 1., 0)], .4)
# ════════ 166〜200 雨:大はし、庄野 ════════
wide("bed", lambda: I.rain(17.5 * B, .85, .8), 166.2, 1.15); wide("bed", lambda: I.rain(17 * B, 1., 1.), 182.0, 1.15)
roll(165, 167.8, .3, .95, "shime", .5, .125, .4)
big(168, 1.05); sham(168, [(5, 8, 12)], vel=1.); koto(168, [(5, 8, 12, 15)], vel=.8)
pat(168.5, 180, "..xx K.xx o.xx K.xx O.xx K.xx oxx. KKxx", .84, .1)
sham(169, [12, 10, 8, 10, 12, 13, 12, 10, 8, 7, 8, 10, 8, 7, 5, 7, 8, 10, 12, 10, 13, 12, 10, 12, 15, 13, 12, 13, 12, 10, 8, 10, 12, 13, 15, 13, 17, 15, 13, 15, 13, 12, 10, None], .25, .70)
koto(172, [20, 18, 17, 15, 17, 15, 13, 12, 15, 13, 12, 10, 12, 13, 15, 17], .5, .48)
for i, b in enumerate(np.arange(173, 181, .333)):
    put("fx", I.geta(rng.uniform(.4, .7)), b, rng.uniform(-.4, .5))
big(172, .8); big(176, .85); put("voice", I.voice("sore", .8), 179.4, .2)
big(180, .9); pat(180.5, 188, "K.xx o.x. K.xx O.x. KKxx o.xx", .82, .2); put("fx", I.thunder(5.5, .55, .1), 183.6, .4); big(184, 1.); biwa(184, -5, .8)
wide("bed", lambda: I.wind(17 * B, .8, [(9.5 * B, .6, .8), (12.8 * B, .7, 1.)], 260, 950), 181)
for j, k in enumerate((8, 10, 9, 11)):
    sham(181 + 1.75 * j, [k, k + 2, k + 1, k + 3, k + 2, k + 4, k + 3], .25, .66)
big(188, 1.05); pat(188.5, 194.5, "KKxx O.xK .xo. KxKx", .92, .1); put("voice", I.voice("ha2", .9), 188.1, -.2)
sham(189, [15, 13, 12, 13, 15, 17, 15, 13, 12, 10, 12, 13, 12, 10, 8, 10, 12, 13, 15, 17, 18, 17], .25, .74); koto(190, [17, 18, 20, 18, 17, 15, 13, 12, 10], .5, .5)
# 195拍で息を止め、196拍で空が裂ける
put("fx", I.thunder(3., .3, 0), 194.6, 0); roll(195, 195.75, .25, .6, "shime", .2, .1)
wide("fx", lambda: I.thunder(8., 1.35, 1.), 196); big(196, 1.2); biwa(196, -10, 1.1, 5.); put("drum", I.ki(.9), 196, .3)
crack(196, 1.1, 2.2); put("fx", I.wood(.8, [(210, 1, 14), (333, .8, 18), (720, .5, 30)], .4, 1.5, .6), 196.02, 0)
shaku(197.4, [(3, .6, 0, -1.), (5, 2.2, 1.1, 0)], .42)
# ════════ 200〜212 山下白雨:稲妻が地を走る(200・204・208) ════════
wide("fx", lambda: I.thunder(6., 1.2, .9), 200); crack(200, .8); big(200, 1.1); sham(200, [(5, 10, 13)], vel=1.05); koto(200, [25, 23, 22, 20, 18, 17, 15, 13, 12, 10], .10, .5)
pat(200.5, 212, "..x. o... n.x. .... o.x. n... ..xx n...", .78, .2)
sham(202, [5, None, 8, 7, 5, None, ("s", 6, -1), None, 5, None, 3, 5, 8, None, 10, 8, 7, 8, 10, 12, 10, None, 13, 12, 10, 12, 13, 15, 13, None], .25, .66)
wide("fx", lambda: I.thunder(5., .8, .5), 204); crack(204, .55, 1.); crack(211.6, .8, 1.2); big(204, .9); wide("fx", lambda: I.thunder(6., 1., .7), 208); crack(208, .7); big(208, 1.05); biwa(208, -5, .9)
wide("bed", lambda: I.wind(9 * B, .75, [(4 * B, .5, .5), (7.6 * B, .6, 1.)], 180, 760), 203.5, 1.1)       # 嵐が近づき、空が沈む
roll(209, 211.9, .15, .75, "odaiko", .5, .16, .15)
koto(205, [15, None, 13, 12, 13, None, 12, 10, None, 12, 13, 15], .5, .46)
# ════════ 212〜224 波の舞台:三段の波がせり上がり、輪の始まりへ ════════
wide("bed", lambda: I.sea(16 * B, 1.1, .2), 210, 1.2); wide("bed", lambda: I.sea(12 * B, .5, .15), 0, 1.)
for b, v in ((213, .75), (215, .85), (217, .95)):
    wide("fx", lambda: I.wave_swell(1.5 * B, v), b - .3); wide("fx", lambda: I.wave_crash(3., .5 * v), b + 1.3); big(b, .95 + .1 * v); put("drum", I.tsuke(.8 + .2 * v), b, .2); put("drum", hit("ka", 1.1), b, -.3); put("drum", I.ki(.55 + .2 * v), b, .1)
pat(212, 220, "O.xK .xo. KxxK o.xx", .80, .25)
sham(212, [5, 5, 7, 5, 8, 7, 8, 10, 7, 7, 8, 7, 10, 8, 10, 12, 8, 8, 10, 8, 12, 10, 12, 13, 10, 10, 12, 10, 13, 12, 13, 15, 12, 13, 12, 15, 13, 15, 13, 17, 15, 17, 15, 18, 17, 18, 20, 18], .25, .55, grow=.75)
koto(214, [10, 12, 13, 15, 12, 13, 15, 17, 13, 15, 17, 18, 15, 17, 18, 20, 22, 23, 25], .5, .46, grow=.8)
wide("fx", lambda: I.wave_swell(4. * B, 1.5), 220); roll(219.5, 223.7, .45, 1.15, "odaiko", .5, .125, .25); roll(221, 223.7, .4, 1., "shime", .25, .11, .5)
put("voice", I.voice("yoo", 1.), 224 - 1.3 / B, 0)

# ───────── まとめる ─────────
def ring(x, w):
    """1周を輪として、w 秒の範囲でならす"""
    n = int(w * SR) | 1
    c = np.concatenate([x[-n:], x, x[:n]])
    s = np.cumsum(np.concatenate([[0], c]))
    i = np.arange(L) + n
    return (s[i + n // 2 + 1] - s[i - n // 2]) / n


def hall(sec, bright, seed):
    """木造の広い芝居小屋のような響き。高い音ほど早く消える"""
    r = np.random.default_rng(seed)
    n = int(sec * 1.4 * SR)
    t = np.arange(n) / SR
    ir = np.zeros((2, n))
    for c in range(2):
        x = r.standard_normal(n)
        lo = lowpass(x, 500)
        mid = lowpass(x, bright) - lo
        ir[c] = lo * 1.5 * np.exp(-6.9 * t / sec) + mid * np.exp(-6.9 * t / (sec * .62))
        ir[c] *= 1 - np.exp(-t * 60)
        for _ in range(9):                                       # 壁や天井からの、はじめのはね返り
            i = int(r.uniform(.009, .075) * SR)
            ir[c, i] += r.choice([-1, 1]) * r.uniform(4, 11) * np.exp(-i / SR * 16)
    return ir / np.sqrt((ir ** 2).sum(1).mean())


def wet(bus, ir):
    n = ir.shape[1]
    return np.stack([np.fft.irfft(np.fft.rfft(bus[c].astype(float)) * np.fft.rfft(ir[c], L), L) for c in (0, 1)])


# 「間」:55.62拍で画面が真っ暗になったら、56拍の一打まで、すべての音を止める
i0, i1, i2 = [round(b * B * SR) for b in (55.62, 55.70, 55.985)]
gate = np.ones(L)
gate[i0:i1] = np.linspace(1, 0, i1 - i0) ** 2
gate[i1:i2] = 0
for k in BUS:
    BUS[k] *= gate.astype(np.float32)
GAIN = {"drum": .74, "string": .98, "wind": 1.25, "fx": .95, "bed": 1.15, "voice": 1.0}
SEND = {"drum": .13, "string": .20, "wind": .42, "fx": .16, "bed": .05, "voice": .30}
hits = ring(np.abs(BUS["drum"]).mean(0).astype(float), .05)
duck = 1 / (1 + 2.6 * np.clip(hits / (np.percentile(hits, 99) + 1e-9), 0, 1))                    # 太鼓が鳴る間、雨や風は少し引く
BUS["bed"] = BUS["bed"] * duck
big_ir = hall(2.6, 3800, 3)
send = sum(BUS[k] * SEND[k] for k in BUS)
mix = sum(BUS[k].astype(float) * GAIN[k] for k in BUS) + wet(send, big_ir)
if "--stems" in sys.argv:
    for k in BUS:
        print(k, "平均の大きさ", round(float(20 * np.log10(np.sqrt((BUS[k] ** 2).mean()) * GAIN[k] + 1e-9)), 1), "dB")
# 低すぎる音を落とし、大きい所と小さい所の差を少しだけならす(静と動の差は残す)
F = np.fft.rfft(mix, axis=1)
w = np.fft.rfftfreq(L, 1 / SR)
F *= 1 / np.sqrt(1 + (38 / np.maximum(w, 1)) ** 6) * (1 + .38 / (1 + (2600 / np.maximum(w, 1)) ** 2)) * (1 - .42 * np.exp(-((w - 50) / 32) ** 2)) * (1 + .22 * np.exp(-((w - 150) / 60) ** 2))
mix = np.fft.irfft(F, L, axis=1)
lev = np.sqrt(ring((mix ** 2).mean(0), 2.2)) + 1e-6
mix *= (np.median(lev) / lev) ** .42
fast = np.sqrt(ring((mix ** 2).mean(0), .012)) + 1e-9
th = np.percentile(fast, 97.5)
mix *= np.minimum(1, (th / fast) ** .45)
mix /= np.percentile(np.abs(mix), 99.93)
mix = np.tanh(mix * 1.05) * .80
t = np.arange(L) / SR / B
mix *= 1 - .78 * np.clip((t - 223.80) / .06, 0, 1) * np.clip((223.995 - t) / .010, 0, 1)      # 波が崩れ落ちる直前の、ほんの一息
mix *= 1 - .90 * np.clip((t - 55.66) / .10, 0, 1) * np.clip((55.995 - t) / .010, 0, 1)      # 残響も、56拍目の直前だけは引く
pcm = (mix.T * 32767).round().astype(np.int16)
OUT.parent.mkdir(parents=True, exist_ok=True)
with wave.open(str(OUT), "wb") as f:
    f.setnchannels(2)
    f.setsampwidth(2)
    f.setframerate(SR)
    f.writeframes(pcm.tobytes())
print(f"作りました: {OUT}  {L / SR:.3f} 秒")
