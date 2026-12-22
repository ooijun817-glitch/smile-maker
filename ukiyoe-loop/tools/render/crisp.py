"""小さい画像から作った原画(鳳凰・肖像)の線を立て、本物の和紙の目を重ねる。

    python3 tools/render/crisp.py 3 5

- 線の向きを調べ、線に沿ってならし、線をまたぐ向きには引きしめる(絵の具の境目がくっきりする)
- 紙の目は、大きい原画(大波の空)から取り出した本物の細かい凹凸を使う
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

D = Path(__file__).resolve().parents[2] / "work" / "plates"
W, H = 2628, 1770


def blur(a, s):
    r = int(3 * s + .5)
    k = np.exp(-(np.arange(-r, r + 1) / s) ** 2 / 2).astype(np.float32)
    k /= k.sum()
    for ax in (0, 1):
        p = np.pad(a, [(r, r) if i == ax else (0, 0) for i in range(a.ndim)], "edge")
        o = np.zeros_like(a)
        n = a.shape[ax]
        for i, w in enumerate(k):
            o += w * (p[i:i + n] if ax == 0 else p[:, i:i + n])
        a = o
    return a


def grad(a):
    p = np.pad(a, 1, "edge")
    return (p[1:-1, 2:] - p[1:-1, :-2]) / 2, (p[2:, 1:-1] - p[:-2, 1:-1]) / 2


def bil(a, x, y):
    h, w = a.shape[:2]
    x, y = np.clip(x, 0, w - 1.01), np.clip(y, 0, h - 1.01)
    xi, yi = x.astype(np.int32), y.astype(np.int32)
    fx, fy = (x - xi)[..., None], (y - yi)[..., None]
    i = yi * w + xi
    f = a.reshape(-1, a.shape[2])
    return (f[i] * (1 - fx) + f[i + 1] * fx) * (1 - fy) + (f[i + w] * (1 - fx) + f[i + w + 1] * fx) * fy


def crisp(a, scale, rounds):
    """scale = 元の絵の1画素が、いまの何画素にあたるか"""
    h, w = a.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    for _ in range(rounds):
        lum = blur(a @ np.array([.3, .59, .11], np.float32), scale * .30)
        gx, gy = grad(lum)
        s = scale * .9
        jxx, jyy, jxy = blur(gx * gx, s), blur(gy * gy, s), blur(gx * gy, s)
        th = .5 * np.arctan2(2 * jxy, jxx - jyy)                  # 線をまたぐ向き
        co = np.sqrt((jxx - jyy) ** 2 + 4 * jxy ** 2) / (jxx + jyy + 2.0)
        nx, ny = np.cos(th), np.sin(th)
        # 線に沿ってならす
        acc, tot = a.copy(), 1.0
        for d, wt in ((.35, .8), (.7, .5)):
            q = d * scale * co
            acc += wt * (bil(a, xx - ny * q, yy + nx * q) + bil(a, xx + ny * q, yy - nx * q))
            tot += 2 * wt
        a = acc / tot
        # 線をまたぐ向き:いまの点が坂のどちら側かを見て、近いほうの色へ寄せる
        q = scale * .42
        p, m = bil(a, xx + nx * q, yy + ny * q), bil(a, xx - nx * q, yy - ny * q)
        lw = np.array([.3, .59, .11], np.float32)
        curv = (p @ lw) + (m @ lw) - 2 * (a @ lw)                  # 正なら谷、負なら山
        up = np.where(((p - m) @ lw)[..., None] > 0, p, m)
        dn = np.where(((p - m) @ lw)[..., None] > 0, m, p)
        st = np.clip(np.abs(curv) / 7, 0, 1)[..., None] * (.62 * np.clip(co * 1.4, .25, 1))[..., None]
        a = a + (np.where(curv[..., None] > 0, dn, up) - a) * st
    return a


def washi(h, w):
    p = np.frombuffer((D / "01.rgb").read_bytes(), np.uint8)
    pw, ph = map(int, (D / "01.size").read_text().split())
    p = p.reshape(ph, pw, 3)[int(.07 * ph):int(.26 * ph), int(.66 * pw):int(.985 * pw)].astype(np.float32).mean(-1)
    p = p - blur(p, 7)
    p = np.clip(p, -14, 14)
    p = np.hstack([p, p[:, ::-1]])
    p = np.vstack([p, p[::-1]])
    return np.tile(p, (h // p.shape[0] + 1, w // p.shape[1] + 1))[:h, :w]


def main():
    for k in map(int, sys.argv[1:] or (3, 5)):
        src = D / f"{k:02d}.rgb"
        raw = D / f"{k:02d}_raw.rgb"
        w, h = map(int, (D / f"{k:02d}.size").read_text().split())
        if not raw.exists():
            raw.write_bytes(src.read_bytes())
        a = np.frombuffer(raw.read_bytes(), np.uint8).reshape(h, w, 3).astype(np.float32)
        a = crisp(a, *{3: (2.9, 2), 5: (2.4, 2)}[k])
        g = washi(h, w)[..., None]
        a = np.clip(a + g * {3: .55, 5: .8}[k], 0, 255)
        src.write_bytes((a + .5).astype(np.uint8).tobytes())
        im = Image.fromarray((a + .5).clip(0, 255).astype(np.uint8))
        (D / f"{k:02d}_s.rgb").write_bytes(im.resize((W, H), Image.LANCZOS).filter(ImageFilter.UnsharpMask(1.0, 45, 1)).tobytes())
        print(k, "線を立てた")


if __name__ == "__main__":
    main()
