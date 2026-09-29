# Metroid Dread — Archipelago apworld: Project Prep Document

## Goal

Build a Metroid Dread apworld for Archipelago so it can participate in multiworld sessions alongside other games. This is a **greenfield implementation** — no Dread apworld currently exists anywhere.

---

## Ecosystem Overview

### Archipelago
- **Repo:** https://github.com/ArchipelagoMW/Archipelago
- **World API docs:** https://github.com/ArchipelagoMW/Archipelago/blob/main/docs/world%20api.md
- **Network protocol:** https://github.com/ArchipelagoMW/Archipelago/blob/main/docs/network%20protocol.md
- **Adding games guide:** https://github.com/ArchipelagoMW/Archipelago/blob/main/docs/adding%20games.md
- apworlds are Python 3 packages. Clients connecting to the AP server can be written in any language using WebSockets.
- The apworld handles **generation logic** (item/location definitions, logic rules, YAML options). A separate **client** handles the live game connection.

### Randovania (source of truth for Dread data)
- **Repo:** https://github.com/randovania/randovania
- **Dread game folder:** `randovania/games/dread/` in the repo
- Randovania has a fully built-out Dread logic database: regions, areas, nodes, item locations, connection requirements, trick logic, damage logic. This is our single biggest head start.
- Randovania also has its own multiworld system, but it is a separate platform from Archipelago and incompatible.

### open-dread-rando (game patcher)
- **Repo:** https://github.com/randovania/open-dread-rando
- Python package that patches Metroid Dread ROM files (RomFS, Atmosphere/Ryujinx format).
- Supports: item pickup patching, starting items, elevator/shuttle/teleportal destinations.
- Supports game versions 1.0.0 and 2.1.0.
- **This is what we use to apply the randomized item layout to the actual game files.**

### open-dread-rando-exlaunch (in-game socket mod)
- **Repo:** https://github.com/randovania/open-dread-rando-exlaunch
- C++ exlaunch mod that makes the running Dread game listen on a socket.
- Allows sending Lua code to the game at runtime — this is how Randovania's auto-tracker reads live game state.
- **This is the bridge between the running game and any external client (AP client or Randovania).**
- Currently wired to talk to Randovania's client protocol; we'll need to extend or adapt it for AP's protocol, OR write an AP client that speaks the same protocol Randovania uses and translates to/from the AP server.

### Metroid Prime AP (best reference implementation)
- **Repo:** https://github.com/Electro1512/MetroidAPrime
- A complete, shipped Archipelago implementation for Metroid Prime (GameCube via Dolphin).
- File structure to reference:
  - `__init__.py` — World class, item/location registration, rules
  - `Items.py` — Item definitions and IDs
  - `Locations.py` — Location definitions and IDs
  - `Regions.py` — Region graph and connections
  - `Logic.py` / `LogicCombat.py` — Access rules
  - `MetroidPrimeClient.py` — AP client (connects to AP server via WebSocket)
  - `MetroidPrimeInterface.py` — Game interface (connects to Dolphin memory via dolphin_memory_engine)
  - `DolphinClient.py` — Low-level Dolphin memory reader
  - `ClientReceiveItems.py` — Handles receiving items from multiworld
  - `PrimeOptions.py` — YAML options
  - `Metroid Prime.yaml` — Sample YAML
- **Key difference vs Dread:** Prime uses Dolphin memory reading. Dread uses the exlaunch socket. The client architecture will differ at the game interface layer.

---

## Project Components

### Component 1: The apworld (`__init__.py` + supporting modules)
**Language:** Python 3  
**What it does:** Defines the game for Archipelago's generation engine.

Required pieces:
- `World` subclass with game name, item/location tables, etc.
- `Item` definitions — all collectible upgrades and expansions with AP item IDs
- `Location` definitions — all item pickup locations with AP location IDs
- `Region` graph — areas of the game connected by access rules
- Access rules — what items are required to reach each location (ported from Randovania's logic database)
- `Options` — YAML-configurable settings (start inventory, goal, trick logic toggles, etc.)
- `generate_early`, `create_items`, `create_regions`, `set_rules`, `generate_output` — standard AP World lifecycle methods
- `generate_output` needs to call `open-dread-rando` to actually patch the game files

### Component 2: The AP client (`MetroidDreadClient.py`)
**Language:** Python 3  
**What it does:** Runs alongside the game, bridges the AP server and the running game.

- Connects to the Archipelago server via WebSocket (standard AP client pattern)
- Connects to the running game via the exlaunch socket (same socket Randovania uses)
- Watches for item collections in-game → sends location checks to AP server
- Receives items from AP server → sends them to the game via the socket
- Handles reconnection, save state, deathlink (optional)

### Component 3: Game mod (exlaunch, C++)
**Language:** C++  
**What it does:** Runs inside the game process on the emulator.

- The existing `open-dread-rando-exlaunch` mod already exposes a socket and can run Lua.
- We either:
  - **Option A:** Reuse it as-is and write the AP client to speak whatever protocol it already uses (Randovania's protocol), acting as a translator between Randovania's protocol ↔ AP's WebSocket protocol.
  - **Option B:** Fork/extend the exlaunch mod to speak a simpler custom protocol suited for our AP client.
- Option A is lower risk since the exlaunch mod is already battle-tested with Ryujinx.

---

## Dread Item List (for AP item table)

All shufflable items in Metroid Dread:

**Major Upgrades (unique)**
- Charge Beam
- Wide Beam
- Plasma Beam
- Wave Beam
- Diffusion Beam
- Missile Launcher
- Super Missile
- Ice Missile
- Storm Missile
- Power Bomb Launcher
- Bomb
- Cross Bomb
- Morph Ball
- Spider Magnet
- Spin Boost
- Space Jump
- Speed Booster
- Flash Shift
- Phantom Cloak
- Grapple Beam
- Slide (may be starting item)
- Varia Suit
- Gravity Suit
- Screw Attack

**Progressive/Stackable**
- Energy Part (×4 per tank = 1 Energy Tank)
- Energy Tank
- Missile Tank (+2 missiles each)
- Missile Tank+ (+10 missiles each)
- Power Bomb Tank

**Key Items (non-shufflable by default, but potentially randomizable)**
- Metroid DNA ×12 (end-game goal items)
- EMMI kills (events, not items)

---

## Dread Location List Summary

Dread has item pickups across 8 areas:
1. **Artaria** — first area, tutorial upgrades
2. **Cataris** — lava/heat area
3. **Dairon** — power outage area
4. **Burenia** — underwater area
5. **Ghavoran** — forest/plant area
6. **Ferenia** — ice/space area
7. **Hanubia** — endgame area
8. **Itorash** — final area (minimal items)

Total shufflable locations: approximately **100–106** item pickups (exact count in Randovania's database).

Randovania's database JSON files contain the precise per-room pickup data. These are the canonical source — pull directly from `randovania/games/dread/` in the Randovania repo rather than hand-coding them.

---

## Data Sources to Pull

When Claude Code starts, it should clone or fetch:

1. **Randovania Dread game data:**
   ```
   https://github.com/randovania/randovania/tree/main/randovania/games/dread
   ```
   Key files:
   - `game_data/` — region/area/node JSON (the logic database)
   - `logic_database/` — if separate from game_data
   - `item_database/` — item definitions

2. **Metroid Prime AP reference:**
   ```
   https://github.com/Electro1512/MetroidAPrime
   ```
   Study structure, then pattern Dread implementation after it.

3. **open-dread-rando source** (to understand patch format):
   ```
   https://github.com/randovania/open-dread-rando
   ```

4. **open-dread-rando-exlaunch** (to understand the socket protocol):
   ```
   https://github.com/randovania/open-dread-rando-exlaunch
   ```

5. **AP world API doc** (canonical reference):
   ```
   https://github.com/ArchipelagoMW/Archipelago/blob/main/docs/world%20api.md
   ```

---

## Build Order for Claude Code

### Phase 1 — Static apworld (generation only, no live game connection)
1. Clone Randovania, extract Dread item and location data from the JSON database
2. Define `DreadItem` and `DreadLocation` with AP IDs (start from a safe base ID, e.g. `0xDREA_0000` — check AP's ID registry to avoid conflicts)
3. Define regions and connect them (port from Randovania's region graph)
4. Implement access rules (port from Randovania's logic database)
5. Implement `generate_output` to call `open-dread-rando` with the shuffled item layout
6. Write `DreadOptions` (YAML settings)
7. Write sample YAML
8. Test generation: `python Archipelago.py Generate --player_files_path test_yamls/`

### Phase 2 — AP client (live game connection)
1. Study `open-dread-rando-exlaunch` socket protocol (what messages does it send/receive?)
2. Study Randovania's connector code to understand how it talks to the exlaunch socket
3. Write `MetroidDreadClient.py` following the pattern from `MetroidPrimeClient.py`
4. Implement location check detection (game sends pickup event → client sends to AP server)
5. Implement item receipt (AP server sends item → client forwards to game via socket)
6. Test end-to-end with a local AP server

### Phase 3 — Polish
1. Slot data (what the game patch needs from the server)
2. Deathlink support (optional)
3. Tracker hints
4. PopTracker pack (separate project, lower priority)
5. Submission PR to Archipelago upstream (requires passing their review checklist)

---

## Known Risks / Open Questions

- **Exlaunch socket protocol:** Not formally documented. Need to reverse-engineer from Randovania's Python connector code. This is the biggest unknown.
- **Game version support:** `open-dread-rando` supports 1.0.0 and 2.1.0. AP submission will need to declare which versions are supported.
- **AP ID space:** Need to register a base ID range with Archipelago to avoid conflicts with other games. File a PR/issue on the AP repo for this.
- **Ryujinx (Legacy) conflict:** Randovania disables legacy Ryujinx when auto-tracking is on. Need to verify whether the exlaunch socket works with Ryubing (the active fork) and Eden.
- **Upstream acceptance:** Archipelago has a review process for new worlds. The world needs to be completable, documented, and tested before it can be merged. Can be distributed as a standalone `.apworld` file in the meantime.

---

## Quick Reference: AP World Lifecycle Methods

```python
class MetroidDreadWorld(World):
    game = 'Metroid Dread'
    topology_present = True  # has regions/locations

    item_name_to_id: Dict[str, int]      # all items
    location_name_to_id: Dict[str, int]  # all locations

    def generate_early(self) -> None:
        # Read options, set up per-player state
        pass

    def create_items(self) -> List[Item]:
        # Return list of Item instances to place in the pool
        pass

    def create_regions(self) -> None:
        # Build Region graph, attach Locations to Regions
        pass

    def set_rules(self) -> None:
        # Set access rules on locations and region entrances
        pass

    def generate_output(self, output_directory: str) -> None:
        # Call open-dread-rando to produce the patched game files
        pass

    def fill_slot_data(self) -> Dict[str, Any]:
        # Return data the client needs (e.g. which items are local vs remote)
        pass
```

---

## Notes on open-dread-rando Integration

`open-dread-rando` takes a JSON config and an extracted RomFS directory, outputs patched mod files in Atmosphere or Ryujinx format.

The AP `generate_output` method needs to:
1. Build the JSON config from the finalized item placement (AP gives us this after generation)
2. Call `open_dread_rando` programmatically (it's a pip-installable package)
3. Write the output to `output_directory` as a zip or folder

The tricky part: AP expects the output to be something the player can apply to their game. For Switch games this means mod files the player drops into their emulator's mod directory. We need a clear setup guide explaining this.

---

---

## Claude Code Session Guidance

### Starting order
1. **Read before writing.** Clone Randovania and MetroidAPrime first, study the structure, then start generating code.
2. **Set up a Python venv** with Archipelago cloned locally so generation tests can actually run: `python Archipelago.py Generate --player_files_path test_yamls/`

### Things to watch for

- **The Randovania Dread JSON database is the heart of the whole thing.** Verify item and location names are pulled from real Randovania source data, not inferred or hallucinated. If any name doesn't appear verbatim in the JSON, it's wrong.

- **AP item ID ranges must be unique across all games.** Check the `worlds/` folder in the Archipelago repo to find a safe base ID that doesn't collide with any existing apworld. File a PR/issue on the AP repo to officially register the range before submitting upstream.

- **Phase 1 (static generation) is fully testable without a running game.** Push hard to get generation working and verified before touching any client or socket code. A passing generation test means the logic database ported correctly.

- **If the exlaunch socket protocol is unclear**, look in `randovania/gui/game_connection/` and the connector classes in Randovania's source — that's where the protocol implementation lives on the Python side. Don't guess at the protocol from the C++ side alone.

- **`MetroidPrimeInterface.py`** in the MetroidAPrime repo is the best structural analog for the game client layer. Mirror its pattern for the Dread equivalent, substituting the exlaunch socket for Dolphin memory reads.

*Prepared for use as a Claude Code project briefing. Start by fetching the Randovania Dread data and the MetroidAPrime reference repo before writing any code.*
