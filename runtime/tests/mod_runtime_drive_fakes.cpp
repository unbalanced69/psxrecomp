/* Drive-side stand-ins for tests that link mod_runtime.cpp without the CD-ROM
 * controller: no XA stream plays, captions have no window, and the disc
 * roster is whatever a test sets (empty = a single disc image). */
#include "mod_runtime_drive_fakes.h"

#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace {
std::vector<std::string>& roster() {
    static std::vector<std::string> paths;
    return paths;
}
}  // namespace

void mod_test_set_disc_roster(std::vector<std::string> paths) { roster() = std::move(paths); }

extern "C" int cdrom_get_xa_played(int*, int*, int*, uint64_t*) { return 0; }
extern "C" void cdrom_set_xa_pcm_hook(int (*)(uint32_t, uint8_t, uint8_t, uint8_t, int,
                                              const int16_t*, int, int16_t*, int)) {}
extern "C" void host_osd_set_caption(const char*) {}
extern "C" int cdrom_disc_roster_count(void) { return (int)roster().size(); }
extern "C" const char* cdrom_disc_roster_path(int index_1based) {
    return index_1based >= 1 && index_1based <= (int)roster().size()
        ? roster()[size_t(index_1based - 1)].c_str() : nullptr;
}
