"""Sorting for the HULL section of every ship inventory (player, hangar windows,
and the trade window's hold, which all build their rows with one builder).

How it works, with no copy of the game's row model:

  * ``ship_inventory_rows.build_ship_inventory_rows`` ends with
    ``inventory_groups.regroup(rows)``. The wrapper below reorders the HULL
    section's rows first, then calls the game's own ``regroup``, so rank groups
    still form around the best copy. Pinned stacks stay on top in every mode.
  * A small chip in the panel's title bar, left of its minimize button (so it
    is reachable however the list is scrolled; on the HULL header row when a
    long window title leaves no room), shows the mode; a click cycles Type -> Rarity -> Name -> Quantity. The click is consumed
    through ``client.event`` and the choice is saved in the mod's settings.
  * A changed mode drops the cached rows (player, hangar windows, trade hold)
    and joins the player panel's retained-layer key, so every list repaints.
"""
from __future__ import annotations

import json
import logging

from . import classify

_log = logging.getLogger("star_empire_mod.inventory-icons")

MODES = ("type", "rarity", "name", "quantity")
DEFAULT_MODE = "type"
LABELS = {"type": "BY TYPE", "rarity": "BY RARITY", "name": "BY NAME",
          "quantity": "BY QTY"}
SHORT_LABELS = {"type": "TYPE", "rarity": "RARITY", "name": "NAME",
                "quantity": "QTY"}
HULL_KEY = "hdr_cargo"

# Icon keys in the order "Type" lists them (anything else sorts after).
TYPE_ORDER = (
    "crosshair", "navigation", "radio", "send", "cpu", "aperture", "sliders",
    "star", "fast_forward", "shield", "zap", "battery", "sun", "anchor", "wind",
    "layers", "tool", "server", "file_text", "disc", "trending_up", "gift",
    "package", "award", "inbox", "shopping_bag", "hexagon", "droplet", "box",
)
_TYPE_RANK = {key: index for index, key in enumerate(TYPE_ORDER)}

RARITIES = ("common", "uncommon", "rare", "epic", "legendary", "mythic",
            "relic", "ancient", "artifact")
_RARITY_RGB = {
    (180, 180, 180): 0, (100, 220, 100): 1, (80, 140, 255): 2,
    (180, 80, 255): 3, (255, 220, 60): 4, (255, 140, 40): 5, (255, 70, 70): 6,
    (80, 230, 255): 7,
}


# ── Pure sorting ──────────────────────────────────────────────────────────────
def item_name(item) -> str:
    name = item.get("display_name")
    if name:
        return str(name)
    if item.get("item_class") == "cargo":
        return str(item.get("resource", item.get("item_type", "?"))
                   ).replace("_", " ").capitalize()
    return str(item.get("item_type", "?"))


def rarity_rank(item) -> int:
    """Position on the rarity ladder; -1 for an item with no rarity."""
    name = str(item.get("rarity_color") or item.get("rarity") or "").lower()
    if name in RARITIES:
        return RARITIES.index(name)
    rgb = item.get("color_rgb")
    if isinstance(rgb, (list, tuple)) and len(rgb) >= 3:
        try:
            return _RARITY_RGB.get(tuple(int(c) for c in rgb[:3]), -1)
        except (TypeError, ValueError):
            return -1
    return -1


def quantity(item) -> int:
    try:
        if item.get("item_class") == "cargo":
            return max(0, int(item.get("amount", 0)))
        return max(1, int(item.get("_qty", item.get("stack_quantity", 1)) or 1))
    except (TypeError, ValueError):
        return 1


def sort_key(item, mode):
    pinned = 0 if item.get("pinned") else 1
    name = item_name(item).casefold()
    kind = _TYPE_RANK.get(classify.classify_item(item), len(TYPE_ORDER))
    if mode == "rarity":
        return (pinned, -rarity_rank(item), kind, name)
    if mode == "name":
        return (pinned, name, kind)
    if mode == "quantity":
        return (pinned, -quantity(item), kind, name)
    return (pinned, kind, name)                          # "type"


def hull_span(rows):
    """(start, end) of the HULL section's item rows in *rows*, or None."""
    start = next((i for i, row in enumerate(rows) if row[0] == HULL_KEY), None)
    if start is None:
        return None
    start += 1
    end = start
    while end < len(rows) and not str(rows[end][0]).startswith("hdr_"):
        end += 1
    return start, end


def sort_hull(rows, mode):
    """*rows* with the HULL section's item rows in *mode* order. Every other
    row keeps its place; a section with no items is returned as it was."""
    rows = list(rows)
    span = hull_span(rows)
    if span is None:
        return rows
    start, end = span
    block = rows[start:end]
    if not block or not all(isinstance(r[-1], dict) for r in block):
        return rows
    rows[start:end] = sorted(block, key=lambda r: sort_key(r[-1], mode))
    return rows


# ── State ─────────────────────────────────────────────────────────────────────
class SortState:
    def __init__(self, settings_path=None):
        self.mode = DEFAULT_MODE
        self.path = settings_path
        self.chips = {}                 # panel id -> chip rect (screen)
        self._load()

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as stream:
                mode = json.load(stream).get("hull_sort")
            if mode in MODES:
                self.mode = mode
        except Exception:
            pass

    def _save(self):
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"hull_sort": self.mode}),
                                 encoding="utf-8")
        except Exception:
            _log.exception("inventory-icons: could not save the sort mode")

    def cycle(self):
        self.mode = MODES[(MODES.index(self.mode) + 1) % len(MODES)]
        self._save()
        return self.mode


def invalidate(host):
    """Drop every cached row list so the lists rebuild in the new order."""
    host._inv_rows_cache_key = None
    for win in list(getattr(host, "_ship_windows", {}).values()):
        win.model = None
    trade = getattr(host, "_pilot_trade", None)
    if trade is not None and hasattr(trade, "hold_cache"):
        trade.hold_cache = (None, [])


# ── Wrappers ──────────────────────────────────────────────────────────────────
def make_regroup_wrapper(original, state):
    failed = [False]

    def regroup(rows):
        if not failed[0]:
            try:
                rows = sort_hull(rows, state.mode)
            except Exception:
                failed[0] = True
                _log.exception("inventory-icons: sorting failed; the game's"
                               " own order is used")
        return original(rows)

    regroup.__wrapped__ = original
    return regroup


def make_layer_key_wrapper(original, state):
    def layer_key(self):
        return tuple(original(self)) + (state.mode,)

    layer_key.__wrapped__ = original
    return layer_key


def _palette():
    import sys
    module = sys.modules.get("render_mixin")
    return (getattr(module, "_GM_STEEL_DIM", (46, 70, 104)),
            getattr(module, "_GM_ACCENT", (90, 211, 202)),
            getattr(module, "_GM_HEADER_BG", (11, 24, 43)),
            getattr(module, "_GM_TEXT", (219, 231, 237)))


def _paint_chip(host, pygame, screen, right, cy, height, label_text):
    steel, accent, back, text = _palette()
    font = host._inventory_font(10, bold=True)
    label = host._cached_label(label_text, text, font)
    pad = host._s(6)
    arrow = max(3, host._s(3))
    width = label.get_width() + pad * 2 + arrow * 2 + host._s(2)
    rect = pygame.Rect(right - width, cy - height // 2, width, height)
    pygame.draw.rect(screen, back, rect)
    pygame.draw.rect(screen, steel, rect, 1)
    screen.blit(label, (rect.x + pad, rect.centery - label.get_height() // 2))
    cx = rect.right - pad - arrow
    pygame.draw.polygon(screen, accent, [(cx - arrow, rect.centery - arrow // 2),
                                         (cx + arrow, rect.centery - arrow // 2),
                                         (cx, rect.centery + arrow // 2 + 1)])
    return rect


def _chip_width(host, label_text):
    font = host._inventory_font(10, bold=True)
    return (font.size(label_text)[0] + host._s(6) * 2
            + max(3, host._s(3)) * 2 + host._s(2))


def draw_header_chip(host, pygame, screen, panel_id, title, state):
    """The chip in the panel's title bar, left of its minimize button, so it
    is reachable however the list is scrolled. None when the bar has no room
    (a long window title) or the panel is minimized."""
    header = getattr(host, "_panel_header_rects", {}).get(panel_id)
    toggle = getattr(host, "_panel_toggle_rects", {}).get(panel_id)
    if header is None or toggle is None:
        return None
    if getattr(host, "_panels", {}).get(panel_id, {}).get("minimized"):
        return None
    right = toggle.left - host._s(5)
    title_font = host._inventory_font(11, bold=True)
    title_right = (header.x + host._s(17)
                   + title_font.size(str(title).lstrip("= ").strip().upper())[0])
    for label_text in (LABELS[state.mode], SHORT_LABELS[state.mode]):
        if right - _chip_width(host, label_text) >= title_right + host._s(8):
            height = max(host._s(12), header.h - host._s(10))
            return _paint_chip(host, pygame, screen, right, toggle.centery,
                               height, label_text)
    return None


def draw_hull_chip(host, pygame, screen, toggle, state):
    """Fallback chip on the HULL header row, left of its +/- toggle."""
    height = max(host._s(12), toggle.h - host._s(2))
    return _paint_chip(host, pygame, screen, toggle.left - host._s(5),
                       toggle.centery, height, LABELS[state.mode])


def make_panel_wrapper(original, state, pygame):
    failed = [False]

    def wrapper(self, ctx, panel_id, title, view, **kwargs):
        state.chips.pop(panel_id, None)
        result = original(self, ctx, panel_id, title, view, **kwargs)
        if failed[0]:
            return result
        try:
            chip = draw_header_chip(self, pygame, ctx.screen, panel_id, title,
                                    state)
            if chip is None:
                toggle = (kwargs.get("section_toggle_rects") or {}).get(HULL_KEY)
                if toggle is not None:
                    chip = draw_hull_chip(self, pygame, ctx.screen, toggle, state)
            if chip is not None:
                state.chips[panel_id] = chip
        except Exception:
            failed[0] = True
            _log.exception("inventory-icons: sort chip failed; not drawn")
        return result

    wrapper.__wrapped__ = original
    return wrapper


# ── Clicks ────────────────────────────────────────────────────────────────────
def _route_name(host, panel_id):
    if panel_id == "inventory":
        return "panel:inventory"
    for win in getattr(host, "_ship_windows", {}).values():
        if getattr(win, "panel_id", None) == panel_id:
            return win.window_id
    return None


def make_event_handler(state):
    pressed = [False]

    def on_event(host, pygame, event, screen):
        if (getattr(host, "_disconnected", False)
                or getattr(host, "_esc_menu_open", False)
                or getattr(host, "_options_open", False)):
            return None
        if getattr(event, "button", None) != 1:
            return None
        if event.type == pygame.MOUSEBUTTONUP:
            if pressed[0]:
                pressed[0] = False
                return True
            return None
        if event.type != pygame.MOUSEBUTTONDOWN or not state.chips:
            return None
        for panel_id, rect in list(state.chips.items()):
            if not rect.collidepoint(event.pos):
                continue
            name = _route_name(host, panel_id)
            panel = getattr(host, "_panel_full_rects", {}).get(panel_id)
            if name is None or (panel is not None
                                and not panel.collidepoint(event.pos)):
                state.chips.pop(panel_id, None)
                return None
            windows = getattr(host, "_gui_windows", None)
            try:
                if (windows is not None and not windows.route_pointer(
                        event.pos, focus=False).allows(name)):
                    return None
            except Exception:
                pass
            state.cycle()
            invalidate(host)
            pressed[0] = True
            return True
        return None

    return on_event
