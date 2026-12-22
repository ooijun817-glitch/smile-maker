// 1コマずつの演出表(director.py が作る)を読み、原画と AI の動画を1つのカメラで映して書き出す。
// 使い方: film 演出表 最初の行 終わりの行 原画のフォルダ < AI動画の生データ > 出力の生データ
// AI動画は、演出表が使う最初の番号から順に、1コマずつ標準入力から流し込む。
#include <stdio.h>
#include "flow.h"
#define W 2628
#define H 1770
#define MW 960
#define MH 648
typedef unsigned char u8;
#define PI 3.14159265f
typedef struct { int ok, w, h; u8 *big, *small, *m; } Plate;
static Plate P[13];
static const char *dir;
static u8 *slurp(const char *fn, size_t n) { FILE *f = fopen(fn, "rb"); if (!f) { fprintf(stderr, "開けません: %s\n", fn); exit(3); } u8 *b = malloc(n); if (fread(b, 1, n, f) != n) { fprintf(stderr, "短い: %s\n", fn); exit(3); } fclose(f); return b; }
static void need(int k) { if (P[k].ok) return; char s[600];
  for (int i = 1; i < 13; i++) if (P[i].ok && i != k && abs(i - k) > 1 && abs(i - k) < 11) { free(P[i].big); free(P[i].small); free(P[i].m); P[i].ok = 0; }
  sprintf(s, "%s/%02d.size", dir, k); FILE *f = fopen(s, "r"); if (!f || fscanf(f, "%d %d", &P[k].w, &P[k].h) != 2) exit(4); fclose(f);
  sprintf(s, "%s/%02d.rgb", dir, k); P[k].big = slurp(s, (size_t)P[k].w * P[k].h * 3);
  sprintf(s, "%s/%02d_s.rgb", dir, k); P[k].small = slurp(s, (size_t)W * H * 3);
  sprintf(s, "%s/%02d_m.rgb", dir, k); P[k].m = slurp(s, (size_t)MW * MH * 3); P[k].ok = 1; }
static inline void msk(const u8 *m, float u, float v, float *o) {
  float x = clampf(u * MW - .5f, 0, MW - 1.01f), y = clampf(v * MH - .5f, 0, MH - 1.01f); int xi = x, yi = y; float fx = x - xi, fy = y - yi; const u8 *q = m + (yi * MW + xi) * 3;
  for (int c = 0; c < 3; c++) o[c] = ((q[c] * (1 - fx) + q[3 + c] * fx) * (1 - fy) + (q[MW * 3 + c] * (1 - fx) + q[MW * 3 + 3 + c] * fx) * fy) * (1 / 255.f); }
static inline unsigned hs(int a, int b, int c) { unsigned h = a * 374761393u + b * 668265263u + c * 2147483647u; h = (h ^ (h >> 13)) * 1274126177u; return h ^ (h >> 16); }
static inline float h1(int a, int b, int c) { return (hs(a, b, c) & 0xffffff) / 16777216.f; }
static inline float ss(float a, float b, float x) { x = clampf((x - a) / (b - a), 0, 1); return x * x * (3 - 2 * x); }
static float vn(float x, float y, int s) { int xi = floorf(x), yi = floorf(y); float fx = x - xi, fy = y - yi; fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy);
  return (h1(xi, yi, s) * (1 - fx) + h1(xi + 1, yi, s) * fx) * (1 - fy) + (h1(xi, yi + 1, s) * (1 - fx) + h1(xi + 1, yi + 1, s) * fx) * fy; }
// 場面ごとの動き。t=その場面の時刻(秒)、e=強さ(0〜1)。戻り値は絵の幅に対する割合
static inline void disp(int k, float u, float v, const float *m, float t, float e, float *du, float *dv) {
  float a = 0, b = 0;
  switch (k) {
    case 1: { float w = 2 * PI * t / 3.4f, r = m[0], q = m[1];
      a = r * (.0050f * sinf(w - u * 5 - v * 6)) - q * .0085f * (sinf(w * .5f + .4f) * .5f + .5f) ; b = r * (.0062f * sinf(w - u * 7 + 1.2f)) + q * .0100f * (sinf(w * .5f + .4f) * .5f + .5f);
      a += r * .0012f * sinf(w * 2.3f + u * 40 + v * 23); b += r * .0012f * cosf(w * 2.1f + u * 31 - v * 37); break; }
    case 2: { float row = v * 18; a = m[0] * (.011f * (.55f + .45f * vn(row, 3, 5)) * t + .0016f * sinf(t * 1.7f + row * 1.9f)); b = m[0] * .0007f * sinf(t * 1.3f + u * 22); break; }
    case 3: a = .0012f * sinf(t * 2 + v * 9); b = .0016f * sinf(t * 2.2f + u * 11); break;
    case 5: { float r = m[2]; a = r * .0010f * sinf(t * 1.6f + v * 10); break; }
    case 6: { float g = sinf(t * 2.6f - u * 5) * .6f + sinf(t * 4.7f - u * 9 + v * 4) * .4f, up = ss(.62f, .0f, v);
      a = m[0] * up * (.0075f * g + .0045f) + m[0] * up * .0016f * sinf(t * 11 + u * 70 + v * 50); b = m[0] * up * .0022f * sinf(t * 9 + u * 60 - v * 40);
      float gr = sinf(u * 26 - t * 7.5f + v * 9 + 2 * vn(u * 6, v * 8, 2)); a += m[1] * .0024f * (gr + .4f); break; }
    case 7: { float sw = sinf(t * 1.9f - u * 4) * .7f + sinf(t * 3.1f - u * 9) * .3f; a = m[0] * (.0052f * sw + .0010f * sinf(t * 5 + v * 60 + u * 30)); b = m[0] * .0012f * sinf(t * 2.7f + u * 25);
      a += m[1] * (.0019f * sinf(v * 150 - t * 3.4f + 3 * vn(u * 9, v * 30, 1))); b += m[1] * .0022f * sinf(t * 1.8f + u * 3); break; }
    case 9: a = m[0] * .0035f * t * .6f * (1 - m[1]) + m[1] * .0022f * sinf(t * 2.3f + u * 14); b = m[1] * .0012f * sinf(t * 2.9f + u * 20); break;
    case 11: { float g = .5f + .5f * sinf(t * 2.4f - u * 5 + v * 2); a = -m[0] * (.0052f * g + .0012f * sinf(t * 8 + u * 40 + v * 30)) - m[1] * (.0036f * g + .0012f * sinf(t * 10 + u * 60)); b = (m[0] + m[1]) * .0016f * sinf(t * 7 + u * 35); break; }
    case 12: a = m[0] * (.0060f * t + .0012f * sinf(t * 2 + u * 40 + v * 30)); b = m[0] * .0014f * cosf(t * 2.2f + u * 36); break;
  }
  *du = a * e; *dv = b * e * ((float)W / H);
}
static u8 *aiA, *aiB; static long aiAt = -1;
static void readai(long want) { while (aiAt < want) { u8 *t = aiA; aiA = aiB; aiB = t; if (fread(aiB, 1, (size_t)W * H * 3, stdin) != (size_t)W * H * 3) { fprintf(stderr, "AIのコマが足りません %ld\n", want); exit(5); } aiAt++; } }
static u8 *out;
static inline void put(int x, int y, float r, float g, float b, float a) { if (a <= 0 || x < 0 || y < 0 || x >= W || y >= H) return; u8 *o = out + ((size_t)y * W + x) * 3; o[0] += (r - o[0]) * a; o[1] += (g - o[1]) * a; o[2] += (b - o[2]) * a; }
// 角の丸い四角形の紙(凧や懐紙のように、ひるがえりながら飛ぶ)。墨の線で縁どる
static void paper(float cx, float cy, float s, float rot, float tilt, float a, int leaf) {
  float cr = cosf(rot), sr = sinf(rot), hw = s, hh = s * (.18f + .62f * fabsf(cosf(tilt))); int R = s * 1.5f + 3;
  for (int y = cy - R; y <= cy + R; y++) for (int x = cx - R; x <= cx + R; x++) { float px = x - cx, py = y - cy, qx = px * cr + py * sr, qy = -px * sr + py * cr; qx -= qy * .45f; qy += .12f * s * sinf(qx / s * 2 + tilt);
    float d = fmaxf(fabsf(qx) - hw, fabsf(qy) - hh); if (leaf) d = (hypotf(qx / hw, qy / (hh * .7f)) - 1) * hh * .7f; if (d > 1.5f) continue;
    float in = clampf(.5f - d, 0, 1), ink = leaf ? 1 : clampf(2.6f - fabsf(d + 1.6f), 0, 1);
    if (leaf) put(x, y, 58, 62, 84, a * in); else { put(x, y, 236, 221, 190, a * in * .97f); put(x, y, 60, 58, 72, a * in * ink * .85f); } } }
static void dot(float cx, float cy, float r, float R0, float G0, float B0, float a) { int R = r + 2; for (int y = cy - R; y <= cy + R; y++) for (int x = cx - R; x <= cx + R; x++) put(x, y, R0, G0, B0, a * clampf(r + .5f - hypotf(x - cx, y - cy), 0, 1)); }
int main(int c, char **v) {
  int from = atoi(v[2]), to = atoi(v[3]); dir = v[4]; FILE *f = fopen(v[1], "r"); char ln[600]; int row = 0; size_t sz = (size_t)W * H * 3;
  aiA = malloc(sz); aiB = malloc(sz); out = malloc(sz); double base = -1;
  while (fgets(ln, sizeof ln, f)) { if (row++ < from) continue; if (row - 1 > to) break;
    int k; float ai, ws, cx, cy, z, rl, t, e, rain, snow, wind, spray, fl, gt, lite, sx0, sy0, sz0;
    if (sscanf(ln, "%d %f %f %f %f %f %f %f %f %f %f %f %f %f %f %f %f %f %f", &k, &ai, &ws, &cx, &cy, &z, &rl, &t, &e, &rain, &snow, &wind, &spray, &fl, &gt, &lite, &sx0, &sy0, &sz0) != 19) { fprintf(stderr, "行が読めません %d\n", row); return 6; }
    need(k); Plate *p = &P[k]; float fr = 0; const u8 *A = 0, *B = 0;
    if (ws < 1) { long i0 = (long)floorf(ai); fr = ai - i0; if (base < 0) { base = i0; aiAt = -1; } long rel = i0 - (long)base; readai(rel + 1); if (aiAt == rel + 1) { A = aiA; B = aiB; } else { A = B = aiB; fr = 0; } }
    float cr = cosf(rl), sr = sinf(rl), asp = (float)H / W, lod; lod = clampf(((k == 10 ? sz0 : z) - 1.02f) / ((float)p->w / W - 1.02f), 0, 1);
    float pulse = .5f + .5f * sinf(t * 2.1f), sweep = t * .42f - .15f;
    for (int y = 0; y < H; y++) { float py = ((y + .5f) / H - .5f) * asp; u8 *o = out + (size_t)y * W * 3;
      for (int x = 0; x < W; x++, o += 3) { float px = (x + .5f) / W - .5f, m[3], du, dv;
        float qx = (px * cr - py * sr) / z, qy = (px * sr + py * cr) / z / asp;
        float gu = cx + qx, gv = cy + qy, wl = ws;
        if (k == 10) { qx = (px * cr - py * sr) / sz0; qy = (px * sr + py * cr) / sz0 / asp; }
        float ox = k == 10 ? sx0 : cx, oy = k == 10 ? sy0 : cy, u = ox + qx, vv = oy + qy; msk(p->m, u, vv, m);
        float dz = 1 + .055f * e * (m[2] - .5f) * (z - 1.f) / (.12f + fabsf(z - 1.f)); u = ox + qx / dz; vv = oy + qy / dz; msk(p->m, u, vv, m);
        disp(k, u, vv, m, t, e, &du, &dv); u -= du; vv -= dv; if (k != 10) { gu = u; gv = vv; }
        // 大はしの夕立:雨の筋のかたちに、上から下へ絵が入れ替わる
        if (k == 10 && ws > 0 && ws < 1) { float X = x + y * .13f, n = .5f * h1(floorf(X / 9), 1, 91) + .3f * h1(floorf(X / 31), 2, 91) + .2f * vn(X / 140, 1, 3), q = ws * 2.1f - n * .75f - .35f * y / H; wl = ss(0, .28f, q); }
        float s[3] = {0, 0, 0}, g[3] = {0, 0, 0}, q[3];
        if (wl > 0) { if (lod < 1) cub(p->small, W, H, u * W - .5f, vv * H - .5f, s); if (lod > 0) { cub(p->big, p->w, p->h, u * p->w - .5f, vv * p->h - .5f, q); for (int i = 0; i < 3; i++) s[i] += (q[i] - s[i]) * lod; } }
        if (wl < 1) { cub(A, W, H, gu * W - .5f, gv * H - .5f, g); if (fr > .02f) { cub(B, W, H, gu * W - .5f, gv * H - .5f, q); for (int i = 0; i < 3; i++) g[i] += (q[i] - g[i]) * fr; } for (int i = 0; i < 3; i++) s[i] = g[i] + (s[i] - g[i]) * wl; }
        // 光の演出(刷り色はそのままに、明るさだけを少し動かす)
        if (lite > 0) { float w1;
          switch (k) {
            case 2: { float d = (u - vv * .35f) - sweep * 1.3f; w1 = expf(-d * d * 28) * (m[1] * .24f + .03f) * lite; s[0] *= 1 + w1 * 1.15f; s[1] *= 1 + w1 * .8f; s[2] *= 1 + w1 * .55f; break; }
            case 3: { float d = (u + vv * .4f) - sweep * 1.7f, n = .5f * vn(u * 420 + vv * 90, vv * 330, 7) + .5f * vn(u * 97, vv * 71 + u * 30, 8), sat = clampf((fmaxf(s[0], fmaxf(s[1], s[2])) - fminf(s[0], fminf(s[1], s[2]))) / 110.f, 0, 1); w1 = expf(-d * d * 40) * lite * (.10f + .45f * n * n) * (.15f + .85f * sat); s[0] += 235 * w1 * .6f * (s[0] / 255 + .12f); s[1] += 205 * w1 * .6f * (s[1] / 255 + .1f); s[2] += 130 * w1 * .5f * (s[2] / 255 + .05f); break; }
            case 4: { float l = (s[0] + s[1] + s[2]) / 3, sat = fmaxf(fabsf(s[0] - s[1]), fabsf(s[1] - s[2])), gr = ss(22, 8, sat) * ss(62, 84, l) * ss(160, 135, l);  // 雲母(きら)の地だけを光らせる
              if (gr > 0) { float gx = u * 1500, gy = vv * 1012; int ix = floorf(gx), iy = floorf(gy); float r = h1(ix, iy, 9), fxx = gx - ix - .5f, fyy = gy - iy - .5f, dt = ss(.5f, .12f, sqrtf(fxx * fxx + fyy * fyy)), d = (u + vv * .5f) - (t * .22f + .30f); float tw = .5f + .5f * sinf(t * 5 + r * 40); w1 = gr * lite * ((r > .90f ? tw * dt * .50f : 0) * (.18f + 1.3f * expf(-d * d * 26)) + expf(-d * d * 26) * .13f); for (int i = 0; i < 3; i++) s[i] += (238 - s[i]) * w1; } break; }
            case 7: { float dx = u - .583f, dy = (vv - .362f) * asp, r2 = dx * dx + dy * dy; w1 = lite * (.16f + .06f * pulse) * expf(-r2 * 55); s[0] += (255 - s[0]) * w1; s[1] += (240 - s[1]) * w1 * .9f; s[2] += (205 - s[2]) * w1 * .7f; break; }
            case 9: { float d = vv - .36f; w1 = lite * ss(0, 2.4f, t + 1.2f) * expf(-d * d * 26) * .13f; s[0] += (255 - s[0]) * w1 * 1.3f; s[1] += (214 - s[1]) * w1 * .7f; s[2] += (160 - s[2]) * w1 * .3f; break; }
            case 12: { w1 = m[1] * fl; s[0] += (255 - s[0]) * w1; s[1] += (236 - s[1]) * w1; s[2] += (205 - s[2]) * w1; w1 = fl * .10f * ss(.3f, .8f, vv); for (int i = 0; i < 3; i++) s[i] += (225 - s[i]) * w1; break; } } }
        if (rain > 0) for (int l = 0; l < 3; l++) { float sl = k >= 11 || (k == 10 && gt < 0) ? .5f : .13f, X = x + y * sl, sp = 2600 + l * 700, wdt = 15 + l * 9; int ci = floorf(X / wdt); float r = h1(ci, l, 21), len = 420 + 380 * r, Y = y - gt * sp * (.85f + .3f * r) + r * 9000; int cj = floorf(Y / (len * 1.7f)); float r2 = h1(ci, cj, 31 + l); if (r2 > .30f + .38f * rain) continue;
          float fx = X - (ci + .25f + .5f * h1(ci, cj, 41)) * wdt, fy = Y / (len * 1.7f) - cj, wd = .75f + .45f * l; float aa = clampf(wd - fabsf(fx) + .5f, 0, 1) * ss(0, .08f, fy) * ss(.60f, .45f, fy) * rain * (.30f + .12f * l);
          float dk = k == 10 ? 1 : 0; for (int i = 0; i < 3; i++) s[i] += ((dk ? 40 + 6 * i : 214 - 8 * i) - s[i]) * aa; }
        if (snow > 0) for (int l = 0; l < 5; l++) { float cs = 58 + l * 46, sp = 60 + 62 * l, X = x + (cx - .5f) * W * (.3f + .25f * l) + 26 * sinf(gt * (.7f + .13f * l) + y * .004f + l) + gt * 22, Y = y + (cy - .5f) * W * (.3f + .25f * l) - gt * sp; int ci = floorf(X / cs), cj = floorf(Y / cs); float r = h1(ci, cj, 51 + l); if (r > .34f + .2f * snow) continue;
          float rad = (1.6f + 1.75f * l) * (.7f + .6f * h1(ci, cj, 61 + l)), mx = rad + 2, fx = X - ci * cs - mx - h1(ci, cj, 71 + l) * (cs - 2 * mx), fy = Y - cj * cs - mx - h1(ci, cj, 81 + l) * (cs - 2 * mx);
          float soft = .8f + (l > 2 ? (l - 2) * 1.6f : 0), aa = clampf((rad - sqrtf(fx * fx + fy * fy)) / soft + .5f, 0, 1) * snow * (l == 4 ? .72f : .94f); s[0] += (250 - s[0]) * aa; s[1] += (246 - s[1]) * aa; s[2] += (234 - s[2]) * aa; }
        for (int i = 0; i < 3; i++) o[i] = clampf(s[i] + .5f, 0, 255); } }
#define SX(uu, vv) (((((uu) - cx) * cr + ((vv) - cy) * asp * sr) * z + .5f) * W)
#define SY(uu, vv) (((-((uu) - cx) * sr + ((vv) - cy) * asp * cr) * z / asp + .5f) * H)
    if (wind > 0) for (int i = 0; i < 46; i++) { int leaf = i >= 16; float r = h1(i, 1, 1), r2 = h1(i, 2, 1), r3 = h1(i, 3, 1), sp = .20f + .16f * r3; float q = r + gt * sp / 1.5f; float cyc = floorf(q); q -= cyc; float uu = .22f + q * 1.05f, vv = .62f - .50f * r2 - .34f * q * (.5f + r3) + .035f * sinf(gt * 3.1f + i * 1.7f); float a = wind * ss(0, .1f, q) * ss(1, .9f, q);
      paper(SX(uu, vv), SY(uu, vv), (leaf ? 5.5f + 4 * r2 : 24 + 20 * r2) * z, gt * (1.5f + 2 * r) + i, gt * (3 + 3 * r2) + i * 2, a, leaf); }
    if (spray > 0) for (int i = 0; i < 260; i++) { float r = h1(i, 5, 2), r2 = h1(i, 6, 2), r3 = h1(i, 7, 2), life = 1.5f + r3 * 1.3f, q = gt / life + r; int cyc = floorf(q); q -= cyc; float a0 = h1(i, cyc, 8), a1 = h1(i, cyc, 9), T = q * life;
      float ph = a0, su = .30f + .30f * ph, sv = .13f + .30f * ph * ph + .05f * a1; float vx = .055f + .07f * a1, vy = -.10f - .10f * r2; float uu = su + vx * T, vv = sv + (vy * T + .115f * T * T) * 1.2f; float a = spray * ss(0, .12f, q) * ss(1, .72f, q), rad = (1.8f + 5.2f * r2 * r2 * r2) * z * 1.25f;
      float X = SX(uu, vv), Y = SY(uu, vv); if (rad > 3.2f) dot(X, Y, rad + 1.1f, 62, 82, 112, a * .55f); dot(X, Y, rad, 252, 248, 236, a); }
    if (fwrite(out, 1, sz, stdout) != sz) return 7;
  }
  return 0; }
