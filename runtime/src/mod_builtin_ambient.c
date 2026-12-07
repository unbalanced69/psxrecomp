/*
 * Framework-owned ambient-margin presentation mod.
 *
 * Many PS1 pictures are fixed 4:3 images (pre-rendered scenes, MDEC stills,
 * movies) with nothing beyond their edges, so a wide or ultrawide window can
 * only pillarbox them. This plugin asks the OpenGL presenter to fill the bars
 * with a blurred, dimmed copy of the current picture instead of black. The
 * game image itself is untouched.
 */
#include "mod_plugins.h"

#include <string.h>

#define AMBIENT_PACKAGE "psx.presentation.ambient"
#define AMBIENT_FEATURE "ambient"

static void builtin_ambient_activate(void) {
    char level[16] = "";
    if (!psx_mod_option_value(AMBIENT_PACKAGE, AMBIENT_FEATURE, "brightness",
                              level, sizeof level) || !level[0])
        strcpy(level, "medium");
    int percent = 35;
    if (strcmp(level, "dim") == 0) percent = 20;
    else if (strcmp(level, "bright") == 0) percent = 55;
    (void)psx_mod_set_ambient_margins(percent);
}

PSX_MOD_CONSTRUCTOR(psx_register_builtin_ambient_plugin) {
    (void)psx_mod_register_activation_plugin("psx.ambient",
                                             builtin_ambient_activate);
}
