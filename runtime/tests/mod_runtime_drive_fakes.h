/* See mod_runtime_drive_fakes.cpp. */
#ifndef MOD_RUNTIME_DRIVE_FAKES_H
#define MOD_RUNTIME_DRIVE_FAKES_H

#include <string>
#include <vector>

/* The multi-disc roster cdrom_disc_roster_count/_path report; empty = one image. */
void mod_test_set_disc_roster(std::vector<std::string> paths);

#endif
