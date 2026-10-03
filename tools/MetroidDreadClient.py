"""
Archipelago client for Metroid Dread.

Bridges the AP multiworld server with the running Dread game via the
open-dread-rando-exlaunch TCP socket server (port 6969).

Usage:
    python MetroidDreadClient.py [server_address] [--password PASSWORD]
    python MetroidDreadClient.py <patch.apdr>     (slot name, and server if known, from the file)
    python MetroidDreadClient.py --game-ip 192.168.1.x [server_address]
    python MetroidDreadClient.py --archipelago /path/to/Archipelago [server_address]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import struct
import time
import sys
from enum import IntEnum
from typing import Any, Dict, List, Optional, Set, Tuple

from _common import read_patch_file, read_patch_manifest, resolve_ap_path, use_archipelago

# Archipelago must be importable before CommonClient; --archipelago is parsed
# early here and accepted again by the full parser in launch(). The standalone
# app bundles Archipelago's modules, so there is nothing to find.
if not getattr(sys, "frozen", False):
    _pre_parser = argparse.ArgumentParser(add_help=False)
    _pre_parser.add_argument("--archipelago", default=None)
    use_archipelago(resolve_ap_path(_pre_parser.parse_known_args()[0].archipelago))

from CommonClient import CommonContext, server_loop, gui_enabled, get_base_parser, handle_url_arg, logger
from Utils import async_start, open_filename
from NetUtils import ClientStatus
import Utils

# ---------------------------------------------------------------------------
# Protocol constants
# ---------------------------------------------------------------------------

_GAME_PORT = 6969   # exlaunch's socket server in the game
_KEEP_ALIVE_INTERVAL = 2.0  # seconds
_RECONNECT_DELAY = 5.0      # seconds between connection attempts
_CONNECT_TIMEOUT = 15.0     # seconds to wait for each reply while connecting
# A connection can go dead without closing: after the game restarts, Ryujinx may keep the old session's
# socket open. When the game has been silent this long the client asks for its state (it always answers),
# and gives up on the connection if nothing comes back in _SILENCE_LIMIT.
_PING_AFTER = 10.0
_SILENCE_LIMIT = 30.0


class _PacketType(IntEnum):
    HANDSHAKE = 1
    LOG_MESSAGE = 2
    REMOTE_LUA_EXEC = 3
    KEEP_ALIVE = 4
    NEW_INVENTORY = 5
    COLLECTED_INDICES = 6
    RECEIVED_PICKUPS = 7
    GAME_STATE = 8
    MALFORMED = 9


_INTERESTS_MULTIWORLD = 2  # ClientInterests.MULTIWORLD = b"2" = int 2


# ---------------------------------------------------------------------------
# Pre-generated bootstrap Lua (from Randovania logic_database + Lua assets)
# ---------------------------------------------------------------------------
# These chunks are sent to the game on connect to set up the RL.* namespace.
# Generated from:
#   randovania/games/dread/assets/lua/bootstrap_part_0-3.lua
#   randovania/games/dread/assets/lua/bootstrap_locations.lua
#   randovania/games/dread/logic_database/*.json
# with num_pickup_nodes=149 and the canonical item_id/actor_name lists.

BOOTSTRAP_CHUNKS: List[str] = [
    'Game.DoFile(\'actors/items/randomizer_powerup/scripts/randomizer_powerup.lua\')\nRL.Pickups = {}\nfunction RL.GetCollectedIndicesAndSend()\n    if not Scenario.CurrentScenarioID then return "not-in-game" end\n    local r,v,i,p = {},0,1,Game.GetPlayerBlackboardSectionName()\n    for _,t in ipairs(RL.Pickups) do\n        if Blackboard.GetProp(p,t) then v=v+i end\n        i=i*2;if i>=256 then table.insert(r,string.char(v));v=0;i=1 end\n    end\n    if i>1 then table.insert(r,string.char(v)) end\n    RL.SendIndices("locations:"..table.concat(r))\nend\nfor i=1,149 do RL.Pickups[i]=\'\' end',
    'function RL.GetInventoryAndSend()\n    local r={}\n    for i,n in ipairs(RL.InventoryItems) do\n        r[i]=RandomizerPowerup.GetItemAmount(n)\n    end\n    local inventory = string.format("[%s]",table.concat(r,","))\n    local currentIndex = string.format(\'"index": %s\', RL.InventoryIndex())\n    RL.SendInventory(string.format(\'{%s,"inventory":%s}\', currentIndex, inventory))\nend\nRL.InventoryItems={\'ITEM_NONE\',\'ITEM_WEAPON_WIDE_BEAM\',\'ITEM_WEAPON_PLASMA_BEAM\',\'ITEM_WEAPON_WAVE_BEAM\',\'ITEM_WEAPON_HYPER_BEAM\',\'ITEM_WEAPON_CHARGE_BEAM\',\'ITEM_WEAPON_DIFFUSION_BEAM\',\'ITEM_WEAPON_GRAPPLE_BEAM\',\'ITEM_WEAPON_SUPER_MISSILE\',\'ITEM_WEAPON_ICE_MISSILE\',\'ITEM_MULTILOCKON\',\'ITEM_OPTIC_CAMOUFLAGE\',\'ITEM_GHOST_AURA\',\'ITEM_SONAR\',\'ITEM_VARIA_SUIT\',\'ITEM_GRAVITY_SUIT\',\'ITEM_HYPER_SUIT\',\'ITEM_MORPH_BALL\',\'ITEM_WEAPON_BOMB\',\'ITEM_WEAPON_LINE_BOMB\',\'ITEM_WEAPON_POWER_BOMB\',\'ITEM_MAGNET_GLOVE\',\'ITEM_SPEED_BOOSTER\',\'ITEM_DOUBLE_JUMP\',\'ITEM_SPACE_JUMP\',\'ITEM_SCREW_ATTACK\',\'ITEM_ENERGY_TANKS\',\'ITEM_LIFE_SHARDS\',\'ITEM_WEAPON_MISSILE_CURRENT\',\'ITEM_WEAPON_POWER_BOMB_CURRENT\',\'ITEM_FLOOR_SLIDE\',\'ITEM_METROIDNIZATION\',\'ITEM_RANDO_ARTIFACT_1\',\'ITEM_RANDO_ARTIFACT_2\',\'ITEM_RANDO_ARTIFACT_3\',\'ITEM_RANDO_ARTIFACT_4\',\'ITEM_RANDO_ARTIFACT_5\',\'ITEM_RANDO_ARTIFACT_6\',\'ITEM_RANDO_ARTIFACT_7\',\'ITEM_RANDO_ARTIFACT_8\',\'ITEM_RANDO_ARTIFACT_9\',\'ITEM_RANDO_ARTIFACT_10\',\'ITEM_RANDO_ARTIFACT_11\',\'ITEM_RANDO_ARTIFACT_12\',\'ITEM_UPGRADE_FLASH_SHIFT_CHAIN\',\'ITEM_UPGRADE_SPEED_BOOST_CHARGE\'}',
    'function RL.InventoryIndex()\n    local playerSection =  Game.GetPlayerBlackboardSectionName()\n    return Blackboard.GetProp(playerSection, "InventoryIndex") or 0\nend\nfunction RL.ReceivedPickups()\n    local playerSection =  Game.GetPlayerBlackboardSectionName()\n    return Blackboard.GetProp(playerSection, "ReceivedPickups") or 0\nend\nfunction RL.GetReceivedPickupsAndSend(reset)\n    if reset then\n        RL.PendingPickup = nil\n    end\n    RL.SendReceivedPickups(tostring(RL.ReceivedPickups()))\nend\nfunction RL.GivePendingPickup()\n    if Scenario.IsUserInteractionEnabled(true) then\n        if RL.PendingPickup.msg ~= "" then\n            Scenario.QueueAsyncPopup(RL.PendingPickup.msg, 7.0)\n            Game.AddSF(7.5, "RL.GetReceivedPickupsAndSend", "b", true)\n        else\n            Game.AddSF(0.5, "RL.GetReceivedPickupsAndSend", "b", true)\n        end\n        RL.ConfirmPickup()\n    else\n        Game.AddSF(0.5, "RL.GivePendingPickup", "")\n    end\nend\nfunction RL.ConfirmPickup()\n    RL.PendingPickup.cls.OnPickedUp(nil,RL.PendingPickup.progression)\n    Scenario.WriteToPlayerBlackboard("ReceivedPickups","f",RL.ReceivedPickups()+1)\nend\nfunction RL.ReceivePickup(msg,cls,progression_string,receivedPickupIndex,inventoryIndex)\n    if not RL.PendingPickup then\n        if receivedPickupIndex == RL.ReceivedPickups() and inventoryIndex == RL.InventoryIndex() then\n            progression = assert(loadstring("return " .. progression_string))()\n            RL.PendingPickup={cls=cls,progression=progression,msg=msg}\n            Game.AddSF(0, "RL.GivePendingPickup", "")\n        else\n            Game.AddSF(0, "RL.GetInventoryAndSend", "")\n            Game.AddSF(0.05, "RL.GetReceivedPickupsAndSend", "b", false)\n        end\n    end\nend',
    'function RL.GetGameStateAndSend()\n    local current_state = Game.GetCurrentGameModeID()\n    local current_scenario = ""\n    local has_beaten = Init.bBeatenSinceLastReboot\n    if current_state == \'INGAME\' then\n        current_scenario = Game.GetScenarioID()\n    else\n        current_scenario = current_state\n    end\n\n    RL.SendNewGameState(current_scenario .. ";" .. tostring(has_beaten) .. ";" .. tostring(RL.DeathCount or 0))\nend\n\nfunction RL.UpdateRDVClient(new_scenario)\n    RL.GetGameStateAndSend()\n    if Game.GetCurrentGameModeID() == \'INGAME\' then\n        local playerSection =  Game.GetPlayerBlackboardSectionName()\n        local currentSaveRandoIdentifier = Blackboard.GetProp(playerSection, "THIS_RANDO_IDENTIFIER")\n        if currentSaveRandoIdentifier ~= Init.sThisRandoIdentifier then\n            return\n        end\n        if new_scenario == true then\n            RL.PendingPickup = nil\n        end\n        Game.AddSF(0, "RL.GetInventoryAndSend", "")\n        Game.AddSF(0.05, "RL.GetCollectedIndicesAndSend", "")\n        if RL.PendingPickup == nil then\n            Game.AddSF(0.05, "RL.GetReceivedPickupsAndSend", "b", false)\n        end\n    end\nend\n',
    "for n,i in pairs{Item_EnergyTank001=4,Item_MissileTank003_1=13,item_missiletank_005=32,Item_MissileTank001=5,item_missiletank_001=18,item_powerbombtank_000=20,Item_MissileTank004=9,item_missiletank_003=21,Item_MissileTank016=30,ItemSphere_ChargeBeam=1,Item_MissileTank002=6,Item_MissileTank009=14,OnCorpiusDeath_CUSTOM=139,Item_MissileTank005=10,Item_MissileTank007=12,item_missiletankplus_001=31,item_energytank_000=15,IT_VARIA_GEN_001=24,ItemSphere_GrappleBeam=26,OnEmmyCaveDead=140,item_missiletank_000=7,item_missiletank_004=22,Item_MissileTank010=23,Item_MissileTank003=8,item_energyfragment_001=17,Item_MissileTank006=11,Item_MissileTank011=2,Item_MissileTank012=3,item_missiletank_006=33,item_missiletank_002=25,Item_MissileTank014=27,ItemSphere_ScrewAttack=28,Item_MissileTank015=29,item_missiletankplus_000=16,item_energyfragment_000=19}do RL.Pickups[i]=RandomizerPowerup.PropertyForLocation('s010_cave_'..n) end\n",
    "for n,i in pairs{item_missiletank=37,item_missiletank_008=38,OnExperimentDeath_CUSTOM=142,item_missiletank_009=46,item_powerbombtank_000=49,item_missiletank_001=39,item_missiletankplus_000=51,item_missiletank_005=42,item_missiletank_006=54,item_missiletank_004=41,item_powerbombtank_002=34,OnEmmyMagmaDead=145,item_missiletank_000=55,item_energyfragment_001=43,item_energytank_000=50,itemsphere_diffusionbeam=36,item_powerbombtank_001=52,item_missiletank_010=47,item_missiletank_007=44,item_missiletank_002=53,item_missiletank_003=40,item_energyfragment_000=45,item_missiletank_011=48,item_missiletank_012=35,OnKraidDeath_CUSTOM=149}do RL.Pickups[i]=RandomizerPowerup.PropertyForLocation('s020_magma_'..n) end\n",
    "for n,i in pairs{item_missiletank_000=61,item_missiletank=60,itemsphere_widebeam=58,item_energyfragment_001=65,item_powerbombtank_000=62,item_missiletank_004=56,item_missiletank_002=57,item_energytank=72,item_powerbombtank_002=74,item_energyfragment_000=64,item_missiletank_005=76,itemsphere_bomb=59,item_missiletank_003=63,item_missiletank_008=68,item_missiletank_006=77,item_missiletank_007=67,item_missiletank_001=75,item_missiletank_010=70,item_missiletankplus_000=69,item_powerbombtank_001=66,item_energyfragment_003=73,OnEmmyBaseLabDead=148,item_energyfragment_002=71}do RL.Pickups[i]=RandomizerPowerup.PropertyForLocation('s030_baselab_'..n) end\n",
    "for n,i in pairs{item_missiletank_006=93,item_missiletank_001=82,item_energyfragment_000=91,item_missiletank_000=81,item_missiletankplus_000=92,item_energytank_000=83,item_missiletank_005=85,item_missiletankplus_001=90,item_missiletank_007=95,item_missiletank=78,powerup_ghostaura=79,item_missiletank_003=84,item_energyfragment_002=87,item_missiletankplus_002=88,item_missiletankplus=89,item_missiletank_004=94,itemsphere_gravitysuit=80,item_powerbombtank_000=86,item_energytank=96,OnHydrogigaDead_CUSTOM=141}do RL.Pickups[i]=RandomizerPowerup.PropertyForLocation('s040_aqua_'..n) end\n",
    "for n,i in pairs{item_missiletank_000=98,item_missiletank_003=109,item_missiletank_001=100,item_missiletankplus_000=103,itemsphere_supermissile=101,OnEmmyForestDead=147,item_powerbombtank_000=97,item_energyfragment_000=106,item_energytank_000=110,item_energyfragment=113,item_missiletank=114,item_missiletank_004=104,item_missiletank_007=108,golzuna=146,item_missiletank_002=102,item_missiletank_009=112,itemsphere_doublejump=105,powerup_sonar=111,item_missiletank_005=99,item_missiletank_006=107}do RL.Pickups[i]=RandomizerPowerup.PropertyForLocation('s050_forest_'..n) end\n",
    "for n,i in pairs{item_energytank_000=115,itemsphere_plasmabeam_000=116,item_missiletank_002=118,item_powerbombtank_000=117,item_missiletank_000=119}do RL.Pickups[i]=RandomizerPowerup.PropertyForLocation('s060_quarantine_'..n) end\n",
    "for n,i in pairs{item_energyfragment_002=124,item_missiletankplus_001=129,item_energyfragment_000=132,item_missiletank_001=121,item_missiletank_005=133,itemsphere_spacejump=120,item_missiletank_002=130,item_missiletankplus_000=131,item_missiletank_000=122,item_powerbombtank_001=127,item_energyfragment_001=125,item_energyfragment=134,item_missiletank_004=123,escue=143,item_missiletank_003=126,OnEmmySancDead=144,item_powerbombtank_000=128}do RL.Pickups[i]=RandomizerPowerup.PropertyForLocation('s070_basesanc_'..n) end\n",
    "for n,i in pairs{item_missiletank=137,item_missiletank_000=135,item_powerbombtank_000=136,OnEmmyShipyardAbilityObtained=138}do RL.Pickups[i]=RandomizerPowerup.PropertyForLocation('s080_shipyard_'..n) end\n",
    # DeathLink. DamagePlants.OnPlayerDead is unused by Dread itself but still
    # fires when Samus dies (open-dread-rando's death counter hooks it the same
    # way). Lua globals survive the checkpoint reload after a death, so
    # RL.DeathCount only ever goes up during a session; it is reported to the
    # client as the third field of the game-state message.
    'RL.DeathCount = RL.DeathCount or 0\n'
    'if DamagePlants and not RL.DeathHookInstalled then\n'
    '    local original_OnPlayerDead = DamagePlants.OnPlayerDead\n'
    '    DamagePlants.OnPlayerDead = function(...)\n'
    '        if original_OnPlayerDead then original_OnPlayerDead(...) end\n'
    '        if RL.ReceivingDeath then\n'
    '            RL.ReceivingDeath = false\n'
    '        else\n'
    '            RL.DeathCount = RL.DeathCount + 1\n'
    '        end\n'
    '    end\n'
    '    RL.DeathHookInstalled = true\n'
    'end\n'
    'function RL.KillPlayer()\n'
    '    if Game.GetCurrentGameModeID() ~= "INGAME" or not Scenario.IsUserInteractionEnabled(true) then\n'
    '        Game.AddSF(0.5, "RL.KillPlayer", "")\n'
    '        return\n'
    '    end\n'
    '    RL.ReceivingDeath = true\n'
    '    RandomizerPowerup.SetItemAmount("ITEM_CURRENT_LIFE", 0)\n'
    '    Game.GetPlayer().LIFE.fCurrentLife = 0\n'
    'end',
    'RL.Bootstrap=true',
]

# ---------------------------------------------------------------------------
# Item → game resource mapping
# ---------------------------------------------------------------------------
# Maps AP item name → list of (game_item_id, quantity) resources to give.
# item_ids from randovania logic_database/header.json resource_database.
# Uses item_capacity_id when present (same as Randovania's get_item_id_for_item).

ITEM_PROGRESSION: Dict[str, List[Tuple[str, int]]] = {
    "Charge Beam":          [("ITEM_WEAPON_CHARGE_BEAM", 1)],
    "Wide Beam":            [("ITEM_WEAPON_WIDE_BEAM", 1)],
    "Plasma Beam":          [("ITEM_WEAPON_PLASMA_BEAM", 1)],
    "Wave Beam":            [("ITEM_WEAPON_WAVE_BEAM", 1)],
    "Diffusion Beam":       [("ITEM_WEAPON_DIFFUSION_BEAM", 1)],
    "Grapple Beam":         [("ITEM_WEAPON_GRAPPLE_BEAM", 1)],
    "Missiles":             [("ITEM_WEAPON_MISSILE_MAX", 10)],   # gives starting missile capacity
    "Super Missile":        [("ITEM_WEAPON_SUPER_MISSILE", 1)],
    "Ice Missile":          [("ITEM_WEAPON_ICE_MISSILE", 1)],
    "Storm Missile":        [("ITEM_MULTILOCKON", 1)],
    "Phantom Cloak":        [("ITEM_OPTIC_CAMOUFLAGE", 1)],
    "Flash Shift":          [("ITEM_GHOST_AURA", 1)],
    "Pulse Radar":          [("ITEM_SONAR", 1)],
    "Varia Suit":           [("ITEM_VARIA_SUIT", 1)],
    "Gravity Suit":         [("ITEM_GRAVITY_SUIT", 1)],
    "Morph Ball":           [("ITEM_MORPH_BALL", 1)],
    "Bomb":                 [("ITEM_WEAPON_BOMB", 1)],
    "Cross Bomb":           [("ITEM_WEAPON_LINE_BOMB", 1)],
    "Power Bomb":           [("ITEM_WEAPON_POWER_BOMB", 1), ("ITEM_WEAPON_POWER_BOMB_MAX", 2)],  # comes with 2 PBs, as in Randovania
    "Spider Magnet":        [("ITEM_MAGNET_GLOVE", 1)],
    "Speed Booster":        [("ITEM_SPEED_BOOSTER", 1)],
    "Spin Boost":           [("ITEM_DOUBLE_JUMP", 1)],
    "Space Jump":           [("ITEM_SPACE_JUMP", 1)],
    "Screw Attack":         [("ITEM_SCREW_ATTACK", 1)],
    "Slide":                [("ITEM_FLOOR_SLIDE", 1)],
    "Energy Tank":          [("ITEM_ENERGY_TANKS", 1)],
    "Energy Part":          [("ITEM_LIFE_SHARDS", 1)],
    "Missile Tank":         [("ITEM_WEAPON_MISSILE_MAX", 2)],
    "Missile+ Tank":        [("ITEM_WEAPON_MISSILE_MAX", 10)],
    "Power Bomb Tank":      [("ITEM_WEAPON_POWER_BOMB_MAX", 1)],
    "Flash Shift Upgrade":  [("ITEM_UPGRADE_FLASH_SHIFT_CHAIN", 1)],
    "Speed Booster Upgrade": [("ITEM_UPGRADE_SPEED_BOOST_CHARGE", 1)],
    "Nothing":              [("ITEM_NONE", 0)],
    **{
        f"Metroid DNA {i}": [(f"ITEM_RANDO_ARTIFACT_{i}", 1)]
        for i in range(1, 13)
    },
}

# ---------------------------------------------------------------------------
# Location ID helpers
# ---------------------------------------------------------------------------
# AP location ID = DREAD_LOCATION_BASE + pickup_index (0-based)
# Imported at runtime to avoid circular imports when used standalone.

_DREAD_LOCATION_BASE: Optional[int] = None


def _get_location_base() -> int:
    global _DREAD_LOCATION_BASE
    if _DREAD_LOCATION_BASE is None:
        try:
            from worlds.metroid_dread.Locations import DREAD_LOCATION_BASE
            _DREAD_LOCATION_BASE = DREAD_LOCATION_BASE
        except ImportError:
            _DREAD_LOCATION_BASE = 5_180_200  # DREAD_BASE_ID + 200
    return _DREAD_LOCATION_BASE


def pickup_index_to_ap_id(pickup_index: int) -> int:
    return _get_location_base() + pickup_index


def _location_name(pickup_index: int) -> str:
    try:
        from worlds.metroid_dread.Locations import LOCATION_TABLE
    except ImportError:
        return f"pickup #{pickup_index}"
    ap_id = pickup_index_to_ap_id(pickup_index)
    return next((name for name, loc_id in LOCATION_TABLE.items() if loc_id == ap_id), f"pickup #{pickup_index}")


_SCENARIO_NAMES = {
    "MAINMENU": "main menu", "BOOT": "starting up", "PRELOAD": "loading",
    "s010_cave": "Artaria", "s020_magma": "Cataris", "s030_baselab": "Dairon", "s040_aqua": "Burenia",
    "s050_forest": "Ghavoran", "s060_quarantine": "Elun", "s070_basesanc": "Ferenia",
    "s080_shipyard": "Hanubia", "s090_skybase": "Itorash",
}


# ---------------------------------------------------------------------------
# Lua helpers
# ---------------------------------------------------------------------------

def _amounts(slot_data: Dict[str, Any]) -> Dict[str, List[Tuple[str, int]]]:
    """The items whose amounts the Pickup Pool options set (defaults: Randovania's, for older seeds)."""
    get = slot_data.get
    return {
        "Missile Tank":          [("ITEM_WEAPON_MISSILE_MAX", get("missile_tank_ammo", 2))],
        "Missile+ Tank":         [("ITEM_WEAPON_MISSILE_MAX", get("missile_plus_tank_ammo", 10))],
        "Power Bomb Tank":       [("ITEM_WEAPON_POWER_BOMB_MAX", get("power_bomb_tank_ammo", 1))],
        "Power Bomb":            [("ITEM_WEAPON_POWER_BOMB", 1), ("ITEM_WEAPON_POWER_BOMB_MAX", get("power_bomb_ammo", 2))],
        # Flash Shift comes with Flash Shift Upgrades (extra flashes in a row), as in Randovania.
        "Flash Shift":           [("ITEM_GHOST_AURA", 1),
                                  ("ITEM_UPGRADE_FLASH_SHIFT_CHAIN", get("flash_shift_upgrades_included", 2))],
        # Unless they require it, Flash Shift Upgrades also give Flash Shift (Randovania's patch data).
        "Flash Shift Upgrade":   [("ITEM_UPGRADE_FLASH_SHIFT_CHAIN", get("flash_shift_upgrade_amount", 1))]
                                 + ([] if get("flash_shift_upgrade_requires_main_item", True)
                                    else [("ITEM_GHOST_AURA", 1)]),
    }


def _progression_stages(item_name: str, slot_data: Dict[str, Any]) -> Optional[List[List[Tuple[str, int]]]]:
    """
    The stages RL.ReceivePickup gives for an item: one, or for a progressive item one per upgrade
    in order (the game grants the first stage whose first item Samus lacks).
    """
    from worlds.metroid_dread.Items import PROGRESSIVE_ITEMS
    items = {**ITEM_PROGRESSION, **_amounts(slot_data)}
    if item_name in PROGRESSIVE_ITEMS:
        return [items[member] for member in PROGRESSIVE_ITEMS[item_name]]
    resources = items.get(item_name)
    return [resources] if resources else None


def _make_progression_lua(stages: List[List[Tuple[str, int]]]) -> str:
    """
    Build the Lua table string passed as progression_string to RL.ReceivePickup.

    The game evaluates: progression = loadstring("return " .. progression_string)()
    Then calls: RandomizerPowerup.OnPickedUp(nil, progression)

    The structure mirrors lua_convert([[{item_id:..., quantity:...}]], wrap_strings=True):
    an outer table of stages, each a table of resources: {{{item_id='X',quantity=N}}} for one stage.
    """
    return "{" + ",".join(
        "{" + ",".join(f"{{item_id='{item_id}',quantity={qty}}}" for item_id, qty in stage) + "}"
        for stage in stages) + "}"


def _make_receive_pickup_lua(
    message: str,
    stages: List[List[Tuple[str, int]]],
    received_index: int,
    inventory_index: int,
) -> str:
    """Build the RL.ReceivePickup(…) Lua call string."""
    progression = _make_progression_lua(stages)
    # progression is passed as a string arg so the game can loadstring() it
    return (
        f"RL.ReceivePickup({_lua_string(message)},RandomizerPowerup,"
        f"{_lua_string(progression)},{received_index},{inventory_index})"
    )


def _lua_string(text: str) -> str:
    """
    Quote text as a Lua 5.1 string literal. Item and player names can come from
    any game, and Python's repr() isn't valid Lua for every character (Lua 5.1
    has no \\x escapes). UTF-8 text is fine as-is inside a Lua literal.
    """
    out = []
    for ch in text:
        code = ord(ch)
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif code < 32 or code == 127:
            out.append(f"\\{code:03d}")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


# ---------------------------------------------------------------------------
# Game socket interface
# ---------------------------------------------------------------------------

class _DreadGameException(Exception):
    pass


_SEED_MISMATCH = "different seed"


class DreadGameInterface:
    """Manages the TCP connection to the exlaunch socket server in Dread."""

    _BUFFER_SIZE = 4096  # overridden by API response

    def __init__(self, parent_logger: logging.Logger, port: int = _GAME_PORT) -> None:
        self.port = port
        self.logger = parent_logger.getChild("GameInterface")
        self._reader: Optional[asyncio.StreamReader] = None
        self._writer: Optional[asyncio.StreamWriter] = None
        self._request_number: int = 0
        self._buffer_size: int = self._BUFFER_SIZE
        self._keepalive_task: Optional[asyncio.Task] = None
        self._read_loop_task: Optional[asyncio.Task] = None
        self._last_received = 0.0     # time.monotonic() of the last packet from the game
        self._pinged_at: Optional[float] = None
        # The opened .apdr's seed (layout UUID); a game running another seed isn't synced with.
        self.expected_uuid: Optional[str] = None
        self.game_uuid: Optional[str] = None

        # Callbacks set by the context
        self.on_inventory: Optional[Any] = None       # (json_str: str) -> None
        self.on_collected_indices: Optional[Any] = None  # (data: bytes) -> None
        self.on_received_pickups: Optional[Any] = None   # (count_str: str) -> None
        self.on_game_state: Optional[Any] = None      # (state_str: str) -> None
        self.on_disconnected: Optional[Any] = None    # () -> None

    def is_connected(self) -> bool:
        return self._writer is not None

    async def connect(self, ip: str) -> Optional[str]:
        """
        Connect to the game at ip:6969.
        Returns an error string on failure, None on success.
        """
        if self.is_connected():
            return None
        try:
            self.logger.debug("Connecting to %s:%d", ip, self.port)
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(ip, self.port), timeout=10
            )
            self._reader = reader
            self._writer = writer
            self._request_number = 0

            # Handshake: send interests byte. Every reply while connecting has a time limit: a dead
            # connection (a game session that is gone) accepts the handshake but never answers.
            self.logger.debug("Sending handshake")
            writer.write(self._build_packet(_PacketType.HANDSHAKE, bytes([_INTERESTS_MULTIWORLD])))
            await asyncio.wait_for(writer.drain(), timeout=15)
            await self._read_response(timeout=_CONNECT_TIMEOUT)

            # Query API details
            self.logger.debug("Querying API details")
            await self._run_lua(
                "return string.format('%d,%d,%s,%s,%s',"
                "RL.Version,RL.BufferSize,tostring(RL.Bootstrap),"
                "Init.sLayoutUUID,GameVersion)"
            )
            response = await self._read_response(timeout=_CONNECT_TIMEOUT)
            if response is None:
                raise _DreadGameException("No API response")
            parts = response.decode("ascii").split(",")
            if len(parts) < 5:
                raise _DreadGameException(f"Unexpected API response: {response!r}")
            _api_ver, buf_size, _bootstrap, _uuid, game_ver = parts[0], parts[1], parts[2], parts[3], ",".join(parts[4:])
            self._buffer_size = int(buf_size)
            self.game_uuid = _uuid.strip()
            if self.expected_uuid and self.game_uuid != self.expected_uuid:
                raise _DreadGameException(_SEED_MISMATCH)
            self.logger.info(
                "Connected: API=%s buffer=%s game=%s",
                _api_ver, buf_size, game_ver.strip()
            )

            # Bootstrap
            self.logger.debug("Sending bootstrap (%d chunks)", len(BOOTSTRAP_CHUNKS))
            await self._send_bootstrap()
            self.logger.debug("Bootstrap complete")

            # Start periodic update
            await self._run_lua('Game.AddSF(2.0, RL.UpdateRDVClient, "")')
            await self._read_response(timeout=_CONNECT_TIMEOUT)

            # Background tasks
            self._last_received = time.monotonic()
            self._pinged_at = None
            loop = asyncio.get_event_loop()
            self._keepalive_task = loop.create_task(self._keepalive_loop())
            self._read_loop_task = loop.create_task(self._read_loop())
            return None

        except Exception as exc:
            msg = f"{type(exc).__name__}: {exc}"
            self.logger.debug("Unable to connect to %s:%d: %s", ip, self.port, msg)
            self._cleanup()
            return msg

    def disconnect(self) -> None:
        writer = self._writer
        self._cleanup()
        if writer is not None:
            try:
                writer.close()
            except Exception:
                pass
        if self.on_disconnected:
            self.on_disconnected()

    def _cleanup(self) -> None:
        self._reader = None
        self._writer = None
        for task in (self._keepalive_task, self._read_loop_task):
            if task and not task.done():
                task.cancel()
        self._keepalive_task = None
        self._read_loop_task = None

    def _build_packet(self, ptype: _PacketType, msg: Optional[bytes]) -> bytes:
        buf = bytearray([ptype])
        if msg is not None:
            if ptype == _PacketType.REMOTE_LUA_EXEC:
                buf.extend(len(msg).to_bytes(4, "little"))
            if ptype in (_PacketType.REMOTE_LUA_EXEC, _PacketType.HANDSHAKE):
                buf.extend(msg)
        return bytes(buf)

    async def _run_lua(self, code: str) -> None:
        if self._writer is None:
            return
        self._writer.write(self._build_packet(_PacketType.REMOTE_LUA_EXEC, code.encode("utf-8")))
        await asyncio.wait_for(self._writer.drain(), timeout=15)

    async def _read_exactly(self, count: int, timeout: Optional[float] = 15) -> bytes:
        """
        Read exactly `count` bytes. A plain read() may return fewer when the data
        arrives in pieces, which would garble the packet.
        """
        if self._reader is None:
            raise OSError("Not connected")
        try:
            return await asyncio.wait_for(self._reader.readexactly(count), timeout=timeout)
        except asyncio.IncompleteReadError as exc:
            raise OSError("Connection closed") from exc

    async def _read_response(self, timeout: Optional[float] = None) -> Optional[bytes]:
        if self._reader is None:
            return None
        # By default no timeout on the packet-type byte: the game may be silent for long stretches
        # between events (room transitions, item pickups). The keep-alive loop notices a dead game.
        raw = await self._read_exactly(1, timeout=timeout)
        self._last_received = time.monotonic()
        self._pinged_at = None
        return await self._parse_packet(raw[0])

    async def _parse_packet(self, ptype: int) -> Optional[bytes]:
        reader = self._reader
        if reader is None:
            return None

        if ptype == _PacketType.MALFORMED:
            details = await self._read_exactly(9)
            self.logger.error("Game reported malformed packet: %r", details)
            raise _DreadGameException("Malformed packet")

        elif ptype == _PacketType.HANDSHAKE:
            await self._check_header()
            self._request_number = (self._request_number + 1) % 256
            return None

        elif ptype == _PacketType.REMOTE_LUA_EXEC:
            await self._check_header()
            self._request_number = (self._request_number + 1) % 256
            meta = await self._read_exactly(4)
            is_success = bool(meta[0])
            length = struct.unpack("<l", meta[1:4] + b"\x00")[0]
            data = await self._read_exactly(length)
            if not is_success:
                raise _DreadGameException(f"Lua error: {data.decode('utf-8', errors='replace')}")
            return data

        else:
            # Data packets: 4-byte LE length prefix then payload
            hdr = await self._read_exactly(4)
            length = struct.unpack("<l", hdr)[0]
            data = await self._read_exactly(length)

            if ptype == _PacketType.NEW_INVENTORY and self.on_inventory:
                self.on_inventory(data.decode("utf-8"))
            elif ptype == _PacketType.COLLECTED_INDICES and self.on_collected_indices:
                self.on_collected_indices(data)
            elif ptype == _PacketType.RECEIVED_PICKUPS and self.on_received_pickups:
                self.on_received_pickups(data.decode("utf-8"))
            elif ptype == _PacketType.GAME_STATE and self.on_game_state:
                self.on_game_state(data.decode("utf-8"))
            elif ptype == _PacketType.LOG_MESSAGE:
                self.logger.debug("[Game] %s", data.decode("utf-8", errors="replace"))
            return data

    async def _check_header(self) -> None:
        if self._reader is None:
            return
        received = await self._read_exactly(1)
        if received[0] != self._request_number:
            raise _DreadGameException(
                f"Request number mismatch: expected {self._request_number}, got {received[0]}"
            )

    async def _send_bootstrap(self) -> None:
        current = ""
        for chunk in BOOTSTRAP_CHUNKS:
            if current and len(current) + len(chunk) + 1 > self._buffer_size:
                await self._run_lua(current)
                await self._read_response(timeout=_CONNECT_TIMEOUT)
                current = ""
            if current:
                current += ";"
            current += chunk
        if current:
            await self._run_lua(current)
            await self._read_response(timeout=_CONNECT_TIMEOUT)

    async def _keepalive_loop(self) -> None:
        while self.is_connected():
            try:
                await asyncio.sleep(_KEEP_ALIVE_INTERVAL)
                if self._writer:
                    self._writer.write(self._build_packet(_PacketType.KEEP_ALIVE, None))
                    await asyncio.wait_for(self._writer.drain(), timeout=15)
                silent = time.monotonic() - self._last_received
                if self._pinged_at is None and silent > _PING_AFTER:
                    self._pinged_at = time.monotonic()
                    await self._run_lua("RL.GetGameStateAndSend()")   # answered with the game state
                elif self._pinged_at is not None and time.monotonic() - self._pinged_at > _SILENCE_LIMIT:
                    self.logger.warning("The game stopped answering (it was probably restarted); reconnecting.")
                    self.disconnect()
                    return
            except asyncio.CancelledError:
                return
            except Exception as exc:
                self.logger.warning("Keep-alive failed: %s: %s", type(exc).__name__, exc)
                self.disconnect()
                return

    async def _read_loop(self) -> None:
        while self.is_connected():
            try:
                await self._read_response()
            except asyncio.CancelledError:
                return
            except Exception as exc:
                self.logger.warning("Connection lost: %s: %s", type(exc).__name__, exc)
                self.disconnect()
                return

    async def kill_player(self) -> None:
        """Kill Samus for a received DeathLink (waits in-game until she is controllable)."""
        await self._run_lua("RL.KillPlayer()")

    async def send_receive_pickup(
        self,
        item_name: str,
        sender_name: Optional[str],
        stages: List[List[Tuple[str, int]]],
        received_index: int,
        inventory_index: int,
    ) -> None:
        """Send RL.ReceivePickup to give the player an item (sender_name None = our own item)."""
        if sender_name is None:
            message = ""        # the pickup already showed Dread's message; deliver silently
        else:
            message = f"Received {item_name} from {sender_name}."
        lua = _make_receive_pickup_lua(message, stages, received_index, inventory_index)
        self.logger.debug("Sending pickup %d: %s", received_index, message)
        await self._run_lua(lua)


# ---------------------------------------------------------------------------
# Archipelago context
# ---------------------------------------------------------------------------

class MetroidDreadContext(CommonContext):
    """Archipelago CommonContext subclass for Metroid Dread."""

    game = "Metroid Dread"
    # Receive items from other worlds and our own, but not the starting
    # inventory: the patcher already bakes that into the game's starting items.
    items_handling = 0b011

    def __init__(self, server_address: str, password: str, game_ip: str, game_port: int = _GAME_PORT) -> None:
        super().__init__(server_address, password)
        self.game_interface = DreadGameInterface(logger, game_port)
        self.game_ip = game_ip

        # Game state from socket callbacks
        self.received_pickups: Optional[int] = None   # game's pickup counter
        self.inventory_index: Optional[int] = None    # game's inventory index
        self.checked_pickup_indices: Set[int] = set() # pickup_index values game reported
        self.sent_location_ids: Set[int] = set()      # already sent to AP server
        self.in_game: bool = False                    # True when in an actual game scenario
        self.game_beaten: bool = False
        self.game_death_count: Optional[int] = None   # RL.DeathCount last reported by the game
        self.current_scenario: Optional[str] = None   # last scenario/mode reported, for logging
        self.game_state_known = False                 # first pickup report after connecting seen
        self.last_offered_item: Optional[int] = None  # items_received index last offered, for logging

        # Set up game interface callbacks
        self.game_interface.on_inventory = self._on_inventory
        self.game_interface.on_collected_indices = self._on_collected_indices
        self.game_interface.on_received_pickups = self._on_received_pickups
        self.game_interface.on_game_state = self._on_game_state
        self.game_interface.on_disconnected = self._on_game_disconnected

        self._item_send_lock = asyncio.Lock()
        self._sync_task: Optional[asyncio.Task] = None
        self._background_tasks: Set[asyncio.Task] = set()

        self.patch: Optional[Dict[str, Any]] = None   # contents of the opened .apdr
        self.logic = None   # tracker.DreadLogic for this slot, built on connecting

    # ── Patch file ───────────────────────────────────────────────────────────

    def load_patch_file(self, path: str) -> Optional[str]:
        """
        Open a .apdr: its player name becomes the slot name, so there is no
        prompt. Returns the server address stored in it (set when the file was
        downloaded from an Archipelago room page), or None.
        """
        patch = read_patch_file(path)
        self.patch = patch
        self.auth = self.username = patch["player_name"]
        self.game_interface.expected_uuid = patch.get("layout_uuid")
        if self.game_interface.is_connected() and self.game_interface.game_uuid != patch.get("layout_uuid"):
            self.game_interface.disconnect()          # it's running another seed: re-check
        logger.info("Opened patch for %s (seed %s).", patch["player_name"], patch["seed"])
        if self.ui and self.ui.patch_tab:
            self.ui.patch_tab.refresh()
        self.update_trackers()
        return read_patch_manifest(path).get("server") or None

    def open_patch_dialog(self) -> None:
        """The GUI's "Open .apdr" button: load a patch file and connect if it names a server."""
        if self.server and self.server.socket and not self.server.socket.closed:
            logger.info("Disconnect before opening another patch file.")
            return
        path = open_filename("Open Metroid Dread patch", (("Metroid Dread patch", (".apdr",)),))
        if not path:
            return
        try:
            server = self.load_patch_file(path)
        except Exception as exc:
            logger.error("Could not read %s: %s: %s", path, type(exc).__name__, exc)
            return
        if server:
            if self.ui:
                self.ui.server_connect_bar.text = server
            async_start(self.connect(server), name="connecting")
        else:
            logger.info("Enter the server address and press Connect.")

    def _spawn(self, coro: Any) -> None:
        """
        Run a coroutine in the background. asyncio only keeps weak references to
        tasks, so hold one until it finishes, and log errors instead of losing them.
        """
        task = asyncio.create_task(coro)
        self._background_tasks.add(task)

        def done(t: asyncio.Task) -> None:
            self._background_tasks.discard(t)
            if not t.cancelled() and t.exception() is not None:
                logger.error("Background task failed: %r", t.exception(), exc_info=t.exception())

        task.add_done_callback(done)

    # ── Game callbacks ───────────────────────────────────────────────────────

    def _on_inventory(self, json_str: str) -> None:
        try:
            data = json.loads(json_str)
            self.inventory_index = int(data["index"])
        except Exception as exc:
            logger.warning("Failed to parse inventory JSON: %s", exc)

    def _on_collected_indices(self, data: bytes) -> None:
        prefix = b"locations:"
        if not data.startswith(prefix):
            logger.warning("Unexpected locations data: %r", data[:20])
            return

        bitfield = data[len(prefix):]
        pickup_index = 0
        newly_found = []
        for byte in bitfield:
            for bit in range(8):
                if byte & (1 << bit) and pickup_index not in self.checked_pickup_indices:
                    self.checked_pickup_indices.add(pickup_index)
                    newly_found.append(pickup_index)
                pickup_index += 1

        # The game reports every collected pickup each time; only log new ones.
        if newly_found and self.game_state_known:
            for index in newly_found:
                logger.info("Found: %s", _location_name(index))
            if not self.server or not self.slot:
                logger.info("Not connected to the server yet; these checks will be sent once connected.")
        self.game_state_known = True

        # Send new checks to the AP server
        self._spawn(self._send_new_location_checks())

    def _on_received_pickups(self, count_str: str) -> None:
        try:
            self.received_pickups = int(count_str)
        except ValueError:
            return
        # Game is ready to receive more items — try to send the next one
        self._spawn(self._try_send_next_item())

    def _on_game_state(self, state_str: str) -> None:
        parts = state_str.split(";")
        scenario = parts[0]
        has_beaten = len(parts) > 1 and parts[1] == "true"
        if len(parts) > 2 and parts[2].isdigit():
            self._on_death_count(int(parts[2]))

        self.in_game = (scenario not in ("MAINMENU", "BOOT", "PRELOAD"))
        if scenario != self.current_scenario:
            self.current_scenario = scenario
            logger.info("Game: %s", _SCENARIO_NAMES.get(scenario, scenario))

        if has_beaten and not self.game_beaten:
            self.game_beaten = True
            self._spawn(self._send_goal_complete())

        if scenario == "MAINMENU":
            self._reset_game_state()

    def _on_death_count(self, count: int) -> None:
        # The first report after (re)connecting only sets the baseline; a lower
        # count means the game restarted and the Lua state was reset.
        previous = self.game_death_count
        self.game_death_count = count
        if previous is None or count <= previous:
            return
        if "DeathLink" in self.tags:
            player = self.player_names.get(self.slot, "Samus") if self.slot else "Samus"
            self._spawn(self.send_death(f"{player} died in Metroid Dread."))

    def _on_game_disconnected(self) -> None:
        logger.info("Game disconnected")
        self._reset_game_state()

    def _reset_game_state(self) -> None:
        self.received_pickups = None
        self.inventory_index = None
        self.in_game = False
        self.game_death_count = None
        self.game_state_known = False
        self.last_offered_item = None

    # ── AP server messages ───────────────────────────────────────────────────

    def on_package(self, cmd: str, args: Dict[str, Any]) -> None:
        if cmd == "Connected":
            self.slot_data = args.get("slot_data", {})
            starting_missiles = self.slot_data.get("starting_missiles", 15)
            ITEM_PROGRESSION["Missiles"] = [("ITEM_WEAPON_MISSILE_MAX", starting_missiles)]
            logger.info("Connected to server. Starting missiles: %d", starting_missiles)
            try:
                from tracker import DreadLogic
                self.logic = DreadLogic(self.slot_data)
            except Exception:
                self.logic = None
                logger.exception("Could not load the logic for the location tracker")
            self.update_trackers()
            self._spawn(self.update_death_link(bool(self.slot_data.get("death_link", False))))
            # Resync any locations already collected before server connection
            self._spawn(self._send_new_location_checks())

        elif cmd == "ReceivedItems":
            self._spawn(self._try_send_next_item())
            self.update_trackers()

        elif cmd == "RoomUpdate":
            self.update_trackers()

    # ── Trackers ─────────────────────────────────────────────────────────────

    def starting_items(self) -> List[str]:
        """Items the game starts with: the server never sends these to the client."""
        if "starting_items" in self.slot_data:
            return list(self.slot_data["starting_items"])
        if self.patch:   # seeds generated before slot_data carried them
            return list(self.patch.get("precollected_item_names", []))
        return ["Missiles", "Slide"]

    def tracker_state(self):
        """What the tracker tabs show, or None when not connected."""
        if not self.slot:
            return None
        from tracker import TrackerState
        from worlds.metroid_dread.Items import ITEM_TABLE

        item_names = {data.code: name for name, data in ITEM_TABLE.items() if data.code is not None}
        received = [item_names[item.item] for item in self.items_received if item.item in item_names]
        return TrackerState(self.slot_data, self.starting_items(), received, self.checked_locations,
                            self.checked_locations | self.missing_locations, self.logic)

    def update_trackers(self) -> None:
        if self.ui:
            self.ui.update_trackers()

    def on_deathlink(self, data: Dict[str, Any]) -> None:
        super().on_deathlink(data)
        if self.game_interface.is_connected():
            self._spawn(self.game_interface.kill_player())
        else:
            logger.info("DeathLink: game not connected, death not applied")

    async def server_auth(self, password_requested: bool = False) -> None:
        if password_requested and not self.password:
            await super().server_auth(password_requested)
        await self.get_username()
        await self.send_connect()

    def run_gui(self) -> None:
        from kvui import GameManager

        from kivy.metrics import dp
        from kivymd.uix.button import MDButton, MDButtonText
        from kivy.clock import Clock
        from options_tab import OptionsTab
        from patch_tab import PatchTab
        from tracker_tabs import ItemsTab, LocationsTab, StationsTab

        class MetroidDreadManager(GameManager):
            logging_pairs = [("Client", "Archipelago")]
            base_title = "Archipelago Metroid Dread Client"

            def build(self):
                container = super().build()
                # Styled like Archipelago's Connect button next to it.
                open_button = MDButton(MDButtonText(text="Open .apdr"), style="filled", size=(dp(120), dp(70)),
                                       size_hint_x=None, size_hint_y=None, radius=5, pos_hint={"center_y": 0.55})
                open_button.height = self.server_connect_bar.height
                open_button.bind(on_press=lambda _: self.ctx.open_patch_dialog())
                self.connect_layout.add_widget(open_button)

                self.tracker_tabs = [tab for tab in (self._add_tab("Items", ItemsTab, self.ctx),
                                                     self._add_tab("Locations", LocationsTab, self.ctx),
                                                     self._add_tab("Stations", StationsTab, self.ctx)) if tab]
                self.options_tab = self._add_tab("Options", OptionsTab)
                self.patch_tab = self._add_tab("Patch", PatchTab, self.ctx)
                # Several updates can arrive together; redraw the trackers once per frame at most.
                self._tracker_trigger = Clock.create_trigger(lambda _: self._refresh_trackers())
                self._tracker_trigger()
                return container

            def update_trackers(self):
                trigger = getattr(self, "_tracker_trigger", None)   # None until the window is built
                if trigger:
                    trigger()

            def _refresh_trackers(self):
                try:
                    state = self.ctx.tracker_state()
                    for tab in self.tracker_tabs:
                        tab.refresh(state)
                except Exception:
                    logger.exception("Could not update the trackers")

            def _add_tab(self, title, tab_class, *args):
                # An error while building the window would otherwise stop the app without a word.
                try:
                    tab = tab_class(*args)
                except Exception:
                    logger.exception("Could not create the %s tab", title)
                    return None
                self.add_client_tab(title, tab)
                return tab

        self.ui = MetroidDreadManager(self)
        self.ui_task = asyncio.create_task(self.ui.async_run(), name="UI")

    # ── AP item/location helpers ─────────────────────────────────────────────

    async def _send_new_location_checks(self) -> None:
        """Report any newly checked locations to the AP server."""
        if not self.server or not self.slot:
            return

        new_ids = set()
        for pickup_index in self.checked_pickup_indices:
            ap_id = pickup_index_to_ap_id(pickup_index)
            if ap_id not in self.sent_location_ids and ap_id in self.missing_locations:
                new_ids.add(ap_id)

        if new_ids:
            self.sent_location_ids.update(new_ids)
            await self.send_msgs([{"cmd": "LocationChecks", "locations": list(new_ids)}])
            logger.info("Sent %d location check(s) to the server", len(new_ids))

    async def _send_goal_complete(self) -> None:
        if self.server and self.slot:
            await self.send_msgs([{"cmd": "StatusUpdate", "status": ClientStatus.CLIENT_GOAL}])
            logger.info("Goal complete!")

    async def _try_send_next_item(self) -> None:
        """Send the next pending item to the game if conditions are met."""
        async with self._item_send_lock:
            if not self.game_interface.is_connected():
                return
            if not self.in_game:
                return
            if self.received_pickups is None or self.inventory_index is None:
                return
            if not self.items_received:
                return

            num_received = self.received_pickups
            if num_received >= len(self.items_received):
                return  # game already has all items

            network_item = self.items_received[num_received]
            item_name = self.item_names.lookup_in_game(network_item.item)
            sender_name = self.player_names.get(network_item.player, f"Player{network_item.player}")
            stages = _progression_stages(item_name, getattr(self, "slot_data", None) or {})

            unknown = stages is None
            if unknown:
                # Deliver a harmless placeholder rather than stalling every later
                # item behind this one; the game still counts it as received.
                logger.warning("No Metroid Dread item defined for %r (id=%d); delivering a placeholder",
                               item_name, network_item.item)
                stages = [[("ITEM_NONE", 0)]]

            if num_received != self.last_offered_item:   # the same item is re-offered until the game confirms
                self.last_offered_item = num_received
                logger.info("Giving %s (from %s) to Samus [%d/%d]",
                            item_name, sender_name, num_received + 1, len(self.items_received))
            try:
                await self.game_interface.send_receive_pickup(
                    item_name=item_name,
                    # Our own item: the pickup already showed its message, so deliver
                    # silently. Placeholders always get a popup so the player knows.
                    sender_name=None if network_item.player == self.slot and not unknown else sender_name,
                    stages=stages,
                    received_index=num_received,
                    inventory_index=self.inventory_index,
                )
            except Exception as exc:
                logger.warning("Failed to send item to game: %s", exc)

    # ── Main sync task ───────────────────────────────────────────────────────

    async def game_sync_task(self) -> None:
        target = f"{self.game_ip}:{self.game_interface.port}"
        last_error = None
        while not self.exit_event.is_set():
            if not self.game_interface.is_connected():
                error = await self.game_interface.connect(self.game_ip)
                if error:
                    # Say it once, not every few seconds while the game isn't running.
                    if error != last_error and error.endswith(_SEED_MISMATCH):
                        mods = Utils.persistent_load().get("metroid_dread", {}).get("mods_dir")
                        logger.warning(
                            "Metroid Dread is running a different seed than the opened .apdr (%s's), so the "
                            "client won't sync with it. Patch the game with this .apdr and start it again%s. "
                            "If you already did, the emulator is loading the mod from another folder.",
                            self.patch["player_name"] if self.patch else "?",
                            f" (the client last patched into {mods})" if mods else "")
                        last_error = error
                    elif error != last_error:
                        logger.info("Waiting for Metroid Dread at %s (%s). Start the game with the mod "
                                    "enabled; the client keeps trying.", target, error)
                        last_error = error
                    await asyncio.sleep(_RECONNECT_DELAY)
                else:
                    last_error = None
            else:
                await asyncio.sleep(1.0)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def launch() -> None:
    Utils.init_logging("MetroidDreadClient")

    async def main() -> None:
        parser = get_base_parser()
        parser.add_argument(
            "--game-ip", default="127.0.0.1",
            help="IP address of the Switch running Dread (default: 127.0.0.1)"
        )
        parser.add_argument(
            "--game-port", type=int, default=_GAME_PORT,
            help=f"Port of the game's network mod (default: {_GAME_PORT}; only change for testing)"
        )
        parser.add_argument(
            "--archipelago", default=None, metavar="PATH",
            help="Path to an Archipelago installation (overrides AP_PATH env var)"
        )
        parser.add_argument(
            "url", nargs="?",
            help="A .apdr patch file, a server to connect to (host:port), or an archipelago://host:port link"
        )
        args = parser.parse_args()
        patch_path = None
        if args.url:
            if args.url.lower().endswith(".apdr"):
                patch_path = args.url
            elif args.url.startswith("archipelago://"):
                args = handle_url_arg(args, parser=parser)
            elif not args.connect:
                args.connect = args.url

        ctx = MetroidDreadContext(args.connect, args.password, args.game_ip, args.game_port)
        if patch_path:
            try:
                server = ctx.load_patch_file(patch_path)
            except Exception as exc:
                logger.error("Could not read %s: %s: %s", patch_path, type(exc).__name__, exc)
            else:
                if server and not ctx.server_address:
                    ctx.server_address = server
        ctx.server_task = asyncio.create_task(server_loop(ctx), name="ServerLoop")

        if gui_enabled:
            ctx.run_gui()
        ctx.run_cli()

        ctx._sync_task = asyncio.create_task(ctx.game_sync_task(), name="GameSync")
        _install_ctrl_c_handler(ctx, asyncio.get_running_loop())

        # Closing the window, /exit and Ctrl+C all end up here.
        await ctx.exit_event.wait()
        logger.info("Closing the client...")
        # Stop talking to the game first, so it sees a clean disconnect.
        if ctx._sync_task:
            ctx._sync_task.cancel()
        ctx.game_interface.disconnect()
        ctx.server_address = None
        await ctx.shutdown()

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Force quit.")


def _install_ctrl_c_handler(ctx: MetroidDreadContext, loop: asyncio.AbstractEventLoop) -> None:
    """
    Make Ctrl+C close the client like /exit does. Python's default instead
    cancels every task at once, and the GUI survives that, so the process
    hangs. A second Ctrl+C still force-quits.
    """
    import signal

    def request_exit() -> None:
        logger.info("Ctrl+C pressed; closing (press it again to force quit).")
        if ctx.ui:
            ctx.ui.stop()
        ctx.exit_event.set()

    def on_sigint(signum: int, frame: Any) -> None:
        if ctx.exit_event.is_set():
            signal.signal(signal.SIGINT, signal.default_int_handler)
            raise KeyboardInterrupt
        loop.call_soon_threadsafe(request_exit)

    signal.signal(signal.SIGINT, on_sigint)


if __name__ == "__main__":
    launch()
