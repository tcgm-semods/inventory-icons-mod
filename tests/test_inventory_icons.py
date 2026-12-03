"""Run:  python -m unittest discover -s tests -p "test_*.py"   (from the mod root)

Needs pygame (dummy video driver is set by helpers). The last test class feeds
the installed game's real row builder through the panel hook; it is skipped when
the game's ``_internal`` folder cannot be found.
"""
import os
import sys
import unittest
from pathlib import Path

import helpers

helpers.load_package()

import pygame  # noqa: E402

from inventory_icons import classify, iconlib, panel_hook  # noqa: E402

BLIP_E, BLIP_H = classify.BLIP_EQUIPPED, classify.BLIP_HOLD


def setUpModule():
    pygame.init()
    pygame.display.set_mode((16, 16))


class ClassifyTests(unittest.TestCase):
    def test_every_icon_has_a_file(self):
        for key in classify.ICON_ORDER:
            self.assertTrue((helpers.SOURCE / "icons" / f"{key}.png").is_file(), key)

    def test_every_mapping_targets_a_known_icon(self):
        known = set(classify.ICON_ORDER)
        for table in (classify.CATEGORY_ICONS, classify.RESOURCE_ICONS):
            self.assertLessEqual(set(table.values()), known)
        self.assertLessEqual({i for _, i in classify.KEYWORD_ICONS}, known)
        self.assertLessEqual({i for _, i in classify._ROW_KEY_ICONS}, known)

    def test_category_beats_class_and_keywords(self):
        item = {"item_category": "drone", "item_class": "cargo_item",
                "item_type": "shield_booster"}
        self.assertEqual(classify.classify_item(item), "radio")

    def test_equipped_slot_class(self):
        self.assertEqual(classify.classify_item({"item_class": "engine"}),
                         "fast_forward")
        self.assertEqual(classify.classify_item({"item_class": "solar_panel"}), "sun")

    def test_resources(self):
        self.assertEqual(classify.classify_item(
            {"item_class": "cargo", "resource": "metal"}), "hexagon")
        self.assertEqual(classify.classify_item(
            {"item_class": "cargo", "resource": "oil"}), "droplet")

    def test_keyword_fallback_and_default(self):
        self.assertEqual(classify.classify_item(
            {"item_class": "cargo_item", "item_type": "metal_foundry"}), "server")
        self.assertEqual(classify.classify_item(
            {"item_class": "cargo_item", "display_name": "Zorb"}), "box")
        self.assertEqual(classify.classify_item(None), "box")
        self.assertEqual(classify.classify_item({}), "box")

    def test_ship_plugin_flag(self):
        self.assertEqual(classify.classify_item(
            {"is_ship_plugin": True, "item_class": "equipped_plugin"}), "layers")

    def test_empty_slot_rows_use_the_row_key(self):
        self.assertEqual(classify.classify_row("wpn_empty_2", None), "crosshair")
        self.assertEqual(classify.classify_row("slot_shield", None), "shield")
        self.assertEqual(classify.classify_row("slot_fabricator_1", None), "cpu")
        self.assertEqual(classify.classify_row("plugin_3", None), "layers")
        self.assertEqual(classify.classify_row("mystery", None), "box")


class TokenTests(unittest.TestCase):
    def test_round_trip_every_icon_and_state(self):
        for key in classify.ICON_ORDER:
            for state in (0, 1, 2):
                self.assertEqual(
                    classify.decode_token(classify.token_char(key, state)),
                    (key, state))

    def test_tokens_stay_in_the_private_use_area(self):
        top = classify.TOKEN_BASE + len(classify.ICON_ORDER) * 4
        self.assertLess(top, 0xF8FF)

    def test_equipped_item(self):
        text = classify.tokenize(f" {BLIP_E} Pulse Cannon", "wpn_0",
                                 {"item_class": "weapon"})
        index = classify.find_token(text)
        self.assertEqual(index, 1)
        self.assertEqual(classify.decode_token(text[index]), ("crosshair", 1))
        self.assertEqual(text[index + 1:], " Pulse Cannon")

    def test_hold_item_drops_the_rows_own_spacing(self):
        text = classify.tokenize(f"   {BLIP_H} Mining Drone x2", "cargo_item_0",
                                 {"item_category": "drone"})
        self.assertEqual(text[:3], "   ")
        self.assertEqual(text[4:], " Mining Drone x2")
        self.assertEqual(classify.decode_token(text[3]), ("radio", 0))

    def test_empty_slot_is_flagged_empty(self):
        text = classify.tokenize(f" {BLIP_H} (empty)", "slot_engine", None)
        self.assertEqual(classify.decode_token(text[1]), ("fast_forward", 2))

    def test_builtin_row_without_item_is_still_equipped(self):
        text = classify.tokenize(f" {BLIP_E} Hull Plating", "builtin_0", None)
        self.assertEqual(classify.decode_token(text[1])[1], 1)

    def test_rows_without_a_circle_are_untouched(self):
        for text in ("── WEAPONS ──────────────", "   (empty hold)", "", " Name"):
            self.assertEqual(classify.tokenize(text, "hdr_wpn", None), text)
            self.assertEqual(classify.find_token(text), -1)


class FakeFont:
    """Deterministic metrics so tests do not depend on installed fonts."""

    def size(self, text):
        return (7 * len(text), 15)

    def render(self, text, aa, colour):
        surface = pygame.Surface((max(1, 7 * len(text)), 15), pygame.SRCALPHA)
        surface.fill(tuple(colour[:3]) + (255,))
        return surface

    def get_linesize(self):
        return 15


class IconLibraryTests(unittest.TestCase):
    def setUp(self):
        self.lib = iconlib.IconLibrary(pygame, helpers.SOURCE / "icons")
        self.font = FakeFont()

    def test_loads_every_icon(self):
        self.assertTrue(self.lib)
        self.assertEqual(set(self.lib._masks), set(classify.ICON_ORDER))

    def test_label_height_is_the_fonts_and_width_holds_the_text(self):
        text = classify.tokenize(f" {BLIP_H} Bolt", "cargo_item_0",
                                 {"item_category": "weapon"})
        surface = self.lib.label(text, (200, 100, 50), self.font,
                                 classify.find_token(text))
        self.assertEqual(surface.get_height(), 15)
        self.assertGreaterEqual(surface.get_width(), 7 * 5 + 16)

    def test_label_is_cached(self):
        text = classify.tokenize(f" {BLIP_H} Bolt", "cargo_item_0",
                                 {"item_category": "weapon"})
        index = classify.find_token(text)
        first = self.lib.label(text, (1, 2, 3), self.font, index)
        self.assertIs(first, self.lib.label(text, (1, 2, 3), self.font, index))
        self.assertIsNot(first, self.lib.label(text, (9, 9, 9), self.font, index))

    def test_icon_is_drawn_in_the_row_colour_and_empty_is_dimmer(self):
        colour = (255, 0, 0)

        def icon_alpha(state):
            token = classify.token_char("crosshair", state)
            surface = self.lib.label(" " + token + " ", colour, self.font, 1)
            box = pygame.Rect(7, 0, 14, 15)
            peak = 0
            for x in range(box.left, box.right):
                for y in range(box.top, box.bottom):
                    r, g, b, a = surface.get_at((x, y))
                    if a:
                        peak = max(peak, a)
                        if state != 1:      # no equipped dot: pure tint
                            for got, want in zip((r, g, b), colour):
                                self.assertLessEqual(abs(got - want), 4)
            return peak

        hold, empty = icon_alpha(0), icon_alpha(2)
        self.assertGreater(hold, 200)
        self.assertLess(empty, hold // 2 + 10)

    def test_equipped_dot_is_drawn(self):
        token = classify.token_char("crosshair", classify.STATE_EQUIPPED)
        surface = self.lib.label(" " + token + " ", (255, 0, 0), self.font, 1)
        greens = [(x, y) for x in range(surface.get_width()) for y in range(15)
                  if surface.get_at((x, y))[1] > 150
                  and surface.get_at((x, y))[0] < 150]
        self.assertTrue(greens)


class RecordingHost:
    """Stands in for SolarSystemWindow: records what the panel renderer sees."""

    def __init__(self):
        self.calls = []

    def _F(self, size):
        return FakeFont()

    def _cached_label(self, text, colour, font=None):
        return font.render(text, True, colour)

    def _cached_live_label(self, text, colour, font):
        return font.render(text, True, colour)

    def _draw_ship_inventory_panel(self, ctx, panel_id, title, view, **kwargs):
        font = FakeFont()
        labels = [self._cached_label(line[0], line[1], font)
                  for line in view.lines]
        live = {k: self._cached_live_label(fn(), (1, 1, 1), font)
                for k, fn in (kwargs.get("live_text") or {}).items()}
        self.calls.append({"view": view, "kwargs": kwargs, "labels": labels,
                           "live": live,
                           "override_active": "_cached_label" in self.__dict__})
        return 123


class PanelHookTests(unittest.TestCase):
    def setUp(self):
        self.lib = iconlib.IconLibrary(pygame, helpers.SOURCE / "icons")
        self.host = RecordingHost()
        cls = RecordingHost
        self.wrapper = panel_hook.make_panel_wrapper(
            cls._draw_ship_inventory_panel, self.lib)

        from ship_view import make_view
        self.make_view = make_view

    def run_wrapper(self, view, **kwargs):
        return self.wrapper(self.host, None, "inventory", "SHIP INVENTORY", view,
                            **kwargs)

    def test_rows_are_tokenised_but_the_games_view_is_not_mutated(self):
        view = self.make_view([
            ("hdr_wpn", "── WEAPONS ──", None),
            ("wpn_0", f"   {BLIP_E} Pulse Cannon", {"item_class": "weapon"}),
            ("wpn_empty_1", f"   {BLIP_H} (no weapon fitted in slot 2)", None),
        ])
        before = list(view.lines)
        self.assertEqual(self.run_wrapper(view), 123)
        seen = self.host.calls[0]["view"]
        self.assertEqual(view.lines, before)
        self.assertEqual(seen.lines[0][0], "── WEAPONS ──")
        self.assertEqual(
            classify.decode_token(seen.lines[1][0][classify.find_token(seen.lines[1][0])]),
            ("crosshair", 1))
        self.assertEqual(
            classify.decode_token(seen.lines[2][0][classify.find_token(seen.lines[2][0])]),
            ("crosshair", 2))
        self.assertEqual(seen.row_keys, view.row_keys)
        self.assertIs(seen.click_map, view.click_map)

    def test_label_override_is_active_only_during_the_call(self):
        view = self.make_view([("cargo_item_0", f" {BLIP_H} Bolt",
                                {"item_category": "weapon"})])
        self.run_wrapper(view)
        self.assertTrue(self.host.calls[0]["override_active"])
        self.assertNotIn("_cached_label", self.host.__dict__)
        self.assertNotIn("_cached_live_label", self.host.__dict__)

    def test_labels_come_back_composited(self):
        view = self.make_view([("cargo_item_0", f" {BLIP_H} Bolt",
                                {"item_category": "weapon"})])
        self.run_wrapper(view)
        plain = FakeFont().render(" o Bolt", True, (1, 1, 1)).get_width()
        label = self.host.calls[0]["labels"][0]
        self.assertGreater(label.get_width(), plain - 10)
        # the token char is not rendered as text: pixels are not a flat fill
        flat = {tuple(label.get_at((x, 7))) for x in range(label.get_width())}
        self.assertGreater(len(flat), 1)

    def test_live_text_and_spans_are_tokenised(self):
        view = self.make_view([
            ("drone_x", f" {BLIP_E} Mining Drone  1/2 charged",
             {"item_category": "drone"})])
        spans = {"drone_x": ((f" {BLIP_E} Mining Drone ", (9, 9, 9)),
                             ("+3", (255, 255, 255), (255, 200, 0)))}
        self.run_wrapper(view,
                         live_text={"drone_x": lambda: f" {BLIP_E} Mining Drone  2/2"},
                         color_spans=spans)
        kwargs = self.host.calls[0]["kwargs"]
        live_text = kwargs["live_text"]["drone_x"]()
        self.assertGreaterEqual(classify.find_token(live_text), 0)
        first = kwargs["color_spans"]["drone_x"][0]
        self.assertGreaterEqual(classify.find_token(first[0]), 0)
        self.assertEqual(first[1], (9, 9, 9))
        self.assertEqual(kwargs["color_spans"]["drone_x"][1][2], (255, 200, 0))
        # spans_over_text() needs the span text to prefix the live text
        self.assertTrue(live_text.startswith(first[0].rstrip()))
        self.assertIn("drone_x", self.host.calls[0]["live"])
        self.assertEqual(spans["drone_x"][0][0], f" {BLIP_E} Mining Drone ")

    def test_prior_instance_override_is_restored(self):
        sentinel = lambda text, colour, font=None: FakeFont().render("x", True, colour)
        self.host.__dict__["_cached_label"] = sentinel
        view = self.make_view([("cargo_item_0", f" {BLIP_H} Bolt", {})])
        self.run_wrapper(view)
        self.assertIs(self.host.__dict__["_cached_label"], sentinel)

    def test_failure_falls_back_to_the_games_own_view(self):
        view = self.make_view([("cargo_item_0", f" {BLIP_H} Bolt", {})])
        broken = view._replace(row_keys=None)      # zip(None, ...) blows up
        self.run_wrapper(broken)
        self.assertIs(self.host.calls[0]["view"], broken)
        self.run_wrapper(view)                     # stays on the plain path
        self.assertIs(self.host.calls[1]["view"], view)

    def test_view_is_memoised_between_frames(self):
        view = self.make_view([("cargo_item_0", f" {BLIP_H} Bolt", {})])
        self.run_wrapper(view)
        self.run_wrapper(view)
        self.assertIs(self.host.calls[0]["view"], self.host.calls[1]["view"])


GAME_DIR = Path(os.environ.get(
    "STAR_EMPIRE_INTERNAL", r"C:\Program Files\StarEmpire\_internal"))


@unittest.skipUnless((GAME_DIR / "ship_inventory_rows.py").is_file(),
                     "installed game's _internal folder not found")
class RealRowBuilderTests(unittest.TestCase):
    """The game's own row builder, run through the hook."""

    def test_every_blip_row_gets_an_icon_and_every_other_row_is_untouched(self):
        sys.path.insert(0, str(GAME_DIR))
        try:
            from ship_inventory_rows import (build_ship_inventory_rows,
                                             ship_inventory_view)
        finally:
            sys.path.remove(str(GAME_DIR))
        items = [
            {"item_class": "cargo_summary", "cargo_used": 12, "cargo_capacity": 40,
             "max_weapon_slots": 3,
             "gear_slots": [
                 {"item_class": "engine", "label": "Engine", "always_shown": True},
                 {"item_class": "shield", "label": "Shield", "always_shown": True},
                 {"item_class": "energy", "label": "Energy", "always_shown": True}]},
            {"item_class": "weapon", "slot": "weapon_0", "display_name": "Pulse",
             "item_type": "pulse", "color_rgb": [255, 220, 60]},
            {"item_class": "engine", "slot": "engine", "display_name": "Ion Engine",
             "item_type": "ion_engine"},
            {"item_class": "cargo", "resource": "metal", "amount": 50},
            {"item_class": "cargo_item", "item_category": "drone",
             "item_type": "miner", "display_name": "Miner Drone",
             "cargo_key": "a"},
            {"item_class": "cargo_item", "item_category": "missile",
             "item_type": "swarm", "display_name": "Swarm Missile",
             "cargo_key": "b"},
            {"item_class": "scoop_cargo_summary", "slots_used": 1,
             "slots_capacity": 4},
            {"item_class": "scoop_cargo_item", "slot_id": 0,
             "display_name": "Scooped Thing", "item_type": "thing"},
            {"item_class": "equipped_plugin", "slot_index": 0,
             "item_type": "overclock", "display_name": "Overclock"},
        ]
        rows, live = build_ship_inventory_rows(
            items, dim=(90, 110, 130), cargo_used=12, cargo_capacity=40)
        view = ship_inventory_view(rows, "", set())

        host = RecordingHost()
        wrapper = panel_hook.make_panel_wrapper(
            RecordingHost._draw_ship_inventory_panel,
            iconlib.IconLibrary(pygame, helpers.SOURCE / "icons"))
        wrapper(host, None, "inventory", "SHIP INVENTORY", view, live_text=live)
        seen = host.calls[0]["view"]

        tokenised = 0
        for original, now in zip(view.lines, seen.lines):
            text = original[0]
            has_blip = text.lstrip(" ")[:1] in (BLIP_E, BLIP_H)
            self.assertEqual(classify.find_token(now[0]) >= 0, has_blip, text)
            if has_blip:
                tokenised += 1
                name = text.lstrip(" ")[1:].strip()
                self.assertTrue(now[0].endswith(name), (text, now[0]))
        self.assertGreater(tokenised, 8)


if __name__ == "__main__":
    unittest.main()
