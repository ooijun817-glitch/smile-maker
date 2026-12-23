// 型づくりの手伝い。Python から呼ぶ(共有ライブラリ)。
#include <stdlib.h>
#include <stdint.h>
// ok が 0 でない画素だけを通って、種から広がる
void flood(const uint8_t *ok, int w, int h, const int *seed, int ns, uint8_t *out) {
  int *st = malloc(sizeof(int) * (size_t)w * h), n = 0;
  for (int i = 0; i < ns; i++) { int p = seed[i * 2 + 1] * w + seed[i * 2]; if (ok[p] && !out[p]) { out[p] = 255; st[n++] = p; } }
  while (n) { int p = st[--n], x = p % w, y = p / w, q[4] = {x ? p - 1 : -1, x < w - 1 ? p + 1 : -1, y ? p - w : -1, y < h - 1 ? p + w : -1};
    for (int i = 0; i < 4; i++) if (q[i] >= 0 && ok[q[i]] && !out[q[i]]) { out[q[i]] = 255; st[n++] = q[i]; } }
  free(st); }
// 小さすぎる島(値が 255 の塊)を消す
void drop(uint8_t *m, int w, int h, int min) {
  int *st = malloc(sizeof(int) * (size_t)w * h); uint8_t *seen = calloc((size_t)w * h, 1);
  for (int s = 0; s < w * h; s++) { if (seen[s] || m[s] < 128) continue; int n = 0, a = 0; st[n++] = s; seen[s] = 1;
    while (a < n) { int p = st[a++], x = p % w, y = p / w, q[4] = {x ? p - 1 : -1, x < w - 1 ? p + 1 : -1, y ? p - w : -1, y < h - 1 ? p + w : -1};
      for (int i = 0; i < 4; i++) if (q[i] >= 0 && !seen[q[i]] && m[q[i]] >= 128) { seen[q[i]] = 1; st[n++] = q[i]; } }
    if (n < min) for (int i = 0; i < n; i++) m[st[i]] = 0; }
  free(st); free(seen); }
