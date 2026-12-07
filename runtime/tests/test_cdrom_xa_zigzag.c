/* The CD controller's XA-ADPCM -> 44.1 kHz zigzag interpolator
 * (cdrom.c xa_zigzag_resample) against Beetle PSX.
 *
 * The reference below is Beetle PSX's resampler transcribed as written
 * (beetle-psx-libretro mednafen/psx/cdc.c: CDADPCMImpulse, PS_CDC_GetCDAudio,
 * PS_CDC_XA_ProcessSector's Freq, CDC_GetCDAudioSample): a doubled 32-entry
 * ring per channel, the 25-tap window at (pos + 32 - 25) & 0x1F, one 44.1 kHz
 * output per call while the sector buffer has samples left, the phase
 * advancing by Freq (6 = 37.8 kHz, 3 = 18.9 kHz) and one sample entering the
 * ring per wrap of 7. A new sector is loaded only once the previous one is
 * used up, as in Beetle's sector handler. */
#include <math.h>
#define main fifo_baseline_main
#include "test_cdrom_sector_fifo.c"
#undef main

static const int16_t beetle_impulse[7][25] = {
   {     0,    -5,    17,   -35,    70,   -23,   -68,   347,  -839,  2062, -4681, 15367, 21472, -5882,  2810, -1352,   635,  -235,    26,    43,   -35,    16,    -8,     2,     0,  }, /* 0 */
   {     0,    -2,    10,   -34,    65,   -84,    52,     9,  -266,  1024, -2680,  9036, 26516, -6016,  3021, -1571,   848,  -365,   107,    10,   -16,    17,    -8,     3,    -1,  }, /* 1 */
   {    -2,     0,     3,   -19,    60,   -75,   162,  -227,   306,   -67,  -615,  3229, 29883, -4532,  2488, -1471,   882,  -424,   166,   -27,     5,     6,    -8,     3,    -1,  }, /* 2 */
   {    -1,     3,    -2,    -5,    31,   -74,   179,  -402,   689,  -926,  1272, -1446, 31033, -1446,  1272,  -926,   689,  -402,   179,   -74,    31,    -5,    -2,     3,    -1,  }, /* 3 */
   {    -1,     3,    -8,     6,     5,   -27,   166,  -424,   882, -1471,  2488, -4532, 29883,  3229,  -615,   -67,   306,  -227,   162,   -75,    60,   -19,     3,     0,    -2,  }, /* 4 */
   {    -1,     3,    -8,    17,   -16,    10,   107,  -365,   848, -1571,  3021, -6016, 26516,  9036, -2680,  1024,  -266,     9,    52,   -84,    65,   -34,    10,    -2,     0,  }, /* 5 */
   {     0,     2,    -8,    16,   -35,    43,    26,  -235,   635, -1352,  2810, -5882, 21472, 15367, -4681,  2062,  -839,   347,   -68,   -23,    70,   -35,    17,    -5,     0,  }, /* 6 */
};

typedef struct BeetleXA {
    int16_t resamp_buf[2][32 * 2];
    unsigned cur_phase, cur_pos;
    int16_t samples[2][XA_NATIVE_FRAMES];
    unsigned size, read_pos, freq;
} BeetleXA;

static void beetle_read_audio_buffer(BeetleXA *b, int32_t s[2]) {
    s[0] = b->samples[0][b->read_pos];
    s[1] = b->samples[1][b->read_pos];
    b->read_pos++;
}

/* PS_CDC_GetCDAudio, fractional-rate branch, without the volume matrix
 * (cdrom.c applies that separately, after the filter, as Beetle does). */
static void beetle_get_cd_audio(BeetleXA *b, int32_t samples[2], unsigned freq) {
    for (unsigned i = 0; i < 2; i++) {
        const int16_t *imp = beetle_impulse[b->cur_phase];
        int16_t *wf = &b->resamp_buf[i][(b->cur_pos + 32 - 25) & 0x1F];
        int32_t acc = 0;
        for (unsigned s = 0; s < 25; s++)
            acc += imp[s] * wf[s];
        acc >>= 15;
        if (acc < -32768) acc = -32768;
        else if (acc > 32767) acc = 32767;
        samples[i] = acc;
    }
    b->cur_phase += freq;
    if (b->cur_phase >= 7) {
        int32_t raw[2] = { 0, 0 };
        b->cur_phase -= 7;
        beetle_read_audio_buffer(b, raw);
        for (unsigned i = 0; i < 2; i++)
            b->resamp_buf[i][b->cur_pos + 0] =
                b->resamp_buf[i][b->cur_pos + 32] = (int16_t)raw[i];
        b->cur_pos = (b->cur_pos + 1) & 0x1F;
    }
}

/* Load one decoded sector (interleaved stereo; mono is duplicated, as Beetle
 * writes the same sample to both channels) and drain it at 44.1 kHz. */
static int beetle_sector(BeetleXA *b, const int16_t *native, int frames,
                         unsigned freq, int16_t *out) {
    CHECK(!(b->read_pos < b->size));
    for (int k = 0; k < frames; k++) {
        b->samples[0][k] = native[k * 2 + 0];
        b->samples[1][k] = native[k * 2 + 1];
    }
    b->read_pos = 0;
    b->size = (unsigned)frames;
    b->freq = freq;
    int n = 0;
    while (b->read_pos < b->size) {
        int32_t s[2];
        beetle_get_cd_audio(b, s, b->freq);
        out[n * 2 + 0] = (int16_t)s[0];
        out[n * 2 + 1] = (int16_t)s[1];
        n++;
    }
    return n;
}

static uint32_t lcg_state = 12345u;
static int16_t lcg16(void) {
    lcg_state = lcg_state * 1664525u + 1013904223u;
    return (int16_t)(lcg_state >> 16);
}

/* Full-scale noise (exercises saturation), a swept sine and silence, per
 * sector, so every phase meets every kind of history. */
static void fill_sector(int16_t *native, int frames, int mono, int kind, int sector) {
    for (int k = 0; k < frames; k++) {
        int16_t l, r;
        if (kind == 0) {
            l = lcg16(); r = lcg16();
        } else if (kind == 1) {
            double t = (double)(sector * frames + k);
            double f = 0.002 + 0.0003 * sector;
            l = (int16_t)(32767.0 * sin(t * f * 6.283185307179586));
            r = (int16_t)(-24000.0 * sin(t * f * 1.7 * 6.283185307179586));
        } else {
            l = r = 0;
        }
        if (mono) r = l;
        native[k * 2 + 0] = l;
        native[k * 2 + 1] = r;
    }
}

static void zigzag_matches_beetle(int mono, int step, int expect_frames) {
    static BeetleXA ref;
    static int16_t native[XA_NATIVE_FRAMES * 2];
    static int16_t got[XA_MAX_44100_FRAMES * 2], want[XA_MAX_44100_FRAMES * 2];
    const int frames = mono ? XA_NATIVE_FRAMES : XA_NATIVE_FRAMES / 2;
    memset(&ref, 0, sizeof ref);
    xa_reset_decode();
    for (int sector = 0; sector < 48; sector++) {
        fill_sector(native, frames, mono, sector % 3, sector);
        int n = xa_zigzag_resample(native, frames, step, got, XA_MAX_44100_FRAMES);
        int m = beetle_sector(&ref, native, frames, (unsigned)step, want);
        CHECK(n == expect_frames && m == expect_frames);
        CHECK(!memcmp(got, want, (size_t)n * 2 * sizeof got[0]));
        CHECK(xa_resamp_phase == 0 && xa_resamp_phase == ref.cur_phase);
        CHECK(xa_resamp_pos == ref.cur_pos);
    }
}

/* The ring and phase are part of the snapshot: a load resumes the filter
 * bit-exactly, an older CDF6 state restarts it from silence, and an
 * impossible phase or ring position is rejected. */
static void zigzag_snapshot(void) {
    static int16_t native[XA_NATIVE_FRAMES * 2];
    static int16_t a[XA_MAX_44100_FRAMES * 2], b[XA_MAX_44100_FRAMES * 2];
    const int frames = XA_NATIVE_FRAMES / 2;
    setup();
    xa_reset_decode();
    for (int sector = 0; sector < 3; sector++) {
        fill_sector(native, frames, 0, 1, sector);
        (void)xa_zigzag_resample(native, frames, 6, a, XA_MAX_44100_FRAMES);
    }
    /* Leave the filter mid-cycle so pos and phase are not trivially zero. */
    (void)xa_zigzag_resample(native, 5, 6, a, 5);
    CHECK(xa_resamp_phase != 0 && xa_resamp_pos != 0);
    const uint32_t size = cdrom_snapshot_bytes();
    uint8_t *wire = malloc(size);
    CHECK(wire);
    cdrom_snapshot_write(wire);
    fill_sector(native, frames, 0, 0, 9);
    int na = xa_zigzag_resample(native, frames, 6, a, XA_MAX_44100_FRAMES);
    xa_resamp_reset();
    CHECK(cdrom_snapshot_read(wire, size));
    int nb = xa_zigzag_resample(native, frames, 6, b, XA_MAX_44100_FRAMES);
    CHECK(na == nb && !memcmp(a, b, (size_t)na * 2 * sizeof a[0]));

    /* CDF6 state: loads, and the filter restarts from silence. */
    CHECK(cdrom_snapshot_read(wire, size));
    CHECK(cdrom_snapshot_validate(wire, size - CDROM_SNAP_CDF7_BYTES));
    CHECK(cdrom_snapshot_read(wire, size - CDROM_SNAP_CDF7_BYTES));
    CHECK(xa_resamp_phase == 0 && xa_resamp_pos == 0);
    for (int ch = 0; ch < 2; ch++)
        for (int k = 0; k < 32; k++)
            CHECK(xa_resamp_ring[ch][k] == 0);

    /* Phase 7 and ring slot 32 do not exist. */
    wire[size - 1] = 7;
    CHECK(!cdrom_snapshot_validate(wire, size));
    wire[size - 1] = 6;
    CHECK(cdrom_snapshot_validate(wire, size));
    wire[size - 2] = 32;
    CHECK(!cdrom_snapshot_validate(wire, size));
    free(wire);
}

int main(void) {
    /* Per-sector output counts: 37.8 kHz stereo/mono, 18.9 kHz stereo/mono. */
    zigzag_matches_beetle(0, 6, 2352);
    zigzag_matches_beetle(1, 6, 4704);
    zigzag_matches_beetle(0, 3, 4704);
    zigzag_matches_beetle(1, 3, 9408);
    for (int p = 0; p < 7; p++)
        for (int s = 0; s < 25; s++)
            CHECK(xa_zigzag_table[p][s] == beetle_impulse[p][s]);
    zigzag_snapshot();
    printf("cdrom_xa_zigzag_test: PASS\n");
    return 0;
}
