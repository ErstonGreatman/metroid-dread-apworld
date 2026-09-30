# Metroid Dread — Archipelago World

An [Archipelago](https://archipelago.gg) multiworld implementation for **Metroid Dread** (Nintendo Switch).  
Items from Metroid Dread are shuffled into a multiworld pool and delivered in real time while you play via Ryujinx or a modded Switch.

---

## Requirements

| Requirement | Notes |
|---|---|
| [Archipelago](https://github.com/ArchipelagoMW/Archipelago) 0.6.7+ | Source clone or installed release — required for seed generation |
| Python 3.10+ | Required by Archipelago; 3.11 or newer recommended |
| [open-dread-rando](https://github.com/randovania/open-dread-rando) 2.20.1 | The patcher — `pip install open-dread-rando==2.20.1` |
| Metroid Dread romfs dump | Extracted from a legal copy of the game |
| Ryujinx (or modded Switch) | Emulator for running the patched game |

> **Note:** Even when using the pre-built launcher, Python and Archipelago must be installed — they are needed to generate seeds and patch the game.

---

## Quick Start — Pre-built Launcher

The easiest way to get started is to download the pre-built launcher from the [Releases](../../releases/latest) page.

### 1. Download and extract

Go to **Releases → latest** and download the zip for your platform:

| Platform | File |
|---|---|
| Windows | `MetroidDread-Windows.zip` |
| macOS | `MetroidDread-macOS.zip` |
| Linux | `MetroidDread-Linux.zip` |

Extract the zip to any folder you like.

### 2. Launch

**Windows** — double-click `MetroidDread.exe`

**macOS** — open a terminal in the extracted folder and run:
```bash
./MetroidDread
```
> If macOS blocks the app, go to **System Settings → Privacy & Security** and click **Open Anyway**.

**Linux** — open a terminal in the extracted folder and run:
```bash
chmod +x MetroidDread
./MetroidDread
```

### 3. Complete setup

Continue with the **[Setup](#setup)** section below to point the launcher at your Archipelago installation and romfs dump.

---

## Setup

These steps apply regardless of whether you use the pre-built launcher or run from source.

### 1. Point to Archipelago

The launcher needs to know where your Archipelago installation lives.  
Set this once as an environment variable, or enter it in the launcher each session.

**Windows (PowerShell)**
```powershell
$env:AP_PATH = "C:\path\to\Archipelago"
```

**Windows (persistent, via System Properties → Environment Variables)**  
Add `AP_PATH` = `C:\path\to\Archipelago`

**macOS / Linux**
```bash
export AP_PATH="/path/to/Archipelago"
```

Alternatively, set the path in **Game Settings → Archipelago Folder** in the launcher.

> **Don't have Archipelago yet?**  
> Clone it: `git clone https://github.com/ArchipelagoMW/Archipelago`  
> Then follow its own setup instructions (`pip install -r requirements.txt`).

---

### 2. Extract your romfs

You need the extracted `romfs` folder from a legal copy of Metroid Dread.  
In Ryujinx: right-click the game → **Extract Data → RomFS**.  
The result should be a folder containing subfolders like `actors/`, `gui/`, `maps/`, etc.

Set this path in **Game Settings → romfs Path** in the launcher.

---

### 3. Where the mod goes

**Patch Game** writes the mod into your emulator's mods folder for Metroid Dread, as
`DreadRandovania/`. It includes the exlaunch network mod the client talks to, which
open-dread-rando installs automatically, so there's nothing to copy by hand:

```
<mods folder>\DreadRandovania\
├── exefs\     <- exlaunch network mod + code patches
└── romfs\     <- the patched game files
```

| Emulator | Mods folder |
|---|---|
| Ryujinx | `%APPDATA%\Ryujinx\mods\contents\010093801237c000` (portable installs: `<ryujinx>\portable\mods\contents\010093801237c000`) |
| Eden | `%APPDATA%\eden\load\010093801237C000` |

Each patch replaces the previous `DreadRandovania` mod. Disable any other Dread randomizer
mods (for example an older Randovania export) so only one is active.

---

## Using the Launcher

```
[launcher] → Game Settings tab → fill in Player Name, options, and paths
           → Save YAML
           → Generate Seed
           → Patch Game…
           → Enable mod in Ryujinx → launch game
           → Start Client → connect to server
```

### Game Settings tab

| Field | Description |
|---|---|
| Player Name | Your in-game name for the multiworld |
| Starting Missiles | Missiles Samus starts with, 1–30 (default 15, as in Randovania) |
| Energy Per Tank | Energy gained per Energy Tank |
| Required DNA Count | Metroid DNA needed to reach the final boss (0 = no DNA goal) |
| Shuffle Pulse Radar | Shuffle into the pool; otherwise start with it |
| Shuffle Phantom Cloak | Shuffle into the pool; otherwise start with it |
| Shuffle Screw Attack | Shuffle into the pool |
| Death Link | Deaths are shared with all Death Link players |
| romfs Path | Path to your extracted Metroid Dread romfs folder |
| Archipelago Folder | Path to your Archipelago installation |
| Mods Output Folder | Your emulator's mods folder for Metroid Dread (see [Where the mod goes](#3-where-the-mod-goes)) |

### Button bar

| Button | Action |
|---|---|
| Save YAML | Save current settings as an Archipelago player YAML |
| Generate Seed | Save YAML and run generation — output lands in `output/` |
| Patch Game… | Select an `.apdr` file and write the romfs mod to your mods folder |
| Start Client | Connect to an Archipelago server |
| Package .apworld | Build `metroid_dread.apworld` for hosts who need to add Dread support |

---

## Multiplayer

### If you are hosting

1. Collect all players' YAML files into one folder.
2. Generate the seed:
   ```bash
   python reference/archipelago/Generate.py --player_files_path players/ --outputpath output/
   ```
3. Start the server:
   ```bash
   python reference/archipelago/MultiServer.py output/AP_<seed>.archipelago
   ```
4. Share the `.apdr` file (in the output zip) with the Metroid Dread player. If you host on the
   Archipelago website instead, players download it from the room page.

### If someone else is hosting

1. Share your YAML (exported from the launcher) with the host.
2. The host runs generation and sends you back an `.apdr` file (or you download it from the
   room page, if the game is hosted on the Archipelago website).
3. Use **Patch Game** in the launcher to apply it.

### Adding Metroid Dread support to a host's Archipelago

If the host's Archipelago install doesn't already have the Metroid Dread world:

1. Click **Package .apworld** in the launcher (or run `python tools/build_apworld.py`).  
   This creates `metroid_dread.apworld`.
2. The host double-clicks the file (or drops it into their Archipelago `custom_worlds/` folder) and restarts Archipelago.

> Keep the file name exactly `metroid_dread.apworld` — Archipelago loads the world by its file name.

Alternatively, download `metroid_dread.apworld` directly from the [Releases](../../releases/latest) page.

---

## Running from Source

Use this method if you want to contribute, run on an unsupported platform, or prefer not to use a pre-built binary.

### Installation

```bash
git clone https://github.com/your-username/metroid-dread-apworld
cd metroid-dread-apworld
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux
pip install -r requirements.txt
pip install -r /path/to/Archipelago/requirements.txt   # needed by generate.py and the client
```

### Player YAML format

Player files use Archipelago's standard layout (the launcher writes this for you):

```yaml
name: Player1
game: Metroid Dread
Metroid Dread:
  starting_missiles: 10
  required_dna_count: 0
```

### Launch the launcher

```bash
python launcher.py
```

### CLI tools

All scripts are in `tools/`. Pass `--archipelago <path>` to any script if `AP_PATH` is not set.

**Generate a seed**
```bash
python tools/generate.py players/Player1.yaml
python tools/generate.py players/Player1.yaml --archipelago /path/to/Archipelago
```

**Patch the game**
```bash
python tools/MetroidDreadPatcher.py output/AP_<seed>_P1_Player1.apdr --romfs /path/to/romfs
python tools/MetroidDreadPatcher.py output/AP_<seed>_P1_Player1.apdr --romfs /path/to/romfs --mods-dir /path/to/mods/010093801237c000
```

**Connect the client**
```bash
python tools/MetroidDreadClient.py output/AP_<seed>_P1_Player1.apdr   # slot name (and server, if known) from the file
python tools/MetroidDreadClient.py --game-ip 127.0.0.1 archipelago.gg:38281
python tools/MetroidDreadClient.py --archipelago /path/to/Archipelago archipelago.gg:38281
```

**Build the standalone app** (Metroid Dread Client, no Python needed to run it)
```bash
pip install pyinstaller
python tools/build_app.py --archipelago /path/to/Archipelago   # -> dist/MetroidDreadClient/
python app/dread_app.py                                         # or run the app from source
```
The build needs this project's requirements and Archipelago's in the same Python, and bundles
Archipelago's client modules from that checkout. PyInstaller builds for the OS it runs on.

**Package the .apworld**
```bash
python tools/build_apworld.py
python tools/build_apworld.py output/metroid_dread.apworld
```

**Run the generation smoke test**
```bash
python tools/test_generate.py
python tools/test_generate.py 12345   # fixed seed
```

---

## Project Structure

```
metroid-dread-apworld/
├── launcher.py          # GUI launcher
├── launcher.spec        # PyInstaller build spec
├── requirements.txt     # Runtime dependencies
├── app/                 # The standalone Metroid Dread Client
│   ├── dread_app.py         # Entry point
│   └── MetroidDreadClient.spec  # PyInstaller build spec (use tools/build_app.py)
├── metroid_dread/       # Archipelago world package source
│   ├── __init__.py          # The world: item pool, options, patch output
│   ├── Items.py
│   ├── Locations.py
│   ├── Options.py
│   ├── Logic.py             # Builds regions and rules from data/logic.json
│   ├── Hints.py             # Navigation Station and Metroid DNA hints
│   ├── Container.py         # The .apdr patch file format
│   ├── archipelago.json     # APWorld manifest
│   ├── pickup_data.json     # Where each pickup is in the game (used by the patcher)
│   ├── data/logic.json      # Logic exported from Randovania's Dread database
│   └── docs/                # Game info page and setup guide
├── tools/
│   ├── _common.py           # Shared helpers (Archipelago path, apworld build, .apdr reading)
│   ├── generate.py          # Seed generation wrapper
│   ├── build_apworld.py     # Package the .apworld file
│   ├── build_app.py         # Build the standalone app with PyInstaller
│   ├── MetroidDreadPatcher.py   # Applies .apdr via open-dread-rando
│   ├── MetroidDreadClient.py    # Archipelago client
│   ├── test_generate.py     # Generation smoke test
│   ├── fake_dread.py        # Stand-in for the game, for testing the client (dev only)
│   ├── export_logic.py      # Regenerate data/logic.json from Randovania (dev only)
│   └── validate_logic.py    # Compare the logic against Randovania (dev only)
├── players/             # Player YAML configs
└── output/              # Generated seeds and patch files (gitignored)
```

---

## Contributing

Pull requests are welcome. To run the generation test against your changes:

```bash
python tools/test_generate.py
```

This exercises the full generation pipeline (region creation, item pool, fill, and reachability) without requiring a full Archipelago server.

### Logic

The world's logic is not hand-written: `metroid_dread/data/logic.json` is exported from
[Randovania](https://github.com/randovania/randovania)'s Metroid Dread database (trick-free), and
`metroid_dread/Logic.py` turns it into Archipelago regions and rules. Hosts and players never need
Randovania installed. To update the logic after a Randovania release, install it into a separate
folder (its GUI dependencies aren't needed) and re-export, then check the result:

```bash
pip install --no-deps --target ../rdv randovania==11.0.0 bitstruct aiofiles frozendict python-slugify
python tools/export_logic.py --randovania ../rdv
python tools/validate_logic.py --randovania ../rdv   # exits 1 if AP logic is looser than Randovania's
python tools/test_generate.py
```

A few pickups can only be reached with tricks, even in Randovania. They stay in the game as
checks but only ever hold filler, so nothing important is ever behind a trick.

---

## About this project

This project was built with [Claude Code](https://claude.ai/code) — partially as an experiment to see what was possible, and partially because Metroid Dread didn't have an Archipelago world and we wanted to play it with friends.

It started from a design document that laid out the item pool, location list, logic rules and client architecture before any code was written. Everything from the world logic to the launcher to the GitHub Actions release pipeline was developed from there.

If something is broken or incomplete, pull requests are very welcome.
