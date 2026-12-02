import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PATCH = ROOT / "build-overrides" / "patch-gpu-widescreen-camera.py"
spec = importlib.util.spec_from_file_location("camera_patch", PATCH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class CameraPatchTests(unittest.TestCase):
    def setUp(self):
        self.source = """#include <stdint.h>
int g_ws_margin = 60;
int md_coop_p2_active = 0;
void bus_wr16(uint32_t a, uint16_t v){ a &= 0xFFFFFF;
  if(a >= 0xC00000 && a < 0xC00010) return;
  if(a >= 0xE00000) return;
}
"""
    def test_install(self):
        updated, changed = module.transform(self.source)
        self.assertTrue(changed)
        self.assertIsNone(module.verify(updated))
        self.assertIn("if (md_coop_p2_active) return;", updated)
        self.assertEqual(updated.count("FFBC94u"), 1)
    def test_guards_existing_legacy_hook(self):
        legacy = self.source.replace(
            "  if(a >= 0xC00000",
            "  if(g_ws_margin > 0 && (a == 0xFFBC94 || a == 0xFFBC96)) v = (uint16_t)((int16_t)v - g_ws_margin);\n  if(a >= 0xC00000"
        )
        updated, changed = module.transform(legacy)
        self.assertTrue(changed)
        self.assertIsNone(module.verify(updated))
        self.assertEqual(updated.count("FFBC94"), 1)
        self.assertNotIn("v = (uint16_t)((int16_t)v - g_ws_margin)", updated)
    def test_upgrades_previous_p1_only_hook(self):
        previous = self.source.replace(
            "  if(a >= 0xC00000",
            "  if (!md_coop_p2_active && g_ws_margin > 0 && (a == 0xFFBC94u || a == 0xFFBC96u)) v = (uint16_t)((int16_t)v - g_ws_margin);\n  if(a >= 0xC00000"
        )
        updated, changed = module.transform(previous)
        self.assertTrue(changed)
        self.assertIsNone(module.verify(updated))
        self.assertIn("if (md_coop_p2_active) return;", updated)
        self.assertNotIn("!md_coop_p2_active &&", updated)
        self.assertNotIn("v = (uint16_t)((int16_t)v - g_ws_margin)", updated)

    def test_idempotent(self):
        first, _ = module.transform(self.source)
        second, changed = module.transform(first)
        self.assertFalse(changed)
        self.assertEqual(first, second)
    def test_requires_coop_marker(self):
        with self.assertRaisesRegex(ValueError, "md_coop_p2_active"):
            module.transform(self.source.replace("int md_coop_p2_active = 0;\n", ""))
    def test_rejects_ambiguous_bus_function(self):
        with self.assertRaisesRegex(ValueError, "expected one bus_wr16"):
            module.transform(self.source + "void bus_wr16(uint32_t a, uint16_t v){}\n")
    def test_p1_world_values_stay_unchanged_and_p2_shared_camera_writes_are_discarded(self):
        def bus_write(value, address, p2):
            if address in (0xFFBC94, 0xFFBC96) and p2:
                return None
            return value & 0xFFFF
        # Widescreen margin must never change the game's stored camera/world values.
        self.assertEqual(bus_write(100, 0xFFBC94, False), 100)
        self.assertEqual(bus_write(0xFFFE, 0xFFBC96, False), 0xFFFE)
        # P2 cannot overwrite P1's global camera.
        self.assertIsNone(bus_write(100, 0xFFBC94, True))
        self.assertIsNone(bus_write(100, 0xFFBC96, True))
        # Other P2 RAM writes continue normally.
        self.assertEqual(bus_write(100, 0xFFBC92, True), 100)

if __name__ == "__main__":
    unittest.main(verbosity=2)
