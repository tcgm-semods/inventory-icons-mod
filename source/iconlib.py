"""Load the icon masks and composite ``[icon] text`` row labels.

The game draws every inventory row as one cached text surface. A row whose
leading circle was swapped for an icon token (see classify.tokenize) is rendered
here instead: the text on either side of the token is drawn with the row's own
font, and the tinted icon goes in the gap, so the game's scrolling, clipping,
fading and GPU-atlas handling all see an ordinary label and need no changes.
"""
from __future__ import annotations

import logging
import os
from collections import OrderedDict

from . import classify

_log = logging.getLogger("star_empire_mod.inventory-icons")

_EQUIPPED_DOT = (90, 225, 150)
_EMPTY_ALPHA = 90
_CACHE_MAX = 700


class IconLibrary:
    """White-on-transparent masks, scaled and tinted on demand (cached)."""

    def __init__(self, pygame, icons_dir):
        self._pg = pygame
        self._masks = {}
        self._scaled = {}
        self._tinted = OrderedDict()
        self._labels = OrderedDict()
        missing = []
        for key in classify.ICON_ORDER:
            path = os.path.join(str(icons_dir), key + ".png")
            try:
                self._masks[key] = pygame.image.load(path).convert_alpha()
            except Exception:
                missing.append(key)
        if missing:
            _log.warning("inventory-icons: missing icons %s", ", ".join(missing))

    def __bool__(self):
        return bool(self._masks)

    def icon(self, key, size, colour, alpha=255):
        """The icon *key* at *size* px, tinted to *colour* (RGB)."""
        mask = self._masks.get(key) or self._masks.get(classify.DEFAULT_ICON)
        if mask is None:
            return None
        rgb = tuple(int(c) for c in colour[:3])
        cache_key = (key, size, rgb, alpha)
        surface = self._tinted.get(cache_key)
        if surface is not None:
            self._tinted.move_to_end(cache_key)
            return surface
        scaled = self._scaled.get((key, size))
        if scaled is None:
            scaled = self._pg.transform.smoothscale(mask, (size, size))
            self._scaled[(key, size)] = scaled
        surface = scaled.copy()
        surface.fill(rgb + (alpha,), special_flags=self._pg.BLEND_RGBA_MULT)
        self._tinted[cache_key] = surface
        while len(self._tinted) > _CACHE_MAX:
            self._tinted.popitem(last=False)
        return surface

    def glyph(self, key, size, colour, mark_static=None):
        """A square surface holding just the tinted icon (cached; for slots
        that show an icon where the game drew a text abbreviation)."""
        rgb = tuple(int(c) for c in colour[:3])
        cache_key = ("glyph", key, size, rgb)
        surface = self._labels.get(cache_key)
        if surface is not None:
            self._labels.move_to_end(cache_key)
            return surface
        icon = self.icon(key, size, rgb)
        if icon is None:
            return None
        surface = icon.copy()
        if mark_static is not None:
            mark_static(surface)
        self._labels[cache_key] = surface
        while len(self._labels) > _CACHE_MAX:
            self._labels.popitem(last=False)
        return surface

    def label(self, text, colour, font, tok_index, mark_static=None):
        """The composited surface for *text*, whose token is at *tok_index*.

        Same height as ``font.render(text)`` (the font's line height), so the
        game's row layout is unaffected; see ``_compose`` for the width.
        """
        key = (text, tuple(colour), id(font))
        surface = self._labels.get(key)
        if surface is not None:
            self._labels.move_to_end(key)
            return surface
        surface = self._compose(text, colour, font, tok_index)
        if mark_static is not None:
            mark_static(surface)
        self._labels[key] = surface
        while len(self._labels) > _CACHE_MAX:
            self._labels.popitem(last=False)
        return surface

    def _compose(self, text, colour, font, tok_index):
        pg = self._pg
        icon_key, state = classify.decode_token(text[tok_index])
        left = text[:tok_index]
        right = text[tok_index + 1:]
        if right.startswith(" "):
            right = right[1:]            # the single space tokenize() added
        left_w = font.size(left)[0] if left else 0
        height = font.size("Ag")[1]
        # Nearly the full line height, with a small gap before the name. The
        # game advances a row's following segments by this surface's real
        # width, and clips by the row, so being a few px wider than the plain
        # circle it replaces is harmless.
        size = max(8, min(height - 1, 16))
        cell = size + 4
        right_w = font.size(right)[0] if right else 0
        surface = pg.Surface((max(1, left_w + cell + right_w), height),
                             pg.SRCALPHA)
        rgba = tuple(colour) if len(colour) > 3 else tuple(colour) + (255,)
        if left.strip():
            surface.blit(font.render(left, True, rgba), (0, 0))
        if right:
            surface.blit(font.render(right, True, rgba), (left_w + cell, 0))

        alpha = _EMPTY_ALPHA if state == classify.STATE_EMPTY else 255
        icon = self.icon(icon_key, size, rgba, alpha)
        if icon is not None:
            x = left_w
            y = (height - size) // 2
            surface.blit(icon, (x, y))
            if state == classify.STATE_EQUIPPED:
                radius = max(2, size // 6)
                centre = (x + size - radius + 1, y + size - radius + 1)
                pg.draw.circle(surface, (8, 16, 28, 255), centre, radius + 1)
                pg.draw.circle(surface, _EQUIPPED_DOT + (255,), centre, radius)
        return surface
