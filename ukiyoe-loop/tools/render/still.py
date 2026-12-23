"""演出表の好きなコマだけを描いて、一覧にする(下見用)。

    python3 tools/render/still.py 出力.jpg 列の数 コマ番号...    # 番号の後ろに b を付けると「拍」で指定
"""
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
N = 23


def table():
    b = (ROOT / "work/film/score.f32").read_bytes()
    n, c = np.frombuffer(b[:8], np.int32)
    return np.frombuffer(b[8:], np.float32).reshape(n, c)


def feed(t, a, b):
    """a〜b コマ目を描くのに要る AI の範囲"""
    q = [r[i * N + 1] for r in t[a:b + 1] for i in (0, 1) if r[i * N] > 0 and r[i * N + 2] < 1]
    if not q:
        return "true"
    i0, i1 = int(min(q)), int(max(q)) + 2
    return (f"ffmpeg -v error -threads 1 -ss {max(0, i0 / 60 - .004):.6f} -i {ROOT}/work/clean.mkv -frames:v {i1 - i0 + 1} "
            f"-vf tpad=stop_mode=clone:stop=4,scale=in_color_matrix=bt709:out_range=pc -f rawvideo -pix_fmt rgb24 - 2>/dev/null")


def one(r, div=3):
    r = r % len(T)
    w, h = 2628 // div, 1770 // div
    p = subprocess.run(["bash", "-c", f"{feed(T, r, r)} | {ROOT}/work/bin/stage{div} {ROOT}/work/film/score.f32 {r} {r} {ROOT}/work/plates"], capture_output=True)
    if len(p.stdout) != w * h * 3:
        print(r, p.stderr.decode()[:200])
        return Image.new("RGB", (w, h), (255, 0, 0))
    return Image.frombytes("RGB", (w, h), p.stdout)


if __name__ == "__main__":
    T = table()
    out, cols = sys.argv[1], int(sys.argv[2])
    rows = [round(float(v[:-1]) * 28) if v.endswith("b") else int(v) for v in sys.argv[3:]]
    with ThreadPoolExecutor(4) as ex:
        ims = list(ex.map(one, rows))
    cw = 1600 // cols
    ch = round(cw * 590 / 876)
    sh = Image.new("RGB", (cw * cols, ch * -(-len(ims) // cols)))
    for i, im in enumerate(ims):
        sh.paste(im.resize((cw - 3, ch - 3), Image.LANCZOS), (i % cols * cw, i // cols * ch))
    sh.save(out, quality=88)
