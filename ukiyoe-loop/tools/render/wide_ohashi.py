"""大はしの原画(縦長)の左右に、橋と川の続きを足す。

    python3 tools/render/wide_ohashi.py      # make_plates.py と build.py clean のあとに実行する

- まん中は原画のまま。左右だけ、AI が広げた橋の絵を、原画の色に合わせて使う
- AI の絵に混ざっていた次の絵(庄野)の題字、署名、印は消す
- 変身9の終わりは、AI の絵の両わきが灰色にせばまっていく。その端の位置を 10.edge に書き出し、
  描画のときに灰色の所をこの絵で埋める
"""
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).parent))
import director as D  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
P = ROOT / "work" / "plates"
SMALL = (2628, 1770)


def ai(i, n=1, w=2628, h=1770):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{i / 60 - .004:.5f}", "-i", str(ROOT / "work" / "clean.mkv"), "-frames:v", str(n),
                        "-vf", f"scale={w}:{h}:in_color_matrix=bt709:out_range=pc", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(r, np.uint8).reshape(-1, h, w, 3)


def blur(a, r):
    return np.asarray(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r))).astype(np.float32)


def sm(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def erase(a):
    """次の絵の題字と印を、近くの空と水で消す"""
    h, w = a.shape[:2]
    X, Y = np.meshgrid(np.arange(w) / w, np.arange(h) / h)

    def box(x0, x1, y0, y1, f):
        return (sm((X - x0) / f + .5) * sm((x1 - X) / f + .5) * sm((Y - y0) / f + .5) * sm((y1 - Y) / f + .5))[..., None]
    # 題字:同じ高さの、右はしの空を裏返して写す
    xs = np.clip(((.97 - (np.arange(w) / w) * .86) * w).astype(int), 0, w - 1)
    src = a[:, xs]
    ref, got = a[:, int(.256 * w):int(.276 * w)].mean(1), src[:, int(.05 * w):int(.25 * w)].mean(1)
    k = np.ones(61) / 61
    off = np.stack([np.convolve(np.pad((ref - got)[:, c], 30, "edge"), k, "valid") for c in range(3)], 1)
    m = box(-.1, .247, -.1, .215, .016)
    a = a * (1 - m) + (src + off[:, None]) * m
    # 署名と印:すぐ右の水面を写す
    y = np.arange(h) / h
    ys = np.where(y > .69, .69 + (y - .69) * .35, y)
    src = a[np.clip((ys * h).astype(int), 0, h - 1)][:, np.clip(np.arange(w) + int(.078 * w), 0, w - 1)]
    m = box(-.1, .0725, .600, .874, .010)
    a = a * (1 - m) + src * m
    # 印に隠れていた欄干:橋の傾きに沿って、すぐ右上から写す
    dx, dy = int(.050 * w), int(.0272 * h)
    src = np.roll(a, (dy, -dx), (0, 1))
    m = box(-.1, .0755, .842, .900, .006)
    return a * (1 - m) + src * m


def rainlines(h, w, rng):
    """原画と同じ向きの、細い墨の雨"""
    out = np.zeros((h, w), np.float32)
    for _ in range(620):
        x, y, n = rng.uniform(-.1, 1.05) * w, rng.uniform(-.2, .95) * h, rng.uniform(.10, .34) * h
        t = np.arange(int(n))
        yy = (y + t).astype(int)
        xx = x - t * .118
        a = np.sin(np.pi * np.minimum(1, (t + 1) / n * 1.02)) ** .4 * rng.uniform(.35, .75)
        for d, g in ((0, 1.), (1, .7), (-1, .5), (2, .25)):
            xi = (xx + d).astype(int)
            ok = (yy >= 0) & (yy < h) & (xi >= 0) & (xi < w)
            out[yy[ok], xi[ok]] = np.maximum(out[yy[ok], xi[ok]], a[ok] * g)
    return out


def main():
    w, h = [int(v) for v in (P / "10.size").read_text().split()]
    b = np.fromfile(P / "10.rgb", np.uint8).reshape(h, w, 3).astype(np.float32)
    x0, x1 = int(.2822 * w), int(.7175 * w)              # 原画のある範囲
    e = erase(ai(int(D.ai_index(10, 8)))[0].astype(np.float32))
    e = np.asarray(Image.fromarray(np.clip(e, 0, 255).astype(np.uint8)).resize((w, h), Image.LANCZOS)).astype(np.float32)
    # 高さごとの色を、原画に合わせる
    r = 60
    la, lb = blur(e[:, x0:x1], r), blur(b[:, x0:x1], r)
    g = np.median((lb + 8) / (la + 8), axis=1)
    k = np.ones(301) / 301
    g = np.stack([np.convolve(np.pad(g[:, i], 150, "edge"), k, "valid") for i in range(3)], 1)
    e = np.clip(e * g[:, None], 0, 255)
    # 雨の線と、和紙のざらつきも原画にそろえる
    rng = np.random.default_rng(10)
    rl = rainlines(h, w, rng)[..., None]
    e = e * (1 - rl * .62) + np.array([52, 58, 60]) * rl * .62
    tex = b[:, x0 + 200:x1 - 200] - blur(b[:, x0 + 200:x1 - 200], 2.2)
    sig = float(np.percentile(np.abs(tex), 60))
    n = rng.normal(0, 1, (h, w, 1)).astype(np.float32)
    n = n * .6 + .4 * np.roll(n, 1, 1) + .4 * np.roll(n, 1, 0)
    e = e + n * sig * .9
    x = np.arange(w)
    m = sm(np.minimum((x - x0) / 170, (x1 - x) / 170))[None, :, None]
    o = np.where(m > 0, e * (1 - m) + b * m, e).clip(0, 255).astype(np.uint8)
    o.tofile(P / "10.rgb")
    im = Image.fromarray(o)
    (P / "10_s.rgb").write_bytes(im.resize(SMALL, Image.LANCZOS).filter(ImageFilter.UnsharpMask(1.0, 45, 1)).tobytes())
    # AI の絵の、灰色の端
    a, c = int(D.ai_index(9, 72)), int(D.ai_index(9, 112))
    f = ai(a, c - a + 1, 657, 443).astype(int)
    rows = []
    for i, q in enumerate(f):
        gray = ((np.abs(q[180:350] - np.array([107, 118, 105])).max(-1) < 13).mean(0) > .86)
        l = int(np.argmin(gray)) if gray[0] else 0
        rr = 657 - int(np.argmin(gray[::-1])) if gray[-1] else 657
        rows.append((a + i, l / 657 if l else -1, rr / 657 if rr < 657 else 2))
    (P / "10.edge").write_text("".join(f"{i} {l:.4f} {r:.4f}\n" for i, l, r in rows))
    print("左右を足した。灰色の端:", rows[::12])


if __name__ == "__main__":
    main()
