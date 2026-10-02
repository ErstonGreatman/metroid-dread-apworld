"""
Minimal generation test for Metroid Dread apworld.

Bypasses AP's ModuleUpdate version-check gate, then exercises the full
generation pipeline directly to verify logic integrity.

Usage:
    python tools/test_generate.py
    python tools/test_generate.py 12345
    python tools/test_generate.py --archipelago /path/to/Archipelago
"""
import argparse
import random
import sys
import types

from _common import install_world, resolve_ap_path

# ── Stub out AP modules that require a full install ───────────────────────────
# Must happen before any AP imports so the stubs are already in sys.modules.
_mu = types.ModuleType("ModuleUpdate")
_mu.update = lambda *a, **kw: None
_mu.install = lambda *a, **kw: None
sys.modules["ModuleUpdate"] = _mu

for _mod in ["kvui", "kivy", "kivy.app", "kivy.uix.widget",
             "kivymd", "kivymd.app", "Pymem"]:
    sys.modules[_mod] = types.ModuleType(_mod)


# ── Generation test ───────────────────────────────────────────────────────────

def run_generation_test(seed: int = 12345, options_override: dict | None = None) -> None:
    # AP imports happen here, after sys.path has been set up by main()
    from argparse import Namespace
    from BaseClasses import MultiWorld, CollectionState
    from Fill import distribute_items_restrictive
    from worlds import AutoWorld
    import worlds.metroid_dread as metroid_dread

    print(f"\n{'='*60}")
    print(f"  Metroid Dread generation test  (seed={seed})")
    print(f"{'='*60}")

    mw = MultiWorld(1)
    mw.game = {1: "Metroid Dread"}
    mw.player_name = {1: "Tester"}
    mw.set_seed(seed)

    world_cls = AutoWorld.AutoWorldRegister.world_types["Metroid Dread"]

    args = Namespace()
    ovr = options_override or {}
    for name, option_type in world_cls.options_dataclass.type_hints.items():
        value = ovr.get(name, option_type.default)
        setattr(args, name, {1: option_type.from_any(value)})
    mw.set_options(args)
    mw.state = CollectionState(mw)

    world = mw.worlds[1]
    assert isinstance(world, metroid_dread.MetroidDreadWorld)

    steps = [
        ("generate_early",  lambda: AutoWorld.call_all(mw, "generate_early")),
        ("create_regions",  lambda: AutoWorld.call_all(mw, "create_regions")),
        ("create_items",    lambda: AutoWorld.call_all(mw, "create_items")),
        ("set_rules",       lambda: AutoWorld.call_all(mw, "set_rules")),
        ("generate_basic",  lambda: AutoWorld.call_all(mw, "generate_basic")),
        ("pre_fill",        lambda: AutoWorld.call_all(mw, "pre_fill")),
        ("fill",            lambda: distribute_items_restrictive(mw)),
        ("post_fill",       lambda: AutoWorld.call_all(mw, "post_fill")),
    ]
    for label, fn in steps:
        print(f"[{label}] ...", end=" ", flush=True)
        fn()
        print("OK")

    unfilled = [l.name for r in mw.regions for l in r.locations if l.item is None]
    if unfilled:
        raise AssertionError(f"Unfilled locations: {unfilled}")

    final_state = mw.get_all_state(use_cache=False)
    if not world.multiworld.completion_condition[1](final_state):
        raise AssertionError("Completion condition NOT reachable from final state!")
    # Archipelago's full-accessibility check requires every location (events included).
    unreachable = [loc.name for loc in mw.get_locations() if not loc.can_reach(final_state)]
    if unreachable:
        raise AssertionError(f"{len(unreachable)} locations unreachable with all items: {unreachable[:5]}")

    # ...and with the items where they were placed, collected in order (Archipelago's own check).
    if not mw.fulfills_accessibility():
        raise AssertionError("Not every location is reachable with the items as placed")

    loc_count = sum(len(r.locations) for r in mw.regions)
    print(f"\nAll {loc_count} locations filled.")
    print("Completion condition reachable.")

    print("\nSample placements:")
    highlights = {"Morph Ball", "Varia Suit", "Gravity Suit", "Power Bomb", "Space Jump", "Speed Booster"}
    for r in mw.regions:
        for loc in r.locations:
            if loc.item and loc.item.name in highlights:
                print(f"  {loc.name:<72} -> {loc.item.name}")


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the Metroid Dread generation pipeline as a smoke test."
    )
    parser.add_argument(
        "seed", nargs="?", type=int, default=None,
        help="RNG seed (default: random)",
    )
    parser.add_argument(
        "--archipelago", default=None, metavar="PATH",
        help="Path to an Archipelago installation (overrides AP_PATH env var)",
    )
    args = parser.parse_args()

    ap = resolve_ap_path(args.archipelago)
    sys.path.insert(0, str(ap))
    print(f"Archipelago: {ap}")

    install_world(ap)

    seed = args.seed if args.seed is not None else random.randint(0, 2**32)

    try:
        run_generation_test(seed)
        print("\nALL TESTS PASSED")
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
