"""Hook for the pilot trade window (``player_trade``).

Its three columns (your hold, what you give, what you get) are drawn by one
function, ``_draw_rows``, from rows whose text already starts with the same
``○`` circle the Ship Inventory uses. While that function runs, the module's
``side_rows`` hands out the same rows with the circle swapped for an icon
token, and the window's label cache composites it (see ``panel_hook``). Hit
testing, drag and drop and selection use their own calls to ``side_rows`` and
never see the change.
"""
from __future__ import annotations

import logging

from . import classify, panel_hook

_log = logging.getLogger("star_empire_mod.inventory-icons")


def tokenize_rows(rows):
    """``side_rows`` output with each row's circle turned into an icon token."""
    out = []
    for row in rows:
        if len(row) != 7:
            out.append(row)
            continue
        key, text, colour, suffix, suffix_kind, dim, item = row
        out.append((key, classify.tokenize(text, key, item), colour, suffix,
                    suffix_kind, dim, item))
    return out


def make_rows_wrapper(module, original, library, mark_static=None):
    failed = [False]

    def wrapper(window, screen, current, side, area, fonts, mouse):
        if failed[0]:
            return original(window, screen, current, side, area, fonts, mouse)
        real_side_rows = module.side_rows

        def side_rows(win, which):
            try:
                return tokenize_rows(real_side_rows(win, which))
            except Exception:
                failed[0] = True
                _log.exception("inventory-icons: trade rows failed; showing"
                               " the game's own rows")
                return real_side_rows(win, which)

        module.side_rows = side_rows
        try:
            with panel_hook.label_override(window, library, mark_static):
                return original(window, screen, current, side, area, fonts,
                                mouse)
        finally:
            module.side_rows = real_side_rows

    wrapper.__wrapped__ = original
    return wrapper
