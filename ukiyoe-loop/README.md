# 動く浮世絵

北斎・写楽・広重の12枚の浮世絵が、次々に姿を変えながら動きつづける映像を、iPhone の全画面でくり返し流す。
和風の音楽(プログラムで作ったもの)も一緒に流す。駅のデジタルサイネージのように、趣きある日本と現代らしさ、
生きるが如くのダイナミックな動きで目を引く。自分で使うだけのアプリで、App Store には出さない。

流れ(1周 104.5秒):神奈川沖浪裏 → 赤富士 → 八方睨み鳳凰図 → 写楽 → 北斎肖像 → 駿州江尻 → 洗馬 → 蒲原 夜之雪
→ 日本橋 朝之景 → 大はしあたけの夕立 → 庄野 白雨 → 山下白雨 → 神奈川沖浪裏に戻る。くわしくは [STORYBOARD.md](STORYBOARD.md)。

作り方は3段になっている。
- **変身の部分**:AI(Kling)で作った区間の動画。カクつきを自作の補間で直してから使う
- **絵を見せる部分**:美術館の高精細な原画そのものを、手前と奥の層に切り分け、舞台の書き割りのように奥行きをつけて動かす
- **場面の切り替え**:筆の三振り、版画の摺り、木戸、稲妻の裂け目、波の舞台を、プログラムだけで描く

## フォルダ

| 場所 | 中身 |
| --- | --- |
| `images/` | 12枚を 1920×1296 にそろえたもの(`tools/prepare_images.py` で作成)。仮の素材から作った2枚は `work/images/` |
| `STORYBOARD.md` | 絵コンテ(流れ・見せ場・指示文の日本語の意味) |
| `prompts.json` | 区間ごとの指示文(下書き入り) |
| `segments/` | 区間ごとの動画、最後のコマ、確認用の5コマ並べ |
| `tools/kling.py` | Kling に送る・待つ・受け取る |
| `tools/make_segment.py` | 区間を1つ作る |
| `tools/join.py` | 区間を順につないで1本にする |
| `tools/smooth_motion.py` | AI 動画のカクつき(止まりコマ)を見つけて、間のコマを描き直す |
| `tools/render/` | 仕上げの描画。`director.py`=演出表(拍・カメラ・天気)、`stage.c`=描画、`make_plates.py`・`new_sources.py`・`crisp.py`=原画の準備、`make_layers.py`=手前と奥の切り分けと版の分解、`still.py`=下見、`build.py`=まとめ |
| `tools/sound/` | 楽器と自然の音(`string.c`=弦の振動の計算、`instruments.py`=計算で作る音、`real.py`=本物の録音で弾く、`get_samples.py`=録音を1音ずつに分ける) |
| `tools/make_music.py` | 映像と同じ拍で、音楽と効果音を作る(`ios/HokusaiLoop/hokusai-music.wav`) |
| `ios/` | iPhone アプリ(Xcode で開く) |
| `SOURCES.md` | 絵の出どころとライセンス |

## 使い方

### 1. 鍵を置く
`.env.example` を `.env` という名前でコピーし、Kling の鍵(アクセスキーとシークレットキー)を書く。
`.env` は `.gitignore` に入っているので GitHub には保存されない。

### 2. 指示文を確かめる
`prompts.json` に7区間ぶんの下書きが入っている。日本語の意味は `STORYBOARD.md`。

### 3. 区間を1つずつ作る
```
python3 tools/make_segment.py seg1 --dry-run   # 送る内容の確認だけ
python3 tools/make_segment.py seg1             # 神奈川沖浪裏から始め、赤富士に着地(5秒、約0.35ドルの見込み)
python3 tools/make_segment.py seg2             # 区間1の最後のコマから始め、八方睨み鳳凰図に着地
…
python3 tools/make_segment.py seg7             # 区間6の最後のコマから始め、神奈川沖浪裏に着地
```
気に入らなければ、同じ区間をもう一度作れば上書きされる。ある区間を作り直したら、そのあとの区間も作り直す。

### 4. つなぐ
```
python3 tools/join.py
```
`ios/HokusaiLoop/hokusai-loop.mp4` ができる。区間2以降の先頭1コマ(前の区間の最後と同じ絵)は
捨てるので、つなぎ目で止まらない。

### 4.5 画質を上げる(Figma Weave の Topaz Video Upscaler)
つないだ動画を Weave に送り、Topaz Video Upscaler(Proteus)で「2倍の細かさ・1秒60コマ」にする
(2026-10-29 は 176 クレジット)。できた動画(3504×2360、約600MB)は大きすぎるので、アプリ用に
1.5倍(2628×1770)の HEVC に書き出し直して `ios/HokusaiLoop/hokusai-loop.mp4` にする:
```
ffmpeg -i 画質を上げた動画.mp4 -vf scale=2628:1770:flags=lanczos -c:v libx265 -crf 20 \
  -tag:v hvc1 -an -movflags +faststart ios/HokusaiLoop/hokusai-loop.mp4
```
Topaz は長さに関係なく1回 176 クレジットかかる。1区間だけ作り直したときは、クレジットを使わずに
その区間だけ手元で 60コマ・2628×1770 にし(ffmpeg の minterpolate と lanczos 拡大)、画質を上げた
動画の同じ位置(24コマの n コマ目 = 60コマの 2.5n コマ目)に差し込む。差し込みは、前の区間の
止まった最後の絵から始めると跳びが出ない(2026-10-29 に区間3でこの方法を使った)。

### 4.6 仕上げの描画(2026-12-22 から。AI のクレジットは使わない)
用意するもの:区間の動画 `segments/seg1〜12.mp4`、画質を上げた1本 `work/upscaled/hokusai-loop-12seg-2x60.mp4`、
美術館の原画 `work/met/`、大きい画像 `images/3-phoenix-study.jpg` と `images/5-hokusai-portrait-large.jpg`
(`SOURCES.md` の画像)。どれも GitHub にはないが、`SOURCES.md` と `segments/*.json` をもとに取り寄せ直せる。
```
mkdir -p work/bin
C="gcc -O3 -march=native -ffast-math -w -ftrivial-auto-var-init=zero"
$C -o work/inbetween tools/render/inbetween.c -lm
$C -DDIV=1 -o work/bin/stage1 tools/render/stage.c -lm       # 本番
$C -DDIV=3 -o work/bin/stage3 tools/render/stage.c -lm       # 下見(3分の1の大きさ)
gcc -O3 -shared -fPIC -o work/bin/fill.so tools/render/fill.c
gcc -O3 -shared -fPIC -o work/bin/string.so tools/sound/string.c -lm
python3 tools/smooth_motion.py plan && python3 tools/smooth_motion.py fill   # AI 動画のカクつきを直す
python3 tools/render/build.py clean
python3 tools/render/make_plates.py          # 原画の準備
python3 tools/render/wide_ohashi.py          # 大はしの両わきを描き足す(build.py clean のあと)
python3 tools/render/new_sources.py          # 黒地の鳳凰と、大きい北斎肖像
python3 tools/render/crisp.py 3 5            # 線を立て、和紙の目を重ねる
python3 tools/render/make_layers.py          # 手前と奥に切り分ける
python3 -c "import sys;sys.path.insert(0,'tools');import numpy as np,smooth_motion as m;np.save('work/smooth/tl.npy',m.timeline().astype(np.uint8))"
python3 tools/render/director.py             # 演出表を作る(拍・カメラを変えるときはここ)
python3 tools/render/still.py 確かめ.jpg 4 0b 42.5b 83b 200b   # 好きな拍を描いて見る
python3 tools/render/build.py preview        # 小さい画面で全編(work/prev/all.mp4)
python3 tools/render/build.py render && python3 tools/render/build.py encode
python3 tools/make_music.py                  # 音楽と効果音(録音がないときや --synth を付けたときは、全部計算の音)
```

楽器の録音は `samples/dl/` に置く(GitHub には置かない):
```
mkdir -p samples/dl
R=https://raw.githubusercontent.com/gleitz/midi-js-soundfonts/gh-pages
for sf in FluidR3_GM MusyngKite; do for n in koto shamisen shakuhachi taiko_drum; do
  curl -o samples/dl/${sf}_$n.js $R/$sf/$n-ogg.js; done; done
python3 tools/sound/get_samples.py
```

### 5. iPhone に入れる(Mac で)
1. `ios/HokusaiLoop.xcodeproj` を Xcode(16 以降)で開く
2. 左の HokusaiLoop → Signing & Capabilities → Team に自分の Apple アカウントを選ぶ
   (Bundle Identifier が使えないと言われたら、`jp.personal.HokusaiLoop` を別の名前に変える)
3. iPhone をつないで ▶ で実行
4. 初回は iPhone の 設定 → 一般 → VPN とデバイス管理 で、自分の開発者アプリを信頼する
   (iPhone の「デベロッパモード」をオンにする必要がある場合もある)

無料の Apple アカウントで入れたアプリは7日で開けなくなるので、そのときはもう一度 ▶ で入れ直す。

アプリの動き:
- 動画全体が見えるように収め、余白は黒
- 和風の音楽を一緒に流す(iPhone が消音モードのときは鳴らない)。文字やボタンは出さない。ステータスバーとホームバーも隠す
- 前に出ているあいだは画面を自動で消さない
- `hokusai-loop.mp4` がまだないときは黒い画面のまま

## 必要なもの
- Python 3(Pillow)、ffmpeg
- 作業する環境から Kling の窓口(`api-singapore.klingai.com` など)と、動画の置き場所に接続できること
