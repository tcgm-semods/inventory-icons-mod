"""Build a ShipInventoryView-shaped object from ``(row_key, text, item)`` rows
without importing the game."""
from typing import NamedTuple


class View(NamedTuple):
    rows: list
    lines: list
    click_map: dict
    row_keys: list
    section_states: dict
    group_states: dict | None = None
    group_children: dict | None = None
    folded_groups: dict | None = None


def make_view(spec, colour=(200, 200, 200)):
    return View(
        rows=[],
        lines=[(text, colour, False, 0, 0, None) for _, text, _ in spec],
        click_map={key: item for key, _, item in spec},
        row_keys=[key for key, _, _ in spec],
        section_states={},
    )
