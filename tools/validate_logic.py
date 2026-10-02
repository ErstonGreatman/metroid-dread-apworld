"""
Check the world's logic (metroid_dread/data/logic.json) against Randovania.

For random item sets, compute which pickups each side considers reachable and
report disagreements:
  too loose  AP says reachable, Randovania says not. Unsafe: can produce
             unbeatable seeds. The script exits with status 1 if any exist.
  stricter   AP says unreachable, Randovania says reachable. Safe, just less
             variety in item placement.

Each run checks several trick configurations: no tricks, every trick at its
highest level, and random mixes. Pickups the world moves because the chosen
tricks can't reach them are left out: by design they're reachable in AP logic
so they can hold filler (see tools/export_logic.py).

Setup: install Randovania as described in tools/export_logic.py, then
    python tools/validate_logic.py --randovania <dir> [--samples 400]
"""
from __future__ import annotations

import argparse
import collections
import random
import sys
from argparse import Namespace
from typing import Any

from _common import ROOT, resolve_ap_path, use_archipelago
from export_logic import HIGH_DANGER, ITEMS, _load

BASIC = {"Missiles": 1, "Slide": 1}
# Events Randovania gives at the start for each Other-page option (its Dread bootstrap).
OTHER_EVENTS = {
    "hanubia_shortcut_no_grapple": ["s080_shipyard:default:grapplepulloff1x2_000", "s080_shipyard:default:grapplepulloff1x2"],
    "hanubia_easier_path_to_itorash": ["s080_shipyard:default:grapplepulloff1x2_001"],
    "x_starts_released": ["ElunReleaseX"],
}
RANDOM_LOCKS = {"random door locks": True}
STARTER_OTHER = {"hanubia_shortcut_no_grapple": True, "hanubia_easier_path_to_itorash": True,
                 "x_starts_released": False, "nerf_power_bombs": True}


class RandovaniaSide:
    """Flood fill over Randovania's world graph, using its own requirement checks."""

    def __init__(self, randovania_dir: str, logical_missile_tanks: int, damage_strictness: float,
                 itorash: bool = True, door_locks: dict[str, str] | None = None,
                 transporters: dict[str, str] | None = None, start: dict | None = None) -> None:
        # Randovania applies the damage strictness, the Itorash doors, other door locks, the transporters and
        # the start while building its graph.
        _, game, self.start_state, self.graph = _load(randovania_dir, damage_strictness,
                                                      {"hanubia_easier_path_to_itorash": itorash}, door_locks,
                                                      transporters, start)
        self.rdb = self.graph.resource_database
        self.tricks = {trick.short_name: trick for trick in game.resource_database.trick}
        self.high_danger = next(r for r in game.resource_database.misc if r.short_name == HIGH_DANGER)
        self.misc = {r.short_name: r for r in game.resource_database.misc}
        self.events = {r.short_name: r for r in game.resource_database.event}
        self.ap_to_rdv = {ap: short for short, ap in ITEMS.items()}
        self.logical_missile_tanks = logical_missile_tanks

    def reachable(self, items: collections.Counter, starting_missiles: int, energy_per_tank: int,
                  tricks: dict[str, int], high_danger: bool, other: dict[str, bool]) -> set[int]:
        graph, rdb = self.graph, self.rdb
        res = self.start_state.resources.duplicate()
        gains = [(rdb.get_item(self.ap_to_rdv[name]), count)
                 for name, count in items.items() if name in self.ap_to_rdv]
        # Trick levels as resources: exactly how Randovania checks a trick requirement.
        gains += [(self.tricks[short], level) for short, level in tricks.items() if level]
        if high_danger:                          # "Allow highly dangerous logic"
            gains.append((self.high_danger, 1))
        # The Other page, as Randovania's bootstrap applies it: a misc resource, and events at the start.
        if other["nerf_power_bombs"]:
            gains.append((self.misc["NerfPowerBombs"], 1))
        starting_events = (OTHER_EVENTS["hanubia_shortcut_no_grapple"] * other["hanubia_shortcut_no_grapple"]
                           + OTHER_EVENTS["hanubia_easier_path_to_itorash"] * other["hanubia_easier_path_to_itorash"]
                           + OTHER_EVENTS["x_starts_released"] * other["x_starts_released"])
        gains += [(self.events[name], 1) for name in starting_events]
        # The same quantities the AP world uses (see metroid_dread/Logic.py).
        missiles = ((starting_missiles if items["Missiles"] else 0)
                    + 2 * min(items["Missile Tank"], self.logical_missile_tanks)
                    + 10 * items["Missile+ Tank"])
        gains.append((rdb.get_item("MissileAmmo"), missiles))
        gains.append((rdb.get_item("PBAmmo"), (2 if items["Power Bomb"] else 0) + items["Power Bomb Tank"]))
        # Randovania's Flash Shift comes with 2 Flash Shift Upgrades (its "included ammo").
        gains.append((rdb.get_item("FlashUpgrade"), 2 if items["Flash Shift"] else 0))
        res.add_resource_gain(gains)
        health = (energy_per_tank - 1 + energy_per_tank * items["Energy Tank"]
                  + energy_per_tank * items["Energy Part"] // 4)

        # Events that close routes: explore once without triggering them, once
        # with; a pickup reached in either phase is obtainable.
        pickups: set[int] = set()
        for allow_dangerous in (False, True):
            reached, collected, changed = {self.start_state.node.node_index}, set(), True
            while changed:
                changed = False
                for idx in list(reached):
                    node = graph.nodes[idx]
                    if (idx not in collected and not node.has_all_resources(res)
                            and node.requirement_to_collect.satisfied(res, health)):
                        collected.add(idx)
                        gain = [(r, q) for r, q in node.resource_gain_on_collect(res)
                                if allow_dangerous or r not in graph.dangerous_resources]
                        if gain:
                            res.add_resource_gain(gain)
                            changed = True
                for idx in list(reached):
                    for conn in graph.nodes[idx].connections:
                        if conn.target not in reached and conn.requirement.satisfied(res, health):
                            reached.add(conn.target)
                            changed = True
            pickups |= {graph.nodes[i].pickup_index.index for i in reached
                        if graph.nodes[i].pickup_index is not None}
        return pickups


class ArchipelagoSide:
    """The world's regions and rules, evaluated with a CollectionState."""

    def __init__(self, overrides: dict[str, Any]) -> None:
        from BaseClasses import CollectionState, ItemClassification, LocationProgressType, MultiWorld
        from worlds import AutoWorld
        from worlds.metroid_dread.Items import LOGICAL_MISSILE_TANKS
        from worlds.metroid_dread.Locations import DREAD_LOCATION_BASE, LOCATION_TABLE

        self.CollectionState = CollectionState
        self.progression = ItemClassification.progression_skip_balancing
        self.logical_missile_tanks = LOGICAL_MISSILE_TANKS
        self.base = DREAD_LOCATION_BASE

        mw = MultiWorld(1)
        mw.game = {1: "Metroid Dread"}
        mw.player_name = {1: "Validate"}
        mw.set_seed(0)
        world_cls = AutoWorld.AutoWorldRegister.world_types["Metroid Dread"]
        args = Namespace()
        for name, option in world_cls.options_dataclass.type_hints.items():
            setattr(args, name, {1: option.from_any(overrides.get(name, option.default))})
        mw.set_options(args)
        mw.state = CollectionState(mw)
        for step in ("generate_early", "create_regions", "create_items", "set_rules"):
            AutoWorld.call_all(mw, step)
        self.multiworld = mw
        self.world = mw.worlds[1]
        self.locations = [mw.get_location(name, 1) for name in LOCATION_TABLE]
        # Pickups the chosen tricks can't reach, moved next to their room as filler-only.
        self.moved = {loc.address - self.base for loc in self.locations
                      if loc.progress_type == LocationProgressType.EXCLUDED}

    def reachable(self, items: collections.Counter) -> set[int]:
        state = self.CollectionState(self.multiworld)
        state.prog_items[1].clear()              # exactly the sampled items, no precollected
        for name, count in items.items():
            for i in range(count):
                item = self.world.create_item(name)
                # The world makes only the first LOGICAL_MISSILE_TANKS Missile Tanks progression; the
                # rest are filler, which logic never counts (as on the Randovania side).
                if name == "Missile Tank" and i < self.logical_missile_tanks:
                    item.classification = self.progression
                state.collect(item, prevent_sweep=True)
        state.sweep_for_advancements()           # pickups are empty, so this collects events only
        return {loc.address - self.base for loc in self.locations if loc.can_reach(state)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--randovania", required=True, metavar="DIR",
                        help="Folder Randovania was installed into (pip --target)")
    parser.add_argument("--archipelago", default=None, metavar="PATH",
                        help="Path to an Archipelago installation (overrides AP_PATH env var)")
    parser.add_argument("--samples", type=int, default=400, help="Random item sets per trick configuration")
    parser.add_argument("--trick-sets", type=int, default=8, help="Random trick configurations")
    parser.add_argument("--details", action="store_true", help="Print the tricks and items behind each too-loose result")
    parser.add_argument("--seed", type=int, default=1234)
    args = parser.parse_args()

    ap_path = resolve_ap_path(args.archipelago)
    use_archipelago(ap_path)
    sys.path.insert(0, str(ROOT / "tools"))

    from worlds.metroid_dread.Items import ITEM_TABLE, LOGICAL_MISSILE_TANKS
    from worlds.metroid_dread.Locations import DREAD_LOCATION_BASE, LOCATION_TABLE
    from worlds.metroid_dread.Logic import load_logic
    from worlds.metroid_dread.TrickOptions import TRICK_OPTIONS

    from worlds.metroid_dread.Options import DamageStrictness
    transporter_defaults = {t["name"]: t["default"] for t in load_logic()["transporters"]}
    # One graph per strictness, Itorash option, door locks, transporters and start, built when first needed.
    rdv_graphs: dict[tuple, RandovaniaSide] = {}
    by_index = {ap_id - DREAD_LOCATION_BASE: name for name, ap_id in LOCATION_TABLE.items()}
    majors = [n for n, d in ITEM_TABLE.items()
              if d.max_capacity == 1 and not n.startswith("Metroid DNA") and n != "Flash Shift Upgrade"]
    trick_levels = {t["name"]: t["levels"] for t in load_logic()["tricks"]}
    full = collections.Counter({m: 1 for m in majors})
    full.update({"Energy Tank": 8, "Energy Part": 16, "Missile Tank": 60, "Missile+ Tank": 11, "Power Bomb Tank": 13})

    # Configurations: tricks (Randovania short name -> level), Damage Strictness option value, and
    # whether highly dangerous logic is allowed. Fixed ones, then random mixes.
    rng = random.Random(args.seed)
    every_trick = {t: max(ls) for t, ls in trick_levels.items()}
    medium, strict, lenient = (DamageStrictness.option_medium, DamageStrictness.option_strict,
                               DamageStrictness.option_lenient)
    flipped = {option: not value for option, value in STARTER_OTHER.items()}
    # The last value: Door Locks options, or RANDOM_LOCKS (every door side a random lock of its own).
    from worlds.metroid_dread.Options import DOOR_LOCKS_TO
    by_type = {"door_lock_mode": "by_type"}
    by_type_all = {"door_lock_mode": "by_type", "change_doors_to": DOOR_LOCKS_TO}
    transporters = {"transporter_mode": "two_way_between_regions"}
    one_way = {"transporter_mode": "one_way_with_cycles"}
    other_start = {"starting_locations": ["Artaria - Save Station South", "Cataris - Navigation Station Southeast",
                                          "Dairon - Save Station East", "Burenia - Navigation Station North"]}
    configs = [("no tricks", {}, medium, False, STARTER_OTHER, {}),
               ("no tricks, strict", {}, strict, False, STARTER_OTHER, {}),
               ("no tricks, lenient", {}, lenient, False, STARTER_OTHER, {}),
               ("no tricks, highly dangerous", {}, medium, True, STARTER_OTHER, {}),
               ("no tricks, Other options flipped", {}, medium, False, flipped, {}),
               ("every trick at its highest", every_trick, medium, False, STARTER_OTHER, {}),
               ("every trick, Other options flipped", every_trick, medium, False, flipped, {}),
               ("every trick, highly dangerous, strict", every_trick, strict, True, STARTER_OTHER, {}),
               ("no tricks, doors by type", {}, medium, False, STARTER_OTHER, by_type),
               ("no tricks, doors by type to any lock", {}, medium, False, flipped, by_type_all),
               ("every trick, doors by type to any lock", every_trick, medium, False, STARTER_OTHER, by_type_all),
               ("no tricks, random door locks", {}, medium, False, STARTER_OTHER, RANDOM_LOCKS),
               ("every trick, random door locks", every_trick, medium, False, flipped, RANDOM_LOCKS),
               ("no tricks, transporters", {}, medium, False, STARTER_OTHER, transporters),
               ("every trick, one-way transporters", every_trick, medium, False, STARTER_OTHER, one_way),
               ("no tricks, other start", {}, medium, False, STARTER_OTHER, other_start),
               ("no tricks, doors by type, transporters, other start", {}, medium, False, STARTER_OTHER,
                {**by_type, **transporters, **other_start})]
    for i in range(args.trick_sets):
        enabled = rng.uniform(0.2, 0.9)
        configs.append((f"random #{i + 1}", {t: rng.choice(ls) for t, ls in trick_levels.items()
                                              if rng.random() < enabled},
                        rng.choice((strict, medium, lenient)), rng.random() < 0.5,
                        {option: rng.random() < 0.5 for option in STARTER_OTHER},
                        rng.choice(({}, by_type, by_type_all, transporters, {**one_way, **by_type}))))

    too_loose: collections.Counter = collections.Counter()
    # With highly dangerous logic, Randovania can trigger events early that close routes the AP logic
    # (which can't express "not yet") still counts on: a known, documented risk of that option.
    dangerous_loose: collections.Counter = collections.Counter()
    stricter: collections.Counter = collections.Counter()
    dangerous_stricter: collections.Counter = collections.Counter()   # routes the export drops as unsafe
    for label, tricks, strictness, high_danger, other, doors in configs:
        ap = ArchipelagoSide({**{TRICK_OPTIONS[t]: level for t, level in tricks.items()}, **other,
                              "damage_strictness": strictness, "allow_highly_dangerous_logic": high_danger,
                              **(doors if doors is not RANDOM_LOCKS else {})})
        options = ap.world.options
        if doors is RANDOM_LOCKS:
            locks = sorted({w["name"] for w in load_logic()["door_weaknesses"]})
            ap.world.doors.lock({name: rng.choice(locks) for name in ap.world.doors.sides})
        # The same door locks on both sides: the world's, applied to Randovania's graph.
        door_locks = ap.world.doors.changed()
        transporters = {name: destination for name, destination in ap.world.transporter_connections.items()
                        if destination != transporter_defaults[name]}
        start = ap.world.starting_location
        key = (strictness, other["hanubia_easier_path_to_itorash"], tuple(sorted(door_locks.items())),
               tuple(sorted(transporters.items())), start["name"])
        if key not in rdv_graphs:
            rdv_graphs[key] = RandovaniaSide(args.randovania, LOGICAL_MISSILE_TANKS,
                                             DamageStrictness.multipliers[strictness], key[1], door_locks,
                                             transporters, start)
        rdv = rdv_graphs[key]

        def rdv_reachable(items: collections.Counter) -> set[int]:
            return rdv.reachable(items, options.starting_missiles.value, options.energy_per_tank.value, tricks,
                                 high_danger, other)

        print(f"{label}: {len(tricks)} tricks, {options.damage_strictness.current_key} damage, "
              f"highly dangerous {'on' if high_danger else 'off'}, Other "
              f"{''.join('1' if other[o] else '0' for o in STARTER_OTHER)}, {len(door_locks)} door sides changed, "
              f"{len(transporters)} transporters changed, start {start['name']}"
              f" | start items AP {len(ap.reachable(collections.Counter(BASIC)))}, "
              f"Randovania {len(rdv_reachable(collections.Counter(BASIC)))} | all items AP {len(ap.reachable(full))}, "
              f"Randovania {len(rdv_reachable(full))} | {len(ap.moved)} pickups moved as filler-only", flush=True)
        for _ in range(args.samples):
            p = rng.uniform(0.1, 0.95)
            items = collections.Counter(BASIC)
            for m in majors:
                if rng.random() < p:
                    items[m] = 1
            items.update({
                "Energy Tank": rng.randint(0, 8), "Energy Part": rng.randint(0, 16),
                "Missile Tank": rng.randint(0, 30), "Missile+ Tank": rng.randint(0, 11),
                "Power Bomb Tank": rng.randint(0, 13),
            })
            a, r = ap.reachable(items), rdv_reachable(items)
            loose = a - r - ap.moved
            (dangerous_loose if high_danger else too_loose).update(loose)
            if loose and args.details:
                print(f"  TOO LOOSE with {label}: {[by_index[i] for i in sorted(loose)]}\n"
                      f"    tricks {dict(sorted(tricks.items()))}\n    items {dict(sorted(items.items()))}")
            (dangerous_stricter if high_danger else stricter).update(r - a)

    print(f"\n{len(configs)} configurations x {args.samples} random item sets")
    print(f"too loose (unsafe): {len(too_loose)} locations")
    for idx, n in too_loose.most_common():
        print(f"  {n:4d}x  {by_index[idx]}")
    print(f"too loose with highly dangerous logic (accepted, see that option): {len(dangerous_loose)} locations")
    for idx, n in dangerous_loose.most_common(10):
        print(f"  {n:4d}x  {by_index[idx]}")
    print(f"stricter (safe):    {len(stricter)} locations")
    for idx, n in stricter.most_common(20):
        print(f"  {n:4d}x  {by_index[idx]}")
    print(f"stricter with highly dangerous logic (its unsafe routes are left out): {len(dangerous_stricter)} locations")
    sys.exit(1 if too_loose else 0)


if __name__ == "__main__":
    main()
