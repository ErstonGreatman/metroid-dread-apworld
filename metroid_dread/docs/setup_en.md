# Metroid Dread Setup Guide

## Required Software

For the Metroid Dread player:

- The Metroid Dread Client, from this project's releases page, for Windows, macOS or Linux. It needs no Python or
  Archipelago installation.
- A legally obtained copy of Metroid Dread, with its RomFS extracted.
- [Ryujinx](https://ryujinx.app) (or a compatible emulator such as Eden). A modded Switch may work, but is untested.

For whoever generates the multiworld:

- [Archipelago](https://github.com/ArchipelagoMW/Archipelago/releases/latest) 0.6.7 or newer.
- The `metroid_dread.apworld` file from this project's releases page. The game files are not needed.

## Installing the world

Double-click `metroid_dread.apworld`, or copy it into the `custom_worlds` folder of your Archipelago installation,
then restart Archipelago. Keep the file name exactly `metroid_dread.apworld`.

## Extracting the RomFS

In Ryujinx, right-click Metroid Dread and choose **Extract Data → RomFS**. The result is a folder containing
subfolders such as `packs` and `system`. You only need to do this once.

## Create a Config (.yaml) File

### What is a config file and why do I need one?

See the guide on setting up a basic YAML at the Archipelago setup guide:
[Basic Multiworld Setup Guide](/tutorial/Archipelago/setup/en)

### Where do I get a config file?

On the Metroid Dread Client's **Options** tab, enter your player name, choose your options and click **Save YAML**.
The options are grouped into categories like Randovania's (Trick Level, Generation, Hints, Location Pool, Goal, Pickup Pool, Transporters, Starting Area, Door Locks, Energy, Other, Lights).
Its **Preset** menu fills everything in at once: **Everything shuffled** (the defaults), **Prototype E.M.M.I.
Skip** or **Randovania Starter** (Randovania's own starter settings). The Player Options page offers the same presets. **Manage preset** saves, describes, shares and imports
your own presets. It also exports and imports Randovania 11.0.0's `.rdvpreset` files: the settings Randovania has that these options don't (such as April Fools hints) are listed when importing, and an export changes what Randovania doesn't allow (such as progressive items as starting items) and says so.
The [Player Options page](/games/Metroid%20Dread/player-options) and the Archipelago Launcher's
**Generate Template Options** make one too.

The options are:

| Option | Description |
|---|---|
| Damage Strictness | How much energy the logic expects you to need for damage, as in Randovania: Strict (1×), Medium (1.5×, the default) or Lenient (2×). |
| Major/Minor Split | Your upgrades and Energy Tanks are placed at your major locations (where the original game has an upgrade, Energy Tank or Missile+ Tank), in your own world. Off by default. |
| Allow Highly Dangerous Logic | **Can make the game unbeatable for the whole multiworld.** Allows Randovania's highly dangerous routes, some of which let you trigger events early that close routes the logic still counts on. Off by default. |
| Starting Missiles | Missiles Samus starts with, 1–30 (default 15). |
| Immediate Energy Part | Each Energy Part raises maximum energy by a quarter tank right away (default on). Off: only every 4 parts count, as in the original game. |
| Energy Per Tank | Energy gained per Energy Tank, 25–999 (default 100). Samus starts with this value minus 1. Only with Immediate Energy Part; otherwise 100. |
| Constant Heat / Cold / Lava Damage | Heated rooms, cold rooms and lava deal a fixed damage per second, 0–1000 (default on, 20), instead of the game's damage that scales up over time. The logic scales the heat, cold and lava runs it expects (only with tricks such as Suitless) with it; off, it never expects one. |
| Required Metroid DNA | Metroid DNA needed to reach Raven Beak, 0–12 (default 0). |
| Prefer E.M.M.I. / Prefer Major Bosses | Metroid DNA is placed at the six E.M.M.I. and/or the six major bosses, in your own world, like Randovania (both on by default). At most 6 DNA per preference; both off shuffles DNA anywhere. |
| Enable Random Hints | Navigation Stations tell where important items are (default on). Off: they only tell jokes. |
| Upgrades (Pickup Pool) | Each of the 23 upgrades is **Shuffled** (the default), **Starting**, **Vanilla** (where the original game has it, in your world) or **Excluded** (left out; pickups only it reaches only hold filler), e.g. `pickup_pulse_radar: starting`. The old `shuffle_pulse_radar` / `shuffle_phantom_cloak` / `shuffle_screw_attack` still work. |
| Progressive Items | Progressive Beam (Wide → Plasma → Wave), Charge Beam (Charge → Diffusion), Missile (Super → Ice), Suit (Varia → Gravity), Bomb (Bomb → Cross Bomb) and Spin (Spin Boost → Space Jump), as in Randovania. Off by default. |
| Pickup Model Style | What a pickup shows of what it holds, as in Randovania: **All Visible** (the default: its real model, name and message; other games' items are an item sphere), **Hide Model**, **Hide Model and Scan** or **Hide All**. **Pickup Model Data Source** sets the stand-in: **Nothing** (an item sphere) or **Random Pickup**. |
| Expansions | As in Randovania: Missile Tanks (2 Missiles each, 75 pickups), Missile+ Tanks (10, 11), Power Bomb Tanks (1, 13), the Power Bombs that come with Power Bomb (2), the Flash Shift Upgrades that come with Flash Shift (2) and as expansions (none by default; they need Flash Shift to work unless **Requires the main item** is off, when each also gives Flash Shift), Speed Booster Upgrades (none by default), and starting/shuffled Energy Tanks (0/8) and Parts (0/16). Locations left over hold **Nothing**; if the pool is over 149, Missile Tanks are left out to fit. |
| Random Starting Pickups | As in Randovania: the first value is how many random shuffled upgrades Samus always starts with; more, up to the second, are added only if the starting area needs them. |
| Transporters | Where the elevators and shuttles lead, as on Randovania's Transporters page: Original connections (default), Two-way between regions, Two-way unchecked, One-way with cycles or One-way with replacement, for the pairs in Transporters to randomize (all by default). Teleportals stay. A wiring that leaves the game unbeatable is tried again. |
| Starting Area | Where the game starts, chosen at random from a list, as on Randovania's Starting Area page (default: Artaria - Intro Room). Places that can't work are skipped; starting deep in the game usually needs a higher Maximum Random Starting Pickups. |
| Door Locks | As on Randovania's Door Locks page: **Unmodified** (the default), **Individually** (each door gets, after the items are placed, a lock you can open by the time you can reach it; Randovania only allows this outside multiworlds) or **By Type** (every door with one lock gets another lock), for the locks in Doors to Change, picked from Change Doors To. By Type to Access Permanently Closed can make the game unbeatable; generation then tries again. |
| Other | As on Randovania's Other page: remove the Grapple Blocks in Hanubia - Ferenia Shortcut (on), remove the Grapple and Wave locks in the path to Itorash (on), alternate Raven Beak damage resistance (off), start with the X already released (off), Power Bomb Limitations (on: Power Bombs don't open Charge Beam doors or destroy Enkies) and skip item acquisition popups (off). The logic follows each. |
| Lights | Per region, remove every light source (`disable_lights_artaria: true`, ...), as on Randovania's Lights page. Cosmetic. |
| Death Link | Share deaths with the other Death Link players. |
| Tricks | Each of Randovania's 26 tricks, Disabled (the default) up to the levels it has, on the client's **Trick Level** tab or e.g. `trick_wall_jump: intermediate` in a YAML. The logic may then require it up to that level. |
| Pickups | Each pickup is **Shuffled** or **Shuffled (no progression)**: the latter only ever holds filler, for example to keep a skip safe. In a YAML, list those pickups under `exclude_locations`. |

When Door Locks, Transporters or Starting Area aren't the original ones, the logic is a little stricter than
Randovania's. A few routes are only open until something happens, such as a grapple box being pulled, and a changed
layout can make you trigger it before you get there. The logic only counts such a route when you can reach it
before any of those things happen. A few more pickups may then only hold filler.

## Generating a game

Generate as with any Archipelago game. The output zip contains a patch file, `AP_<seed>_P<slot>_<your name>.apdr`,
for each Metroid Dread player; it is needed to patch the game.

If the game is hosted on the Archipelago website, download your `.apdr` from the room page. Otherwise, the host sends
it to you from the output zip.

## Patching the game

Every seed needs its own patch. In the Metroid Dread Client, click **Open .apdr** and choose your patch file. On the
**Patch** tab, choose the game files (RomFS) and mods folders once, then click **Patch game**. It takes a few seconds.

The mod is written to your emulator's mods folder as `DreadRandovania`, together with the network mod the client
uses to talk to the game. The client fills in Ryujinx's standard mods folder for your system:

- Windows: `%APPDATA%\Ryujinx\mods\contents\010093801237c000`
- macOS: `~/Library/Application Support/Ryujinx/mods/contents/010093801237c000`
- Linux: `~/.config/Ryujinx/mods/contents/010093801237c000`
- Portable Ryujinx: `<ryujinx>/portable/mods/contents/010093801237c000`

Each patch replaces the previous `DreadRandovania` mod. Make sure no other Metroid Dread randomizer mod is enabled.

From a source checkout, the command line does the same:
`python tools/MetroidDreadPatcher.py <patch.apdr> --romfs <romfs folder> --mods-dir <mods folder>`

## Connecting to the server

1. Start Metroid Dread with the mod enabled and begin a new save file.
2. In the Metroid Dread Client, with your `.apdr` opened: if it came from a room page, the client connects by itself.
   Otherwise, enter the server address (for example `archipelago.gg:38281`) at the top and click **Connect**.

The client finds the game on your own computer by itself. If the game runs on another machine, start the client
with `--game-ip <that machine's IP>`.

Keep the client open while you play. If it closes, the game shows **Disconnected!**; reopen the client and connect
again, and any items you missed are delivered.

## Things to know

- The client tracks your game: the **Items** tab shows your upgrades, expansions and Metroid DNA, the **Locations**
  tab lists what you can reach now in each area, and the **Stations** tab has the Navigation Station hints, each
  hidden until you choose to see it.
- Your progress is saved on the Archipelago server. For a fresh start, use a new seed.
- Reloading a checkpoint can bring back pickups you already collected, and the client gives you items again that the
  reload took away. This is expected, and the same as in Randovania.
- Stuck? Every Save Station can warp you back to where the game started.
- If the game shows **Disconnected!** after you restarted it, give the client half a minute: it notices the old
  connection has gone and connects again. If it still doesn't, close the emulator completely (not only the game)
  and start it again.
- If the client says the game is running a **different seed** than the opened `.apdr`, the game didn't load the
  patch you made: patch again with that `.apdr` (the mods folder must be the one your emulator uses; for a portable
  Ryujinx, `<ryujinx>/portable/mods/contents/010093801237c000`), start the game again, and begin a new save.

### Door locks

With **Door Locks** changed, doors can have locks the original game doesn't use, some with new shields (a Diffusion
Beam door's is a red bubble). What opens each:

| Lock | Opened by |
|---|---|
| Power Beam | any shot |
| Charge Beam | a charged shot (or a Power Bomb, with Power Bomb Limitations off) |
| Wide / Plasma / Wave Beam | a shot with that beam |
| Diffusion Beam | a charged shot with Diffusion Beam |
| Missile / Super / Ice / Storm Missile | that missile (Storm Missile: a full volley, 3 missiles) |
| Bomb / Cross Bomb / Power Bomb | that bomb, from Morph Ball |
| Grapple Beam | pulling it off with Grapple Beam |
| Access Permanently Closed | nothing: find another way around |
