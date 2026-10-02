"""
Tracker data for the client: what the player has, and which locations they can
reach now. Reachability uses the world's own regions and rules, evaluated with
Archipelago's CollectionState exactly as during generation.
"""
from __future__ import annotations

import collections
from argparse import Namespace
from typing import Any, Dict, Iterable, List, Optional, Set

GAME = "Metroid Dread"

# How the Items tab groups the upgrades, in the order Samus usually finds them.
UPGRADE_GROUPS: List[tuple[str, List[str]]] = [
    ("Beams", ["Charge Beam", "Wide Beam", "Plasma Beam", "Wave Beam", "Diffusion Beam", "Grapple Beam"]),
    ("Missiles", ["Missiles", "Super Missile", "Ice Missile", "Storm Missile"]),
    ("Suits and Morph Ball", ["Varia Suit", "Gravity Suit", "Morph Ball", "Bomb", "Cross Bomb",
                              "Power Bomb", "Spider Magnet"]),
    ("Movement", ["Slide", "Flash Shift", "Speed Booster", "Spin Boost", "Space Jump", "Screw Attack"]),
    ("Aeion", ["Phantom Cloak", "Pulse Radar"]),
]
# The expansions the Items tab lists; how many the pool holds comes from the slot data.
EXPANSIONS = ["Energy Tank", "Energy Part", "Missile Tank", "Missile+ Tank", "Power Bomb Tank",
              "Flash Shift Upgrade", "Speed Booster Upgrade"]


def area_of(location_name: str) -> str:
    """'Artaria - Waterfall - Pickup (Missile Tank)' -> 'Artaria'."""
    return location_name.split(" - ", 1)[0]


def room_of(location_name: str) -> str:
    """'Artaria - Waterfall - Pickup (Missile Tank)' -> 'Waterfall - Pickup (Missile Tank)'."""
    return location_name.split(" - ", 1)[-1]


class DreadLogic:
    """The world's regions and rules for one player, built from the slot's options."""

    def __init__(self, slot_data: Dict[str, Any]) -> None:
        from BaseClasses import CollectionState, ItemClassification, MultiWorld
        from worlds import AutoWorld
        from worlds.metroid_dread.Locations import LOCATION_TABLE

        self._CollectionState = CollectionState
        self._progression = ItemClassification.progression
        multiworld = MultiWorld(1)
        multiworld.game = {1: GAME}
        multiworld.player_name = {1: "Tracker"}
        multiworld.set_seed(0)
        # Rebuilding a generated world: it uses the recorded start and transporter wiring from the slot data.
        multiworld.dread_tracker = slot_data or {"tracker": True}
        world_class = AutoWorld.AutoWorldRegister.world_types[GAME]
        args = Namespace()
        for name, option in world_class.options_dataclass.type_hints.items():
            value = slot_data.get(name, option.default)
            setattr(args, name, {1: option.from_any(value)})
        multiworld.set_options(args)
        multiworld.state = CollectionState(multiworld)
        AutoWorld.call_all(multiworld, "create_regions")
        self._multiworld = multiworld
        self._world = multiworld.worlds[1]
        self._locations = [multiworld.get_location(name, 1) for name in LOCATION_TABLE]

    def reachable(self, items: collections.Counter) -> Set[int]:
        """Location ids reachable with exactly these items (by name)."""
        state = self._CollectionState(self._multiworld)
        state.prog_items[1].clear()
        for name, count in items.items():
            for _ in range(count):
                item = self._world.create_item(name)
                item.classification = self._progression   # count every Missile Tank the player has
                state.collect(item, prevent_sweep=True)
        state.sweep_for_advancements()   # collects the reachable events
        return {location.address for location in self._locations if location.can_reach(state)}


class TrackerState:
    """What the Items and Locations tabs show, derived from the client's state."""

    def __init__(self, slot_data: Dict[str, Any], starting_items: Iterable[str],
                 received_items: Iterable[str], checked: Iterable[int], all_locations: Iterable[int],
                 logic: Optional[DreadLogic]) -> None:
        from worlds.metroid_dread.Locations import LOCATION_TABLE

        starting_items = list(starting_items)
        self.items = collections.Counter(starting_items)
        self.items.update(received_items)
        self.starting_missiles = int(slot_data.get("starting_missiles", 15))
        self.energy_per_tank = int(slot_data.get("energy_per_tank", 100))
        self.slot_data = slot_data   # ammo amounts and expansion counts (older seeds: Randovania's defaults)
        # How many of each expansion the pool holds, and Samus starts with (None: unknown, older seeds).
        self.expansion_totals: Dict[str, Optional[int]] = dict(slot_data.get("expansion_counts") or {
            "Energy Tank": 8, "Energy Part": 16, "Missile+ Tank": 11, "Power Bomb Tank": 13})
        starting = collections.Counter(starting_items)
        for name, total in self.expansion_totals.items():
            self.expansion_totals[name] = total + starting[name]
        self.immediate_parts = bool(slot_data.get("immediate_energy_parts", True))
        self.dna_required = int(slot_data.get("required_dna_count", 0))
        self.checked = set(checked)
        self.names = {ap_id: name for name, ap_id in LOCATION_TABLE.items()}
        self.all_locations = [ap_id for ap_id in all_locations if ap_id in self.names]
        self.reachable = logic.reachable(self.items) if logic else set()
        # For display, progressive items count as the upgrades they've given so far.
        from worlds.metroid_dread.Items import PROGRESSIVE_ITEMS
        for progressive, members in PROGRESSIVE_ITEMS.items():
            for member in members[:self.items.pop(progressive, 0)]:
                self.items[member] += 1

    def has(self, item: str) -> bool:
        return self.items[item] > 0

    @property
    def max_energy(self) -> int:
        from worlds.metroid_dread.Logic import max_energy
        return max_energy(self.energy_per_tank, self.items["Energy Tank"], self.items["Energy Part"],
                          self.immediate_parts)

    @property
    def max_missiles(self) -> int:
        if not self.has("Missiles"):
            return 0
        get = self.slot_data.get
        return (self.starting_missiles + get("missile_tank_ammo", 2) * self.items["Missile Tank"]
                + get("missile_plus_tank_ammo", 10) * self.items["Missile+ Tank"])

    @property
    def max_power_bombs(self) -> int:
        if not self.has("Power Bomb"):
            return 0
        get = self.slot_data.get
        return get("power_bomb_ammo", 2) + get("power_bomb_tank_ammo", 1) * self.items["Power Bomb Tank"]

    @property
    def dna(self) -> int:
        return sum(count for name, count in self.items.items() if name.startswith("Metroid DNA"))

    def areas(self) -> Dict[str, List[tuple[str, int, bool, bool]]]:
        """Area -> [(room/pickup name, location id, checked, reachable)], in location order."""
        areas: Dict[str, List[tuple[str, int, bool, bool]]] = collections.OrderedDict()
        for ap_id in sorted(self.all_locations):
            name = self.names[ap_id]
            areas.setdefault(area_of(name), []).append(
                (room_of(name), ap_id, ap_id in self.checked, ap_id in self.reachable))
        return areas
