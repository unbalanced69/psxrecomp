"""Compile the production CD-DA-under-read branch against a synthetic drive.

No retail media required. Arguments: a C compiler and a private output folder.

While the drive is Reading (ReadN/ReadS), a sector whose subchannel Q says
audio never reaches the data FIFO and never raises INT1. With Setmode.CDDA it
plays through the CD audio path; without it the drive skips it. Data-track
sectors keep the data path in every mode. References: Mednafen
PS_CDC::HandlePlayRead and DuckStation CDROM::DoSectorRead.
"""
from pathlib import Path
import subprocess, sys

source = (Path(__file__).parents[1] / 'src/cdrom.c').read_text(encoding='utf-8')


def between(start_marker, end_marker):
    start = source.index(start_marker)
    return source[start:source.index(end_marker, start)]


helpers = between('static int read_lba_is_cdda(int lba) {',
                  '\nstatic int read_sector_at_with_raw(')
branch_start = '    if (read_lba_is_cdda(lba)) {'
branch = between(branch_start, '\n    delivery = classify_raw_sector(raw_data, have_raw);')

harness = r'''
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define CDDA_SECTOR_FRAMES 588
#define RAW_SECTOR_SIZE 2352
#define SECTOR_BUFFER_SIZE 2340
#define CDROM_SKIP_CDDA_READ_PLAYED 2
#define CDROM_SKIP_CDDA_READ_IGNORED 3
typedef struct { uint8_t raw_mode, skip_reason; } CDROMSectorDelivery;
static void *iso_handle = (void*)1;
static uint8_t mode_reg, cd_muted, last_sector_buffer[SECTOR_BUFFER_SIZE];
static uint8_t last_sector_have_raw, last_sector_raw_mode, last_sector_mode;
static uint8_t last_sector_xa_file, last_sector_xa_channel, last_sector_xa_submode, last_sector_xa_coding;
static int last_sector_lba, last_sector_size, landed, history_reason = -1;
static uint32_t last_sector_frame, s_frame_count;
static uint64_t cdda_sectors_played;
static int pushed_frames, pushes, data_track = 1, iso_reads;
static int16_t pushed[CDDA_SECTOR_FRAMES * 2];
/* Track 1 data at 0..99, tracks 2 and 3 audio (pregaps at 100 and 300). */
static int cdda_track_for_lba(uint32_t lba) { return lba < 100 ? 1 : lba < 300 ? 2 : 3; }
static int iso_cdda_track_is_audio(void *p, int t) { (void)p; return t != data_track; }
static int iso_read_cdda_sector(void *p, uint32_t lba, uint8_t *b, int n) {
  (void)p; iso_reads++; for (int i = 0; i < n; ++i) b[i] = (uint8_t)(i + lba); return 1;
}
static void cd_apply_decode_volume(int16_t *s, int f) { (void)s; (void)f; }
static void spu_cd_audio_push(const int16_t *s, int f) {
  pushes++; pushed_frames += f; memcpy(pushed, s, sizeof(pushed));
}
static void read_seek_landed(void) { landed++; }
static void record_sector_history(int lba, int size, uint8_t mode, int have_raw,
                                  const uint8_t *b, const CDROMSectorDelivery *d) {
  (void)lba; (void)size; (void)mode; (void)have_raw; (void)b; history_reason = d->skip_reason;
}
static void trace_cdrom(uint8_t k, uint32_t a, uint32_t v, uint8_t w) { (void)k; (void)a; (void)v; (void)w; }
''' + helpers + r'''
/* Returns 2 when the branch was not taken (the data path would run). */
static int run(int lba, int have_raw, uint8_t *raw_data) {
  CDROMSectorDelivery delivery;
  (void)delivery;
''' + branch + r'''
  return 2;
}
int main(void) {
  int bad = 0;
  uint8_t raw[RAW_SECTOR_SIZE];
  for (int mode = 0; mode < 256; ++mode) {
    for (int lba = 0; lba < 400; lba += 7) {
      int audio = lba >= 100;
      for (int muted = 0; muted < 2; ++muted) {
        mode_reg = (uint8_t)mode; cd_muted = (uint8_t)muted;
        pushes = pushed_frames = iso_reads = landed = 0; history_reason = -1;
        for (int i = 0; i < RAW_SECTOR_SIZE; ++i) raw[i] = (uint8_t)(i * 3 + lba);
        int r = run(lba, 1, raw);
        int ok;
        if (!audio) {
          ok = r == 2 && pushes == 0 && landed == 0;
        } else if (mode & 1) {
          int16_t want0 = muted ? 0 : (int16_t)(uint16_t)(raw[0] | (raw[1] << 8));
          int16_t want_last = muted ? 0 : (int16_t)(uint16_t)(raw[2350] | (raw[2351] << 8));
          ok = r == 0 && pushes == 1 && pushed_frames == CDDA_SECTOR_FRAMES &&
               pushed[0] == want0 && pushed[CDDA_SECTOR_FRAMES * 2 - 1] == want_last &&
               history_reason == CDROM_SKIP_CDDA_READ_PLAYED && landed == 1 &&
               last_sector_lba == lba && iso_reads == 0;
        } else {
          ok = r == 0 && pushes == 0 && history_reason == CDROM_SKIP_CDDA_READ_IGNORED &&
               landed == 1 && last_sector_lba == lba;
        }
        if (!ok && !bad++)
          printf("FAIL: lba %d mode %02X muted %d: r=%d pushes=%d frames=%d reason=%d landed=%d\n",
                 lba, mode, muted, r, pushes, pushed_frames, history_reason, landed);
      }
    }
  }
  /* No raw bytes supplied: CDDA mode reads the sector from the image. */
  mode_reg = 1; cd_muted = 0; pushes = iso_reads = 0;
  memset(raw, 0, sizeof raw);
  if (!(run(150, 0, raw) == 0 && pushes == 1 && iso_reads == 1)) {
    if (!bad++) puts("FAIL: CDDA read without raw bytes did not read the image");
  }
  /* Audio-only image (no data track): every sector is CD-DA. */
  data_track = 0; mode_reg = 1; pushes = 0;
  if (!(run(5, 1, raw) == 0 && pushes == 1)) { if (!bad++) puts("FAIL: audio track 1 not played"); }
  /* No disc: never CD-DA. */
  iso_handle = 0;
  if (run(150, 1, raw) != 2) { if (!bad++) puts("FAIL: no disc treated as CD-DA"); }
  if (bad) { printf("%d cases failed\n", bad); return 1; }
  puts("PASS: CD-DA sectors under ReadN/ReadS play with Setmode.CDDA, skip without it, never reach data");
  return 0;
}
'''
out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
fixture = out / 'cdda_under_read_fixture.c'
fixture.write_text(harness, encoding='utf-8')
exe = out / 'cdda_under_read_fixture.exe'
subprocess.run([sys.argv[1], '-std=c11', '-Wall', '-Wextra', '-Werror', '-Wno-unused-function',
                str(fixture), '-o', str(exe)], check=True)
sys.exit(subprocess.run([str(exe)]).returncode)
