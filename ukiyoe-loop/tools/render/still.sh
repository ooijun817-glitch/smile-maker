#!/bin/bash
# 演出表の1コマだけを描いて、確かめ用の絵にする: still.sh 行番号 出力.jpg [AI動画]
cd "$(dirname "$0")/../.."
n=$1; src=${3:-work/clean.mkv}; [ -f "$src" ] || src=work/upscaled/hokusai-loop-12seg-2x60.mp4
i=$(sed -n "$((n+1))p" work/film/score.txt | awk '{print int($2)}')
[ "$i" -lt 0 ] && i=0
ss=$(python3 -c "print(max(0,$i/60-0.004))")
ffmpeg -v error -threads 1 -ss $ss -i $src -frames:v 3 -vf scale=2628:1770:flags=lanczos:in_color_matrix=bt709:out_range=pc -f rawvideo -pix_fmt rgb24 - 2>/dev/null | work/bin/film work/film/score.txt $n $n work/plates | ffmpeg -v error -y -f rawvideo -pix_fmt rgb24 -s 2628x1770 -i - -vf scale=${SW:-876}:-1:flags=lanczos -frames:v 1 -update 1 -q:v 2 $2
