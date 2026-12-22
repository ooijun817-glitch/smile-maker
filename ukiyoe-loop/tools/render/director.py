"""全編の演出表を作る。1行=1コマ(1秒60コマ)。描画は film.c が行う。

    python3 tools/render/director.py            # work/film/score.txt と scenes.json を作る

考え方:
- 場面が原画に着いたら、同じ構図の高精細な原画に切り替え、数秒「生きた絵」として見せる(LIVE)
- 次の絵への変身は、AI で作った動画を使う(MORPH)。速さは出入りでゆるめる
- カメラは全編で1台。原画の上も変身の間も、同じカメラが止まらずに動き続ける
- ずらし(波・雲・柳など)は原画と AI の両方に同じだけかけるので、切り替わりが重ならない
"""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "work" / "film"
FPS = 60
START = [0, 122, 243, 364, 485, 606, 727, 847, 967, 1087, 1207, 1327]  # 24コマ版での区間の始まり
FADE = 28  # 原画と AI を入れ替えるコマ数

# 原画を見せる秒数
LIVE = {1: 3.6, 2: 2.6, 3: 2.4, 4: 3.0, 5: 1.6, 6: 2.8, 7: 2.8, 8: 3.0, 9: 2.6, 10: 3.2, 11: 2.6, 12: 2.8}
END = START[1:] + [1447]
# 変身に使う範囲。ふつうは区間の最初から最後まで(どちらも原画と同じ絵なので、入れ替えても二重に写らない)。
# 大はし(縦長)の前後だけは、雨の筋で入れ替えるので途中から・途中まで使う(区間の中のコマ)
CUT_END = {9: 78}
CUT_START = {10: 8}
# 薄い重なりで場面が替わる弱い所は、足早に通りすぎる (始まり, 終わり, 速さ)
HURRY = {5: (40, 60, 1.5), 8: (48, 62, 1.5), 11: (40, 54, 1.7), 12: (36, 50, 1.7)}
# カメラ (横, 縦, 寄り, 傾き)。原画の始まりと終わり
CAM = {1: [(.50, .50, 1.035, 0), (.445, .455, 1.17, -.006)], 2: [(.50, .50, 1.03, 0), (.55, .465, 1.14, .004)],
       3: [(.50, .50, 1.25, 0), (.53, .455, 1.46, .030)], 4: [(.50, .60, 2.34, 0), (.521, .375, 2.64, -.004)],
       5: [(.50, .46, 1.50, 0), (.51, .43, 1.70, 0)], 6: [(.50, .50, 1.03, 0), (.43, .45, 1.17, .004)],
       7: [(.50, .50, 1.03, 0), (.565, .45, 1.18, 0)], 8: [(.50, .50, 1.03, 0), (.46, .53, 1.16, 0)],
       9: [(.50, .51, 1.03, 0), (.50, .435, 1.18, 0)], 10: [(.50, .50, 1.10, 0), (.50, .50, 1.04, 0)],
       11: [(.50, .50, 1.03, 0), (.43, .47, 1.17, -.004)], 12: [(.50, .50, 1.03, 0), (.56, .46, 1.17, 0)]}
# 変身の途中のカメラ(区間の中のコマ: 位置)
CAM_MID = {1: {40: (.5, .5, 1.03, 0)}, 2: {36: (.5, .5, 1.08, 0), 60: (.5, .5, 1.25, 0)}, 3: {36: (.5, .5, 1.04, 0), 68: (.5, .5, 1.04, 0), 86: (.52, .46, 1.75, 0)},
           4: {48: (.50, .42, 2.34, 0), 78: (.5, .47, 1.75, 0)}, 5: {30: (.5, .5, 1.08, 0), 70: (.5, .5, 1.03, 0)}, 6: {50: (.5, .5, 1.04, 0)},
           7: {64: (.5, .5, 1.05, 0)}, 8: {55: (.5, .5, 1.05, 0)}, 9: {40: (.5, .5, 1.04, 0)}, 10: {60: (.5, .5, 1.03, 0)},
           11: {50: (.5, .5, 1.04, 0)}, 12: {50: (.5, .5, 1.05, 0)}}
# 大はし(縦長の絵)だけは、原画の上を別のカメラで、空の雨から橋へ見下ろしていく
SCAN10 = [(.50, .255, 2.30, 0), (.50, .70, 2.34, 0)]


def smooth(a, b, x):
    x = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return x * x * (3 - 2 * x)


def pchip(xs, ys, x):
    """行き過ぎない、なめらかな曲線。"""
    xs, ys = np.array(xs, float), np.array(ys, float)
    h, d = np.diff(xs), np.diff(ys) / np.diff(xs)
    m = np.zeros(len(xs))
    for i in range(1, len(xs) - 1):
        if d[i - 1] * d[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    i = np.clip(np.searchsorted(xs, x, "right") - 1, 0, len(h) - 1)
    t = (x - xs[i]) / h[i]
    return ((1 + 2 * t) * (1 - t) ** 2 * ys[i] + t * (1 - t) ** 2 * h[i] * m[i] + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * h[i] * m[i + 1])


def ai_index(k, f):
    """区間 k の f コマ目が、60コマ版の何番目か。"""
    return 2.5 * (START[k - 1] + f - (0 if k == 1 else 1))


def morph_path(k, motion):
    """変身の間、出力の1コマごとに AI の何番目を映すか。

    両端は時間をほぼ止めて原画と入れ替え、動きの少ない所は早送り、激しすぎる所は少しゆるめる。
    """
    f0 = CUT_START.get(k)
    a = 2.5 * (START[k - 1] if f0 is None else START[k - 1] + f0 - 1)
    f1 = CUT_END.get(k)
    b = 2.5 * (END[k - 1] - 1 if f1 is None else START[k - 1] + f1 - 1)
    q = np.arange(a, b + 1e-6, .25)
    m = np.interp(q / 2.5, np.arange(len(motion)), motion)
    sp = np.interp(m, [.4, 1.4, 12, 25], [2.4, 1.0, 1.0, .78])
    if k in HURRY:
        x0, x1, v = HURRY[k]
        x0, x1 = ai_index(k, x0), ai_index(k, x1)
        sp *= 1 + (v - 1) * smooth(x0 - 8, x0 + 4, q) * (1 - smooth(x1 - 4, x1 + 8, q))
    ker = np.exp(-(np.arange(-60, 61) / 26.0) ** 2)
    sp = np.convolve(np.pad(sp, 60, "edge"), ker / ker.sum(), "valid")
    mid = (a + b) / 2

    def half(start, step, hold):
        """端から真ん中へ向かって進める。hold コマの間はほとんど止めておく。"""
        out, x, n = [], start, 0
        while (x - mid) * step < 0:
            out.append(x)
            g = .03 + .97 * float(smooth(hold - 6, hold + 24, n)) if hold else .5 + .5 * float(smooth(0, 24, n))
            x += step * g * float(np.interp(x, q, sp))
            n += 1
        return out

    head = half(a, 1, FADE if f0 is None else 0)
    tail = half(b, -1, FADE if f1 is None else 0)[::-1]
    return np.array(head + tail)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    tl = np.load(ROOT / "work" / "smooth" / "tl.npy").astype(np.float32)
    motion = np.abs(np.diff(tl, axis=0)).mean((1, 2))
    # カクつきを均した速さにする(止まりコマと動きコマの平均)
    motion = np.convolve(np.pad(motion, (6, 6 + 1447 - len(motion)), "edge"), np.ones(13) / 13, "valid")
    # まず並べる。L1 のまんなかから始め、L1 のまんなかで終わる(くり返しの継ぎ目を原画の上に置く)
    pos, items = 0, []
    for k in list(range(1, 13)) + [1]:
        n = round(LIVE[k] * FPS)
        items.append(("L", k, pos, pos + n))
        pos += n
        if len(items) == 25:
            break
        idx = morph_path(k, motion)
        m = len(idx)
        items.append(("M", k, pos, pos + m, idx))
        pos += m
    half = round(LIVE[1] * FPS) // 2
    total = items[-1][2] - 0
    T = total  # 1周のコマ数(L1 の始まりから次の L1 の始まりまで)
    N = pos
    # カメラの節目
    kx, kc = [], []
    for it in items:
        if it[0] == "L":
            kx += [it[2], it[3]]
            kc += CAM[it[1]]
        else:
            for f, c in CAM_MID[it[1]].items():
                kx.append(it[2] + int(np.searchsorted(it[4], ai_index(it[1], f))))
                kc.append(c)
    x = np.arange(N)
    kc = np.array(kc, float)
    # 前後に1周分のつながりを足して、継ぎ目でも速さがそろうようにする
    n1 = sum(1 for v in kx if v < T)
    ex = [v - T for v in kx[n1 - 3:n1]] + kx + [v + T for v in kx[2:4]]
    ec = np.concatenate([kc[n1 - 3:n1], kc, kc[2:4]])
    cam = np.stack([pchip(ex, np.log(ec[:, i]) if i == 2 else ec[:, i], x) for i in range(4)], 1)
    cam[:, 2] = np.exp(cam[:, 2])
    lim = .5 - .5 / cam[:, 2] - .004
    lim = np.maximum(lim, 0)
    cam[:, 0] = np.clip(cam[:, 0], .5 - lim, .5 + lim)
    cam[:, 1] = np.clip(cam[:, 1], .5 - lim, .5 + lim)

    k_of, ai, ws = np.zeros(N, int), np.full(N, -1.0), np.ones(N)
    t = np.zeros(N)
    e = np.zeros(N)
    env = {n: np.zeros(N) for n in ("rain", "snow", "wind", "spray", "fl")}
    lit = np.zeros(N)
    scan = cam[:, :3].copy()
    where = {}
    for i, it in enumerate(items):
        if it[0] == "L":
            _, k, s, z = it
            k_of[s:z] = k
            where.setdefault(k, (s, z))
        else:
            _, k, s, z, idx = it
            mid = (s + z) // 2
            k_of[s:mid], k_of[mid:z] = k, k % 12 + 1
            ai[s:z] = idx
            r = np.arange(z - s)
            ws[s:z] = np.maximum(1 - smooth(0, FADE, r), smooth(z - s - FADE - 1, z - s - 1, r))

    def at(k, f):
        it = next(q for q in items if q[0] == "M" and q[1] == k)
        return it[2] + int(np.searchsorted(it[4], ai_index(k, f)))

    for it in items:
        if it[0] != "L":
            continue
        _, k, s, z = it
        a, b = s - FADE, z + 66
        r = slice(max(0, a), min(N, b))
        xx = np.arange(N)[r]
        ok = k_of[r] == k
        t[r] = np.where(ok, (xx - a) / FPS, t[r])
        # 1枚目は2回出る(くり返しの前後)。同じ値になるので継ぎ目は一致する
        e[r] = np.where(ok, smooth(a, s + 30, xx) * (1 - smooth(z - 4, b, xx)), e[r])
        lit[r] = np.where(ok, smooth(a, s + 40, xx) * (1 - smooth(z - 20, z + 24, xx)), lit[r])

    def ramp(name, a0, a1, b0, b1, v=1.0):
        q = np.arange(N)
        env[name] = np.maximum(env[name], v * smooth(a0, a1, q) * (1 - smooth(b0, b1, q)))

    L = where
    ramp("wind", at(5, 60), L[6][0], L[6][1] + 20, at(6, 50))
    ramp("snow", at(7, 52), L[8][0], L[8][1], at(8, 48))
    sw10 = int(np.flatnonzero(k_of == 11)[0])
    ramp("rain", at(9, 52), L[10][0] - 20, sw10 - 40, sw10 - 4)
    ramp("rain", sw10 + 4, sw10 + 60, L[11][1] + 10, at(11, 42), .85)
    ramp("spray", -10 ** 6, -10 ** 6 + 1, L[1][1] + 10, L[1][1] + 70)
    ramp("spray", T - 50, T + 30, 10 ** 6, 10 ** 6 + 1)
    q = np.arange(N, dtype=float)
    s12, z12 = L[12]
    for t0, amp in ((s12 + 34, .95), (s12 + 43, .7), (s12 + 112, .9), (s12 + 119, .6), (at(12, 37), 3.2), (at(12, 41), 2.4)):
        env["fl"] = np.maximum(env["fl"], amp * np.where(q < t0, np.exp(-((q - t0) / 1.6) ** 2), np.exp(-(q - t0) / (9 if amp < 1 else 16))))
    env["fl"][k_of != 12] = 0
    lit[(k_of == 12) & (env["fl"] > .02)] = 1
    s, z = L[10]
    u = np.clip((q - (s - FADE)) / (z - s + 2 * FADE), 0, 1)
    u = u + .12 * np.sin(2 * np.pi * u) * -.5
    m = k_of == 10
    for c in range(3):
        scan[m, c] = (SCAN10[0][c] + (SCAN10[1][c] - SCAN10[0][c]) * u)[m]

    # 1周ぶんを、L1 のまんなかから切り出す
    lines = []
    for n in range(half, half + T):
        gt = n / FPS
        lines.append(f"{k_of[n]} {ai[n]:.4f} {ws[n]:.4f} {cam[n,0]:.6f} {cam[n,1]:.6f} {cam[n,2]:.6f} {cam[n,3]:.6f} {t[n]:.4f} {e[n]:.4f} "
                     f"{env['rain'][n]:.4f} {env['snow'][n]:.4f} {env['wind'][n]:.4f} {env['spray'][n]:.4f} {env['fl'][n]:.4f} {gt:.4f} {lit[n]:.4f} "
                     f"{scan[n,0]:.6f} {scan[n,1]:.6f} {scan[n,2]:.6f}")
    (OUT / "score.txt").write_text("\n".join(lines) + "\n")
    scenes = {"total": T, "fps": FPS,
              "live": {k: [v[0] - half, v[1] - half] for k, v in where.items()},
              "morph": {it[1]: [it[2] - half, it[3] - half] for it in items if it[0] == "M"},
              "flash": [int(v - half) for v in (s12 + 34, s12 + 112, at(12, 37))]}
    # 音楽づくりのための目印:区間 k の f コマ目(6コマおき)が、できあがりの何コマ目に映るか
    scenes["cues"] = {str(k): [[f, (at(k, f) - half) % T] for f in range(CUT_START.get(k, 1), CUT_END.get(k, 120), 6)] for k in range(1, 13)}
    (OUT / "scenes.json").write_text(json.dumps(scenes, indent=1))
    (Path(__file__).parent / "scenes.json").write_text(json.dumps(scenes))  # 保存しておく(make_music.py が読む)
    v = np.hypot(np.diff(cam[:, 0]), np.diff(cam[:, 1])) + np.abs(np.diff(np.log(cam[:, 2])))
    print(f"1周 {T} コマ = {T / FPS:.2f} 秒。原画 {sum(LIVE.values()):.1f} 秒。カメラの1コマの動きの最大 {v.max():.5f}")


if __name__ == "__main__":
    main()
