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

from _common import ROOT, resolve_ap_path, use_archipelago
from export_logic import ITEMS, _load

BASIC = {"Missiles": 1, "Slide": 1}


class RandovaniaSide:
    """Flood fill over Randovania's world graph, using its own requirement checks."""

    def __init__(self, randovania_dir: str, logical_missile_tanks: int) -> None:
        _, game, self.start_state, self.graph = _load(randovania_dir)
        self.rdb = self.graph.resource_database
        self.tricks = {trick.short_name: trick for trick in game.resource_database.trick}
        self.ap_to_rdv = {ap: short for short, ap in ITEMS.items()}
        self.logical_missile_tanks = logical_missile_tanks

    def reachable(self, items: collections.Counter, starting_missiles: int, energy_per_tank: int,
                  tricks: dict[str, int]) -> set[int]:
        graph, rdb = self.graph, self.rdb
        res = self.start_state.resources.duplicate()
        gains = [(rdb.get_item(self.ap_to_rdv[name]), count)
                 for name, count in items.items() if name in self.ap_to_rdv]
        # Trick levels as resources: exactly how Randovania checks a trick requirement.
        gains += [(self.tricks[short], level) for short, level in tricks.items() if level]
        # The same quantities the AP world uses (see metroid_dread/Logic.py).
        missiles = ((starting_missiles if items["Missiles"] else 0)
                    + 2 * min(items["Missile Tank"], self.logical_missile_tanks)
                    + 10 * items["Missile+ Tank"])
        gains.append((rdb.get_item("MissileAmmo"), missiles))
        gains.append((rdb.get_item("PBAmmo"), (2 if items["Power Bomb"] else 0) + items["Power Bomb Tank"]))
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

    def __init__(self, overrides: dict[str, int]) -> None:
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

    rdv = RandovaniaSide(args.randovania, LOGICAL_MISSILE_TANKS)
    by_index = {ap_id - DREAD_LOCATION_BASE: name for name, ap_id in LOCATION_TABLE.items()}
    majors = [n for n, d in ITEM_TABLE.items()
              if d.max_capacity == 1 and not n.startswith("Metroid DNA") and n != "Flash Shift Upgrade"]
    trick_levels = {t["name"]: t["levels"] for t in load_logic()["tricks"]}
    full = collections.Counter({m: 1 for m in majors})
    full.update({"Energy Tank": 8, "Energy Part": 16, "Missile Tank": 60, "Missile+ Tank": 11, "Power Bomb Tank": 13})

    # Trick configurations (Randovania short name -> level): none, all at their highest, random mixes.
    rng = random.Random(args.seed)
    configs = [("no tricks", {}), ("every trick at its highest", {t: max(ls) for t, ls in trick_levels.items()})]
    for i in range(args.trick_sets):
        enabled = rng.uniform(0.2, 0.9)
        configs.append((f"random tricks #{i + 1}", {t: rng.choice(ls) for t, ls in trick_levels.items()
                                                     if rng.random() < enabled}))

    too_loose: collections.Counter = collections.Counter()
    stricter: collections.Counter = collections.Counter()
    for label, tricks in configs:
        ap = ArchipelagoSide({TRICK_OPTIONS[t]: level for t, level in tricks.items()})
        options = ap.world.options

        def rdv_reachable(items: collections.Counter) -> set[int]:
            return rdv.reachable(items, options.starting_missiles.value, options.energy_per_tank.value, tricks)

        print(f"{label}: {len(tricks)} tricks on | start items AP {len(ap.reachable(collections.Counter(BASIC)))}, "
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
            too_loose.update(loose)
            if loose and args.details:
                print(f"  TOO LOOSE with {label}: {[by_index[i] for i in sorted(loose)]}\n"
                      f"    tricks {dict(sorted(tricks.items()))}\n    items {dict(sorted(items.items()))}")
            stricter.update(r - a)

    print(f"\n{len(configs)} trick configurations x {args.samples} random item sets")
    print(f"too loose (unsafe): {len(too_loose)} locations")
    for idx, n in too_loose.most_common():
        print(f"  {n:4d}x  {by_index[idx]}")
    print(f"stricter (safe):    {len(stricter)} locations")
    for idx, n in stricter.most_common(20):
        print(f"  {n:4d}x  {by_index[idx]}")
    sys.exit(1 if too_loose else 0)


if __name__ == "__main__":
    main()
