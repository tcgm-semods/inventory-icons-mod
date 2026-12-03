"""Hook for the Quick Actions hotbar (``SolarSystemWindow._draw_hotbar``).

Each bound slot prints a short abbreviation of the item's name ("FMI") in the
item's colour. The abbreviation goes through ``self._cached_label`` without
saying which slot it is for, so the wrapper works the slots out the way the
game does (the same abbreviation, the same colour, in slot order) and, for
each label that matches the next bound slot, returns the item's icon in place
of the abbreviation. The icon is exactly as tall as the text it replaces, so
the slot's layout does not move. Anything that does not match is the game's
own label. The retained hotbar layer is keyed on the binding's own fields,
which decide the icon, so it repaints exactly when it should.
"""
from __future__ import annotations

import logging
from collections import deque

from . import classify

_log = logging.getLogger("star_empire_mod.inventory-icons")
_MISSING = object()
_DEFAULT_COLOUR = (255, 200, 120)


def abbreviation(binding) -> str:
    """The text the game draws for a slot (render_mixin._draw_hotbar)."""
    words = [w for w in (binding.get("display_name", "") or "").split() if w]
    return "".join(w[0] for w in words[:3]).upper() if words else "?"


def slot_colour(binding) -> tuple:
    return tuple(binding.get("color_rgb") or _DEFAULT_COLOUR)


def make_hotbar_wrapper(original, library, mark_static=None):
    failed = [False]

    def wrapper(self, ctx, *args, **kwargs):
        if failed[0]:
            return original(self, ctx, *args, **kwargs)
        try:
            pending = deque(
                (abbreviation(b), slot_colour(b), b)
                for b in self._hotbar_shown_slots() if isinstance(b, dict))
        except Exception:
            failed[0] = True
            _log.exception("inventory-icons: hotbar slots unreadable;"
                           " showing the game's own labels")
            return original(self, ctx, *args, **kwargs)
        real = self._cached_label
        previous = self.__dict__.get("_cached_label", _MISSING)

        def label(text, color, font=None):
            if pending and font is not None and text == pending[0][0] \
                    and tuple(color) == pending[0][1]:
                binding = pending.popleft()[2]
                try:
                    height = (font.get_height() if hasattr(font, "get_height")
                              else font.size("Ag")[1])
                    surface = library.glyph(
                        classify.classify_item(binding), max(8, height),
                        color, mark_static)
                    if surface is not None:
                        return surface
                except Exception:
                    failed[0] = True
                    _log.exception("inventory-icons: hotbar icon failed")
            return real(text, color, font) if font is not None \
                else real(text, color)

        self.__dict__["_cached_label"] = label
        try:
            return original(self, ctx, *args, **kwargs)
        finally:
            if previous is _MISSING:
                self.__dict__.pop("_cached_label", None)
            else:
                self.__dict__["_cached_label"] = previous

    wrapper.__wrapped__ = original
    return wrapper
