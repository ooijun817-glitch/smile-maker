// 浮世絵の舞台。演出表(director.py が作る score.f32)を読み、1コマずつ描いて標準出力に出す。
// 使い方: stage 演出表 最初の行 終わりの行 原画のフォルダ < AI動画の生データ(2628x1770) > 出力の生データ
// 組み立て: gcc -O3 -march=native -ffast-math -w -ftrivial-auto-var-init=zero [-DDIV=3] -o work/bin/stage tools/render/stage.c -lm
// DIV は下見用の縮小(3 なら縦横3分の1)。
#include <stdio.h>
#include "flow.h"
#ifndef DIV
#define DIV 1
#endif
#define SW 2628
#define SH 1770
#define W (SW / DIV)
#define H (SH / DIV)
#define MW 960
#define MH 648
#define PX ((float)W / SW)
#define BEAT 28.f
#define PI 3.14159265f
#define ASP ((float)SH / SW)
#define NC 7
typedef unsigned char u8;

// ───────── 演出表 ─────────
enum { K, AI, WS, CX, CY, Z, RL, T, E, LT, KF, KN, FDX, FDY, FRT, FSC, P0, P1, P2, P3, SX0, SY0, SZ0, SC_N };  // 場面1つぶん
enum { G_FX = SC_N * 2, G_N, G_GT, G_RAIN, G_RSL, G_SNOW, G_WIND, G_SPRAY, G_GOLD, G_FLASH, G_BLUR, G_LID, G_SHEET, G_SWX, COLS };
static float *R; static int NR;
#define ROW(n) (R + (size_t)(((n) % NR + NR) % NR) * COLS)

// ───────── 原画 ─────────
typedef struct { int ok, w, h; u8 *big, *small, *m, *f, *b, *n, *q, *o; } Plate;
static Plate P[13]; static const char *dir;
static u8 *slurp(const char *fn, size_t n, int must) { FILE *f = fopen(fn, "rb"); if (!f) { if (must) { fprintf(stderr, "開けません: %s\n", fn); exit(3); } return 0; } u8 *b = malloc(n); if (fread(b, 1, n, f) != n) { fprintf(stderr, "短い: %s\n", fn); exit(3); } fclose(f); return b; }
static u8 *part(int k, const char *suf, size_t n, int must) { char s[600]; sprintf(s, "%s/%02d%s", dir, k, suf); return slurp(s, n, must); }
static void need(int k, int keep) { if (P[k].ok) return; char s[600]; size_t px = (size_t)SW * SH;
  for (int i = 1; i < 13; i++) if (P[i].ok && i != keep) { Plate *p = &P[i]; free(p->big); free(p->small); free(p->m); free(p->f); free(p->b); free(p->n); free(p->q); free(p->o); memset(p, 0, sizeof *p); }
  Plate *p = &P[k]; sprintf(s, "%s/%02d.size", dir, k); FILE *f = fopen(s, "r"); if (!f || fscanf(f, "%d %d", &p->w, &p->h) != 2) exit(4); fclose(f);
  p->big = part(k, ".rgb", (size_t)p->w * p->h * 3, 1); p->small = part(k, "_s.rgb", px * 3, 1); p->m = part(k, "_m.rgb", (size_t)MW * MH * 3, 1);
  p->f = part(k, "_f.gray", px, 0); p->b = part(k, "_b.rgb", px * 3, 0); p->n = part(k, "_n.gray", px, 0); p->q = part(k, "_q.rgb", px * 3, 0); p->o = part(k, "_o.gray", px, 0); p->ok = 1; }

// ───────── 小さな道具 ─────────
static inline unsigned hs(int a, int b, int c) { unsigned h = a * 374761393u + b * 668265263u + c * 2147483647u; h = (h ^ (h >> 13)) * 1274126177u; return h ^ (h >> 16); }
static inline float h1(int a, int b, int c) { return (hs(a, b, c) & 0xffffff) / 16777216.f; }
static inline float ss(float a, float b, float x) { x = clampf((x - a) / (b - a), 0, 1); return x * x * (3 - 2 * x); }
static inline float mix(float a, float b, float t) { return a + (b - a) * t; }
static inline float outx(float x) { x = clampf(x, 0, 1); return 1 - powf(1 - x, 4); }     // すばやく出て、ぴたりと止まる
static inline float inx(float x) { x = clampf(x, 0, 1); return x * x * x; }               // ためて、落ちる
static inline float spring(float t, float f, float d) { return t < 0 ? 0 : expf(-d * t) * sinf(2 * PI * f * t); }
static float vn(float x, float y, int s) { int xi = floorf(x), yi = floorf(y); float fx = x - xi, fy = y - yi; fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy);
  return (h1(xi, yi, s) * (1 - fx) + h1(xi + 1, yi, s) * fx) * (1 - fy) + (h1(xi, yi + 1, s) * (1 - fx) + h1(xi + 1, yi + 1, s) * fx) * fy; }
static inline float mir(float u) { u = fabsf(u); u = fmodf(u, 2); return u > 1 ? 2 - u : u; }
static inline float g1(const u8 *m, float u, float v) { float x = clampf(u * SW - .5f, 0, SW - 1.01f), y = clampf(v * SH - .5f, 0, SH - 1.01f); int xi = x, yi = y; float fx = x - xi, fy = y - yi; const u8 *q = m + (size_t)yi * SW + xi;
  return ((q[0] * (1 - fx) + q[1] * fx) * (1 - fy) + (q[SW] * (1 - fx) + q[SW + 1] * fx) * fy) * (1 / 255.f); }
static inline void b3(const u8 *im, float u, float v, float *o) { float x = clampf(u * SW - .5f, 0, SW - 1.01f), y = clampf(v * SH - .5f, 0, SH - 1.01f); int xi = x, yi = y; float fx = x - xi, fy = y - yi; const u8 *q = im + ((size_t)yi * SW + xi) * 3;
  for (int c = 0; c < 3; c++) o[c] = (q[c] * (1 - fx) + q[3 + c] * fx) * (1 - fy) + (q[SW * 3 + c] * (1 - fx) + q[SW * 3 + 3 + c] * fx) * fy; }
static inline void msk(const u8 *m, float u, float v, float *o) { float x = clampf(u * MW - .5f, 0, MW - 1.01f), y = clampf(v * MH - .5f, 0, MH - 1.01f); int xi = x, yi = y; float fx = x - xi, fy = y - yi; const u8 *q = m + (yi * MW + xi) * 3;
  for (int c = 0; c < 3; c++) o[c] = ((q[c] * (1 - fx) + q[3 + c] * fx) * (1 - fy) + (q[MW * 3 + c] * (1 - fx) + q[MW * 3 + 3 + c] * fx) * fy) * (1 / 255.f); }
static inline float hump(float x, float c, float w) { x = (x - c) / w; return expf(-x * x); }

// ───────── AI 動画 ─────────
static u8 *aiA, *aiB; static long aiAt = -1, aiBase = 0;
static void readai(long want) { while (aiAt < want) { u8 *t = aiA; aiA = aiB; aiB = t; if (fread(aiB, 1, (size_t)SW * SH * 3, stdin) != (size_t)SW * SH * 3) { fprintf(stderr, "AIのコマが足りません %ld\n", want + aiBase); exit(5); } aiAt++; } }

// ───────── 絵の中の動き(u,v のずれ)。lay 0=奥 1=手前 2=いちばん手前。bt=拍 ─────────
static inline void disp(int k, int lay, float u, float v, const float *m, float t, float bt, float e, const float *s, float *du, float *dv) {
  float a = 0, b = 0;
  switch (k) {
    case 1: if (lay) { float n = bt - 12, w = 2 * PI * n / 8, r = m[0], q = m[1];   // n=この場面の拍。0 で崩れ落ちる
        // 0拍の前は後ろへ反ってため、0〜2拍で波がしらが前へのしかかる。手前のうねりは、そのあとに沈む
        float up = clampf((.80f - v) / .7f, 0, 1);
        a += r * up * (.043f * sinf(w - .15f) + .004f * sinf(2 * w + u * 5)); b += r * up * (.020f * sinf(w - .40f) + .004f * sinf(2 * w - u * 6));
        a += q * (.012f * sinf(w - 1.1f) + .003f * sinf(3 * w)); b += q * (.014f * sinf(w - 1.4f) + .0035f * sinf(3 * w + u * 20));
        // 舟:波に半拍おくれて沈み、6拍までに浮き上がる
        float x = n - .5f, bo = x > 0 ? .021f * expf(-x * .20f) * sinf(2 * PI * x / 9.5f) * ss(0, .5f, x) : 0;
        b += bo * fminf(1, hump(u, .36f, .17f) * hump(v, .92f, .09f) + hump(u, .88f, .11f) * hump(v, .61f, .11f) + hump(u, .12f, .13f) * hump(v, .72f, .09f));
        a += .0011f * sinf(w * 6 + u * 60 + v * 31) * r; b += .0011f * cosf(w * 5 + u * 41 - v * 57) * r; } break;
    case 2: if (!lay) { float row = v * 16; a = s[P0] * (.55f + .75f * vn(row, 3, 5)) * ss(.72f, .45f, v) + s[P0] * .35f; b = .0010f * sinf(t * 1.3f + u * 22); } break;
    case 3: { float dx = u - .555f, dy = (v - .38f) * ASP, r = sqrtf(dx * dx + dy * dy); float w = sinf(2 * PI * bt / 4 - r * 14); w = w * .040f + s[P2] * (.5f + .5f * sinf(r * 22 - 1.2f)) * .060f; a = dx * w + .0018f * sinf(t * 3.1f + v * 30) * ss(.1f, .4f, r); b = dy / ASP * w + .0022f * sinf(t * 2.7f + u * 26) * ss(.1f, .4f, r); break; }
    case 4: if (lay) { // 見得:首を切り、手をひらく。P0=首の角度 P1=手のひらき P2=息
        float hd = ss(.66f, .44f, v + (u - .55f) * .3f) * ss(.36f, .46f, u), x = u - .515f, y = (v - .52f) * ASP; a = hd * (-y * s[P0]) + hd * s[P0] * .02f; b = hd * (x * s[P0]) / ASP;
        float hl = hump(u, .385f, .062f) * hump(v, .845f, .12f), hr = hump(u, .575f, .055f) * hump(v, .88f, .10f); a += hl * (u - .36f) * s[P1] + hr * (u - .555f) * s[P1]; b += hl * (v - .88f) * s[P1] + hr * (v - .90f) * s[P1];
        b += .003f * s[P2] * ss(.95f, .5f, v); } break;
    case 5: if (lay) { b = .0016f * sinf(2 * PI * bt / 8) * ss(1, .4f, v); a = .0014f * sinf(2 * PI * bt / 8 + 1) * ss(.8f, .3f, v); } break;
    case 6: if (lay) { float g = .62f + .38f * sinf(2 * PI * bt / 4 - u * 5) + .22f * sinf(2 * PI * bt / 1.5f - u * 11 + v * 5), up = ss(.72f, .02f, v) * ss(.20f, .27f, u) * ss(.68f, .56f, u) * (v < .5f ? 1 : ss(.66f, .5f, v));
        a = up * (.034f * g * s[P0]) + up * .0026f * sinf(t * 13 + u * 90 + v * 60); b = up * up * .012f * g * s[P0] + up * .0030f * sinf(t * 11 + u * 70 - v * 50);
        float gr = sinf(u * 24 - 2 * PI * bt / 2 + v * 9 + 2 * vn(u * 6, v * 8, 2)); a += m[1] * .0042f * (gr + .5f) * s[P0]; } break;
    case 7: if (lay == 1) { float up = ss(.56f, .05f, v), sw = sinf(2 * PI * bt / 8 - u * 4) * .7f + sinf(2 * PI * bt / 4 - u * 9) * .3f; a = up * (.013f * sw + .0016f * sinf(t * 5 + v * 60 + u * 30)); b = up * .0025f * sinf(t * 2.7f + u * 25);
        a += m[1] * (.0030f * sinf(v * 150 - t * 3.4f + 3 * vn(u * 9, v * 30, 1))); b += m[1] * .0030f * sinf(t * 1.8f + u * 3); }
      else if (lay == 2) { a = s[P0]; b = s[P1] + .0035f * sinf(2 * PI * bt / 4 + u * 3); } break;
    case 8: { static const float who[3][5] = {{.362f, .800f, .042f, .115f, 0}, {.728f, .775f, .026f, .080f, 1.57f}, {.778f, .705f, .026f, .085f, .6f}}; for (int i = 0; i < 3; i++) { const float *q = who[i]; float h = hump(u, q[0], q[2]) * hump(v, q[1], q[3]), w = PI * bt + q[4], up = ss(q[1] + q[3], q[1] - q[3], v); b -= h * .0085f * fabsf(sinf(w)) * (.35f + .65f * up); a += h * .0060f * sinf(w) * up; }
        float tr = ss(.10f, .02f, u) * ss(.0f, .3f, v) + ss(.90f, .97f, u) * ss(.30f, .42f, v) * ss(.68f, .55f, v); a += tr * .0030f * sinf(2 * PI * bt / 4 + v * 9); } break;
    case 9: if (lay == 1) { // 行列は拍に合わせて歩みを踏む
        float w = 2 * PI * bt, c = ss(.36f, .44f, v) * ss(.80f, .70f, v) * ss(.37f, .42f, u) * ss(.71f, .66f, u), f = ss(.56f, .64f, v) * ss(.135f, .18f, u) * ss(.60f, .55f, u);
        b = -c * .0060f * fabsf(sinf(w / 2 + (u > .56f ? 1.57f : 0))) - f * .0050f * fabsf(sinf(w / 2 + floorf(u * 12) * 0 + u * 9)); a = c * .0022f * sinf(w / 2) + f * .0032f * sinf(w / 2 + u * 9);
        float sp = ss(.40f, .30f, v) * (hump(u, .456f, .035f) + hump(u, .592f, .035f)); a += sp * (.40f - v) * .060f * sinf(w / 2 + 1.0f);
        for (int i = 0; i < 2; i++) { float S = s[i ? P1 : P0], d = fabsf(u - (i ? .592f : .4555f)); if (S == 0 || d > .037f) continue; b += S * ss(.355f, .300f, v) * ss(.037f, .031f, d); } } break;   // 毛槍が、橋の向こうから拍ごとにせり上がる
    case 11: { float g = .55f + .45f * sinf(2 * PI * bt / 4 - u * 5 + v * 2); a = -m[0] * (.013f * g + .0018f * sinf(t * 8 + u * 40 + v * 30)) - m[1] * (.0065f * g + .0018f * sinf(t * 10 + u * 60)); b = (m[0] + m[1]) * .0024f * sinf(t * 7 + u * 35);
        float pp = hump(u, .26f, .17f) * hump(v, .62f, .17f) + hump(u, .66f, .12f) * hump(v, .80f, .13f); b -= pp * .0060f * fabsf(sinf(PI * bt + u * 6)); a += pp * .0030f * sinf(PI * bt + u * 6); break; }
    case 12: if (!lay) { a = s[P1] * (.6f + .5f * vn(v * 9, 2, 6)) * ss(.62f, .3f, v) + .0022f * sinf(t * 2 + u * 40 + v * 30); b = .0040f * cosf(2 * PI * bt / 8 + u * 30) * ss(.2f, .4f, v); } break;
  }
  *du = a * e; *dv = b * e; }

// 原画の色(寄ったときは大きい原画、引いたときは縮めたもの)と AI の絵を、同じ場所で混ぜる
typedef struct { Plate *p; const u8 *A, *B; float fr, lod, ws; } Src;
static inline void look(const Src *r, float u, float v, float wl, float *s) { float q[3]; s[0] = s[1] = s[2] = 0; Plate *p = r->p;
  if (wl > 0) { if (r->lod < 1) cub(p->small, SW, SH, u * SW - .5f, v * SH - .5f, s); if (r->lod > 0) { cub(p->big, p->w, p->h, u * p->w - .5f, v * p->h - .5f, q); for (int i = 0; i < 3; i++) s[i] += (q[i] - s[i]) * r->lod; } }
  if (wl < 1) { float g[3]; cub(r->A, SW, SH, u * SW - .5f, v * SH - .5f, g); if (r->fr > .02f) { cub(r->B, SW, SH, u * SW - .5f, v * SH - .5f, q); for (int i = 0; i < 3; i++) g[i] += (q[i] - g[i]) * r->fr; } for (int i = 0; i < 3; i++) s[i] = g[i] + (s[i] - g[i]) * wl; } }

// 夜のとばり:藍を一度、重ね摺りしたように沈める
static inline void night(float *c, float a) { if (a <= 0) return; float l = (c[0] * .3f + c[1] * .59f + c[2] * .11f) / 255; const float k1[3] = {.40f, .50f, .72f}; for (int i = 0; i < 3; i++) c[i] *= mix(1, k1[i] + .10f * l, a); }
// ───────── 波の書き割り(山下白雨 → 大波) ─────────
static Plate *Q12; static const float *ROWG;
// 大波を横につなぐ。次の波の背が、手前の波の裾にかぶさる(境目には墨の輪郭線を引く)
static float surge(float u, float v, float n, float m0, float m1, float *q) {  // 大波の両端を鏡のように折り返す。となりの波と、線も色もそのままつながる
  float vv = v + .010f * sinf(u * 12 + n * .09f), uu = m0 + (m1 - m0) * mir((u - m0 + .004f * sinf(v * 17 + n * .07f)) / (m1 - m0)); if (vv > 1) vv = 1 - fminf(vv - 1, .95f) * .55f; float m = g1(P[1].f, uu, vv); if (m <= 0) return 0; b3(P[1].small, uu, vv, q);
  if (v > .95f) { float q2[3], w = ss(.96f, 1.03f, v + .012f * sinf(u * 40)), u2 = m0 + (m1 - m0) * mir((u - m0 + .33f) / (m1 - m0)), v2 = .90f - .30f * fabsf(sinf((v - .95f) * 2.6f)); b3(P[1].small, u2, v2, q2); for (int i = 0; i < 3; i++) q[i] = mix(q[i], q2[i], w); }  // 絵の下の先は、別の所の波をにじませて足す
  return m; }
static void theatre(float gu, float gv, float *s) {  // s = 大波の空。そこへ黒い富士と、せり上がる波を重ねる
  float n = ROWG[G_N], u, v, q[3];
  // 富士:だんだん小さくなって、波の向こうの小さな富士になる
  const float *A = ROWG, *Bc = ROWG + SC_N; float sc0 = A[Z] / Bc[Z] * (1 + A[KF]), z = ss(0, 7.6f * BEAT, n), sc = expf(mix(logf(sc0), logf(.108f), z)), a = 1 - ss(8.0f * BEAT, 9.4f * BEAT, n);
  float tx = mix(Bc[CX] + (.5f + .208f / (1 / (1 + A[KF])) - A[CX]) * A[Z] / Bc[Z], .6362f, z), ty = mix(Bc[CY] + (.4f + (.088f - .4f) * (1 + A[KF]) - A[CY]) * A[Z] / Bc[Z], .6455f, powf(z, 1.15f));
  float w = 1 - ss(0, 2.8f * BEAT, n); w = clampf(w * 1.7f - .7f * (1 - gv), 0, 1); if (w > 0) { u = A[CX] + (gu - Bc[CX]) * Bc[Z] / A[Z]; v = A[CY] + (gv - Bc[CY]) * Bc[Z] / A[Z]; u -= A[P1] * (.6f + .5f * vn(v * 9, 2, 6)) * ss(.62f, .3f, v) + .0022f * sinf(A[T] * 2 + u * 40 + v * 30); u = mir(u); v = clampf(v, 0, 1); float h = ss(0, .25f, g1(Q12->f, u, v)), q2[3]; b3(Q12->small, u, v, q); b3(Q12->b, u, v, q2); for (int i = 0; i < 3; i++) q[i] = mix(q[i], q2[i], h); night(q, A[P2] * .80f); for (int i = 0; i < 3; i++) s[i] += (q[i] - s[i]) * w; }
  if (a > 0) { u = .708f + (gu - tx) / sc; v = .088f + (gv - ty) / sc; float vv = v; if (u > 1) { vv = v - (u - 1) * 1.05f; u = 1 - (u - 1) * .05f; } else if (u < 0) { vv = v + u * .60f; u = -u * .05f; }
    if (vv < 1.6f) { vv = vv > .985f ? .97f - fmodf(vv - .985f, .2f) * .3f : vv; float m = g1(Q12->f, u, vv); if (v < .36f && u < .125f) m = 0; if (m > 0) { { float q2[3], h = ss(0, 1.6f * BEAT, n); b3(Q12->small, u, vv, q); b3(Q12->q, u, vv, q2); for (int i = 0; i < 3; i++) q[i] = mix(q[i], q2[i], h); night(q, A[P2] * .95f); } float flat = ss(.17f, .02f, .5f + ((gu - tx) / sc + .208f)) * ss(.0f, .10f, vv - .62f + .5f * u); if (flat > 0) { float qf[3]; b3(Q12->q, .185f, clampf(vv, .66f, .97f), qf); night(qf, A[P2] * .95f); for (int i = 0; i < 3; i++) q[i] = mix(q[i], qf[i], flat); } float fog = z * .30f; for (int i = 0; i < 3; i++) s[i] += (mix(q[i], (float[]){150, 152, 150}[i], fog) - s[i]) * m * a; } } }
  // 奥から順に3段の波。歌舞伎の波布のように、拍ごとにせり上がり、行きちがう
  static const struct { float t0, sc, x, y, flip, hue, t1, uc, m0, m1, dr; } wv[3] = {{1, .66f, .78f, .58f, 1, .40f, 4.9f, .42f, 0, .79f, .055f}, {3, 1.07f, .40f, .575f, 0, .20f, 8.8f, .42f, 0, .985f, .004f}, {5, 1.30f, 1.03f, .71f, 0, .06f, 9.4f, .97f, .60f, .985f, -.004f}};   // 右の手前は、爪のない低いうねり。谷間に富士が見え続ける
  for (int i = 0; i < 3; i++) { float b = n / BEAT - wv[i].t0; if (b < 0) continue; float rise = outx(b / 1.6f) + .05f * spring(b - .9f, .55f, 1.1f), sink = inx((n / BEAT - wv[i].t1) / 2.2f); float y = wv[i].y + (1 - rise) * .95f + sink * 1.1f + .018f * sinf(2 * PI * n / BEAT / 4 + i * 2), x = wv[i].x + .05f * sinf(2 * PI * n / BEAT / 8 + i * 1.7f) + wv[i].dr * b;
    float r = .10f * sinf(2 * PI * n / BEAT / 8 + i) * (1 - .4f * rise), dx = gu - x, dy = (gv - y) * ASP, cr = cosf(r), sr = sinf(r); u = wv[i].uc + (wv[i].flip ? -1 : 1) * (dx * cr - dy * sr) / wv[i].sc; v = .52f + (dx * sr + dy * cr) / wv[i].sc / ASP; if (i == 2) v -= .75f * ss(.60f, .12f, gu); if (v < 0) continue;   // いちばん手前のうねりは、左へいくほど沈む
    float mm = surge(u, v, n, wv[i].m0, wv[i].m1, q); if (mm <= 0) continue; for (int c = 0; c < 3; c++) s[c] += (mix(q[c], (float[]){196, 200, 190}[c], wv[i].hue) - s[c]) * mm; } }

// ───────── 円相(北斎の背後に、ひと筆で描く輪) ─────────
static inline float brush(float s, float r, float head, float dry0, int seed) {  // s=筆の進み r=筆幅(-1〜1)
  float lag = .018f * vn(r * 22, 3, seed) + .012f * (1 - r * r * 0) * vn(r * 60, 9, seed); if (s > head - lag) return 0;
  float ed = .93f + .05f * sinf(s * 11 + (r > 0 ? 2 : 0) + seed) + .025f * vn(s * 160, r > 0, seed + 2); float a = ss(ed + .02f, ed - .03f, fabsf(r));
  float dry = ss(dry0, 1.02f, s) * 1.05f + .10f * ss(.6f, 1, fabsf(r)), wb = r + .02f * sinf(s * 9 + r * 4), st = .50f * vn(wb * 34, s * 1.1f, seed + 3) + .32f * vn(wb * 83, s * 1.7f + 7, seed + 4) + .18f * vn(wb * 30, s * 38, seed + 5); float wet = 1 - .13f * vn(wb * 26, s * 5, seed + 6) - .07f * vn(wb * 90, s * 9, seed + 8); return a * ss(dry * .90f - .10f, dry * .90f + .05f, st) * wet; }

// 藍摺:北斎の時代にもあった、藍一色の富士
static inline void aizuri(const float *c, float *o) { float l = clampf((c[0] * .36f + c[1] * .50f + c[2] * .14f) / 232, 0, 1); l = l * l * (3 - 2 * l) * .55f + l * .45f; static const float a[4][3] = {{18, 26, 56}, {36, 66, 112}, {104, 142, 176}, {222, 226, 212}}; float x = l * 3; int i = x; if (i > 2) i = 2; x -= i; for (int j = 0; j < 3; j++) o[j] = mix(a[i][j], a[i + 1][j], x); }
// ───────── 場面を1つ描く ─────────
static int depth10; 
static void scene(const float *s, const float *g, int keep, float *out, int hook) {
  int k = s[K]; need(k, keep); Plate *p = &P[k]; Src src = {p, 0, 0, 0, 0, s[WS]};
  float ws = s[WS], ai = s[AI], cx = s[CX], cy = s[CY], z = s[Z], t = s[T], e = s[E], bt = s[T] * 60 / BEAT;
  if (ws < 1) { long i0 = (long)floorf(ai), rel = i0 - aiBase; src.fr = ai - i0; readai(rel + 1); if (aiAt == rel + 1) { src.A = aiA; src.B = aiB; } else { src.A = src.B = aiB; src.fr = 0; } }
  float cr = cosf(s[RL]), sr = sinf(s[RL]); src.lod = clampf(((k == 10 ? s[SZ0] : z) * PX - 1.02f) / ((float)p->w / SW - 1.02f), 0, 1);
  float lt = s[LT], kf = s[KF], kn = s[KN], fr = s[FRT], fcr = cosf(fr), fsr = sinf(fr);
  float vx = k == 9 ? .515f : k == 6 ? .72f : k == 7 ? .585f : k == 1 ? .60f : .5f, vy = k == 9 ? .34f : k == 6 ? .40f : k == 7 ? .40f : k == 1 ? .60f : .4f;  // 奥行きの消える点
  float gl = g[G_FLASH];
  for (int y = 0; y < H; y++) { float py = ((y + .5f) / H - .5f) * ASP; float *o = out + (size_t)y * W * 3;
    float gE[2][3] = {{1, 1, 1}, {1, 1, 1}}; if (k == 10 && ws < 1 && s[P0] > -1) { float v0 = cy + py / z / ASP, w0 = ss(.27f, .17f, v0); if (w0 > 0) for (int j = 0; j < 2; j++) { float A[3] = {8, 8, 8}, C[3] = {8, 8, 8}, t0[3]; for (int i = 0; i < 40; i++) { look(&src, .40f + i * .004f, clampf(v0, 0, 1), 0, t0); for (int l = 0; l < 3; l++) A[l] += t0[l] / 40; float u0 = j ? .74f + i * .004f : .22f - i * .004f; look(&src, u0, clampf(v0, 0, 1), 1, t0); for (int l = 0; l < 3; l++) C[l] += t0[l] / 40; } for (int l = 0; l < 3; l++) gE[j][l] = mix(1, A[l] / C[l], w0 * (1 - ws)); } }   // 両わきの空の暗さを、AI の雲に合わせる
    for (int x = 0; x < W; x++, o += 3) { float px = (x + .5f) / W - .5f, m[3] = {0, 0, 0}, du, dv, q[3], c[3] = {0, 0, 0};
      float zz = z, ox = cx, oy = cy; float wl = ws;
      float gu = cx + (px * cr - py * sr) / z, gv = cy + (px * sr + py * cr) / z / ASP, u = gu, v = gv;
      if (k == 10) { // 大はし:原画だけは別のカメラ。雨の筋のかたちに入れ替わる
        u = s[SX0] + (px * cr - py * sr) / s[SZ0]; v = s[SY0] + (px * sr + py * cr) / s[SZ0] / ASP; msk(p->m, u, v, m); float d = 1 + .03f * e * (m[2] - .5f);
        u = .5f + (u - .5f) / d; v = s[SY0] + (v - s[SY0]) / d; float br = m[2] * ss(.50f, .62f, v); v += br * e * .0010f * sinf(bt * PI);
        if (ws > 0 && ws < 1) { float X = (x + y * .13f) / PX, n = .5f * h1(floorf(X / 9), 1, 91) + .3f * h1(floorf(X / 31), 2, 91) + .2f * vn(X / 140, 1, 3), qq = ws * 2.1f - n * .75f - .35f * y / H; wl = ss(0, .28f, qq); }
        float sd = k == 10 && s[P0] > -1 | s[P1] < 2 ? fmaxf(ss(s[P0] + .022f, s[P0] + .006f, gu), ss(s[P1] - .022f, s[P1] - .006f, gu)) : 0; wl = fmaxf(wl, sd); if (wl > 0) { look(&src, u, v, 1, c); if (sd > 0) for (int i = 0; i < 3; i++) c[i] *= mix(1, gE[gu > .5f][i], sd); } if (wl < 1) { look(&src, gu, gv, 0, q); for (int i = 0; i < 3; i++) c[i] = q[i] + (c[i] - q[i]) * wl; }
        u = gu; v = gv; }
      else {
        float fa = 0, na = 0, fu = gu, fv = gv, fm[3] = {0, 0, 0}, nu = 0, nv = 0;
        if (p->n) { nu = vx + (gu - vx) / (1 + kn); nv = vy + (gv - vy) / (1 + kn); msk(p->m, nu, nv, m); disp(k, 2, nu, nv, m, t, bt, e, s, &du, &dv); nu -= du; nv -= dv; if (nu >= 0 && nu <= 1 && nv >= 0 && nv <= 1) na = g1(p->n, nu, nv); }
        if (na < .996f) { if (p->f) { // 手前の層(消える点から離れるほど大きくずれる)
            float X = gu - vx - s[FDX], Y = (gv - vy) * ASP - s[FDY]; if (fr) { float a = X - (.30f - vx), b = Y - (1.05f - vy) * ASP; X = a * fcr + b * fsr + (.30f - vx); Y = -a * fsr + b * fcr + (1.05f - vy) * ASP; }
            fu = vx + X / (1 + kf) / s[FSC]; fv = vy + Y / ASP / (1 + kf) / s[FSC]; msk(p->m, fu, fv, fm); float d = 1 + .09f * e * (fm[2] - .45f) * clampf(z - 1, 0, .6f) * 1.6f; fu = vx + (fu - vx) / d; fv = vy + (fv - vy) / d; msk(p->m, fu, fv, fm);
            disp(k, 1, fu, fv, fm, t, bt, e, s, &du, &dv); fu -= du; fv -= dv; if (hook && fv > .982f) { float w9 = fmodf(fv - .982f, .36f); fv = .982f - (w9 > .18f ? .36f - w9 : w9); } fa = fu < -.02f || fu > 1.02f ? (hook ? 0 : g1(p->f, mir(fu), fv)) : g1(p->f, fu, fv); if (k == 9 && fv < .004f) fa *= ss(-.002f, .004f, fv); }
          if (fa < .996f || !p->f) { // 奥の層
            u = gu; v = gv; msk(p->m, u, v, m); if (!p->f) { float d = 1 + .055f * e * (m[2] - .5f) * (z - 1.f) / (.12f + fabsf(z - 1.f)); u = cx + (gu - cx) / d; v = cy + (gv - cy) / d; msk(p->m, u, v, m); }
            disp(k, 0, u, v, m, t, bt, e, s, &du, &dv); u -= du; v -= dv; float mu = mir(u), mv = clampf(v, 0, 1);
            if (p->f) { float hole = g1(p->f, mu, mv); // 手前に隠れていた所は、描き足した絵を使う
              float hw = hole; if (hw < .02f) { float r = 4.f / SW; hw = fmaxf(fmaxf(g1(p->f, mu + r, mv), g1(p->f, mu - r, mv)), fmaxf(g1(p->f, mu, mv + r), g1(p->f, mu, mv - r))); } hw = ss(0, .25f, hw); if (k == 4) hw = fmaxf(hw, ss(.688f, .712f, mu)); if (k == 5) hw = 1; hw *= ss(0, 1, wl);
              if (hw < 1) look(&src, mu, mv, wl, c); if (hw > 0) { b3(p->b, mu, mv, q); for (int i = 0; i < 3; i++) c[i] += (q[i] - c[i]) * hw; } }
            else look(&src, mu, mv, wl, c);
            if (k == 5 && s[P0] > 0) { // 円相
              if (s[P1] > 0) { need(1, 5); float dx = mu - .5f, dy = (mv - .45f) * ASP, r = hypotf(dx, dy), an = atan2f(dy, dx), lim = .235f * outx(s[P1]) + .020f * (vn(cosf(an) * 5 + 9, sinf(an) * 5 + 9, 81) - .5f) * (1 - s[P1]) * 4, w1 = ss(lim + .004f, lim - .004f, r + .012f * (1 - s[P1]) * vn(mu * 160, mv * 110, 82)); if (r > .240f) w1 = 0;
                if (w1 > 0) { float pu = .43f + dx * 1.42f, pv = .47f + dy * 1.42f / ASP, w2[3], ro = .05f * sinf(2 * PI * bt / 8) + s[P3], cR = cosf(ro), sR = sinf(ro), fx1 = dx * cR + dy * sR, fy1 = -dx * sR + dy * cR; b3(P[1].b, pu, pv, w2); fx1 = .43f + fx1 * 1.42f; fy1 = .47f + fy1 * 1.42f / ASP - (1 - s[P2]) * .9f + .012f * sinf(fx1 * 14 - bt * 1.6f); float f1 = fy1 > 0 ? g1(P[1].f, fx1, fy1) : 0; if (f1 > 0) { b3(P[1].small, fx1, fy1, q); for (int i = 0; i < 3; i++) w2[i] += (q[i] - w2[i]) * f1; } for (int i = 0; i < 3; i++) c[i] += (w2[i] - c[i]) * w1; } }
              float dx = (mu - .5f), dy = (mv - .45f) * ASP, r = hypotf(dx, dy), an = atan2f(dy, dx) / (2 * PI) + .30f; an -= floorf(an); float rad = .235f + .010f * sinf(an * 9) - .012f * an, wd = .030f - .011f * an + .003f * sinf(an * 13 + 1), ink = brush(an * .97f + .005f, (r - rad) / wd, s[P0], .42f, 70) * .93f; for (int i = 0; i < 3; i++) c[i] *= 1 - ink * (.87f - .01f * i); }
            
            if (k == 7 && lt > 0) { float dx = mu - .583f, dy = (mv - .362f) * ASP, r2 = dx * dx + dy * dy, w1 = lt * (.26f + .10f * sinf(2 * PI * bt / 4)) * expf(-r2 * 60) + lt * .20f * expf(-powf((sqrtf(r2) - .11f - .02f * sinf(bt * PI / 4)) * 26, 2)) * .5f; c[0] += (255 - c[0]) * w1; c[1] += (240 - c[1]) * w1 * .9f; c[2] += (205 - c[2]) * w1 * .7f; }
            if (k == 9) { float dx = mu - .53f, dy = (mv - .40f - .05f * (1 - lt)) * ASP, r = sqrtf(dx * dx + dy * dy), an = atan2f(dy, dx), ray = .5f + .5f * sinf(an * 26 + t * .35f); w: ; float w1 = lt * (expf(-r * r * 26) * .42f + ss(.02f, .10f, r) * ss(.75f, .08f, r) * ray * .11f); c[0] += (255 - c[0]) * w1; c[1] += (206 - c[1]) * w1 * .85f; c[2] += (150 - c[2]) * w1 * .55f; }
            if (hook) theatre(gu, gv, c); }
          if (fa > .004f) { float f[3]; look(&src, clampf(hook ? fu : mir(fu), 0, 1), fv, wl, f); if (p->q && (k == 7 || k == 12)) { b3(p->q, fu, fv, q); float h; if (k == 7) h = p->n ? ss(0, .3f, fmaxf(g1(p->n, fu, fv), fmaxf(g1(p->n, fu + .0018f, fv), g1(p->n, fu - .0018f, fv)))) * ss(0, .06f, e) : 0;
                else { float od = g1(p->o, fu, fv); h = od > .002f ? ss(s[P0] - .012f, s[P0] + .004f, od) : 0; } for (int i = 0; i < 3; i++) f[i] += (q[i] - f[i]) * h; }
            for (int i = 0; i < 3; i++) c[i] += (f[i] - c[i]) * fa; } u = fa > .5f ? fu : u; v = fa > .5f ? fv : v; memcpy(m, fa > .5f ? fm : m, sizeof m); }
        if (k == 7 && s[P2] > 0) { float du1 = u - .583f - .010f * sinf(v * 31 + t * 1.1f), wv = .030f + .30f * (v - .58f), wat = ss(12, 40, c[2] - c[0]) * ss(.555f, .60f, v), rp = vn(u * 42 + 1.3f * sinf(t * .9f + v * 40), v * 210 - t * 1.6f, 17), w1 = wat * expf(-du1 * du1 / (wv * wv)) * ss(.46f, .72f, rp) * s[P2]; night(c, s[P2]); c[0] += (255 - c[0]) * w1 * .92f; c[1] += (232 - c[1]) * w1 * .88f; c[2] += (176 - c[2]) * w1 * .75f; }
        if (na > .004f) { float f[3]; look(&src, clampf(nu, 0, 1), clampf(nv, 0, 1), wl, f); if (k == 9) { float sh = 1 - .16f * kn; for (int i = 0; i < 3; i++) f[i] *= sh; } if (k == 7) night(f, s[P2]); for (int i = 0; i < 3; i++) c[i] += (f[i] - c[i]) * na; }
        // 光
        if (k == 2 && s[P2] > 0) { float U = fa > .5f ? fu : gu, V = fa > .5f ? fv : gv, nz = .6f * vn(U * 14, V * 10, 33) + .4f * vn(U * 240, V * 160, 34), am = ss(0, .55f, s[P2] * 1.6f - V - (nz - .5f) * .10f), d = s[P1] * 1.25f - .08f - (V - .16f) - .32f * fabsf(U - .775f) + (nz - .5f) * .07f, day = fa > .5f ? ss(-.012f, .075f, d) : ss(0, 1, s[P1] * 1.9f - .55f - .7f * (1 - V)), ind[3]; aizuri(c, ind); am *= 1 - day; for (int i = 0; i < 3; i++) c[i] = mix(c[i], ind[i], am);
          if (fa > .5f && s[P1] > 0 && s[P1] < 1) { float w1 = expf(-powf((d - .055f) * 13, 2)) * .62f * ss(0, .08f, s[P1]) * ss(1, .82f, s[P1]) * s[P2]; c[0] += (255 - c[0]) * w1; c[1] += (188 - c[1]) * w1 * .8f; c[2] += (120 - c[2]) * w1 * .55f; } }
        if (k == 7 && s[P2] > 0) { float dx = gu - .583f, dy = (gv - .362f) * ASP, r = hypotf(dx, dy), w1 = (expf(-r * r * 46) * .30f + expf(-r * r * 420) * .22f) * s[P2] * (.88f + .12f * sinf(2 * PI * bt / 4)); float dsk = ss(.0455f, .0435f, r) * ss(.18f, .34f, (c[0] / mix(1, .48f, s[P2]) - .55f * c[2] / mix(1, .80f, s[P2])) / 255) * s[P2]; c[0] += (255 - c[0]) * w1; c[1] += (236 - c[1]) * w1 * .9f; c[2] += (188 - c[2]) * w1 * .7f; c[0] = mix(c[0], 255, dsk * .92f); c[1] = mix(c[1], 243, dsk * .92f); c[2] = mix(c[2], 210, dsk * .92f); }
        if (k == 8) { // 窓に、ひとつずつ灯がともる
          night(c, s[P2]); static const float win[6][4] = {{.520f, .612f, .588f, .694f}, {.612f, .698f, .588f, .694f}, {.712f, .784f, .590f, .652f}, {.806f, .906f, .520f, .622f}, {.128f, .235f, .665f, .745f}, {.250f, .338f, .690f, .755f}};
          for (int i = 0; i < 6; i++) { float b = s[P0] - i * .5f; if (b <= 0) continue; const float *q = win[i]; float on = outx(b / 1.2f) * (.90f + .07f * sinf(t * 7.3f + i * 2) + .05f * sinf(t * 11.7f + i)) * (1 + .5f * expf(-b * 2.2f)) * s[P3], in = ss(q[0] - .002f, q[0] + .002f, gu) * ss(q[1] + .002f, q[1] - .002f, gu) * ss(q[2] - .003f, q[2] + .003f, gv) * ss(q[3] + .003f, q[3] - .003f, gv), l = (c[0] + c[1] + c[2]) / 3;
            float cxw = (q[0] + q[1]) / 2, cyw = (q[2] + q[3]) / 2, gx = (gu - cxw) / ((q[1] - q[0]) * .5f), w1 = on * in * (.62f + .30f * expf(-gx * gx * 1.6f)) * (.55f + .45f * ss(30, 95, l)); if (w1 > .97f) w1 = .97f; float dx = gu - cxw, dy = (gv - cyw - .02f) * ASP, h1w = on * .30f * expf(-(dx * dx * 150 + dy * dy * 260)) * (1 - in);
            c[0] += (255 - c[0]) * h1w; c[1] += (190 - c[1]) * h1w * .85f; c[2] += (104 - c[2]) * h1w * .6f; c[0] = mix(c[0], 252, w1); c[1] = mix(c[1], 164 + 30 * expf(-gx * gx), w1); c[2] = mix(c[2], 84 + 44 * expf(-gx * gx), w1); } }
        if (k == 12 && s[P2] > 0) { float a = s[P2] * (fa > .5f ? .95f : .80f + .62f * ss(.62f, -.05f, gv)) * (1 - .75f * clampf(gl, 0, 1)); float od = p->o && fa > .5f ? g1(p->o, u, v) : 0; night(c, a * (od > .002f && od < s[P0] ? .25f : 1)); }
        if (lt > 0 || k == 3) { float w1; switch (k) {
          case 2: if (fa > .5f) { float d = (u - v * .35f) - (t * .34f - .25f), sh = .6f * vn(u * 3 - t * .45f + v, v * 5, 4) + .4f * vn(u * 9 - t * .7f, v * 14, 6); w1 = expf(-d * d * 22) * .34f * lt; float dk = 1 - .11f * lt * ss(.35f, .85f, sh) * ss(.06f, .3f, v); c[0] *= (1 + w1 * 1.15f) * dk; c[1] *= (1 + w1 * .8f) * dk; c[2] *= (1 + w1 * .55f) * (dk + .03f); } break;
          case 3: { if (s[P1] > 0 && p->q) { // 灯りが落ち、北斎の彩色下絵(黒地)の鳳凰が浮かび上がる。境目は金の火の粉
              float dx = u - .578f, dy = (v - .347f) * ASP, r = hypotf(dx, dy), nz = .55f * vn(u * 13, v * 9, 91) + .30f * vn(u * 41, v * 29, 92) + .15f * vn(u * 230, v * 160, 93), d0 = s[P1] * 1.02f - .10f - r + (nz - .5f) * .16f, w2 = ss(-.004f, .004f, d0); if (w2 > 0) { float q3[3]; b3(p->q, u, v, q3); for (int i = 0; i < 3; i++) c[i] += (q3[i] - c[i]) * w2; }
              float em = expf(-powf(d0 * 60, 2)) + .45f * expf(-fabsf(d0) * 26) * (.4f + .6f * nz) + (d0 > 0 && d0 < .25f && h1((int)(u * 900), (int)(v * 606), 94) > .985f ? .8f * (1 - d0 * 4) : 0); em = clampf(em, 0, 1) * ss(0, .06f, s[P1]) * ss(1.25f, 1.05f, s[P1]); c[0] += (255 - c[0]) * em; c[1] += (196 - c[1]) * em * .95f; c[2] += (92 - c[2]) * em * .8f; } float d = (u + v * .4f) - (t * .42f - .15f), n = .5f * vn(u * 420 + v * 90, v * 330, 7) + .5f * vn(u * 97, v * 71 + u * 30, 8), sat = clampf((fmaxf(c[0], fmaxf(c[1], c[2])) - fminf(c[0], fminf(c[1], c[2]))) / 110.f, 0, 1); w1 = expf(-d * d * 40) * lt * (.14f + .55f * n * n) * (.15f + .85f * sat); c[0] += 235 * w1 * .6f * (c[0] / 255 + .12f); c[1] += 205 * w1 * .6f * (c[1] / 255 + .1f); c[2] += 130 * w1 * .5f * (c[2] / 255 + .05f);
            // 八方睨み:羽の目が、拍ごとに順に光る
            static const float ey[9][2] = {{.578f, .347f}, {.097f + .10f, .399f}, {.632f, .485f}, {.796f, .402f}, {.793f, .617f}, {.396f, .607f}, {.293f, .702f}, {.364f, .816f}, {.223f, .876f}}; for (int j = 0; j < 9; j++) { float b = s[P0] - j * .5f; if (b < 0 || b > 3) continue; float dx = u - ey[j][0], dy = (v - ey[j][1]) * ASP, r = sqrtf(dx * dx + dy * dy); float ring = expf(-powf((r - .012f - b * .045f) * 130 / (1 + b), 2)) * expf(-b * 1.5f), core = expf(-r * r * 3800) * expf(-b * 1.1f); w1 = lt * (ring * .55f + core * .60f); c[0] += (255 - c[0]) * w1; c[1] += (226 - c[1]) * w1; c[2] += (150 - c[2]) * w1 * .8f; } } break;
          case 4: if (fa < .5f && gu > .27f && gu < .71f) { float gx = gu * 1500, gy = gv * 1012; int ix = floorf(gx), iy = floorf(gy); float r = h1(ix, iy, 9), fxx = gx - ix - .5f, fyy = gy - iy - .5f, dt = ss(.5f, .12f, sqrtf(fxx * fxx + fyy * fyy)), d = (gu + gv * .5f) - s[P3]; float tw = .5f + .5f * sinf(t * 7 + r * 40); w1 = lt * ((r > .86f ? tw * dt * .72f : 0) * (.16f + 1.2f * expf(-d * d * 30)) + expf(-d * d * 30) * .22f); for (int i = 0; i < 3; i++) c[i] += (244 - c[i]) * w1; } break;
          case 12: if (fa > .5f) { float od = p->o ? g1(p->o, u, v) : 0; w1 = od > .002f ? clampf(gl + 1.2f * expf(-powf((od - s[P0]) * 14, 2)) * (s[P0] < 1 ? 1 : 0), 0, 1) * ss(s[P0] + .004f, s[P0] - .012f, od) * ss(22, 62, c[0] - c[2]) : 0; c[0] += (255 - c[0]) * w1; c[1] += (240 - c[1]) * w1; c[2] += (214 - c[2]) * w1; w1 = gl * .34f * ss(.1f, .8f, v); for (int i = 0; i < 3; i++) c[i] += (225 - c[i]) * w1; } else { w1 = gl * .42f; for (int i = 0; i < 3; i++) c[i] += (255 - c[i]) * w1; } break; } } }
      o[0] = c[0]; o[1] = c[1]; o[2] = c[2]; } } }

// ───────── 天気と舞うもの(画面にそのまま重ねる) ─────────
static float *O;
static inline void put(int x, int y, float r, float g, float b, float a) { if (a <= 0 || x < 0 || y < 0 || x >= W || y >= H) return; float *o = O + ((size_t)y * W + x) * 3; o[0] += (r - o[0]) * a; o[1] += (g - o[1]) * a; o[2] += (b - o[2]) * a; }
static void paper(float cx, float cy, float s, float rot, float tilt, float a, int kind, float soft) {  // 0=懐紙 1=葉 2=金箔
  float cr = cosf(rot), sr = sinf(rot), hw = s, hh = s * (.18f + .62f * fabsf(cosf(tilt))); int Rr = s * 1.5f + 3 + soft * 2; if (cx < -Rr || cy < -Rr || cx > W + Rr || cy > H + Rr) return; float shd = .93f + .07f * cosf(tilt * 2);
  for (int y = cy - Rr; y <= cy + Rr; y++) for (int x = cx - Rr; x <= cx + Rr; x++) { float px = x - cx, py = y - cy, qx = px * cr + py * sr, qy = -px * sr + py * cr; if (kind != 2) qx -= qy * .45f; qy += .12f * s * sinf(qx / s * 2 + tilt);
    float d = fmaxf(fabsf(qx) - hw, fabsf(qy) - hh); if (kind == 1) d = (hypotf(qx / hw, qy / (hh * .7f)) - 1) * hh * .7f; if (d > 1.5f + soft) continue;
    float in = clampf(.5f - d / (1 + soft), 0, 1), lw = clampf(s * .030f, .7f, 1.6f) , ink = clampf(lw + .5f - fabsf(d + lw + .4f), 0, 1);
    if (kind == 1) put(x, y, 58, 62, 84, a * in); else if (kind == 2) { float gg = .55f + .45f * cosf(tilt * 2 + qx / s); put(x, y, 255, 196 + 40 * gg, 96 + 110 * gg, a * in * (.55f + .45f * gg)); }
    else { float w = shd * (.95f + .05f * vn(qx * .09f / PX, qy * .5f / PX, 5)); put(x, y, 240 * w, 226 * w, 196 * w, a * in * .985f); put(x, y, 56, 58, 78, a * in * ink * .85f / (1 + soft * .3f)); } } }
static void dot(float cx, float cy, float r, float R0, float G0, float B0, float a, float soft) { int Rr = r + 2 + soft; if (cx < -Rr || cy < -Rr || cx > W + Rr || cy > H + Rr) return; for (int y = cy - Rr; y <= cy + Rr; y++) for (int x = cx - Rr; x <= cx + Rr; x++) put(x, y, R0, G0, B0, a * clampf((r - hypotf(x - cx, y - cy)) / (1 + soft) + .5f, 0, 1)); }
static void weather(const float *s, const float *g) { int k = s[K]; float gt = g[G_GT], cx = s[CX], cy = s[CY], z = s[Z], rl = s[RL], cr = cosf(rl), sr = sinf(rl), rain = g[G_RAIN], snow = g[G_SNOW], wind = g[G_WIND], spray = g[G_SPRAY], gold = g[G_GOLD];
#define SX(uu, vv) (((((uu) - cx) * cr + ((vv) - cy) * ASP * sr) * z + .5f) * W)
#define SY(uu, vv) (((-((uu) - cx) * sr + ((vv) - cy) * ASP * cr) * z / ASP + .5f) * H)
  if (rain > 0) for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) { float *o = O + ((size_t)y * W + x) * 3, xx = x / PX, yy = y / PX; for (int l = 0; l < 4; l++) { float X = xx + yy * g[G_RSL] * (1 + .08f * l), sp = 2600 + l * 900, wdt = 15 + l * 13; int ci = floorf(X / wdt); float r = h1(ci, l, 21), len = 420 + 420 * r + l * 90, Y = yy - gt * sp * (.85f + .3f * r) + r * 9000; int cj = floorf(Y / (len * 1.7f)); if (h1(ci, cj, 31 + l) > .28f + .36f * rain) continue;
          float fx = X - (ci + .25f + .5f * h1(ci, cj, 41)) * wdt, fy = Y / (len * 1.7f) - cj, wd = .70f + .55f * l; float aa = clampf(wd - fabsf(fx) + .5f, 0, 1) * ss(0, .08f, fy) * ss(.60f, .45f, fy) * rain * (.26f + .10f * l); int dk = g[G_RSL] < .25f; for (int i = 0; i < 3; i++) o[i] += ((dk ? 38 + 6 * i : 216 - 8 * i) - o[i]) * aa; } }
  if (snow > 0) for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) { float *o = O + ((size_t)y * W + x) * 3, xx = x / PX, yy = y / PX; for (int l = 0; l < 6; l++) { float cs = 58 + l * 52, sp = 70 + 74 * l, dz = 1 + (z - 1) * (.4f + .35f * l), X = (xx - SW / 2) / dz + SW / 2 + (cx - .5f) * SW * (.3f + .25f * l) + 34 * sinf(gt * (.7f + .13f * l) + yy * .004f + l) + gt * (30 + 14 * l) - g[G_SWX] * (.6f + .32f * l), Y = (yy - SH / 2) / dz + SH / 2 + (cy - .5f) * SW * (.3f + .25f * l) - gt * sp; int ci = floorf(X / cs), cj = floorf(Y / cs); float r = h1(ci, cj, 51 + l); if (r > .34f + .2f * snow) continue;
          float rad = (1.6f + 1.9f * l + (l == 5 ? 7 : 0)) * (.7f + .6f * h1(ci, cj, 61 + l)), mx = rad + 2, fx = X - ci * cs - mx - h1(ci, cj, 71 + l) * (cs - 2 * mx), fy = Y - cj * cs - mx - h1(ci, cj, 81 + l) * (cs - 2 * mx); float soft = .8f + (l > 2 ? (l - 2) * 2.2f : 0) + (l == 5 ? 6 : 0), aa = clampf((rad - sqrtf(fx * fx + fy * fy)) / soft + .5f, 0, 1) * snow * (l > 3 ? (l == 5 ? .5f : .72f) : .94f); o[0] += (250 - o[0]) * aa; o[1] += (246 - o[1]) * aa; o[2] += (234 - o[2]) * aa; } }
  if (wind > 0) for (int i = 0; i < 96; i++) { int leaf = i % 3 != 0; float r = h1(i, 1, 1), r2 = h1(i, 2, 1), r3 = h1(i, 3, 1), dp = i % 9 == 0 ? 2.6f + 3.2f * r3 : .8f + .5f * r3, q = r + gt * (.15f + .13f * r2) * (.7f + .3f * dp); int cyc = floorf(q); q -= cyc; float r4 = h1(i, cyc, 4);
      float uu = -.10f + q * 1.25f, vv = .74f - .55f * r4 - .30f * q * (.4f + r3) + .045f * sinf(gt * 3.1f + i * 1.7f); float a = (h1(i, cyc, 12) < wind * 1.15f - .05f ? 1 : 0) * clampf(wind * 5, 0, 1) * ss(0, .04f, q) * ss(1, .97f, q); float X = (uu - .5f) * (1 + .25f * dp) + .5f, Y = (vv - .5f) * (1 + .15f * dp) + .5f; paper(X * W, Y * H, (leaf ? 6 + 4 * r2 : 25 + 18 * r2) * z * dp * PX, gt * (1.5f + 2 * r) + i, gt * (3 + 3 * r2) + i * 2, a, leaf, dp > 2 ? dp * 1.2f * PX : 0); }
  if (gold > 0) for (int i = 0; i < 260; i++) { float r = h1(i, 1, 14), r2 = h1(i, 2, 14), r3 = h1(i, 3, 14), dp = r3 * r3 * r3 * 3.6f + .5f, q = r + gt * (.045f + .05f * r2) * (.6f + .5f * dp); int cyc = floorf(q); q -= cyc; float uu = h1(i, cyc, 15) + .05f * sinf(gt * 1.1f + i), vv = 1.12f - 1.24f * q; float a = gold * ss(0, .1f, q) * ss(1, .85f, q); float X = (uu - cx) * (1 + .4f * dp * z) + .5f; paper(X * W, vv * H, (3.6f + 3.4f * r2) * dp * PX * 1.35f, gt * (.8f + r) + i, gt * (1.6f + 2.6f * r2) + i, a * (dp > 2 ? .6f : .95f), 2, dp > 1.8f ? dp * 2.6f * PX : 0); }
  if (k == 5) for (int h = 0; h < 2; h++) { // 筆を下ろした時の墨の粒と、波が輪からあふれる時のしぶき
    float T1 = s[T] - (h ? 10.0f : 4.95f) * BEAT / 60; if (T1 < 0 || T1 > (h ? 1.5f : .8f)) continue; for (int i = 0; i < (h ? 260 : 80); i++) { float r = h1(i, h, 101), r2 = h1(i, h, 102), r3 = h1(i, h, 103), an = h ? -PI * (.05f + .95f * r) : -PI * (.06f + .52f * r), sp = (h ? .16f : .05f) + (h ? .42f : .26f) * r2 * r2, uu, vv; if (h) { uu = .5f + .22f * cosf(an); vv = .45f + .22f * sinf(an) / ASP; } else { uu = .455f; vv = .11f; } float q = T1 / (h ? .7f + .8f * r3 : .30f + .45f * r3); if (q >= 1) continue; float o1 = (1 - expf(-T1 * 3)) / 1.6f;
      uu += cosf(an) * sp * o1; vv += (sinf(an) * sp * o1 + .13f * T1 * T1) / ASP; float rad = (1.4f + 7.5f * r3 * r3 * r3) * 1.5f * PX * ss(1, .6f, q), X = SX(uu, vv), Y = SY(uu, vv); if (h) { dot(X, Y, rad + 1.8f * PX, 38, 66, 108, .9f, 0); dot(X, Y, rad, 253, 250, 240, 1, 0); } else dot(X, Y, rad, 30, 29, 30, .92f, 0); } }
  if (spray > 0) for (int i = 0; i < 900; i++) { float r = h1(i, 5, 2), r2 = h1(i, 6, 2), r3 = h1(i, 7, 2), life = 1.35f + r3 * 1.5f, q = gt / life + r; int cyc = floorf(q); q -= cyc; float a0 = h1(i, cyc, 8), a1 = h1(i, cyc, 9), T1 = q * life; if (h1(i, cyc, 10) > clampf(spray, 0, 1)) continue; float pw = 1 + .7f * (spray > 1 ? spray - 1 : 0);
      float ph = a0, su = .27f + .33f * ph, sv = .12f + .30f * ph * ph + .05f * a1; float vx = (.05f + .10f * a1) * pw, vy = (-.13f - .16f * r2) * pw; float dp = 1 + (i % 7 == 0 ? 1.4f * T1 * r2 : 0); float uu = su + vx * T1, vv = sv + (vy * T1 + .15f * T1 * T1) * 1.2f; uu = .45f + (uu - .45f) * dp; vv = .4f + (vv - .4f) * dp; float a = clampf(spray * 3, 0, 1), rad = (1.8f + 6.5f * r2 * r2 * r2) * z * 1.25f * (dp > 1.7f ? 2.9f : dp * dp) * PX * ss(0, .10f, q) * ss(1, .70f, q); if (rad < .4f * PX) continue;
      float X = SX(uu, vv), Y = SY(uu, vv), so = dp > 2.2f ? (dp - 2.2f) * 3 * PX : 0; if (rad > 2.4f * PX) dot(X, Y, rad + 1.8f * PX, 38, 66, 108, a * .9f, 0); dot(X, Y, rad, 253, 250, 240, a, 0); } }

// まぶた:黒い画面が、目の形にひらく(1=閉じている)
static void lid(float a) { if (a <= 0) return; float O1 = 1 - a; for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) { float px = (x + .5f) / W - .5f, py = ((y + .5f) / H - .5f) * ASP + .03f * (px * a), lim = O1 * (.40f - (1 - O1) * .95f * px * px) + .0022f * sinf(px * 90) * O1 * a, k = a >= 1 ? 1 : ss(-.004f - .02f * O1, .004f, fabsf(py) - lim); float *o = O + ((size_t)y * W + x) * 3; if (k > 0) { o[0] = mix(o[0], 6, k); o[1] = mix(o[1], 5, k); o[2] = mix(o[2], 8, k); } } }
// 大きな懐紙が、画面いっぱいに吹き抜ける
static void sheet(float p, float gt) { if (p <= 0 || p >= 1) return; float lead = -.25f + 3.1f * p, L = 1.62f; for (int y = 0; y < H; y++) { float v = (y + .5f) / H, e1 = .10f * sinf(v * 3.1f + p * 5) + .035f * sinf(v * 9 - p * 14), e2 = .13f * sinf(v * 2.4f + 1.5f + p * 4) + .03f * sinf(v * 11 + p * 9); for (int x = 0; x < W; x++) { float u = (x + .5f) / W, a = lead + e1 - .16f * (v - .5f) - u, b = u - (lead - L + e2 - .16f * (v - .5f)); float *o = O + ((size_t)y * W + x) * 3, in = ss(-.020f, .020f, a) * ss(-.030f, .030f, b);
      float sd = .55f * (1 - in) * (expf(-fmaxf(-a, 0) * 9) * (a < .02f) + expf(-fmaxf(-b, 0) * 7) * (b < .03f)); for (int i = 0; i < 3; i++) o[i] *= 1 - clampf(sd, 0, .6f); if (in <= 0) continue; float X = u - lead, f = .5f + .5f * sinf(X * 7.5f + v * 2.6f + 1.4f * sinf(v * 2.1f + p * 6)), f2 = .5f + .5f * sinf(X * 17 - v * 4 + p * 8), w = .80f + .15f * f + .05f * f2 - .16f * expf(-a * 22) - .20f * expf(-b * 14) + .035f * (vn(X * 36, v * 700, 3) - .5f) + .03f * (vn(X * 60, v * 420, 4) - .5f); o[0] = mix(o[0], 246 * w, in); o[1] = mix(o[1], 232 * w, in); o[2] = mix(o[2], 203 * (w + .012f), in); float ln = .75f * expf(-powf((a - .004f) * 260, 2)) + .75f * expf(-powf((b - .006f) * 200, 2)) + .16f * expf(-powf((f - .97f) * 40, 2)); for (int i = 0; i < 3; i++) o[i] = mix(o[i], 52 + 10 * i, ln); } } }
// 月に雁:墨の影が、月の前を渡っていく
static float seg(float x, float y, float x0, float y0, float x1, float y1, float r0, float r1) { float dx = x1 - x0, dy = y1 - y0, t = clampf(((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy + 1e-6f), 0, 1); return hypotf(x - x0 - dx * t, y - y0 - dy * t) - mix(r0, r1, t); }
static void goose(float cx, float cy, float s, float fl, float a) { int R1 = s * 1.7f + 2; float ws = sinf(fl), we = sinf(fl - .9f); for (int y = cy - R1; y <= cy + R1; y++) for (int x = cx - R1; x <= cx + R1; x++) { float X = (x - cx) / s, Y = (y - cy) / s + .10f * ws; float d = seg(X, Y, .55f, .05f, -.10f, 0, .03f, .115f); d = fminf(d, seg(X, Y, -.10f, 0, -.42f, -.03f, .10f, .042f)); d = fminf(d, seg(X, Y, -.42f, -.03f, -.80f, -.10f, .036f, .046f)); d = fminf(d, seg(X, Y, -.80f, -.10f, -.93f, -.08f, .038f, .008f));
      for (int j = 0; j < 2; j++) { float q = j ? .72f : 1, bx = j ? -.16f : -.02f, ex = bx + .16f * q, ey = -.42f * ws * q - .06f, tx = ex + .42f * q, ty = ey - .55f * we * q; d = fminf(d, seg(X, Y, bx, -.02f, ex, ey, .10f * q, .085f * q)); d = fminf(d, seg(X, Y, ex, ey, tx, ty, .085f * q, .012f)); }
      put(x, y, 24, 27, 42, a * clampf(.5f - d * s, 0, 1)); } }
static void geese(const float *s) { if (s[K] != 7 || s[P3] <= 0 || s[P3] >= 1) return; float cx = s[CX], cy = s[CY], z = s[Z], cr = cosf(s[RL]), sr = sinf(s[RL]); for (int i = 0; i < 9; i++) { int side = i & 1, n = (i + 1) / 2; float q = s[P3], uu = 1.12f - 1.42f * q + n * .052f + .004f * sinf(q * 40 + i), vv = .432f - .20f * q + (side ? -1 : 1) * n * (side ? .026f : .036f) + .004f * sinf(q * 33 + i * 2.1f); goose(SX(uu, vv), SY(uu, vv), (46 - n * 2.f) * z * PX, q * 78 + i * 1.3f, .95f); } }

// ───────── 場面の切り替わり ─────────
static float *BA, *BB;
static inline void samp(const float *im, float x, float y, float *o) { x = clampf(x, 0, W - 1.01f); y = clampf(y, 0, H - 1.01f); int xi = x, yi = y; float fx = x - xi, fy = y - yi; const float *q = im + ((size_t)yi * W + xi) * 3; for (int c = 0; c < 3; c++) o[c] = (q[c] * (1 - fx) + q[3 + c] * fx) * (1 - fy) + (q[W * 3 + c] * (1 - fx) + q[W * 3 + 3 + c] * fx) * fy; }
#define EACH for (int y = 0; y < H; y++) for (int x = 0; x < W; x++)
// 1 筆の一閃:墨をふくんだ太い筆が3度走り、墨の下から次の絵があらわれる
static void fx_brush(float n) { static const float cyy[3] = {.165f, .50f, .835f}; EACH { float *o = O + ((size_t)y * W + x) * 3, a[3], b[3], u = (x + .5f) / W, v = (y + .5f) / H, rev = 0, ink = 0, edge = 0; memcpy(a, BA + ((size_t)y * W + x) * 3, 12); memcpy(b, BB + ((size_t)y * W + x) * 3, 12);
    float fill = ss(3.05f * BEAT, 3.6f * BEAT, n);
    for (int i = 0; i < 3; i++) { float d = n - i * BEAT; if (d < 0) continue; float s = i & 1 ? 1 - u : u, tilt = (i & 1 ? -.05f : .05f) * (u - .5f), r = (v - cyy[i] - tilt - .012f * sinf(u * 5 + i * 2)) / .226f, st = s * .86f + .02f;
      float al = brush(st, r, 1.30f * (1 - powf(1 - clampf(d / 21, 0, 1), 2.3f)), .55f - .1f * i, 20 + i * 9), tl = brush(st, r * .93f, 1.30f * (1 - powf(1 - clampf((d - 11) / 24, 0, 1), 2.0f)) * (d > 11), 1.01f, 61 + i * 7);  // al=墨が乗った所 tl=墨が抜けて、次の絵が出た所
      if (d > 16) al = fmaxf(al, brush(st, r, 2, 1.01f, 20 + i * 9) * ss(0, .4f, (d - 16) / 22 - .5f * vn(u * 9, v * 40, 3))); if (al <= 0) continue; al = clampf(al * 1.12f, 0, 1); rev += (1 - rev) * al; ink = ink * (1 - al) + (1 - clampf(tl * 1.12f, 0, 1)) * al; }
    rev = fmaxf(rev, fill); ink *= 1 - fill; float sh = .93f + .14f * vn(u * 3, v * 260, 77); for (int i = 0; i < 3; i++) o[i] = mix(a[i], mix(b[i], ((float[]){27, 25, 30})[i] * sh, ink), rev); } }
// 3 木戸:拍子木で少しだけ開き、二つ目で左右へすべる
static void fx_gate(float n) { float op = .020f * outx(n / 10) + .60f * powf(ss(.98f * BEAT, 2.9f * BEAT, n), 1.35f), lt = ss(0, 2.4f * BEAT, n); EACH { float *o = O + ((size_t)y * W + x) * 3, b[3], u = (x + .5f) / W - .5f, sd = u < 0 ? -1 : 1, d = fabsf(u) - op, fw = .0115f;  // d<0 開いた所
    memcpy(b, BB + ((size_t)y * W + x) * 3, 12); float sh = 1 - .55f * ss(.10f, 0, -d) * (1 - .6f * lt), gl = (1 - lt) * .55f; for (int i = 0; i < 3; i++) b[i] = mix(b[i], (float[]){255, 224, 176}[i], gl) * sh; if (d < 0) { memcpy(o, b, 12); continue; }
    if (d < fw) { float w = .8f + .4f * ss(0, fw, d) * ss(fw, fw * .5f, d), gr = 26 + 10 * vn(d * 3000, y / PX * .02f, 3); o[0] = gr * w * 1.15f; o[1] = gr * w; o[2] = gr * w; continue; }
    samp(BA, (.5f + sd * (fabsf(u) - op)) * W, y, o); float s2 = 1 - .28f * ss(.05f, 0, d - fw) - .10f * op; for (int i = 0; i < 3; i++) o[i] *= s2; float hx = d - .040f, hy = ((y + .5f) / H - .56f) * ASP, r = hypotf(hx, hy); if (r < .0135f) { float q = ss(.0135f, .0125f, r), in = ss(.0100f, .0092f, r); o[0] = mix(o[0], mix(150, 44, in), q); o[1] = mix(o[1], mix(112, 36, in), q); o[2] = mix(o[2], mix(58, 34, in), q); } } }
// 4 稲妻の裂け目:絵が稲妻の形に裂けて、左右へずれ、向こうから次の絵が光る
static float bolt(float v) { static const float p[12][2] = {{-.05f, .60f}, {.08f, .55f}, {.13f, .605f}, {.27f, .50f}, {.33f, .575f}, {.46f, .455f}, {.50f, .515f}, {.63f, .42f}, {.68f, .49f}, {.82f, .37f}, {.88f, .43f}, {1.05f, .33f}}; for (int i = 0; i < 11; i++) if (v < p[i + 1][0]) { float t = (v - p[i][0]) / (p[i + 1][0] - p[i][0]); return mix(p[i][1], p[i + 1][1], t); } return .33f; }
static void fx_slash(float n) { float d = n - BEAT, op = d < 0 ? 0 : .030f * outx(d / 5) + .74f * powf(ss(10, 62, d), 1.5f), fl = d < 0 ? 0 : expf(-d / 9), dark = .5f * ss(0, BEAT, n) * (d < 0 ? 1 : 1); EACH { float *o = O + ((size_t)y * W + x) * 3, u = (x + .5f) / W, v = (y + .5f) / H, c[3], b[3]; memcpy(b, BB + ((size_t)y * W + x) * 3, 12);
    float vl = v - op * .55f, vr = v + op * .55f, ul = u + op, ur = u - op, eL = ul - bolt(vl), eR = ur - bolt(vr); int left = eL < 0 && ul <= 1 && vl >= 0 && vl <= 1, right = eR > 0 && ur >= 0 && vr >= 0 && vr <= 1; float *src = BA;
    if (left || right) { float su = left ? ul : ur, sv = left ? vl : vr, e = left ? -eL : eR; samp(src, su * W, clampf(sv, 0, 1) * H, c); for (int i = 0; i < 3; i++) c[i] *= 1 - dark; if (d >= 0 && d < 3) { float l = (c[0] + c[1] + c[2]) / 3; for (int i = 0; i < 3; i++) c[i] = 255 - l * 1.7f; } float rim = d < 0 ? 0 : expf(-e * 90) * (.25f + .75f * fl) + .30f * fl; for (int i = 0; i < 3; i++) c[i] += ((float[]){255, 250, 236}[i] - c[i]) * clampf(rim, 0, 1); memcpy(o, c, 12); }
    else { float g = d < 0 ? 0 : clampf(.95f * expf(-d / 16), 0, 1); for (int i = 0; i < 3; i++) o[i] = b[i] + (255 - b[i]) * g; } } }

// 2 摺り:一枚の紙に、墨の線と色の版が、太鼓の一打ごとに重なる
static u8 *WT; static int WTk = 0; static float LG[256]; static float *D1; 
static const float PAPER[3] = {243, 229, 199}, INDIGO[3] = {26, 36, 58};
typedef struct { float ex[3], ey[3], n[3], c[3]; } Pose;
static Pose pose(float ax, float ay, float az, float cx, float cy, float cz) { float a = cosf(ax), b = sinf(ax), c = cosf(ay), d = sinf(ay), e = cosf(az), f = sinf(az); Pose p; float X[3] = {e, f, 0}, Y[3] = {-f, e, 0}; for (int i = 0; i < 2; i++) { float *v = i ? Y : X, *o = i ? p.ey : p.ex, y1 = v[1] * a, z1 = v[1] * b; o[0] = v[0] * c + z1 * d; o[1] = y1; o[2] = -v[0] * d + z1 * c; }
  p.n[0] = p.ex[1] * p.ey[2] - p.ex[2] * p.ey[1]; p.n[1] = p.ex[2] * p.ey[0] - p.ex[0] * p.ey[2]; p.n[2] = p.ex[0] * p.ey[1] - p.ex[1] * p.ey[0]; p.c[0] = cx; p.c[1] = cy; p.c[2] = cz; return p; }
static inline void hit(const Pose *p, float px, float py, float h, float sc, float *u, float *v) { const float D = 1.5f; float o[3] = {p->c[0] - p->n[0] * h, p->c[1] - p->n[1] * h, p->c[2] + D - p->n[2] * h}, d[3] = {px, py, D}; float t = (o[0] * p->n[0] + o[1] * p->n[1] + o[2] * p->n[2]) / (d[0] * p->n[0] + d[1] * p->n[1] + d[2] * p->n[2]); if (t < .02f) { *u = -9; *v = -9; return; }
  float q[3] = {d[0] * t - o[0], d[1] * t - o[1], d[2] * t - o[2]}; *u = .5f + (q[0] * p->ex[0] + q[1] * p->ex[1] + q[2] * p->ex[2]) / sc; *v = .5f + (q[0] * p->ey[0] + q[1] * p->ey[1] + q[2] * p->ey[2]) / sc / ASP; }
static void loadw(int k) { if (WTk == k) return; free(WT); char s[600]; sprintf(s, "%s/%02d_w.u8", dir, k); WT = slurp(s, (size_t)SW * SH * NC, 1); WTk = k; }
static void fx_print(float n, int k, const float *sb) { need(k, 5); loadw(k); Plate *p = &P[k]; for (int i = 0; i < 256; i++) LG[i] = -logf((i + 1.f) / 256.f); float LP[3]; for (int i = 0; i < 3; i++) LP[i] = -logf((PAPER[i] + 1) / 256);
  float b = n / BEAT, tl = ss(0, 2.2f, b) * (1 - ss(7.4f, 9.8f, b)), dolly = ss(0, 2.2f, b) * (1 - ss(7.2f, 9.8f, b)), jolt = 0, sq[NC] = {0}, ht[NC] = {0}, on[NC] = {0}; static const float hb[NC] = {0, 2, 3, 4, 5, 6, 7};
  for (int i = 1; i < NC; i++) { float d = b - hb[i], f = (d + .75f) / .75f; ht[i] = d >= 0 ? 0 : (1.05f * (1 - inx(f)) + .0f); on[i] = ss(-1.05f, -.70f, d) ; sq[i] = d >= 0 ? .22f * expf(-d * 5) : 0; if (d >= 0) jolt += spring(d, 2.6f, 5.5f) * (.6f + .1f * i); if (d < -.75f) ht[i] = 1.05f + .20f * (-.75f - d) + .0f; }
  Pose ps = pose(-.66f * tl + .030f * jolt, .34f * tl * (1 - .55f * ss(2, 8, b)), -.16f * tl * (1 - .8f * ss(2, 8, b)), .0f, -.015f * tl + .010f * jolt, .40f * dolly + .02f * jolt);
  float bg = dolly; float blow = ss(0, 2, b);
  EACH { float *o = O + ((size_t)y * W + x) * 3, px = (x + .5f) / W - .5f, py = ((y + .5f) / H - .5f) * ASP, u, v, d[3] = {0, 0, 0}, c[3]; float r2 = px * px + py * py;
    hit(&ps, px, py, 0, 1, &u, &v); float ew = .0016f * (1 + 1.2f * dolly), in = ss(-ew, ew, u) * ss(1 + ew, 1 - ew, u) * ss(-ew, ew, v) * ss(1 + ew, 1 - ew, v); if (bg < .001f) in = 1;
    // 机の藍色と、紙の落とす影
    float su, sv; hit(&ps, px - .012f, py - .020f, -.03f, 1, &su, &sv); float sh = ss(-.05f, .04f, su) * ss(1.05f, .96f, su) * ss(-.07f, .05f, sv) * ss(1.07f, .95f, sv), vig = 1.15f - 1.1f * r2 + .05f * vn(px * 40, py * 300, 2); for (int i = 0; i < 3; i++) c[i] = INDIGO[i] * vig * (1 - .62f * sh);
    float t0 = .965f + .035f * vn(u * 900, v * 60, 5) + .02f * (vn(u * 60, v * 420, 6) - .5f) + .012f * (vn(u * 1500, v * 1000, 7) - .5f); float pc[3]; for (int i = 0; i < 3; i++) pc[i] = PAPER[i] * mix(1, t0, .8f);
    if (blow < 1 && in > 0) { // 前の絵の絵の具が、風に吹かれて紙から飛んでいく
      float nn = .42f * vn(u * 23 + v * 7, v * 15 - u * 5, 61) + .30f * vn(u * 71 - v * 19, v * 47 + u * 11, 62) + .28f * vn(u * 260, v * 170, 63), q = blow * 1.7f - .55f * (1 - u) - nn * .62f; q = clampf(q, 0, 1); float a[3]; samp(BA, (u - q * q * .26f) * W, (v + q * q * .10f * sinf(u * 30)) * H, a); for (int i = 0; i < 3; i++) pc[i] = mix(a[i], pc[i], ss(.05f, .75f, q)); }
    // 紙に落ちる版の影
    for (int i = 1; i < NC; i++) if (ht[i] > 0 && ht[i] < 1.1f && on[i] > 0 && in > 0) { float uu, vv; hit(&ps, px, py, 0, 1, &uu, &vv); uu -= ht[i] * .10f; vv -= ht[i] * .16f; float s2 = 0; if (uu > 0 && uu < 1 && vv > 0 && vv < 1) { const u8 *w = WT + ((size_t)(int)(vv * (SH - 1)) * SW + (int)(uu * (SW - 1))) * NC; s2 = w[i] / 255.f; } s2 *= .16f * (1 - ht[i]) * on[i]; for (int j = 0; j < 3; j++) pc[j] *= 1 - s2; }
    for (int i = 0; i < 3; i++) c[i] += (pc[i] - c[i]) * in;
    for (int i = 0; i < NC; i++) { float uu, vv, w = 0, dd[3] = {0, 0, 0}, a = i ? on[i] : ss(8.2f, 9.6f, b); if (a <= 0) continue; hit(&ps, px, py, i ? ht[i] : 0, 1 + sq[i] * .06f, &uu, &vv); if (uu < 0 || uu > 1 || vv < 0 || vv > 1) continue; if (i && ht[i] == 0 && in < 1) a *= in;
      int R1 = i && ht[i] > .06f ? 2 : 0; float st = ht[i] * 5.0f / PX; float tw = 0; for (int k1 = -R1; k1 <= R1; k1 += 2) for (int k2 = -R1; k2 <= R1; k2 += 2) { float X = clampf(uu * SW - .5f + k1 * st * .5f, 0, SW - 1.01f), Y = clampf(vv * SH - .5f + k2 * st * .5f, 0, SH - 1.01f); int xi = X, yi = Y; float fx = X - xi, fy = Y - yi; tw++;
        for (int j = 0; j < 4; j++) { int xx = xi + (j & 1), yy = yi + (j >> 1); float wq = ((j & 1) ? fx : 1 - fx) * ((j >> 1) ? fy : 1 - fy) * WT[((size_t)yy * SW + xx) * NC + i] / 255.f; const u8 *pp = p->small + ((size_t)yy * SW + xx) * 3; for (int l = 0; l < 3; l++) dd[l] += wq * (LG[pp[l]] - LP[l]); } }
      float gn = a * (1 + sq[i] * 1.3f) / tw; for (int l = 0; l < 3; l++) d[l] += dd[l] * gn; }
    for (int i = 0; i < 3; i++) o[i] = clampf(c[i] * expf(-d[i]), 0, 255); }
  // 打たれた瞬間に、紙のまわりへ舞う粉
  for (int i = 1; i < NC; i++) { float dt = b - hb[i]; if (dt < 0 || dt > 1.6f) continue; for (int j = 0; j < 90; j++) { float a = h1(j, i, 1) * 2 * PI, sp = .20f + .55f * h1(j, i, 2), rr = .30f + sp * outx(dt / 1.6f) * .55f, X = .5f + cosf(a) * rr * 1.15f, Y = .5f + sinf(a) * rr * .85f - .05f * dt; dot(X * W, Y * H, (1.2f + 3.2f * h1(j, i, 3)) * PX, 246, 232, 202, (1 - dt / 1.6f) * .75f, 1.5f * PX); } }
  float x9 = ss(9.7f, 10.2f, b); if (x9 > 0) for (size_t i = 0; i < (size_t)W * H * 3; i++) O[i] += (BB[i] - O[i]) * x9; }

// ───────── カメラの速い動きに、残像をつける ─────────
static float *TMP;
static void camblur(int row, int off) { const float *a = ROW(row - 1) + off, *b = ROW(row + 1) + off, *s = ROW(row) + off; if (a[K] != s[K] || b[K] != s[K]) return; float zl = logf(b[Z] / a[Z]) * .5f, dx = (b[CX] - a[CX]) * .5f, dy = (b[CY] - a[CY]) * .5f; float mv = (fabsf(zl) * .5f + (fabsf(dx) + fabsf(dy)) * s[Z]) * W; if (mv < 3.5f * PX) return; memcpy(TMP, O, sizeof(float) * W * H * 3);
  EACH { float px = x - W * .5f, py = y - H * .5f, vx = (px * zl - dx * s[Z] * W) * .62f, vy = (py * zl - dy * s[Z] * H) * .62f, l = hypotf(vx, vy); if (l < 1.2f) continue; int n = 3 + l / 5; if (n > 11) n = 11; float c[3] = {0, 0, 0}, q[3]; for (int i = 0; i < n; i++) { float t = (i + .5f) / n - .5f; samp(TMP, x + vx * t, y + vy * t, q); for (int j = 0; j < 3; j++) c[j] += q[j]; } float *o = O + ((size_t)y * W + x) * 3; for (int j = 0; j < 3; j++) o[j] = c[j] / n; } }

int main(int c, char **v) { FILE *f = fopen(v[1], "rb"); int hd[2]; if (!f || fread(hd, 4, 2, f) != 2 || hd[1] != COLS) { fprintf(stderr, "演出表の列の数が合いません(%d と %d)\n", f ? hd[1] : 0, COLS); return 6; } NR = hd[0]; R = malloc((size_t)NR * COLS * 4); if (fread(R, 4, (size_t)NR * COLS, f) != (size_t)NR * COLS) return 6; fclose(f);
  int from = atoi(v[2]), to = atoi(v[3]); dir = v[4]; size_t n3 = (size_t)W * H * 3; aiA = malloc((size_t)SW * SH * 3); aiB = malloc((size_t)SW * SH * 3); O = malloc(n3 * 4); BA = malloc(n3 * 4); BB = malloc(n3 * 4); TMP = malloc(n3 * 4); u8 *out = malloc(n3);
  aiBase = 1 << 30; for (int r = from; r <= to; r++) for (int i = 0; i < 2; i++) { const float *s = ROW(r) + i * SC_N; if (s[K] > 0 && s[WS] < 1 && (long)s[AI] < aiBase) aiBase = (long)s[AI]; }
  int stp = c > 5 ? atoi(v[5]) : 1;
  for (int r = from; r <= to; r += stp) { const float *g = ROW(r), *a = g, *b = g + SC_N; ROWG = g; int fx = g[G_FX]; float n = g[G_N];
    if (fx == 5) { need(1, 1); need(12, 1); Q12 = &P[12]; } 
    if (!fx) { scene(a, g, a[K], O, 0); geese(a); weather(a, g); sheet(g[G_SHEET], g[G_GT]); if (g[G_BLUR] > 0) camblur(r, 0); lid(g[G_LID]); }
    else if (fx == 5) { scene(b, g, 12, O, 1); weather(b, g); }
    else { float *t = O; if (fx == 2) { if (n < 2.1f * BEAT) { O = BA; scene(a, g, a[K], O, 0); BA = O; } if (n > 9.6f * BEAT) { O = BB; scene(b, g, b[K], O, 0); weather(b, g); BB = O; } O = t; fx_print(n, b[K], b); }
      else { O = BA; scene(a, g, b[K], O, 0); if (a[K] != 4) weather(a, g); BA = O; O = BB; scene(b, g, a[K], O, 0); if (b[K] == 1) weather(b, g); BB = O; O = t; if (fx == 1) fx_brush(n); if (fx == 3) fx_gate(n); if (fx == 4) fx_slash(n); } }
    for (size_t i = 0; i < n3; i++) out[i] = clampf(O[i] + .5f, 0, 255); if (fwrite(out, 1, n3, stdout) != n3) return 7; }
  return 0; }
