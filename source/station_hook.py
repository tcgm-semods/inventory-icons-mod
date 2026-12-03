"""Hook for the player-station Storage tab.

Unlike the ship inventory, the station overlay is one very large method that
builds each row's text inline and renders it with ``font.render`` directly, so
there is no label-cache seam to reuse. Instead, while ``_draw_station_overlay``
runs on its Storage tab, ``self._F`` hands out thin proxies of the game's fonts.
A proxy's ``render`` passes everything through untouched except the two row
shapes below, which it turns into an icon-composited label:

    " ● 1,520  Metal Foundry"     cargo row, equippable (● equipped / ○ stored)
    "   1,520  Metal"             cargo row, not equippable
    " ● [2]  Overclock"           station plugin slot

The item behind a cargo row is found in the game's own row list
(``_ps_storage_rows_cache``) by name. If the game changes its row text, the
patterns stop matching and the tab simply draws as it always did.
"""
from __future__ import annotations

import logging
import re

from . import classify

_log = logging.getLogger("star_empire_mod.inventory-icons")

_CARGO = re.compile(r"^( +)(?:([●○]) )?(\d[\d,]*)  (.+)$", re.S)
_PLUGIN = re.compile(r"^ ([●○]) \[(\d+)\]  (.+)$", re.S)
_HQ_SUFFIX = re.compile(r"(?:  \[[^\]]*HQ-bound\])+$")
_GREEN_BLIP = (60, 200, 120)
_MISSING = object()


def _entry_name(entry):
    name = entry.get("display_name")
    if name:
        return str(name)
    raw = entry.get("item_type", entry.get("item_key", "?"))
    return str(raw).replace("_", " ").title()


def classify_entry(entry) -> str:
    """Icon key for one station storage row (the game's own row dict)."""
    if not isinstance(entry, dict):
        return classify.DEFAULT_ICON
    if (not str(entry.get("item_key", "")).startswith("item:")
            and not entry.get("item_category") and not entry.get("item_class")):
        # A raw station resource row: item_key / item_type is the resource.
        return classify.classify_item({
            "item_class": "cargo",
            "resource": entry.get("item_type", entry.get("item_key", ""))})
    return classify.classify_item(entry)


class _FontProxy:
    """Delegates to a pygame Font; only ``render`` is intercepted."""
    __slots__ = ("_font", "_render_hook")

    def __init__(self, font, render_hook):
        self._font = font
        self._render_hook = render_hook

    def render(self, text, antialias, colour, *args, **kwargs):
        surface = self._render_hook(self._font, text, colour)
        if surface is not None:
            return surface
        return self._font.render(text, antialias, colour, *args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._font, name)


class StationIcons:
    def __init__(self, pygame, library, mark_static=None):
        self._pg = pygame
        self._library = library
        self._mark_static = mark_static
        self._proxies = {}              # id(font) -> (font, proxy), kept alive
        self._names = (None, {})        # (rows list, name -> entry)
        self.host = None

    # -- name -> game row ------------------------------------------------------
    def _entry_for(self, name):
        rows = getattr(self.host, "_ps_storage_rows_cache", None)
        if not isinstance(rows, list):
            return None
        source, index = self._names
        if source is not rows:
            index = {}
            for entry in rows:
                if isinstance(entry, dict) and entry.get("_kind") == "cargo":
                    index.setdefault(_entry_name(entry), entry)
            self._names = (rows, index)
        return index.get(name)

    # -- the font hook ---------------------------------------------------------
    def render(self, font, text, colour):
        if not isinstance(text, str):
            return None
        if text.strip() == classify.BLIP_EQUIPPED and tuple(colour[:3]) == _GREEN_BLIP:
            # The game repaints an equipped row's circle green over the text;
            # the icon already carries the equipped dot, so draw nothing.
            return self._pg.Surface(font.size(text), self._pg.SRCALPHA)
        if len(text) < 5:
            return None
        plugin = _PLUGIN.match(text)
        if plugin:
            blip, slot, rest = plugin.groups()
            state = (classify.STATE_EQUIPPED if blip == classify.BLIP_EQUIPPED
                     else classify.STATE_EMPTY)
            tokenised = (" " + classify.token_char("layers", state)
                         + f" [{slot}]  {rest}")
            return self._compose(font, tokenised, colour)
        cargo = _CARGO.match(text)
        if not cargo:
            return None
        lead, blip, qty, rest = cargo.groups()
        name = _HQ_SUFFIX.sub("", rest)
        entry = self._entry_for(name)
        if entry is None:
            return None
        if blip == classify.BLIP_EQUIPPED:
            state = classify.STATE_EQUIPPED
        else:
            state = classify.STATE_HOLD
        tokenised = (" " + classify.token_char(classify_entry(entry), state)
                     + f" {qty}  {rest}")
        return self._compose(font, tokenised, colour)

    def _compose(self, font, tokenised, colour):
        index = classify.find_token(tokenised)
        if index < 0:
            return None
        try:
            return self._library.label(
                tokenised, colour, font, index, self._mark_static)
        except Exception:
            _log.exception("inventory-icons: station label failed")
            return None

    # -- install around one overlay draw --------------------------------------
    def proxy(self, font):
        cached = self._proxies.get(id(font))
        if cached is None or cached[0] is not font:
            if len(self._proxies) > 64:
                self._proxies.clear()
            cached = (font, _FontProxy(font, self.render))
            self._proxies[id(font)] = cached
        return cached[1]


def make_overlay_wrapper(original, icons):
    def wrapper(self, ctx, *args, **kwargs):
        if getattr(self, "_ps_tab", None) != "Storage":
            return original(self, ctx, *args, **kwargs)
        real_F = getattr(self, "_F", None)
        if real_F is None:
            return original(self, ctx, *args, **kwargs)
        previous = self.__dict__.get("_F", _MISSING)
        icons.host = self

        def proxied(*a, **k):
            return icons.proxy(real_F(*a, **k))

        self.__dict__["_F"] = proxied
        try:
            return original(self, ctx, *args, **kwargs)
        finally:
            if previous is _MISSING:
                self.__dict__.pop("_F", None)
            else:
                self.__dict__["_F"] = previous

    wrapper.__wrapped__ = original
    return wrapper
