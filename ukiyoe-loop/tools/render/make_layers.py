"""原画を「手前」と「奥」に切り分ける。奥は、手前に隠れていた所を周りの色や雲で描き足しておく。

    python3 tools/render/make_layers.py [番号 ...]

出力 work/plates/: NN_f.gray(手前の型)、NN_b.rgb(描き足した奥)、NN_n.gray(いちばん手前の型。ある絵だけ)
"""
import ctypes
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "work" / "plates"
W, H = 2628, 1770
LIB = ctypes.CDLL(str(ROOT / "work" / "bin" / "fill.so"))


def plate(k):
    return np.fromfile(D / f"{k:02d}_s.rgb", np.uint8).reshape(H, W, 3)


def flood(ok, seeds):
    ok = np.ascontiguousarray(ok.astype(np.uint8))
    s = np.array([(int(x * W), int(y * H)) for x, y in seeds], np.int32)
    out = np.zeros((H, W), np.uint8)
    LIB.flood(ok.ctypes.data_as(ctypes.c_void_p), W, H, s.ctypes.data_as(ctypes.c_void_p), len(s), out.ctypes.data_as(ctypes.c_void_p))
    return out > 0


def drop(m, n):
    m = np.ascontiguousarray(m.astype(np.uint8) * 255)
    LIB.drop(m.ctypes.data_as(ctypes.c_void_p), W, H, n)
    return m > 0


def im(m):
    return Image.fromarray(m.astype(np.uint8) * 255)


def grow(m, r):
    q = im(m)
    f = ImageFilter.MaxFilter if r > 0 else ImageFilter.MinFilter
    r = abs(r)
    while r > 0:
        q = q.filter(f(min(r, 3) * 2 + 1))
        r -= 3
    return np.asarray(q) > 127


def close(m, r):
    return grow(grow(m, r), -r)


def poly(*shapes):
    """0〜1 の座標の多角形"""
    q = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(q)
    for s in shapes:
        d.polygon([(x * W, y * H) for x, y in s], fill=255)
    return np.asarray(q) > 127


def soften(m, r=.9):
    return np.asarray(im(m).filter(ImageFilter.GaussianBlur(r)))


def pushpull(a, hole):
    """穴を、まわりの色でなめらかに埋める"""
    c = np.where(hole[..., None], 0, a).astype(np.float32)
    w = (~hole).astype(np.float32)
    st = []
    while max(w.shape) > 1:
        st.append((c, w))
        h2, w2 = (w.shape[0] + 1) // 2, (w.shape[1] + 1) // 2
        pc = np.pad(c, ((0, h2 * 2 - c.shape[0]), (0, w2 * 2 - c.shape[1]), (0, 0)))
        pw = np.pad(w, ((0, h2 * 2 - w.shape[0]), (0, w2 * 2 - w.shape[1])))
        sw = pw.reshape(h2, 2, w2, 2).sum((1, 3))
        sc = pc.reshape(h2, 2, w2, 2, 3).sum((1, 3))
        k = np.minimum(1, sw) / np.maximum(sw, 1e-6)
        c, w = sc * k[..., None], np.minimum(1, sw)
    f = c / np.maximum(w, 1e-6)[..., None]
    for c, w in reversed(st):
        up = np.stack([np.asarray(Image.fromarray(f[..., i]).resize((w.shape[1], w.shape[0]), Image.BICUBIC)) for i in range(3)], -1)
        f = c + up * (1 - w)[..., None]
    return np.clip(f, 0, 255)


def grain(a, hole, amp=1.0):
    """埋めた所に、大波の無地の空から紙のざらつきを借りてくる(貼り目が見えないよう、鏡のように折り返す)"""
    x, y, w, h = int(.63 * W), int(.18 * H), int(.24 * W), int(.12 * H)
    t = plate(1)[y:y + h, x:x + w].astype(np.float32)
    lo = np.asarray(Image.fromarray(t.astype(np.uint8)).filter(ImageFilter.GaussianBlur(5))).astype(np.float32)
    g = np.clip(t - lo, -9, 9)
    g = np.concatenate([g, g[:, ::-1]], 1)
    g = np.concatenate([g, g[::-1]], 0)
    g = np.tile(g, (H // g.shape[0] + 1, W // g.shape[1] + 1, 1))[:H, :W]
    return g * amp * hole[..., None]


def rowcopy(a, hole, shifts):
    """穴を、同じ高さの別の場所の絵で埋める(雲の続きを描き足すのに使う)"""
    out, left = a.copy(), hole.copy()
    xs = np.arange(W)
    for s in shifts:
        q = xs + int(s * W)
        good = (q >= 0) & (q < W)
        src_ok = np.zeros_like(hole)
        src_ok[:, good] = ~hole[:, q[good]]
        use = left & src_ok
        yy, xx = np.nonzero(use)
        out[yy, xx] = a[yy, xx + int(s * W)]
        left &= ~use
    return out, left


def blur(a, r):
    """小数のままぼかす(箱でならすのを3回)"""
    n = max(1, round(r * .98))
    o = np.asarray(a, np.float64)
    for ax in (0, 1):
        for _ in range(3):
            pad = [(n + 1, n) if i == ax else (0, 0) for i in range(o.ndim)]
            c = np.cumsum(np.pad(o, pad, "edge"), ax)
            k = o.shape[ax]
            o = (np.take(c, np.arange(2 * n + 1, 2 * n + 1 + k), ax) - np.take(c, np.arange(0, k), ax)) / (2 * n + 1)
    return o.astype(np.float32)


def redsky(a, f, hole):
    """赤富士の、山で隠れた空を描き足す。青の地を広げ、切れた雲は先まで筆を足し、すき間に同じ高さの雲を写す"""
    r = np.random.default_rng(36)
    A = a.astype(np.float32)
    R, B = A[..., 0], A[..., 2]
    big = drop(hole, 400000)
    for y in range(H):                                                # 山の中は、すべて穴にする
        x = np.flatnonzero(big[y])
        if len(x):
            big[y, x[0]:x[-1] + 1] = True
    mount = grow(big, 6)                                             # 稜線の墨の線も残さない
    sign = poly([(.019, .045), (.126, .045), (.126, .365), (.019, .365)])     # 題字の札と署名の裏
    big = mount | sign
    cloud = (R - B > 6) & (R > 150) & ~big
    lum = A @ np.array([.3, .59, .11], np.float32)
    for y in range(int(.165 * H)):                                    # 上のほうの、青くかすんだ雲
        q = lum[y, ~big[y]]
        lo, hi = np.percentile(q, 30), np.percentile(q, 99)
        cloud[y] = (lum[y] > lo + .5 * (hi - lo)) & ~big[y] & (hi - lo > 26)
    cloud = drop(cloud, 60)
    near = grow(cloud, 5) | grow(hole, 3)
    base = pushpull(a, near | big).astype(np.float32)                                     # 雲も山もない、青だけの空
    base = blur(base, 14)
    x0, y0, w, h = int(.712 * W), int(.080 * H), int(.165 * W), int(.075 * H)      # 山頂の上の、雲のない青
    t = A[y0:y0 + h, x0:x0 + w]
    t = np.clip(t - blur(t, 9), -16, 16)
    t = np.concatenate([t, t[:, ::-1]], 1)
    t = np.concatenate([t, t[::-1]], 0)
    tex = np.tile(t, (H // t.shape[0] + 1, W // t.shape[1] + 1, 1))[:H, :W]
    out = np.where(big[..., None], base + tex, A)
    # 雲の色:その高さの雲の色
    rows = np.zeros((H, 3), np.float32)
    ok = np.zeros(H, bool)
    for y in range(H):
        q = cloud[y] & ((R[y] > 185) | (y < .165 * H))
        if q.sum() > 40:
            rows[y], ok[y] = np.median(A[y][q], 0), True
    yy = np.arange(H)
    rows = np.stack([np.interp(yy, yy[ok], rows[ok, i]) for i in range(3)], 1)
    rows = np.stack([np.convolve(np.pad(rows[:, i], 20, "edge"), np.ones(41) / 41, "valid") for i in range(3)], 1)
    # 下のほうは、もう雲ではなく、一面のかすみ
    frac = np.array([cloud[y, ~big[y]].mean() if (~big[y]).any() else 1. for y in range(H)])
    frac = np.maximum.accumulate(np.convolve(np.pad(frac, 30, "edge"), np.ones(61) / 61, "valid") * (yy > .5 * H))
    fog = np.clip((frac - .72) / .2, 0, 1)[:, None, None]
    out = np.where(big[..., None], out + (rows[:, None] + tex * .55 - out) * fog, out)
    ss = 2
    art = Image.new("L", (W * ss, H * ss), 0)
    d = ImageDraw.Draw(art)

    def edge(p, q, bump, n=None):
        """p から q へ、雲のもこもこした縁"""
        m = max(6, int(np.hypot(q[0] - p[0], q[1] - p[1]) / 7)) if n is None else n
        u = np.linspace(0, 1, m)
        nz = np.convolve(r.standard_normal(m + 4), np.ones(5) / 5, "valid") * bump * np.sin(np.pi * u) ** .5
        return [(p[0] + (q[0] - p[0]) * v, p[1] + (q[1] - p[1]) * v ** 3.2 + k) for v, k in zip(u, nz)]
    for part, sg in ((mount, 1), (mount, -1), (sign, 1), (sign, -1)):      # 左の縁は右へ、右の縁は左へ描き足す
        ys = [y for y in range(H) if part[y].any() and (sg > 0 or not part[y, -1])]
        e = {y: (int(part[y].argmax()) if sg > 0 else W - 1 - int(part[y, ::-1].argmax())) for y in ys}
        ys = [y for y in ys if (e[y] > 30 if sg > 0 else e[y] < W - 30)]
        run = []
        for y in ys + [10 ** 6]:
            hit = y < H and cloud[y, np.clip(e[y] - sg * np.arange(3, 11), 0, W - 1)].mean() > .5
            if hit:
                run.append(y)
                continue
            if len(run) > 3:
                yt, yb = run[0], run[-1]
                h = yb - yt
                n = int(np.clip(h * r.uniform(3.0, 8.0), 50, 430))
                tip = (max(e[yt] * sg, e[yb] * sg) * sg + sg * n, yt + h * r.uniform(.35, .7))
                top = edge((e[yt] - sg * 8, yt), tip, 6)
                bot = edge((e[yb] - sg * 8, yb), tip, 3.5)[::-1]
                d.polygon([(x * ss, v * ss) for x, v in top + bot], fill=255)
            run = []
    ext = np.asarray(art.resize((W, H), Image.BOX)).astype(np.float32) / 255
    done = (ext > .3) | cloud
    # すき間に、同じ高さの、切れていない雲を写す
    lab = cloud & ~grow(hole, 6)
    small = np.asarray(im(lab)) > 0
    seen = np.zeros_like(lab)
    pieces = []
    for y in range(int(.17 * H), int(.72 * H), 9):
        for x in range(8, W - 8, 14):
            if not small[y, x] or seen[y, x]:
                continue
            st, pts = [(y, x)], []
            seen[y, x] = True
            while st:
                cy, cx = st.pop()
                pts.append((cy, cx))
                for vy, vx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                    if 0 <= vy < H and 0 <= vx < W and small[vy, vx] and not seen[vy, vx]:
                        seen[vy, vx] = True
                        st.append((vy, vx))
            pts = np.array(pts)
            (py0, px0), (py1, px1) = pts.min(0), pts.max(0)
            if not st and len(pts) > 1500 and px0 > 4 and px1 < W - 4 and px1 - px0 < 900 and not grow(hole, 9)[pts[:, 0], pts[:, 1]].any():
                pieces.append((pts, py0, px0, py1, px1))
    r.shuffle(pieces)
    put = np.zeros((H, W), np.float32)
    cnt = 0
    for turn in range(40):
        for pts, py0, px0, py1, px1 in pieces:
            dx = int(r.integers(0, W)) - px0
            dy = int(r.integers(-150, 151))
            q = pts + [dy, dx]
            if q[:, 1].min() < 0 or q[:, 1].max() >= W or not big[q[:, 0], q[:, 1]].all():
                continue
            box = done[max(0, py0 + dy - 13):py1 + dy + 14, max(0, px0 + dx - 26):px1 + dx + 27]
            if box.any() and (grow_box(done, q) or box.mean() > .5):
                continue
            put[q[:, 0], q[:, 1]] = 1
            done[q[:, 0], q[:, 1]] = True
            cnt += 1
    print("  写した雲", cnt, "/ 種類", len(pieces))
    put = np.asarray(Image.fromarray((put * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(.9))).astype(np.float32) / 255
    al = np.maximum(ext, put) * big
    ink = np.clip(np.asarray(Image.fromarray((al * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(3))).astype(np.float32) / 255 - al, 0, 1) * big
    out = out * (1 - .22 * ink[..., None])                             # 版の縁に、ほんの少し青がたまる
    out = out + (rows[:, None] + tex * .55 - out) * al[..., None]
    return np.where(big[..., None], out, A), big


def grow_box(m, q, ry=11, rx=22):
    """写す場所のまわりに、もう雲があるか"""
    for oy, ox in ((0, 0), (ry, 0), (-ry, 0), (0, rx), (0, -rx), (ry, rx), (-ry, -rx), (ry, -rx), (-ry, rx)):
        if m[np.clip(q[:, 0] + oy, 0, H - 1), np.clip(q[:, 1] + ox, 0, W - 1)].any():
            return True
    return False


SOFT = {}


def layer(k):
    """(手前の型, 奥の絵, いちばん手前の型 か None)"""
    a = plate(k)
    R, G, B = [a[..., i].astype(np.int16) for i in range(3)]
    L = (R + G + B) / 3
    near = None
    if k == 1:
        px = lambda *p: [(x / 800, y / 539) for x, y in p]
        wall = poly(px((0, 200), (60, 200), (80, 184), (115, 156), (155, 117), (200, 81), (245, 63), (290, 55), (325, 65), (345, 92), (362, 130), (395, 150), (425, 182), (425, 203),
                       (400, 193), (372, 165), (350, 140), (350, 180), (326, 200), (314, 240), (318, 280), (338, 320), (372, 362), (420, 390), (480, 411), (540, 413), (600, 405), (650, 385),
                       (705, 342), (752, 284), (800, 230), (800, 539), (0, 539)),
                    px((447, 377), (480, 396), (560, 400), (620, 377), (700, 306), (732, 288), (730, 312), (650, 384), (560, 412), (490, 408)))
        ok = ((R - B > 3) & (L > 85) | (abs(R - B) <= 14) & (L < 200) & (L > 85)) & ~wall
        sky = flood(ok, [(.7, .1), (.6, .5), (.5, .03), (.02, .1), (.45, .6)])
        ink = (B > R - 8) & (L < 178)
        claw = poly(px((330, 45), (400, 80), (490, 160), (480, 245), (440, 250), (380, 225), (350, 190), (330, 120)))
        rim = (grow(wall, 27) | grow(wall, 48) & poly(px((0, 150), (150, 30), (345, 30), (345, 90), (60, 215), (0, 215)), px((740, 180), (800, 180), (800, 260), (740, 300)))) & ~poly(px((545, 330), (560, 345), (640, 345), (620, 372), (560, 396), (480, 392), (440, 372), (380, 340), (330, 215), (345, 200)))
        # 線を少し太らせて堤防にし、空から水を流し込む。届かない所が波
        dam = wall | grow(ink & (claw | rim), 3)
        sky = flood(~dam, [(.7, .1), (.5, .03), (.02, .1), (.45, .6), (.5, .4)])
        sky = grow(sky, 3) & ~ink & ~wall
        f = ~sky & (wall | claw | rim)
        f = drop(f, 9000)                       # しぶきの点や題は奥に残す
        f &= ~poly([(.04, .05), (.095, .05), (.095, .3), (.04, .3)], [(.0, .15), (.045, .15), (.045, .33), (0, .33)], [(.565, .63), (.72, .63), (.72, .735), (.60, .735), (.565, .715)])
        b = pushpull(a, grow(f, 5))
        b += grain(a, grow(f, 5))
        return f, b, None
    if k == 2:
        mt = poly([(0, .84), (.1, .80), (.2, .745), (.3, .675), (.35, .635), (.4, .605), (.5, .49), (.6, .375), (.68, .27), (.72, .205), (.755, .172), (.80, .172), (.83, .195), (.86, .24), (.9, .315), (1, .47), (1, 1), (0, 1)])
        # 稜線:上から見て、山の色が続きはじめる高さを列ごとに探し、なめらかにする
        xx = np.arange(W)[None] / W
        rock = np.where((xx > .70) & (xx < .845), B - R < 8, (R - B > -4) & (L < 178)).astype(np.float32)
        run = np.cumsum(np.vstack([np.zeros((1, W), np.float32), rock]), 0)
        run = (run[46:] - run[:-46]) / 46
        yy = np.arange(H)[:, None]
        py = mt.argmax(0)
        ry = py.copy()
        for x in range(W):
            if x / W > .345:
                y0 = max(0, py[x] - 80)
                c = np.flatnonzero(run[y0:py[x] + 170, x] > .86)
                ry[x] = y0 + c[0] if len(c) else py[x]
        k2 = 21
        med = np.array([np.median(ry[max(0, x - k2):x + k2 + 1]) for x in range(W)])
        med = np.convolve(np.pad(med, 6, "edge"), np.ones(13) / 13, "valid")
        # 左の肩は、雪の外がわに墨の線がある。その線までが山
        lx, ly = zip(*[(1350 + x / 2, 300 + y / 2) for x, y in ((486, 830), (520, 802), (575, 745), (610, 718), (655, 660), (690, 636), (730, 588), (770, 551), (820, 518), (850, 482), (884, 450))])
        cx = np.arange(int(lx[0]), int(lx[-1]))
        med[cx] = np.minimum(med[cx], np.interp(cx, lx, ly) - 4)
        f = yy >= med + 2
        f = drop(close(f, 3), 60000)
        t = poly([(.032, .064), (.066, .064), (.066, .294), (.032, .294)]) | (poly([(.092, .17), (.118, .17), (.118, .34), (.092, .34)]) & (L < 52))
        f = f | t
        hole = grow(f, 20) | poly([(.027, .05), (.071, .05), (.071, .31), (.027, .31)], [(.086, .15), (.124, .15), (.124, .36), (.086, .36)], [(0, .75), (.05, .75), (.05, .82), (0, .82)])
        b, left = rowcopy(a, hole, [-.40, -.30, -.6, .30, -.45, .12, -.12, .45, .6, -.75, .75])
        b = np.where(left[..., None], pushpull(b, left), b)
        sky, big = redsky(a, f, hole)
        b = np.where(big[..., None], sky, b)
        return f, b, None
    if k == 4:
        ok = (abs(R - G) < 22) & (abs(G - B) < 20) & (L > 88) & (L < 172)
        bg = flood(ok, [(.33, .2), (.68, .5), (.30, .05), (.68, .9), (.60, .03), (.1, .5), (.9, .5)])
        f = drop(~close(bg, 4), 40000)
        f &= poly([(.28, 0), (.70, 0), (.70, 1), (.28, 1)])
        hole = grow(f, 6)
        side = np.broadcast_to(np.arange(W)[None] > .694 * W, hole.shape)      # 紙の右端から先は、地を描き足す
        a2 = a.copy()
        b = pushpull(a2, hole | side) + grain(a, hole | side, 1.6)
        return f & ~side | f & side, b, None
    if k == 5:
        # 和紙の目を重ねる前の絵で、無地の地と人物を分ける
        r = D / "05_raw.rgb"
        w0, h0 = map(int, (D / "05.size").read_text().split())
        base = np.asarray(Image.frombytes("RGB", (w0, h0), r.read_bytes()).resize((W, H), Image.LANCZOS)) if r.exists() else a
        g0 = np.median(base[int(.05 * H):int(.25 * H), int(.05 * W):int(.2 * W)].reshape(-1, 3), 0)
        sm = np.stack([np.asarray(Image.fromarray(base[..., i]).filter(ImageFilter.GaussianBlur(2))) for i in range(3)], -1).astype(np.float32)
        dif = np.abs(sm - g0).max(-1)
        bg = flood(dif < 21, [(.05, .1), (.95, .1), (.4, .1), (.6, .5), (.72, .3), (.3, .3)])
        f = drop(~close(bg, 3), 30000)
        f &= ~poly([(.66, 0), (.72, 0), (.72, .26), (.66, .26)])
        f |= poly([(0.5234, 0.2301), (0.5568, 0.2185), (0.5846, 0.2202), (0.6036, 0.2384), (0.6147, 0.2682), (0.6192, 0.3046), (0.6158, 0.3411), (0.6114, 0.3775), (0.5969, 0.404), (0.5345, 0.404)])      # 頭は地の色に近いので、輪郭をなぞって足す
        f = np.asarray(im(f).filter(ImageFilter.GaussianBlur(5))) > 138      # 輪郭をなめらかに
        # 地:古い紙の四角い跡をならして、一枚の和紙にする。題字は、円相に重ならない右へ移す
        txt = poly([(.655, .0), (.725, .0), (.725, .275), (.655, .275)])
        A = a.astype(np.float32)
        ink = txt & (A.mean(-1) < blur(pushpull(a, grow(f, 8) | txt).mean(-1), 6) - 16)
        hole = grow(f, 30) | grow(ink, 4)
        flat = pushpull(a, hole)
        low = blur(flat, 60)
        tone = np.median(A[int(.05 * H):int(.25 * H), int(.05 * W):int(.2 * W)].reshape(-1, 3), 0)
        fine = np.where(hole[..., None], 0, A - low)
        x0 = int(.05 * W)                                             # 和紙の目は、無地の左の余白から借りる
        t = (A - low)[:int(.60 * H), x0:x0 + int(.17 * W)]
        t = np.concatenate([t, t[:, ::-1]], 1)
        t = np.concatenate([t, t[::-1]], 0)
        tex = np.tile(t, (H // t.shape[0] + 1, W // t.shape[1] + 1, 1))[:H, :W]
        b = tone + tex
        sh = int(.128 * W)                                            # 題字
        al = np.clip((flat.mean(-1) - A.mean(-1) - 10) / 60, 0, 1) * np.asarray(im(grow(ink, 3)).filter(ImageFilter.GaussianBlur(1.2))).astype(np.float32) / 255
        al2 = np.zeros_like(al)
        al2[:, sh:] = al[:, :-sh]
        b = b + (np.array([44, 42, 38], np.float32) - b) * al2[..., None]
        # 左の袖は、紙の端で切れているので、かすれ筆で消えるようにする
        rng = np.random.default_rng(5)
        nz = np.asarray(Image.fromarray(rng.random((230, 9)).astype(np.float32)).resize((W, H), Image.BICUBIC))
        u = np.arange(W)[None] / W
        SOFT[5] = np.clip((u - .283 - .034 * nz) / .022, 0, 1)
        return f, b, None
    if k == 6:
        gr = poly([(0, .455), (.6, .455), (.7, .465), (1, .465), (1, 1), (0, 1)])
        tr = poly([(.27, 0), (.62, 0), (.62, .26), (.5, .27), (.43, .2), (.44, .3), (.36, .5), (.34, .6), (.24, .6), (.27, .3)])
        dark = (L < 150) & (B > R - 22)
        dark &= ~((np.arange(H)[:, None] < H * .12) & (L > 112))
        f = gr | drop(tr & dark, 60)
        hole = grow(f, 4)
        b = pushpull(a, hole) + grain(a, hole)
        return f, b, None
    if k == 7:
        gr = poly([(0, .50), (.1, .47), (.2, .5), (.45, .53), (.8, .53), (.9, .5), (1, .53), (1, 1), (0, 1)])
        tr = poly([(.0, .32), (.18, .3), (.23, .13), (.34, .11), (.5, .13), (.52, .02), (.62, .03), (.70, .15), (.76, .33), (.74, .46), (1, .48), (1, .56), (0, .56), (0, .44)])
        dark = (L < 128) | (R - B > 55) & (L < 135)
        dark &= ((np.arange(H)[:, None] > .09 * H) | (L < 84)) & ~(poly([(.57, .415), (.9, .415), (.9, .49), (.57, .49)]) & (R > B + 12))
        f = gr | drop(tr & dark, 400)
        hole = grow(f, 7)
        b = pushpull(a, hole) + grain(a, hole)
        near = close(poly([(.172, .955), (.28, .90), (.33, .84), (.40, .79), (.47, .79), (.56, .82), (.60, .84), (.595, .70), (.585, .65), (.60, .62), (.64, .66), (.675, .68), (.675, .75), (.655, .83), (.69, .81), (.685, .84), (.55, .93), (.36, .985), (.19, .99)]), 2)
        return f, b, near
    if k == 9:
        near = poly([(0, 0), (.08, .03), (.10, .06), (.137, .12), (.137, 1), (0, 1)], [(.893, .24), (.918, .2), (.94, .24), (.94, .34), (1, .34), (1, 1), (.893, 1)])
        wall = poly([(0, .40), (.22, .40), (1, .40), (1, 1), (0, 1)], [(.445, .345), (.50, .345), (.50, .41), (.445, .41)], [(.585, .345), (.63, .345), (.63, .41), (.585, .41)],
                    [(.455, .375), (.555, .375), (.555, .41), (.455, .41)], [(.595, .375), (.68, .375), (.68, .41), (.595, .41)])
        ok = (L > 105) & (R > B - 4) & ~wall
        sky = flood(ok, [(.3, .15), (.55, .2), (.8, .3), (.20, .2), (.35, .25), (.42, .3)])
        spear = (poly([(.425, 0), (.485, 0), (.485, .09), (.425, .09)], [(.565, 0), (.625, 0), (.625, .09), (.565, .09)]) & (R > B + 18)
                 | poly([(.448, .06), (.462, .06), (.462, .45), (.448, .45)], [(.586, .06), (.600, .06), (.600, .45), (.586, .45)]) & (L < 150))
        f = wall | poly([(.136, .10), (.9, .10), (.9, .40), (.136, .40)]) & ~close(sky, 1) | close(spear, 3)
        f = drop(f, 1500) & ~poly([(.79, .1), (1, .06), (1, .27), (.89, .27), (.79, .27)]) | near
        hole = grow(f, 5)
        b = pushpull(a, hole) + grain(a, hole)
        return f, b, near
    if k == 12:
        mt = poly([(0, .68), (.1, .625), (.2, .585), (.25, .55), (.3, .515), (.4, .435), (.5, .35), (.55, .29), (.6, .215), (.65, .13), (.685, .085), (.73, .085), (.76, .12), (.8, .17), (.85, .245), (.9, .315), (.95, .375), (1, .425), (1, 1), (0, 1)])
        xx, yy = np.arange(W)[None] / W, np.arange(H)[:, None] / H
        cap = (xx > .50) & (xx < .87) & (yy < .36)                     # 頂のあたりは、細い輪郭線を堤防にする
        ok = np.where(cap, ~grow(L < 176, 2), (L > 128) | (B - R > 14))
        bg = flood(ok & ~grow(mt, -30), [(.5, .1), (.6, .03), (.86, .1), (.2, .4), (.95, .1), (.95, .3), (.1, .45), (.05, .5)])
        band = grow(mt, 12) & ~grow(mt, -30) | cap & grow(mt, 60)
        f = np.where(band, ~grow(close(bg, 2), 2), mt)
        # 右の稜線は、墨の輪郭線をなぞる
        rs = [(0.7329, 0.0848), (0.7428, 0.1096), (0.7567, 0.142), (0.7746, 0.1744), (0.7885, 0.198), (0.8043, 0.2216), (0.8182, 0.2481), (0.8321, 0.2687), (0.846, 0.2893), (0.8619, 0.3111), (0.8797, 0.3306), (0.8976, 0.353), (0.9174, 0.3748), (0.9393, 0.3954), (0.9611, 0.419), (1.0, 0.462)]
        f = np.where(np.arange(W)[None] / W > rs[0][0], poly(rs + [(1, 1), (rs[0][0], 1)]), f)
        f = drop(close(f, 2), 60000)
        hole = grow(f, 26)
        b, left = rowcopy(a, hole, [-.28, .28, -.45, -.6, .45, -.75])
        b = np.where(left[..., None], pushpull(b, left), b)
        return f, b, None
    raise SystemExit(k)


def under(k, f, near):
    """いちばん手前(洗馬の舟)や、稲妻を消した絵 NN_q.rgb と、稲妻の走る順番 NN_o.gray"""
    a = plate(k)
    if k == 7:
        hole = grow(near, 8)
        q, left = rowcopy(a, hole & (np.arange(H)[:, None] > .60 * H), [-.48, .42, .36, -.42, .5, -.55, .3, -.3])
        b = pushpull(a, hole)
        q = np.where(hole[..., None] & (left | (np.arange(H)[:, None] <= .60 * H))[..., None], b, q)
        w = np.asarray(im(hole).filter(ImageFilter.GaussianBlur(10))).astype(np.float32)[..., None] / 255
        # 色はまわりになじませ、水の線だけを借りる
        lo = np.stack([np.asarray(Image.fromarray(np.clip(q[..., i], 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(22))) for i in range(3)], -1).astype(np.float32)
        q = np.where(hole[..., None], b + (q - lo) * w, a)
        (D / "07_q.rgb").write_bytes(np.clip(q, 0, 255).astype(np.uint8).tobytes())
    if k == 12:
        R, G, B = [a[..., i].astype(np.int16) for i in range(3)]
        red = (R - B > 48) & (R > 128)
        red &= poly([(.36, 1), (.36, .96), (.66, .82), (.72, .74), (.72, .68), (.90, .60), (1, .62), (1, 1)])
        red = close(drop(red, 250), 3)
        hole = grow(red, 12)
        q = pushpull(a, hole) + grain(a, hole, .8)
        (D / "12_q.rgb").write_bytes(np.clip(q, 0, 255).astype(np.uint8).tobytes())
        # 右上の付け根から、線をたどる距離
        sw, sh = 876, 590
        g = np.asarray(im(grow(red, 5)).resize((sw, sh), Image.BOX)) > 40
        dist = np.full((sh, sw), np.inf)
        ys, xs = np.nonzero(g)
        i = np.argmin((xs / sw - .915) ** 2 + (ys / sh - .628) ** 2)
        import heapq
        dist[ys[i], xs[i]] = 0
        hq = [(0.0, ys[i], xs[i])]
        while hq:
            d, y, x = heapq.heappop(hq)
            if d > dist[y, x]:
                continue
            for dy, dx, c in ((0, 1, 1), (0, -1, 1), (1, 0, 1), (-1, 0, 1), (1, 1, 1.41), (1, -1, 1.41), (-1, 1, 1.41), (-1, -1, 1.41)):
                yy, xx = y + dy, x + dx
                if 0 <= yy < sh and 0 <= xx < sw and g[yy, xx] and d + c < dist[yy, xx]:
                    dist[yy, xx] = d + c
                    heapq.heappush(hq, (d + c, yy, xx))
        ok = np.isfinite(dist)
        o = np.where(ok, dist / dist[ok].max() * .94 + .05, 0)
        print("稲妻のうち、付け根とつながっている割合", round(float(ok.sum() / g.sum()), 3))
        big = Image.fromarray((o * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(9)).resize((W, H), Image.NEAREST)
        o = np.where(grow(red, 8), np.asarray(big), 0).astype(np.uint8)
        (D / "12_o.gray").write_bytes(o.tobytes())


def inks(k=6):
    """摺りの版(江尻):本来の摺りの順に、絵を七つへ分ける。全部を足すと1になる
    0=紙の古び、1=輪郭の線、2=地の薄茶、3=草の緑、4=着物と幹の藍、5=笠の朱、6=空の赤いぼかし"""
    a = plate(k).astype(np.float32)
    h, w = a.shape[:2]
    im = Image.fromarray(a.astype(np.uint8)).filter(ImageFilter.GaussianBlur(.8))
    c = np.asarray(im).astype(np.float32)
    r, g, b = c[..., 0], c[..., 1], c[..., 2]
    st = lambda lo, hi, x: (lambda y: y * y * (3 - 2 * y))(np.clip((x - lo) / (hi - lo), 0, 1))
    lum = c @ np.array([.30, .55, .15], np.float32)
    grey = Image.fromarray(lum.astype(np.uint8))
    close = np.asarray(grey.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.MinFilter(15))).astype(np.float32)
    v = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    # 輪郭:まわりより暗い細い筋と、濃い面のふち
    solid = Image.fromarray((st(118, 92, lum) * 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(5))
    core = np.asarray(solid.filter(ImageFilter.MinFilter(9)).filter(ImageFilter.GaussianBlur(1.2))).astype(np.float32) / 255
    ring = np.asarray(solid).astype(np.float32) / 255 * (1 - core)
    # 色の面
    red = st(38, 66, (r - g) + .25 * (r - b)) * st(105, 150, r)
    sky = st(.235, .165, v)
    warm = sky * st(8, 26, r - b)                                 # 空の赤みのある所(枝や題字の藍を除く)
    line = np.clip(np.maximum(st(14, 34, close - lum) * st(190, 150, lum), ring), 0, 1) * (1 - red) * (1 - warm)
    blue = np.maximum(st(4, 22, b - r), st(118, 88, lum))
    green = st(-14, 2, g - r)
    dens = -np.log((lum + 1) / 256)
    base = np.median(dens[int(.24 * h):int(.32 * h)])
    bok = warm * np.clip(1 - base * 1.06 / np.maximum(dens, 1e-3), 0, 1)       # 地より濃い分だけが、空の赤いぼかし
    left = 1 - line
    out = [None, line]
    parts = {}
    for name, m in (("sky", bok), ("red", red * (1 - sky)), ("blue", blue * (1 - warm)), ("green", green)):
        parts[name] = left * m
        left = left * (1 - m)
    out += [left * .80, parts["green"], parts["blue"], parts["red"], parts["sky"]]
    out[0] = left * .20
    q = np.stack(out, -1)
    u = np.floor(q / q.sum(-1, keepdims=True) * 255).astype(np.uint8)
    top = q.argmax(-1)[..., None]
    np.put_along_axis(u, top, np.take_along_axis(u, top, -1) + (255 - u.astype(np.int32).sum(-1, keepdims=True)).astype(np.uint8), -1)
    (D / f"{k:02d}_w.u8").write_bytes(u.tobytes())
    print("版の広さ", (q.mean((0, 1)) * 100).round(1).tolist())


def spears(k=9):
    """日本橋の毛槍の頭を、空の切れはしが付かないように切り抜き直す(せり上がるときに四角い跡が出ないように)"""
    f = np.fromfile(D / f"{k:02d}_f.gray", np.uint8)
    a = plate(k).astype(np.float32)
    h, w = a.shape[:2]
    f = f.reshape(h, w).copy()
    b = np.fromfile(D / f"{k:02d}_b.rgb", np.uint8).reshape(h, w, 3).astype(np.float32)
    y1 = int(.0935 * h)
    clean, y2 = b.copy(), int(.115 * h)
    for u in (.4555, .592):                       # 毛槍の下の空は、すぐ右の空から写す(空の色は横に帯で続くので合う)
        x0, x1, dx = int((u - .040) * w), int((u + .034) * w), int(.071 * w)
        m = np.minimum(np.clip(np.minimum(np.arange(x1 - x0), np.arange(x1 - x0)[::-1]) / 10, 0, 1)[None], np.clip((y2 - np.arange(y2)) / 40, 0, 1)[:, None])[..., None]
        clean[:y2, x0:x1] = b[:y2, x0:x1] * (1 - m) + b[:y2, x0 + dx:x1 + dx] * m
    (D / f"{k:02d}_b.rgb").write_bytes(clean.astype(np.uint8).tobytes())
    for u in (.4555, .592):
        x0, x1 = int((u - .036) * w), int((u + .036) * w)
        d = np.abs(a[:y1, x0:x1] - b[:y1, x0:x1]).max(-1)
        m = Image.fromarray(((d > 26) * 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(5))
        m = m.filter(ImageFilter.MaxFilter(21)).filter(ImageFilter.MinFilter(21)).filter(ImageFilter.GaussianBlur(1.4))
        f[:y1, x0:x1] = np.minimum(f[:y1, x0:x1], np.asarray(m))
    (D / f"{k:02d}_f.gray").write_bytes(f.tobytes())


def main():
    for k in [int(v) for v in sys.argv[1:]] or [1, 2, 4, 5, 6, 7, 9, 12]:
        f, b, near = layer(k)
        (D / f"{k:02d}_f.gray").write_bytes((soften(f) * SOFT.get(k, 1)).astype(np.uint8).tobytes())
        (D / f"{k:02d}_b.rgb").write_bytes(np.clip(b, 0, 255).astype(np.uint8).tobytes())
        if k == 9:
            spears()
        if near is not None:
            (D / f"{k:02d}_n.gray").write_bytes(soften(near).tobytes())
        under(k, f, near)
        if k == 6:
            inks(6)
        print(k, "手前", round(float(f.mean()), 3), flush=True)


if __name__ == "__main__":
    main()
