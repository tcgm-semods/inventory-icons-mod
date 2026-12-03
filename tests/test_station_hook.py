import unittest

import helpers

helpers.load_package()

import pygame  # noqa: E402

from inventory_icons import classify, iconlib, station_hook  # noqa: E402
from test_inventory_icons import FakeFont  # noqa: E402

E, H = classify.BLIP_EQUIPPED, classify.BLIP_HOLD


def setUpModule():
    pygame.init()
    pygame.display.set_mode((16, 16))


class Host:
    def __init__(self, rows):
        self._ps_storage_rows_cache = rows
        self._ps_tab = "Storage"


ROWS = [
    {"_kind": "cargo", "item_key": "metal", "item_type": "metal"},
    {"_kind": "cargo", "item_key": "item:d", "item_type": "metal_drill",
     "display_name": "Metal Drill"},
    {"_kind": "cargo", "item_key": "item:m", "item_type": "mag",
     "display_name": "Mag Cannon", "item_category": "weapon"},
    {"_kind": "empty"},
]


class StationHookTests(unittest.TestCase):
    def setUp(self):
        lib = iconlib.IconLibrary(pygame, helpers.SOURCE / "icons")
        self.icons = station_hook.StationIcons(pygame, lib)
        self.icons.host = Host(ROWS)
        self.font = FakeFont()

    def render(self, text, colour=(200, 200, 200)):
        return self.icons.render(self.font, text, colour)

    def test_cargo_rows_are_composited_in_all_three_shapes(self):
        for text in (f" {E} 3  Mag Cannon", f" {H} 3  Mag Cannon",
                     "   3  Mag Cannon"):
            self.assertIsNotNone(self.render(text), text)

    def test_hq_bound_suffix_does_not_break_the_name_lookup(self):
        self.assertIsNotNone(self.render(f" {H} 3  Mag Cannon  [2 HQ-bound]"))
        self.assertIsNotNone(self.render(f" {H} 3  Mag Cannon  [HQ-bound]"))

    def test_unknown_names_and_other_text_pass_through(self):
        for text in ("   3  Something Else", "STORAGE", "Search station storage...",
                     "Hull Space: 72,450 / 100,000", " cap: 5", ""):
            self.assertIsNone(self.render(text), text)

    def test_plugin_slots(self):
        self.assertIsNotNone(self.render(f" {E} [1]  Overclock"))
        self.assertIsNotNone(self.render(f" {H} [2]  (empty)"))

    def test_equipped_green_blip_overlay_is_blanked(self):
        surface = self.render(f" {E}", (60, 200, 120))
        self.assertIsNotNone(surface)
        self.assertEqual(surface.get_at((0, 0)).a, 0)
        # ...but only in that exact green; any other " ●" is left to the game
        self.assertIsNone(self.render(f" {E}", (200, 200, 200)))

    def test_raw_resources_and_items_classify(self):
        self.assertEqual(station_hook.classify_entry(ROWS[0]), "hexagon")
        self.assertEqual(station_hook.classify_entry(
            {"item_key": "refined_promethium", "item_type": "refined_promethium"}),
            "droplet")
        self.assertEqual(station_hook.classify_entry(ROWS[1]), "server")
        self.assertEqual(station_hook.classify_entry(ROWS[2]), "crosshair")

    def test_proxy_delegates_and_is_stable_per_font(self):
        class Real:
            def size(self, text):
                return (len(text), 9)

            def render(self, text, aa, colour):
                return "plain:" + text

        real = Real()
        proxy = self.icons.proxy(real)
        self.assertIs(proxy, self.icons.proxy(real))
        self.assertEqual(proxy.size("abc"), (3, 9))
        self.assertEqual(proxy.render("STORAGE", True, (1, 1, 1)), "plain:STORAGE")

    def test_overlay_wrapper_restores_the_font_hook_and_skips_other_tabs(self):
        seen = []

        class Overlay(Host):
            def _F(self, size, bold=False):
                return "font"

            def _draw_station_overlay(self, ctx):
                seen.append(type(self.__dict__.get("_F")).__name__)
                return self._F(12)

        wrapped = station_hook.make_overlay_wrapper(
            Overlay._draw_station_overlay, self.icons)
        host = Overlay(ROWS)
        font = type("F", (), {"size": lambda s, t: (1, 1)})()
        host._F = lambda size, bold=False: font          # a pre-existing override
        before = host.__dict__["_F"]
        result = wrapped(host, None)
        self.assertIsInstance(result, station_hook._FontProxy)
        self.assertIs(host.__dict__["_F"], before)
        host._ps_tab = "Controls"
        self.assertIs(wrapped(host, None), font)          # untouched on other tabs


if __name__ == "__main__":
    unittest.main()
