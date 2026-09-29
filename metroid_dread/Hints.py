"""
In-game hints for the patch file:
  * Navigation Station hints, replacing ADAM's dialogue (like Randovania):
    "<Player>'s <item> can be found in <area>." for progression items placed
    in this Dread world, for any player.
  * Metroid DNA hints for the DNA objective: where each required DNA is.
Colours match Randovania's Dread hints: player pink, item yellow, place blue.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from BaseClasses import ItemClassification, LocationProgressType

from .Logic import load_logic

if TYPE_CHECKING:
    from . import MetroidDreadWorld

WHITE, PLAYER, ITEM, PLACE = "{c0}", "{c3}", "{c1}", "{c5}"


def _possessive(name: str) -> str:
    return f"{PLAYER}{name}'s{WHITE}"


def _area(location_name: str) -> str:
    """'Artaria - Waterfall - Pickup (Energy Part)' -> 'Artaria'."""
    return location_name.split(" - ")[0]


def navigation_hints(world: "MetroidDreadWorld") -> list[dict[str, Any]]:
    """One hint per Navigation Station, about progression items in this world."""
    multiworld = world.multiworld
    majors, others = [], []
    for location in multiworld.get_locations(world.player):
        item = location.item
        if (location.address is None or item is None or not item.advancement
                or location.progress_type == LocationProgressType.EXCLUDED):
            continue
        if ItemClassification.progression_skip_balancing in item.classification:
            others.append(location)        # expansions and DNA: less interesting
        else:
            majors.append(location)
    world.random.shuffle(majors)
    world.random.shuffle(others)
    chosen = majors + others

    hints = []
    for station, location in zip(load_logic()["hint_nodes"], chosen):
        owner = multiworld.player_name[location.item.player]
        hints.append({
            "hint_id": station["hint_id"],
            "accesspoint_actor": station["accesspoint_actor"],
            "text": f"{_possessive(owner)} {ITEM}{location.item.name}{WHITE} can be found in "
                    f"{PLACE}{_area(location.name)}{WHITE}.",
        })
    return hints


def dna_hints(world: "MetroidDreadWorld") -> list[str]:
    """Pages for the DNA objective, three DNA per page (lines separated by '|')."""
    required = world.options.required_dna_count.value
    if not required:
        return []
    multiworld = world.multiworld
    wanted = {f"Metroid DNA {i}" for i in range(1, required + 1)}
    lines: dict[str, str] = {}
    for location in multiworld.get_locations():
        item = location.item
        if item is None or item.player != world.player or item.name not in wanted:
            continue
        if location.player == world.player:
            where = f"{PLACE}{_area(location.name)}{WHITE}"
        else:
            where = f"{_possessive(multiworld.player_name[location.player])} world: {PLACE}{location.name}{WHITE}"
        lines[item.name] = f"{ITEM}{item.name}{WHITE} is in {where}."
    ordered = [lines[f"Metroid DNA {i}"] for i in range(1, required + 1) if f"Metroid DNA {i}" in lines]
    return ["|".join(ordered[i:i + 3]) for i in range(0, len(ordered), 3)]
