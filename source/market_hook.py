"""Hook for the Global Market window (``market.MarketMixin._draw_market``).

The window paints its panel once into a cached surface and labels every row
with ``self._cached_label(text, colour, font)``. While it does, that call is
routed here: a label that is exactly an item name from the market's own data
(a listing, a group or an offer, or a name the game cut short with "…") gets
that item's icon in front of it. Everything else is passed through untouched,
so the layout, hit rectangles and clicks are the game's own.
"""
from __future__ import annotations

import logging

from . import classify

_log = logging.getLogger("star_empire_mod.inventory-icons")
_MISSING = object()
_RESOURCE_CATEGORIES = ("resource", "cargo")


def market_item(row) -> dict:
    """An inventory-style item dict for one market row (category, type, name)."""
    category = str(row.get("category") or "").strip().lower()
    item_type = row.get("item_type")
    name = row.get("item_name")
    if category in _RESOURCE_CATEGORIES:
        return {"item_class": "cargo", "resource": item_type,
                "item_type": item_type, "display_name": name}
    return {"item_category": category, "item_type": item_type,
            "display_name": name}


def build_index(data) -> dict:
    """item name -> icon key, from every row and offer in the market data."""
    index = {}
    for row in (data or {}).get("rows", ()) or ():
        if not isinstance(row, dict):
            continue
        for entry in (row, *(row.get("offers") or ())):
            if isinstance(entry, dict) and entry.get("item_name"):
                name = str(entry["item_name"])
                index.setdefault(name, classify.classify_item(
                    market_item(dict(row, **entry) if entry is not row
                                else row)))
    return index


def lookup(index, text):
    icon = index.get(text)
    if icon is None and len(text) > 1 and text.endswith("…"):
        stem = text[:-1].rstrip()
        if stem:
            icon = next((value for name, value in index.items()
                         if name.startswith(stem)), None)
    return icon


def make_market_wrapper(original, library, mark_static=None):
    failed = [False]

    def wrapper(self, screen):
        if failed[0] or not getattr(self, "_market_open", False):
            return original(self, screen)
        real = self._cached_label
        previous = self.__dict__.get("_cached_label", _MISSING)
        built = []
        skip = set(getattr(self, "_market_categories", ()) or ())

        def label(text, color, font=None):
            if font is not None and isinstance(text, str) and text \
                    and text not in skip:
                try:
                    if not built:
                        built.append(build_index(
                            getattr(self, "_market_data", None)))
                    icon = lookup(built[0], text)
                    if icon is not None:
                        tokenised = (classify.token_char(
                            icon, classify.STATE_HOLD) + " " + text)
                        return library.label(tokenised, color, font, 0,
                                             mark_static)
                except Exception:
                    failed[0] = True
                    _log.exception("inventory-icons: market labels failed;"
                                   " showing the game's own")
            return real(text, color, font) if font is not None \
                else real(text, color)

        self.__dict__["_cached_label"] = label
        try:
            return original(self, screen)
        finally:
            if previous is _MISSING:
                self.__dict__.pop("_cached_label", None)
            else:
                self.__dict__["_cached_label"] = previous

    wrapper.__wrapped__ = original
    return wrapper
