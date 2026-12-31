# Metroid Dread — Archipelago World

An [Archipelago](https://archipelago.gg) multiworld implementation for **Metroid Dread** (Nintendo Switch).  
Items from Metroid Dread are shuffled into a multiworld pool and delivered in real time while you play in Ryujinx.

---

## Playing Metroid Dread in a multiworld

### What you need

| | |
|---|---|
| Metroid Dread | A legal copy, with its RomFS extracted: in Ryujinx, right-click the game → **Extract Data → RomFS** |
| [Ryujinx](https://ryujinx.app) | Runs the patched game (a modded Switch may work, but is untested) |
| The Metroid Dread Client | From the [Releases](../../releases/latest) page, for Windows, macOS or Linux. No Python or Archipelago install needed |

Download the zip for your system: `MetroidDreadClient-Windows.zip`, `MetroidDreadClient-macOS.zip` (Apple Silicon
Macs) or `MetroidDreadClient-Linux.zip`. Extract it anywhere and run `MetroidDreadClient` (on macOS,
`MetroidDreadClient.app`). The app isn't signed, so your system may warn you the first time:

- **Windows:** if SmartScreen stops it, click **More info → Run anyway**.
- **macOS:** if the app is blocked, open **System Settings → Privacy & Security** and click **Open Anyway**.

### 1. Make your player file

On the client's **Options** tab, enter your player name, choose your options, and click **Save YAML**.
The options are grouped into categories like Randovania's preset editor.
Like Randovania, each pickup can be **Shuffled** or **Shuffled (no progression)**, which only ever holds
filler: handy for keeping a skip safe.
The **Preset** menu fills everything in at once: **Everything shuffled** (the defaults),
**Prototype E.M.M.I. Skip**, which keeps the two pickups by the Prototype E.M.M.I. free of anything important, or
**Randovania Starter**, Randovania's own starter settings.
Changing an option marks the preset **(modified)**. **Manage preset** saves your options as your own preset
(name and describe it under **Preset Info**), saves changes to it, or deletes it. To share a preset, use
**Copy as text** and paste the line to a friend, who uses **Paste a shared preset**; or **Export to file** and
**Import from file** (which also reads a player YAML's options).
Send the file to whoever is hosting the multiworld.

### 2. Get your patch file

When the host has generated the multiworld, you need your `.apdr` patch file:

- If the game is hosted on the Archipelago website, download it from the room page. It also carries the server
  address, so the client can connect by itself.
- Otherwise, the host sends it to you. It's in the output zip, named `AP_<seed>_P<slot>_<your name>.apdr`.

### 3. Patch the game

In the client, click **Open .apdr** and choose your patch file. On the **Patch** tab, choose your game files
(the RomFS folder) and your emulator's mods folder once, then click **Patch game**. It takes a few seconds.

The mod is written into the mods folder as `DreadRandovania`, including the network mod the client uses to talk
to the game. Each patch replaces the previous one; disable any other Metroid Dread randomizer mods.

| Emulator | Metroid Dread mods folder |
|---|---|
| Ryujinx (Windows) | `%APPDATA%\Ryujinx\mods\contents\010093801237c000` |
| Ryujinx (macOS) | `~/Library/Application Support/Ryujinx/mods/contents/010093801237c000` |
| Ryujinx (Linux) | `~/.config/Ryujinx/mods/contents/010093801237c000` |
| Ryujinx, portable install | `<ryujinx>/portable/mods/contents/010093801237c000` |
| Eden | `%APPDATA%\eden\load\010093801237C000` |

The client fills in the standard Ryujinx folder for your system; use **Browse** for the others.

### 4. Play

Start Metroid Dread in Ryujinx with the mod enabled. If your patch file came from a room page, the client is
already connected; otherwise enter the server address at the top and click **Connect**. The client finds the
game by itself. Keep it open while you play.

While you play, the **Items** tab shows your upgrades, expansions and Metroid DNA; the **Locations** tab lists
what you can reach now in each area; and the **Stations** tab has each Navigation Station's hint, hidden until
you choose to see it.

---

## Hosting a multiworld with Metroid Dread

The host never needs Metroid Dread's files, only [Archipelago](https://github.com/ArchipelagoMW/Archipelago/releases/latest)
0.6.7 or newer with the Metroid Dread world installed.

1. Download `metroid_dread.apworld` from the [Releases](../../releases/latest) page and double-click it (or put it in
   Archipelago's `custom_worlds` folder), then restart Archipelago. Keep the file name exactly `metroid_dread.apworld`.
2. Put everyone's YAML files in Archipelago's `Players` folder and click **Generate** in the Archipelago Launcher.
3. Host the game: click **Host** in the Archipelago Launcher, or upload the output zip on the Archipelago website's
   **Host Game** page. On the website, Metroid Dread players download their patch file from the room page.
4. If you host it yourself, send each Metroid Dread player their `.apdr` file from the output zip.

---

## Running from Source

Use this method if you want to contribute, run on an unsupported platform, or prefer not to use a pre-built binary.

### Installation

```bash
git clone https://github.com/ErstonGreatman/metroid-dread-apworld
cd metroid-dread-apworld
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux
pip install -r requirements.txt
pip install -r /path/to/Archipelago/requirements.txt   # needed by generate.py and the client
```

### Player YAML format

Player files use Archipelago's standard layout (the client's Options tab writes this for you):

```yaml
name: Player1
game: Metroid Dread
Metroid Dread:
  starting_missiles: 10
  required_dna_count: 0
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
Archipelago's client modules from that checkout. PyInstaller builds for the OS it runs on;
`MetroidDreadClient --self-test` checks a build without opening a window.

Releases are built by `.github/workflows/release.yml`: pushing a `v*.*.*` tag builds the app on Windows,
macOS and Linux, self-tests each build, and publishes them with the `.apworld`. Run the workflow by hand from
the **Actions** tab to try the builds without releasing.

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
│   ├── MetroidDreadClient.py    # Archipelago client (the app's main window)
│   ├── options_tab.py       # Client tab: player options -> YAML
│   ├── patch_tab.py         # Client tab: patch the game
│   ├── tracker.py           # Tracker data and logic (reachable locations)
│   ├── tracker_tabs.py      # Client tabs: Items, Locations, Stations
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
[Randovania](https://github.com/randovania/randovania)'s Metroid Dread database, tricks included, and
`metroid_dread/Logic.py` turns it into Archipelago regions and rules. Hosts and players never need
Randovania installed. To update the logic after a Randovania release, install it into a separate
folder (its GUI dependencies aren't needed) and re-export, then check the result:

```bash
pip install --no-deps --target ../rdv randovania==11.0.0 bitstruct aiofiles frozendict python-slugify
python tools/export_logic.py --randovania ../rdv      # also regenerates metroid_dread/TrickOptions.py
python tools/validate_logic.py --randovania ../rdv    # exits 1 if AP logic is looser than Randovania's
python tools/test_generate.py
```

Each of Randovania's 26 tricks is a player option (`trick_wall_jump: intermediate`, ...), off by default.
`metroid_dread/TrickOptions.py` is generated by the export; don't edit it by hand. The validator checks no
tricks, every trick at its highest level, and random mixes. A few pickups can only be reached with
tricks; when the player's tricks don't reach them, they stay in the game as checks but only ever hold
filler, so nothing important is ever behind a trick the player hasn't enabled.

---

## About this project

This project was built with [Claude Code](https://claude.ai/code) — partially as an experiment to see what was possible (because I originally started toying with it when Claude Code was fairly new at least to me), and partially because Metroid Dread didn't have an Archipelago world and we wanted to play it with friends.

It started from a design document that laid out the item pool, location list, logic rules and client architecture before any code was written. Everything from the world logic to the client app to the GitHub Actions release pipeline was developed from there.

If something is broken or incomplete, pull requests are very welcome.

---

## License

[GPL-3.0](LICENSE), the same as [Randovania](https://github.com/randovania/randovania), whose Metroid Dread
database the logic comes from, and [open-dread-rando](https://github.com/randovania/open-dread-rando), which
the client app bundles to patch the game. You're welcome to use, share, fork and contribute to it under those
terms. Metroid Dread itself is Nintendo's; this project includes none of the game's files.
