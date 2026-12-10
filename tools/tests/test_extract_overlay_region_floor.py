#!/usr/bin/env python3
"""extract_generic splits PS-X EXE images at the floor the runtime uses.

The runtime treats RAM from `[runtime] overlay_region_floor` up as overlay
region (runtime/src/main.cpp). The extractor used to split every secondary
executable at the boot EXE's text end regardless. For a title whose level
executables all load over the boot text (Bubsy 3D: twenty LoadExec'd images
at 0x80010000) that cut each image in two, and where a branch was the last
word below the cut its delay slot fell into the other half, so the recompiler
refused the image ("mandatory delay slot ... is outside the input image").

Build/run: ctest -R extract_overlay_region_floor
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'aot_overlay_spike'))
sys.path.insert(0, os.path.join(HERE, '..'))
import extract_generic as eg  # noqa: E402

GAME = {'load_address': '0x80010000', 'text_size': '0x00078800'}


class OverlayRegionFloor(unittest.TestCase):
    def test_default_is_boot_text_end(self):
        self.assertEqual(eg.overlay_region_floor({'game': GAME}), 0x00088800)

    def test_runtime_floor_lowers_it(self):
        doc = {'game': GAME, 'runtime': {'overlay_region_floor': '0x10000'}}
        self.assertEqual(eg.overlay_region_floor(doc), 0x00010000)

    def test_integer_and_kseg0_values(self):
        doc = {'game': GAME, 'runtime': {'overlay_region_floor': 0x80040000}}
        self.assertEqual(eg.overlay_region_floor(doc), 0x00040000)

    def test_kernel_window_is_refused_like_the_runtime(self):
        doc = {'game': GAME, 'runtime': {'overlay_region_floor': '0x8000'}}
        self.assertEqual(eg.overlay_region_floor(doc), 0x00088800)


if __name__ == '__main__':
    unittest.main()
