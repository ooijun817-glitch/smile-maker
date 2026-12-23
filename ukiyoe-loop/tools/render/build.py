"""全編を描いて1本の動画にする。

    python3 tools/render/build.py clean    # カクつきを直した AI 動画(work/clean.mkv)を組み立てる
    python3 tools/render/build.py render   # 演出表どおりに描く(4つ同時。work/film/pNN.mkv)
    python3 tools/render/build.py encode   # つないで iPhone 用にまとめる(ios/HokusaiLoop/hokusai-loop.mp4)
"""
import json
import math
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SM, FILM = ROOT / "work" / "smooth", ROOT / "work" / "film"
CLEAN = ROOT / "work" / "clean.mkv"
W, H = 2628, 1770
RAW = f"-f rawvideo -pix_fmt rgb24 -s {W}x{H}"
X264 = "-pix_fmt yuv420p -c:v libx264 -preset ultrafast"


def sh(cmd):
    subprocess.run(["bash", "-c", "set -o pipefail; " + cmd], check=True)


def clean():
    """直した範囲と、直さなくてよい範囲を、順番どおりに並べて1本にする。"""
    master = ROOT / "work" / "upscaled" / "hokusai-loop-12seg-2x60.mp4"
    parts = [(0, 67, SM / "head.mkv", 0)]
    pos = 68
    for i, j in enumerate(json.loads((SM / "plan.json").read_text())["jobs"]):
        a, b = math.ceil(2.5 * j[0]), math.floor(2.5 * j[-1])
        if b < pos or a >= 3553:
            continue
        a0, b0 = max(a, pos), min(b, 3552)
        if not (SM / f"j{i:03d}.mkv").exists():   # 区間12は使わないので、直していなくてもよい
            continue
        if a0 > pos:
            parts.append((pos, a0 - 1, master, pos))
        parts.append((a0, b0, SM / f"j{i:03d}.mkv", a0 - a))
        pos = b0 + 1
    if pos <= 3552:
        parts.append((pos, 3552, master, pos))
    t1 = math.ceil(2.5 * (95 + 1326)); t2 = math.ceil(2.5 * (108 + 1326))
    if parts[-1][1] >= t1:
        parts[-1] = (parts[-1][0], t1 - 1, *parts[-1][2:])
    parts += [(t1, t2 - 1, SM / "tail1.mkv", 0), (t2, 3615, SM / "tail2.mkv", 0)]
    want = 0
    for p in parts:
        assert p[0] == want, (want, p)
        want = p[1] + 1

    def one(arg):
        n, (a, b, src, off) = arg
        out = ROOT / "work" / "film" / f"c{n:03d}.mkv"
        ss = f"-ss {off / 60 - .004:.6f}" if off else ""
        sh(f"ffmpeg -v error -y -threads 1 {ss} -i {src} -frames:v {b - a + 1} -vf scale={W}:{H}:flags=lanczos {X264} -qp 9 -threads 1 -g 30 -r 60 {out}")
        return out
    with ThreadPoolExecutor(4) as ex:
        outs = list(ex.map(one, enumerate(parts)))
    (FILM / "clean.txt").write_text("".join(f"file '{o}'\n" for o in outs))
    sh(f"ffmpeg -v error -y -f concat -safe 0 -i {FILM}/clean.txt -c copy {CLEAN}")
    n = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(CLEAN)],
                       capture_output=True, text=True).stdout.strip()
    print("カクつきを直した動画", n, "コマ(3616 なら正しい)")
    for o in outs:
        o.unlink()


def render(div=1):
    """演出表を 112 コマ(1小節)ずつに分け、4つ同時に描く。"""
    sys.path.insert(0, str(Path(__file__).parent))
    import still
    t = still.table()
    w, h = 2628 // div, 1770 // div
    raw = f"-f rawvideo -pix_fmt rgb24 -s {w}x{h}"
    out_dir = FILM if div == 1 else ROOT / "work" / "prev"
    out_dir.mkdir(parents=True, exist_ok=True)
    only = [int(x) for x in sys.argv[2:]]
    todo = only or [i for i in range(len(t) // 112) if not (out_dir / f"p{i:02d}.mkv").exists()]
    qp = 10 if div == 1 else 16

    def one(i):
        a, b = i * 112, i * 112 + 111
        tmp, out = out_dir / f"t{i:02d}.mkv", out_dir / f"p{i:02d}.mkv"
        sh(f"({still.feed(t, a, b)} || true) | {ROOT}/work/bin/stage{div} {FILM}/score.f32 {a} {b} {ROOT}/work/plates | "
           f"ffmpeg -v error -y {raw} -r 60 -i - -vf scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int {X264} -qp {qp} -threads 1 -g 28 {tmp}")
        tmp.rename(out)
        print(out.name, flush=True)
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, todo))


def preview():
    """下見:3分の1の大きさで全編を描き、音もつける。"""
    render(3)
    d = ROOT / "work" / "prev"
    (d / "l.txt").write_text("".join(f"file '{p}'\n" for p in sorted(d.glob("p[0-9][0-9].mkv"))))
    sh(f"ffmpeg -v error -y -f concat -safe 0 -i {d}/l.txt -an -c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p -fps_mode passthrough {d}/all.mp4")


def encode():
    """4つに分けて同時に圧縮し、画質を落とさずにつなぐ。"""
    ps = sorted(FILM.glob("p[0-9][0-9].mkv"))
    assert len(ps) == 56, f"描き終わっていない所がある({len(ps)}/56)"
    out = ROOT / "ios" / "HokusaiLoop" / "hokusai-loop.mp4"

    def one(k):
        lst, o = FILM / f"e{k}.txt", FILM / f"e{k}.mp4"
        lst.write_text("".join(f"file '{p}'\n" for p in ps[k * 14:k * 14 + 14]))
        sh(f"ffmpeg -v error -y -f concat -safe 0 -i {lst} -an -c:v libx265 -preset fast -crf 22 -tag:v hvc1 -pix_fmt yuv420p "
           f"-x265-params log-level=error:aq-mode=3:vbv-maxrate=36000:vbv-bufsize=36000:keyint=112:open-gop=0:colorprim=bt709:transfer=bt709:colormatrix=bt709 "
           f"-color_primaries bt709 -color_trc bt709 -colorspace bt709 -video_track_timescale 15360 -fps_mode passthrough {o}")
        return o
    with ThreadPoolExecutor(4) as ex:
        es = list(ex.map(one, range(4)))
    (FILM / "enc.txt").write_text("".join(f"file '{e}'\n" for e in es))
    sh(f"ffmpeg -v error -y -f concat -safe 0 -i {FILM}/enc.txt -c copy -tag:v hvc1 -movflags +faststart {out}")
    print(out, out.stat().st_size // 1000000, "MB")


if __name__ == "__main__":
    {"clean": clean, "render": render, "preview": preview, "encode": encode}[sys.argv[1]]()
