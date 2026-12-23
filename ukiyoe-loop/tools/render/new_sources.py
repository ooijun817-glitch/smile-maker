"""大きい画像に入れ替えた2枚の版を作る。

    python3 tools/render/new_sources.py

- 北斎肖像:905×1287 の全身。これまでの絵と同じ位置に重ね、無地の地を左右へ描き足す
- 鳳凰図の彩色下絵:2534×1860。天井画(版3)と羽の目の位置が重なるように曲げて、03_q.rgb にする
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).parent))
from crisp import D, H, W, bil, blur, crisp, washi  # noqa: E402

IM = D.parents[1] / "images"


def tps(src, dst):
    """dst の点が src の点へ写る、なめらかな曲げ(薄板スプライン)"""
    n = len(dst)

    def U(r2):
        return r2 * np.log(r2 + 1e-9)
    K = U(((dst[:, None] - dst[None]) ** 2).sum(-1)) + np.eye(n) * 2e-4
    P = np.hstack([np.ones((n, 1)), dst])
    A = np.block([[K, P], [P.T, np.zeros((3, 3))]])
    w = np.linalg.solve(A, np.vstack([src, np.zeros((3, 2))]))

    def f(x, y):
        o = [w[n, i] + w[n + 1, i] * x + w[n + 2, i] * y for i in (0, 1)]
        for j in range(n):
            u = U((x - dst[j, 0]) ** 2 + (y - dst[j, 1]) ** 2)
            for i in (0, 1):
                o[i] = o[i] + w[j, i] * u
        return o
    return f


def phoenix():
    im = Image.open(IM / "3-phoenix-study.jpg").convert("RGB")
    a = np.asarray(im).astype(np.float32)
    s = 2.534
    # 下絵(1000×734 で測った位置)と、版3での位置(0〜1)。羽の目と顔を合わせる
    pt = [((515, 272), (.578, .347)), ((132, 280), (.197, .399)), ((595, 363), (.632, .485)), ((785, 300), (.796, .402)), ((768, 463), (.793, .617)),
          ((343, 437), (.396, .607)), ((218, 512), (.293, .702)), ((302, 587), (.364, .816)), ((140, 652), (.223, .876)), ((647, 575), (.672, .765)), ((700, 657), (.725, .872))]
    src = np.array([p[0] for p in pt], float) * s
    dst = np.array([p[1] for p in pt], float) * [1, 1296 / 1920]
    f = tps(src, dst)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    x, y = f((xx + .5) / W, (yy + .5) / H * 1296 / 1920)
    q = bil(a, x.astype(np.float32), y.astype(np.float32))
    # 紙の外と、右の帯は、下絵の墨の地で埋める
    ok = ((x > 30) & (x < 2360) & (y > 14) & (y < 1846)).astype(np.float32)
    ok = blur(ok, 26)
    ok = np.clip((ok - .5) * 2, 0, 1)[..., None]
    ground = np.median(a[1500:1700, 2100:2300].reshape(-1, 3), 0)
    g = washi(H, W)[..., None]
    q = q * ok + ground * (1 - ok)
    # 羽の色を、灯りに照らされたように起こす(墨の地は深いまま)
    lum = q @ np.array([.3, .59, .11], np.float32)
    k = np.clip((lum - 26) / 60, 0, 1)[..., None]
    q = q * (1 + .16 * k)
    q = np.clip(q + g * (.35 + .4 * k), 0, 255)
    (D / "03_q.rgb").write_bytes((q + .5).clip(0, 255).astype(np.uint8).tobytes())
    print("鳳凰の下絵")


def portrait():
    im = Image.open(IM / "5-hokusai-portrait-large.jpg").convert("RGB")
    pw, ph = 3500, 2362
    k = pw / 960
    sc = .5225 * k
    x0, y0 = 456 * k - 420 * sc, 131 * k - 280 * sc
    big = im.resize((round(im.width * sc), round(im.height * sc)), Image.LANCZOS)
    b = np.asarray(big).astype(np.float32)
    ox, oy = round(x0), round(y0)
    # 紙のふちの罫線より内側だけを使う
    l, r, t, m = round(34 * sc), round(880 * sc), round(26 * sc), round(1262 * sc)
    out = np.zeros((ph, pw, 3), np.float32)
    w = np.zeros((ph, pw), np.float32)
    ya, yb, xa, xb = max(0, oy + t), min(ph, oy + m), max(0, ox + l), min(pw, ox + r)
    out[ya:yb, xa:xb] = b[ya - oy:yb - oy, xa - ox:xb - ox]
    ed = 70
    for a0, n, ax in ((xa, xb, 1), (ya, yb, 0)):
        line = np.zeros(pw if ax else ph, np.float32)
        i = np.arange(len(line))
        lo = 1 if a0 == 0 else np.clip((i - a0) / ed, 0, 1)
        hi = 1 if n == len(line) else np.clip((n - i) / ed, 0, 1)
        line = np.minimum(lo, hi) * ((i >= a0) & (i < n))
        line = line * line * (3 - 2 * line)
        w = line[None] if ax else w * line[:, None]
        w = np.broadcast_to(w, (ph, pw)).copy()
    g0 = np.median(b[round(60 * sc):round(220 * sc), round(120 * sc):round(420 * sc)].reshape(-1, 3), 0)
    out = out * w[..., None] + g0 * (1 - w[..., None])
    (D / "05.size").write_text(f"{pw} {ph}")
    raw = out.clip(0, 255).astype(np.uint8)
    (D / "05_raw.rgb").write_bytes(raw.tobytes())
    print("肖像 地の色", g0, "絵のある範囲", (xa, ya, xb, yb))


if __name__ == "__main__":
    phoenix()
    portrait()
