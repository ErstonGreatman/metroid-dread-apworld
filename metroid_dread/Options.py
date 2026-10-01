from dataclasses import dataclass, fields
from Options import (
    DeathLink,
    DefaultOnToggle,
    OptionGroup,
    PerGameCommonOptions,
    Range,
    StartInventoryPool,
)

from .TrickOptions import TrickOptions


class StartingMissiles(Range):
    """
    Number of missiles Samus starts with (the Missiles item is always pre-collected).
    At least 1 is needed: the opening area has missile doors.
    """
    display_name = "Starting Missiles"
    range_start = 1
    range_end = 30
    default = 15


class EnergyPerTank(Range):
    """
    Energy gained per Energy Tank (4 Energy Parts make one tank). Vanilla is 100.
    Samus starts with this much energy minus 1 (99 by default).
    Logic accounts for the value when judging heat, cold and damage.
    """
    display_name = "Energy Per Tank"
    range_start = 10
    range_end = 999
    default = 100


class RequiredDNACount(Range):
    """
    Number of Metroid DNA items required to reach Raven Beak. Exactly this
    many DNA items are shuffled into the pool; 0 means no DNA is needed.
    """
    display_name = "Required Metroid DNA"
    range_start = 0
    range_end = 12
    default = 0


class ShufflePulseRadar(DefaultOnToggle):
    """
    If enabled, Pulse Radar is shuffled into the item pool.
    If disabled it is given as a starting item (Pulse Radar is mostly cosmetic).
    """
    display_name = "Shuffle Pulse Radar"


class ShufflePhantomCloak(DefaultOnToggle):
    """
    If enabled, Phantom Cloak is shuffled into the item pool.
    If disabled it is given as a starting item.
    """
    display_name = "Shuffle Phantom Cloak"


class ShuffleScrewAttack(DefaultOnToggle):
    """
    If enabled, Screw Attack is shuffled into the item pool.
    If disabled it is given as a starting item.
    """
    display_name = "Shuffle Screw Attack"


@dataclass
class MetroidDreadOptions(PerGameCommonOptions, TrickOptions):   # TrickOptions: one option per trick
    start_inventory_from_pool: StartInventoryPool
    death_link: DeathLink
    starting_missiles: StartingMissiles
    energy_per_tank: EnergyPerTank
    required_dna_count: RequiredDNACount
    shuffle_pulse_radar: ShufflePulseRadar
    shuffle_phantom_cloak: ShufflePhantomCloak
    shuffle_screw_attack: ShuffleScrewAttack


# The categories of Randovania's preset editor, used by Archipelago's options page and
# by the client's Options tab (its sub-tabs, in this order, plus its Location Pool).
dread_option_groups = [
    OptionGroup("Trick Level", [field.type for field in fields(TrickOptions)], start_collapsed=True),
    OptionGroup("Goal", [RequiredDNACount]),
    OptionGroup("Pickup Pool", [StartingMissiles, ShufflePulseRadar, ShufflePhantomCloak, ShuffleScrewAttack]),
    OptionGroup("Energy", [EnergyPerTank]),
    OptionGroup("Other", [DeathLink]),
]
