"""Trade window, market, chat links and hotbar hooks, against fake hosts."""
import types
import unittest

import helpers

helpers.load_package()

import pygame  # noqa: E402

from inventory_icons import (chat_hook, classify, hotbar_hook,  # noqa: E402
                             iconlib, market_hook, trade_hook)
from test_inventory_icons import FakeFont  # noqa: E402

H = classify.BLIP_HOLD


def setUpModule():
    pygame.init()
    pygame.display.set_mode((16, 16))


def plain_label(text, colour, font=None):
    return font.render(text, True, colour)


class Base(unittest.TestCase):
    def setUp(self):
        self.lib = iconlib.IconLibrary(pygame, helpers.SOURCE / "icons")
        self.font = FakeFont()


# ── trade ─────────────────────────────────────────────────────────────────────
MAG = {"item_category": "weapon", "display_name": "Mag Cannon"}


class TradeTests(Base):
    def make_module(self, seen, boom=False):
        module = types.SimpleNamespace()
        module.side_rows = lambda window, side: [
            ("k1", f" {H} Mag Cannon x3", (1, 2, 3), "", None, False, MAG),
            ("k2", f" {H} Odd", (1, 2, 3), "", None, False, None),
            ("short",)]

        def draw_rows(window, screen, current, side, area, fonts, mouse):
            rows = module.side_rows(window, side)
            seen.append(rows)
            for row in rows:
                if len(row) == 7:
                    window._cached_label(row[1], row[2], self.font)
            if boom:
                raise RuntimeError("draw failed")
            return 42
        module.draw_rows = draw_rows
        return module

    def test_rows_are_tokenised_only_while_drawing(self):
        seen = []
        module = self.make_module(seen)
        real = module.side_rows
        window = types.SimpleNamespace(_cached_label=plain_label)
        wrapped = trade_hook.make_rows_wrapper(module, module.draw_rows, self.lib)
        self.assertEqual(wrapped(window, None, None, "hold", None, None, None), 42)
        rows = seen[0]
        self.assertEqual(classify.decode_token(rows[0][1].lstrip()[0])[0],
                         "crosshair")
        self.assertEqual(rows[2], ("short",))          # odd rows pass through
        self.assertIs(module.side_rows, real)
        self.assertIs(window._cached_label, plain_label)

    def test_side_rows_is_restored_when_the_draw_raises(self):
        module = self.make_module([], boom=True)
        real = module.side_rows
        window = types.SimpleNamespace(_cached_label=plain_label)
        wrapped = trade_hook.make_rows_wrapper(module, module.draw_rows, self.lib)
        with self.assertRaises(RuntimeError):
            wrapped(window, None, None, "hold", None, None, None)
        self.assertIs(module.side_rows, real)
        self.assertIs(window._cached_label, plain_label)

    def test_a_row_with_an_item_gets_the_item_icon_and_one_without_the_default(self):
        rows = trade_hook.tokenize_rows([
            ("k", f" {H} Mag Cannon", (1, 1, 1), "", None, False, MAG)])
        self.assertEqual(classify.decode_token(rows[0][1][1]),
                         ("crosshair", classify.STATE_HOLD))


# ── market ────────────────────────────────────────────────────────────────────
class MarketTests(Base):
    DATA = {"rows": [
        {"category": "weapon", "item_type": "mag", "item_name": "Mag Cannon",
         "offers": [{"category": "weapon", "item_type": "mag",
                     "item_name": "Mag Cannon", "station_name": "Hub"}]},
        {"category": "resource", "item_type": "oil", "item_name": "Crude Oil"},
        {"category": "resource", "item_type": "metal", "item_name": "A Very Long Metal Name"},
    ]}

    def make_host(self, labels):
        outer = self

        class Host:
            _market_open = True
            _market_data = MarketTests.DATA
            _market_categories = ["Weapons", "Resources"]

            def _cached_label(self, text, colour, font=None):
                return plain_label(text, colour, font)

            def _draw_market(self, screen):
                for text in ("GLOBAL MARKET NETWORK", "Mag Cannon", "Hub",
                             "Crude Oil", "Weapons", "A Very Long Metal N…"):
                    labels[text] = self._cached_label(text, (9, 9, 9), outer.font)
                return "drawn"
        return Host()

    def test_item_names_get_icons_and_everything_else_is_untouched(self):
        labels = {}
        host = self.make_host(labels)
        wrapped = market_hook.make_market_wrapper(
            type(host)._draw_market, self.lib)
        self.assertEqual(wrapped(host, None), "drawn")
        plain = lambda text: self.font.size(text)[0]  # noqa: E731
        for text in ("Mag Cannon", "Crude Oil", "A Very Long Metal N…"):
            self.assertGreater(labels[text].get_width(), plain(text), text)
        for text in ("GLOBAL MARKET NETWORK", "Hub", "Weapons"):
            self.assertEqual(labels[text].get_width(), plain(text), text)
        self.assertNotIn("_cached_label", host.__dict__)

    def test_index_icons(self):
        index = market_hook.build_index(self.DATA)
        self.assertEqual(index["Mag Cannon"], "crosshair")
        self.assertEqual(index["Crude Oil"], "droplet")
        self.assertEqual(market_hook.lookup(index, "A Very Long Metal N…"), "hexagon")
        self.assertIsNone(market_hook.lookup(index, "Unknown"))

    def test_closed_market_is_the_games_own(self):
        labels = {}
        host = self.make_host(labels)
        host._market_open = False
        wrapped = market_hook.make_market_wrapper(
            type(host)._draw_market, self.lib)
        wrapped(host, None)
        self.assertEqual(labels["Mag Cannon"].get_width(),
                         self.font.size("Mag Cannon")[0])


# ── chat ──────────────────────────────────────────────────────────────────────
class ChatTests(Base):
    LINK = ("weapon", "mag", "rare", "Mag Cannon")

    def make(self):
        host = types.SimpleNamespace(_chat_link_colour=lambda link: (50, 100, 200))
        original = lambda self, runs, colour, font: "original"  # noqa: E731
        wrapped = chat_hook.make_link_line_wrapper(original, self.lib, pygame)
        return host, wrapped

    def test_icon_sits_inside_the_links_span(self):
        host, wrapped = self.make()
        runs = [("hi ", None), ("Mag Cannon", self.LINK), (" now", None)]
        text, colour, picture, spans = wrapped(host, runs, (200, 200, 200), self.font)
        self.assertEqual(text, "hi Mag Cannon now")
        self.assertEqual(colour, (200, 200, 200))
        (x0, x1, link), = spans
        self.assertIs(link, self.LINK)
        self.assertEqual(x0, self.font.size("hi ")[0])
        self.assertGreater(x1 - x0, self.font.size("Mag Cannon")[0])
        self.assertEqual(picture.get_width(),
                         x1 + self.font.size(" now")[0])
        # the icon's pixels are inside the span, left of the name
        self.assertTrue(any(picture.get_at((x, 7)).a for x in range(x0, x0 + 12)))

    def test_game_0_5_921_passes_carried_and_wants_four_field_spans(self):
        host, wrapped = self.make()
        runs = [("Mag Cannon", self.LINK), (" now", None)]
        _, _, _, spans = wrapped(host, runs, (1, 2, 3), self.font, False)
        (x0, x1, link, carried), = spans
        self.assertFalse(carried)
        self.assertGreater(x1 - x0, self.font.size("Mag Cannon")[0])
        # a continuation row draws no second icon and flags the span carried
        _, _, _, spans = wrapped(host, runs, (1, 2, 3), self.font, True)
        (x0, x1, link, carried), = spans
        self.assertTrue(carried)
        self.assertEqual((x0, x1), (0, self.font.size("Mag Cannon")[0]))

    def test_lines_without_links_have_no_spans(self):
        host, wrapped = self.make()
        _, _, picture, spans = wrapped(host, [("hello", None)], (1, 2, 3), self.font)
        self.assertEqual(spans, ())
        self.assertEqual(picture.get_width(), self.font.size("hello")[0])

    def test_falls_back_to_the_original_on_error(self):
        _, wrapped = self.make()
        broken = types.SimpleNamespace()               # no _chat_link_colour
        self.assertEqual(wrapped(broken, [("a", self.LINK)], (1, 1, 1), self.font),
                         "original")
        # and stays on the original afterwards
        host, _ = self.make()
        self.assertEqual(wrapped(host, [("a", self.LINK)], (1, 1, 1), self.font),
                         "original")


# ── hotbar ────────────────────────────────────────────────────────────────────
class HotbarTests(Base):
    def make_host(self, bindings, calls):
        outer = self

        class Host:
            def _hotbar_shown_slots(self):
                return bindings

            def _cached_label(self, text, colour, font=None):
                return plain_label(text, colour, font)

            def _draw_hotbar(self, ctx):
                for b in bindings:
                    if b is None:
                        continue
                    colour = tuple(b.get("color_rgb") or (255, 200, 120))
                    name = b.get("display_name", "")
                    abbr = "".join(w[0] for w in name.split()[:3]).upper() or "?"
                    calls.append((self._cached_label(abbr, colour, outer.font),
                                  self._cached_label("3x", (100, 230, 180), outer.font)))
                return "drawn"
        return Host()

    def test_abbreviation_becomes_the_icon_and_counts_are_left_alone(self):
        bindings = [
            {"display_name": "Mag Cannon", "item_category": "weapon",
             "color_rgb": [80, 140, 255]},
            None,
            {"display_name": "Zorb", "color_rgb": [10, 20, 30]},
        ]
        calls = []
        host = self.make_host(bindings, calls)
        wrapped = hotbar_hook.make_hotbar_wrapper(type(host)._draw_hotbar, self.lib)
        self.assertEqual(wrapped(host, None), "drawn")
        self.assertEqual(len(calls), 2)
        for abbr, count in calls:
            self.assertEqual(abbr.get_size(), (15, 15))        # icon: text height
            self.assertEqual(count.get_width(), self.font.size("3x")[0])
        self.assertNotIn("_cached_label", host.__dict__)

    def test_unreadable_bar_falls_back_to_the_game(self):
        calls = []
        host = self.make_host([], calls)
        host._hotbar_shown_slots = lambda: 1 / 0
        wrapped = hotbar_hook.make_hotbar_wrapper(
            lambda self, ctx: "drawn", self.lib)
        self.assertEqual(wrapped(host, None), "drawn")

    def test_abbreviation_matches_the_games_rule(self):
        self.assertEqual(hotbar_hook.abbreviation({"display_name": "Fighter Mk II"}), "FMI")
        self.assertEqual(hotbar_hook.abbreviation({"display_name": ""}), "?")


if __name__ == "__main__":
    unittest.main()
