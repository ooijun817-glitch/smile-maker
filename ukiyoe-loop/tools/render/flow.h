// 2枚の絵の間の動き(どの点がどこへ動いたか)を読み取り、間のコマを描く。
// 荒い絵から細かい絵へ順に見ていき、線の境目で動きが変わってもよいように、ずれに強い式で解く。
#pragma once
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
typedef struct { int w, h; float *d; } Pl;  // 1枚の面
static Pl pl_new(int w, int h) { Pl p = {w, h, (float *)calloc((size_t)w * h, sizeof(float))}; return p; }
static void pl_free(Pl *p) { free(p->d); p->d = 0; }
static inline float clampf(float x, float a, float b) { return x < a ? a : x > b ? b : x; }
static inline float bil(const Pl *p, float x, float y) {
  x = clampf(x, 0, p->w - 1.001f); y = clampf(y, 0, p->h - 1.001f);
  int xi = (int)x, yi = (int)y; float fx = x - xi, fy = y - yi; const float *q = p->d + (size_t)yi * p->w + xi;
  return (q[0] * (1 - fx) + q[1] * fx) * (1 - fy) + (q[p->w] * (1 - fx) + q[p->w + 1] * fx) * fy;
}
static void blur3(Pl *p, int n) {  // 軽いぼかし
  float *t = (float *)malloc(sizeof(float) * p->w * p->h);
  while (n--) {
    for (int y = 0; y < p->h; y++) for (int x = 0; x < p->w; x++) {
      const float *q = p->d + y * p->w; int a = x ? x - 1 : 0, b = x < p->w - 1 ? x + 1 : x;
      t[y * p->w + x] = .25f * q[a] + .5f * q[x] + .25f * q[b]; }
    for (int y = 0; y < p->h; y++) { int a = y ? y - 1 : 0, b = y < p->h - 1 ? y + 1 : y;
      for (int x = 0; x < p->w; x++) p->d[y * p->w + x] = .25f * t[a * p->w + x] + .5f * t[y * p->w + x] + .25f * t[b * p->w + x]; }
  }
  free(t);
}
static Pl resize_pl(const Pl *s, int w, int h) {
  Pl o = pl_new(w, h); float sx = (float)s->w / w, sy = (float)s->h / h;
  for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) o.d[y * w + x] = bil(s, (x + .5f) * sx - .5f, (y + .5f) * sy - .5f);
  return o;
}
// 大きな動きのための下ごしらえ:小さな四角ごとに、相手の絵のどこと合うかを広く探し、
// となり同士がばらばらにならないように、上下左右の4方向から見渡して決める。
#define G 6
#define PR 8
static void sgm(const Pl *a, const Pl *b, int R, float lam, Pl *U, Pl *V) {
  int w = a[0].w, h = a[0].h, gw = w / G, gh = h / G, D = 2 * R + 1, L = D * D, m = PR + R, sw = w + 2 * m, sh = h + 2 * m;
  uint8_t *A = malloc((size_t)sw * sh * 3), *B = malloc((size_t)sw * sh * 3);
  for (int y = 0; y < sh; y++) for (int x = 0; x < sw; x++) { int xx = x - m, yy = y - m; xx = xx < 0 ? 0 : xx >= w ? w - 1 : xx; yy = yy < 0 ? 0 : yy >= h ? h - 1 : yy;
    for (int c = 0; c < 3; c++) { A[((size_t)y * sw + x) * 3 + c] = a[c].d[yy * w + xx]; B[((size_t)y * sw + x) * 3 + c] = b[c].d[yy * w + xx]; } }
  size_t N = (size_t)gw * gh; float *C = malloc(4 * N * L), *S = calloc(N * L, 4), *M = malloc(4 * L * (gw > gh ? gw : gh));
  int P = 2 * PR + 1;
  for (int gy = 0; gy < gh; gy++) for (int gx = 0; gx < gw; gx++) { int cx = gx * G + G / 2 + m, cy = gy * G + G / 2 + m; float *c = C + ((size_t)gy * gw + gx) * L;
    for (int dy = -R; dy <= R; dy++) for (int dx = -R; dx <= R; dx++) { unsigned s = 0;
      for (int j = -PR; j <= PR; j += 2) { const uint8_t *p = A + ((size_t)(cy + j) * sw + cx - PR) * 3, *q = B + ((size_t)(cy + dy + j) * sw + cx + dx - PR) * 3; unsigned r = 0;
        for (int i = 0; i < P * 3; i++) r += abs(p[i] - q[i]); s += r; }
      *c++ = (float)s / (P * 3 * (PR + 1)) + .012f * sqrtf(dx * dx + dy * dy); } }
  for (int dir = 0; dir < 4; dir++) { int hor = dir < 2, n1 = hor ? gh : gw, n2 = hor ? gw : gh;
    float *prev = malloc(4 * L);
    for (int i = 0; i < n1; i++) { memset(prev, 0, 4 * L);
      for (int k = 0; k < n2; k++) { int kk = dir & 1 ? n2 - 1 - k : k; size_t id = hor ? (size_t)i * gw + kk : (size_t)kk * gw + i; float *c = C + id * L, *s = S + id * L, mn = 1e9;
        // 距離に応じた罰を足しながら、となりの候補を取り込む
        if (k) { for (int y = 0; y < D; y++) { float *p = prev + y * D; for (int x = 1; x < D; x++) if (p[x - 1] + lam < p[x]) p[x] = p[x - 1] + lam; for (int x = D - 2; x >= 0; x--) if (p[x + 1] + lam < p[x]) p[x] = p[x + 1] + lam; }
          for (int y = 1; y < D; y++) for (int x = 0; x < D; x++) { float t = prev[(y - 1) * D + x] + lam; if (t < prev[y * D + x]) prev[y * D + x] = t; }
          for (int y = D - 2; y >= 0; y--) for (int x = 0; x < D; x++) { float t = prev[(y + 1) * D + x] + lam; if (t < prev[y * D + x]) prev[y * D + x] = t; } }
        for (int l = 0; l < L; l++) if (prev[l] < mn) mn = prev[l];
        for (int l = 0; l < L; l++) { float q = prev[l] - mn; if (q > 14 * lam) q = 14 * lam; q += c[l]; prev[l] = q; s[l] += q; } } }
    free(prev); }
  *U = pl_new(gw, gh); *V = pl_new(gw, gh);
  for (size_t i = 0; i < N; i++) { float *s = S + i * L, mn = 1e18; int b = 0; for (int l = 0; l < L; l++) if (s[l] < mn) mn = s[l], b = l; U->d[i] = b % D - R; V->d[i] = b / D - R; }
  blur3(U, 1); blur3(V, 1); free(A); free(B); free(C); free(S); free(M);
}
// a から b への動き(u,v)を求める。ch 枚の面(明るさ・色)を使う
#define CH 3
static void flow(const Pl *a0, const Pl *b0, Pl *U, Pl *V, float alpha, int minw, Pl *u0, Pl *v0) {
  int W = a0[0].w, H = a0[0].h, lv = 1; float sc = 1;
  while (W * sc * .7f > minw && lv < 16) { sc *= .7f; lv++; }
  Pl u = {0}, v = {0};
  if (u0) { lv = 2; u = *u0; v = *v0; float s = .7f; int w = W * s + .5f, h = H * s + .5f; Pl t = resize_pl(&u, w, h); pl_free(&u); u = t; t = resize_pl(&v, w, h); pl_free(&v); v = t; for (int i = 0; i < w * h; i++) u.d[i] *= s, v.d[i] *= s; }
  Pl pa[16][CH], pb[16][CH];
  for (int c = 0; c < CH; c++) { pa[0][c] = a0[c]; pb[0][c] = b0[c]; }
  for (int l = 1; l < lv; l++) { float s = powf(.7f, l); int w = W * s + .5f, h = H * s + .5f;
    for (int c = 0; c < CH; c++) { Pl t = pl_new(pa[l-1][c].w, pa[l-1][c].h); memcpy(t.d, pa[l-1][c].d, sizeof(float) * t.w * t.h); blur3(&t, 1); pa[l][c] = resize_pl(&t, w, h);
      memcpy(t.d, pb[l-1][c].d, sizeof(float) * t.w * t.h); blur3(&t, 1); pb[l][c] = resize_pl(&t, w, h); pl_free(&t); } }
  for (int l = lv - 1; l >= 0; l--) {
    int w = pa[l][0].w, h = pa[l][0].h; size_t n = (size_t)w * h;
    if (!u.d) { u = pl_new(w, h); v = pl_new(w, h); }
    else { float r = (float)w / u.w, r2 = (float)h / u.h; Pl t = resize_pl(&u, w, h); pl_free(&u); u = t; t = resize_pl(&v, w, h); pl_free(&v); v = t;
      for (size_t i = 0; i < n; i++) { u.d[i] *= r; v.d[i] *= r2; } }
    float *J = (float *)malloc(sizeof(float) * n * 5), *du = (float *)malloc(4 * n), *dv = (float *)malloc(4 * n), *gx = (float *)malloc(4 * n), *gy = (float *)malloc(4 * n);
    float *Ix = (float *)malloc(4 * n * CH), *Iy = (float *)malloc(4 * n * CH), *It = (float *)malloc(4 * n * CH);
    int warps = l == 0 ? 2 : 4;
    for (int wp = 0; wp < warps; wp++) {
      for (int c = 0; c < CH; c++) { Pl wb = pl_new(w, h);
        for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) wb.d[y * w + x] = bil(&pb[l][c], x + u.d[y * w + x], y + v.d[y * w + x]);
        const float *A = pa[l][c].d;
        for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) { size_t i = y * w + x; int x0 = x ? x - 1 : 0, x1 = x < w - 1 ? x + 1 : x, y0 = y ? y - 1 : 0, y1 = y < h - 1 ? y + 1 : y;
          Ix[c * n + i] = .25f * (wb.d[y * w + x1] - wb.d[y * w + x0] + A[y * w + x1] - A[y * w + x0]);
          Iy[c * n + i] = .25f * (wb.d[y1 * w + x] - wb.d[y0 * w + x] + A[y1 * w + x] - A[y0 * w + x]);
          float ox = x + u.d[i], oy = y + v.d[i]; int in = ox >= 0 && oy >= 0 && ox <= w - 1 && oy <= h - 1;
          It[c * n + i] = in ? wb.d[i] - A[i] : 0; if (!in) Ix[c * n + i] = Iy[c * n + i] = 0; }
        pl_free(&wb); }
      memset(du, 0, 4 * n); memset(dv, 0, 4 * n);
      for (int out = 0; out < 2; out++) {
        for (size_t i = 0; i < n; i++) { float e = 0, a = 0, b = 0, d = 0, p = 0, q = 0;
          for (int c = 0; c < CH; c++) { float ix = Ix[c * n + i], iy = Iy[c * n + i], it = It[c * n + i], r = it + ix * du[i] + iy * dv[i]; e += r * r;
            float nr = 1.f / (ix * ix + iy * iy + 4.f); a += nr * ix * ix; b += nr * ix * iy; d += nr * iy * iy; p += nr * ix * it; q += nr * iy * it; }
          float ps = 1.f / sqrtf(e * .01f + .05f); J[i * 5] = a * ps; J[i * 5 + 1] = b * ps; J[i * 5 + 2] = d * ps; J[i * 5 + 3] = p * ps; J[i * 5 + 4] = q * ps; }
        for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) { size_t i = y * w + x, r = x < w - 1 ? i + 1 : i, b = y < h - 1 ? i + w : i;
          float a1 = u.d[r] + du[r] - u.d[i] - du[i], a2 = v.d[r] + dv[r] - v.d[i] - dv[i], b1 = u.d[b] + du[b] - u.d[i] - du[i], b2 = v.d[b] + dv[b] - v.d[i] - dv[i];
          float g = alpha / sqrtf(a1 * a1 + a2 * a2 + b1 * b1 + b2 * b2 + .01f); gx[i] = x < w - 1 ? g : 0; gy[i] = y < h - 1 ? g : 0; }
        int its = l == 0 ? 8 : 16;
        for (int k = 0; k < its; k++) for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) { size_t i = y * w + x;
          float sw = 0, su = 0, sv = 0;
#define NB(c, j) { float g = (c); sw += g; su += g * (u.d[j] + du[j]); sv += g * (v.d[j] + dv[j]); }
          if (x) NB(gx[i - 1], i - 1) if (x < w - 1) NB(gx[i], i + 1) if (y) NB(gy[i - w], i - w) if (y < h - 1) NB(gy[i], i + w)
          su -= sw * u.d[i]; sv -= sw * v.d[i]; const float *j = J + i * 5;
          du[i] = -.8f * du[i] + 1.8f * ((su - j[3] - j[1] * dv[i]) / (j[0] + sw + 1e-6f));
          dv[i] = -.8f * dv[i] + 1.8f * ((sv - j[4] - j[1] * du[i]) / (j[2] + sw + 1e-6f)); }
      }
      for (size_t i = 0; i < n; i++) { u.d[i] += clampf(du[i], -3, 3); v.d[i] += clampf(dv[i], -3, 3); }
    }
    free(J); free(du); free(dv); free(gx); free(gy); free(Ix); free(Iy); free(It);
    if (l) for (int c = 0; c < CH; c++) { pl_free(&pa[l][c]); pl_free(&pb[l][c]); }
  }
  *U = u; *V = v;
}
// 8bit の色の絵を、3倍粗い面 3 枚にする
static void shrink(const uint8_t *im, int W, int H, int f, Pl *o) {
  int w = W / f, h = H / f;
  for (int c = 0; c < 3; c++) o[c] = pl_new(w, h);
  for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) for (int c = 0; c < 3; c++) { int s = 0;
    for (int j = 0; j < f; j++) for (int i = 0; i < f; i++) s += im[((size_t)(y * f + j) * W + x * f + i) * 3 + c];
    o[c].d[y * w + x] = (float)s / (f * f); }
}
// なめらかな読み取り(3次)。線がぼけにくい
static inline void cub(const uint8_t *im, int W, int H, float x, float y, float *o) {
  x = clampf(x, 0, W - 1); y = clampf(y, 0, H - 1); int xi = (int)x, yi = (int)y; float fx = x - xi, fy = y - yi, wx[4], wy[4];
#define CW(w, t) w[0] = t * (-.5f + t * (1 - .5f * t)); w[1] = 1 + t * t * (-2.5f + 1.5f * t); w[2] = t * (.5f + t * (2 - 1.5f * t)); w[3] = t * t * (-.5f + .5f * t);
  CW(wx, fx) CW(wy, fy)
  float r = 0, g = 0, b = 0;
  for (int j = 0; j < 4; j++) { int yy = yi + j - 1; yy = yy < 0 ? 0 : yy >= H ? H - 1 : yy; float rr = 0, gg = 0, bb = 0; const uint8_t *row = im + (size_t)yy * W * 3;
    for (int i = 0; i < 4; i++) { int xx = xi + i - 1; xx = xx < 0 ? 0 : xx >= W ? W - 1 : xx; const uint8_t *p = row + xx * 3; rr += wx[i] * p[0]; gg += wx[i] * p[1]; bb += wx[i] * p[2]; }
    r += wy[j] * rr; g += wy[j] * gg; b += wy[j] * bb; }
  o[0] = r; o[1] = g; o[2] = b;
}
#ifndef SR
#define SR 20
#define SL .5f
#endif
typedef struct { Pl u01, v01, u10, v10; int f; } FlowPair;
static FlowPair pair_flow(const uint8_t *a, const uint8_t *b, int W, int H, int f, float alpha) {
  Pl A[3], B[3]; FlowPair p; p.f = f; shrink(a, W, H, f, A); shrink(b, W, H, f, B);
  Pl u, v; int R = SR; sgm(A, B, R, SL, &u, &v); flow(A, B, &p.u01, &p.v01, alpha, 24, &u, &v);
  sgm(B, A, R, SL, &u, &v); flow(B, A, &p.u10, &p.v10, alpha, 24, &u, &v);
  for (int c = 0; c < 3; c++) { pl_free(&A[c]); pl_free(&B[c]); } return p;
}
static void pair_free(FlowPair *p) { pl_free(&p->u01); pl_free(&p->v01); pl_free(&p->u10); pl_free(&p->v10); }
// 時刻 t(0〜1)の間のコマを描く
static void between(const uint8_t *a, const uint8_t *b, const FlowPair *p, int W, int H, float t, uint8_t *out) {
  float s = 1.f / p->f;
  for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) {
    float gx = (x + .5f) * s - .5f, gy = (y + .5f) * s - .5f;
    // t の位置での動きを、両方向の動きを1回たどり直して求める
    float u = bil(&p->u01, gx, gy), v = bil(&p->v01, gx, gy), u2 = bil(&p->u01, gx - t * u, gy - t * v), v2 = bil(&p->v01, gx - t * u, gy - t * v);
    float r = bil(&p->u10, gx, gy), q = bil(&p->v10, gx, gy), r2 = bil(&p->u10, gx - (1 - t) * r, gy - (1 - t) * q), q2 = bil(&p->v10, gx - (1 - t) * r, gy - (1 - t) * q);
    // 行きと帰りが食い違うほど、その点は当てにならない
    float ax = gx - t * u2, ay = gy - t * v2, bx = gx - (1 - t) * r2, by = gy - (1 - t) * q2;
    float ea = hypotf(u2 + bil(&p->u10, ax + u2, ay + v2), v2 + bil(&p->v10, ax + u2, ay + v2));
    float eb = hypotf(r2 + bil(&p->u01, bx + r2, by + q2), q2 + bil(&p->v01, bx + r2, by + q2));
    float ca[3], cb[3]; cub(a, W, H, x - t * u2 * p->f, y - t * v2 * p->f, ca); cub(b, W, H, x - (1 - t) * r2 * p->f, y - (1 - t) * q2 * p->f, cb);
    float df = fabsf(ca[0] - cb[0]) + fabsf(ca[1] - cb[1]) + fabsf(ca[2] - cb[2]);
    // 2枚が合わない所では薄く重ねず、近いほうの絵を強く使う(線の二重写りを防ぐ)
    float hard = clampf(df / 90.f, 0, 1), tt = t; { float k = 1 + 7 * hard, m = powf(t, k), n = powf(1 - t, k); tt = m / (m + n); }
    float wa = (1 - tt) / (.15f + ea * ea), wb = tt / (.15f + eb * eb), z = 1.f / (wa + wb + 1e-9f); uint8_t *o = out + ((size_t)y * W + x) * 3;
    for (int c = 0; c < 3; c++) o[c] = (uint8_t)clampf((ca[c] * wa + cb[c] * wb) * z + .5f, 0, 255);
  }
}
