# Metroid Dread Setup Guide

## Required Software

- [Archipelago](https://github.com/ArchipelagoMW/Archipelago/releases/latest) 0.6.7 or newer.
- The `metroid_dread.apworld` file and the Metroid Dread tools from this project's releases page (or a source clone).
- Python 3.10 or newer (3.11+ recommended), with
  [open-dread-rando](https://github.com/randovania/open-dread-rando) 2.20.1: `pip install open-dread-rando==2.20.1`.
  It is the patcher that builds the game mod.
- A legally obtained copy of Metroid Dread, with its RomFS extracted.
- [Ryujinx](https://ryujinx.app) (or a compatible emulator such as Eden). A modded Switch may work, but is untested.

## Installing the world

Double-click `metroid_dread.apworld`, or copy it into the `custom_worlds` folder of your Archipelago installation,
then restart Archipelago. Keep the file name exactly `metroid_dread.apworld`.

Whoever generates the multiworld needs the world installed. The Metroid Dread player needs the tools as well.

## Extracting the RomFS

In Ryujinx, right-click Metroid Dread and choose **Extract Data → RomFS**. The result is a folder containing
subfolders such as `actors`, `gui` and `maps`. You only need to do this once.

## Create a Config (.yaml) File

### What is a config file and why do I need one?

See the guide on setting up a basic YAML at the Archipelago setup guide:
[Basic Multiworld Setup Guide](/tutorial/Archipelago/setup/en)

### Where do I get a config file?

The [Player Options page](/games/Metroid%20Dread/player-options) lets you choose your options and export a config
file. You can also generate a template from the Archipelago Launcher (**Generate Template Options**), or use the
Metroid Dread launcher's **Save YAML** button.

The options are:

| Option | Description |
|---|---|
| Starting Missiles | Missiles Samus starts with, 1–30 (default 15). |
| Energy Per Tank | Energy gained per Energy Tank (default 100). Samus starts with this value minus 1. |
| Required Metroid DNA | Metroid DNA needed to reach Raven Beak, 0–12 (default 0). |
| Shuffle Pulse Radar / Phantom Cloak / Screw Attack | Shuffle the item, or start with it (all shuffled by default). |
| Death Link | Share deaths with the other Death Link players. |

## Generating a game

Generate as with any Archipelago game. The output zip contains a patch file, `AP_<seed>_P<slot>_<your name>.apdr`,
for each Metroid Dread player; it is needed to patch the game.

If the game is hosted on the Archipelago website, download your `.apdr` from the room page. Otherwise, the host sends
it to you from the output zip.

## Patching the game

Every seed needs its own patch. The patch writes the mod to your emulator's mods folder as `DreadRandovania`, together
with the network mod the client uses to talk to the game.

- **Metroid Dread Client app:** click **Open .apdr** and choose your patch file, then on the **Patch** tab choose
  the game files (RomFS) and mods folders once and click **Patch game**.
- **Launcher:** set **romfs Path** and **Mods Output Folder** under **Game Settings**, then click **Patch Game…** and
  choose the `.apdr` file.
- **Command line:**
  `python tools/MetroidDreadPatcher.py AP_<seed>_<name>.apdr --romfs <romfs folder> --mods-dir <mods folder>`

The Ryujinx mods folder for Metroid Dread is `%APPDATA%\Ryujinx\mods\contents\010093801237c000` (for a portable
install, `<ryujinx>\portable\mods\contents\010093801237c000`). Patching takes a few seconds.

Each patch replaces the previous `DreadRandovania` mod. Make sure no other Metroid Dread randomizer mod is enabled.

## Connecting to the server

1. Start Metroid Dread with the mod enabled and begin a new save file.
2. Start the Metroid Dread client: **Start Client** in the launcher, or
   `python tools/MetroidDreadClient.py <server address>`.
3. Connect to the server (for example `/connect archipelago.gg:38281`) and enter your slot name when asked.

The client finds the game on your own computer by default. If the game runs on another machine, start the client with
`--game-ip <that machine's IP>`.

Keep the client open while you play. If it closes, the game shows **Disconnected!**; reopen the client and connect
again, and any items you missed are delivered.

## Things to know

- Your progress is saved on the Archipelago server. For a fresh start, use a new seed.
- Reloading a checkpoint can bring back pickups you already collected, and the client gives you items again that the
  reload took away. This is expected, and the same as in Randovania.
- Stuck? Every Save Station can warp you back to where the game started.
