"""全編の演出表を作る。1行=1コマ(1秒60コマ)。描画は stage.c が行う。

    python3 tools/render/director.py     # work/film/score.f32 と scenes.json を作る

考え方:
- 1拍=28コマ(約128.6拍/分)。場面の始まり、見得、稲妻、版の一打、扉は、すべて拍の上に置く
- 1周=224拍(56小節)=6272コマ=104.53秒。0拍目は、大波が崩れ落ちる一撃
- カメラは「流れるように動く」と「拍で決まる」を使い分ける(snap)
"""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "work" / "film"
FPS, B = 60, 28
START = [0, 122, 243, 364, 485, 606, 727, 847, 967, 1087, 1207, 1327, 1447]  # 24コマ版での区間の始まり
FADE = 24
FADE_IN = {2: 62}      # 赤富士は、AI の絵の濃さが着地の直前に変わるので、その前に原画へ入れ替える
T = 224 * B

LIVE = {1: (0, 8), 2: (20, 28), 3: (38, 48), 4: (56, 72), 5: (76, 84), 6: (94, 104), 7: (116, 124), 8: (136, 144),
        9: (148, 160), 10: (168, 184), 11: (188, 195), 12: (200, 212)}
MORPH = {1: (8, 20), 2: (28, 38), 3: (48, 56), 6: (104, 116), 7: (124, 136), 9: (160, 168), 10: (184, 188)}
# 変身の山場を、拍に合わせる (区間のコマ, 拍)
CUE = {1: (44, 12), 2: (60, 33), 3: (46, 54.1), 6: (74, 110), 7: (56, 130), 9: (38, 164), 10: (86, 185.6)}
FX = {1: (72, 76), 2: (84, 94.4), 3: (144, 148), 4: (195, 200), 5: (212, 224)}   # 筆・摺り・木戸・稲妻・波の舞台
FXS = {1: (4, 5), 2: (5, 6), 3: (8, 9), 4: (11, 12), 5: (12, 1)}
CUT_END, CUT_START = {9: 106, 3: 54}, {10: 70}
HARD = {3}               # 重ねずに、暗転でつなぐ変身
JUMP = {6: (50, 74)}      # 大きな紙が画面をおおう間に、このコマの間をとばす
PUPIL_AI, PUPIL_4 = (.561, .482), (.6095, .363)      # 鳳凰の瞳と、写楽の瞳

SC = ["k", "ai", "ws", "cx", "cy", "z", "rl", "t", "e", "lt", "kf", "kn", "fdx", "fdy", "frt", "fsc", "p0", "p1", "p2", "p3", "sx", "sy", "sz"]
GL = ["fx", "n", "gt", "rain", "rsl", "snow", "wind", "spray", "gold", "flash", "blur", "lid", "sheet", "swx"]

# カメラ 拍: (横, 縦, 寄り, 傾き)。1つのまとまりの中では切れ目なく動く
CAM = {
    "A": ((-12, 76), {-12: (.5, .5, 1.04, 0), -3: (.5, .5, 1.03, 0), 0: (.5, .5, 1.06, 0), 8: (.425, .43, 1.24, -.012), 12: (.5, .5, 1.10, 0), 16: (.5, .5, 1.05, 0), 20: (.5, .5, 1.05, 0),
                      24: (.66, .36, 1.34, .012), 28: (.60, .42, 1.22, .010), 33: (.60, .42, 1.28, .012), 36: (.5, .5, 1.16, 0), 39: (.5, .5, 1.24, -.012), 42: (.58, .40, 1.44, .01), 48: (.545, .43, 1.50, .035), 51: (.51, .47, 1.12, .01), 53.6: (.53, .49, 1.04, 0), 55: (*PUPIL_AI, 2.6, .10), 55.7: (*PUPIL_AI, 13, .34), 56: (*PUPIL_AI, 16, .4)}),
    "F": ((56, 76), {56: (.560, .375, 2.95, .02), 58: (.548, .380, 2.72, .012), 58.7: (.545, .400, 2.70, 0), 59.8: (.500, .790, 2.62, -.03), 62: (.497, .775, 2.44, .012), 63.5: (.525, .455, 2.38, 0), 76: (.530, .450, 2.50, 0)}),
    "B": ((72, 88), {72: (.5, .47, 1.42, 0), 76: (.5, .47, 1.12, -.02), 80: (.5, .47, 1.17, .012), 84: (.5, .455, 1.36, .02), 88: (.5, .45, 1.40, .02)}),
    "C": ((93, 148), {93: (.5, .5, 1.0, 0), 94.6: (.5, .5, 1.0, 0), 104: (.44, .44, 1.26, .008), 110: (.5, .5, 1.07, 0), 116: (.5, .5, 1.04, 0), 124: (.565, .49, 1.22, 0), 130: (.5, .5, 1.07, 0),
                       136: (.5, .5, 1.04, 0), 144: (.44, .54, 1.26, 0), 148: (.43, .55, 1.31, 0)}),
    "D": ((144, 200), {144: (.515, .44, 1.10, 0), 148: (.515, .44, 1.12, 0), 160: (.515, .375, 1.46, 0), 164: (.5, .5, 1.07, 0), 168: (.5, .5, 1.10, 0), 180: (.5, .5, 1.05, 0), 184: (.5, .5, 1.04, 0),
                        188: (.5, .5, 1.05, 0), 195: (.41, .45, 1.27, -.012), 200: (.40, .45, 1.33, -.015)}),
    "E": ((195, 224), {195: (.60, .34, 1.62, 0), 196: (.60, .34, 1.60, 0), 200: (.5, .5, 1.05, 0), 212: (.565, .43, 1.20, .006), 224: (.565, .43, 1.20, .006)}),
}
RUN = {1: "A", 2: "A", 3: "A", 4: "F", 5: "B", 6: "C", 7: "C", 8: "C", 9: "D", 10: "D", 11: "D", 12: "E"}
# 拍で決まる動き (拍, 横, 縦, 寄りの倍率, 傾き, 決まるまでのコマ)。見得は「バーッ・タ・リ」と3段で寄る
SNAP = {"F": [(64, .012, -.040, 1.15, -.018, 9), (66, .014, -.030, 1.15, .030, 9), (68, .016, -.012, 1.17, -.034, 9)],
        "E": [(204, .03, .05, 1.10, .008, 10), (208, .02, .05, 1.12, -.018, 10)]}
# 一打ごとの、かすかな寄り (拍, 強さ)
KICK = [(0, .045), (12, .03), (14, .015), (20, .018), (24, .012), (33, .03), (40, .02), (42, .03), (44, .012), (56, .03), (60, .02), (77, .02), (80, .02), (82, .035), (96, .02), (100, .02), (104, .015), (116, .014), (148, .02), (152, .014), (156, .014),
        (164, .02), (168, .03), (172, .014), (176, .014), (184, .015), (188, .025), (190, .014), (192, .014), (200, .05), (204, .02), (208, .035)]
SCAN10 = [(.505, .640, 2.30), (.50, .300, 2.24)]      # 大はし:人物へ寄る所と、見上げた雨空


def smooth(a, b, x):
    x = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return x * x * (3 - 2 * x)


def outx(x):
    return 1 - (1 - np.clip(x, 0, 1)) ** 4


def pchip(xs, ys, x):
    xs, ys = np.array(xs, float), np.array(ys, float)
    h, d = np.diff(xs), np.diff(ys) / np.diff(xs)
    m = np.zeros(len(xs))
    for i in range(1, len(xs) - 1):
        if d[i - 1] * d[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    x = np.clip(x, xs[0], xs[-1])
    i = np.clip(np.searchsorted(xs, x, "right") - 1, 0, len(h) - 1)
    t = (x - xs[i]) / h[i]
    return ((1 + 2 * t) * (1 - t) ** 2 * ys[i] + t * (1 - t) ** 2 * h[i] * m[i] + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * h[i] * m[i + 1])


def ai_index(k, f):
    return 2.5 * (START[k - 1] + f - (0 if k == 1 else 1))


def morph(k, motion):
    """変身の1コマごとに AI の何番目を映すか。両端はほぼ止めて原画と入れ替え、山場を拍に合わせる。"""
    n = (MORPH[k][1] - MORPH[k][0]) * B
    f0, f1 = CUT_START.get(k), CUT_END.get(k)
    a = 2.5 * (START[k - 1] if f0 is None else START[k - 1] + f0 - 1)
    b = 2.5 * (START[k] - 1 if f1 is None else START[k - 1] + f1 - 1)
    q = np.arange(a, b + 1e-6, .25)
    m = np.interp(q / 2.5, np.arange(len(motion)), motion)
    sp = np.interp(m, [.4, 1.4, 12, 25], [2.4, 1.0, 1.0, .78])      # 静かな所は早送り、激しい所は少しゆるめる
    ker = np.exp(-(np.arange(-60, 61) / 26.0) ** 2)
    sp = np.convolve(np.pad(sp, 60, "edge"), ker / ker.sum(), "valid")
    if k in JUMP:
        sp[(q > ai_index(k, JUMP[k][0])) & (q < ai_index(k, JUMP[k][1]))] = 1e7
    cost = np.concatenate([[0], np.cumsum(.25 / sp[:-1])])            # その絵までにかかる時間
    fc, bc = CUE[k]
    qc = ai_index(k, fc)
    nc = round((bc - MORPH[k][0]) * B)
    cc = float(np.interp(qc, q, cost))
    r = np.arange(n + 1)
    h0, h1 = (10 if f0 is None else 0), (10 if f1 is None else 0)     # 両端で止まっているコマ
    x = np.zeros(n + 1)

    def ease(u, s0, s1):                                             # 端で止まり、まん中は速さ1で通る
        return u
    lead = np.clip((r[:nc + 1] - h0) / (nc - h0), 0, 1)
    lead = lead ** (1.55 if f0 is None else 1.0)
    tail = np.clip((r[nc:] - nc) / (n - nc - h1), 0, 1)
    tail = 1 - (1 - tail) ** (1.55 if f1 is None else 1.0)
    x[:nc + 1] = lead * cc
    x[nc:] = cc + tail * (cost[-1] - cc)
    # 山場の前後で速さが急に変わらないように、なめらかにする
    ker = np.exp(-(np.arange(-24, 25) / 10.0) ** 2)
    pad = np.concatenate([2 * x[0] - x[24:0:-1], x, 2 * x[-1] - x[-2:-26:-1]])
    x = np.convolve(pad, ker / ker.sum(), "valid")
    x = np.maximum.accumulate(np.clip(x, 0, cost[-1]))
    return np.interp(x, cost, q)[:n]


def spring(t, f, d):
    return np.where(t < 0, 0, np.exp(-d * np.maximum(t, 0)) * np.sin(2 * np.pi * f * np.maximum(t, 0)))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    tl = np.load(ROOT / "work" / "smooth" / "tl.npy").astype(np.float32)
    motion = np.abs(np.diff(tl, axis=0)).mean((1, 2))
    motion = np.convolve(np.pad(motion, (6, 6 + 1447 - len(motion)), "edge"), np.ones(13) / 13, "valid")
    F0, F1 = -12 * B, T                       # 下書きは -12拍 から。最後の12拍は、始まりの前と同じ
    fr = np.arange(F0, F1)
    bt = fr / B

    # ── カメラ
    cams = {}
    for name, ((b0, b1), keys) in CAM.items():
        kx = list(keys)
        kc = np.array([keys[v] for v in kx], float)
        c = np.stack([pchip(kx, np.log(kc[:, i]) if i == 2 else kc[:, i], bt) for i in range(4)], 1)
        ker = np.exp(-(np.arange(-20, 21) / 9.0) ** 2)
        c = np.stack([np.convolve(np.pad(c[:, i], 20, "edge"), ker / ker.sum(), "valid") for i in range(4)], 1)
        for b, dx, dy, zz, ro, n in SNAP.get(name, []):
            s = outx((fr - b * B + 1) / n)
            c += np.stack([s * dx, s * dy, s * np.log(zz), s * ro], 1)
        for b, v in KICK:
            if b0 <= b < b1:
                d = (fr - b * B) / 60
                c[:, 2] += v * (1.0 if b != 0 else 1.0) * np.where(d < 0, 0, np.exp(-d * 5.5) * np.minimum(1, (d * 60 + 1) / 3))
                c[:, 1] += v * .22 * spring(d, 7, 9)
        if name == "F":                       # 56拍目:瞳の奥から、一気に引く
            q = outx((fr - 56 * B) / 30)      # 瞳は、鳳凰の瞳が消えた画面のまん中から始まり、引きながら顔の構図へ移る
            w = 1.75 * (1 - q)
            c[:, 0] = PUPIL_4[0] + (c[:, 0] - PUPIL_4[0]) * np.exp(-w) * q
            c[:, 1] = PUPIL_4[1] + (c[:, 1] - PUPIL_4[1]) * np.exp(-w) * q
            c[:, 2] += w
        c[:, 2] = np.exp(c[:, 2])
        if name != "B":
            lim = np.maximum(.5 - .5 / c[:, 2] - .004, 0)
            c[:, 0] = np.clip(c[:, 0], .5 - lim, .5 + lim)
            c[:, 1] = np.clip(c[:, 1], .5 - lim, .5 + lim)
        cams[name] = c

    paths = {k: morph(k, motion) for k in MORPH}

    def at(k, f):
        """区間 k の f コマ目が映る、できあがりのコマ"""
        return MORPH[k][0] * B + int(np.searchsorted(paths[k], ai_index(k, f)))

    def ramp(a0, a1, b0, b1):
        return smooth(a0, a1, fr) * (1 - smooth(b0, b1, fr))

    # ── 場面ごとの、全コマぶんの状態
    st = {}
    for k in range(1, 13):
        s = {n: np.zeros(len(fr)) for n in SC}
        s["k"][:] = k
        s["ai"][:] = -1
        s["ws"][:] = 1
        s["fsc"][:] = 1
        c = cams[RUN[k]]
        s["cx"], s["cy"], s["z"], s["rl"] = c.T
        lo, hi = LIVE[k][0] * B, LIVE[k][1] * B
        into = k - 1 in MORPH and k - 1 not in HARD                 # 変身で入ってくる場面か、切り替えで入ってくる場面か
        out = k in MORPH
        t0 = {4: 56, 5: 72, 6: 93.4, 9: 144, 12: 196, 1: -12}.get(k)
        fd = FADE_IN.get(k, FADE)
        t0 = lo - fd if t0 is None else t0 * B
        s["t"] = (fr - t0) / FPS
        ein = smooth(lo - fd, lo + 34, fr) if into else smooth(94.3 * B, 97 * B, fr) if k == 6 else np.ones(len(fr))
        eout = 1 - smooth(hi - 4, hi + 60, fr) if out else np.ones(len(fr))
        s["e"] = ein * eout
        s["lt"] = (smooth(lo - fd, lo + 40, fr) if into or k == 6 else np.ones(len(fr))) * (1 - smooth(hi - 24, hi + 20, fr) if out else 1)
        if k in MORPH:
            a, b = MORPH[k][0] * B, MORPH[k][1] * B
            m = (fr >= a) & (fr < b)
            s["ai"][m] = paths[k][fr[m] - a]
            s["ws"][m] = 1 - smooth(a, a + FADE, fr[m])
            s["k_switch"] = b if k in HARD else (a + b) // 2
        if into:
            a, b = MORPH[k - 1][0] * B, MORPH[k - 1][1] * B
            m = (fr >= a) & (fr < b)
            s["ai"][m] = paths[k - 1][fr[m] - a]
            s["ws"][m] = smooth(b - fd - 1, b - fd + FADE - 1, fr[m])
        st[k] = s

    e = lambda k: st[k]["e"]
    push = lambda k: smooth(LIVE[k][0] * B - FADE_IN.get(k, FADE), LIVE[k][1] * B + 40, fr)
    # 1 大波:舞台の下からせり上がり、0拍目で前へ崩れ落ちる
    s = st[1]
    d = bt
    rise = outx((d + 3.9) / 2.5)
    s["fdy"] = np.where(d < 0, (1 - rise) * .78, 0) - .020 * np.exp(-((d + .9) / .7) ** 2) + .008 * spring(d, .42, .85)
    s["frt"] = np.where(d < 0, -.34 * (1 - rise), 0) - .085 * smooth(-1.6, -.45, d) * (1 - smooth(-.42, 0, d)) + .020 * spring(d, .40, .75)
    s["fsc"] = 1 + .05 * np.exp(-((d + .5) / .6) ** 2) + .035 * spring(d, .5, 1.0)
    s["kf"] = .085 * push(1) * e(1) * (bt > 0) + .012
    s["kf"] *= e(1)
    # 2 赤富士:雲が流れ、山はどっしりと
    s = st[2]
    lo, hi = LIVE[2][0] * B - FADE_IN[2] + FADE, LIVE[2][1] * B          # 原画だけが映っている間に動き出し、AI の絵に渡す前に元へ戻る(稜線が二重にならない)
    s["p2"] = smooth(19.4, 21.0, bt)                                    # 藍一色の夜が、空から下りる
    s["p1"] = np.clip((bt - 22.6) / 4.4, 0, 1) ** .85                    # 頂に朝日が当たり、すそ野まで下りていく
    s["p0"] = -.17 * smooth(lo, lo + 70, fr) * (1 - np.clip((fr - lo) / (hi - lo), 0, 1)) ** 1.4
    s["kf"] = .055 * push(2) * e(2)
    s = st[3]
    s["p0"] = bt - 43.0
    s["p1"] = 1.25 * smooth(41.9, 43.6, bt) * (1 - smooth(48.2, 50.4, bt))   # 42拍で灯りが落ちて黒地の鳳凰へ、48拍から戻る
    s["p2"] = sum(np.where(bt < b, 0, np.exp(-np.maximum(bt - b, 0) * 1.5) * np.sin(np.minimum(np.maximum(bt - b, 0) * 2.2, 9))) for b in (38.5, 40, 41)) * e(3)
    # 4 写楽
    s = st[4]
    hd = sum(a * outx((fr - b * B + 1) / 10) for b, a in ((64, .030), (66, -.062), (68, .078)))
    s["p0"] = -hd - .004 * np.sin(bt * 9) * smooth(68, 69, bt) * (1 - smooth(70, 71, bt))
    s["p1"] = .16 * outx((fr - 60 * B) / 9) + .012 * np.sin(bt * 7) * smooth(60, 60.5, bt) * (1 - smooth(62.5, 63.5, bt)) + .02 * outx((fr - 64 * B) / 9) + .09 * outx((fr - 66 * B) / 9) - .02 * outx((fr - 68 * B) / 9)
    s["p2"] = np.sin(bt * np.pi / 2)
    s["p3"] = .30 + .95 * ((np.maximum(bt - 60.5, 0) / 4) % 1) ** .8
    s["kf"] = e(4) * (.012 + .030 * outx((fr - 64 * B) / 9) + .030 * outx((fr - 66 * B) / 9) + .035 * outx((fr - 68 * B) / 9))
    # 5 円相は、一小節で一気に
    s = st[5]
    s["p0"] = 1.03 * smooth(76.9, 80.2, bt) ** .85
    s["p1"] = outx((bt - 80.0) / 1.8) * (bt >= 80)                   # 輪の中へ、空がにじんで広がる
    s["p2"] = outx((bt - 80.4) / 2.6) + .035 * spring((bt - 82) * B / 60, .8, 1.4)
    s["p3"] = -.42 * (1 - outx((bt - 80.4) / 3.0))
    s["kf"] = .055 * smooth(72, 86, bt)
    s = st[6]
    s["p0"] = .55 + .75 * np.exp(-((bt - 97.2) / 1.0) ** 2) + .85 * np.exp(-((bt - 101.2) / 1.1) ** 2)
    s["kf"] = .07 * push(6) * e(6)
    s = st[7]
    s["p0"] = .010 * np.sin((bt - 116) * np.pi / 4)
    s["p1"] = np.zeros(len(fr))
    s["kf"] = .035 * push(7) * e(7)
    s["kn"] = .055 * push(7) * e(7)
    s["p2"] = smooth(116.5, 122, bt) * (1 - smooth(128.2, 130.6, bt))     # 日が沈み、月が光りだす
    s["p3"] = np.clip((bt - 118) / 9.6, 0, 1)                            # 雁が渡る
    s = st[8]
    s["p0"] = bt - 137.0                                                 # 窓に灯がともる
    s["p2"] = .42 * smooth(135, 139, bt)
    s["p3"][:] = 1
    s = st[9]
    x = smooth(145, 160, bt)
    s["kn"] = (.02 + .62 * x ** 1.3) * e(9)
    s["kf"] = .055 * x * e(9)
    s["lt"] = (.35 + .65 * smooth(146, 153, bt)) * (1 - smooth(160, 162, bt))
    for n, lag in (("p0", 0.), ("p1", .5)):                               # 毛槍:二拍ごとに、ぐっと一段ずつ上がる(右は半拍おくれて)
        up = np.zeros(len(bt))
        for i, v in enumerate((148, 150, 152, 154)):
            d = np.clip(bt - v - lag, 0, None)
            up += .25 * (1 - np.exp(-d * 5.5) * np.cos(d * 6.5)) * (d > 0)
        s[n] = .215 * (1 - up) * (bt < 160)
    # 10 大はし:AI の絵と同じ構図で受け取り、笠を追って一度だけ寄る。180拍から雨空へ見上げ、右下がりの岸の線を庄野の坂へ渡す
    s = st[10]
    c = cams["D"]
    kick = c[:, 2] / np.exp(np.interp(bt, [160, 164, 168, 180, 184, 188], np.log([1.46, 1.07, 1.10, 1.05, 1.04, 1.05])))
    w = smooth(168.6, 176.4, bt) ** .9
    up = smooth(179.7, 184.4, bt)
    for i, n in enumerate(("sx", "sy", "sz")):
        f = np.log if i == 2 else (lambda v: v)
        p = f(SCAN10[0][i]) + (f(SCAN10[1][i]) - f(SCAN10[0][i])) * up
        base = f(c[:, 2] / kick) if i == 2 else c[:, i]
        s[n] = base + (p - base) * w
    s["sy"] -= .012 * smooth(176, 180, bt) * (1 - up) + .012 * up + .018 * np.clip(bt - 184, 0, 1)
    s["sz"] = np.exp(s["sz"]) * kick
    edge = np.loadtxt(ROOT / "work" / "plates" / "10.edge")              # AI の絵の灰色の両わきを、原画の続きで埋める
    m = (bt >= MORPH[9][0]) & (bt < MORPH[9][1])
    s["p0"][:], s["p1"][:] = -1, 2
    s["p0"][m] = np.where(s["ai"][m] < edge[0, 0], -1, np.interp(s["ai"][m], edge[:, 0], edge[:, 1]))
    s["p1"][m] = np.where(s["ai"][m] < edge[0, 0], 2, np.interp(s["ai"][m], edge[:, 0], edge[:, 2]))
    s = st[12]
    s["p0"] = np.where(bt < 200, -1, -.03 + 1.2 * outx((fr - 200 * B + 1) / 13))
    for b0 in (204, 208, 211.6):                                         # 稲妻は、鳴るたびに走りなおす
        s["p0"] = np.where(bt >= b0, -.03 + 1.2 * outx((fr - b0 * B + 1) / 9), s["p0"])
    s["p2"] = np.clip(.45 * smooth(200.3, 202.5, bt) + .25 * smooth(204.3, 206.5, bt) + .30 * smooth(208.3, 210.5, bt), 0, 1) * (1 - smooth(212, 213.4, bt))
    s["p1"] = .012 * np.maximum(bt - 196, 0) + .010 * np.maximum(bt - 204, 0)
    s["kf"] = .05 * smooth(200, 214, bt)

    # ── 天気
    g = {n: np.zeros(len(fr)) for n in GL}
    g["gt"] = fr / FPS
    g["blur"][:] = 1
    sw10 = MORPH[10][0] * B + 12                                          # 雨の筋に沿って、大はしの空から庄野の坂へ入れ替わる所
    r1 = ramp(at(9, 46), 167 * B, sw10 - 10, sw10)
    r2 = .85 * smooth(sw10, sw10 + 12, fr) * (1 - smooth(196 * B, 198 * B, fr)) * (1 + .25 * np.exp(-((bt - 190.4) / .8) ** 2) + .25 * np.exp(-((bt - 193.6) / .8) ** 2))
    g["rain"] = np.where(fr < sw10, r1, r2)
    g["rsl"] = np.where(fr < sw10, .13, .5)
    g["snow"] = ramp(at(7, 52), 136 * B, 146.5 * B, 147.5 * B)
    g["wind"] = ramp(92.6 * B, 95 * B, 105 * B, at(6, 52)) * (.75 + .35 * np.exp(-((bt - 97.5) / 1.2) ** 2) + .35 * np.exp(-((bt - 101.5) / 1.2) ** 2))
    g["wind"] = np.clip(g["wind"], 0, 1)
    g["gold"] = ramp(33 * B, 37 * B, 50 * B, 53.5 * B)
    g["spray"] = smooth(-6, -.5, bt) * (1 - smooth(9, 11, bt)) * (.75 + 1.1 * np.where(bt < 0, 0, np.exp(-np.maximum(bt, 0) / 2.2))) + (.9 * np.exp(-np.maximum(bt - 11.7, 0) / 1.6) * smooth(11.4, 11.9, bt))
    g["lid"] = np.where((bt >= 55.62) & (bt < 56), 1, np.where((bt >= 56) & (bt < 57), 1 - outx((fr - 56 * B + 1) / 16), 0))
    g["lid"][g["lid"] < .004] = 0
    g["sheet"] = np.clip((bt - 109.12) / 1.80, 0, 1)
    gust = 2600 * (np.exp(-((bt - 140.4) / .75) ** 2) + .7 * np.exp(-((bt - 142.6) / .6) ** 2)) * (bt > 134) * (bt < 147)
    g["swx"] = np.cumsum(gust) / FPS
    q = fr.astype(float)
    for b, amp, dec in ((196, .9, 14), (200, 1.0, 11), (200.35, .8, 9), (204, .55, 9), (204.3, .4, 8), (208, .9, 12), (208.3, .7, 14), (211.6, .5, 10)):
        t0 = b * B
        g["flash"] = np.maximum(g["flash"], amp * np.where(q < t0, np.exp(-((q - t0) / 1.3) ** 2), np.exp(-np.maximum(q - t0, 0) / dec)))

    # ── 1コマずつ、どの場面を映すか決める
    rows = np.zeros((T, len(SC) * 2 + len(GL)), np.float32)
    for n in range(T):
        f = n - T if n >= FX[5][0] * B else n          # 最後の波の舞台は、始まりの前として描く
        i, i12 = f - F0, n - F0
        b = n / B
        fx = next((x for x, (p, q1) in FX.items() if p <= b < q1), 0)
        if fx:
            ka, kb = FXS[fx]
        else:
            ka = next((k for k, (p, q1) in LIVE.items() if p <= b < q1), None)
            if ka is None:
                m = next(k for k, (p, q1) in MORPH.items() if p <= b < q1)
                ka = m if n < st[m]["k_switch"] else m + 1
            kb = 0
        ia = i12 if fx == 5 else i
        rows[n, :len(SC)] = [st[ka][c][ia] for c in SC]
        if kb:
            rows[n, len(SC):2 * len(SC)] = [st[kb][c][i] for c in SC]
        rows[n, 2 * len(SC):] = [g[c][i] for c in GL]
        rows[n, 2 * len(SC) + 9] = g["flash"][i12]
        rows[n, 2 * len(SC)] = fx
        rows[n, 2 * len(SC) + 1] = n - FX[fx][0] * B if fx else 0
    with open(OUT / "score.f32", "wb") as fo:
        fo.write(np.array(rows.shape, np.int32).tobytes())
        fo.write(rows.tobytes())
    scenes = {"total": T, "fps": FPS, "beat": B, "live": LIVE, "morph": MORPH, "fx": FX,
              "cues": {str(k): [[f, at(k, f)] for f in range(CUT_START.get(k, 1), CUT_END.get(k, 120), 6)] for k in MORPH}}
    (Path(__file__).parent / "scenes.json").write_text(json.dumps(scenes))
    print(f"1周 {T} コマ = {T / FPS:.2f} 秒、{T // B} 拍")
    for k in MORPH:
        v = np.diff(paths[k])
        print(f"  変身{k}: 1コマに進む量 最大 {v.max():.2f}")


if __name__ == "__main__":
    main()
