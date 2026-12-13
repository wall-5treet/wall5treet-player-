/* Wall5Treet Player audio and video effects. GPL-3.0. (c) 2026 Kayiira Tonny */
#include <math.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API
#endif
typedef struct { double b0, b1, b2, a1, a2, z1[2], z2[2]; } biquad;
static const double FREQ[10] = {60, 170, 310, 600, 1000, 3000, 6000, 12000, 14000, 16000};
static biquad band[11];
static int used[11], night, mono;
static float pre = 1, vol = 1, width = 1, envelope = 0;

static void peak(int i, double f, double db, double rate) {
    double A = pow(10, db / 40), w = 2 * M_PI * f / rate, al = sin(w) / (2 * 1.41), a0 = 1 + al / A;
    biquad *q = &band[i];
    used[i] = fabs(db) > 0.05 && f < rate / 2;
    q->b0 = (1 + al * A) / a0; q->b1 = -2 * cos(w) / a0; q->b2 = (1 - al * A) / a0;
    q->a1 = -2 * cos(w) / a0; q->a2 = (1 - al / A) / a0;
}
API void audio_reset(void) { for (int i = 0; i < 11; i++) { memset(band[i].z1, 0, 16); memset(band[i].z2, 0, 16); } envelope = 0; }
API void audio_config(const float *gains, float preamp_db, float volume, int night_mode, int voices, int to_mono, float stereo_width, float rate) {
    for (int i = 0; i < 10; i++) peak(i, FREQ[i], gains[i], rate);
    peak(10, 2500, voices ? 7 : 0, rate);
    pre = pow(10, preamp_db / 20); vol = volume; night = night_mode; mono = to_mono; width = stereo_width;
}
/* stereo interleaved 32-bit float, changed in place */
API void audio_process(float *d, int frames) {
    for (int n = 0; n < frames; n++) {
        float s[2] = {d[2 * n] * pre, d[2 * n + 1] * pre};
        for (int c = 0; c < 2; c++) for (int i = 0; i < 11; i++) if (used[i]) {
            biquad *q = &band[i]; double x = s[c], y = q->b0 * x + q->z1[c];
            q->z1[c] = q->b1 * x - q->a1 * y + q->z2[c]; q->z2[c] = q->b2 * x - q->a2 * y; s[c] = (float)y;
        }
        float mid = (s[0] + s[1]) / 2, side = (s[0] - s[1]) / 2 * (mono ? 0 : width);
        s[0] = mid + side; s[1] = mid - side;
        if (night) {   /* level out loud and quiet parts */
            float level = fmaxf(fabsf(s[0]), fabsf(s[1]));
            envelope += (level - envelope) * (level > envelope ? 0.01f : 0.0002f);
            float g = 2.5f * (envelope > 0.08f ? powf(0.08f / envelope, 0.75f) : 1.0f);
            s[0] *= g; s[1] *= g;
        }
        for (int c = 0; c < 2; c++) {
            float v = s[c] * vol, a = fabsf(v);
            if (a > 0.9f) v = copysignf(0.9f + 0.1f * tanhf((a - 0.9f) / 0.1f), v);   /* soft limit */
            d[2 * n + c] = v;
        }
    }
}
static uint8_t clip(int v) { return v < 0 ? 0 : v > 255 ? 255 : v; }
/* 32-bit BGRA picture, changed in place */
API void video_process(uint8_t *px, int w, int h, int stride, int brightness, int contrast, int saturation, int hue,
                       int gamma, int sharpen, int gray, int sepia, int invert, int mirror, int flip) {
    uint8_t lut[256];
    for (int i = 0; i < 256; i++) {
        double v = pow(i / 255.0, 100.0 / gamma);
        v = (v - 0.5) * (100 + contrast) / 100.0 + 0.5 + brightness / 200.0;
        lut[i] = clip((int)lround((invert ? 1 - v : v) * 255));
    }
    /* saturation and hue as one colour matrix in YIQ space, fixed point */
    double s = gray ? 0 : (100 + saturation) / 100.0, a = hue * M_PI / 180, cs = cos(a) * s, sn = sin(a) * s;
    static const double to[3][3] = {{.299, .587, .114}, {.596, -.274, -.322}, {.211, -.523, .312}};
    static const double from[3][3] = {{1, .956, .621}, {1, -.272, -.647}, {1, -1.106, 1.703}};
    double turn[3][3] = {{1, 0, 0}, {0, cs, -sn}, {0, sn, cs}};
    int m[3][3], colour = gray || saturation || hue;
    for (int r = 0; r < 3; r++) for (int c = 0; c < 3; c++) {
        double t = 0;
        for (int i = 0; i < 3; i++) for (int j = 0; j < 3; j++) t += from[r][i] * turn[i][j] * to[j][c];
        m[r][c] = (int)lround(t * 1024);
    }
    for (int y = 0; y < h; y++) {
        uint8_t *p = px + (size_t)y * stride;
        for (int x = 0; x < w; x++, p += 4) {
            int b = lut[p[0]], g = lut[p[1]], r = lut[p[2]];
            if (colour) {
                int R = (m[0][0] * r + m[0][1] * g + m[0][2] * b) >> 10, G = (m[1][0] * r + m[1][1] * g + m[1][2] * b) >> 10;
                b = clip((m[2][0] * r + m[2][1] * g + m[2][2] * b) >> 10); r = clip(R); g = clip(G);
            }
            if (sepia) {
                int R = (402 * r + 787 * g + 194 * b) >> 10, G = (357 * r + 702 * g + 172 * b) >> 10, B = (279 * r + 547 * g + 134 * b) >> 10;
                r = clip(R); g = clip(G); b = clip(B);
            }
            p[0] = b; p[1] = g; p[2] = r;
        }
        if (mirror) { uint32_t *row = (uint32_t *)(px + (size_t)y * stride); for (int i = 0, j = w - 1; i < j; i++, j--) { uint32_t t = row[i]; row[i] = row[j]; row[j] = t; } }
    }
    if (flip) {
        uint8_t *t = malloc(w * 4);
        for (int i = 0, j = h - 1; t && i < j; i++, j--) {
            memcpy(t, px + (size_t)i * stride, w * 4); memcpy(px + (size_t)i * stride, px + (size_t)j * stride, w * 4); memcpy(px + (size_t)j * stride, t, w * 4);
        }
        free(t);
    }
    if (sharpen) {
        uint8_t *prev = malloc(w * 4), *cur = malloc(w * 4);
        if (prev && cur) {
            memcpy(prev, px, w * 4);
            for (int y = 1; y < h - 1; y++) {
                uint8_t *p = px + (size_t)y * stride;
                memcpy(cur, p, w * 4);
                for (int i = 4; i < (w - 1) * 4; i++) if ((i & 3) != 3)
                    p[i] = clip(cur[i] + (4 * cur[i] - prev[i] - p[i + stride] - cur[i - 4] - cur[i + 4]) * sharpen / 200);
                memcpy(prev, cur, w * 4);
            }
        }
        free(prev); free(cur);
    }
}
