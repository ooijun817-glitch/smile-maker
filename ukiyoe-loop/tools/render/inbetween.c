// 動いたコマだけを標準入力から受け取り、間を描いて標準出力へ出す。
// 使い方: inbetween 幅 高さ 最初の番号 最後の番号 コマ1の時刻 コマ2の時刻 …(どれも60コマ版の番号。時刻は 2.5 きざみ)
#include <stdio.h>
#define SR 20
#define SL 1.2f
#include "flow.h"
int main(int c, char **v) {
  int W = atoi(v[1]), H = atoi(v[2]), i = atoi(v[3]), last = atoi(v[4]), n = c - 5; size_t sz = (size_t)W * H * 3;
  uint8_t *a = malloc(sz), *b = malloc(sz), *o = malloc(sz);
  if (fread(a, 1, sz, stdin) != sz) return 1;
  for (int k = 1; k < n; k++) { double t0 = atof(v[4 + k]), t1 = atof(v[5 + k]);
    if (fread(b, 1, sz, stdin) != sz) return 2;
    if (i < t1) { FlowPair p = pair_flow(a, b, W, H, 3, 3);
      for (; i < t1 && i <= last; i++) { float t = (i - t0) / (t1 - t0); if (t < .01f) fwrite(a, 1, sz, stdout); else { between(a, b, &p, W, H, t, o); fwrite(o, 1, sz, stdout); } }
      pair_free(&p); }
    uint8_t *q = a; a = b; b = q; }
  for (; i <= last; i++) fwrite(a, 1, sz, stdout);
  return 0; }
