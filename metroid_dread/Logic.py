"""
Build Metroid Dread's regions, events and access rules from data/logic.json.

The JSON is exported from Randovania's Dread database by tools/export_logic.py;
see that script for what it contains. Each requirement is a list of
alternatives (any may be satisfied); each alternative combines:
    has     items/events that must all be collected
    min     minimum amounts (item counts, or derived ammo quantities)
    damage  damage by type that must be survivable with current energy
    dna     the configured number of Metroid DNA
    tricks  tricks needed, each at a minimum level (Randovania short name -> 1..5);
            alternatives above the player's trick levels are left out
    high_danger  a highly dangerous route, left out unless the player allows them
    no_high_danger  a route only open while highly dangerous logic is off
Damage amounts are the database's own (Randovania's Strict); the player's Damage
Strictness multiplies them.
"""
from __future__ import annotations

import json
import pkgutil
from typing import TYPE_CHECKING, Any, Callable, Optional

from BaseClasses import CollectionState, ItemClassification, LocationProgressType, Region
from Options import OptionError

from .Items import DreadItem
from .Locations import DREAD_LOCATION_BASE, LOCATION_TABLE, DreadLocation
from .Options import ENVIRONMENT_DAMAGE_OPTIONS, LOGIC_DAMAGE_PER_SECOND, DEFAULT_START, DamageStrictness, DoorLockMode
from .TrickOptions import TRICK_OPTIONS

if TYPE_CHECKING:
    from . import MetroidDreadWorld

Rule = Callable[[CollectionState], bool]


class Impossible:
    """A requirement no alternative of which the player's trick levels allow."""


IMPOSSIBLE = Impossible()
# The map before events (see _RuleBuilder.strict_events) has its own events, named with this.
BEFORE_EVENTS = " (before events)"

# Events an Other-page option gives at the start (Randovania's bootstrap does the same): option -> events.
OPTION_EVENTS = {
    "hanubia_shortcut_no_grapple": {"Event: Hanubia - Ferenia Shortcut Grapple Block",
                                    "Event: Hanubia - Speed Booster Puzzle Room Grapple Block"},
    "hanubia_easier_path_to_itorash": {"Event: Hanubia - Total Recharge Station North Grapple Block"},
    "x_starts_released": {"Event: Elun - Release X Parasites"},
}
# Options some routes depend on (exported as "settings": option -> whether it must be on).
SETTING_OPTIONS = ("nerf_power_bombs", "x_starts_released")

# Items the logic counts as amounts: needed amounts are in "min", or as "has" for at least one.
AMOUNT_ITEMS = {"Flash Shift Upgrade"}

_LOCATION_BY_INDEX = {ap_id - DREAD_LOCATION_BASE: name for name, ap_id in LOCATION_TABLE.items()}
_logic: Optional[dict[str, Any]] = None


def load_logic() -> dict[str, Any]:
    global _logic
    if _logic is None:
        raw = pkgutil.get_data(__package__, "data/logic.json")
        assert raw is not None, "metroid_dread/data/logic.json is missing"
        _logic = json.loads(raw)
    return _logic


def layout_changed(world: "MetroidDreadWorld") -> bool:
    """Whether the door locks, transporters or start aren't the original ones."""
    tracker = getattr(world.multiworld, "dread_tracker", None)
    if isinstance(tracker, dict) and "layout_changed" in tracker:
        return bool(tracker["layout_changed"])      # the tracker: as when the seed was generated
    options = world.options
    return (options.door_lock_mode.value != DoorLockMode.option_unmodified or options.transporter_mode.value != 0
            or set(options.starting_locations.value) != {DEFAULT_START})


def max_energy(energy_per_tank: int, tanks: int, parts: int, immediate_parts: bool) -> int:
    """
    Samus's maximum energy, as Randovania's DreadDamageState counts it: she starts with one
    tank minus 1 (99 with the default 100), every 4 parts make a tank, and with immediate
    Energy Parts each leftover part adds a quarter tank.
    """
    partial = (energy_per_tank * (parts % 4)) // 4 if immediate_parts else 0
    return energy_per_tank - 1 + energy_per_tank * (tanks + parts // 4) + partial


class _RuleBuilder:
    """Turns exported requirements into CollectionState predicates for one player."""

    def __init__(self, world: "MetroidDreadWorld", damage_reductions: dict[str, dict[str, float]]) -> None:
        self.player = world.player
        self.starting_missiles = world.options.starting_missiles.value
        options = world.options
        self.missile_tank_ammo = options.missile_tank_ammo.value
        self.missile_plus_tank_ammo = options.missile_plus_tank_ammo.value
        self.power_bomb_ammo = options.power_bomb_ammo.value
        self.power_bomb_tank_ammo = options.power_bomb_tank_ammo.value
        self.flash_upgrades_included = options.flash_shift_upgrades_included.value
        self.flash_upgrade_amount = options.flash_shift_upgrade_amount.value
        self.flash_upgrades_need_flash = bool(options.flash_shift_upgrade_requires_main_item.value)
        self.energy_per_tank = world.options.energy_per_tank.value
        self.immediate_parts = bool(world.options.immediate_energy_parts.value)
        self.damage_strictness = DamageStrictness.multipliers[world.options.damage_strictness.value]
        self.high_danger = bool(world.options.allow_highly_dangerous_logic.value)
        # Routes needing an event not to have happened yet count as always open (Archipelago's logic can't say
        # "not yet"), which was checked against Randovania for the original layout only. Changed door locks,
        # transporters or start can make you trigger the event first (coming into the room another way), so
        # then such a route only counts once its start is reachable before any such event: in a copy of the
        # map where those events never happen (create_regions sets self.before_events).
        self.strict_events = layout_changed(world)
        self.before_events: list[Region] = []
        # How the exported heat/cold/lava amounts scale with the player's damage per second;
        # None where the damage isn't constant, so no amount of energy is enough unprotected.
        self.damage_scale: dict[str, Optional[float]] = {
            damage_type: (getattr(world.options, per_second).value / LOGIC_DAMAGE_PER_SECOND
                          if getattr(world.options, constant).value else None)
            for damage_type, (constant, per_second) in ENVIRONMENT_DAMAGE_OPTIONS.items()}
        # Upgrades given by a progressive item: name -> (progressive item, how many give it).
        self.tiers: dict[str, tuple[str, int]] = world.progressive_tiers()
        # Events the player's Other-page options give at the start, and those options' values.
        self.free_events = {event for option, events in OPTION_EVENTS.items()
                            if getattr(world.options, option) for event in events}
        # The events some route needs not to have happened yet (those the start gives are always there).
        self.dangerous_events = set(load_logic()["dangerous_events"]) - self.free_events
        self.settings = {option: bool(getattr(world.options, option)) for option in SETTING_OPTIONS}
        self.dna_required = world.options.required_dna_count.value
        self.damage_reductions = damage_reductions
        # The player's level for each trick (Randovania short name -> 0..5).
        self.trick_levels = {trick: getattr(world.options, option).value for trick, option in TRICK_OPTIONS.items()}

    def quantity(self, state: CollectionState, key: str) -> int:
        p = self.player
        # Ammo and upgrades only count with their main item, as Randovania's do.
        if key == "@missile_ammo":
            if not state.has("Missiles", p):
                return 0
            return (self.starting_missiles + self.missile_tank_ammo * state.count("Missile Tank", p)
                    + self.missile_plus_tank_ammo * state.count("Missile+ Tank", p))
        if key == "@power_bomb_ammo":
            if not state.has("Power Bomb", p):
                return 0
            return self.power_bomb_ammo + self.power_bomb_tank_ammo * state.count("Power Bomb Tank", p)
        if key == "Flash Shift Upgrade":
            # The upgrades Flash Shift comes with; the expansions too unless they work without it (then they
            # count on their own, as in Randovania's logic).
            has_flash = state.has("Flash Shift", p)
            if not has_flash and self.flash_upgrades_need_flash:
                return 0
            return ((self.flash_upgrades_included if has_flash else 0)
                    + self.flash_upgrade_amount * state.count(key, p))
        return state.count(key, p)

    def energy(self, state: CollectionState) -> int:
        p = self.player
        return max_energy(self.energy_per_tank, state.count("Energy Tank", p), state.count("Energy Part", p),
                          self.immediate_parts)

    def damage_taken(self, state: CollectionState, damage: tuple[tuple[str, int], ...]) -> float:
        total = 0.0
        for damage_type, amount in damage:
            multipliers = [m for item, m in self.damage_reductions.get(damage_type, {}).items()
                           if self.owns(state, item)]
            multiplier = min(multipliers) if multipliers else 1.0
            scale = self.damage_scale.get(damage_type, 1.0)
            if scale is None:
                if multiplier > 0:
                    return float("inf")   # damage that scales up over time: only full protection will do
                continue
            total += amount * multiplier * scale
        return total * self.damage_strictness

    def owns(self, state: CollectionState, item: str) -> bool:
        if item in self.tiers:
            progressive, tier = self.tiers[item]
            return state.count(progressive, self.player) >= tier
        return state.has(item, self.player)

    def alternative(self, alt: dict[str, Any], before: Optional[Region] = None, before_events: bool = False) -> Rule:
        """
        before: a region of the map before events that must be reachable too. before_events: for that map,
        whose events are its own.
        """
        p = self.player
        has = tuple(name + BEFORE_EVENTS if before_events and name.startswith("Event: ") else name
                    for name in alt.get("has", ()) if name not in self.tiers and name not in AMOUNT_ITEMS
                    and name not in self.free_events)
        tiers = tuple(self.tiers[name] for name in alt.get("has", ()) if name in self.tiers)
        minimum = tuple({**{name: 1 for name in alt.get("has", ()) if name in AMOUNT_ITEMS},
                         **alt.get("min", {})}.items())
        damage = tuple(alt.get("damage", {}).items())
        dna = self.dna_required if alt.get("dna") else 0

        def rule(state: CollectionState) -> bool:
            if has and not state.has_all(has, p):
                return False
            for progressive, tier in tiers:
                if state.count(progressive, p) < tier:
                    return False
            for key, amount in minimum:
                if self.quantity(state, key) < amount:
                    return False
            if dna and not state.has_group("Metroid DNA", p, dna):
                return False
            if damage and self.damage_taken(state, damage) >= self.energy(state):
                return False
            if before is not None and not before.can_reach(state):
                return False
            return True

        return rule

    def free(self, alt: dict[str, Any]) -> bool:
        """Whether an allowed alternative needs nothing the player has to collect."""
        return (not set(alt.get("has", ())) - self.free_events
                and not any(alt.get(key) for key in ("min", "damage", "dna")))

    def allows(self, alt: dict[str, Any]) -> bool:
        """Whether the player's trick levels (and highly dangerous logic setting) allow this alternative."""
        if alt.get("high_danger" if not self.high_danger else "no_high_danger"):
            return False
        if any(self.settings.get(option) != value for option, value in alt.get("settings", {}).items()):
            return False
        return all(self.trick_levels.get(trick, 0) >= level for trick, level in alt.get("tricks", {}).items())

    def build(self, requirement: Optional[list[dict[str, Any]]], region: Optional[int] = None,
              before_events: bool = False) -> Optional[Rule] | Impossible:
        """
        None = always accessible; IMPOSSIBLE = never (every alternative needs tricks the player hasn't).
        region: where the requirement applies (for routes needing an event not to have happened yet).
        before_events: for the map before events, without the routes those events open.
        """
        if requirement is None:
            return None
        allowed = [alt for alt in requirement if self.allows(alt)]
        if before_events:
            allowed = [alt for alt in allowed if not self.dangerous_events.intersection(alt.get("has", ()))]
        elif self.strict_events and region is None:
            allowed = [alt for alt in allowed if not alt.get("not_yet")]
        if not allowed:
            return IMPOSSIBLE
        if any(self.free(alt) for alt in allowed if before_events or not (self.strict_events and alt.get("not_yet"))):
            return None                       # only needs tricks, settings or events the player has
        alternatives = [self.alternative(alt, self.before_events[region]
                                         if self.strict_events and not before_events and alt.get("not_yet")
                                         else None, before_events)
                        for alt in allowed]
        if len(alternatives) == 1:
            return alternatives[0]
        return lambda state: any(alt(state) for alt in alternatives)


def create_regions(world: "MetroidDreadWorld") -> None:
    logic = load_logic()
    player = world.player
    multiworld = world.multiworld
    rules = _RuleBuilder(world, logic["damage_reductions"])

    menu = Region("Menu", player, multiworld)
    regions = [Region(r["name"], player, multiworld) for r in logic["regions"]]
    multiworld.regions.append(menu)
    multiworld.regions.extend(regions)
    entrance = menu.connect(regions[logic["start_region"]])
    # On a changed layout, the map before events (see _RuleBuilder.strict_events): its own regions and
    # connections (no locations), reachable from the same start.
    before: list[Region] = []
    if rules.strict_events:
        before = [Region(r["name"] + BEFORE_EVENTS, player, multiworld) for r in logic["regions"]]
        multiworld.regions.extend(before)
        rules.before_events = before
        before_entrance = menu.connect(before[logic["start_region"]], "Start" + BEFORE_EVENTS)
    world.before_events = before

    def start_at(index: int) -> None:
        starts = [(entrance, regions)] + ([(before_entrance, before)] if before else [])
        for start_entrance, start_regions in starts:
            start_entrance.connected_region.entrances.remove(start_entrance)
            start_entrance.connect(start_regions[index])

    for index, (data, region) in enumerate(zip(logic["regions"], regions)):
        for event in data["events"]:
            rule = rules.build(event["rule"], index)
            if rule is IMPOSSIBLE:
                continue                      # needs tricks above the player's levels
            location = DreadLocation(player, event["location"], None, region)
            if rule:
                location.access_rule = rule
            location.place_locked_item(
                DreadItem(event["item"], ItemClassification.progression, None, player))
            region.locations.append(location)
            if before and event["item"] not in rules.dangerous_events:
                # The same event on the map before events, for that map only (never one it waits for).
                rule = rules.build(event["rule"], index, before_events=True)
                if rule is not IMPOSSIBLE:
                    location = DreadLocation(player, event["location"] + BEFORE_EVENTS, None, before[index])
                    location.show_in_spoiler = False
                    if rule:
                        location.access_rule = rule
                    location.place_locked_item(DreadItem(event["item"] + BEFORE_EVENTS,
                                                         ItemClassification.progression, None, player))
                    before[index].locations.append(location)

        for pickup in data["pickups"]:
            location = DreadLocation(player, _LOCATION_BY_INDEX[pickup["index"]],
                                     DREAD_LOCATION_BASE + pickup["index"], region)
            rule = rules.build(pickup["rule"], index)
            if rule is IMPOSSIBLE:
                location.access_rule = lambda state: False   # moved by _settle_unreachable()
            elif rule:
                location.access_rule = rule
            region.locations.append(location)

    for source, target, requirement in logic["edges"]:
        rule = rules.build(requirement, source)
        if rule is not IMPOSSIBLE:
            edge = regions[source].connect(regions[target], rule=rule)
            if before and any(alt.get("not_yet") for alt in requirement or ()):
                # Archipelago only re-checks an entrance whose rule looks at another region when told which.
                multiworld.register_indirect_condition(before[source], edge)
        if before:
            rule = rules.build(requirement, before_events=True)
            if rule is not IMPOSSIBLE:
                before[source].connect(before[target], rule=rule)

    # Transporters: one entrance each, wired to its destination per seed (rewired if a wiring fails).
    transporters = {t["name"]: t for t in logic["transporters"]}
    exits: dict[tuple[str, int], Any] = {}         # (name, 0 = the map, 1 = the map before events) -> exit
    for copy, copy_regions in enumerate((regions, before) if before else (regions,)):
        for name, transporter in transporters.items():
            rule = rules.build(transporter["rule"], transporter["region"], before_events=bool(copy))
            exits[(name, copy)] = copy_regions[transporter["region"]].connect(
                copy_regions[transporters[transporter["default"]]["region"]],
                f"{name} (transporter)" + (" (before events)" if copy else ""),
                rule=None if rule is IMPOSSIBLE else rule)
            if rule is IMPOSSIBLE:
                exits[(name, copy)].access_rule = lambda state: False

    def wire(connections: dict[str, str]) -> None:
        for (name, copy), exit_ in exits.items():
            exit_.connected_region.entrances.remove(exit_)
            exit_.connect((before if copy else regions)[transporters[connections[name]]["region"]])
        world.transporter_connections = connections

    world.doors = DoorLocks(world, logic, regions, rules, before)
    tracker = getattr(world.multiworld, "dread_tracker", None)
    if tracker:
        wire(tracker.get("transporter_connections") or {name: t["default"] for name, t in transporters.items()})
        world.doors.lock({**world.doors.defaults(), **(tracker.get("door_locks") or {})})
        _choose_start(world, start_at, regions, logic)
    else:
        # A shuffled wiring (or door locks) may leave the game unbeatable (even between regions, Randovania
        # only checks that every region connects): try others, as Randovania regenerates.
        shuffled = world.options.transporter_mode.value != 0 or world.options.door_lock_mode == DoorLockMode.option_by_type
        attempts = 30 if shuffled else 1
        for attempt in range(attempts):
            wire(transporter_wiring(world, logic))
            world.doors.lock(world.doors.distribute())
            try:
                _choose_start(world, start_at, regions, logic)
                break
            except OptionError:
                if attempt == attempts - 1:
                    raise
    _settle_unreachable(world, regions, logic)


# The door sides Randovania makes Power Beam doors for the Other page's "Remove Grapple and Wave locks in the
# path to Itorash" (its Dread base patches).
ITORASH_DOORS = ("Hanubia - Entrance Tall Room - Door to Total Recharge Station North",
                 "Hanubia - Total Recharge Station North - Door to Gold Chozo Warrior Arena")
BACK_IMPOSSIBLE, BACK_IF_MATCHING, BACK_BLAST = (
    "front-blast-back-impossible", "front-blast-back-if-matching", "front-blast-back-blast")


class DoorLocks:
    """
    The changeable doors (Randovania's Door Locks page): each door side's entrance to the side it leads to,
    and the events its locks give once opened, built from the lock each side has this seed the way
    Randovania's world graph builds a door's connection (world_graph_factory._create_dock_connection).
    """

    def __init__(self, world: "MetroidDreadWorld", logic: dict[str, Any], regions: list[Region],
                 rules: _RuleBuilder, before: list[Region]) -> None:
        self.world = world
        self.rules = rules
        self.regions = regions
        self.sides = {side["name"]: side for side in logic["doors"]}
        self.weaknesses = {weakness["name"]: weakness for weakness in logic["door_weaknesses"]}
        self.order = [weakness["name"] for weakness in logic["door_weaknesses"]]
        self.distributor = logic["door_distributor"]
        self.exits = {name: regions[side["region"]].connect(regions[self.sides[side["partner"]]["region"]], name)
                      for name, side in self.sides.items()}
        # The same doors on the map before events (see _RuleBuilder.strict_events), when there is one.
        self.before_exits = {name: before[side["region"]].connect(before[self.sides[side["partner"]]["region"]],
                                                                  name + BEFORE_EVENTS)
                             for name, side in self.sides.items()} if before else {}
        self.events: dict[str, list[DreadLocation]] = {}
        self.locks: dict[str, str] = {}
        self.to_lock: list[str] = []         # Individually: one side of each door to lock after the fill
        self.change_to: set[str] = set()

    def defaults(self) -> dict[str, str]:
        return {name: side["default"] for name, side in self.sides.items()}

    def changed(self) -> dict[str, str]:
        """The sides whose lock isn't the original one: side name -> lock."""
        return {name: lock for name, lock in self.locks.items() if lock != self.sides[name]["default"]}

    def region(self, name: str) -> Region:
        return self.regions[self.sides[name]["region"]]

    def lock(self, locks: dict[str, str]) -> None:
        """Give each door side its lock (side name -> lock), rebuilding the entrances and lock events."""
        self.locks = dict(locks)
        for name in self.sides:
            self._build(name)

    def _open(self, name: str, lock: str) -> Optional[list[dict[str, Any]]]:
        side = self.sides[name]           # a side's own requirement only applies to its original lock
        if lock == side["default"] and "open_override" in side:
            return side["open_override"]
        return self.weaknesses[lock]["open"]

    def _unlock(self, name: str, lock: str) -> Optional[list[dict[str, Any]]]:
        side = self.sides[name]
        if lock == side["default"] and "lock_override" in side:
            return side["lock_override"]
        return self.weaknesses[lock]["lock"]["rule"]

    def _all(self, requirements: list[Optional[list[dict[str, Any]]]], events: list[str],
             before_events: bool = False) -> Optional[Rule] | Impossible:
        """All of the requirements and events, as one rule (for the map before events: with its events)."""
        built = [self.rules.build(requirement, before_events=before_events) for requirement in requirements]
        if before_events:
            events = [event + BEFORE_EVENTS for event in events]
        if IMPOSSIBLE in built:
            return IMPOSSIBLE
        parts = [rule for rule in built if rule is not None]
        player = self.world.player
        if events:
            needed = tuple(events)
            parts.append(lambda state: state.has_all(needed, player))
        if not parts:
            return None
        if len(parts) == 1:
            return parts[0]
        return lambda state: all(part(state) for part in parts)

    def _build(self, name: str) -> None:
        side = self.sides[name]
        partner = self.sides[side["partner"]]
        lock, back = self.locks[name], self.locks[side["partner"]]
        front_lock, back_lock = self.weaknesses[lock].get("lock"), self.weaknesses[back].get("lock")
        needs, gains, unlock = [], [], []
        if front_lock:
            needs.append(side["lock_event"])
            gains.append(side)
            unlock.append(self._unlock(name, lock))
        if back_lock:
            needs.append(partner["lock_event"])
            if not (back_lock["type"] == BACK_IMPOSSIBLE or (back_lock["type"] == BACK_IF_MATCHING and lock != back)):
                gains.append(partner)                 # the other side's lock can be opened from here too
                if back_lock["type"] == BACK_BLAST and lock != back:
                    unlock.append(self._unlock(partner["name"], back))

        for location in self.events.pop(name, []):
            location.parent_region.locations.remove(location)
        events = []
        for exits, before_events in ((self.exits, False), (self.before_exits, True)):
            if name not in exits:
                continue
            rule = self._all([self._open(name, lock)], needs, before_events)
            exits[name].access_rule = (lambda state: False) if rule is IMPOSSIBLE else rule or (lambda state: True)
            region = exits[name].parent_region
            unlock_rule = self._all(unlock, [], before_events)
            if gains and unlock_rule is not IMPOSSIBLE:
                player = self.world.player
                suffix = BEFORE_EVENTS if before_events else ""
                for gained in gains:
                    location = DreadLocation(player, f"{name} [{gained['lock_resource']}]{suffix}", None, region)
                    location.show_in_spoiler = not before_events
                    if unlock_rule:
                        location.access_rule = unlock_rule
                    location.place_locked_item(DreadItem(gained["lock_event"] + suffix,
                                                         ItemClassification.progression, None, player))
                    region.locations.append(location)
                    events.append(location)
        self.events[name] = events

    def distribute(self) -> dict[str, str]:
        """
        Each side's lock before the fill, as Randovania's dock weakness distributor sets them for the Door
        Locks option's mode (distribute_pre_fill_weaknesses). Individually, the doors to change are only
        unlocked here; lock_after_fill() locks them.
        """
        options = self.world.options
        locks = self.defaults()
        modified = set()
        unlocked = self.distributor["unlocked"]
        if options.hanubia_easier_path_to_itorash:
            for name in ITORASH_DOORS:
                locks[name] = unlocked
                modified.add(name)
        self.to_lock = []
        mode = options.door_lock_mode.value
        change_from = set(options.doors_to_change.value)
        self.change_to = set(options.change_doors_to.value)
        if mode == DoorLockMode.option_by_type:
            change_from.discard(unlocked)            # Randovania's page doesn't allow it
        else:
            self.change_to.add(unlocked)
        if mode == DoorLockMode.option_unmodified or not change_from:
            return locks
        to_shuffle = [name for name, side in self.sides.items()
                      if name not in modified and side["default"] in change_from and not side["exclude"]]
        rng = self.world.random

        if mode == DoorLockMode.option_individually:
            unlock = set(to_shuffle) | {self.sides[name]["partner"] for name in to_shuffle}
            for name in unlock:
                locks[name] = unlocked
            doors = []                                # one side of each door
            for name in sorted(unlock):
                if self.sides[name]["partner"] not in doors:
                    doors.append(name)
            rng.shuffle(doors)
            self.to_lock = doors[:int(len(doors) * self.distributor["to_shuffle_proportion"])]
            return locks

        # By Type: each lock to change becomes one of the locks to change to (at random, every one used
        # when there are enough), the door's other side following.
        if not self.change_to:
            raise OptionError(f"Metroid Dread: {self.world.player_name} has no Change Doors To lock chosen.")
        sources = sorted(change_from)
        targets = sorted(self.change_to)
        while len(targets) < len(sources):
            targets.extend(sorted(self.change_to))
        targets.sort()
        rng.shuffle(sources)
        rng.shuffle(targets)
        mapping = dict(zip(sources, targets))
        remaining = list(to_shuffle)
        for name in to_shuffle:
            partner = self.sides[name]["partner"]
            if name not in remaining or partner not in remaining:
                continue
            # The side whose original lock comes first in Randovania's order sets the door's lock.
            if self.order.index(self.sides[partner]["default"]) < self.order.index(self.sides[name]["default"]):
                name, partner = partner, name
            remaining.remove(partner)
        for name in remaining:
            new = mapping[self.sides[name]["default"]]
            partner = self.sides[name]["partner"]
            compatible = new not in self.sides[name]["incompatible"] and new not in self.sides[partner]["incompatible"]
            locks[name] = new if compatible else unlocked
        for name, side in self.sides.items():
            if side["partner"] in remaining:
                locks[name] = locks[side["partner"]]
        return locks

    def lock_after_fill(self) -> None:
        """
        Individually: lock each door to change, in turn, with a lock the player can open by the time they can
        reach it (with the door closed), as Randovania's distribute_post_fill_weaknesses does with its resolver.
        Archipelago's items are all placed by now, so every world's items count; a lock needing only items
        reachable without the door never makes anything unreachable.
        """
        unlocked, closed = self.distributor["unlocked"], self.distributor["locked"]
        for name in self.to_lock:
            partner = self.sides[name]["partner"]
            weights = {unlocked: 1.0}
            if self.change_to != {unlocked}:
                exits = [exits[side] for exits in (self.exits, self.before_exits) for side in (name, partner)
                         if side in exits]
                rules = [exit_.access_rule for exit_ in exits]
                for exit_ in exits:
                    exit_.access_rule = lambda state: False
                state = self._state_reaching(name, partner)
                for exit_, rule in zip(exits, rules):
                    exit_.access_rule = rule
                if state is not None:
                    excluded = set(self.sides[name]["incompatible"]) | set(self.sides[partner]["incompatible"])
                    candidates = self.change_to - excluded
                    if (closed in candidates and self.region(name).can_reach(state)
                            and self.region(partner).can_reach(state)):
                        weights[closed] = 2.0         # closed for good: both sides are reachable without it
                    for lock in sorted(candidates - set(weights) - {closed}):
                        weakness = self.weaknesses[lock]
                        if self._satisfied(weakness["open"], state) and (
                                "lock" not in weakness or self._satisfied(weakness["lock"]["rule"], state)):
                            weights[lock] = 1.0
            choices = sorted(weights)
            chosen = self.world.random.choices(choices, [weights[lock] for lock in choices])[0]
            self.locks[name] = self.locks[partner] = chosen
            self._build(name)
            self._build(partner)
        if self.before_exits and self.to_lock:
            # The new locks' events on the map before events that it never reaches (e.g. after Kraid) would
            # fail Archipelago's accessibility check: left out, as _settle_unreachable() does before the fill.
            state = self.world.multiworld.get_all_state(False)
            for events in self.events.values():
                for location in list(events):
                    if location.name.endswith(BEFORE_EVENTS) and not location.can_reach(state):
                        location.parent_region.locations.remove(location)
                        events.remove(location)

    def _satisfied(self, requirement: Optional[list[dict[str, Any]]], state: CollectionState) -> bool:
        rule = self.rules.build(requirement)
        return rule is not IMPOSSIBLE and (rule is None or rule(state))

    def _state_reaching(self, name: str, partner: str) -> Optional[CollectionState]:
        """The items every world has, sphere by sphere, when either side of the door is first reached."""
        multiworld = self.world.multiworld
        state = CollectionState(multiworld)
        sides = (self.region(name), self.region(partner))
        remaining = [location for location in multiworld.get_filled_locations() if location.item.advancement]
        while True:
            if any(region.can_reach(state) for region in sides):
                return state
            sphere = [location for location in remaining if location.can_reach(state)]
            if not sphere:
                return None
            for location in sphere:
                state.collect(location.item, True, location)
            collected = set(sphere)
            remaining = [location for location in remaining if location not in collected]


# Random Starting Pickups add upgrades "if necessary to make the game possible" (Randovania): when the starting
# items reach no pickup at all from the start, Archipelago's fill fails, so upgrades are added until they reach
# STARTING_PICKUPS_TARGET (fewer, and starts deep in the game still failed to fill). Starts reaching some pickups
# fill as they are.
STARTING_PICKUPS_TARGET = 6


def transporter_wiring(world: "MetroidDreadWorld", logic: dict[str, Any]) -> dict[str, str]:
    """
    Where each transporter leads (transporter name -> the transporter it sends you to), as Randovania's
    teleporter distributor does for the Transporters option's mode. Pairs not chosen to be randomized keep
    their original destination.
    """
    transporters = {t["name"]: t for t in logic["transporters"]}
    connections = {name: t["default"] for name, t in transporters.items()}
    mode = world.options.transporter_mode.value
    if mode == 0:
        return connections
    chosen = world.options.transporters_to_randomize.value
    editable = sorted(name for name, t in transporters.items() if min(name, t["default"]) in chosen)
    rng = world.random

    def region_of(name: str) -> str:
        return name.split(" - ", 1)[0]

    if mode in (1, 2):
        if mode == 2:
            pool = list(editable)
            rng.shuffle(pool)
            while pool:
                a, b = pool.pop(), pool.pop()
                connections[a], connections[b] = b, a
            return connections
        while True:   # Randovania's try_randomize_teleporters: between regions, every region reachable
            pairs: dict[str, str] = {}
            remaining = list(editable)
            by_region: dict[str, list[str]] = {}
            for name in remaining:
                by_region.setdefault(region_of(name), []).append(name)
            failed = False
            while remaining:
                sources = max(by_region.values(), key=len)
                targets = [name for name in remaining if name not in sources]
                if not targets:
                    failed = True
                    break
                source, target = sources[0], rng.choice(targets)
                pairs[source], pairs[target] = target, source
                for name in (source, target):
                    by_region[region_of(name)].remove(name)
                    remaining.remove(name)
            if failed:
                continue
            # Every transporter reachable from the first: through its region, or the room another leads to.
            unreached = list(editable)
            frontier = [unreached.pop(0)]
            while unreached and frontier:
                found = [name for name in unreached
                         if any(region_of(name) == region_of(f) or name == pairs[f] for f in frontier)]
                for name in found:
                    unreached.remove(name)
                frontier = found
            if not unreached:
                connections.update(pairs)
                return connections
    targets = list(editable)
    rng.shuffle(targets)
    for name in editable:
        connections[name] = rng.choice(targets) if mode == 4 else targets.pop()
    return connections


def _choose_start(world: "MetroidDreadWorld", start_at: Callable[[int], None], regions: list[Region],
                  logic: dict[str, Any]) -> None:
    """
    Pick where the game starts, at random from the Starting Area option, as Randovania does. As
    Randovania's Random Starting Pickups do, upgrades are added to the starting items when the start
    reaches too few pickups, up to the option's maximum. Starts that can't work are skipped: those
    from which Raven Beak can't be reached at all (without tricks, Elun's and Cataris' East Save
    Stations), and those needing more starting upgrades than the maximum allows.
    """
    allowed = world.options.starting_locations.value
    candidates = [start for start in logic["start_locations"] if start["name"] in allowed]
    if not candidates:
        raise OptionError(f"Metroid Dread: {world.player_name} has no Starting Area chosen.")
    if getattr(world.multiworld, "dread_tracker", False):
        # The client's tracker rebuilding a generated world: the slot data names the start chosen then
        # (and the starting items it added are already in the tracker's items).
        start = candidates[0]
        start_at(start["region"])
        world.starting_location = start
        return
    world.random.shuffle(candidates)
    events = [loc for region in regions + world.before_events for loc in region.locations if loc.address is None]
    pickups = [loc for region in regions for loc in region.locations if loc.address is not None]
    plan = world._pickup_plan()
    extra_allowed = (world.options.maximum_random_starting_pickups.value
                     - min(world.options.minimum_random_starting_pickups.value,
                           world.options.maximum_random_starting_pickups.value))

    def reachable(extra: list[str], everything: bool = False) -> tuple[int, bool, int]:
        """(pickups reached, Raven Beak reached, regions reached) with the starting items and extra (or every item)."""
        state = CollectionState(world.multiworld)
        if everything:
            for name, count in world.obtainable_items().items():
                state.prog_items[player][name] = count
        for name in extra:
            state.prog_items[player][name] += 1
        state.sweep_for_advancements(locations=events)
        return (sum(loc.can_reach(state) for loc in pickups), state.has(logic["victory_item"], player),
                sum(region.can_reach(state) for region in regions))

    player = world.player
    reasons = []
    for start in candidates:
        world.starting_location = start          # (rules check where the game starts)
        start_at(start["region"])
        if not reachable([], everything=True)[1]:
            excluded = world.excluded_upgrades
            reasons.append(f"{start['name']} can't reach Raven Beak"
                           + (f" without the Excluded upgrades ({', '.join(excluded)})" if excluded else ""))
            continue
        # Add upgrades from the pool while the start reaches too few pickups: each time the one that
        # opens the most pickups, then rooms (ties at random), as long as the maximum allows.
        extra: list[str] = []
        count = reachable(extra)[0]
        target = STARTING_PICKUPS_TARGET if count == 0 else 1
        while count < target and len(extra) < extra_allowed:
            options = sorted(set(plan["pool"]) - set(extra))
            world.random.shuffle(options)
            best = max(options, key=lambda item: (lambda r: (r[0], r[2]))(reachable(extra + [item])), default=None)
            if best is None:
                break
            extra.append(best)
            count = reachable(extra)[0]
        if count < target:
            reasons.append(f"{start['name']} needs more starting upgrades than Maximum Random Starting Pickups allows")
            continue
        for item in extra:
            plan["pool"].remove(item)
            plan["starting"].append(item)
            world.multiworld.push_precollected(world.create_item(item))
        world.starting_location = start
        return
    advice = ("Include the Excluded upgrades the game needs, or choose other starting places"
              if all("Raven Beak" in reason for reason in reasons) else
              "Raise Maximum Random Starting Pickups, or choose other starting places")
    raise OptionError(f"Metroid Dread: {world.player_name} has no Starting Area that works: "
                      + "; ".join(reasons[:4]) + ("; ..." if len(reasons) > 4 else "") + f". {advice}.")


def _settle_unreachable(world: "MetroidDreadWorld", regions: list[Region], logic: dict[str, Any]) -> None:
    """
    Archipelago needs every location reachable once the player has everything.
    With the player's trick levels and Excluded upgrades, some may not be:
      * pickups only reachable with tricks: moved next to their room (exported
        per pickup) and excluded, so they only ever hold filler;
      * pickups only an Excluded upgrade reaches: likewise, moved to the start;
      * events that can't be reached: left out, since nothing can use them.
    """
    player = world.player
    state = CollectionState(world.multiworld)
    # Vanilla upgrades only count once their own location is reached.
    vanilla = dict(world._pickup_plan()["vanilla"])
    for name, count in world.obtainable_items().items():
        state.prog_items[player][name] = count
    for item in vanilla.values():
        state.prog_items[player][item] -= 1
    events = [loc for region in regions + world.before_events for loc in region.locations if loc.address is None]
    by_name = {loc.name: loc for region in regions for loc in region.locations}
    while True:
        state.sweep_for_advancements(locations=events)
        reached = [location for location in vanilla if by_name[location].can_reach(state)]
        if not reached:
            break
        for location in reached:
            state.prog_items[player][vanilla.pop(location)] += 1
        state.stale[player] = True            # set directly, so reachability must be recomputed
    for location, item in vanilla.items():
        raise OptionError(f"Metroid Dread: {world.player_name} set {item} to Vanilla, but its location ({location}) "
                          "can't be reached: it needs an Excluded upgrade, or tricks you haven't enabled.")
    if not state.has(logic["victory_item"], player):
        raise OptionError(f"Metroid Dread: {world.player_name} can't finish the game: an Excluded upgrade "
                          f"({', '.join(world.excluded_upgrades) or 'none'}) is needed to reach Raven Beak.")

    fallback = {t["index"]: t["region"] for t in logic["trick_only_pickups"]}
    for region in world.before_events:         # its events that can't happen there (e.g. after Kraid)
        for location in list(region.locations):
            if not location.can_reach(state):
                region.locations.remove(location)
    for region in regions:
        for location in list(region.locations):
            if location.can_reach(state):
                continue
            region.locations.remove(location)
            if location.address is None:
                continue                      # an event the player's tricks can't reach
            index = location.address - DREAD_LOCATION_BASE
            target = regions[fallback.get(index, logic["start_region"])]
            if not target.can_reach(state):   # the exported room needs an Excluded upgrade
                target = regions[logic["start_region"]]
            moved = DreadLocation(player, location.name, location.address, target)
            moved.progress_type = LocationProgressType.EXCLUDED
            target.locations.append(moved)


def completion_rule(world: "MetroidDreadWorld") -> Rule:
    victory_item = load_logic()["victory_item"]
    return lambda state: state.has(victory_item, world.player)
