"""Compile the production SeekL/SeekP command and completion against a synthetic drive.

No retail media required. Arguments: a C compiler and a private output folder.

Mednafen PS_CDC::Command_SeekL/SeekP write the INT3 status before the drive
enters the seeking state, so the acknowledge reports the drive as it was. The
seek then ends in DS_STANDBY (StatusAfterSeek), and MakeStatus reports READ
(0x20) only in DS_READING and PLAY (0x80) only in DS_PLAYING, so the INT2
status is motor only (0x02). Status read while the seek is in flight is
motor + SEEK (0x42).
"""
from pathlib import Path
import subprocess, sys

source = (Path(__file__).parents[1] / 'src/cdrom.c').read_text(encoding='utf-8')


def between(start_marker, end_marker):
    start = source.index(start_marker)
    return source[start:source.index(end_marker, start)]


command = between('    case 0x15: /* SeekL (data-mode seek', '\n    case 0x1A: /* GetID */')
complete = between('    case 0x15: /* SeekL complete */', '\n    case 0x1A: { /* GetID result */')

harness = r'''
#include <stdint.h>
#include <stdio.h>
#define CDSTAT_ERROR   0x01
#define CDSTAT_MOTOR   0x02
#define CDSTAT_SEEKERR 0x04
#define CDSTAT_READ    0x20
#define CDSTAT_SEEK    0x40
#define CDSTAT_PLAY    0x80
#define CDIRQ_COMPLETE 2
#define CDIRQ_ACK      3
#define CDIRQ_ERROR    5
#define GETLOCL_NO_HEADER 0xFFu
static uint8_t stat_reg, read_min, read_sec, read_sect, seek_min, seek_sec, seek_sect;
static uint8_t last_sector_have_raw;
static int setloc_seek_far, setloc_pending, disc = 1;
static uint32_t s_stream_generation;
static uint64_t s_cd_probe_seek_count, s_cd_probe_seek_cycles;
static uint8_t responses[8]; static int nresp, last_irq, armed_cmd, stops;
static int has_disc(void) { return disc; }
static void response_push(uint8_t v) { responses[nresp++ & 7] = v; }
static void set_irq(int t) { last_irq = t; }
static void fire_cdrom_irq(void) {}
static void stop_read_stream(void) { stops++; }
static void xa_reset_decode(void) {}
static void spu_cd_audio_reset(void) {}
static void stop_cdda_playback(void) {}
static int seek_complete_delay_cycles(void) { return 1000; }
static void pending_arm(uint8_t c, int lat, int phase) { (void)lat; (void)phase; armed_cmd = c; }
static void command(uint8_t cmd) {
  switch (cmd) {
''' + command + r'''
  }
}
static void completion(uint8_t cmd) {
  switch (cmd) {
''' + complete + r'''
  }
}
int main(void) {
  /* Drive state before the seek: standby, reading (with or without a stale
   * SEEK bit), playing. */
  static const uint8_t before[] = { 0x02, 0x22, 0x62, 0x82, 0x42 };
  int bad = 0;
  for (int c = 0x15; c <= 0x16; ++c) {
    for (unsigned i = 0; i < sizeof before; ++i) {
      stat_reg = before[i]; nresp = 0; armed_cmd = 0;
      command((uint8_t)c);
      int ok = nresp == 1 && responses[0] == before[i] && last_irq == CDIRQ_ACK &&
               armed_cmd == c && stat_reg == 0x42;
      if (!ok && !bad++)
        printf("FAIL: cmd %02X from %02X: ack %02X (want %02X) during-seek %02X (want 42)\n",
               c, before[i], responses[0], before[i], stat_reg);
      nresp = 0;
      completion((uint8_t)c);
      ok = nresp == 1 && responses[0] == 0x02 && stat_reg == 0x02 &&
           last_irq == CDIRQ_COMPLETE && last_sector_have_raw == GETLOCL_NO_HEADER;
      if (!ok && !bad++)
        printf("FAIL: cmd %02X complete from %02X: INT2 status %02X (want 02)\n",
               c, before[i], responses[0]);
    }
  }
  /* No disc: INT5 with the seek-error bit, no seek armed. */
  disc = 0; stat_reg = 0x02; nresp = 0; armed_cmd = 0;
  command(0x16);
  if (!(last_irq == CDIRQ_ERROR && responses[0] == (0x02 | CDSTAT_ERROR | CDSTAT_SEEKERR) &&
        armed_cmd == 0)) { if (!bad++) puts("FAIL: no-disc seek"); }
  if (bad) { printf("%d cases failed\n", bad); return 1; }
  puts("PASS: SeekL/SeekP ack the prior status, report 0x42 while seeking, complete with 0x02");
  return 0;
}
'''
out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
fixture = out / 'seek_status_fixture.c'
fixture.write_text(harness, encoding='utf-8')
exe = out / 'seek_status_fixture.exe'
subprocess.run([sys.argv[1], '-std=c11', '-Wall', '-Wextra', '-Werror', '-Wno-unused-function',
                str(fixture), '-o', str(exe)], check=True)
sys.exit(subprocess.run([str(exe)]).returncode)
