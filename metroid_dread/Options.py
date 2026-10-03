import json
import pkgutil
from dataclasses import dataclass, fields, make_dataclass
from Options import (
    Choice,
    DeathLink,
    Toggle,
    DefaultOnToggle,
    OptionGroup,
    OptionSet,
    PerGameCommonOptions,
    Range,
    StartInventoryPool,
    Visibility,
)

from .Items import PROGRESSIVE_ITEMS, STANDARD_PICKUPS
from .TrickOptions import TrickOptions


class AllowHighlyDangerousLogic(Toggle):
    """
    WARNING: can make the game unbeatable, for the whole multiworld. Allows Randovania's highly
    dangerous routes. Some let you trigger an event early (such as Ghavoran's Chozo-X) that
    permanently closes routes the logic still counts on, so items placed beyond them may be lost
    for good; warping to the start doesn't help. Off by default; only for players who know Dread's
    events well, ideally in solo games.
    """
    display_name = "Allow Highly Dangerous Logic"


class DamageStrictness(Choice):
    """
    How much energy the logic expects you to need to take damage, as in Randovania: Strict expects
    exactly the damage Randovania's database lists, Medium 1.5 times that, Lenient twice.
    """
    display_name = "Damage Strictness"
    option_strict = 0
    option_medium = 1
    option_lenient = 2
    default = 1
    multipliers = {option_strict: 1.0, option_medium: 1.5, option_lenient: 2.0}


class MajorMinorSplit(Toggle):
    """
    Like Randovania's: your major items (upgrades and Energy Tanks) are placed at your major locations,
    where the original game has an upgrade, Energy Tank or Missile+ Tank. They stay in your own world;
    the remaining major locations, and every minor one, can hold anything, including other players'
    items. With 12 Metroid DNA preferring E.M.M.I. and bosses there isn't room for the majors.
    """
    display_name = "Major/Minor Split"


class StartingMissiles(Range):
    """
    Number of missiles Samus starts with (the Missiles item is always pre-collected).
    At least 1 is needed: the opening area has missile doors.
    """
    display_name = "Starting Missiles"
    range_start = 1
    range_end = 30
    default = 15


class ImmediateEnergyParts(DefaultOnToggle):
    """
    If enabled, each Energy Part immediately raises maximum energy by a quarter of an Energy Tank.
    If disabled, as in the original game, only each set of 4 Energy Parts raises it, by a whole tank.
    """
    display_name = "Immediate Energy Part"


class EnergyPerTank(Range):
    """
    Energy gained per Energy Tank (4 Energy Parts make one tank). Vanilla is 100.
    Samus starts with this much energy minus 1 (99 by default).
    Logic accounts for the value when judging heat, cold and damage.
    Only used with Immediate Energy Part; without it, every tank gives 100, as in Randovania.
    """
    display_name = "Energy Per Tank"
    range_start = 25   # below this, Samus can't survive the bosses even with every tank and suit
    range_end = 999
    default = 100
    enabled_by = "immediate_energy_parts"   # the client's Options tab greys it out otherwise


class ConstantHeatDamage(DefaultOnToggle):
    """
    If enabled, heated rooms deal a fixed damage per second (below), instead of the original
    game's damage that scales up over time. Logic scales the energy it expects heat runs to
    take with that damage. If disabled, logic never expects a heat run: it requires protection.
    Logic only expects heat runs with tricks such as Suitless.
    """
    display_name = "Constant Heat Damage"


class HeatDamagePerSecond(Range):
    """Damage per second in heated rooms, with Constant Heat Damage. 0 makes them harmless."""
    display_name = "Heat Damage Per Second"
    range_start = 0
    range_end = 1000
    default = 20
    enabled_by = "constant_heat_damage"


class ConstantColdDamage(DefaultOnToggle):
    """
    If enabled, cold rooms deal a fixed damage per second (below), instead of the original
    game's damage that scales up over time. Logic scales the energy it expects cold runs to
    take with that damage. If disabled, logic never expects a cold run: it requires protection.
    Logic only expects cold runs with tricks such as Suitless.
    """
    display_name = "Constant Cold Damage"


class ColdDamagePerSecond(Range):
    """Damage per second in cold rooms, with Constant Cold Damage. 0 makes them harmless."""
    display_name = "Cold Damage Per Second"
    range_start = 0
    range_end = 1000
    default = 20
    enabled_by = "constant_cold_damage"


class ConstantLavaDamage(DefaultOnToggle):
    """
    If enabled, lava deals a fixed damage per second (below), instead of the original game's
    damage that scales up over time. Logic scales the energy it expects lava to take with that
    damage. If disabled, logic never expects Samus to cross lava unprotected.
    Logic only expects that with tricks such as Suitless.
    """
    display_name = "Constant Lava Damage"


class LavaDamagePerSecond(Range):
    """Damage per second in lava, with Constant Lava Damage. 0 makes it harmless."""
    display_name = "Lava Damage Per Second"
    range_start = 0
    range_end = 1000
    default = 20
    enabled_by = "constant_lava_damage"


# Environmental damage type in the logic -> (Constant ... Damage option, its Damage Per Second option).
ENVIRONMENT_DAMAGE_OPTIONS = {
    "Heat Damage": ("constant_heat_damage", "heat_damage_per_second"),
    "Cold Damage": ("constant_cold_damage", "cold_damage_per_second"),
    "Lava Damage": ("constant_lava_damage", "lava_damage_per_second"),
}
# The damage per second that the exported logic's amounts assume (Randovania's starter preset).
LOGIC_DAMAGE_PER_SECOND = 20


class RequiredDNACount(Range):
    """
    Number of Metroid DNA items required to reach Raven Beak. Exactly this
    many DNA items are shuffled into the pool; 0 means no DNA is needed.
    Where they go depends on Prefer E.M.M.I. and Prefer Major Bosses.
    """
    display_name = "Required Metroid DNA"
    range_start = 0
    range_end = 12
    default = 0


class PreferEMMI(DefaultOnToggle):
    """
    Metroid DNA is placed at the six E.M.M.I. (their Central Units' upgrades), in your own world, like
    Randovania. With Prefer Major Bosses too, at those twelve locations. If neither is on, Metroid DNA
    is shuffled anywhere in the multiworld. At most 6 DNA per preference can be required.
    """
    display_name = "Prefer E.M.M.I."


class PreferMajorBosses(DefaultOnToggle):
    """
    Metroid DNA is placed at the six major bosses (Corpius, Drogyga, Escue, Experiment Z-57, Golzuna and
    Kraid), in your own world, like Randovania. See Prefer E.M.M.I.
    """
    display_name = "Prefer Major Bosses"


class EnableRandomHints(DefaultOnToggle):
    """
    If enabled, each Navigation Station tells where an important item placed in this world is.
    If disabled, they only tell jokes, as in Randovania.
    """
    display_name = "Enable Random Hints"


# Replaced by the Pickup Pool's per-item options; kept, hidden, so older YAMLs still work: off means
# the item is a starting item.
class ShufflePulseRadar(DefaultOnToggle):
    """Old option: off makes Pulse Radar a starting item. Use Pulse Radar's Pickup Pool option instead."""
    display_name = "Shuffle Pulse Radar"
    visibility = Visibility.none


class ShufflePhantomCloak(DefaultOnToggle):
    """Old option: off makes Phantom Cloak a starting item. Use Phantom Cloak's Pickup Pool option instead."""
    display_name = "Shuffle Phantom Cloak"
    visibility = Visibility.none


class ShuffleScrewAttack(DefaultOnToggle):
    """Old option: off makes Screw Attack a starting item. Use Screw Attack's Pickup Pool option instead."""
    display_name = "Shuffle Screw Attack"
    visibility = Visibility.none


class MinimumRandomStartingPickups(Range):
    """
    Upgrades (from those set to Shuffled) Samus always starts with, at random, as in Randovania. More are
    added only if necessary to make the game possible (see the maximum).
    """
    display_name = "Minimum Random Starting Pickups"
    range_start = 0
    range_end = 10
    default = 0


class MaximumRandomStartingPickups(Range):
    """
    How many random upgrades Samus can be given at the start before generation fails, as in Randovania:
    upgrades beyond the minimum are added only if the starting area needs them.
    """
    display_name = "Maximum Random Starting Pickups"
    range_start = 0
    range_end = 10
    default = 0


class PickupModelStyle(Choice):
    """
    How much the game shows of what a pickup holds, as in Randovania. All Visible: its real model, name
    and message (other games' items are an item sphere). Hide Model: a stand-in model (see Pickup
    Model Data Source). Hide Model and Scan: also the stand-in's name on the map. Hide All: also the
    stand-in's message when you collect it.
    """
    display_name = "Pickup Model Style"
    option_all_visible = 0
    option_hide_model = 1
    option_hide_model_and_scan = 2
    option_hide_all = 3
    default = 0


class PickupModelDataSource(Choice):
    """
    The stand-in when Pickup Model Style hides a pickup, as in Randovania: Nothing (an item sphere),
    or Random Pickup (the model of another pickup in your world).
    """
    display_name = "Pickup Model Data Source"
    option_nothing = 0
    option_random_pickup = 1
    default = 0


class PowerBombAmmo(Range):
    """Power Bombs the Power Bomb upgrade comes with, as in Randovania."""
    display_name = "Power Bombs with Power Bomb"
    range_start = 0
    range_end = 15
    default = 2


class PowerBombTankAmmo(Range):
    """Power Bomb capacity each Power Bomb Tank adds."""
    display_name = "Power Bombs per Power Bomb Tank"
    range_start = 1
    range_end = 15
    default = 1


class PowerBombTankCount(Range):
    """How many Power Bomb Tanks are in the pool (13 in the original game)."""
    display_name = "Power Bomb Tanks"
    range_start = 0
    range_end = 50
    default = 13


class MissileTankAmmo(Range):
    """Missile capacity each Missile Tank adds."""
    display_name = "Missiles per Missile Tank"
    range_start = 1
    range_end = 50
    default = 2


class MissileTankCount(Range):
    """How many Missile Tanks are in the pool (75 in Randovania). Fewer if the pool would be over 149 items; any locations left over hold Nothing."""
    display_name = "Missile Tanks"
    range_start = 0
    range_end = 149
    default = 75


class MissilePlusTankAmmo(Range):
    """Missile capacity each Missile+ Tank adds."""
    display_name = "Missiles per Missile+ Tank"
    range_start = 1
    range_end = 50
    default = 10


class MissilePlusTankCount(Range):
    """How many Missile+ Tanks are in the pool (11 in the original game)."""
    display_name = "Missile+ Tanks"
    range_start = 0
    range_end = 50
    default = 11


class FlashShiftUpgradesIncluded(Range):
    """Flash Shift Upgrades that Flash Shift comes with: each allows one more flash in a row (2 in the original game)."""
    display_name = "Flash Shift Upgrades with Flash Shift"
    range_start = 0
    range_end = 10
    default = 2


class FlashShiftUpgradeAmount(Range):
    """Flash Shift Upgrades each Flash Shift Upgrade expansion gives."""
    display_name = "Flash Shift Upgrades per expansion"
    range_start = 1
    range_end = 5
    default = 1


class FlashShiftUpgradeRequiresMainItem(DefaultOnToggle):
    """
    Flash Shift Upgrade expansions only work once you have Flash Shift, as in Randovania. Off: each one also gives
    Flash Shift.
    """
    display_name = "Flash Shift Upgrades require Flash Shift"


class FlashShiftUpgradeCount(Range):
    """How many Flash Shift Upgrade expansions are in the pool (none by default)."""
    display_name = "Flash Shift Upgrade expansions"
    range_start = 0
    range_end = 20
    default = 0


class SpeedBoosterUpgradeCount(Range):
    """How many Speed Booster Upgrades are in the pool (none by default). Each reduces the time Speed Booster takes to charge by about 0.25 seconds, down to about 0.5 seconds."""
    display_name = "Speed Booster Upgrades"
    range_start = 0
    range_end = 6
    default = 0


class StartingEnergyTanks(Range):
    """Energy Tanks Samus starts with."""
    display_name = "Starting Energy Tanks"
    range_start = 0
    range_end = 20
    default = 0


class ShuffledEnergyTanks(Range):
    """Energy Tanks in the pool (8 in the original game)."""
    display_name = "Shuffled Energy Tanks"
    range_start = 0
    range_end = 30
    default = 8


class StartingEnergyParts(Range):
    """Energy Parts Samus starts with."""
    display_name = "Starting Energy Parts"
    range_start = 0
    range_end = 40
    default = 0


class ShuffledEnergyParts(Range):
    """Energy Parts in the pool (16 in the original game)."""
    display_name = "Shuffled Energy Parts"
    range_start = 0
    range_end = 60
    default = 16


# The exported logic, for the options built from it.
_LOGIC = json.loads(pkgutil.get_data(__package__, "data/logic.json"))

# Where the game can start (Randovania's Starting Area page), from the exported logic, in its order.
START_LOCATIONS = [start["name"] for start in _LOGIC["start_locations"]]
DEFAULT_START = "Artaria - Intro Room"


# The transporter pairs (Randovania's Transporters page lists each pair by its first name).
TRANSPORTER_PAIRS = sorted({min(t["name"], t["default"]) for t in _LOGIC["transporters"]})


class TransporterMode(Choice):
    """
    Controls where each transporter (elevator or shuttle) connects to, as on Randovania's Transporters page.
    Original Connections: as in the original game. Two-way, Between Regions: after taking a transporter, the
    transporter in the room you are in will bring you back to where you were; a transporter never connects to
    another in the same region, and all regions stay reachable. Two-way, Unchecked: the same without those
    checks. One-way, With Cycles: each transporter leads to a random transporter's room, each room used once.
    One-way, With Replacement: each leads to a random transporter's room, rooms may repeat. Teleportals stay.
    """
    display_name = "Transporters"
    option_original_connections = 0
    option_two_way_between_regions = 1
    option_two_way_unchecked = 2
    option_one_way_with_cycles = 3
    option_one_way_with_replacement = 4
    default = 0


class TransportersToRandomize(OptionSet):
    """The transporter pairs the Transporters option shuffles (both ends of each); the rest stay as they are."""
    display_name = "Transporters to randomize"
    valid_keys = TRANSPORTER_PAIRS
    default = frozenset(TRANSPORTER_PAIRS)


class StartingLocations(OptionSet):
    """
    Where the game starts, chosen at random from this list, as in Randovania: Artaria - Intro Room (the
    original start) and the Map, Navigation and Save Stations. Depending on the starting items, it may be
    impossible to start at a chosen place; those are skipped, and if none works, generation fails.
    """
    display_name = "Starting Area"
    valid_keys = START_LOCATIONS
    default = frozenset({DEFAULT_START})


# The door locks Randovania's Door Locks page can change from and to.
DOOR_LOCKS_FROM = _LOGIC["door_distributor"]["change_from"]
DOOR_LOCKS_TO = _LOGIC["door_distributor"]["change_to"]


class DoorLockMode(Choice):
    """
    Changes the doors' locks, as on Randovania's Door Locks page. Unmodified: the original door locks.
    Individually: each door is changed on its own, after the items are placed, to a lock you can open by the time
    you can reach it (some are left unlocked, some closed for good when there's another way around). By Type: all
    doors of one lock are turned into another lock (closed for good can make the game unbeatable).
    """
    display_name = "Door Locks"
    option_unmodified = 0
    option_individually = 1
    option_by_type = 2
    default = 0


class DoorsToChange(OptionSet):
    """The door locks Door Locks changes; doors with others keep theirs. By Type never changes Power Beam Door."""
    display_name = "Doors to change"
    valid_keys = DOOR_LOCKS_FROM
    default = frozenset(DOOR_LOCKS_FROM)


class ChangeDoorsTo(OptionSet):
    """The locks Door Locks can change doors to. Individually always includes Power Beam Door (unlocked)."""
    display_name = "Change doors to"
    valid_keys = DOOR_LOCKS_TO
    default = frozenset({"Charge Beam Door", "Grapple Beam Door", "Missile Door", "Plasma Beam Door",
                         "Power Beam Door", "Super Missile Door", "Wave Beam Door", "Wide Beam Door"})


class HanubiaShortcutNoGrapple(DefaultOnToggle):
    """
    Hanubia - Ferenia Shortcut, the room next to the elevator to Ferenia in Hanubia, has two Grapple Blocks
    that prevent access to Hanubia from this elevator. This removes them, as in Randovania.
    """
    display_name = "Remove Grapple Blocks in Hanubia - Ferenia Shortcut"


class HanubiaEasierPathToItorash(DefaultOnToggle):
    """Removes the Grapple Blocks and Wave Beam door locks on the top of Hanubia, as in Randovania."""
    display_name = "Remove Grapple and Wave locks in path to Itorash"


class AlternateRavenBeakDamage(Toggle):
    """
    Normally, Raven Beak has a strong resistance to only Wave Beam and Ice Missiles. This setting decides how
    this inconsistency in damage resistance is addressed. When off, the damage of all weapons is reduced by the
    same factor as Wave Beam and Ice Missiles. When on, the damage of Wave Beam and Ice Missiles is increased to
    match that of Plasma Beam and Super Missiles, respectively.
    """
    display_name = "Use alternate Raven Beak damage resistance"


class XStartsReleased(Toggle):
    """
    The X variant of enemies are stronger, making the game harder. This allows access to Golzuna and
    Experiment Z-57 without having to visit Elun.
    """
    display_name = "Start game with the X already released"


class NerfPowerBombs(DefaultOnToggle):
    """
    The Power Bomb is one of the most powerful abilities in the game, as it can defeat most enemies and some
    bosses in one hit, as well as open Charge Beam doors, and destroy Enkies. This setting removes the ability
    to destroy Enkies and open Charge Beam doors, making Ice Missiles and Charge Beam much more valuable.
    """
    display_name = "Power Bomb Limitations"


class SkipItemPopups(Toggle):
    """
    The popup dialogs shown when collecting pickups are skipped. Instead, a message is shown near the top of
    the screen for several seconds after collecting an item, as when receiving items from other players.
    """
    display_name = "Skip Item Acquisition Popups"


class _DisableLights(Toggle):
    """Base for the Lights options."""


# Region -> its game scenario, for the Lights options (Randovania's Lights page), in its order.
LIGHT_REGIONS = {"Artaria": "s010_cave", "Burenia": "s040_aqua", "Cataris": "s020_magma", "Dairon": "s030_baselab",
                 "Elun": "s060_quarantine", "Ferenia": "s070_basesanc", "Ghavoran": "s050_forest",
                 "Hanubia": "s080_shipyard", "Itorash": "s090_skybase"}


def _lights_option(region: str) -> type:
    class_name = f"DisableLights{region}"
    cls = type(class_name, (_DisableLights,), {
        "__doc__": f"Removes every light source in {region}, as Randovania's Lights page does. Cosmetic: "
                   f"the logic doesn't change.",
        "display_name": region, "__module__": __name__, "__qualname__": class_name})
    globals()[class_name] = cls
    return cls


# Option name (disable_lights_artaria, ...) -> region.
LIGHTS_OPTIONS = {f"disable_lights_{region.lower()}": region for region in LIGHT_REGIONS}
LightsOptions = make_dataclass("LightsOptions", [(name, _lights_option(region)) for name, region in LIGHTS_OPTIONS.items()])


class _Progressive(Toggle):
    """Base for the progressive item options."""


def _progressive_option(class_name: str, item: str, members: list) -> type:
    chain = " -> ".join(members)
    cls = type(class_name, (_Progressive,), {
        "__doc__": f"Replaces {', '.join(members)} with {len(members)} {item}s, which give {chain} in "
                   f"that order, as in Randovania. Each copy follows the Pickup Pool option of the item it "
                   f"replaces (the first copy {members[0]}'s, and so on).",
        "display_name": item, "__module__": __name__, "__qualname__": class_name})
    globals()[class_name] = cls
    return cls


# Option name -> (progressive item, the option class).
PROGRESSIVE_OPTIONS = {
    f"{'_'.join(item.lower().split())}": (item, _progressive_option(item.replace(" ", ""), item, members))
    for item, members in PROGRESSIVE_ITEMS.items()
}


class PickupState(Choice):
    """Base for the per-item Pickup Pool options."""
    option_shuffled = 0
    option_starting = 1
    option_vanilla = 2
    option_excluded = 3
    default = 0


def _pickup_option(item: str) -> type:
    class_name = "Pickup" + item.replace(" ", "").replace(".", "")
    cls = type(class_name, (PickupState,), {
        "__doc__": f"Where {item} goes, as in Randovania: Shuffled (anywhere in the multiworld), Starting "
                   f"(Samus starts with it), Vanilla (where the original game has it, in your world) or "
                   f"Excluded (left out of the game; pickups only it reaches only ever hold filler).",
        "display_name": item, "__module__": __name__, "__qualname__": class_name})
    globals()[class_name] = cls    # Archipelago finds option classes by name when unpickling
    return cls


# Option name (pickup_charge_beam, ...) -> item, for each upgrade the Pickup Pool places.
PICKUP_OPTIONS = {f"pickup_{'_'.join(item.lower().split())}": item for item in STANDARD_PICKUPS}
PickupOptions = make_dataclass("PickupOptions", [(name, _pickup_option(item)) for name, item in PICKUP_OPTIONS.items()]
                               + [(name, cls) for name, (_, cls) in PROGRESSIVE_OPTIONS.items()])


@dataclass
class MetroidDreadOptions(PerGameCommonOptions, TrickOptions, PickupOptions, LightsOptions):   # one option per trick / upgrade
    start_inventory_from_pool: StartInventoryPool
    death_link: DeathLink
    starting_missiles: StartingMissiles
    immediate_energy_parts: ImmediateEnergyParts
    energy_per_tank: EnergyPerTank
    constant_heat_damage: ConstantHeatDamage
    heat_damage_per_second: HeatDamagePerSecond
    constant_cold_damage: ConstantColdDamage
    cold_damage_per_second: ColdDamagePerSecond
    constant_lava_damage: ConstantLavaDamage
    lava_damage_per_second: LavaDamagePerSecond
    allow_highly_dangerous_logic: AllowHighlyDangerousLogic
    damage_strictness: DamageStrictness
    major_minor_split: MajorMinorSplit
    required_dna_count: RequiredDNACount
    prefer_emmi: PreferEMMI
    prefer_major_bosses: PreferMajorBosses
    enable_random_hints: EnableRandomHints
    shuffle_pulse_radar: ShufflePulseRadar
    shuffle_phantom_cloak: ShufflePhantomCloak
    shuffle_screw_attack: ShuffleScrewAttack
    minimum_random_starting_pickups: MinimumRandomStartingPickups
    pickup_model_style: PickupModelStyle
    transporter_mode: TransporterMode
    transporters_to_randomize: TransportersToRandomize
    starting_locations: StartingLocations
    door_lock_mode: DoorLockMode
    doors_to_change: DoorsToChange
    change_doors_to: ChangeDoorsTo
    hanubia_shortcut_no_grapple: HanubiaShortcutNoGrapple
    hanubia_easier_path_to_itorash: HanubiaEasierPathToItorash
    alternate_raven_beak_damage: AlternateRavenBeakDamage
    x_starts_released: XStartsReleased
    nerf_power_bombs: NerfPowerBombs
    skip_item_popups: SkipItemPopups
    power_bomb_ammo: PowerBombAmmo
    power_bomb_tank_ammo: PowerBombTankAmmo
    power_bomb_tank_count: PowerBombTankCount
    missile_tank_ammo: MissileTankAmmo
    missile_tank_count: MissileTankCount
    missile_plus_tank_ammo: MissilePlusTankAmmo
    missile_plus_tank_count: MissilePlusTankCount
    flash_shift_upgrades_included: FlashShiftUpgradesIncluded
    flash_shift_upgrade_amount: FlashShiftUpgradeAmount
    flash_shift_upgrade_count: FlashShiftUpgradeCount
    flash_shift_upgrade_requires_main_item: FlashShiftUpgradeRequiresMainItem
    speed_booster_upgrade_count: SpeedBoosterUpgradeCount
    starting_energy_tanks: StartingEnergyTanks
    shuffled_energy_tanks: ShuffledEnergyTanks
    starting_energy_parts: StartingEnergyParts
    shuffled_energy_parts: ShuffledEnergyParts
    pickup_model_data_source: PickupModelDataSource
    maximum_random_starting_pickups: MaximumRandomStartingPickups


# The categories of Randovania's preset editor, used by Archipelago's options page and
# by the client's Options tab (its sub-tabs, in this order, plus its Location Pool).
dread_option_groups = [
    OptionGroup("Trick Level", [field.type for field in fields(TrickOptions)], start_collapsed=True),
    OptionGroup("Generation", [AllowHighlyDangerousLogic, DamageStrictness, MajorMinorSplit]),
    OptionGroup("Hints", [EnableRandomHints]),
    OptionGroup("Goal", [RequiredDNACount, PreferEMMI, PreferMajorBosses]),
    OptionGroup("Pickup Pool", [StartingMissiles, PickupModelStyle, PickupModelDataSource,
                                MinimumRandomStartingPickups, MaximumRandomStartingPickups,
                                PowerBombAmmo, PowerBombTankAmmo, PowerBombTankCount, MissileTankAmmo,
                                MissileTankCount, MissilePlusTankAmmo, MissilePlusTankCount,
                                FlashShiftUpgradesIncluded, FlashShiftUpgradeAmount, FlashShiftUpgradeCount,
                                FlashShiftUpgradeRequiresMainItem,
                                SpeedBoosterUpgradeCount, StartingEnergyTanks, ShuffledEnergyTanks,
                                StartingEnergyParts, ShuffledEnergyParts]
                + [cls for _, cls in PROGRESSIVE_OPTIONS.values()] + [field.type for field in fields(PickupOptions)
                                                                      if field.name.startswith("pickup_")]),
    OptionGroup("Transporters", [TransporterMode, TransportersToRandomize]),
    OptionGroup("Starting Area", [StartingLocations]),
    OptionGroup("Door Locks", [DoorLockMode, DoorsToChange, ChangeDoorsTo]),
    OptionGroup("Energy", [ImmediateEnergyParts, EnergyPerTank, ConstantHeatDamage, HeatDamagePerSecond,
                           ConstantColdDamage, ColdDamagePerSecond, ConstantLavaDamage, LavaDamagePerSecond]),
    OptionGroup("Other", [HanubiaShortcutNoGrapple, HanubiaEasierPathToItorash, AlternateRavenBeakDamage,
                          XStartsReleased, NerfPowerBombs, SkipItemPopups, DeathLink]),
    OptionGroup("Lights", [field.type for field in fields(LightsOptions)]),
]
