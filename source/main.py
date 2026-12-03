"""Inventory Icons: item-type icons in place of the plain state circles.

Stage 1 of the inventory overhaul. Every inventory-style list shows a small
icon for what an item *is* (weapon, engine, shield, drone, resource, plugin ...)
tinted to its rarity colour, instead of a bare circle:

  * Ship Inventory and every hangar / stored-ship inventory window
    (``panel_hook``).
  * The player-station Storage tab, cargo rows and station plugin slots
    (``station_hook``).
  * The pilot trade window (``trade_hook``), the Global Market (``market_hook``),
    item links in chat (``chat_hook``) and the Quick Actions hotbar, where the
    icon replaces the name abbreviation (``hotbar_hook``).

Sorting: a chip in the panel's title bar (left of its minimize button) cycles the hold's order
(type, rarity, name, quantity) in the player inventory, hangar windows and the
trade window (``sort_hook``); pinned stacks always stay on top.

An equipped item keeps a small green dot on its icon; an empty slot shows the
slot's icon dimmed. Nothing about how the lists work changes: the game's own row
model, search, folding, drag and drop and context menus are untouched, so the
mod stays compatible across game updates. Each surface installs on its own, and
a surface the running game build does not have (or that fails) is skipped with a
log line instead of taking the rest down.
"""
import logging
import os
import sys

from . import (chat_hook, hotbar_hook, iconlib, market_hook, panel_hook,
               sort_hook, station_hook, trade_hook)

_log = logging.getLogger("star_empire_mod.inventory-icons")
_install_path = [None]
_installed = []          # (class, attribute name, original) to restore
_sort = [sort_hook.SortState(None)]


def _mark_static():
    module = sys.modules.get("gl_ui_renderer")
    return getattr(module, "mark_static_surface", None)


def _patch(cls, name, build):
    """Replace ``cls.name`` with ``build(original)`` if the game has it."""
    original = getattr(cls, name, None)
    if original is None:
        _log.warning("inventory-icons: %s has no %s; surface skipped",
                     cls.__name__, name)
        return False
    setattr(cls, name, build(original))
    _installed.append((cls, name, original))
    return True


def _on_startup(host, pygame, screen):
    icons_dir = os.path.join(
        str(_install_path[0]), "mod", "inventory_icons", "icons")
    library = iconlib.IconLibrary(pygame, icons_dir)
    if not library:
        _log.error("inventory-icons: no icons found in %s; mod inactive",
                   icons_dir)
        return
    mark_static = _mark_static()
    cls = type(host)
    _patch(cls, "_draw_ship_inventory_panel",
           lambda original: panel_hook.make_panel_wrapper(
               original, library, mark_static))
    _patch(cls, "_draw_station_overlay",
           lambda original: station_hook.make_overlay_wrapper(
               original, station_hook.StationIcons(
                   pygame, library, mark_static)))
    _patch(cls, "_draw_ship_inventory_panel",
           lambda original: sort_hook.make_panel_wrapper(
               original, _sort[0], pygame))
    _patch(cls, "_inv_search_layer_key",
           lambda original: sort_hook.make_layer_key_wrapper(
               original, _sort[0]))
    groups = sys.modules.get("inventory_groups")
    if groups is not None:
        _patch(groups, "regroup",
               lambda original: sort_hook.make_regroup_wrapper(
                   original, _sort[0]))
    else:
        _log.warning("inventory-icons: inventory_groups not loaded;"
                     " sorting skipped")
    _patch(cls, "_draw_market",
           lambda original: market_hook.make_market_wrapper(
               original, library, mark_static))
    _patch(cls, "_draw_hotbar",
           lambda original: hotbar_hook.make_hotbar_wrapper(
               original, library, mark_static))
    _patch(cls, "_chat_link_line",
           lambda original: chat_hook.make_link_line_wrapper(
               original, library, pygame, mark_static))
    trade = sys.modules.get("player_trade")
    if trade is not None:
        _patch(trade, "_draw_rows",
               lambda original: trade_hook.make_rows_wrapper(
                   trade, original, library, mark_static))
    else:
        _log.warning("inventory-icons: player_trade not loaded;"
                     " trade window skipped")
    _log.info("inventory-icons: %d surface(s) active", len(_installed))


def _on_shutdown(*_args, **_kwargs):
    while _installed:
        cls, name, original = _installed.pop()
        setattr(cls, name, original)


def apply(api):
    _install_path[0] = api.install_path
    _sort[0] = sort_hook.SortState(getattr(api, "settings_path", None))
    api.logger.info("inventory-icons %s loaded", api.version)
    api.on("client.startup", _on_startup)
    api.on("client.event", sort_hook.make_event_handler(_sort[0]))
    api.on("loader.shutdown", _on_shutdown)
