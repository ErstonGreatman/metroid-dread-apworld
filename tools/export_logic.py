"""
Export Metroid Dread logic from Randovania's database into metroid_dread/data/logic.json.

This is a developer tool: the world itself only reads the JSON, so hosts and
players never need Randovania installed. Re-run it when Randovania updates its
Dread database.

Setup (a separate folder keeps Randovania's GUI dependencies out of .venv):
    pip install --no-deps --target <dir> randovania==11.0.0 bitstruct aiofiles frozendict python-slugify
    python tools/export_logic.py --randovania <dir>

What gets exported
  * Randovania's compiled world graph for its starter preset with every trick
    disabled. Nodes joined by trivial connections in both directions are merged
    into one region to keep Archipelago's region count down.
  * Every requirement as a list of alternatives (OR); each alternative is an
    AND of items/events ("has"), amounts ("min", e.g. missile ammo), damage to
    survive ("damage") and a Metroid DNA gate ("dna").
  * Conditions that an event must NOT have happened yet are ignored, so the
    route counts as always available. Archipelago logic can't express "not
    yet", and dropping these routes breaks the game: many are the only way to
    reach the event that later opens the alternative route (e.g. the Proto
    EMMI blob in Artaria). Randovania's own flood fill with every such event
    triggered as early as possible still reaches every pickup, so triggering
    them never locks anything away; warp-to-start covers any remaining case.
  * Pickups Randovania can't reach without tricks are flagged "trick_only";
    the world places them next to their room and only ever puts filler there.
"""
from __future__ import annotations

import argparse
import collections
import dataclasses
import json
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).parent.parent
OUT = ROOT / "metroid_dread" / "data" / "logic.json"

# Randovania item short name -> AP item name
ITEMS = {
    "Charge": "Charge Beam", "Wide": "Wide Beam", "Plasma": "Plasma Beam", "Wave": "Wave Beam",
    "Diffusion": "Diffusion Beam", "Grapple": "Grapple Beam", "MissileLauncher": "Missiles",
    "Supers": "Super Missile", "Ice": "Ice Missile", "Storm": "Storm Missile", "Cloak": "Phantom Cloak",
    "Flash": "Flash Shift", "Pulse": "Pulse Radar", "Varia": "Varia Suit", "Gravity": "Gravity Suit",
    "Morph": "Morph Ball", "Bomb": "Bomb", "Cross": "Cross Bomb", "MainPB": "Power Bomb",
    "Magnet": "Spider Magnet", "Speed": "Speed Booster", "Spin": "Spin Boost", "Space": "Space Jump",
    "Screw": "Screw Attack", "Slide": "Slide", "ETank": "Energy Tank", "EFragment": "Energy Part",
    "FlashUpgrade": "Flash Shift Upgrade",
}
# Randovania ammo resources -> derived quantities computed by the world
QUANTITIES = {"MissileAmmo": "@missile_ammo", "PBAmmo": "@power_bomb_ammo"}

ITEM = "ITEM"   # Randovania resource type name


def _load(randovania_dir: str):
    sys.path.insert(0, randovania_dir)
    import randovania
    from randovania.game.game_enum import RandovaniaGame
    from randovania.layout.base.trick_level_configuration import TrickLevelConfiguration
    from randovania.layout.filtered_database import game_description_for_layout
    from randovania.layout.versioned_preset import VersionedPreset
    from randovania.resolver import resolver

    game_enum = RandovaniaGame.METROID_DREAD
    preset_path = pathlib.Path(randovania.__file__).parent / "games" / "dread" / "presets" / "starter_preset.rdvpreset"
    config = VersionedPreset.from_file_sync(preset_path).get_preset().configuration
    config = dataclasses.replace(config, trick_level=TrickLevelConfiguration(False, {}, game_enum))
    game = game_description_for_layout(config).get_mutable()
    patches = game_enum.generator.base_patches_factory.create_base_patches(
        config, random.Random(0), game, False, 0, rng_required=False)
    start_state, logic = resolver.setup_resolver(game, config, patches)
    return randovania, game, start_state, logic.graph


def _resource_kind(resource) -> str:
    return getattr(resource.resource_type, "name", str(resource.resource_type))


def _event_name(resource) -> str:
    return f"Event: {resource.long_name}"


def _convert_alternative(alt, db_damage) -> dict | None:
    """One Randovania AND-list -> exported dict, or None if unusable in AP."""
    # Conditions that something must NOT have happened yet are ignored (see
    # the module docstring): the route stays available in logic.
    mapping = alt._resource_mapping()

    has: set[str] = set()
    minimum: dict[str, int] = {}
    damage: dict[str, int] = {}
    dna = False
    amounts = {e.first for e in alt._other_resources}

    def add_resource(resource, amount: int) -> bool:
        nonlocal dna
        kind = _resource_kind(resource)
        if kind == ITEM:
            short = resource.short_name
            if resource.long_name.startswith("Metroid DNA"):
                dna = True
            elif short in QUANTITIES:
                key = QUANTITIES[short]
                minimum[key] = max(minimum.get(key, 0), amount)
            elif short in ITEMS:
                if amount <= 1:
                    has.add(ITEMS[short])
                else:
                    minimum[ITEMS[short]] = max(minimum.get(ITEMS[short], 0), amount)
            else:
                return False                          # item not in the AP pool
        else:                                         # events and node resources
            has.add(_event_name(resource))
        return True

    for index in alt._set_bitmask.get_set_bits():
        if index not in amounts and not add_resource(mapping[index], 1):
            return None
    for entry in alt._other_resources:
        if not add_resource(mapping[entry.first], entry.second):
            return None
    for entry in alt._damage_resources:
        name = mapping[entry.first].long_name
        damage[name] = damage.get(name, 0) + entry.second

    out: dict = {}
    if has:
        out["has"] = sorted(has)
    if minimum:
        out["min"] = dict(sorted(minimum.items()))
    if damage:
        out["damage"] = dict(sorted(damage.items()))
    if dna:
        out["dna"] = True
    return out


def _convert_requirement(req, db_damage) -> list[dict] | None:
    """Randovania requirement set -> list of alternatives. [] = impossible, None = trivial."""
    if req.is_trivial():
        return None
    alternatives = []
    for alt in req.alternatives:
        converted = _convert_alternative(alt, db_damage)
        if converted is None:
            continue
        if not converted:
            return None                               # one alternative is free: whole thing trivial
        if converted not in alternatives:
            alternatives.append(converted)
    return alternatives


def _all_items_reachable(graph, start_state, game):
    """(pickup indices, node indices, final resources) reachable with every item and no tricks."""
    rdb = graph.resource_database
    res = start_state.resources.duplicate()
    gains = [(rdb.get_item(short), 1) for short in ITEMS] + [
        (rdb.get_item("MissileAmmo"), 999), (rdb.get_item("PBAmmo"), 99), (rdb.get_item("ETank"), 20)]
    gains += [(item, 1) for item in game.resource_database.item if item.long_name.startswith("Metroid DNA")]
    res.add_resource_gain(gains)
    pickups: set[int] = set()
    all_reached: set[int] = set()
    for allow_dangerous in (False, True):
        reached, collected, changed = {start_state.node.node_index}, set(), True
        while changed:
            changed = False
            for idx in list(reached):
                node = graph.nodes[idx]
                if (idx not in collected and not node.has_all_resources(res)
                        and node.requirement_to_collect.satisfied(res, 99999)):
                    collected.add(idx)
                    gain = [(r, q) for r, q in node.resource_gain_on_collect(res)
                            if allow_dangerous or r not in graph.dangerous_resources]
                    if gain:
                        res.add_resource_gain(gain)
                        changed = True
            for idx in list(reached):
                for conn in graph.nodes[idx].connections:
                    if conn.target not in reached and conn.requirement.satisfied(res, 99999):
                        reached.add(conn.target)
                        changed = True
        pickups |= {graph.nodes[i].pickup_index.index for i in reached
                    if graph.nodes[i].pickup_index is not None}
        all_reached |= reached
    return pickups, all_reached, res


def export(randovania_dir: str) -> dict:
    randovania, game, start_state, graph = _load(randovania_dir)
    rdb = graph.resource_database
    nodes = graph.nodes

    # ── merge nodes connected trivially in both directions ────────────────────
    parent = list(range(len(nodes)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    trivial = {(n.node_index, c.target) for n in nodes for c in n.connections if c.requirement.is_trivial()}
    for a, b in trivial:
        if (b, a) in trivial and not nodes[a].require_collected_to_leave and not nodes[b].require_collected_to_leave:
            parent[find(a)] = find(b)

    roots = sorted({find(n.node_index) for n in nodes})
    region_id = {root: i for i, root in enumerate(roots)}
    members = collections.defaultdict(list)
    for n in nodes:
        members[region_id[find(n.node_index)]].append(n)

    regions = []
    for rid in range(len(roots)):
        first = members[rid][0]
        regions.append({
            "id": rid,
            "name": f"{first.region.name} - {first.area.name} - {first.name}"
                    + (f" (+{len(members[rid]) - 1})" if len(members[rid]) > 1 else ""),
            "events": [],
            "pickups": [],
        })

    # ── node collection: events, node resources, pickups ──────────────────────
    # Events that can't be collected without tricks are left out: Archipelago
    # requires every location to be reachable, and logic can't use them anyway.
    reachable_pickups, reachable_nodes, all_items = _all_items_reachable(graph, start_state, game)
    for n in nodes:
        rid = region_id[find(n.node_index)]
        collect_rule = _convert_requirement(n.requirement_to_collect, None)
        collectable = (n.node_index in reachable_nodes and collect_rule != []
                       and n.requirement_to_collect.satisfied(all_items, 99999))
        for resource, _ in (n.resource_gain(rdb) if collectable else ()):
            regions[rid]["events"].append({
                "location": f"{n.full_name(separator=' - ')} [{resource.long_name}]",
                "item": _event_name(resource),
                "rule": collect_rule,
            })
        if n.pickup_index is not None:
            regions[rid]["pickups"].append({"index": n.pickup_index.index, "rule": collect_rule})

    # ── connections ───────────────────────────────────────────────────────────
    edges: dict[tuple[int, int], list | None] = {}
    for n in nodes:
        src = region_id[find(n.node_index)]
        leave = None
        if n.require_collected_to_leave:
            leave = sorted(_event_name(r) for r, _ in n.resource_gain(rdb))
        for c in n.connections:
            dst = region_id[find(c.target)]
            if src == dst:
                continue
            rule = _convert_requirement(c.requirement, None)
            if rule == []:
                continue                                  # impossible without tricks
            if leave:
                rule = [dict(alt, has=sorted(set(alt.get("has", [])) | set(leave))) for alt in (rule or [{}])]
            key = (src, dst)
            if key in edges:
                old = edges[key]
                if old is None or rule is None:
                    edges[key] = None                     # already trivial
                else:
                    edges[key] = old + [alt for alt in rule if alt not in old]
            else:
                edges[key] = rule

    # ── pickups that need tricks even with every item ─────────────────────────
    incoming = collections.defaultdict(list)
    for m in nodes:
        for c in m.connections:
            incoming[c.target].append(m.node_index)
    trick_only = []
    for n in nodes:
        if n.pickup_index is not None and n.pickup_index.index not in reachable_pickups:
            # Walk backwards to the nearest node reachable without tricks, and
            # attach the pickup there (for display and filler placement).
            queue, seen = collections.deque([n.node_index]), {n.node_index}
            while queue and queue[0] not in reachable_nodes:
                for prev in incoming[queue.popleft()]:
                    if prev not in seen:
                        seen.add(prev)
                        queue.append(prev)
            assert queue, f"no reachable node leads to {n.full_name()}"
            trick_only.append({"index": n.pickup_index.index, "region": region_id[find(queue[0])]})

    victory = [e["location"] for r in regions for e in r["events"] if e["item"] == "Event: Ship"]
    assert victory, "victory event not found"

    damage = {
        dmg.long_name: {r.inventory_item.long_name: r.damage_multiplier for r in reds if r.inventory_item}
        for dmg, reds in game.resource_database.damage_reductions.items()
    }

    # Navigation Stations, where ADAM's dialogue is replaced with hints.
    hint_nodes = []
    for n in nodes:
        db_node = n.database_node
        if db_node is not None and "hint_id" in getattr(db_node, "extra", {}):
            actor = {"scenario": n.region.extra["scenario_id"], "actor": db_node.extra["actor_name"]}
            if "actor_sublayer" in db_node.extra:
                actor["sublayer"] = db_node.extra["actor_sublayer"]
            hint_nodes.append({"hint_id": db_node.extra["hint_id"], "accesspoint_actor": actor,
                               "name": n.full_name(separator=" - ")})
    hint_nodes.sort(key=lambda h: h["hint_id"])

    debug_node_regions = {n.full_name(): region_id[find(n.node_index)] for n in nodes}

    return {
        "_debug_node_regions": debug_node_regions,
        "source": {
            "randovania": getattr(randovania, "VERSION", None) or _version(),
            "preset": "starter_preset, all tricks disabled",
        },
        "start_region": region_id[find(start_state.node.node_index)],
        "victory_item": "Event: Ship",
        "damage_reductions": damage,
        "regions": regions,
        "edges": [[a, b, rule] for (a, b), rule in sorted(edges.items())],
        "trick_only_pickups": sorted(trick_only, key=lambda t: t["index"]),
        "hint_nodes": hint_nodes,
    }


def _version() -> str:
    from importlib.metadata import version
    return version("randovania")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--randovania", required=True, metavar="DIR",
                        help="Folder Randovania was installed into (pip --target)")
    parser.add_argument("--debug-map", metavar="FILE",
                        help="Also write a Randovania node -> region id map (for tools/validate_logic.py)")
    args = parser.parse_args()

    data = export(args.randovania)
    debug_map = data.pop("_debug_node_regions")
    if args.debug_map:
        pathlib.Path(args.debug_map).write_text(json.dumps(debug_map, indent=1), encoding="utf-8")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")

    events = sum(len(r["events"]) for r in data["regions"])
    print(f"Randovania {data['source']['randovania']}")
    print(f"regions: {len(data['regions'])}  edges: {len(data['edges'])}  events: {events}  "
          f"trick-only pickups: {len(data['trick_only_pickups'])}")
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KiB)")


if __name__ == "__main__":
    main()
