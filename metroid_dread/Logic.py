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
from .Options import ENVIRONMENT_DAMAGE_OPTIONS, LOGIC_DAMAGE_PER_SECOND, DamageStrictness
from .TrickOptions import TRICK_OPTIONS

if TYPE_CHECKING:
    from . import MetroidDreadWorld

Rule = Callable[[CollectionState], bool]


class Impossible:
    """A requirement no alternative of which the player's trick levels allow."""


IMPOSSIBLE = Impossible()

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
        self.energy_per_tank = world.options.energy_per_tank.value
        self.immediate_parts = bool(world.options.immediate_energy_parts.value)
        self.damage_strictness = DamageStrictness.multipliers[world.options.damage_strictness.value]
        self.high_danger = bool(world.options.allow_highly_dangerous_logic.value)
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
            if not state.has("Flash Shift", p):
                return 0
            return self.flash_upgrades_included + self.flash_upgrade_amount * state.count(key, p)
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

    def alternative(self, alt: dict[str, Any]) -> Rule:
        p = self.player
        has = tuple(name for name in alt.get("has", ()) if name not in self.tiers and name not in AMOUNT_ITEMS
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

    def build(self, requirement: Optional[list[dict[str, Any]]]) -> Optional[Rule] | Impossible:
        """None = always accessible; IMPOSSIBLE = never (every alternative needs tricks the player hasn't)."""
        if requirement is None:
            return None
        allowed = [alt for alt in requirement if self.allows(alt)]
        if not allowed:
            return IMPOSSIBLE
        if any(self.free(alt) for alt in allowed):
            return None                       # only needs tricks, settings or events the player has
        alternatives = [self.alternative(alt) for alt in allowed]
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

    for data, region in zip(logic["regions"], regions):
        for event in data["events"]:
            rule = rules.build(event["rule"])
            if rule is IMPOSSIBLE:
                continue                      # needs tricks above the player's levels
            location = DreadLocation(player, event["location"], None, region)
            if rule:
                location.access_rule = rule
            location.place_locked_item(
                DreadItem(event["item"], ItemClassification.progression, None, player))
            region.locations.append(location)

        for pickup in data["pickups"]:
            location = DreadLocation(player, _LOCATION_BY_INDEX[pickup["index"]],
                                     DREAD_LOCATION_BASE + pickup["index"], region)
            rule = rules.build(pickup["rule"])
            if rule is IMPOSSIBLE:
                location.access_rule = lambda state: False   # moved by _settle_unreachable()
            elif rule:
                location.access_rule = rule
            region.locations.append(location)

    for source, target, requirement in logic["edges"]:
        rule = rules.build(requirement)
        if rule is not IMPOSSIBLE:
            regions[source].connect(regions[target], rule=rule)

    # Transporters: one entrance each, wired to its destination per seed (rewired if a wiring fails).
    transporters = {t["name"]: t for t in logic["transporters"]}
    exits = {}
    for name, transporter in transporters.items():
        rule = rules.build(transporter["rule"])
        exits[name] = regions[transporter["region"]].connect(
            regions[transporters[transporter["default"]]["region"]],
            rule=None if rule is IMPOSSIBLE else rule)
        if rule is IMPOSSIBLE:
            exits[name].access_rule = lambda state: False

    def wire(connections: dict[str, str]) -> None:
        for name, destination in connections.items():
            exit_ = exits[name]
            exit_.connected_region.entrances.remove(exit_)
            exit_.connect(regions[transporters[destination]["region"]])
        world.transporter_connections = connections

    tracker = getattr(world.multiworld, "dread_tracker", None)
    if tracker:
        wire(tracker.get("transporter_connections") or {name: t["default"] for name, t in transporters.items()})
        _choose_start(world, menu, entrance, regions, logic)
    else:
        # A shuffled wiring may leave the game unbeatable (even between regions, Randovania only checks that
        # every region connects): try others, as Randovania regenerates.
        attempts = 1 if world.options.transporter_mode.value == 0 else 30
        for attempt in range(attempts):
            wire(transporter_wiring(world, logic))
            try:
                _choose_start(world, menu, entrance, regions, logic)
                break
            except OptionError:
                if attempt == attempts - 1:
                    raise
    _settle_unreachable(world, regions, logic)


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


def _choose_start(world: "MetroidDreadWorld", menu: Region, entrance: Any, regions: list[Region],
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
        entrance.connected_region.entrances.remove(entrance)
        entrance.connect(regions[start["region"]])
        world.starting_location = start
        return
    world.random.shuffle(candidates)
    events = [loc for region in regions for loc in region.locations if loc.address is None]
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
        entrance.connected_region.entrances.remove(entrance)
        entrance.connect(regions[start["region"]])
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
    events = [loc for region in regions for loc in region.locations if loc.address is None]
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
