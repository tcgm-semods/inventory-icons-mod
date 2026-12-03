"""Hull sorting: pure ordering, the regroup / layer-key wrappers, the chip and
its click."""
import json
import tempfile
import types
import unittest
from pathlib import Path

import helpers

helpers.load_package()

import pygame  # noqa: E402

from inventory_icons import sort_hook  # noqa: E402
from test_inventory_icons import FakeFont  # noqa: E402


def setUpModule():
    pygame.init()
    pygame.display.set_mode((16, 16))


def row(key, item):
    return (key, "text", (1, 1, 1), False, 0, 0, None, item)


def stack(name, category, qty=1, rarity=None, pinned=False, rgb=None):
    item = {"item_class": "cargo_item", "item_category": category,
            "display_name": name, "item_type": name.lower(), "_qty": qty}
    if rarity:
        item["rarity_color"] = rarity
    if rgb:
        item["color_rgb"] = rgb
    if pinned:
        item["pinned"] = True
    return item


ROWS = [
    ("hdr_weapons", "w", (1, 1, 1), False, 0, 0, None, None),
    row("wpn_0", {"item_class": "weapon", "display_name": "Zed Gun"}),
    ("hdr_cargo", "h", (1, 1, 1), False, 0, 0, None, None),
    row("c0", stack("Beta Shield", "shield", 1, "epic")),
    row("c1", stack("Alpha Missile", "missile", 9, "common")),
    row("c2", stack("Gamma Cannon", "weapon", 2, "legendary")),
    row("c3", stack("Pinned Crate", "lootbox", 1, "common", pinned=True)),
    row("c4", {"item_class": "cargo", "resource": "metal", "amount": 1500}),
    ("hdr_plugins", "p", (1, 1, 1), False, 0, 0, None, None),
    row("plugin_0", {"item_class": "equipped_plugin", "display_name": "Ovr"}),
]


def hull_keys(rows):
    start, end = sort_hook.hull_span(rows)
    return [r[0] for r in rows[start:end]]


class SortOrderTests(unittest.TestCase):
    def test_type_order_groups_by_icon_then_name_and_pins_lead(self):
        out = sort_hook.sort_hull(ROWS, "type")
        # pinned crate, weapon, missile, shield, then the resource
        self.assertEqual(hull_keys(out), ["c3", "c2", "c1", "c0", "c4"])

    def test_rarity_orders_high_to_low(self):
        out = sort_hook.sort_hull(ROWS, "rarity")
        self.assertEqual(hull_keys(out), ["c3", "c2", "c0", "c1", "c4"])

    def test_name_is_alphabetical_with_pins_first(self):
        out = sort_hook.sort_hull(ROWS, "name")
        self.assertEqual(hull_keys(out), ["c3", "c1", "c0", "c2", "c4"])

    def test_quantity_is_biggest_stack_first(self):
        out = sort_hook.sort_hull(ROWS, "quantity")
        self.assertEqual(hull_keys(out), ["c3", "c4", "c1", "c2", "c0"])

    def test_other_sections_and_headers_keep_their_places(self):
        out = sort_hook.sort_hull(ROWS, "name")
        self.assertEqual([r[0] for r in out if r[0] not in ("c0", "c1", "c2", "c3", "c4")],
                         [r[0] for r in ROWS if r[0] not in ("c0", "c1", "c2", "c3", "c4")])
        self.assertEqual(out[0][0], "hdr_weapons")
        self.assertEqual(out[-1][0], "plugin_0")

    def test_empty_hold_and_missing_section_are_untouched(self):
        empty = [("hdr_cargo", "h", None, False, 0, 0, None, None),
                 ("cargo_empty", "(empty)", None, False, 0, 0, None, None)]
        self.assertEqual(sort_hook.sort_hull(empty, "name"), empty)
        self.assertEqual(sort_hook.sort_hull(ROWS[:2], "name"), list(ROWS[:2]))

    def test_rarity_falls_back_to_the_colour(self):
        self.assertEqual(sort_hook.rarity_rank({"color_rgb": [180, 80, 255]}), 3)
        self.assertEqual(sort_hook.rarity_rank({"rarity_color": "Mythic"}), 5)
        self.assertEqual(sort_hook.rarity_rank({}), -1)
        self.assertEqual(sort_hook.rarity_rank({"color_rgb": ["x"]}), -1)

    def test_every_mode_is_stable_for_equal_items(self):
        rows = [("hdr_cargo", "h", None, False, 0, 0, None, None),
                row("a", stack("Same", "weapon")), row("b", stack("Same", "weapon"))]
        for mode in sort_hook.MODES:
            self.assertEqual(hull_keys(sort_hook.sort_hull(rows, mode)), ["a", "b"])


class WrapperTests(unittest.TestCase):
    def test_regroup_wrapper_sorts_then_calls_the_games_regroup(self):
        seen = []
        state = sort_hook.SortState(None)
        state.mode = "name"
        wrapped = sort_hook.make_regroup_wrapper(
            lambda rows: seen.append(rows) or "regrouped", state)
        self.assertEqual(wrapped(ROWS), "regrouped")
        self.assertEqual(hull_keys(seen[0]), ["c3", "c1", "c0", "c2", "c4"])

    def test_regroup_wrapper_falls_back_when_sorting_breaks(self):
        state = sort_hook.SortState(None)
        wrapped = sort_hook.make_regroup_wrapper(lambda rows: rows, state)
        self.assertEqual(wrapped(5), 5)                # not rows: sorting raises
        self.assertEqual(wrapped(ROWS), ROWS)          # now permanently the game's

    def test_layer_key_gains_the_mode(self):
        state = sort_hook.SortState(None)
        wrapped = sort_hook.make_layer_key_wrapper(lambda self: ("q", True), state)
        before = wrapped(None)
        state.cycle()
        self.assertNotEqual(wrapped(None), before)
        self.assertEqual(before[:2], ("q", True))

    def test_invalidate_drops_every_cache(self):
        win = types.SimpleNamespace(model=("x",))
        trade = types.SimpleNamespace(hold_cache=("items", [1]))
        host = types.SimpleNamespace(_inv_rows_cache_key=1,
                                     _ship_windows={1: win}, _pilot_trade=trade)
        sort_hook.invalidate(host)
        self.assertIsNone(host._inv_rows_cache_key)
        self.assertIsNone(win.model)
        self.assertEqual(trade.hold_cache, (None, []))


class StateTests(unittest.TestCase):
    def test_cycle_wraps_and_persists(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "mod" / "settings.json"
            state = sort_hook.SortState(path)
            self.assertEqual(state.mode, "type")
            for expected in ("rarity", "name", "quantity", "type"):
                self.assertEqual(state.cycle(), expected)
            state.cycle()
            self.assertEqual(json.loads(path.read_text())["hull_sort"], "rarity")
            self.assertEqual(sort_hook.SortState(path).mode, "rarity")

    def test_bad_settings_file_keeps_the_default(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            path.write_text("{nope")
            self.assertEqual(sort_hook.SortState(path).mode, "type")
            path.write_text('{"hull_sort": "bogus"}')
            self.assertEqual(sort_hook.SortState(path).mode, "type")


class Host:
    def __init__(self):
        self._ship_windows = {}
        self._panel_full_rects = {"inventory": pygame.Rect(0, 0, 400, 400)}
        self._panel_header_rects = {}
        self._panel_toggle_rects = {}
        self._panels = {}
        self._inv_rows_cache_key = 5
        self.font = FakeFont()

    def _s(self, v):
        return v

    def _inventory_font(self, size, bold=False):
        return self.font

    def _cached_label(self, text, colour, font):
        return font.render(text, True, colour)


class ChipTests(unittest.TestCase):
    def draw(self, state, toggles, title="T", header=False, minimized=False):
        host = Host()
        if header:
            host._panel_header_rects["inventory"] = pygame.Rect(0, 0, 300, 24)
            host._panel_toggle_rects["inventory"] = pygame.Rect(270, 4, 18, 16)
        host._panels["inventory"] = {"minimized": minimized}
        surface = pygame.Surface((400, 400), pygame.SRCALPHA)
        wrapped = sort_hook.make_panel_wrapper(
            lambda self, ctx, pid, title, view, **kw: "drawn", state, pygame)
        ctx = types.SimpleNamespace(screen=surface)
        result = wrapped(host, ctx, "inventory", title, None,
                         section_toggle_rects=toggles)
        return host, surface, result

    def test_chip_sits_left_of_the_hull_toggle_and_is_recorded(self):
        state = sort_hook.SortState(None)
        toggle = pygame.Rect(300, 100, 16, 16)
        _, surface, result = self.draw(state, {"hdr_cargo": toggle})
        self.assertEqual(result, "drawn")
        chip = state.chips["inventory"]
        self.assertLess(chip.right, toggle.left)
        self.assertTrue(any(surface.get_at((x, chip.centery)).a
                            for x in range(chip.left, chip.right)))

    def test_title_bar_chip_is_there_even_with_the_hull_header_scrolled_away(self):
        state = sort_hook.SortState(None)
        host, surface, _ = self.draw(state, {}, header=True)
        chip = state.chips["inventory"]
        self.assertLess(chip.right, 270)
        self.assertLessEqual(chip.bottom, 24)
        self.assertTrue(any(surface.get_at((x, chip.centery)).a
                            for x in range(chip.left, chip.right)))
        handler = sort_hook.make_event_handler(state)
        self.assertTrue(self.click(handler, host, chip.center))
        self.assertEqual(state.mode, "rarity")

    def test_a_tight_title_gets_the_short_label(self):
        roomy = sort_hook.SortState(None)
        self.draw(roomy, {}, title="SHIP INVENTORY", header=True)
        tight = sort_hook.SortState(None)
        self.draw(tight, {}, title="A" * 26, header=True)   # full label no longer fits
        self.assertLess(tight.chips["inventory"].w, roomy.chips["inventory"].w)

    def test_a_long_title_falls_back_to_the_hull_row_chip(self):
        state = sort_hook.SortState(None)
        toggle = pygame.Rect(300, 100, 16, 16)
        self.draw(state, {"hdr_cargo": toggle}, title="A VERY LONG HANGAR WINDOW TITLE",
                  header=True)
        self.assertLess(state.chips["inventory"].right, toggle.left)
        self.assertEqual(state.chips["inventory"].centery, toggle.centery)
        state2 = sort_hook.SortState(None)
        self.draw(state2, {}, title="A VERY LONG HANGAR WINDOW TITLE", header=True)
        self.assertNotIn("inventory", state2.chips)

    def test_a_minimized_panel_has_no_title_chip(self):
        state = sort_hook.SortState(None)
        self.draw(state, {}, header=True, minimized=True)
        self.assertNotIn("inventory", state.chips)

    def test_no_hull_header_in_view_means_no_chip(self):
        state = sort_hook.SortState(None)
        state.chips["inventory"] = pygame.Rect(0, 0, 5, 5)
        self.draw(state, {"hdr_weapons": pygame.Rect(0, 0, 5, 5)})
        self.assertNotIn("inventory", state.chips)

    def click(self, handler, host, pos, kind=pygame.MOUSEBUTTONDOWN, button=1):
        return handler(host, pygame, pygame.event.Event(kind, pos=pos, button=button),
                       None)

    def test_click_cycles_invalidates_and_swallows_the_release(self):
        state = sort_hook.SortState(None)
        host, _, _ = self.draw(state, {"hdr_cargo": pygame.Rect(300, 100, 16, 16)})
        chip = state.chips["inventory"]
        handler = sort_hook.make_event_handler(state)
        self.assertIsNone(self.click(handler, host, (5, 5)))            # elsewhere
        self.assertIsNone(self.click(handler, host, chip.center, button=3))
        self.assertTrue(self.click(handler, host, chip.center))
        self.assertEqual(state.mode, "rarity")
        self.assertIsNone(host._inv_rows_cache_key)
        self.assertTrue(self.click(handler, host, chip.center, pygame.MOUSEBUTTONUP))
        self.assertIsNone(self.click(handler, host, (5, 5), pygame.MOUSEBUTTONUP))

    def test_a_window_above_the_inventory_keeps_the_click(self):
        state = sort_hook.SortState(None)
        host, _, _ = self.draw(state, {"hdr_cargo": pygame.Rect(300, 100, 16, 16)})
        host._gui_windows = types.SimpleNamespace(
            route_pointer=lambda pos, focus=False: types.SimpleNamespace(
                allows=lambda name: False))
        handler = sort_hook.make_event_handler(state)
        self.assertIsNone(self.click(handler, host, state.chips["inventory"].center))
        self.assertEqual(state.mode, "type")

    def test_nothing_happens_while_disconnected_or_in_a_menu(self):
        state = sort_hook.SortState(None)
        host, _, _ = self.draw(state, {"hdr_cargo": pygame.Rect(300, 100, 16, 16)})
        host._esc_menu_open = True
        handler = sort_hook.make_event_handler(state)
        self.assertIsNone(self.click(handler, host, state.chips["inventory"].center))


if __name__ == "__main__":
    unittest.main()
