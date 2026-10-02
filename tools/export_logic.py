"""
Export Metroid Dread logic from Randovania's database into metroid_dread/data/logic.json.

This is a developer tool: the world itself only reads the JSON, so hosts and
players never need Randovania installed. Re-run it when Randovania updates its
Dread database.

Setup (a separate folder keeps Randovania's GUI dependencies out of .venv):
    pip install --no-deps --target <dir> randovania==11.0.0 bitstruct aiofiles frozendict python-slugify
    python tools/export_logic.py --randovania <dir>

What gets exported
  * Randovania's compiled world graph for its starter preset, with trick
    requirements kept ("trick X at level N", listed under "tricks") rather than
    resolved for one trick setting, so each player's own trick levels apply.
    Nodes joined by trivial connections in both directions are merged into one
    region to keep Archipelago's region count down.
  * The tricks the logic uses, with Randovania's descriptions and the levels
    each uses; metroid_dread/TrickOptions.py (one option per trick) is generated from
    them.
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
  * Damage amounts as in the database (Randovania's Strict damage strictness):
    the world multiplies them by each player's Damage Strictness.
  * Highly dangerous routes (Randovania's "HighDanger" setting) are kept,
    flagged "high_danger", for the world to keep or drop per player; routes
    only open while it is off are flagged "no_high_danger".
  * Which pickups are at major locations ("major_pickups"), for the world's
    Major/Minor Split.
  * Pickups Randovania can't reach without tricks are flagged "trick_only",
    with the nearest room reachable without tricks: when the player's tricks
    don't reach them, the world moves them there and only ever puts filler
    there.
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

ITEM, TRICK, MISC = "ITEM", "TRICK", "MISC"   # Randovania resource type names
HIGH_DANGER = "HighDanger"      # the misc resource "Allow highly dangerous logic" enables
# Other misc resources an option sets (Randovania's Other page): short name -> option name.
SETTING_MISC = {"NerfPowerBombs": "nerf_power_bombs"}
# Events whose "not yet" conditions depend on an option (it gives the event at the start): routes needing
# the event not to have happened are kept, flagged to close when the option is on.
SETTING_EVENTS = {"ElunReleaseX": "x_starts_released"}
# The events the starter preset gives at the start (Hanubia's grapple blocks removed), for the reachability check.
EVENTS_AT_START = {"s080_shipyard:default:grapplepulloff1x2_000", "s080_shipyard:default:grapplepulloff1x2",
                   "s080_shipyard:default:grapplepulloff1x2_001"}
MAX_TRICK_LEVEL = 5             # Randovania's Ludicrous


def _load(randovania_dir: str, damage_strictness: float = 1.0):
    sys.path.insert(0, randovania_dir)
    import randovania
    from randovania.game.game_enum import RandovaniaGame
    from randovania.layout.base.damage_strictness import LayoutDamageStrictness
    from randovania.layout.base.trick_level_configuration import TrickLevelConfiguration
    from randovania.layout.filtered_database import game_description_for_layout
    from randovania.layout.versioned_preset import VersionedPreset
    from randovania.resolver import resolver

    game_enum = RandovaniaGame.METROID_DREAD
    preset_path = pathlib.Path(randovania.__file__).parent / "games" / "dread" / "presets" / "starter_preset.rdvpreset"
    config = VersionedPreset.from_file_sync(preset_path).get_preset().configuration
    # Strict (1.0) = the database's own damage amounts, which the export uses: the world applies each
    # player's strictness. (validate_logic.py builds the graph at the other strictnesses too.)
    config = dataclasses.replace(config, trick_level=TrickLevelConfiguration(False, {}, game_enum),
                                 damage_strictness=LayoutDamageStrictness(damage_strictness))
    game = game_description_for_layout(config).get_mutable()
    patches = game_enum.generator.base_patches_factory.create_base_patches(
        config, random.Random(0), game, False, 0, rng_required=False)
    # Randovania normally fixes each trick at its configured level, and the graph
    # builder then folds every trick requirement into "always" or "never". Leaving
    # the tricks unset keeps them as requirements ("trick X at level N"), so the
    # world can apply each player's own trick levels.
    game_enum.generator.bootstrap.trick_resources_for_configuration = lambda *args, **kwargs: []
    # Likewise HighDanger and the Other page's settings: left unset, their routes stay as requirements the
    # world can allow per player. The events Randovania gives at the start for some of them (Hanubia's grapple
    # blocks removed, X released) aren't given either: the world counts them as collected when the option is on.
    bootstrap = game_enum.generator.bootstrap
    misc_resources = bootstrap.misc_resources_for_configuration
    bootstrap.misc_resources_for_configuration = lambda *args, **kwargs: [
        (resource, amount) for resource, amount in misc_resources(*args, **kwargs)
        if resource.short_name != HIGH_DANGER and resource.short_name not in SETTING_MISC]
    bootstrap.event_resources_for_configuration = lambda *args, **kwargs: []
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
    tricks: dict[str, int] = {}
    dna = high_danger = False
    settings: dict[str, bool] = {}   # options a route depends on: option name -> whether it must be on
    amounts = {e.first for e in alt._other_resources}

    def add_resource(resource, amount: int) -> bool:
        nonlocal dna, high_danger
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
        elif kind == TRICK:                           # needs the trick at this level or higher
            tricks[resource.short_name] = max(tricks.get(resource.short_name, 0), amount)
        elif kind == MISC and resource.short_name == HIGH_DANGER:
            high_danger = True
        elif kind == MISC and resource.short_name in SETTING_MISC:
            settings[SETTING_MISC[resource.short_name]] = True
        else:                                         # events and node resources
            has.add(_event_name(resource))
        return True

    for index in alt._set_bitmask.get_set_bits():
        if index not in amounts and not add_resource(mapping[index], 1):
            return None
    for entry in alt._other_resources:
        if not add_resource(mapping[entry.first], entry.second):
            return None
    # The only "must not" condition kept: routes Randovania closes when highly dangerous logic is on.
    # Routes for while an item is still missing are dropped: Archipelago's logic assumes collecting an
    # item never closes a route. (Only 4 routes, all highly dangerous: "without Storm Missile" etc.)
    negated = [mapping[index] for index in alt._negate_bitmask.get_set_bits()]
    settings.update({SETTING_MISC[r.short_name]: False for r in negated
                     if _resource_kind(r) == MISC and r.short_name in SETTING_MISC})
    settings.update({SETTING_EVENTS[r.short_name]: False for r in negated
                     if _resource_kind(r) == "EVENT" and r.short_name in SETTING_EVENTS})
    if any(_resource_kind(resource) == ITEM for resource in negated):
        return None
    # "Not yet" events are ignored (see the module docstring), but that was only checked without highly
    # dangerous logic: its routes that need an event not to have happened yet are dropped instead.
    if any(_resource_kind(r) == "EVENT" for r in negated) and any(
            _resource_kind(mapping[i]) == MISC and mapping[i].short_name == HIGH_DANGER
            for i in alt._set_bitmask.get_set_bits()):
        return None
    no_high_danger = any(_resource_kind(r) == MISC and r.short_name == HIGH_DANGER for r in negated)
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
    if tricks:
        out["tricks"] = dict(sorted(tricks.items()))
    if high_danger:
        out["high_danger"] = True
    if no_high_danger:
        out["no_high_danger"] = True
    if settings:
        out["settings"] = dict(sorted(settings.items()))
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


def _all_items_reachable(graph, start_state, game, trick_level: int = 0):
    """(pickup indices, node indices, final resources) reachable with every item and every trick at trick_level."""
    rdb = graph.resource_database
    res = start_state.resources.duplicate()
    gains = [(rdb.get_item(short), 1) for short in ITEMS] + [
        (rdb.get_item("MissileAmmo"), 999), (rdb.get_item("PBAmmo"), 99), (rdb.get_item("ETank"), 20)]
    gains += [(item, 1) for item in game.resource_database.item if item.long_name.startswith("Metroid DNA")]
    gains += [(r, 1) for r in game.resource_database.misc if r.short_name in SETTING_MISC]
    gains += [(r, 1) for r in game.resource_database.event if r.short_name in EVENTS_AT_START]
    if trick_level:
        gains += [(trick, trick_level) for trick in game.resource_database.trick]
        gains += [(r, 1)
                  for r in game.resource_database.misc if r.short_name == HIGH_DANGER]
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

    # Transporters (elevators and shuttles, Randovania's Transporters page) are wired per seed by the world,
    # so their connections are kept out of the merge and the edges, and listed on their own.
    from randovania.game_description.db.dock_node import DockNode
    teleporter_types = game.dock_type_database.all_teleporter_dock_types
    node_by_db = {n.database_node: n for n in nodes if n.database_node is not None}

    def is_dock(n, kinds) -> bool:
        db = n.database_node
        return isinstance(db, DockNode) and kinds(db.dock_type)

    transporter_nodes = [n for n in nodes if is_dock(n, lambda t: t in teleporter_types)]
    teleportal_nodes = [n for n in nodes if is_dock(n, lambda t: t.extra.get("is_teleportal", False))]
    default_target = {n.node_index: node_by_db[game.region_list.node_by_identifier(n.database_node.default_connection)]
                      for n in transporter_nodes + teleportal_nodes}
    transporter_connections = {(n.node_index, default_target[n.node_index].node_index) for n in transporter_nodes}

    trivial = {(n.node_index, c.target) for n in nodes for c in n.connections if c.requirement.is_trivial()
               and (n.node_index, c.target) not in transporter_connections}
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
    # Events that can't be collected even with every trick are left out. The
    # world drops the ones the player's trick levels can't reach, since
    # Archipelago requires every location to be reachable.
    reachable_pickups, reachable_nodes, _ = _all_items_reachable(graph, start_state, game)
    max_pickups, max_nodes, max_items = _all_items_reachable(graph, start_state, game, MAX_TRICK_LEVEL)
    for n in nodes:
        rid = region_id[find(n.node_index)]
        collect_rule = _convert_requirement(n.requirement_to_collect, None)
        collectable = (n.node_index in max_nodes and collect_rule != []
                       and n.requirement_to_collect.satisfied(max_items, 99999))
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
            if (n.node_index, c.target) in transporter_connections:
                continue                                  # wired per seed: "transporters" below
            dst = region_id[find(c.target)]
            if src == dst:
                continue
            rule = _convert_requirement(c.requirement, None)
            if rule == []:
                continue                                  # impossible even with every trick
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
    # The world keeps them in their own region when the player's trick levels
    # reach them, and otherwise moves them here, filler-only.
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
            trick_only.append({"index": n.pickup_index.index, "region": region_id[find(queue[0])],
                               "reachable_with_tricks": n.pickup_index.index in max_pickups})

    # Boss pickups are event+pickup nodes wrapping the pickup node.
    major_pickups = sorted(n.pickup_index.index for n in nodes if n.pickup_index is not None
                           and getattr(n.database_node, "pickup_node", n.database_node)
                           .location_category.name == "MAJOR")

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

    # Transporters: each one's region (where you leave from, and arrive at when sent to it), the requirement
    # to use it, its original destination, and what the patcher needs (Randovania's patch data: the
    # transporter's actor, the start-point actor you arrive at, the destination's room name).
    def area_name(n) -> str:
        return f"{n.region.name} - {n.area.name}"

    def connection_rule(n):
        conn = next(c for c in n.connections if c.target == default_target[n.node_index].node_index)
        return _convert_requirement(conn.requirement, None)

    transporters = [{
        "name": area_name(n),
        "region": region_id[find(n.node_index)],
        "rule": connection_rule(n),
        "default": area_name(default_target[n.node_index]),
        "scenario": n.region.extra["scenario_id"],
        "actor": n.database_node.extra["actor_name"],
        "start_actor": n.database_node.extra["start_point_actor_name"],
        "room_name": n.database_node.extra.get("transporter_name", area_name(n)),
    } for n in transporter_nodes]
    # Teleportals stay where they lead; the patcher still lists them when transporters are shuffled.
    teleportals = [{
        "teleporter": {"scenario": n.region.extra["scenario_id"], "actor": n.database_node.extra["actor_name"]},
        "destination": {"scenario": default_target[n.node_index].region.extra["scenario_id"],
                        "actor": default_target[n.node_index].database_node.extra["start_point_actor_name"]},
        "connection_name": default_target[n.node_index].database_node.extra.get(
            "transporter_name", area_name(default_target[n.node_index])),
    } for n in teleportal_nodes]

    # Where the game can start (Randovania's Starting Area page): every node it allows, with the
    # start-point actor its patcher uses ("Artaria - Intro Room" is the original start).
    start_locations = []
    for n in nodes:
        db_node = n.database_node
        if db_node is not None and getattr(db_node, "valid_starting_location", False):
            start_locations.append({
                "name": f"{n.region.name} - {n.area.name}",
                "node": n.name,          # "Save Station" for the Starting Area page's Save Station quick fill
                "region": region_id[find(n.node_index)],
                "scenario": n.region.extra["scenario_id"],
                "actor": db_node.extra["start_point_actor_name"],
            })

    # Tricks and the levels the exported logic actually uses for each.
    used: dict[str, set[int]] = collections.defaultdict(set)
    rules = [e["rule"] for r in regions for e in r["events"]] + [p["rule"] for r in regions for p in r["pickups"]]
    rules += list(edges.values())
    for rule in rules:
        for alt in rule or ():
            for name, level in alt.get("tricks", {}).items():
                used[name].add(level)
    tricks = [{"name": t.short_name, "long_name": t.long_name, "description": t.description,
               "levels": sorted(used[t.short_name])}
              for t in game.resource_database.trick if used[t.short_name]]

    debug_node_regions = {n.full_name(): region_id[find(n.node_index)] for n in nodes}

    return {
        "_debug_node_regions": debug_node_regions,
        "source": {
            "randovania": getattr(randovania, "VERSION", None) or _version(),
            "preset": "starter_preset, with trick, HighDanger and Other-page requirements kept, Strict damage",
        },
        "tricks": tricks,
        "start_region": region_id[find(start_state.node.node_index)],
        "start_locations": start_locations,
        "transporters": transporters,
        "teleportals": teleportals,
        "victory_item": "Event: Ship",
        "damage_reductions": damage,
        "regions": regions,
        "edges": [[a, b, rule] for (a, b), rule in sorted(edges.items())],
        "trick_only_pickups": sorted(trick_only, key=lambda t: t["index"]),
        "major_pickups": major_pickups,
        "hint_nodes": hint_nodes,
    }


LEVEL_NAMES = ["disabled", "beginner", "intermediate", "advanced", "expert", "ludicrous"]   # 0..5
# The name must end in "options": Archipelago only unpickles option classes from such modules
# (Utils.RestrictedUnpickler), and the website pickles every player's options.
TRICKS_OUT = ROOT / "metroid_dread" / "TrickOptions.py"


def _option_name(long_name: str) -> str:
    """'Heat/Cold Runs' -> 'trick_heat_cold_runs'."""
    words = "".join(ch.lower() if ch.isalnum() else " " for ch in long_name).split()
    return "trick_" + "_".join(words)


def write_tricks_module(tricks: list[dict], randovania_version: str) -> None:
    """Generate metroid_dread/TrickOptions.py: one Choice option per trick, with the levels it uses."""
    lines = [
        '"""',
        "Trick options, one per Randovania trick, each offering Disabled and the levels",
        "the logic uses for it.",
        "",
        f"GENERATED by tools/export_logic.py from Randovania {randovania_version}'s Metroid Dread",
        "database. Don't edit by hand: re-run the export.",
        '"""',
        "from dataclasses import dataclass",
        "from typing import Dict",
        "",
        "from Options import Choice",
        "",
    ]
    for trick in tricks:
        description = " ".join(trick["description"].split()).replace("\\", "\\\\").replace('"""', "'''")
        lines += ["", f"class Trick{trick['name']}(Choice):", f'    """{description}"""',
                  f"    display_name = {trick['long_name']!r}"]
        lines += [f"    option_{LEVEL_NAMES[level]} = {level}" for level in [0] + trick["levels"]]
        lines += ["    default = 0", ""]
    lines += ["", "@dataclass", "class TrickOptions:"]
    lines += [f"    {_option_name(t['long_name'])}: Trick{t['name']}" for t in tricks]
    lines += ["", "", "# Randovania trick short name -> option name", "TRICK_OPTIONS: Dict[str, str] = {"]
    lines += [f"    {t['name']!r}: {_option_name(t['long_name'])!r}," for t in tricks]
    lines += ["}", ""]
    TRICKS_OUT.write_text("\n".join(lines), encoding="utf-8")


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
    write_tricks_module(data["tricks"], data["source"]["randovania"])

    events = sum(len(r["events"]) for r in data["regions"])
    print(f"Randovania {data['source']['randovania']}")
    print(f"regions: {len(data['regions'])}  edges: {len(data['edges'])}  events: {events}  "
          f"trick-only pickups: {len(data['trick_only_pickups'])}")
    trick_reachable = sum(t["reachable_with_tricks"] for t in data["trick_only_pickups"])
    print(f"tricks: {len(data['tricks'])}  (trick-only pickups reachable with every trick: {trick_reachable})")
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KiB) and {TRICKS_OUT.name}")


if __name__ == "__main__":
    main()
