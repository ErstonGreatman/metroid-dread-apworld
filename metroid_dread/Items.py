from typing import Dict, List, NamedTuple, Optional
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
    # Progression: the logic counts Flash Shift Upgrades (Flash Shift comes with some).
    "Flash Shift Upgrade":  DreadItemData(DREAD_BASE_ID + 30, ItemClassification.progression_skip_balancing, 20),

    # ── Metroid DNA (goal key items, 12 total) ──────────────────────────────────
    **{
        f"Metroid DNA {i}": DreadItemData(
            DREAD_BASE_ID + 30 + i,
            ItemClassification.progression_skip_balancing,
        )
        for i in range(1, 13)
    },

    # ── Progressive items (Pickup Pool options), as Randovania's ────────────────
    "Progressive Beam":         DreadItemData(DREAD_BASE_ID + 43, ItemClassification.progression, 3),
    "Progressive Charge Beam":  DreadItemData(DREAD_BASE_ID + 44, ItemClassification.progression, 2),
    "Progressive Missile":      DreadItemData(DREAD_BASE_ID + 45, ItemClassification.progression, 2),
    "Progressive Suit":         DreadItemData(DREAD_BASE_ID + 46, ItemClassification.progression, 2),
    "Progressive Bomb":         DreadItemData(DREAD_BASE_ID + 47, ItemClassification.progression, 2),
    "Progressive Spin":         DreadItemData(DREAD_BASE_ID + 48, ItemClassification.progression, 2),

    # ── Pickup Pool extras ──────────────────────────────────────────────────────
    "Speed Booster Upgrade":    DreadItemData(DREAD_BASE_ID + 49, ItemClassification.useful, 6),
    "Nothing":                  DreadItemData(DREAD_BASE_ID + 50, ItemClassification.filler, 149),
}
# fmt: on

# Item IDs 31–42 are the 12 DNA items (DREAD_BASE_ID + 31 .. + 42); 43–48 the progressive items;
# 49 Speed Booster Upgrade, 50 Nothing (what's left over when the pool is smaller than the locations).
NOTHING = "Nothing"

# Each progressive item gives these, in order (Randovania's).
PROGRESSIVE_ITEMS: Dict[str, List[str]] = {
    "Progressive Beam":        ["Wide Beam", "Plasma Beam", "Wave Beam"],
    "Progressive Charge Beam": ["Charge Beam", "Diffusion Beam"],
    "Progressive Missile":     ["Super Missile", "Ice Missile"],
    "Progressive Suit":        ["Varia Suit", "Gravity Suit"],
    "Progressive Bomb":        ["Bomb", "Cross Bomb"],
    "Progressive Spin":        ["Spin Boost", "Space Jump"],
}

# The upgrades whose placement the Pickup Pool options choose, and where each is in the original game
# (Randovania's pickup database), for "Vanilla".
VANILLA_LOCATIONS: Dict[str, str] = {
    "Charge Beam":    "Artaria - Charge Beam Room - Pickup (Charge Beam)",
    "Wide Beam":      "Dairon - Wide Beam Room - Pickup (Wide Beam)",
    "Plasma Beam":    "Elun - Plasma Beam Room - Pickup (Plasma Beam)",
    "Wave Beam":      "Ferenia - Purple EMMI Arena - Pickup (Wave Beam)",
    "Diffusion Beam": "Cataris - Diffusion Beam Room - Pickup (Diffusion Beam)",
    "Grapple Beam":   "Artaria - Grapple Beam Room - Pickup (Grapple Beam)",
    "Super Missile":  "Ghavoran - Super Missile Room - Pickup (Super Missile)",
    "Ice Missile":    "Ghavoran - Central Unit Access - Pickup (Ice Missile)",
    "Storm Missile":  "Ferenia - Escue Arena - Pickup (Storm Missile)",
    "Phantom Cloak":  "Artaria - Corpius Arena - Pickup (Phantom Cloak)",
    "Flash Shift":    "Burenia - Flash Shift Room - Pickup (Flash Shift)",
    "Pulse Radar":    "Ghavoran - Pulse Radar Room - Pickup (Pulse Radar)",
    "Varia Suit":     "Artaria - Varia Suit Room - Pickup (Varia Suit)",
    "Gravity Suit":   "Burenia - Gravity Suit Room - Pickup (Gravity Suit)",
    "Morph Ball":     "Cataris - Central Unit Access - Pickup (Morph Ball)",
    "Bomb":           "Dairon - Bomb Room - Pickup (Bomb)",
    "Cross Bomb":     "Ghavoran - Golzuna Arena - Pickup (Cross Bomb)",
    "Power Bomb":     "Hanubia - Orange EMMI Introduction - Pickup (Power Bomb)",
    "Spider Magnet":  "Artaria - Central Unit Access - Pickup (Spider Magnet)",
    "Speed Booster":  "Dairon - Central Unit Access - Pickup (Speed Booster)",
    "Spin Boost":     "Ghavoran - Spin Boost Room - Pickup (Spin Boost)",
    "Space Jump":     "Ferenia - Space Jump Room - Pickup (Space Jump)",
    "Screw Attack":   "Artaria - Screw Attack Room - Pickup (Screw Attack)",
}
STANDARD_PICKUPS = list(VANILLA_LOCATIONS)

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
                        and name not in ("Flash Shift Upgrade", "Speed Booster Upgrade", "Nothing"))     | {"Energy Tank"} | set(PROGRESSIVE_ITEMS)
