"""動画の1周(約100秒)にぴったり合う、くり返し用の和風の音楽を作る。

    python3 tools/make_music.py

出力:ios/HokusaiLoop/hokusai-music.wav(44.1kHz、ステレオ、16bit)

- 箏の音は、弦をはじいたときの倍音を重ねて作る(高い倍音ほど早く消える)
- 三味線の音は、バチで弾く鋭い出だし、「さわり」のビーンという響き、胴の皮を打つ音で作る。
  動きの大きい場面のリズムを三味線、静かな場面を箏が受け持つ
- 音階は箏でよく使う都節音階(レ・ミ♭・ソ・ラ・シ♭)
- 太鼓は2種類:低く大きく響く大太鼓と、高く締まった音の締太鼓。全編を約129拍/分の同じ拍で刻む。
  写楽の見得では歌舞伎の拍子木を鳴らす
- 低い持続音を薄く敷く
- 人の掛け声(よーっ、はっ、いやーっ、それっ、日本一)を場面の山場に入れる。
  掛け声は Figma Weave の音声 AI(Qwen-3 TTS)で作り、sounds/ に切り分けて置いている
- 長さは動画の1周ちょうど。終わりにはみ出した余韻は始まりへ回し込み、残響も「輪」として
  かけるので、くり返し再生しても切れ目が出ない
- 録音や既存の曲は使っていない(すべてこのプログラムで作った音)
"""

import json
import wave
from pathlib import Path

import numpy as np

SOUNDS = Path(__file__).resolve().parent.parent / "sounds"

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "ios" / "HokusaiLoop" / "hokusai-music.wav"

SR = 44100
# 1周の長さと場面の節目は、演出表(tools/render/director.py が書く scenes.json)から読む
SC = json.loads((Path(__file__).resolve().parent / "render" / "scenes.json").read_text())
FPS = SC["fps"]
LOOP_FRAMES = SC["total"]
L = round(LOOP_FRAMES / FPS * SR)      # 1周の長さ(サンプル数)
T = L / SR
BEATS = 4 * round(T * 129 / 60 / 4)    # 1周がちょうど小節で割り切れる拍数
S16 = T / BEATS / 4                    # 16分音符の長さ(秒)

# 都節音階:レを基準に 0, 1, 5, 7, 8 半音
SCALE = [0, 1, 5, 7, 8]
BASE = 146.83  # D3


def pitch(degree):
    """音階の段(0 からの通し番号)を周波数にする。5 段ごとに1オクターブ上がる。"""
    octave, step = divmod(degree, len(SCALE))
    return BASE * 2 ** (octave + SCALE[step] / 12)


rng = np.random.default_rng(7)
buf = np.zeros((2, L))


def place(signal, start_sec, pan=0.0):
    """信号を start_sec から置く。1周の終わりを越えた分は始まりへ回し込む。"""
    n = signal.shape[-1]
    idx = (round(start_sec * SR) + np.arange(n)) % L
    left = np.sqrt(0.5 * (1 - pan))
    right = np.sqrt(0.5 * (1 + pan))
    np.add.at(buf[0], idx, signal * left)
    np.add.at(buf[1], idx, signal * right)


def koto(freq, vel=1.0, dur=3.2, bend=0.0):
    """箏のような、はじいた弦の音。bend を付けると、はじいた後に音をわずかに押し上げる(押し手)。"""
    t = np.arange(int(dur * SR)) / SR
    # 押し手:0.15 秒後から 0.25 秒かけて bend 半音上げる
    ramp = np.clip((t - 0.15) / 0.25, 0, 1)
    f_t = freq * 2 ** (bend * (3 * ramp ** 2 - 2 * ramp ** 3) / 12)
    phase = 2 * np.pi * np.cumsum(f_t) / SR
    y = np.zeros_like(t)
    for k in range(1, 10):
        inharm = 1 + 0.0004 * k * k                  # 弦のわずかな音程のずれ
        amp = (1 / k ** 1.15) * (1.0 if k % 4 else 0.35)  # はじく位置で弱まる倍音
        decay = 1.1 + 0.9 * k                        # 高い倍音ほど早く消える
        y += amp * np.sin(k * inharm * phase) * np.exp(-decay * t)
    attack = rng.standard_normal(len(t)) * np.exp(-t * 90) * 0.15  # 爪が弦に当たる音
    y = (y + attack) * np.minimum(1, t * 400)
    return 0.17 * vel * y


def taiko(vel=1.0, dur=0.9):
    """低い太鼓の音(音程が下がりながら消える)。"""
    t = np.arange(int(dur * SR)) / SR
    f_t = 48 + 55 * np.exp(-t * 18)
    y = np.sin(2 * np.pi * np.cumsum(f_t) / SR) * np.exp(-t * 6)
    y += rng.standard_normal(len(t)) * np.exp(-t * 60) * 0.25
    return 0.5 * vel * y


def shamisen(freq, vel=1.0, dur=1.3, slide=0.0):
    """三味線のような音。slide を付けると、弾いた直後に音を滑らせる(すり)。"""
    t = np.arange(int(dur * SR)) / SR
    ramp = np.clip(t / 0.12, 0, 1)
    f_t = freq * 2 ** (slide * (3 * ramp ** 2 - 2 * ramp ** 3) / 12)
    f_t = f_t * (1 + 0.006 * np.exp(-t * 40))         # バチで強く弾いた直後、音がわずかに高い
    phase = 2 * np.pi * np.cumsum(f_t) / SR
    y = np.zeros_like(t)
    for k in range(1, 17):
        amp = 1 / k ** 0.75                             # 箏より高い倍音が強く、明るい音
        decay = 2.6 + 1.5 * k                           # 箏より早く消える
        y += amp * np.sin(k * (1 + 0.0002 * k * k) * phase) * np.exp(-decay * t)
    # さわり:弦が棹にふれて出るビーンという響き。音をわずかにつぶして倍音を足す
    sawari = np.tanh(2.5 * y) - np.tanh(0.8 * y) * 0.9
    y = y + 0.55 * sawari * np.exp(-t * 3.5)
    # バチが胴の皮を打つ「ペン」という音
    hit = rng.standard_normal(len(t))
    hit = (hit - np.convolve(hit, np.ones(12) / 12, mode="same")) * np.exp(-t * 140)
    body = np.sin(2 * np.pi * 190 * t) * np.exp(-t * 45)
    y = y * 0.5 + 0.35 * hit + 0.5 * body
    y *= np.minimum(1, t * 900)
    return 0.27 * vel * y


def sham(time, degree, vel=0.8, slide=0.0, dur=1.3):
    jitter = rng.normal(0, 0.005)
    place(shamisen(pitch(degree), vel, dur, slide), time + jitter, 0.1)  # 三味線は前に、ほぼ中央


def sham_run(start, end, degrees, vel=0.7):
    for tm, d in zip(np.linspace(start, end, len(degrees), endpoint=False), degrees):
        sham(tm, d, vel)


# 円い皮が振動するときの響きの比(低い音を 1 とする)。和太鼓らしい、音程のずれた重なりになる
MEMBRANE = [(1.00, 1.0, 1.0), (1.59, 0.55, 1.6), (2.14, 0.35, 2.3), (2.30, 0.30, 2.6),
            (2.65, 0.22, 3.2), (2.92, 0.16, 3.8), (3.16, 0.12, 4.5), (3.50, 0.08, 5.5)]


def drumhead(f0, dur, decay, drop=0.06):
    """皮の響き。f0 は一番低い音、decay は低い音の消える速さ(小さいほど長く響く)。
    打った直後は皮が強く張るので、音がわずかに高く、すぐ落ち着く。"""
    t = np.arange(int(dur * SR)) / SR
    bend = 1 + drop * np.exp(-t * 12)
    y = np.zeros_like(t)
    for ratio, amp, dk in MEMBRANE:
        phase = 2 * np.pi * np.cumsum(f0 * ratio * bend) / SR + rng.uniform(0, 2 * np.pi)
        y += amp * np.sin(phase) * np.exp(-decay * dk * t)
    return t, y


def odaiko(vel=1.0, dur=3.2):
    """長胴太鼓(大太鼓)の「ドーン」。低く、長く響く。"""
    t, y = drumhead(78, dur, 1.15)
    y += 0.8 * np.sin(2 * np.pi * 52 * t) * np.exp(-t * 2.2) * np.minimum(1, t * 200)  # 腹に響く低い鳴り
    # 胴の木の鳴りと、撥が皮に当たる音(高すぎない、こもった音)
    n = rng.standard_normal(len(t))
    soft = np.convolve(n, np.ones(40) / 40, mode="same")
    y += soft * np.exp(-t * 18) * 3.0
    y += np.convolve(n, np.ones(6) / 6, mode="same") * np.exp(-t * 90) * 0.5
    y *= np.minimum(1, t * 600)
    return 0.6 * vel * y


def ka(vel=1.0, dur=0.25):
    """縁打ち「カッ」。撥で太鼓の木の縁を打つ乾いた音。"""
    t = np.arange(int(dur * SR)) / SR
    y = (np.sin(2 * np.pi * 1180 * t) + 0.7 * np.sin(2 * np.pi * 1870 * t)
         + 0.4 * np.sin(2 * np.pi * 2650 * t)) * np.exp(-t * 70)
    n = rng.standard_normal(len(t))
    y += (n - np.convolve(n, np.ones(4) / 4, mode="same")) * np.exp(-t * 400) * 0.3
    return 0.32 * vel * y


def shime(vel=1.0, dur=0.6):
    """締太鼓の「テン」。強く張った皮の、高く張りのある音。"""
    t, y = drumhead(420, dur, 9.0, drop=0.03)
    n = rng.standard_normal(len(t))
    y += np.convolve(n, np.ones(8) / 8, mode="same") * np.exp(-t * 160) * 0.6  # 撥の当たり
    y *= np.minimum(1, t * 900)
    return 0.3 * vel * y


def hyoshigi(vel=1.0, dur=0.3):
    """拍子木:歌舞伎で見得を切るときの「チョン」。"""
    t = np.arange(int(dur * SR)) / SR
    y = (np.sin(2 * np.pi * 2350 * t) + 0.6 * np.sin(2 * np.pi * 3720 * t)) * np.exp(-t * 55)
    y += rng.standard_normal(len(t)) * np.exp(-t * 300) * 0.4
    return 0.5 * vel * y


def groove(start, end, pattern, vel=1.0, beats=11):
    """start〜end を beats 拍に分け、16分音符ごとに pattern の文字で太鼓を打つ。
    O=大太鼓(強) o=大太鼓(弱) K=縁打ち「カッ」 X=締太鼓(強) x=締太鼓(弱) .=休み。
    pattern はくり返して使う。"""
    step = (end - start) / beats / 4
    n = int(round((end - start) / step))
    for i in range(n):
        ch = pattern[i % len(pattern)]
        tm = start + i * step
        if ch == "O":
            place(odaiko(1.0 * vel), tm, -0.05)
        elif ch == "o":
            place(odaiko(0.6 * vel), tm, -0.05)
        elif ch == "K":
            place(ka(0.9 * vel), tm, -0.15)
        elif ch == "X":
            place(shime(1.0 * vel), tm, 0.25)
        elif ch == "x":
            place(shime(0.55 * vel), tm, 0.25)


def voice(name, time, vel=1.0, pan=0.0):
    """sounds/kakegoe-<name>.wav の掛け声を置く。ファイルがなければ何もしない。"""
    path = SOUNDS / f"kakegoe-{name}.wav"
    if not path.exists():
        return
    with wave.open(str(path)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(float) / 32767
    place(0.55 * vel * x, time, pan)


def note(time, degree, vel=0.8, bend=0.0, dur=3.2):
    jitter = rng.normal(0, 0.008)  # 人が弾いたような、わずかなゆらぎ
    pan = np.clip((degree - 7) / 10, -0.6, 0.6) - 0.2  # 箏は少し左に
    place(koto(pitch(degree), vel, dur, bend), time + jitter, pan)


def run(start, end, degrees, vel=0.7, bend_every=0, bend=1.0):
    """start〜end のあいだに、degrees の音を等間隔に弾く。"""
    times = np.linspace(start, end, len(degrees), endpoint=False)
    for i, (tm, d) in enumerate(zip(times, degrees)):
        b = bend if bend_every and i % bend_every == bend_every - 1 else 0.0
        note(tm, d, vel, b)


def IN(k):
    """場面 k の原画が始まる時刻"""
    return SC["live"][str(k)][0] / FPS % T


def OUTT(k):
    """場面 k の原画が終わり、次への変身が始まる時刻"""
    return SC["live"][str(k)][1] / FPS % T


def C(k, f):
    """区間 k(変身)の f コマ目が映る時刻"""
    a = np.array(SC["cues"][str(k)], float)
    return float(np.interp(f, a[:, 0], a[:, 1])) / FPS


def Q(t, n=1):
    """いちばん近い16分音符(n=2 なら8分、4 なら1拍)にそろえる"""
    return round(t / (S16 * n)) * S16 * n


def beat(start, end, pattern, vel=1.0, swell=0.0):
    """全編共通の拍の上で、start〜end を太鼓で刻む。swell は終わりへ向けた強まり"""
    i0, i1 = round(start / S16), round(end / S16)
    for i in range(i0, i1):
        ch = pattern[i % len(pattern)]
        v = vel * (1 + swell * (i - i0) / max(1, i1 - i0))
        tm = i * S16
        if ch in "Oo":
            place(odaiko((1.0 if ch == "O" else 0.6) * v), tm, -0.05)
        elif ch == "K":
            place(ka(0.9 * v), tm, -0.15)
        elif ch in "Xx":
            place(shime((1.0 if ch == "X" else 0.55) * v), tm, 0.25)


def kphrase(start, degrees, n=2, vel=0.6, grow=0.0):
    """琴の節。n=2 で8分音符、4 で1拍ずつ。None は休み"""
    t0 = Q(start, 2)
    for i, d in enumerate(degrees):
        if d is not None:
            note(t0 + i * n * S16, d, vel * (1 + grow * i / len(degrees)))


def sphrase(start, degrees, n=1, vel=0.55, grow=0.0, dur=1.3):
    """三味線の節"""
    t0 = Q(start, 2)
    for i, d in enumerate(degrees):
        if d is not None:
            sham(t0 + i * n * S16, d, vel * (1 + grow * i / len(degrees)), dur=dur)


def climax(at, ka_n=4, don_n=3, gap=2):
    """山場:「カカカッ」のあとに大太鼓の連打"""
    at = Q(at, 2)
    for i in range(ka_n):
        place(ka(0.8 + 0.1 * i), at - (ka_n - i) * S16 * .75, -0.15)
    for i in range(don_n):
        place(odaiko(1.0), at + i * gap * S16, -0.05 + 0.1 * (i % 2))
    return at


def roll(start, end, v0, v1, n=1, inst=shime, pan=0.25):
    """だんだん強くなる細かい刻み"""
    tm = np.arange(Q(start), end - S16 * .5, S16 * n)
    for i, x in enumerate(tm):
        place(inst(v0 + (v1 - v0) * i / len(tm)), x, pan * ((i % 2) * 2 - 1) if pan else 0)


# ==== 1 神奈川沖浪裏 → 赤富士 ====
place(taiko(1.0), 0); place(odaiko(1.0), 0); place(odaiko(.8), S16 * 3)
for d in (5, 7, 9, 12):
    note(0, d, 0.9)
beat(S16 * 4, C(1, 44), "O.KoO.K.O.oKK.xK", .95, .2)
kphrase(S16 * 6, [10, 11, 12, 13, 14, 15, 14, 12], 2, .6, .4)          # うねり
sphrase(OUTT(1) - .2, [5, 5, 7, 5, 7, 7, 8, 7, 8, 10, 8, 10, 12, 10, 12, 13], 1, .6, .4)  # 波が立ち上がる
hit = climax(C(1, 44), 4, 4)                                           # 砕ける
kphrase(hit, [16, 14, 12, 10, 8, 6], 1, .85)
for d in (5, 10):
    sham(hit, d, 1.0)
beat(hit + S16 * 8, IN(2), "O.xKK.x.o.oKK.xK", .85, -.25)
sphrase(hit + S16 * 10, [10, 8, 10, 7, 10, 8, 12, 10, 8, 7, 8, 10, 12, 13, 12, 10], 1, .5)
kphrase(C(1, 88), [9, None, 12, None, 11, 9], 2, .5)

# ==== 2 赤富士(朝の光)→ 鳳凰 ====
place(odaiko(.9), Q(IN(2), 4))
for d in (5, 9, 12, 14):
    note(Q(IN(2), 4), d, .7, dur=4.0)
beat(IN(2) + S16 * 4, OUTT(2), "O...x.K.o...x.K.", .7)
kphrase(IN(2) + S16 * 6, [14, None, 12, None, 11, 12, 14, 15], 2, .5)
beat(OUTT(2), C(2, 62), "O.xKK.x.o.oKK.xK", .8, .35)
kphrase(C(2, 24), [7, 9, 10, 12, 14, 15, 17, 19], 2, .55, .5)
sphrase(C(2, 38), [5, 7, 8, 10, 8, 10, 12, 13, 12, 13, 15, 17], 1, .5, .5)
hit = climax(C(2, 62), 5, 3)                                           # 鳳凰が姿を現す
for d in (12, 15, 17, 19):
    note(hit, d, .8, dur=4.0)
sham(hit, 10, .9, slide=2.0)
beat(hit + S16 * 6, IN(3), "O.xKK.x.o.oKK.xK", .85)
sphrase(hit + S16 * 8, [15, 13, 15, 12, 13, 10, 12, 10, 8, 10, 12, 13], 1, .55)

# ==== 3 鳳凰(金の光)→ 写楽 ====
beat(IN(3), OUTT(3), "O.xKo.x.O.xKo.xK", .85)
kphrase(IN(3) + S16 * 2, [19, 17, 15, 17, 14, 15, 12, 14], 2, .45)     # 金の光が走る
kphrase(IN(3) + S16 * 2, [12, 14, 15, 17, 19, 20, 19, 17], 1, .3)
eye = C(3, 73)
gap = np.cumsum(np.geomspace(.42, .075, 60))
gap = gap[gap < eye - OUTT(3) - .05]
for i, x in enumerate(gap):                                            # 目へ寄る。だんだん速く
    place(shime(.35 + .5 * i / len(gap)), OUTT(3) + x, .2)
    if i % 2 == 0:
        sham(OUTT(3) + x, 5 if i % 3 else 8, .4 + .4 * i / len(gap))
beat(OUTT(3), eye - S16 * 6, "O.......o.......", .8, .3)
hit = climax(eye, 6, 2, 3)                                             # 見得
for d in (2, 5, 8, 11):
    note(hit, d, .95)
for d in (5, 8, 12):
    sham(hit, d, 1.0, dur=1.6)
place(hyoshigi(1.0), hit + S16 * 6, .3); place(hyoshigi(.9), hit + S16 * 9, .3)
beat(hit + S16 * 12, IN(4), "O.....K.o...K.K.", .75)

# ==== 4 写楽 → 北斎 ====
place(odaiko(1.0), Q(IN(4), 4)); place(hyoshigi(.9), Q(IN(4), 4) + S16 * 2, .3)
voice("nipponichi", Q(IN(4), 4) + S16 * 7, .9, .25)
beat(IN(4) + S16 * 4, OUTT(4), "O..xK.x.o..xK.xK", .7)
for tm, d, sl in ((10, 7, 0.0), (14, 8, 1.0), (18, 10, 0.0)):
    sham(Q(IN(4), 4) + tm * S16, d, .7, slide=sl, dur=1.6)
beat(OUTT(4), IN(5), "O.x.K...o.x.K...", .65, -.5)
kphrase(C(4, 24), [13, 11, 10, 8, 7, 5, None, 7, None, 10], 2, .5, -.3)
sphrase(C(4, 50), [12, None, 10, 8, 7, None, 5, None, 7, 8, 10, None], 1, .4)

# ==== 5 北斎(静けさ)→ 江尻 ====
place(odaiko(.6), Q(IN(5), 4))
note(Q(IN(5), 4) + S16 * 2, 7, .45, bend=1.0, dur=4.0)
note(Q(IN(5), 4) + S16 * 10, 10, .4, dur=4.0)
hit = climax(C(5, 12), 3, 2)                                           # 風が起こる
voice("sore", hit, .9, -.1)
beat(hit + S16 * 4, IN(6), "O.KxK.xKo.oKKxKx", .85)
for j, x in enumerate(np.arange(hit + S16 * 4, IN(6) - .5, S16 * 12)):
    k = [10, 12, 11, 13, 10, 12][j % 6]
    kphrase(x, [k, k + 2, k + 1, k + 3, k + 2], 1, .42)
    sphrase(x + S16 * 6, [k - 2, k, k - 1, k + 1, k, k + 2, k + 1, k - 1], 1, .5, dur=.8)

# ==== 6 江尻(風)→ 洗馬 ====
beat(IN(6), OUTT(6), "O.KxK.xKo.oKKxKx", .9)
sphrase(IN(6) + S16 * 2, [10, 12, 11, 13, 12, 14, 13, 15, 13, 12, 10, 12, 10, 8, 7, 8], 1, .6)
kphrase(IN(6) + S16 * 8, [17, 15, 14, 15, 12, 14, 10], 2, .45)
beat(OUTT(6), IN(7), "O.xKK.xKo.x.K.x.", .75, -.45)
kphrase(C(6, 30), [12, None, 10, None, 9, None, 7, None, 5], 2, .45)
sphrase(C(6, 40), [5, 7, 8, 7, 5, 7, 8, 10, 8, 7, 5, None], 1, .42, -.3)

# ==== 7 洗馬(月)→ 蒲原 ====
place(odaiko(.6), Q(IN(7), 4))
for d in (5, 12):
    note(Q(IN(7), 4), d, .5, dur=4.0)
beat(IN(7) + S16 * 8, C(7, 60), "O.......o...K...", .5)
kphrase(IN(7) + S16 * 6, [12, None, 14, 12, None, 10, None, 9], 2, .42)
sham(Q(OUTT(7), 4), 8, .45, slide=-1.0, dur=1.8)
sham(Q(C(7, 30), 4), 7, .45, dur=1.8)
snow = np.sort(rng.uniform(C(7, 40), OUTT(8) + .8, 26))                # 雪:高い琴をまばらに
for i, x in enumerate(snow):
    note(x, int(rng.choice([12, 13, 15, 17, 18, 20])), .20 + .10 * rng.random(), dur=2.5)

# ==== 8 蒲原(雪の夜)→ 日本橋 ====
beat(IN(8) - S16 * 16, C(8, 30), "O.......o.......", .5)
for x, d, sl in ((2, 5, 0.0), (10, 8, -1.0), (18, 7, 0.0)):
    sham(Q(IN(8), 4) + x * S16, d, .5, slide=sl, dur=1.8)
place(hyoshigi(.9), Q(C(8, 24), 4), .3); place(hyoshigi(.8), Q(C(8, 24), 4) + S16 * 4, .3)
kphrase(C(8, 36), [5, 7, 9, 10, 12, 14, 15, 17], 2, .55, .4)
beat(C(8, 36), C(8, 68), "O...K...o...K.x.", .7, .4)
hit = climax(C(8, 68), 4, 2)                                           # 朝日、行列が歩きだす
voice("iyaa", hit - S16 * 2, .8, -.1)
for d in (10, 14, 17):
    note(hit, d, .75, dur=4.0)
beat(hit + S16 * 4, IN(9), "O.x.K.x.o.x.K.xK", .75)
sphrase(hit + S16 * 6, [10, 12, 10, 8, 10, 12, 13, 12, 10, 8, 10, None], 1, .5)

# ==== 9 日本橋(朝)→ 大はし ====
beat(IN(9), C(9, 38), "O.x.K.x.o.x.K.xK", .75)
kphrase(IN(9) + S16 * 4, [15, None, 14, 12, 14, None, 15, 17], 2, .5)
sphrase(IN(9) + S16 * 12, [8, 10, 12, 10, 13, 12, 10, 8, 10, 12, 10, 8], 1, .5)
hit = climax(C(9, 40), 3, 3)                                           # 空が暗くなり、夕立
note(hit, 6, .7, bend=-1.0, dur=4.0)
roll(hit + S16 * 4, IN(10), .22, .55)

# ==== 10 大はし(夕立)→ 庄野 ====
hit = climax(IN(10), 4, 3)
beat(hit + S16 * 6, OUTT(10), "O.xxK.xxo.xxK.xK", .9)
roll(hit + S16 * 6, OUTT(10), .30, .38)
sphrase(hit + S16 * 4, [8, 7, 5, 7, 8, 10, 8, 7, 8, 10, 12, 10, 13, 12, 10, 8, 10, 12, 13, 15], 1, .6, .2)
kphrase(hit + S16 * 8, [17, 15, 14, 12, 10, 9, 7, 9, 10, 12], 2, .5)
voice("sore", Q(C(10, 14), 4), .9, .1)                                 # 雨の坂を駆けだす
beat(OUTT(10), IN(11), "O.KxK.xKo.oKKxKx", .95)
for j, x in enumerate(np.arange(OUTT(10) + S16 * 2, IN(11) - .5, S16 * 12)):
    k = [8, 10, 9, 11, 10][j % 5]
    sphrase(x, [k, k + 2, k + 1, k + 3, k + 2, k + 4, k + 3, k + 1], 1, .6)

# ==== 11 庄野(風と雨)→ 山下白雨 ====
beat(IN(11), C(11, 44), "O.KxK.xKo.oKKxKx", .95, .15)
sphrase(IN(11) + S16 * 2, [12, 10, 8, 10, 12, 13, 12, 10, 13, 12, 10, 8, 7, 8, 10, 12], 1, .6)
kphrase(OUTT(11), [5, 7, 9, 10, 12, 14, 15, 17], 2, .6, .4)
hit = climax(C(11, 52), 5, 3)                                          # 黒い富士がそびえる
voice("ha1", hit, .9, -.1)
for d in (5, 9, 12, 15):
    note(hit, d, .85, dur=4.0)
beat(hit + S16 * 8, IN(12), "O.....x.o...K.x.", .7)

# ==== 12 山下白雨(稲妻)→ 大波 ====
for i, f in enumerate(SC["flash"][:2]):                                # 稲妻の光と同時に
    x = f / FPS
    place(odaiko(1.1), x); place(ka(1.0), x, -.2); place(ka(.8), x + .12, .2)
    for d in (5, 10, 12):
        sham(x, d, 1.0, dur=1.6)
    note(x, 18, .7, bend=1.0)
beat(SC["flash"][0] / FPS + S16 * 6, OUTT(12), "O...x...o...x.K.", .6)
x = SC["flash"][2] / FPS                                               # いちばん大きな稲光で、海へ変わる
beat(OUTT(12), x - S16 * 4, "O.xKK.x.o.oKK.xK", .75, .4)
roll(OUTT(12) + .5, x - S16 * 2, .25, .7)
hit = climax(x, 0, 4)
voice("ha2", hit + S16 * 4, .9, .1)
beat(hit + S16 * 8, T - S16 * 8, "O.xKO.xKO.xKOxKx", .8, .35)
n = 24
for i in range(n):                                                     # 大波へ。だんだん強く
    note(T - (n - i) * S16 * 2, [2, 5, 7, 5, 7, 9, 7, 9, 10, 9, 10, 12][i % 12] + (5 if i >= 12 else 0), .35 + .025 * i)
sphrase(T - 40 * S16, [5, 5, 7, 5, 8, 7, 8, 10, 7, 7, 8, 7, 10, 8, 10, 12, 8, 8, 10, 8, 12, 10, 12, 13, 10, 12, 13, 12, 15, 13, 15, 17, 15, 17, 15, 13, 15, 17, 18, 20],
        1, .4, 1.0, .7)
voice("yoo", T - 1.45, 1.0, 0.0)                                       # 「よーっ!」そのまま最初の大波へ
for i in range(8):
    place(odaiko(.45 + .05 * i), T - (8 - i) * S16, -.05 + .1 * (i % 2))
    place(ka(.5 + .06 * i), T - (8 - i) * S16 + S16 / 2, -.15)
voice("ha1", C(1, 44) - .06, 1.0, -.1)                                 # 大波が砕ける
voice("iyaa", C(2, 62) - .25, .9, .1)                                  # 鳳凰が現れる

# ---- 抑揚:山場以外を少し抑え、山場を大きく ----
# 1周を「輪」として扱い、終わりの盛り上がりがそのまま始まりの大波へ続くようにする
t_all = np.arange(L) / SR
peaks = [(0.2, 2.0), (C(1, 46), 1.6), (C(2, 64), 1.6), (C(3, 73), 1.2), (C(5, 14), 1.2), (IN(6) + 1, 1.5), (C(8, 70), 1.3),
         (IN(10) + 1.2, 2.4), (IN(11) + 1, 1.8), (C(11, 54), 1.3), (SC["flash"][0] / FPS, .8), (SC["flash"][1] / FPS, .8), (T - 1.0, 2.6)]
lift = np.zeros(L)
for at, width in peaks:
    dt = (t_all - at + T / 2) % T - T / 2              # 1周の輪の上での距離
    lift = np.maximum(lift, np.exp(-(dt / width) ** 2))
buf *= 0.74 + 0.26 * lift

# 低い持続音:レとラ。1周でちょうど整数回振動する高さにして、つなぎ目で位相がずれないようにする
t = np.arange(L) / SR
drone = np.zeros(L)
for f, a in ((73.42, 0.03), (110.0, 0.018), (146.83, 0.01)):
    f_loop = round(f * T) / T
    drone += a * np.sin(2 * np.pi * f_loop * t)
breath = 0.65 + 0.35 * np.sin(2 * np.pi * 3 * t / T - np.pi / 2)  # 1周で3回ゆっくり息をする
buf += drone * breath

# 残響:1周を「輪」とみなしてかける(終わりの響きが始まりに自然につながる)
ir_t = np.arange(int(3.0 * SR)) / SR
ir = rng.standard_normal(len(ir_t)) * np.exp(-ir_t / 0.75)
ir = np.convolve(ir, np.ones(8) / 8, mode="same")     # 響きを少し柔らかく
ir /= np.sqrt(np.sum(ir ** 2))
IR = np.fft.rfft(np.pad(ir, (0, L - len(ir))))
wet = np.stack([np.fft.irfft(np.fft.rfft(ch) * IR, n=L) for ch in buf])
mix = 0.9 * buf + 0.25 * wet

# 大きい所と小さい所の差をなだらかにする(約1.5秒の平均の大きさを、輪として測る)
win = int(1.5 * SR)
pw = np.concatenate([(mix ** 2).mean(0)] * 3)
cs = np.cumsum(np.concatenate([[0], pw]))
mid = np.arange(L, 2 * L)
level = np.sqrt((cs[mid + win // 2] - cs[mid - win // 2]) / win) + 1e-6
mix *= (np.median(level) / level) ** 0.55

# 音圧を上げる:いったんそろえてから、やわらかく頭を丸める(割れないように)
mix /= np.max(np.abs(mix))
mix = np.tanh(2.3 * mix) / np.tanh(2.3)
mix *= 0.9
pcm = (mix.T * 32767).astype(np.int16)
OUT.parent.mkdir(parents=True, exist_ok=True)
with wave.open(str(OUT), "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print(f"作りました: {OUT.relative_to(ROOT)}  {L / SR:.3f} 秒")
