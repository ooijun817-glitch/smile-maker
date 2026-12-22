"""受け取った録音(samples/dl/*.js)を、1音ずつの音に分けて samples/*.npz にまとめる。

    python3 tools/sound/get_samples.py

録音の置き場:https://raw.githubusercontent.com/gleitz/midi-js-soundfonts/gh-pages/(FluidR3_GM は CC BY 3.0、MusyngKite は CC BY-SA 3.0)
"""
import base64
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

D = Path(__file__).resolve().parents[2] / "samples"
SR = 48000
NAME = {"C": 0, "Db": 1, "D": 2, "Eb": 3, "E": 4, "F": 5, "Gb": 6, "G": 7, "Ab": 8, "A": 9, "Bb": 10, "B": 11}


def one(b):
    r = subprocess.run(["ffmpeg", "-v", "error", "-threads", "1", "-i", "pipe:0", "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"], input=b, capture_output=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2)


for p in sorted((D / "dl").glob("*.js")):
    t = p.read_text()
    it = [(12 * (int(o) + 1) + NAME[n], base64.b64decode(b)) for n, o, b in re.findall(r'"([A-G]b?)(\d)"\s*:\s*"data:audio/ogg;base64,([^"]+)"', t)]
    it = [x for x in it if 30 <= x[0] <= 96]
    with ThreadPoolExecutor(4) as ex:
        w = list(ex.map(one, [b for _, b in it]))
    np.savez(D / (p.stem + ".npz"), **{str(m): x for (m, _), x in zip(it, w)})
    print(p.stem, len(w), "音")
