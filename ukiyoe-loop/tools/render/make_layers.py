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


def stitch(a, b, hole, shift, wide=190):
    """描き足した空との境目を、雲と雲・青と青が重なる所へ動かす(いちばん差の小さい道をたどる)"""
    n = int(shift * W)
    for flip in (False, True):
        big = drop(hole, 400000)                                     # 山のぶんだけ
        for y0 in [np.flatnonzero(big.any(1))[0]]:
            rows = [y for y in range(y0, H) if big[y].any()]
            if flip:
                rows = [y for y in rows if not big[y, -1]]
            else:
                rows = [y for y in rows if big[y].argmax() > wide + 10]
            e = np.array([(W - 1 - big[y, ::-1].argmax()) if flip else big[y].argmax() for y in rows])
            sg = 1 if flip else -1
            cost = np.full((len(rows), wide), 1e9, np.float32)
            for i, y in enumerate(rows):
                x = e[i] + sg * (np.arange(wide) + 2)
                q = x + n
                ok = (x < W) & (q >= 0) & ~hole[y, np.clip(q, 0, W - 1)] & ~hole[y, np.clip(x, 0, W - 1)]
                d = np.abs(a[y, np.clip(x, 0, W - 1)].astype(int) - a[y, np.clip(q, 0, W - 1)].astype(int)).sum(1)
                cost[i] = np.where(ok, d + .02 * np.arange(wide), 4000)
            acc, back = cost.copy(), np.zeros(cost.shape, np.int32)
            for i in range(1, len(rows)):
                c = np.stack([np.pad(acc[i - 1], (3, 3), constant_values=1e9)[3 + j:wide + 3 + j] + abs(j) * 4 for j in range(-3, 4)])
                back[i] = c.argmin(0) - 3
                acc[i] += c.min(0)
            j = int(acc[-1].argmin())
            for i in range(len(rows) - 1, -1, -1):
                y = rows[i]
                x = e[i] + sg * (np.arange(j + 3))
                x = x[(x >= 0) & (x < W) & (x + n >= 0)]
                b[y, x] = a[y, x + n]
                j = int(np.clip(j + back[i, j], 0, wide - 1))
    return b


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
        f = yy >= med + 2
        f = drop(close(f, 3), 60000)
        t = poly([(.032, .064), (.066, .064), (.066, .294), (.032, .294)]) | (poly([(.092, .17), (.118, .17), (.118, .34), (.092, .34)]) & (L < 52))
        f = f | t
        hole = grow(f, 20) | poly([(.027, .05), (.071, .05), (.071, .31), (.027, .31)], [(.086, .15), (.124, .15), (.124, .36), (.086, .36)], [(0, .75), (.05, .75), (.05, .82), (0, .82)])
        b, left = rowcopy(a, hole, [-.40, -.30, -.6, .30, -.45, .12, -.12, .45, .6, -.75, .75])
        b = stitch(a, b, hole, -.40)
        b = np.where(left[..., None], pushpull(b, left), b)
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
        hole = grow(f, 8)
        return f, pushpull(a, hole) + grain(a, hole, .6), None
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


def inks(k, n=7):
    """摺りの版:絵を色ごとに分ける。0=紙の地、1=墨の線、2〜=明るい色から順に。全部を足すと1になる"""
    a = plate(k).astype(np.float32)
    s = np.asarray(Image.fromarray(a.astype(np.uint8)).resize((657, 443), Image.BOX)).reshape(-1, 3).astype(np.float32)
    paper = np.array([243, 229, 199], np.float32)
    rng = np.random.default_rng(3)
    c = s[rng.choice(len(s), n)].copy()
    c[0], c[1] = paper * .96, (58, 60, 78)
    for i in range(2, n):      # 互いに離れた色から始める
        d = ((s[:, None] - c[None, :i]) ** 2).sum(-1).min(1)
        c[i] = s[np.argsort(d)[int(len(s) * .985)]]
    for _ in range(25):
        lab = ((s[:, None] - c[None]) ** 2).sum(-1).argmin(1)
        for i in range(1, n):
            if (lab == i).any():
                c[i] = s[lab == i].mean(0)
    order = [0, 1 + int(np.argmin(c[1:].sum(1)))]
    order += sorted([i for i in range(1, n) if i not in order], key=lambda i: -c[i].sum())
    c = c[order]
    soft = np.stack([np.asarray(Image.fromarray(a[..., i].astype(np.uint8)).filter(ImageFilter.GaussianBlur(.8))) for i in range(3)], -1).astype(np.float32)
    d = np.stack([((soft - c[i]) ** 2).sum(-1) for i in range(n)], -1)
    d -= d.min(-1, keepdims=True)
    w = np.exp(-d / 420)
    w /= w.sum(-1, keepdims=True)
    u = np.floor(w * 255).astype(np.uint8)
    top = w.argmax(-1)[..., None]
    np.put_along_axis(u, top, np.take_along_axis(u, top, -1) + (255 - u.astype(np.int32).sum(-1, keepdims=True)).astype(np.uint8), -1)
    (D / f"{k:02d}_w.u8").write_bytes(u.tobytes())
    print("版の色", c.astype(int).tolist())


def main():
    for k in [int(v) for v in sys.argv[1:]] or [1, 2, 4, 5, 6, 7, 9, 12]:
        f, b, near = layer(k)
        (D / f"{k:02d}_f.gray").write_bytes(soften(f).tobytes())
        (D / f"{k:02d}_b.rgb").write_bytes(np.clip(b, 0, 255).astype(np.uint8).tobytes())
        if near is not None:
            (D / f"{k:02d}_n.gray").write_bytes(soften(near).tobytes())
        under(k, f, near)
        if k == 6:
            inks(6)
        print(k, "手前", round(float(f.mean()), 3), flush=True)


if __name__ == "__main__":
    main()
