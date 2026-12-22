#include <stdio.h>
#include "flow.h"
// 使い方: flowtest W H f alpha a.rgb b.rgb out.rgb(t=0.25,0.5,0.75 の3枚)
int main(int c, char **v) { int W = atoi(v[1]), H = atoi(v[2]); size_t n = (size_t)W * H * 3; uint8_t *a = malloc(n), *b = malloc(n), *o = malloc(n);
  FILE *f = fopen(v[5], "rb"); if (fread(a, 1, n, f) != n) return 1; fclose(f); f = fopen(v[6], "rb"); if (fread(b, 1, n, f) != n) return 1; fclose(f);
  FlowPair p = pair_flow(a, b, W, H, atoi(v[3]), atof(v[4])); f = fopen(v[7], "wb");
  for (int i = 1; i < 4; i++) { between(a, b, &p, W, H, i * .25f, o); fwrite(o, 1, n, f); } fclose(f); return 0; }
