"""
Randovania preset files (.rdvpreset) for Metroid Dread: our options to and from Randovania 11.0.0's format.

The export starts from Randovania's own Starter Preset (data/rdv_starter_preset.json, schema 121, written
by Randovania 11.0.0) and sets every setting these options cover, so Randovania can load the file as is.
The import reads those settings back. Settings these options can't express are found by exporting
the imported options again and comparing with the file: whatever differs is reported, not silently lost.
"""
from __future__ import annotations

import copy
import json
import pkgutil
import uuid
from typing import Any, Dict, List, Optional, Tuple

from .Items import PROGRESSIVE_ITEMS
from .Locations import DREAD_LOCATION_BASE, LOCATION_TABLE
from .Logic import load_logic
from .Options import (ENVIRONMENT_DAMAGE_OPTIONS, LIGHTS_OPTIONS, PICKUP_OPTIONS, PROGRESSIVE_OPTIONS,
                      DamageStrictness, MetroidDreadOptions)
from .TrickOptions import TRICK_OPTIONS

RDV_FILE = ".rdvpreset"
RDV_SCHEMA_VERSION = 121          # Randovania 11.0.0's
_STARTER: Optional[Dict[str, Any]] = None

# Our choice values -> Randovania's (by option value).
TRANSPORTER_MODES = ["vanilla", "randomized", "two-way-unchecked", "one-way-teleporter",
                     "one-way-teleporter-replacement"]
DOOR_MODES = ["original", "individual-dock", "weaknesses-to-weakness"]
MODEL_STYLES = ["all-visible", "hide-model", "hide-scan", "hide-all"]
DATA_SOURCES = ["etm", "random"]
TRICK_LEVELS = ["disabled", "beginner", "intermediate", "advanced", "expert", "ludicrous"]
# Items that are always starting items here (Missiles with the Starting Missiles option).
ALWAYS_STARTING = ("Missiles", "Slide")


def starter_preset() -> Dict[str, Any]:
    global _STARTER
    if _STARTER is None:
        raw = pkgutil.get_data(__package__, "data/rdv_starter_preset.json")
        assert raw is not None, "metroid_dread/data/rdv_starter_preset.json is missing"
        _STARTER = json.loads(raw)
    return copy.deepcopy(_STARTER)


def _node(identifier: str) -> Dict[str, str]:
    region, area, node = identifier.split("/", 2)
    return {"region": region, "area": area, "node": node}


def _options(values: Dict[str, Any]) -> Dict[str, Any]:
    """Every option's value (int, bool or set), from YAML-style values; missing ones are the defaults."""
    result = {}
    for name, option in MetroidDreadOptions.type_hints.items():
        if option.__module__.startswith("worlds.metroid_dread") or name in ("exclude_locations", "death_link"):
            result[name] = option.from_any(values.get(name, option.default)).value
    return result


def to_rdvpreset(values: Dict[str, Any], name: str, description: str = "") -> Tuple[Dict[str, Any], List[str]]:
    """
    A Randovania preset document for these options (YAML-style values, as a player YAML holds them), and
    notes on what it can't carry over.
    """
    o = _options(values)
    notes: List[str] = []
    logic = load_logic()
    preset = starter_preset()
    preset.update({"name": name, "uuid": str(uuid.uuid4()), "base_preset_uuid": preset["uuid"],
                   "description": description or "Exported from the Metroid Dread Archipelago world."})
    c = preset["configuration"]

    c["trick_level"] = {"minimal_logic": False, "specific_levels": {
        trick: TRICK_LEVELS[o[option]] for trick, option in sorted(TRICK_OPTIONS.items()) if o[option]}}
    starts = {start["name"]: start for start in logic["start_locations"]}
    c["starting_location"] = [_node(starts[start]["node"]) for start in sorted(o["starting_locations"])]
    c["available_locations"] = {
        "randomization_mode": "major/minor split" if o["major_minor_split"] else "full",
        "excluded_indices": sorted(LOCATION_TABLE[location] - DREAD_LOCATION_BASE
                                   for location in o["exclude_locations"] if location in LOCATION_TABLE)}

    # Pickup Pool: each upgrade's state; a progressive item gets a copy per upgrade it replaces.
    states: Dict[str, Dict[str, Any]] = c["standard_pickup_configuration"]["pickups_state"]
    legacy = {"Pulse Radar": "shuffle_pulse_radar", "Phantom Cloak": "shuffle_phantom_cloak",
              "Screw Attack": "shuffle_screw_attack"}
    upgrade_state = {}
    for option, item in PICKUP_OPTIONS.items():
        state = o[option]
        if state == 0 and item in legacy and not o[legacy[item]]:
            state = 1                          # the old shuffle toggle, off: a starting item
        upgrade_state[item] = state
    for item in upgrade_state:
        states[item] = {}
    for option, (progressive, _) in PROGRESSIVE_OPTIONS.items():
        states[progressive] = {}
        if not o[option]:
            continue
        members = PROGRESSIVE_ITEMS[progressive]
        # Randovania's progressive items can't be Vanilla or Starting: those copies are shuffled.
        for state, word in ((2, "Vanilla"), (1, "Starting")):
            if any(upgrade_state[member] == state for member in members):
                notes.append(f"{progressive}: Randovania's progressive items can't be {word}; shuffled instead")
        shuffled = sum(upgrade_state[m] != 3 for m in members)
        states[progressive] = {"num_shuffled_pickups": shuffled} if shuffled else {}
        for member in members:
            upgrade_state[member] = None       # given as the progressive item
    for item, state in upgrade_state.items():
        if state is not None:
            states[item] = [{"num_shuffled_pickups": 1}, {"num_included_in_starting_pickups": 1},
                            {"include_copy_in_original_location": True}, {}][state]
    states["Missiles"] = {"num_included_in_starting_pickups": 1, "included_ammo": [o["starting_missiles"]]}
    states["Slide"] = {"num_included_in_starting_pickups": 1}
    for item, ammo in (("Flash Shift", "flash_shift_upgrades_included"), ("Power Bomb", "power_bomb_ammo")):
        states[item] = {**states[item], "included_ammo": [o[ammo]]}
    for item, starting, shuffled, most in (("Energy Tank", "starting_energy_tanks", "shuffled_energy_tanks", 16),
                                           ("Energy Part", "starting_energy_parts", "shuffled_energy_parts", 64)):
        if o[starting] > most:
            notes.append(f"Starting {item}s: Randovania allows at most {most}")
        states[item] = {key: count for key, count in (("num_shuffled_pickups", o[shuffled]),
                                                      ("num_included_in_starting_pickups", min(o[starting], most)))
                        if count}
    states["Speed Booster Upgrade"] = ({"num_shuffled_pickups": o["speed_booster_upgrade_count"]}
                                       if o["speed_booster_upgrade_count"] else {})
    c["standard_pickup_configuration"]["minimum_random_starting_pickups"] = o["minimum_random_starting_pickups"]
    c["standard_pickup_configuration"]["maximum_random_starting_pickups"] = o["maximum_random_starting_pickups"]
    ammo = c["ammo_pickup_configuration"]["pickups_state"]
    for item, amount, count in (("Missile Tank", "missile_tank_ammo", "missile_tank_count"),
                                ("Missile+ Tank", "missile_plus_tank_ammo", "missile_plus_tank_count"),
                                ("Power Bomb Tank", "power_bomb_tank_ammo", "power_bomb_tank_count"),
                                ("Flash Shift Upgrade", "flash_shift_upgrade_amount", "flash_shift_upgrade_count")):
        ammo[item] = {"ammo_count": [o[amount]], "pickup_count": o[count], "requires_main_item": True}
    ammo["Flash Shift Upgrade"]["requires_main_item"] = bool(o["flash_shift_upgrade_requires_main_item"])

    c["damage_strictness"] = DamageStrictness.multipliers[o["damage_strictness"]]
    c["pickup_model_style"] = MODEL_STYLES[o["pickup_model_style"]]
    c["pickup_model_data_source"] = DATA_SOURCES[o["pickup_model_data_source"]]
    c["dock_weakness_distributor"] = {"types_state": {"door": {
        "mode": DOOR_MODES[o["door_lock_mode"]],
        "can_change_from": sorted(o["doors_to_change"]), "can_change_to": sorted(o["change_doors_to"])}}}
    c["hints"]["enable_random_hints"] = bool(o["enable_random_hints"])

    # Transporters: the ends of the pairs not to randomize are excluded.
    transporters = logic["transporters"]
    c["teleporters"] = {
        "mode": TRANSPORTER_MODES[o["transporter_mode"]],
        "excluded_teleporters": [_node(t["node"]) for t in sorted(transporters, key=lambda t: t["node"])
                                 if min(t["name"], t["default"]) not in o["transporters_to_randomize"]],
        "excluded_targets": []}

    for key in ("energy_per_tank", "immediate_energy_parts", "hanubia_shortcut_no_grapple",
                "hanubia_easier_path_to_itorash", "x_starts_released", "allow_highly_dangerous_logic",
                "nerf_power_bombs", "skip_item_popups"):
        c[key] = o[key] if isinstance(c[key], int) and not isinstance(c[key], bool) else bool(o[key])
    c["raven_beak_damage_table_handling"] = "consistent_high" if o["alternate_raven_beak_damage"] else "consistent_low"
    c["artifacts"] = {"prefer_emmi": bool(o["prefer_emmi"]), "prefer_major_bosses": bool(o["prefer_major_bosses"]),
                      "required_artifacts": o["required_dna_count"]}
    for damage_type, (constant, per_second) in ENVIRONMENT_DAMAGE_OPTIONS.items():
        key = "constant_" + damage_type.split()[0].lower() + "_damage"
        c[key] = o[per_second] if o[constant] else None
    c["disabled_lights"] = {region.lower(): bool(o[option]) for option, region in LIGHTS_OPTIONS.items()}
    if o["death_link"]:
        notes.append("Death Link: Randovania has no such setting")
    return preset, notes


def from_rdvpreset(document: Dict[str, Any]) -> Tuple[str, str, Dict[str, Any], List[str]]:
    """(name, description, YAML-style option values, the file's settings these options can't express)."""
    if not isinstance(document, dict) or "configuration" not in document:
        raise ValueError("it has no Randovania settings.")
    if document.get("game") != "dread":
        raise ValueError(f"it's for {document.get('game')}.")
    notes: List[str] = []
    if document.get("schema_version") != RDV_SCHEMA_VERSION:
        notes.append(f"it was made by another Randovania version (schema {document.get('schema_version')}, "
                     f"this reads {RDV_SCHEMA_VERSION}'s); re-save it in Randovania 11.0.0 if settings look wrong")
    c = document["configuration"]
    logic = load_logic()
    values: Dict[str, Any] = {}

    def get(*path: str, default: Any = None) -> Any:
        value: Any = c
        for key in path:
            if not isinstance(value, dict) or key not in value:
                return default
            value = value[key]
        return value

    def choice(name: str, table: List[Any], value: Any) -> None:
        if value in table:
            values[name] = MetroidDreadOptions.type_hints[name].name_lookup[table.index(value)]

    levels = get("trick_level", "specific_levels", default={}) or {}
    for trick, option in TRICK_OPTIONS.items():
        if levels.get(trick, "disabled") in TRICK_LEVELS:
            values[option] = TRICK_LEVELS.index(levels.get(trick, "disabled"))
    starts = {tuple(_node(start["node"]).values()): start["name"] for start in logic["start_locations"]}
    values["starting_locations"] = sorted(
        starts[key] for node in get("starting_location", default=[])
        if (key := (node.get("region"), node.get("area"), node.get("node"))) in starts)
    values["major_minor_split"] = get("available_locations", "randomization_mode") == "major/minor split"
    by_index = {address - DREAD_LOCATION_BASE: location for location, address in LOCATION_TABLE.items()}
    values["exclude_locations"] = sorted(by_index[index] for index in get("available_locations", "excluded_indices",
                                                                          default=[]) if index in by_index)

    states = get("standard_pickup_configuration", "pickups_state", default={})

    def state_of(state: Dict[str, Any]) -> str:
        if state.get("num_included_in_starting_pickups"):
            return "starting"
        if state.get("include_copy_in_original_location"):
            return "vanilla"
        return "shuffled" if state.get("num_shuffled_pickups") else "excluded"

    for option, item in PICKUP_OPTIONS.items():
        values[option] = state_of(states.get(item, {}))
    for option, (progressive, _) in PROGRESSIVE_OPTIONS.items():
        state = states.get(progressive, {})
        starting, shuffled = state.get("num_included_in_starting_pickups", 0), state.get("num_shuffled_pickups", 0)
        values[option] = bool(starting or shuffled)
        if values[option]:   # its first copies are the first upgrades: starting ones, then shuffled ones
            for index, member in enumerate(PROGRESSIVE_ITEMS[progressive]):
                values[PICKUP_OPTIONS_BY_ITEM[member]] = ("starting" if index < starting else
                                                          "shuffled" if index < starting + shuffled else "excluded")
    for name, item, index in (("starting_missiles", "Missiles", 0), ("flash_shift_upgrades_included", "Flash Shift", 0),
                              ("power_bomb_ammo", "Power Bomb", 0)):
        ammo = states.get(item, {}).get("included_ammo")
        if ammo:
            values[name] = ammo[index]
    for item, starting, shuffled in (("Energy Tank", "starting_energy_tanks", "shuffled_energy_tanks"),
                                     ("Energy Part", "starting_energy_parts", "shuffled_energy_parts")):
        values[starting] = states.get(item, {}).get("num_included_in_starting_pickups", 0)
        values[shuffled] = states.get(item, {}).get("num_shuffled_pickups", 0)
    values["speed_booster_upgrade_count"] = states.get("Speed Booster Upgrade", {}).get("num_shuffled_pickups", 0)
    for name in ("minimum_random_starting_pickups", "maximum_random_starting_pickups"):
        values[name] = get("standard_pickup_configuration", name, default=0)
    ammo = get("ammo_pickup_configuration", "pickups_state", default={})
    for item, amount, count in (("Missile Tank", "missile_tank_ammo", "missile_tank_count"),
                                ("Missile+ Tank", "missile_plus_tank_ammo", "missile_plus_tank_count"),
                                ("Power Bomb Tank", "power_bomb_tank_ammo", "power_bomb_tank_count"),
                                ("Flash Shift Upgrade", "flash_shift_upgrade_amount", "flash_shift_upgrade_count")):
        if item in ammo:
            values[amount] = (ammo[item].get("ammo_count") or [0])[0]
            values[count] = ammo[item].get("pickup_count", 0)
    values["flash_shift_upgrade_requires_main_item"] = bool(
        ammo.get("Flash Shift Upgrade", {}).get("requires_main_item", True))

    strictness = {multiplier: value for value, multiplier in DamageStrictness.multipliers.items()}
    if get("damage_strictness") in strictness:
        values["damage_strictness"] = DamageStrictness.name_lookup[strictness[get("damage_strictness")]]
    choice("pickup_model_style", MODEL_STYLES, get("pickup_model_style"))
    choice("pickup_model_data_source", DATA_SOURCES, get("pickup_model_data_source"))
    door = get("dock_weakness_distributor", "types_state", "door", default={})
    choice("door_lock_mode", DOOR_MODES, door.get("mode"))
    values["doors_to_change"] = sorted(door.get("can_change_from", []))
    values["change_doors_to"] = sorted(door.get("can_change_to", []))
    values["enable_random_hints"] = bool(get("hints", "enable_random_hints", default=True))

    choice("transporter_mode", TRANSPORTER_MODES, get("teleporters", "mode"))
    excluded = {(node.get("region"), node.get("area"), node.get("node"))
                for node in get("teleporters", "excluded_teleporters", default=[])}
    values["transporters_to_randomize"] = sorted(
        {min(t["name"], t["default"]) for t in logic["transporters"]}
        - {min(t["name"], t["default"]) for t in logic["transporters"]
           if tuple(_node(t["node"]).values()) in excluded})

    for key in ("energy_per_tank", "immediate_energy_parts", "hanubia_shortcut_no_grapple",
                "hanubia_easier_path_to_itorash", "x_starts_released", "allow_highly_dangerous_logic",
                "nerf_power_bombs", "skip_item_popups"):
        if get(key) is not None:
            values[key] = get(key)
    values["alternate_raven_beak_damage"] = get("raven_beak_damage_table_handling") == "consistent_high"
    artifacts = get("artifacts", default={})
    values["prefer_emmi"] = bool(artifacts.get("prefer_emmi", True))
    values["prefer_major_bosses"] = bool(artifacts.get("prefer_major_bosses", True))
    values["required_dna_count"] = artifacts.get("required_artifacts", 0)
    for damage_type, (constant, per_second) in ENVIRONMENT_DAMAGE_OPTIONS.items():
        amount = get("constant_" + damage_type.split()[0].lower() + "_damage")
        values[constant] = amount is not None
        if amount is not None:
            values[per_second] = amount
    lights = get("disabled_lights", default={})
    for option, region in LIGHTS_OPTIONS.items():
        values[option] = bool(lights.get(region.lower(), False))

    # Values out of our options' ranges become the nearest allowed; settings that didn't fit are found below.
    for name, value in list(values.items()):
        option = MetroidDreadOptions.type_hints[name]
        if isinstance(value, int) and not isinstance(value, bool) and hasattr(option, "range_start"):
            values[name] = min(max(value, option.range_start), option.range_end)
    exported, _ = to_rdvpreset(values, document.get("name", ""))
    notes += [f"{_label(path)}" for path in _differences(c, exported["configuration"])]
    return document.get("name") or "Randovania preset", document.get("description", ""), values, notes


PICKUP_OPTIONS_BY_ITEM = {item: option for option, item in PICKUP_OPTIONS.items()}


def _differences(a: Any, b: Any, path: Tuple[str, ...] = ()) -> List[Tuple[str, ...]]:
    """The paths where two JSON values differ (lists compared without regard to order)."""
    if isinstance(a, dict) and isinstance(b, dict):
        found = []
        for key in sorted(set(a) | set(b)):
            found += _differences(a.get(key), b.get(key), path + (key,))
        return found
    if isinstance(a, list) and isinstance(b, list):
        same = sorted(json.dumps(x, sort_keys=True) for x in a) == sorted(json.dumps(x, sort_keys=True) for x in b)
        return [] if same else [path]
    if a != b and not (a is None and b in ({}, [])) and not (b is None and a in ({}, [])):
        return [path]
    return []


# Randovania's names for the parts of a preset, as its preset editor's pages call them.
_PAGES = {"standard_pickup_configuration": "Pickup Pool", "ammo_pickup_configuration": "Pickup Pool",
          "available_locations": "Location Pool", "teleporters": "Transporters", "trick_level": "Trick Level",
          "dock_weakness_distributor": "Door Locks", "artifacts": "Goal"}


def _label(path: Tuple[str, ...]) -> str:
    """A setting's path, readably: "Pickup Pool > Missile Tank > ammo count"."""
    parts = [_PAGES.get(path[0], path[0].replace("_", " ").capitalize())] + [
        part.replace("_", " ") for part in path[1:] if part not in ("pickups_state", "types_state")]
    return " > ".join(parts)
