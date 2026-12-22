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
        if b < pos or a >= 3552:
            continue
        a0, b0 = max(a, pos), min(b, 3551)
        if a0 > pos:
            parts.append((pos, a0 - 1, master, pos))
        parts.append((a0, b0, SM / f"j{i:03d}.mkv", a0 - a))
        pos = b0 + 1
    if pos <= 3551:
        parts.append((pos, 3551, master, pos))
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


def render():
    rows = [l.split() for l in (FILM / "score.txt").read_text().splitlines()]
    n = len(rows)
    step = 160
    only = [int(x) for x in sys.argv[2:]]

    def one(i):
        a, b = i * step, min(n, (i + 1) * step) - 1
        out = FILM / f"p{i:02d}.mkv"
        if out.exists() and not only:
            return
        ai = [float(r[1]) for r in rows[a:b + 1] if float(r[2]) < 1]
        if ai:
            i0, i1 = int(min(ai)), int(max(ai)) + 3
            feed = (f"ffmpeg -v error -threads 1 -ss {max(0, i0 / 60 - .004):.6f} -i {CLEAN} -frames:v {i1 - i0 + 1} -vf tpad=stop_mode=clone:stop=4,"
                    f"scale=in_color_matrix=bt709:out_range=pc {RAW} - 2>/dev/null | ")
        else:
            feed = "true | "
        tmp = out.with_suffix(".tmp.mkv")
        subprocess.run(["bash", "-c", feed + f"{ROOT}/work/bin/film {FILM}/score.txt {a} {b} {ROOT}/work/plates | "
                        f"ffmpeg -v error -y {RAW} -r 60 -i - -vf scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int "
                        f"{X264} -qp 10 -threads 1 -g 30 {tmp}"], check=True)
        tmp.rename(out)
        print(out.name, flush=True)
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, only or range(math.ceil(n / step))))


def encode():
    ps = sorted(FILM.glob("p[0-9][0-9].mkv"))
    (FILM / "film.txt").write_text("".join(f"file '{p}'\n" for p in ps))
    out = ROOT / "ios" / "HokusaiLoop" / "hokusai-loop.mp4"
    sh(f"ffmpeg -v error -y -f concat -safe 0 -i {FILM}/film.txt -an -c:v libx265 -preset fast -crf 19 -tag:v hvc1 -pix_fmt yuv420p "
       f"-x265-params log-level=error:aq-mode=3:vbv-maxrate=45000:vbv-bufsize=60000:keyint=120:colorprim=bt709:transfer=bt709:colormatrix=bt709 "
       f"-color_primaries bt709 -color_trc bt709 -colorspace bt709 -r 60 -movflags +faststart {out}")
    print(out, out.stat().st_size // 1000000, "MB")


if __name__ == "__main__":
    {"clean": clean, "render": render, "encode": encode}[sys.argv[1]]()
