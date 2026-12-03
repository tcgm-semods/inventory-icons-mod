"""Hook for the ship inventory panels (player inventory + every hangar window).

``HangarInventoryMixin._draw_ship_inventory_panel`` is the one renderer all of
them draw through. The wrapper below:

  1. swaps each row's leading state circle for an icon token (the game's own row
     model, search, folding, drag and context menus never see the change: only
     the text handed to the renderer differs),
  2. does the same for live rows (``live_text``) and rank spans (``color_spans``),
  3. for the duration of that one draw call, routes labels that carry a token
     through the icon compositor.
"""
from __future__ import annotations

import logging
from collections import OrderedDict
from contextlib import contextmanager

from . import classify

_log = logging.getLogger("star_empire_mod.inventory-icons")
_MISSING = object()
_MEMO_MAX = 24


class _Memo:
    """id()-keyed cache that keeps its keys alive, so a recycled id can never
    hand back another object's result."""

    def __init__(self):
        self._entries = OrderedDict()

    def get(self, source):
        entry = self._entries.get(id(source))
        if entry is not None and entry[0] is source:
            return entry[1]
        return None

    def put(self, source, value):
        self._entries[id(source)] = (source, value)
        while len(self._entries) > _MEMO_MAX:
            self._entries.popitem(last=False)
        return value


def _item_of(click_map, row_key):
    item = (click_map or {}).get(row_key)
    if isinstance(item, dict) and "_inventory_section" in item:
        return None
    return item if isinstance(item, dict) else None


@contextmanager
def label_override(host, library, mark_static=None):
    """Make ``host._cached_label`` / ``_cached_live_label`` composite icon rows
    while the block runs (and only then)."""
    saved = {}

    def route(original, live):
        def label(text, color, font=None):
            if isinstance(text, str):
                index = classify.find_token(text)
                if index >= 0:
                    face = font if font is not None else host._F(11)
                    try:
                        return library.label(
                            text, color, face, index,
                            None if live else mark_static)
                    except Exception:
                        _log.exception("inventory-icons: label compose failed")
                        text = text[:index] + " " + text[index + 1:]
            return original(text, color, font) if font is not None \
                else original(text, color)
        return label

    for name, live in (("_cached_label", False), ("_cached_live_label", True)):
        original = getattr(host, name, None)
        if original is None:
            continue
        saved[name] = host.__dict__.get(name, _MISSING)
        host.__dict__[name] = route(original, live)
    try:
        yield
    finally:
        for name, previous in saved.items():
            if previous is _MISSING:
                host.__dict__.pop(name, None)
            else:
                host.__dict__[name] = previous


def make_panel_wrapper(original, library, mark_static=None):
    views = _Memo()
    spans = _Memo()
    failed = [False]

    def tokenized_view(view):
        cached = views.get(view)
        if cached is not None:
            return cached
        lines = []
        for row_key, line in zip(view.row_keys, view.lines):
            if line[2]:                         # a bar row has no circle
                lines.append(line)
                continue
            item = _item_of(view.click_map, row_key)
            lines.append((classify.tokenize(line[0], row_key, item),)
                         + tuple(line[1:]))
        return views.put(view, view._replace(lines=lines))

    def tokenized_spans(color_spans, click_map):
        cached = spans.get(color_spans)
        if cached is not None:
            return cached
        out = {}
        for row_key, segments in color_spans.items():
            if not segments:
                out[row_key] = segments
                continue
            first = segments[0]
            item = _item_of(click_map, row_key)
            out[row_key] = (
                (classify.tokenize(first[0], row_key, item),) + tuple(first[1:]),
            ) + tuple(segments[1:])
        return spans.put(color_spans, out)

    def tokenized_live(live_text, click_map):
        return {
            row_key: (lambda fn=fn, rk=row_key, it=_item_of(click_map, row_key):
                      classify.tokenize(fn(), rk, it))
            for row_key, fn in live_text.items()
        }

    def wrapper(self, ctx, panel_id, title, view, **kwargs):
        if failed[0]:
            return original(self, ctx, panel_id, title, view, **kwargs)
        try:
            new_view = tokenized_view(view)
            if kwargs.get("live_text"):
                kwargs["live_text"] = tokenized_live(
                    kwargs["live_text"], view.click_map)
            if kwargs.get("color_spans"):
                kwargs["color_spans"] = tokenized_spans(
                    kwargs["color_spans"], view.click_map)
        except Exception:
            failed[0] = True
            _log.exception("inventory-icons: could not prepare inventory rows;"
                           " showing the game's own rows")
            return original(self, ctx, panel_id, title, view, **kwargs)
        with label_override(self, library, mark_static):
            return original(self, ctx, panel_id, title, new_view, **kwargs)

    wrapper.__wrapped__ = original
    return wrapper
