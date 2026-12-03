# Inventory Icons

A Star Empire mod. Item-type icons, tinted to rarity, replace the plain
state circles in Ship Inventory, hangar ship windows, the station Storage tab, the trade window, the Global Market and chat item links, and replace the hotbar's name abbreviations. A chip in each inventory's title bar sorts the hold (type, rarity, name, quantity).
See [source/README.md](source/README.md) for what is covered.

Icons are Feather Icons (MIT), rasterized to white masks at build time
(`build/render_icons.py`) and tinted at runtime.

## Develop

    python -m unittest discover -s tests -p "test_*.py"   # needs pygame
    python ../rebuild_mod.py inventory-icons              # builds inventory-icons.semod

`tests/` includes a test that runs the installed game's own inventory row
builder through the mod; it is skipped if the game is not installed.

## Install

Drop the `.semod` into the Star Empire Mod Manager.
