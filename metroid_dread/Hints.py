"""
In-game hints for the patch file:
  * Navigation Station hints, replacing ADAM's dialogue (like Randovania):
    "<Player>'s <item> can be found in <area>." for progression items placed
    in this Dread world, for any player.
  * Metroid DNA hints for the DNA objective: where each required DNA is.
Colours match Randovania's Dread hints: player pink, item yellow, place blue, jokes green.
With Enable Random Hints off, every station tells a joke instead, like Randovania.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from BaseClasses import ItemClassification, LocationProgressType

from .Logic import load_logic

if TYPE_CHECKING:
    from . import MetroidDreadWorld

WHITE, PLAYER, ITEM, PLACE, JOKE = "{c0}", "{c3}", "{c1}", "{c5}", "{c4}"
# With Metroid DNA required, the game shows the DNA hints at this station instead (open-dread-rando's
# objective patch), so like Randovania it gets a joke rather than wasting an item hint.
DNA_STATION = "LAB_2"   # Dairon - Navigation Station North

# Randovania's joke hints (randovania/exporter/hints/joke_hints.py, GPL-3.0).
JOKE_HINTS = [
    "By this point in your run, you should have consumed at least 200 mL of water to maintain optimum hydration.",
    "Don't forget that you can always get help if you are struggling.",
    "Back in my day, we didn't need hints!",
    "I wonder how many players will see this message...?",
    "Imagining this hint is left as an exercise to the player.",
    "Made you look!",
    "Want a hint? Just go where the items are.",
    "For optimal play, ensure proper posture and a positive mental attitude.",
    "A useless hint can be found here.",
    "We're all very proud of you.",
    "You've been playing the game for a while. Why not take a break?",
    "Hints are never gonna give you up, never gonna let you down.",
    "1, 2, 3, 4! Of randomization I want more!",
    "If you have a randomized game that you like, consider sharing it!",
    "You found me!",
    "If you're reading this, then you're awesome.",
    "After you're done with your play session, how about going for a little walk?",
    "Are you enjoying your playthrough thus far?",
    "Maybe the true hints were the friends we made along the way.",
    "If you were hoping for a useful hint, then you got the short end of the stick.",
    "You were expecting a useful hint, but it was me, a joke hint!",
    "I wish you luck!",
    "Posture check! Stretch your wrists, flex your fingers, and straighten your back.",
    "It's fine to not finish all of your games. After all, if they're not fun, why bother?",
    "By the time you finished reading this hint, you already could have been further ahead.",
    "What is a hint? A miserable little pile of secrets!",
    "They say that not all hints are useful.",
    "You get nothing! You lose! Good day, sir!",
]


def _possessive(name: str) -> str:
    return f"{PLAYER}{name}'s{WHITE}"


def _area(location_name: str) -> str:
    """'Artaria - Waterfall - Pickup (Energy Part)' -> 'Artaria'."""
    return location_name.split(" - ")[0]


def navigation_hints(world: "MetroidDreadWorld") -> list[dict[str, Any]]:
    """
    One hint per Navigation Station, about progression items in this world; or a
    joke, at every station with random hints off, and at the DNA station.
    """
    multiworld = world.multiworld
    stations = load_logic()["hint_nodes"]
    joke_stations = [station for station in stations if not world.options.enable_random_hints
                     or (station["hint_id"] == DNA_STATION and world.options.required_dna_count)]
    jokes = world.random.sample(JOKE_HINTS, len(joke_stations))
    hints = [_hint(station, f"{JOKE}{joke}{WHITE}") for station, joke in zip(joke_stations, jokes)]
    stations = [station for station in stations if station not in joke_stations]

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

    for station, location in zip(stations, chosen):
        owner = multiworld.player_name[location.item.player]
        hints.append(_hint(station, f"{_possessive(owner)} {ITEM}{location.item.name}{WHITE} can be found in "
                                    f"{PLACE}{_area(location.name)}{WHITE}."))
    # In the stations' order, whichever got a joke.
    order = {station["hint_id"]: i for i, station in enumerate(load_logic()["hint_nodes"])}
    return sorted(hints, key=lambda hint: order[hint["hint_id"]])


def _hint(station: dict[str, Any], text: str) -> dict[str, Any]:
    return {"hint_id": station["hint_id"], "accesspoint_actor": station["accesspoint_actor"], "text": text}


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
