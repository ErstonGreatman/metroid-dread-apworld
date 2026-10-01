"""Metroid Dread Archipelago world."""
import pathlib
import uuid
from typing import Any, Dict, List
from BaseClasses import CollectionState, ItemClassification, Location, LocationProgressType, Tutorial
from Options import OptionError

from worlds.AutoWorld import WebWorld, World
from Fill import FillError, fill_restrictive

from .Items import (
    FILLER_ITEM_NAME,
    ITEM_TABLE,
    LOGICAL_MISSILE_TANKS,
    MAJOR_ITEMS,
    STARTING_ITEMS,
    DreadItem,
)
from .Container import PATCH_FILE_ENDING, MetroidDreadContainer
from .Hints import dna_hints, navigation_hints
from .Locations import LOCATION_TABLE, DREAD_LOCATION_BASE, preferred_dna_locations
from .Logic import completion_rule, create_regions, load_logic
from .Options import MetroidDreadOptions, dread_option_groups
from .Presets import dread_options_presets
from .TrickOptions import TRICK_OPTIONS


class MetroidDreadWeb(WebWorld):
    tutorials = [
        Tutorial(
            "Multiworld Setup Guide",
            "A guide to setting up Metroid Dread for Archipelago multiworld.",
            "English",
            "setup_en.md",
            "setup/en",
            ["Erston Greatman"],
        )
    ]
    options_presets = dread_options_presets
    option_groups = dread_option_groups


class MetroidDreadWorld(World):
    """
    Metroid Dread is a 2021 action-adventure game for Nintendo Switch.
    Play as bounty hunter Samus Aran as she infiltrates ZDR to investigate
    a rogue X parasite signal — and survive the terrifying EMMI robots.
    """

    game = "Metroid Dread"
    web = MetroidDreadWeb()
    options_dataclass = MetroidDreadOptions
    options: MetroidDreadOptions  # type: ignore[assignment]
    topology_present = True

    # Build AP name→ID maps from our tables
    item_name_to_id: Dict[str, int] = {
        name: data.code
        for name, data in ITEM_TABLE.items()
        if data.code is not None
    }
    location_name_to_id: Dict[str, int] = dict(LOCATION_TABLE)

    # Item groups for hints / trackers
    item_name_groups: Dict[str, set] = {
        "Metroid DNA": {f"Metroid DNA {i}" for i in range(1, 13)},
        "Beams": {
            "Charge Beam", "Wide Beam", "Plasma Beam", "Wave Beam",
            "Diffusion Beam", "Grapple Beam",
        },
        "Suits": {"Varia Suit", "Gravity Suit"},
        "Morph Ball Abilities": {"Morph Ball", "Bomb", "Cross Bomb", "Power Bomb", "Spider Magnet"},
        "Missile Upgrades": {"Missiles", "Super Missile", "Ice Missile", "Storm Missile"},
    }

    # ── Lifecycle ────────────────────────────────────────────────────────────────

    def generate_early(self) -> None:
        """Push always-starting items into the precollected pool."""
        # Without immediate Energy Parts the patcher gives every tank 100 energy, as Randovania's
        # does; the logic, the patch and the tracker all read this value, so they agree.
        if not self.options.immediate_energy_parts:
            self.options.energy_per_tank.value = 100

        # Like Randovania: with a DNA preference, every required DNA needs a preferred location.
        spots = self._dna_locations()
        required = self.options.required_dna_count.value
        if spots is not None and required > len(spots):
            raise OptionError(
                f"Metroid Dread: {self.player_name} requires {required} Metroid DNA, but the Prefer E.M.M.I. / "
                f"Prefer Major Bosses options leave only {len(spots)} locations for them. Require fewer, turn on "
                "the other preference, or turn both off to shuffle DNA anywhere.")

        always_starting = set(STARTING_ITEMS)

        # Options can downgrade Pulse Radar / Phantom Cloak / Screw Attack to
        # starting items if the player opts not to shuffle them.
        if not self.options.shuffle_pulse_radar:
            always_starting.add("Pulse Radar")
        if not self.options.shuffle_phantom_cloak:
            always_starting.add("Phantom Cloak")
        if not self.options.shuffle_screw_attack:
            always_starting.add("Screw Attack")

        for item_name in always_starting:
            self.multiworld.push_precollected(self.create_item(item_name))

    def create_item(self, name: str) -> DreadItem:
        data = ITEM_TABLE[name]
        return DreadItem(name, data.classification, data.code, self.player)

    def _dna_locations(self) -> "List[str] | None":
        """Where DNA is placed with the Goal options, or None to shuffle it anywhere."""
        if not (self.options.prefer_emmi or self.options.prefer_major_bosses):
            return None
        # Locations set to Shuffled (no progression) can't hold DNA.
        excluded = self.options.exclude_locations.value
        return [name for name in preferred_dna_locations(bool(self.options.prefer_emmi),
                                                         bool(self.options.prefer_major_bosses))
                if name not in excluded]

    def create_items(self) -> None:
        pool = self._build_item_pool()
        spots = self._dna_locations()
        if spots is not None:
            # Like Randovania: each DNA at a random preferred location, before the fill.
            dna = [item for item in pool if item.name.startswith("Metroid DNA")]
            for item, name in zip(dna, self.random.sample(spots, len(dna))):
                self.get_location(name).place_locked_item(item)
                pool.remove(item)
        self.multiworld.itempool += pool

    def create_regions(self) -> None:
        create_regions(self)

    def set_rules(self) -> None:
        # Access rules are attached while building regions from data/logic.json.
        self.multiworld.completion_condition[self.player] = completion_rule(self)


    def pre_fill(self) -> None:
        if self.options.major_minor_split:
            self._place_majors()

    def _place_majors(self) -> None:
        """
        Like Randovania's Major/Minor Split: this player's major items go to this world's major
        locations, placed here before the main fill (which can't reliably honour such a rule).
        """
        major_indices = set(load_logic()["major_pickups"])
        majors = [item for item in self.multiworld.itempool
                  if item.player == self.player and item.name in MAJOR_ITEMS]
        for item in majors:
            self.multiworld.itempool.remove(item)
        locations = [location for location in self.multiworld.get_unfilled_locations(self.player)
                     if location.address - DREAD_LOCATION_BASE in major_indices]
        usable = [location for location in locations if location.progress_type != LocationProgressType.EXCLUDED]
        if len(majors) > len(usable):
            raise OptionError(
                f"Metroid Dread: {self.player_name}'s Major/Minor Split needs {len(majors)} major locations, but "
                f"only {len(usable)} are free (Metroid DNA preferring E.M.M.I. and bosses takes some, as do "
                "pickups set to no progression or out of reach of your tricks). Require fewer DNA, or turn "
                "the split off.")
        self.random.shuffle(locations)
        # Placed so each is reachable with the other majors and everything else in the multiworld except
        # this world's progression expansions (assumed fill). Leaving those out means the majors never
        # depend on them, so the main fill can always place them afterwards. Few major locations are
        # reachable early (one with no majors at all), so the order matters: the items that open up
        # the most major locations are placed last, into the earliest ones. Each major's weight is how
        # many major locations it opens, randomised so seeds still vary.
        base = CollectionState(self.multiworld)
        for item in self.multiworld.itempool:
            if not (item.player == self.player and item.advancement):
                base.collect(item, prevent_sweep=True)
        for world in self.multiworld.worlds.values():
            for item in world.get_pre_fill_items():
                base.collect(item, prevent_sweep=True)
        base.sweep_for_advancements()

        def reachable_without(skip: DreadItem) -> int:
            state = base.copy()
            for item in majors:
                if item is not skip:
                    state.collect(item, prevent_sweep=True)
            state.sweep_for_advancements()
            return sum(location.can_reach(state) for location in locations)

        everything = len(locations)
        impact = {id(item): everything - reachable_without(item) for item in majors}
        attempts = 10
        for attempt in range(attempts):
            # Randomised weights first; the last attempt goes purely by impact.
            noise = (lambda: self.random.uniform(0.5, 1.5)) if attempt < attempts - 1 else (lambda: 1.0)
            weight = {id(item): impact[id(item)] * noise() for item in majors}
            pool = sorted(majors, key=lambda item: weight[id(item)], reverse=True)   # placed from the end
            placed: List[Location] = []
            try:
                fill_restrictive(self.multiworld, base, list(locations), pool, single_player_placement=True,
                                 lock=True, on_place=placed.append, name="Metroid Dread Major/Minor Split")
                return
            except FillError:
                if attempt == attempts - 1:
                    raise
                for location in placed:   # undo, and try another order
                    if location.item is not None:
                        location.item.location = None
                        location.item = None
                        location.locked = False

    def get_filler_item_name(self) -> str:
        return FILLER_ITEM_NAME

    def fill_slot_data(self) -> Dict[str, Any]:
        return {
            "starting_missiles": self.options.starting_missiles.value,
            "energy_per_tank": self.options.energy_per_tank.value,
            # The patcher and the tracker need the Energy options too, by their option names.
            **{option: getattr(self.options, option).value for option in (
                "immediate_energy_parts", "constant_heat_damage", "heat_damage_per_second", "constant_cold_damage",
                "cold_damage_per_second", "constant_lava_damage", "lava_damage_per_second")},
            "required_dna_count": self.options.required_dna_count.value,
            "death_link": bool(self.options.death_link.value),
            # The client's tracker needs these: the server doesn't send starting items to the client.
            "starting_items": sorted(self._get_precollected_names()),
            # ...and the trick levels, to show what the player can reach. Only the enabled ones.
            **{option: getattr(self.options, option).value for option in TRICK_OPTIONS.values()
               if getattr(self.options, option).value},
        }

    def generate_output(self, output_directory: str) -> None:
        player_name = self.multiworld.player_name[self.player]

        # Stable UUID derived from the seed so the exlaunch mod can validate saves.
        layout_uuid = str(uuid.UUID(int=self.multiworld.seed % (2 ** 128)))

        # Build the pickup list: what AP item sits at each game location.
        pickups: List[Dict[str, Any]] = []
        for location_name, ap_id in LOCATION_TABLE.items():
            pickup_index = ap_id - DREAD_LOCATION_BASE
            location = self.multiworld.get_location(location_name, self.player)
            item = location.item
            pickups.append({
                "pickup_index": pickup_index,
                "ap_item_name": item.name,
                "ap_item_player": item.player,
                "ap_item_player_name": self.multiworld.player_name[item.player],
                "ap_location_name": location_name,
            })
        pickups.sort(key=lambda p: p["pickup_index"])

        patch = {
            "format_version": 1,
            "game": "Metroid Dread",
            "player": self.player,
            "player_name": player_name,
            "seed": self.multiworld.seed,
            "layout_uuid": layout_uuid,
            "slot_data": self.fill_slot_data(),
            "pickups": pickups,
            "precollected_item_names": [
                item.name for item in self.multiworld.precollected_items[self.player]
            ],
            "hints": navigation_hints(self),
            "dna_hints": dna_hints(self),
        }

        # AP_<seed>_P<slot>_<name>: the Archipelago website finds the slot by this name.
        out_path = pathlib.Path(output_directory) / (
            self.multiworld.get_out_file_name_base(self.player) + PATCH_FILE_ENDING)
        MetroidDreadContainer(patch, str(out_path), self.player, player_name).write()

    # ── Internal helpers ─────────────────────────────────────────────────────────

    def _get_precollected_names(self) -> set:
        return {item.name for item in self.multiworld.precollected_items[self.player]}

    def _build_item_pool(self) -> List[DreadItem]:
        """
        Construct an item pool that fills every location exactly once.

        Vanilla item counts (derived from Randovania pickup_database):
          - 23 unique major upgrades (excluding starting items)
          - 8 Energy Tanks
          - 16 Energy Parts
          - 11 Missile+ Tanks
          - 13 Power Bomb Tanks
          - Missile Tanks fill remaining slots; the first LOGICAL_MISSILE_TANKS
            count for logic, the rest are filler
          - Metroid DNA × required_dna_count (replaces an equal number of Missile Tanks)

        Items listed in generate_early() as precollected are excluded from pool.
        """
        precollected = self._get_precollected_names()
        pool: List[DreadItem] = []

        total_locations = len(LOCATION_TABLE)
        dna_count = self.options.required_dna_count.value

        # ── Fixed-count items ────────────────────────────────────────────────────
        fixed: Dict[str, int] = {
            # Major unique upgrades (1 each)
            "Charge Beam": 1,
            "Wide Beam": 1,
            "Plasma Beam": 1,
            "Wave Beam": 1,
            "Diffusion Beam": 1,
            "Grapple Beam": 1,
            "Super Missile": 1,
            "Ice Missile": 1,
            "Storm Missile": 1,
            "Flash Shift": 1,
            "Varia Suit": 1,
            "Gravity Suit": 1,
            "Morph Ball": 1,
            "Bomb": 1,
            "Cross Bomb": 1,
            "Power Bomb": 1,
            "Spider Magnet": 1,
            "Speed Booster": 1,
            "Spin Boost": 1,
            "Space Jump": 1,
            "Screw Attack": 1,
            "Phantom Cloak": 1,
            "Pulse Radar": 1,
            # Expansions (vanilla counts)
            "Energy Tank": 8,
            "Energy Part": 16,
            "Missile+ Tank": 11,
            "Power Bomb Tank": 13,
        }

        # Remove items already precollected (e.g., Pulse Radar when option off)
        for name, count in fixed.items():
            if name in precollected:
                count = 0
            for _ in range(count):
                pool.append(self.create_item(name))

        # ── Metroid DNA ──────────────────────────────────────────────────────────
        for i in range(1, dna_count + 1):
            pool.append(self.create_item(f"Metroid DNA {i}"))

        # ── Fill remaining slots with Missile Tanks ──────────────────────────────
        # DNA placed at preferred locations (create_items) still fills a location.
        remaining = total_locations - len(pool)
        if remaining < 0:
            raise RuntimeError(
                f"Metroid Dread: item pool ({len(pool)}) exceeds "
                f"location count ({total_locations}). "
                "Check options and precollected items."
            )
        for i in range(remaining):
            item = self.create_item(FILLER_ITEM_NAME)
            if i < LOGICAL_MISSILE_TANKS:
                item.classification = ItemClassification.progression_skip_balancing
            pool.append(item)

        return pool
