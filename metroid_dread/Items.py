from typing import Dict, NamedTuple, Optional
from BaseClasses import Item, ItemClassification

# Provisional base ID — register an official range with Archipelago before upstream submission.
# MetroidAPrime uses 5031000; we start well clear of that at 5180000.
DREAD_BASE_ID = 5_180_000


class DreadItem(Item):
    game: str = "Metroid Dread"


class DreadItemData(NamedTuple):
    code: Optional[int]
    classification: ItemClassification
    max_capacity: int = 1


# fmt: off
ITEM_TABLE: Dict[str, DreadItemData] = {
    # ── Major upgrades ──────────────────────────────────────────────────────────
    "Charge Beam":          DreadItemData(DREAD_BASE_ID + 0,  ItemClassification.progression),
    "Wide Beam":            DreadItemData(DREAD_BASE_ID + 1,  ItemClassification.progression),
    "Plasma Beam":          DreadItemData(DREAD_BASE_ID + 2,  ItemClassification.progression),
    "Wave Beam":            DreadItemData(DREAD_BASE_ID + 3,  ItemClassification.progression),
    "Diffusion Beam":       DreadItemData(DREAD_BASE_ID + 4,  ItemClassification.progression),
    "Grapple Beam":         DreadItemData(DREAD_BASE_ID + 5,  ItemClassification.progression),
    "Missiles":             DreadItemData(DREAD_BASE_ID + 6,  ItemClassification.progression),
    "Super Missile":        DreadItemData(DREAD_BASE_ID + 7,  ItemClassification.progression),
    "Ice Missile":          DreadItemData(DREAD_BASE_ID + 8,  ItemClassification.progression),
    "Storm Missile":        DreadItemData(DREAD_BASE_ID + 9,  ItemClassification.progression),
    "Phantom Cloak":        DreadItemData(DREAD_BASE_ID + 10, ItemClassification.progression),
    "Flash Shift":          DreadItemData(DREAD_BASE_ID + 11, ItemClassification.progression),
    "Pulse Radar":          DreadItemData(DREAD_BASE_ID + 12, ItemClassification.useful),
    "Varia Suit":           DreadItemData(DREAD_BASE_ID + 13, ItemClassification.progression),
    "Gravity Suit":         DreadItemData(DREAD_BASE_ID + 14, ItemClassification.progression),
    "Morph Ball":           DreadItemData(DREAD_BASE_ID + 15, ItemClassification.progression),
    "Bomb":                 DreadItemData(DREAD_BASE_ID + 16, ItemClassification.progression),
    "Cross Bomb":           DreadItemData(DREAD_BASE_ID + 17, ItemClassification.progression),
    "Power Bomb":           DreadItemData(DREAD_BASE_ID + 18, ItemClassification.progression),
    "Spider Magnet":        DreadItemData(DREAD_BASE_ID + 19, ItemClassification.progression),
    "Speed Booster":        DreadItemData(DREAD_BASE_ID + 20, ItemClassification.progression),
    "Spin Boost":           DreadItemData(DREAD_BASE_ID + 21, ItemClassification.progression),
    "Space Jump":           DreadItemData(DREAD_BASE_ID + 22, ItemClassification.progression),
    "Screw Attack":         DreadItemData(DREAD_BASE_ID + 23, ItemClassification.progression),
    "Slide":                DreadItemData(DREAD_BASE_ID + 24, ItemClassification.progression),

    # ── Expansions ──────────────────────────────────────────────────────────────
    "Energy Tank":          DreadItemData(DREAD_BASE_ID + 25, ItemClassification.progression,  14),
    "Energy Part":          DreadItemData(DREAD_BASE_ID + 26, ItemClassification.progression_skip_balancing,  99),
    "Missile Tank":         DreadItemData(DREAD_BASE_ID + 27, ItemClassification.filler, 999),
    "Missile+ Tank":        DreadItemData(DREAD_BASE_ID + 28, ItemClassification.progression_skip_balancing,  99),
    "Power Bomb Tank":      DreadItemData(DREAD_BASE_ID + 29, ItemClassification.progression_skip_balancing,  99),
    "Flash Shift Upgrade":  DreadItemData(DREAD_BASE_ID + 30, ItemClassification.filler,   3),

    # ── Metroid DNA (goal key items, 12 total) ──────────────────────────────────
    **{
        f"Metroid DNA {i}": DreadItemData(
            DREAD_BASE_ID + 30 + i,
            ItemClassification.progression_skip_balancing,
        )
        for i in range(1, 13)
    },
}
# fmt: on

# Item IDs 31–42 are the 12 DNA items (DREAD_BASE_ID + 31 .. + 42)

FILLER_ITEM_NAME = "Missile Tank"

# Only this many Missile Tanks count for logic (as progression); the rest are
# filler. Logic never needs more: the only requirements beyond this are
# missile-only boss strategies, and every such fight has other options.
LOGICAL_MISSILE_TANKS = 20

# Samus always starts with these.
STARTING_ITEMS = {"Slide", "Missiles"}


# The major items for Major/Minor Split: they only go to major locations in this world. Randovania's
# "major" category, except Missile+ Tanks: with them, its 44 majors nearly fill the 45 major locations,
# which Archipelago's fill can't manage. The rest (expansions, DNA) can go anywhere.
MAJOR_ITEMS = frozenset(name for name, data in ITEM_TABLE.items()
                        if data.max_capacity == 1 and not name.startswith("Metroid DNA")
                        and name != "Flash Shift Upgrade") | {"Energy Tank"}
