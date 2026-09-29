"""
Build Metroid Dread's regions, events and access rules from data/logic.json.

The JSON is exported from Randovania's Dread database by tools/export_logic.py;
see that script for what it contains. Each requirement is a list of
alternatives (any may be satisfied); each alternative combines:
    has     items/events that must all be collected
    min     minimum amounts (item counts, or derived ammo quantities)
    damage  damage by type that must be survivable with current energy
    dna     the configured number of Metroid DNA
"""
from __future__ import annotations

import json
import pkgutil
from typing import TYPE_CHECKING, Any, Callable, Optional

from BaseClasses import CollectionState, ItemClassification, LocationProgressType, Region

from .Items import DreadItem
from .Locations import DREAD_LOCATION_BASE, LOCATION_TABLE, DreadLocation

if TYPE_CHECKING:
    from . import MetroidDreadWorld

Rule = Callable[[CollectionState], bool]

POWER_BOMB_AMMO = 2          # ammo that comes with the Power Bomb item (Randovania default)

_LOCATION_BY_INDEX = {ap_id - DREAD_LOCATION_BASE: name for name, ap_id in LOCATION_TABLE.items()}
_logic: Optional[dict[str, Any]] = None


def load_logic() -> dict[str, Any]:
    global _logic
    if _logic is None:
        raw = pkgutil.get_data(__package__, "data/logic.json")
        assert raw is not None, "metroid_dread/data/logic.json is missing"
        _logic = json.loads(raw)
    return _logic


class _RuleBuilder:
    """Turns exported requirements into CollectionState predicates for one player."""

    def __init__(self, world: "MetroidDreadWorld", damage_reductions: dict[str, dict[str, float]]) -> None:
        self.player = world.player
        self.starting_missiles = world.options.starting_missiles.value
        self.energy_per_tank = world.options.energy_per_tank.value
        self.dna_required = world.options.required_dna_count.value
        self.damage_reductions = damage_reductions

    def quantity(self, state: CollectionState, key: str) -> int:
        p = self.player
        if key == "@missile_ammo":
            if not state.has("Missiles", p):
                return 0
            return (self.starting_missiles + 2 * state.count("Missile Tank", p)
                    + 10 * state.count("Missile+ Tank", p))
        if key == "@power_bomb_ammo":
            if not state.has("Power Bomb", p):
                return 0
            return POWER_BOMB_AMMO + state.count("Power Bomb Tank", p)
        return state.count(key, p)

    def energy(self, state: CollectionState) -> int:
        p = self.player
        # The game starts Samus at one tank minus 1 (99 with the default 100).
        return (self.energy_per_tank - 1 + self.energy_per_tank * state.count("Energy Tank", p)
                + self.energy_per_tank * state.count("Energy Part", p) // 4)

    def damage_taken(self, state: CollectionState, damage: tuple[tuple[str, int], ...]) -> float:
        total = 0.0
        for damage_type, amount in damage:
            multipliers = [m for item, m in self.damage_reductions.get(damage_type, {}).items()
                           if state.has(item, self.player)]
            total += amount * (min(multipliers) if multipliers else 1.0)
        return total

    def alternative(self, alt: dict[str, Any]) -> Rule:
        p = self.player
        has = tuple(alt.get("has", ()))
        minimum = tuple(alt.get("min", {}).items())
        damage = tuple(alt.get("damage", {}).items())
        dna = self.dna_required if alt.get("dna") else 0

        def rule(state: CollectionState) -> bool:
            if has and not state.has_all(has, p):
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

    def build(self, requirement: Optional[list[dict[str, Any]]]) -> Optional[Rule]:
        """None = always accessible."""
        if requirement is None:
            return None
        alternatives = [self.alternative(alt) for alt in requirement]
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
    menu.connect(regions[logic["start_region"]])

    for data, region in zip(logic["regions"], regions):
        for event in data["events"]:
            location = DreadLocation(player, event["location"], None, region)
            rule = rules.build(event["rule"])
            if rule:
                location.access_rule = rule
            location.place_locked_item(
                DreadItem(event["item"], ItemClassification.progression, None, player))
            region.locations.append(location)

        for pickup in data["pickups"]:
            location = DreadLocation(player, _LOCATION_BY_INDEX[pickup["index"]],
                                     DREAD_LOCATION_BASE + pickup["index"], region)
            rule = rules.build(pickup["rule"])
            if rule:
                location.access_rule = rule
            region.locations.append(location)

    # Pickups Randovania only reaches with tricks: placed next to their room and
    # excluded, so they only ever hold filler and nothing depends on them.
    for trick_only in logic["trick_only_pickups"]:
        name = _LOCATION_BY_INDEX[trick_only["index"]]
        for region in regions:
            existing = next((loc for loc in region.locations if loc.name == name), None)
            if existing:
                region.locations.remove(existing)
                break
        target = regions[trick_only["region"]]
        location = DreadLocation(player, name, DREAD_LOCATION_BASE + trick_only["index"], target)
        location.progress_type = LocationProgressType.EXCLUDED
        target.locations.append(location)

    for source, target, requirement in logic["edges"]:
        regions[source].connect(regions[target], rule=rules.build(requirement))


def completion_rule(world: "MetroidDreadWorld") -> Rule:
    victory_item = load_logic()["victory_item"]
    return lambda state: state.has(victory_item, world.player)
