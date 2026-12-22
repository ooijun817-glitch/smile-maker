"""カクつき(同じ絵が2〜3コマ続いてから急に動く)を見つけて、均等な動きに作り直す。

    python3 tools/smooth_motion.py plan     # 区間の動画を測り、直す範囲を work/smooth/plan.json に書く
    python3 tools/smooth_motion.py fill     # 直す範囲のコマを補間で作る(4つ同時に動かす)

高画質化した1本(work/upscaled/hokusai-loop-12seg-2x60.mp4、1秒60コマ)から、
「実際に絵が動いたコマ」だけを抜き出し、その間を自作の補間(render/inbetween.c)で埋める。
先に: gcc -O3 -march=native -ffast-math -w -o work/inbetween tools/render/inbetween.c -lm
もともと滑らかな範囲には手を付けない。
"""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
MASTER = ROOT / "work" / "upscaled" / "hokusai-loop-12seg-2x60.mp4"
OUT = ROOT / "work" / "smooth"
W, H = 438, 295    # 測るときの小さな絵
OW, OH = 2628, 1770  # 仕上げの大きさ
SEGS = 12
FADE = 24


def load_small(i):
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-threads", "1", "-i", str(ROOT / f"segments/seg{i}.mp4"),
         "-vf", f"scale={W}:{H}:flags=area,format=gray", "-f", "rawvideo", "-"],
        check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W).astype(np.float32)


def timeline():
    """完成版(1423コマ・1秒24コマ)と同じ並びを、小さな絵で組み立てる。"""
    with ThreadPoolExecutor(4) as ex:
        parts = list(ex.map(load_small, range(1, SEGS + 1)))
    if len(parts[2]) == 121:  # 区間3は最後の1コマを足して長さをそろえてある
        parts[2] = np.concatenate([parts[2], parts[2][-1:]])
    s = np.concatenate([p if i == 0 else p[1:] for i, p in enumerate(parts)])
    n = len(s) - FADE
    out = s[:n].copy()
    k = (np.arange(FADE) / FADE)[:, None, None]
    out[:FADE] = s[n:] * (1 - k) + s[:FADE] * k
    return out


def plan():
    a = timeline()
    d = np.abs(np.diff(a, axis=0)).mean((1, 2))
    peak = np.array([np.median(np.sort(d[max(0, k - 4):k + 5])[-3:]) for k in range(len(d))])
    held = (d < 0.45 * peak) & (peak > 0.6)
    nodes = [0] + [k + 1 for k in range(len(d)) if not held[k]]
    # 止まりコマのまわりを「直す範囲」にまとめる(6コマ以内に続くものは1つにする)
    idx = np.flatnonzero(held)
    runs = []
    for k in idx:
        if runs and k - runs[-1][1] <= 6:
            runs[-1][1] = int(k) + 1
        else:
            runs.append([int(k), int(k) + 1])
    ns = np.array(nodes)
    jobs = []
    for a0, b0 in runs:
        lo = int(ns[ns <= a0].max())
        hi = int(ns[ns > b0 - 1].min()) if (ns > b0 - 1).any() else len(d)
        if jobs and lo <= jobs[-1][-1]:
            jobs[-1] = sorted(set(jobs[-1]) | set(int(x) for x in ns[(ns >= lo) & (ns <= hi)]))
        else:
            jobs.append([int(x) for x in ns[(ns >= lo) & (ns <= hi)]])
    # 長い範囲は、同時に動かせるように短く切る(境目のコマは両方に入れる)
    cut = []
    for j in jobs:
        for s in range(0, len(j) - 1, 14):
            cut.append(j[s:s + 15])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "plan.json").write_text(json.dumps(
        {"jobs": cut, "held": int(held.sum()), "frames": len(a), "diff": [round(float(x), 2) for x in d]}))
    total = sum(int((j[-1] - j[0]) * 2.5) for j in cut)
    print(f"止まりコマ {held.sum()} / {len(d)}。直す範囲 {len(jobs)} か所を {len(cut)} 個に分けた(約 {total} コマ)")


def pick(node, nxt):
    """そのコマが止まって映っている間の、まんなかの60コマ版の番号。"""
    return int(np.floor(2.5 * (node + (nxt - node - 1) / 2) + 0.5))


def fill_one(arg):
    n, job = arg
    out = OUT / f"j{n:03d}.mkv"
    if out.exists():
        return
    base = max(0, int(2.5 * job[0]) - 5)
    idx = [pick(a, b) - base for a, b in zip(job, job[1:])] + [int(np.floor(2.5 * job[-1] + 0.5)) - base]
    sel = "+".join(f"eq(n,{i})" for i in idx)
    first, last = int(np.ceil(2.5 * job[0])), int(np.floor(2.5 * job[-1]))
    tmp = out.with_suffix(".tmp.mkv")
    raw = f"-f rawvideo -pix_fmt rgb24 -s {OW}x{OH}"
    seek = f"-ss {base / 60 - 0.004:.6f}" if base else ""
    times = " ".join(str(2.5 * x) for x in job)
    cmd = (f"set -o pipefail; ffmpeg -v error -threads 2 {seek} -t {(idx[-1] + 3) / 60:.4f} -i {MASTER} -vf \"select='{sel}',"
           f"scale={OW}:{OH}:flags=lanczos:in_color_matrix=bt709:out_range=pc\" -vsync 0 {raw} - | "
           f"{ROOT}/work/inbetween {OW} {OH} {first} {last} {times} | "
           f"ffmpeg -v error -y {raw} -r 60 -i - -vf scale=out_color_matrix=bt709:out_range=tv -pix_fmt yuv420p "
           f"-c:v libx264 -preset ultrafast -qp 8 -threads 1 {tmp}")
    subprocess.run(["bash", "-c", cmd], check=True)
    tmp.rename(out)
    print(out.name, first, last, flush=True)


def fill_raw(arg):
    """くり返しの重ね合わせがかかっている始まりと終わりは、もとの区間の動画から作り直す。"""
    name, seg, nodes, shift = arg
    out = OUT / name
    if out.exists():
        return
    sel = "+".join(f"eq(n,{x})" for x in nodes)
    first, last = int(np.ceil(2.5 * (nodes[0] + shift))), int(np.floor(2.5 * (nodes[-1] + shift)))
    raw = f"-f rawvideo -pix_fmt rgb24 -s {OW}x{OH}"
    times = " ".join(str(2.5 * (x + shift)) for x in nodes)
    tmp = out.with_suffix(".tmp.mkv")
    cmd = (f"set -o pipefail; ffmpeg -v error -i {ROOT}/segments/seg{seg}.mp4 -vf \"select='{sel}',"
           f"scale={OW}:{OH}:flags=lanczos:in_color_matrix=bt709:out_range=pc,unsharp=5:5:0.7\" -vsync 0 {raw} - | "
           f"{ROOT}/work/inbetween {OW} {OH} {first} {last} {times} | "
           f"ffmpeg -v error -y {raw} -r 60 -i - -vf scale=out_color_matrix=bt709:out_range=tv -pix_fmt yuv420p "
           f"-c:v libx264 -preset ultrafast -qp 8 -threads 1 {tmp}")
    subprocess.run(["bash", "-c", cmd], check=True)
    tmp.rename(out)
    print(name, first, last, flush=True)


RAW = [("head.mkv", 1, [0] + list(range(3, 28, 3)), 0), ("tail1.mkv", 12, list(range(95, 109)), 1326), ("tail2.mkv", 12, list(range(108, 121)), 1326)]


def fill():
    p = json.loads((OUT / "plan.json").read_text())
    only = [int(x) for x in sys.argv[2:]]
    jobs = [(i, j) for i, j in enumerate(p["jobs"]) if not only or i in only]
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(fill_one, jobs))
        if not only:
            list(ex.map(fill_raw, RAW))


if __name__ == "__main__":
    {"plan": plan, "fill": fill, "raw": lambda: [fill_raw(r) for r in RAW]}[sys.argv[1]]()
