"""Map an inventory row / item dict to an icon key. Pure: no pygame.

The server owns the item taxonomy and can add categories without a client
update, so classification is layered and never fails:

  1. the item's ``item_category`` (weapon, drone, shield, ...)
  2. the item's ``item_class`` (equipped slots: engine, energy, solar_panel, ...)
  3. keywords in the item's type / display name (``extractor``, ``blueprint``)
  4. a generic crate icon

A row with no item (an empty slot) is classified from its row key instead, so
an empty "Engine" slot still shows the engine icon, dimmed.
"""
from __future__ import annotations

# Icon keys == file stems in icons/ (Feather names with "-" -> "_").
ICON_ORDER = (
    "crosshair", "navigation", "tool", "radio", "send", "cpu", "aperture",
    "sliders", "star", "fast_forward", "shield", "zap", "sun", "anchor",
    "wind", "layers", "disc", "trending_up", "gift", "package", "hexagon",
    "award", "file_text", "server", "shopping_bag", "box", "inbox",
    "droplet", "battery", "database",
)
DEFAULT_ICON = "box"

CATEGORY_ICONS = {
    "weapon": "crosshair", "turret": "crosshair", "station_weapon": "crosshair",
    "missile": "navigation",
    "turret_upgrade": "tool", "gizmo": "tool", "equipment": "tool",
    "drone": "radio", "fitted_drone": "radio",
    "fighter": "send",
    "fabricator": "cpu",
    "warper": "aperture",
    "controller": "sliders",
    "class_skill": "star",
    "engine": "fast_forward", "thruster": "fast_forward",
    "shield": "shield", "station_shield": "shield",
    "energy": "zap", "energy_core": "zap",
    "capacitor": "battery", "energy_capacitor": "battery",
    "shield_charger": "battery",
    "solar_panel": "sun",
    "tractor": "anchor",
    "slipstream": "wind",
    "ship_plugin": "layers", "equipped_plugin": "layers", "plugin": "layers",
    "station_plugin": "layers",
    "token": "disc",
    "booster": "trending_up",
    "lootbox": "gift",
    "packaged_ship": "package",
    "resource": "hexagon", "cargo": "hexagon",
    "scoop": "inbox", "scoop_cargo_item": "inbox",
    "curio": "award",
    "blueprint": "file_text",
    "station_module": "server", "module": "server",
    "commodity": "shopping_bag", "goods": "shopping_bag",
}

# Classes too generic to say anything ("cargo_item" is every hold item).
_GENERIC_CLASSES = {"cargo_item", "cargo_summary", "scoop_cargo_summary",
                    "thing", ""}

# (keyword, icon): first hit wins, matched against item_type + display_name.
KEYWORD_ICONS = (
    ("blueprint", "file_text"),
    ("lootbox", "gift"), ("loot box", "gift"), ("crate", "gift"),
    ("booster", "trending_up"),
    ("missile", "navigation"), ("torpedo", "navigation"), ("rocket", "navigation"),
    ("drone", "radio"),
    ("fighter", "send"),
    ("fabricator", "cpu"), ("microchip", "cpu"), ("processor", "cpu"),
    ("jump drive", "aperture"), ("warp", "aperture"),
    ("shield", "shield"),
    ("capacitor", "battery"), ("battery", "battery"),
    ("solar", "sun"),
    ("reactor", "zap"), ("energy", "zap"), ("generator", "zap"),
    ("engine", "fast_forward"), ("thruster", "fast_forward"),
    ("tractor", "anchor"),
    ("plugin", "layers"),
    ("token", "disc"), ("coin", "disc"),
    ("cannon", "crosshair"), ("gun", "crosshair"), ("laser", "crosshair"),
    ("beam", "crosshair"), ("turret", "crosshair"), ("railgun", "crosshair"),
    ("extractor", "server"), ("drill", "server"), ("harvester", "server"),
    ("cutter", "server"), ("foundry", "server"), ("smelter", "server"),
    ("kiln", "server"), ("refinery", "server"), ("mill", "server"),
    ("works", "server"), ("plant", "server"), ("press", "server"),
    ("hydroponics", "server"), ("factory", "server"), ("station", "server"),
    ("oil", "droplet"), ("fuel", "droplet"), ("promethium", "droplet"),
)

RESOURCE_ICONS = {
    "oil": "droplet", "fuel": "droplet", "promethium": "droplet",
    "energy": "battery",
}

# Row-key prefixes for rows that carry no item (empty slots).
_ROW_KEY_ICONS = (
    ("wpn_", "crosshair"),
    ("plugin_", "layers"),
    ("scoop_cargo", "inbox"),
    ("fabricator_", "cpu"),
    ("solar_", "sun"),
    ("drone_", "radio"),
    ("builtin_", "tool"),
    ("cargo_", "box"),
)


def _norm(value) -> str:
    return str(value or "").strip().lower()


def _by_keywords(item: dict) -> str | None:
    haystack = (_norm(item.get("item_type")) + " "
                + _norm(item.get("display_name")))
    for keyword, icon in KEYWORD_ICONS:
        if keyword in haystack:
            return icon
    return None


def classify_item(item) -> str:
    """The icon key for one inventory item dict (never raises)."""
    if not isinstance(item, dict):
        return DEFAULT_ICON
    if item.get("is_ship_plugin"):
        return "layers"
    if item.get("is_lootbox"):
        return "gift"
    category = _norm(item.get("item_category"))
    if category in CATEGORY_ICONS:
        return CATEGORY_ICONS[category]
    item_class = _norm(item.get("item_class"))
    if item_class == "cargo":
        resource = _norm(item.get("resource") or item.get("item_type"))
        for needle, icon in RESOURCE_ICONS.items():
            if needle in resource:
                return icon
        return "hexagon"
    if item_class not in _GENERIC_CLASSES and item_class in CATEGORY_ICONS:
        return CATEGORY_ICONS[item_class]
    return _by_keywords(item) or DEFAULT_ICON


def classify_row(row_key, item) -> str:
    """Icon key for a row: its item if it has one, else its row key."""
    if isinstance(item, dict):
        return classify_item(item)
    key = _norm(row_key)
    if key.startswith("slot_"):
        slot = key[len("slot_"):]
        if slot in CATEGORY_ICONS:
            return CATEGORY_ICONS[slot]
        for prefix, icon in _ROW_KEY_ICONS:
            if slot.startswith(prefix):
                return icon
        return DEFAULT_ICON
    for prefix, icon in _ROW_KEY_ICONS:
        if key.startswith(prefix):
            return icon
    return DEFAULT_ICON


# ── Row-text tokens ───────────────────────────────────────────────────────────
# A row's leading state circle is swapped for ONE private-use character that
# carries the icon and its state; the compositor in iconlib.py renders it as the
# real icon. STATE_*: how the original circle read.
TOKEN_BASE = 0xE000
STATE_HOLD, STATE_EQUIPPED, STATE_EMPTY = 0, 1, 2
_STATES = 4

BLIP_EQUIPPED = "●"   # ●  (ship_inventory_rows.BLIP_EQUIPPED)
BLIP_HOLD = "○"       # ○  (ship_inventory_rows.BLIP_HOLD)


def token_char(icon_key: str, state: int) -> str:
    try:
        index = ICON_ORDER.index(icon_key)
    except ValueError:
        index = ICON_ORDER.index(DEFAULT_ICON)
    return chr(TOKEN_BASE + index * _STATES + state)


def decode_token(char: str):
    """``(icon_key, state)`` for a token character, or None."""
    code = ord(char) - TOKEN_BASE
    if not 0 <= code < len(ICON_ORDER) * _STATES:
        return None
    return ICON_ORDER[code // _STATES], code % _STATES


def find_token(text: str) -> int:
    """Index of the row's token character, or -1 (only the first few chars)."""
    for index, char in enumerate(text[:16]):
        if decode_token(char) is not None:
            return index
    return -1


def tokenize(text: str, row_key, item) -> str:
    """*text* with its leading ``●``/``○`` replaced by an icon token.

    Rows without a leading circle (headers, "(empty hold)") come back unchanged.
    The token is followed by exactly one space, and the row's own spacing after
    the circle is dropped, so the row keeps about the width it had.
    """
    text = str(text)
    stripped = text.lstrip(" ")
    if not stripped or stripped[0] not in (BLIP_EQUIPPED, BLIP_HOLD):
        return text
    prefix = text[:len(text) - len(stripped)]
    blip = stripped[0]
    rest = stripped[1:].lstrip(" ")
    if blip == BLIP_EQUIPPED:
        state = STATE_EQUIPPED        # incl. read-only BUILT-IN rows (no item)
    elif isinstance(item, dict):
        state = STATE_HOLD
    else:
        state = STATE_EMPTY           # a hollow circle with nothing in it
    return prefix + token_char(classify_row(row_key, item), state) + " " + rest
