"""Hook for item links in chat (``SolarSystemWindow._chat_link_line``).

The game draws a wrapped chat line that holds item links as one picture plus
the x range of each link (its click target). The replacement below builds the
same ``(text, colour, picture, spans)`` tuple, but puts the item's icon in
front of each link's name, inside the link's own span, so clicking the icon
opens the item popup too. The line's ``text`` stays the plain text.
Any failure falls back to the game's own drawing.
"""
from __future__ import annotations

import logging

from . import classify

_log = logging.getLogger("star_empire_mod.inventory-icons")


def link_item(link) -> dict:
    """An inventory-style item dict for a chat link ``(class, type, rarity,
    name)``."""
    item_class, item_type, _rarity, name = link
    return {"item_category": item_class, "item_class": item_class,
            "item_type": item_type, "display_name": name}


def make_link_line_wrapper(original, library, pygame, mark_static=None):
    failed = [False]

    # Game 0.5.921+ passes ``carried`` (the row's first run is the rest of a
    # link cut by the row break above) and wants spans ``(x0, x1, link,
    # carried)``. Older games pass neither and want 3-field spans.
    def wrapper(self, runs, colour, font, *extra, **kwargs):
        if failed[0]:
            return original(self, runs, colour, font, *extra, **kwargs)
        try:
            carried = extra[0] if extra else kwargs.get("carried")
            return _build(self, runs, colour, font, carried)
        except Exception:
            failed[0] = True
            _log.exception("inventory-icons: chat links failed; showing the"
                           " game's own")
            return original(self, runs, colour, font, *extra, **kwargs)

    def _build(self, runs, colour, font, carried=None):
        text = "".join(run_text for run_text, _ in runs)
        height = max(1, font.size("Ag")[1])
        size = max(8, min(height - 1, 16))
        cell = size + 3
        pieces, x, spans = [], 0, []
        for index, (run_text, link) in enumerate(runs):
            continued = bool(carried and index == 0)
            ink = self._chat_link_colour(link) if link else colour
            glyphs = font.render(run_text, True, ink)
            if link:
                # The rest of a link cut by a row break has its icon on the
                # row above.
                icon = None if continued else library.icon(
                    classify.classify_item(link_item(link)), size, ink)
                start = x
                if icon is not None:
                    pieces.append((icon, (x, (height - size) // 2)))
                    x += cell
                pieces.append((glyphs, (x, 0)))
                x += glyphs.get_width()
                spans.append((start, x, link) if carried is None
                             else (start, x, link, continued))
            else:
                pieces.append((glyphs, (x, 0)))
                x += glyphs.get_width()
        picture = pygame.Surface((max(1, x), height), pygame.SRCALPHA)
        for surface, position in pieces:
            # Pieces never overlap; MAX copies each one's pixels exactly (an
            # ordinary blit would darken the antialiased edges).
            picture.blit(surface, position, special_flags=pygame.BLEND_RGBA_MAX)
        if mark_static is not None:
            mark_static(picture)
        return text, colour, picture, tuple(spans)

    wrapper.__wrapped__ = original
    return wrapper
