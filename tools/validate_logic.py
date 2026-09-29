"""
Check the world's logic (metroid_dread/data/logic.json) against Randovania.

For random item sets, compute which pickups each side considers reachable and
report disagreements:
  too loose  AP says reachable, Randovania says not. Unsafe: can produce
             unbeatable seeds. The script exits with status 1 if any exist.
  stricter   AP says unreachable, Randovania says reachable. Safe, just less
             variety in item placement.

Trick-only pickups are left out: by design they're reachable in AP logic so
they can hold filler (see tools/export_logic.py).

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
        _, _, self.start_state, self.graph = _load(randovania_dir)
        self.rdb = self.graph.resource_database
        self.ap_to_rdv = {ap: short for short, ap in ITEMS.items()}
        self.logical_missile_tanks = logical_missile_tanks

    def reachable(self, items: collections.Counter, starting_missiles: int, energy_per_tank: int) -> set[int]:
        graph, rdb = self.graph, self.rdb
        res = self.start_state.resources.duplicate()
        gains = [(rdb.get_item(self.ap_to_rdv[name]), count)
                 for name, count in items.items() if name in self.ap_to_rdv]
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

    def __init__(self) -> None:
        from BaseClasses import CollectionState, ItemClassification, MultiWorld
        from worlds import AutoWorld
        from worlds.metroid_dread.Locations import DREAD_LOCATION_BASE, LOCATION_TABLE

        self.CollectionState = CollectionState
        self.progression = ItemClassification.progression_skip_balancing
        self.base = DREAD_LOCATION_BASE

        mw = MultiWorld(1)
        mw.game = {1: "Metroid Dread"}
        mw.player_name = {1: "Validate"}
        mw.set_seed(0)
        world_cls = AutoWorld.AutoWorldRegister.world_types["Metroid Dread"]
        args = Namespace()
        for name, option in world_cls.options_dataclass.type_hints.items():
            setattr(args, name, {1: option.from_any(option.default)})
        mw.set_options(args)
        mw.state = CollectionState(mw)
        for step in ("generate_early", "create_regions", "create_items", "set_rules"):
            AutoWorld.call_all(mw, step)
        self.multiworld = mw
        self.world = mw.worlds[1]
        self.locations = [mw.get_location(name, 1) for name in LOCATION_TABLE]

    def reachable(self, items: collections.Counter) -> set[int]:
        state = self.CollectionState(self.multiworld)
        state.prog_items[1].clear()              # exactly the sampled items, no precollected
        for name, count in items.items():
            for _ in range(count):
                item = self.world.create_item(name)
                if name == "Missile Tank":       # the world makes some of these progression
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
    parser.add_argument("--samples", type=int, default=400)
    parser.add_argument("--seed", type=int, default=1234)
    args = parser.parse_args()

    ap_path = resolve_ap_path(args.archipelago)
    use_archipelago(ap_path)
    sys.path.insert(0, str(ROOT / "tools"))

    ap = ArchipelagoSide()
    from worlds.metroid_dread.Items import ITEM_TABLE, LOGICAL_MISSILE_TANKS
    from worlds.metroid_dread.Locations import LOCATION_TABLE
    from worlds.metroid_dread.Logic import load_logic

    options = ap.world.options
    rdv = RandovaniaSide(args.randovania, LOGICAL_MISSILE_TANKS)
    trick_only = {t["index"] for t in load_logic()["trick_only_pickups"]}
    by_index = {ap_id - ap.base: name for name, ap_id in LOCATION_TABLE.items()}
    majors = [n for n, d in ITEM_TABLE.items()
              if d.max_capacity == 1 and not n.startswith("Metroid DNA") and n != "Flash Shift Upgrade"]

    def rdv_reachable(items: collections.Counter) -> set[int]:
        return rdv.reachable(items, options.starting_missiles.value, options.energy_per_tank.value)

    full = collections.Counter({m: 1 for m in majors})
    full.update({"Energy Tank": 8, "Energy Part": 16, "Missile Tank": 60, "Missile+ Tank": 11, "Power Bomb Tank": 13})
    print(f"start items: AP {len(ap.reachable(collections.Counter(BASIC)))}, "
          f"Randovania {len(rdv_reachable(collections.Counter(BASIC)))} pickups")
    print(f"all items:   AP {len(ap.reachable(full))}, Randovania {len(rdv_reachable(full))} pickups "
          f"({len(trick_only)} trick-only pickups are AP-only by design)")

    rng = random.Random(args.seed)
    too_loose: collections.Counter = collections.Counter()
    stricter: collections.Counter = collections.Counter()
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
        too_loose.update(a - r - trick_only)
        stricter.update(r - a)

    print(f"\n{args.samples} random item sets")
    print(f"too loose (unsafe): {len(too_loose)} locations")
    for idx, n in too_loose.most_common():
        print(f"  {n:4d}x  {by_index[idx]}")
    print(f"stricter (safe):    {len(stricter)} locations")
    for idx, n in stricter.most_common(20):
        print(f"  {n:4d}x  {by_index[idx]}")
    sys.exit(1 if too_loose else 0)


if __name__ == "__main__":
    main()
