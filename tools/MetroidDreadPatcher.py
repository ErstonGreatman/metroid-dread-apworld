"""
Apply a Metroid Dread Archipelago patch (.apdr) to a game romfs dump,
producing a Ryujinx-compatible mod folder.

Requirements:
  pip install open-dread-rando==2.20.1

Usage:
  python tools/MetroidDreadPatcher.py <patch.apdr> --romfs <path/to/romfs> [--mods-dir <mods_dir>]

The romfs path should be the extracted game romfs folder (contains folders such as
packs/, system/ and gui/). In Ryujinx: right-click the game > Extract Data > RomFS.

<mods_dir> is the emulator's mod folder for Metroid Dread (title 010093801237C000).
Ryujinx's is the default (see default_mods_dir(); portable installs keep it in
<ryujinx>/portable/mods/contents/010093801237c000). Eden: %APPDATA%/eden/load/010093801237C000.
open-dread-rando writes the mod into <mods_dir>/DreadRandovania/ (romfs/ and exefs/),
including the exlaunch network mod the client talks to. Each patch replaces the
previous one, so only one Dread seed is installed at a time.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
from typing import Any, Callable, Optional

from _common import read_patch_file

# ---------------------------------------------------------------------------
# Starting-item mapping: AP item name → {game_item_id: quantity}
# Mirrors ITEM_PROGRESSION in MetroidDreadClient.py but structured as a dict
# for patching (not delivery).
# ---------------------------------------------------------------------------
_STARTING_ITEM_IDS: dict[str, dict[str, int]] = {
    "Charge Beam":         {"ITEM_WEAPON_CHARGE_BEAM": 1},
    "Wide Beam":           {"ITEM_WEAPON_WIDE_BEAM": 1},
    "Plasma Beam":         {"ITEM_WEAPON_PLASMA_BEAM": 1},
    "Wave Beam":           {"ITEM_WEAPON_WAVE_BEAM": 1},
    "Diffusion Beam":      {"ITEM_WEAPON_DIFFUSION_BEAM": 1},
    "Grapple Beam":        {"ITEM_WEAPON_GRAPPLE_BEAM": 1},
    "Missiles":            {"ITEM_WEAPON_MISSILE_MAX": 10},
    "Super Missile":       {"ITEM_WEAPON_SUPER_MISSILE": 1},
    "Ice Missile":         {"ITEM_WEAPON_ICE_MISSILE": 1},
    "Storm Missile":       {"ITEM_MULTILOCKON": 1},
    "Phantom Cloak":       {"ITEM_OPTIC_CAMOUFLAGE": 1},
    "Flash Shift":         {"ITEM_GHOST_AURA": 1},
    "Pulse Radar":         {"ITEM_SONAR": 1},
    "Varia Suit":          {"ITEM_VARIA_SUIT": 1},
    "Gravity Suit":        {"ITEM_GRAVITY_SUIT": 1},
    "Morph Ball":          {"ITEM_MORPH_BALL": 1},
    "Bomb":                {"ITEM_WEAPON_BOMB": 1},
    "Cross Bomb":          {"ITEM_WEAPON_LINE_BOMB": 1},
    "Power Bomb":          {"ITEM_WEAPON_POWER_BOMB": 1, "ITEM_WEAPON_POWER_BOMB_MAX": 2},
    "Spider Magnet":       {"ITEM_MAGNET_GLOVE": 1},
    "Speed Booster":       {"ITEM_SPEED_BOOSTER": 1},
    "Spin Boost":          {"ITEM_DOUBLE_JUMP": 1},
    "Space Jump":          {"ITEM_SPACE_JUMP": 1},
    "Screw Attack":        {"ITEM_SCREW_ATTACK": 1},
    "Slide":               {"ITEM_FLOOR_SLIDE": 1},
    "Energy Tank":         {"ITEM_ENERGY_TANKS": 1},
    "Energy Part":         {"ITEM_LIFE_SHARDS": 1},
    "Missile Tank":        {"ITEM_WEAPON_MISSILE_MAX": 2},
    "Missile+ Tank":       {"ITEM_WEAPON_MISSILE_MAX": 10},
    "Power Bomb Tank":     {"ITEM_WEAPON_POWER_BOMB_MAX": 1},
}

# ---------------------------------------------------------------------------

if getattr(sys, "frozen", False):
    # The standalone app ships the world folder inside the bundle.
    _WORLD_DIR = pathlib.Path(sys._MEIPASS) / "worlds" / "metroid_dread"
else:
    _WORLD_DIR = pathlib.Path(__file__).parent.parent / "metroid_dread"
_PICKUP_DATA_PATH = _WORLD_DIR / "pickup_data.json"
MOD_NAME          = "DreadRandovania"   # folder open-dread-rando creates inside the mods dir
DREAD_TITLE_ID    = "010093801237c000"


def default_mods_dir() -> pathlib.Path:
    """Ryujinx's mods folder for Metroid Dread in a standard (non-portable) install, for this OS."""
    if sys.platform == "win32":
        base = pathlib.Path(os.environ.get("APPDATA", pathlib.Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = pathlib.Path.home() / "Library" / "Application Support"
    else:
        base = pathlib.Path(os.environ.get("XDG_CONFIG_HOME", pathlib.Path.home() / ".config"))
    return base / "Ryujinx" / "mods" / "contents" / DREAD_TITLE_ID


def check_romfs(path: pathlib.Path) -> Optional[str]:
    """None if path looks like an extracted Metroid Dread RomFS, else what is wrong with it."""
    if not path.is_dir():
        return f"The game files folder does not exist: {path}"
    if (path / "packs").is_dir() and (path / "system").is_dir():
        return None
    if (path / "romfs" / "packs").is_dir():
        return f"Choose the romfs folder inside it: {path / 'romfs'}"
    return (f"{path} does not look like Metroid Dread's extracted RomFS (it should contain "
            "packs and system folders). In Ryujinx: right-click the game > Extract Data > RomFS.")


def _load_pickup_data() -> dict[int, dict]:
    raw = json.loads(_PICKUP_DATA_PATH.read_text(encoding="utf-8"))
    return {int(k): v for k, v in raw.items()}


# Each progressive item gives these, in order. Must match metroid_dread/Items.py's PROGRESSIVE_ITEMS
# (the patcher also runs without the world installed).
_PROGRESSIVE_ITEMS: dict[str, list[str]] = {
    "Progressive Beam":        ["Wide Beam", "Plasma Beam", "Wave Beam"],
    "Progressive Charge Beam": ["Charge Beam", "Diffusion Beam"],
    "Progressive Missile":     ["Super Missile", "Ice Missile"],
    "Progressive Suit":        ["Varia Suit", "Gravity Suit"],
    "Progressive Bomb":        ["Bomb", "Cross Bomb"],
    "Progressive Spin":        ["Spin Boost", "Space Jump"],
}


def _build_starting_items(patch: dict) -> dict[str, int]:
    slot_data = patch["slot_data"]
    starting: dict[str, int] = {}

    # The Missiles item always gives the configured starting count
    starting["ITEM_WEAPON_MISSILE_MAX"] = slot_data["starting_missiles"]

    # Precollected items (starting upgrades); progressive copies give their items in order.
    names = list(patch.get("precollected_item_names", []))
    for progressive, members in _PROGRESSIVE_ITEMS.items():
        count = names.count(progressive)
        names = [name for name in names if name != progressive] + members[:count]
    amounts = {
        "Power Bomb": {"ITEM_WEAPON_POWER_BOMB": 1, "ITEM_WEAPON_POWER_BOMB_MAX": slot_data.get("power_bomb_ammo", 2)},
        "Flash Shift": {"ITEM_GHOST_AURA": 1,
                        "ITEM_UPGRADE_FLASH_SHIFT_CHAIN": slot_data.get("flash_shift_upgrades_included", 2)},
        "Missile Tank": {"ITEM_WEAPON_MISSILE_MAX": slot_data.get("missile_tank_ammo", 2)},
        "Missile+ Tank": {"ITEM_WEAPON_MISSILE_MAX": slot_data.get("missile_plus_tank_ammo", 10)},
        "Power Bomb Tank": {"ITEM_WEAPON_POWER_BOMB_MAX": slot_data.get("power_bomb_tank_ammo", 1)},
        "Flash Shift Upgrade": {"ITEM_UPGRADE_FLASH_SHIFT_CHAIN": slot_data.get("flash_shift_upgrade_amount", 1),
                                **({} if slot_data.get("flash_shift_upgrade_requires_main_item", True)
                                   else {"ITEM_GHOST_AURA": 1})},
        "Speed Booster Upgrade": {"ITEM_UPGRADE_SPEED_BOOST_CHARGE": 1},
    }
    for item_name in names:
        if item_name == "Missiles":
            continue  # already handled above
        ids = amounts.get(item_name) or _STARTING_ITEM_IDS.get(item_name, {})
        for item_id, qty in ids.items():
            # (an upgrade such as Flash Shift is had once, however many items give it)
            starting[item_id] = 1 if item_id == "ITEM_GHOST_AURA" else starting.get(item_id, 0) + qty

    return starting


def _constant_damage(slot_data: dict) -> dict[str, Optional[int]]:
    """open-dread-rando's constant_environment_damage from the Energy options."""
    return {kind: (int(slot_data.get(f"{kind}_damage_per_second", 20))
                   if slot_data.get(f"constant_{kind}_damage", True) else None)
            for kind in ("heat", "cold", "lava")}


def _acquired_text(item: str, energy_per_tank: float, immediate_parts: bool, slot_data: dict) -> str:
    """Dread's own pickup message for our items (as Randovania writes it), with the seed's amounts."""
    get = slot_data.get
    expansions = {
        "Missile Tank":    f"Missile Tank acquired.\nMissile capacity increased by {get('missile_tank_ammo', 2)}.",
        "Missile+ Tank":   f"Missile+ Tank acquired.\nMissile capacity increased by {get('missile_plus_tank_ammo', 10)}.",
        "Power Bomb Tank": (f"Power Bomb Tank acquired.\nPower Bomb capacity increased by "
                            f"{get('power_bomb_tank_ammo', 1)}."),
        "Nothing":         "Nothing acquired.",
        "Energy Tank":     f"Energy Tank acquired.\nEnergy capacity increased by {energy_per_tank:g}.",
        # With immediate Energy Parts each part adds a quarter tank right away; otherwise Dread's own text.
        "Energy Part":     (f"Energy Part acquired.\nEnergy capacity increased by {energy_per_tank / 4:g}."
                            if immediate_parts else "Energy Part acquired.\nCollect 4 to increase energy capacity."),
    }
    return expansions.get(item, f"{item} acquired.")


def _pickup_caption(pickup_entry: dict, player: int, energy_per_tank: float, immediate_parts: bool,
                    slot_data: dict) -> str:
    """The text shown when Samus collects the pickup."""
    item = pickup_entry.get("ap_item_name")
    if not item:
        return "Archipelago Item"
    if pickup_entry.get("ap_item_player") == player:
        # The client then delivers the item without a second popup.
        return _acquired_text(item, energy_per_tank, immediate_parts, slot_data)
    return f"Found {pickup_entry['ap_item_player_name']}'s {item}."


# Each Metroid Dread item's model(s), as Randovania's patch data has them: a progressive item has
# one per stage. Metroid DNA has no model of its own, so it stays an item sphere.
_MODELS: dict[str, list[str]] = {
    "Charge Beam": ["powerup_chargebeam"], "Wide Beam": ["powerup_widebeam"], "Plasma Beam": ["powerup_plasmabeam"],
    "Wave Beam": ["powerup_wavebeam"], "Diffusion Beam": ["powerup_diffusionbeam"],
    "Grapple Beam": ["powerup_grapplebeam"], "Super Missile": ["powerup_supermissile"],
    "Ice Missile": ["powerup_icemissile"], "Storm Missile": ["powerup_stormmissile"],
    "Phantom Cloak": ["powerup_opticcamo"], "Flash Shift": ["powerup_ghostaura"], "Pulse Radar": ["powerup_sonar"],
    "Varia Suit": ["powerup_variasuit"], "Gravity Suit": ["powerup_gravitysuit"], "Morph Ball": ["powerup_morphball"],
    "Bomb": ["powerup_bomb"], "Cross Bomb": ["powerup_crossbomb"], "Power Bomb": ["powerup_powerbomb"],
    "Spider Magnet": ["powerup_spidermagnet"], "Speed Booster": ["powerup_speedbooster"],
    "Spin Boost": ["powerup_doublejump"], "Space Jump": ["powerup_spacejump"], "Screw Attack": ["powerup_screwattack"],
    "Energy Tank": ["item_energytank"], "Energy Part": ["item_energyfragment"], "Missile Tank": ["item_missiletank"],
    "Missile+ Tank": ["item_missiletankplus"], "Power Bomb Tank": ["item_powerbombtank"],
    "Flash Shift Upgrade": ["item_flashshiftupgrade"], "Speed Booster Upgrade": ["item_speedboostupgrade"],
    "Progressive Beam": ["powerup_widebeam", "powerup_plasmabeam", "powerup_wavebeam"],
    "Progressive Charge Beam": ["powerup_chargebeam", "powerup_diffusionbeam"],
    "Progressive Missile": ["powerup_supermissile", "powerup_icemissile"],
    "Progressive Suit": ["powerup_variasuit", "powerup_gravitysuit"],
    "Progressive Bomb": ["powerup_bomb", "powerup_crossbomb"],
    "Progressive Spin": ["powerup_doublejump", "powerup_spacejump"],
}
# Map icons (open-dread-rando's names): the model's, or the progressive item's own.
_MAP_ICONS: dict[str, str] = {
    **{item: models[0] for item, models in _MODELS.items()},
    "Progressive Beam": "PROGRESSIVE_BEAM", "Progressive Charge Beam": "PROGRESSIVE_CHARGE",
    "Progressive Missile": "PROGRESSIVE_MISSILE", "Progressive Suit": "PROGRESSIVE_SUIT",
    "Progressive Bomb": "PROGRESSIVE_BOMB", "Progressive Spin": "PROGRESSIVE_SPIN",
}
# Each region's game scenario, for the Lights options (must match metroid_dread/Options.py's LIGHT_REGIONS).
_LIGHT_SCENARIOS = {"Artaria": "s010_cave", "Burenia": "s040_aqua", "Cataris": "s020_magma", "Dairon": "s030_baselab",
                    "Elun": "s060_quarantine", "Ferenia": "s070_basesanc", "Ghavoran": "s050_forest",
                    "Hanubia": "s080_shipyard", "Itorash": "s090_skybase"}
# Pickup Model Style (the world's option values).
_ALL_VISIBLE, _HIDE_MODEL, _HIDE_SCAN, _HIDE_ALL = range(4)


def _shown_item(pickup_entry: dict) -> Optional[str]:
    """The Metroid Dread item a pickup holds, if it is one (another game's item: None)."""
    item = pickup_entry.get("ap_item_name")
    return item if pickup_entry.get("ap_item_game", "Metroid Dread") == "Metroid Dread" else None


def _build_pickup_entry(pickup_entry: dict, game_meta: dict, player: int,
                        energy_per_tank: float, immediate_parts: bool, style: Optional[int],
                        slot_data: dict) -> dict[str, Any]:
    """
    Build one open-dread-rando pickup entry for a remote (AP) pickup. style is the Pickup Model
    Style, or None for patch files from before it (every pickup an item sphere).
    """
    pickup_type = game_meta["pickup_type"]
    real = _shown_item(pickup_entry)
    visual = pickup_entry.get("visual_item")   # the stand-in when the model is hidden (None: item sphere)
    caption = _pickup_caption(pickup_entry, player, energy_per_tank, immediate_parts, slot_data)
    if style == _HIDE_ALL:   # the stand-in's message, as Randovania
        caption = (_acquired_text(visual, energy_per_tank, immediate_parts, slot_data) if visual
                   else "Nothing acquired.")

    entry: dict[str, Any] = {
        "pickup_type": pickup_type,
        "caption": caption,
        "resources": [[{"item_id": "ITEM_NONE", "quantity": 0}]],
        "conditional_resources": [],
        "convert": [],
    }

    if pickup_type == "actor":
        actor_ref: dict[str, str] = {
            "scenario": game_meta["scenario"],
            "actor":    game_meta["actor"],
        }
        if "sublayer" in game_meta:
            actor_ref["sublayer"] = game_meta["sublayer"]

        entry["pickup_actor"] = actor_ref
        if style is None:
            model_item = None
        else:
            model_item = real if style == _ALL_VISIBLE else visual
        models = list(_MODELS.get(model_item, ["itemsphere"]))
        if actor_ref["scenario"] == "s080_shipyard":
            models = models[:1]   # progressive models crash in Hanubia (open-dread-rando#141), as in Randovania
        entry["model"] = models
        # The map icon follows the model, as in Randovania. Pickups without one (an item sphere: other
        # games' items, Metroid DNA, a hidden "Nothing") get a label: the item's name, unless the style
        # hides it too.
        if style is not None and model_item in _MAP_ICONS:
            entry["map_icon"] = {"icon_id": _MAP_ICONS[model_item]}
        else:
            if style is None or (style in (_ALL_VISIBLE, _HIDE_MODEL) and not real):
                label = "AP"
            elif style in (_ALL_VISIBLE, _HIDE_MODEL):
                label = real.upper()
            else:
                label = model_item.upper() if model_item else "ITEM"
            entry["map_icon"] = {"custom_icon": {"label": label, "base_icon": "unknown"}}
    else:
        entry["pickup_lua_callback"] = {
            "scenario": game_meta["scenario"],
            "function": game_meta["callback"],
            "args":     game_meta.get("callback_args", 0),
        }
        if pickup_type != "cutscene":
            entry["pickup_actordef"]  = game_meta["actordef"]
            entry["pickup_string_key"] = game_meta["string_key"]

    return entry


def _build_patch_data(patch: dict, pickup_data: dict[int, dict]) -> dict[str, Any]:
    slot_data = patch["slot_data"]
    # Patch files from before the Energy options had immediate parts and 20 damage per second.
    immediate_parts = bool(slot_data.get("immediate_energy_parts", True))

    pickups_list: list[dict] = []
    for pickup_entry in patch["pickups"]:
        idx = pickup_entry["pickup_index"]
        game_meta = pickup_data.get(idx)
        if game_meta is None:
            print(f"  WARNING: no game metadata for pickup_index {idx}, skipping")
            continue
        pickups_list.append(_build_pickup_entry(pickup_entry, game_meta, patch["player"],
                                                float(slot_data["energy_per_tank"]), immediate_parts,
                                                slot_data.get("pickup_model_style"), slot_data))

    return {
        "configuration_identifier": patch["layout_uuid"],
        "layout_uuid":              patch["layout_uuid"],
        # The start the world chose (Starting Area option), with the start-point actor Randovania's
        # database gives it. The actor must exist in the scenario, or the game crashes while loading
        # into a new save. Patch files from before the option start in the original place (StartPoint0).
        "starting_location":        slot_data.get("starting_location", {"scenario": "s010_cave", "actor": "StartPoint0"}),
        "starting_items":           _build_starting_items(patch),
        "starting_text":            [[]],
        "pickups":                  pickups_list,
        "elevators":                patch.get("elevators", []),   # shuffled transporters (Transporters option)
        "hints":                    patch.get("hints", []),   # Navigation Station (ADAM) hints
        "text_patches":             {},
        "spoiler_log":              {},
        "cosmetic_patches": {
            "config": {},
            "lua": {
                "custom_init": {
                    "show_dna_in_hud": False,
                    "enable_death_counter": False,
                    "enable_room_name_display": "NEVER",
                },
                "camera_names_dict": {},
            },
            "shield_versions": {
                "ice_missile":    "DEFAULT",
                "diffusion_beam": "DEFAULT",
                "storm_missile":  "DEFAULT",
                "bomb":           "DEFAULT",
                "cross_bomb":     "DEFAULT",
                "power_bomb":     "DEFAULT",
                "closed":         "DEFAULT",
            },
            "split_saves": False,
        },
        "energy_per_tank":          float(slot_data["energy_per_tank"]),
        "immediate_energy_parts":   immediate_parts,
        # Whether the Samus menu shows these upgrades: when the pool has any, as in Randovania.
        "has_flash_upgrades":       slot_data.get("expansion_counts", {}).get("Flash Shift Upgrade", 0) > 0,
        "has_speed_upgrades":       slot_data.get("expansion_counts", {}).get("Speed Booster Upgrade", 0) > 0,
        "enable_remote_lua":        True,
        # Same as Randovania with its network mod enabled: Ryujinx folder layout
        # (<mods_dir>/DreadRandovania/{romfs,exefs}, also what Eden uses), and
        # "romfs" output, which includes the exlaunch socket server in exefs/.
        "mod_compatibility":        "ryujinx",
        "mod_category":             "romfs",
        "enable_logging":           False,
        "skip_item_popups":         bool(slot_data.get("skip_item_popups", False)),
        # Damage per second in heated/cold rooms and lava (0: harmless), or None for
        # the game's own damage that scales up over time. The logic follows these.
        "constant_environment_damage": _constant_damage(slot_data),
        # The Other page's options (patch files from before them: the starter preset's values, which
        # the logic then assumed). The logic follows each, so logic and game agree.
        "game_patches": {
            "raven_beak_damage_table_handling": ("consistent_high" if slot_data.get("alternate_raven_beak_damage")
                                                 else "consistent_low"),
            "remove_grapple_blocks_hanubia_shortcut": bool(slot_data.get("hanubia_shortcut_no_grapple", True)),
            "remove_grapple_block_path_to_itorash":   bool(slot_data.get("hanubia_easier_path_to_itorash", True)),
            "default_x_released":  bool(slot_data.get("x_starts_released", False)),
            "nerf_power_bombs":    bool(slot_data.get("nerf_power_bombs", True)),
            "warp_to_start":       True,   # warp home from any Save Station: the soft-lock escape hatch
        },
        # Door Locks: the doors whose lock changed; the minimap hides door shields when the option changes them.
        "show_shields_on_minimap": not slot_data.get("door_lock_mode", 0),
        "door_patches":            patch.get("door_patches", []),
        "tile_group_patches":      [],
        "new_spawn_points":        [],
        # Lights: each chosen region's light layer removed, as Randovania's patcher does.
        "mass_delete_actors":      {"to_remove": [
            {"scenario": _LIGHT_SCENARIOS[region], "actor_layer": "rLightsLayer", "method": "all"}
            for region in slot_data.get("disabled_lights", []) if region in _LIGHT_SCENARIOS]},
        "objective": {
            "required_artifacts": slot_data["required_dna_count"],
            "hints": patch.get("dna_hints", []),   # where each required Metroid DNA is
        },
    }


def patch_game(patch: dict, romfs: pathlib.Path, mods_dir: pathlib.Path,
               progress: Callable[[float, str], None]) -> pathlib.Path:
    """
    Build the open-dread-rando configuration for a .apdr's patch data and write
    the mod to <mods_dir>/DreadRandovania, replacing any previous one. Blocks
    for a few seconds; progress(fraction, message) is called along the way
    (fraction from 0 to 1), from the calling thread. Returns the mod folder.
    """
    try:
        import open_dread_rando
    except ImportError:
        raise ImportError("open-dread-rando is not installed.\n"
                          "Run: pip install open-dread-rando==2.20.1") from None

    patch_data = _build_patch_data(patch, _load_pickup_data())
    mods_dir.mkdir(parents=True, exist_ok=True)
    open_dread_rando.patch_with_status_update(romfs, mods_dir, patch_data, progress)

    # Keep the generated configuration next to the mod, for debugging.
    mod_path = mods_dir / MOD_NAME
    (mod_path / "patcher.json").write_text(json.dumps(patch_data, indent=2), encoding="utf-8")
    return mod_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Patch Metroid Dread for Archipelago multiworld."
    )
    parser.add_argument("patch", help="Path to the .apdr patch file")
    parser.add_argument("--romfs", required=True,
                        help="Path to the extracted Metroid Dread romfs folder")
    parser.add_argument("--mods-dir", "--output", dest="mods_dir", default=None,
                        help="The emulator's mods folder for Metroid Dread "
                             f"(default: Ryujinx's, {str(default_mods_dir()).replace('%', '%%')})")
    args = parser.parse_args()

    patch_path = pathlib.Path(args.patch)
    if not patch_path.exists():
        sys.exit(f"Patch file not found: {patch_path}")

    romfs_path = pathlib.Path(args.romfs)
    romfs_error = check_romfs(romfs_path)
    if romfs_error:
        sys.exit(romfs_error)

    patch = read_patch_file(patch_path)
    print(f"Patch: {patch['player_name']} - seed {patch['seed']}")

    mods_dir = pathlib.Path(args.mods_dir) if args.mods_dir else default_mods_dir()
    print(f"Output: {mods_dir / MOD_NAME}")

    def progress(fraction: float, msg: str) -> None:
        print(f"  [{min(fraction, 1.0):6.1%}] {msg}")

    print("Running open-dread-rando...")
    try:
        mod_path = patch_game(patch, romfs_path, mods_dir, progress)
    except ImportError as exc:
        sys.exit(str(exc))

    print(f"\nDone! Mod installed at:\n  {mod_path}")
    print("Make sure it is the only enabled Metroid Dread mod in your emulator.")
    print("\nThen launch the game and connect the client:")
    print('  python MetroidDreadClient.py --game-ip 127.0.0.1')


if __name__ == "__main__":
    main()
