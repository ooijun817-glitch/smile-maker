/* 弦の振動を1サンプルずつ計算する(箏・三味線・琵琶)。
   gcc -O3 -shared -fPIC -o work/bin/string.so tools/sound/string.c -lm
   弦を「行って帰ってくる波」として扱い、張りの強さ・はじく位置・駒でのビリつき(さわり)を入れる。 */
#include <math.h>
#include <stdlib.h>
#include <string.h>
static unsigned sd;
static double rn(void) { sd = sd * 1664525u + 1013904223u; return (sd >> 8) / 8388608.0 - 1; }

/* f[n]: 1サンプルごとの高さ。pos: はじく位置(0〜.5)。hard: 爪・撥の硬さ(0〜1)。t60: 低い音の余韻(秒)
   damp: 高い音の消えやすさ(0〜1)。buzz: さわりの強さ。stiff: 弦のこわさ */
void pluck(double *out, int n, double sr, const double *f, double pos, double hard, double t60, double damp, double buzz, double stiff, int seed) {
  sd = seed * 7919u + 17; int M = (int)(sr / 16) + 64; double *d = calloc(M, sizeof(double)); int w = 0;
  double L0 = sr / f[0]; int Li = (int)L0; double *ex = calloc(Li + 1, sizeof(double)), lp = 0, a = .12 + .86 * hard;
  /* はじいた瞬間の弦の形(三角)と、爪がこする細かい音 */
  for (int i = 0; i < Li; i++) { double x = (double)i / Li, tri = x < pos ? x / pos : (1 - x) / (1 - pos); lp += a * ((tri - .5) * 1.1 + .55 * hard * rn() * exp(-x * 5) - lp); ex[i] = lp; }
  double m = 0; for (int i = 0; i < Li; i++) m += ex[i]; m /= Li; for (int i = 0; i < Li; i++) d[i] = ex[i] - m; w = Li;
  double z1 = 0, ap1x = 0, ap1y = 0, ap2x = 0, ap2y = 0, dcx = 0, dcy = 0, y = 0, ld = 0;
  for (int i = 0; i < n; i++) {
    double L = sr / f[i], g = pow(10, -3.0 / (f[i] * t60)), b = damp * (.42 + .25 * exp(-i / (sr * .09)));
    double del = L - 2 * (1 + stiff) / (1 - stiff) - b / (1 - b) - buzz * 6.0 * (y > 0 ? y / (1 + y) : 0);   /* 振れが大きいほど駒に触れて、弦が短くなる */
    if (del < 4) del = 4; ld = del; double rp = w - ld; while (rp < 0) rp += M; int r0 = (int)rp; double fr = rp - r0; 
    double ym = d[(r0 + M - 1) % M], y0 = d[r0 % M], y1 = d[(r0 + 1) % M], y2 = d[(r0 + 2) % M];
    double c1 = .5 * (y1 - ym), c2 = ym - 2.5 * y0 + 2 * y1 - .5 * y2, c3 = .5 * (y2 - ym) + 1.5 * (y0 - y1); y = ((c3 * fr + c2) * fr + c1) * fr + y0;
    z1 = (1 - b) * y + b * z1; double v = z1 * g;
    double c = -stiff; double o = c * v + ap1x - c * ap1y; ap1x = v; ap1y = o; v = o; o = c * v + ap2x - c * ap2y; ap2x = v; ap2y = o; v = o;
    double h = v - dcx + .9995 * dcy; dcx = v; dcy = h; d[w] = h; out[i] = y; if (++w >= M) w = 0; }
  free(d); free(ex); }

/* 胴や皮の響き:いくつもの共鳴を並べて通す */
void body(const double *in, double *out, int n, double sr, const double *f, const double *q, const double *g, int k) {
  for (int j = 0; j < k; j++) { double r = exp(-M_PI * f[j] / q[j] / sr), th = 2 * M_PI * f[j] / sr, a1 = 2 * r * cos(th), a2 = -r * r, b0 = (1 - r * r) * .5, x1 = 0, x2 = 0, y1 = 0, y2 = 0;
    for (int i = 0; i < n; i++) { double x = in[i], y = b0 * (x - x2) + a1 * y1 + a2 * y2; x2 = x1; x1 = x; y2 = y1; y1 = y; out[i] += g[j] * y; } } }

/* 尺八:息を管に吹き込み、帰ってくる波とぶつけて鳴らす */
void flute(double *out, int n, double sr, const double *f, const double *p, const double *air, int seed) {
  sd = seed * 104729u + 5; int M = (int)(sr / 60) + 64; double *b = calloc(M, 8), *j = calloc(M, 8); int w = 0; double z = 0, dx = 0, dy = 0, nz = 0;
  for (int i = 0; i < n; i++) { double L = sr / f[i] - 1.5, l2 = L * .38; double rp = w - L; while (rp < 0) rp += M; int r0 = rp; double fr = rp - r0, bo = b[r0 % M] * (1 - fr) + b[(r0 + 1) % M] * fr;
    z = .58 * bo + .42 * z; double refl = -z * .96, h = refl - dx + .995 * dy; dx = refl; dy = h; nz += .35 * (rn() - nz); double br = p[i] * (1 + air[i] * nz); j[w] = br - .52 * h;
    rp = w - l2; while (rp < 0) rp += M; r0 = rp; fr = rp - r0; double x = j[r0 % M] * (1 - fr) + j[(r0 + 1) % M] * fr; x = x * (x * x - 1); if (x > 1) x = 1; if (x < -1) x = -1; b[w] = x + .50 * h; out[i] = b[w]; if (++w >= M) w = 0; }
  free(b); free(j); }

/* 1サンプルごとに中心の高さが動く、帯域の音(風・息・雨の色づけ) */
void sweep(const double *in, double *out, int n, double sr, const double *f, const double *q) { double lo = 0, bd = 0;
  for (int i = 0; i < n; i++) { double g = tan(M_PI * f[i] / sr), k = 1 / q[i], a = 1 / (1 + g * (g + k)), hp = (in[i] - (g + k) * bd - lo) * a, b2 = g * hp + bd, l2 = g * b2 + lo; bd = g * hp + b2; lo = g * b2 + l2; out[i] = b2 * k; } }
