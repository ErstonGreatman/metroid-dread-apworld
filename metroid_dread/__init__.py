"""Metroid Dread Archipelago world."""
import pathlib
import uuid
from typing import Any, Dict, List
from BaseClasses import CollectionState, ItemClassification, Location, LocationProgressType, Tutorial
from Options import OptionError

from worlds.AutoWorld import WebWorld, World

from .Items import (
    FILLER_ITEM_NAME,
    ITEM_TABLE,
    LOGICAL_MISSILE_TANKS,
    MAJOR_ITEMS,
    NOTHING,
    PROGRESSIVE_ITEMS,
    STARTING_ITEMS,
    VANILLA_LOCATIONS,
    DreadItem,
)
from .Container import PATCH_FILE_ENDING, MetroidDreadContainer
from .Hints import dna_hints, navigation_hints
from .Locations import LOCATION_TABLE, DREAD_LOCATION_BASE, preferred_dna_locations
from .Logic import completion_rule, create_regions, layout_changed, load_logic
from .Options import LIGHTS_OPTIONS, PICKUP_OPTIONS, PROGRESSIVE_OPTIONS, MetroidDreadOptions, dread_option_groups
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

        plan = self._pickup_plan()
        for location in plan["vanilla"]:
            if location in self.options.exclude_locations.value:
                raise OptionError(f"Metroid Dread: {self.player_name} set {plan['vanilla'][location]} to Vanilla, "
                                  f"but its location ({location}) to no progression.")
        # Random Starting Pickups, as Randovania's: the minimum is always added, from the upgrades in the
        # pool; more, up to the maximum, only if the start needs them (create_regions, which picks the start).
        count = min(self.options.minimum_random_starting_pickups.value, len(plan["pool"]))
        for item in self.random.sample(plan["pool"], count):
            plan["pool"].remove(item)
            plan["starting"].append(item)

        starting_energy = (["Energy Tank"] * self.options.starting_energy_tanks.value
                           + ["Energy Part"] * self.options.starting_energy_parts.value)
        for item_name in sorted(STARTING_ITEMS) + plan["starting"] + starting_energy:
            self.multiworld.push_precollected(self.create_item(item_name))

    def create_item(self, name: str) -> DreadItem:
        data = ITEM_TABLE[name]
        return DreadItem(name, data.classification, data.code, self.player)

    def _pickup_plan(self) -> Dict[str, Any]:
        """
        Where each upgrade goes, from the Pickup Pool options: "pool" (item names to shuffle), "starting",
        "vanilla" (location -> item) and "excluded" (upgrades left out). With a progressive option,
        each of its upgrades becomes one copy of the progressive item. Depends only on the options
        (the tracker rebuilds it from slot data); generate_early adds the random starting pickups.
        """
        if getattr(self, "_plan", None) is not None:
            return self._plan
        given_as = {member: progressive for option, (progressive, _) in PROGRESSIVE_OPTIONS.items()
                    if getattr(self.options, option) for member in PROGRESSIVE_ITEMS[progressive]}
        # The old shuffle toggles, off: a starting item (unless its own option says otherwise).
        legacy = {"Pulse Radar": self.options.shuffle_pulse_radar, "Phantom Cloak": self.options.shuffle_phantom_cloak,
                  "Screw Attack": self.options.shuffle_screw_attack}
        plan: Dict[str, Any] = {"pool": [], "starting": [], "vanilla": {}, "excluded": []}
        for option, item in PICKUP_OPTIONS.items():
            state = getattr(self.options, option).current_key
            if state == "shuffled" and item in legacy and not legacy[item]:
                state = "starting"
            given = given_as.get(item, item)
            if state == "shuffled":
                plan["pool"].append(given)
            elif state == "starting":
                plan["starting"].append(given)
            elif state == "vanilla":
                plan["vanilla"][VANILLA_LOCATIONS[item]] = given
            else:
                plan["excluded"].append(item)
        self._plan = plan
        return plan

    @property
    def excluded_upgrades(self) -> List[str]:
        return self._pickup_plan()["excluded"]

    def progressive_tiers(self) -> Dict[str, tuple]:
        """Upgrades given by an enabled progressive item: name -> (progressive item, how many give it)."""
        return {member: (progressive, tier) for option, (progressive, _) in PROGRESSIVE_OPTIONS.items()
                if getattr(self.options, option)
                for tier, member in enumerate(PROGRESSIVE_ITEMS[progressive], 1)}

    def expansion_counts(self) -> Dict[str, int]:
        """
        The expansions in the pool, from the Pickup Pool options. Missile Tanks are trimmed so the pool
        fits the locations (before Randovania's Nothing pickups fill what's left).
        """
        options = self.options
        counts = {
            "Energy Tank": options.shuffled_energy_tanks.value, "Energy Part": options.shuffled_energy_parts.value,
            "Missile+ Tank": options.missile_plus_tank_count.value,
            "Power Bomb Tank": options.power_bomb_tank_count.value,
            "Flash Shift Upgrade": options.flash_shift_upgrade_count.value,
            "Speed Booster Upgrade": options.speed_booster_upgrade_count.value,
        }
        plan = self._pickup_plan()
        room = (len(LOCATION_TABLE) - len(plan["pool"]) - len(plan["vanilla"]) - sum(counts.values())
                - options.required_dna_count.value)
        if room < 0:
            raise OptionError(f"Metroid Dread: {self.player_name}'s pool has {len(LOCATION_TABLE) - room} items for "
                              f"{len(LOCATION_TABLE)} locations, even without Missile Tanks. Shuffle fewer expansions.")
        counts[FILLER_ITEM_NAME] = min(options.missile_tank_count.value, room)
        return counts

    def obtainable_items(self) -> Dict[str, int]:
        """Every item the logic can count on for this player: upgrades as planned, expansions, DNA."""
        plan = self._pickup_plan()
        expansions = self.expansion_counts()
        counts: Dict[str, int] = {**dict.fromkeys(STARTING_ITEMS, 1), **expansions,
                                  FILLER_ITEM_NAME: min(LOGICAL_MISSILE_TANKS, expansions[FILLER_ITEM_NAME])}
        counts["Energy Tank"] += self.options.starting_energy_tanks.value
        counts["Energy Part"] += self.options.starting_energy_parts.value
        counts.update({f"Metroid DNA {i}": 1 for i in range(1, self.options.required_dna_count.value + 1)})
        for item in plan["pool"] + plan["starting"] + list(plan["vanilla"].values()):
            counts[item] = counts.get(item, 0) + 1
        return counts

    def _elevator_patches(self) -> List[Dict[str, Any]]:
        """Where each transporter takes you, for the patcher (as Randovania's patch data)."""
        if self.options.transporter_mode.value == 0:
            return []
        logic = load_logic()
        transporters = {t["name"]: t for t in logic["transporters"]}
        elevators = []
        for name, destination in self.transporter_connections.items():
            source, target = transporters[name], transporters[destination]
            elevators.append({
                "teleporter": {"scenario": source["scenario"], "actor": source["actor"]},
                "destination": {"scenario": target["scenario"], "actor": target["start_actor"]},
                "connection_name": target["room_name"],
            })
        elevators += [dict(teleportal) for teleportal in logic["teleportals"]]
        # Randovania's special case: the Ghavoran Flipper train has a second actor that must follow.
        for elevator in list(elevators):
            if elevator["teleporter"]["actor"] == "wagontrain_quarantine_with_cutscene_000":
                elevators.append({**elevator, "teleporter": {**elevator["teleporter"],
                                                              "actor": "wagontrain_quarantine_000"}})
        return elevators

    def _door_patches(self) -> List[Dict[str, Any]]:
        """The doors whose lock changed, for the patcher (open-dread-rando's door_patches, as Randovania's)."""
        sides = {side["name"]: side for side in load_logic()["doors"]}
        weaknesses = {weakness["name"]: weakness for weakness in load_logic()["door_weaknesses"]}
        return [{"actor": sides[name]["actor"], "door_type": weaknesses[lock]["type"]}
                for name, lock in sorted(self.doors.changed().items())]

    def _dna_locations(self) -> "List[str] | None":
        """Where DNA is placed with the Goal options, or None to shuffle it anywhere."""
        if not (self.options.prefer_emmi or self.options.prefer_major_bosses):
            return None
        # Locations set to Shuffled (no progression), or holding a Vanilla upgrade, can't hold DNA.
        taken = set(self.options.exclude_locations.value) | set(self._pickup_plan()["vanilla"])
        return [name for name in preferred_dna_locations(bool(self.options.prefer_emmi),
                                                         bool(self.options.prefer_major_bosses))
                if name not in taken]

    def create_items(self) -> None:
        for location, item in self._pickup_plan()["vanilla"].items():
            target = self.get_location(location)
            if target.progress_type == LocationProgressType.EXCLUDED:   # moved: out of the tricks' reach
                raise OptionError(f"Metroid Dread: {self.player_name} set {item} to Vanilla, but your trick "
                                  f"levels can't reach its location ({location}).")
            target.place_locked_item(self.create_item(item))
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

    def post_fill(self) -> None:
        # Door Locks set to Individually: lock the doors now that the items are placed (as Randovania does).
        self.doors.lock_after_fill()

    def _place_majors(self) -> None:
        """
        Like Randovania's Major/Minor Split: this player's major items go to this world's major
        locations, placed here before the main fill (which can't reliably honour such a rule).
        """
        from Fill import FillError, fill_restrictive   # here: Fill imports the worlds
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
            except FillError as error:
                if attempt == attempts - 1:
                    raise OptionError(
                        f"Metroid Dread: {self.player_name}'s Major/Minor Split couldn't place the major items: "
                        "too few major locations are reachable early with these options (Excluded and Vanilla "
                        "upgrades take some). Turn the split off, or exclude fewer upgrades.") from error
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
            "pickup_model_style": self.options.pickup_model_style.value,
            # Where the game starts: the patcher uses it, and the tracker rebuilds the logic from it.
            "starting_locations": [self.starting_location["name"]],
            # Where each transporter leads (the tracker rewires the logic from it).
            "transporter_connections": self.transporter_connections,
            # The doors whose lock changed (the tracker relocks the logic from it).
            "door_locks": self.doors.changed(),
            "door_lock_mode": self.options.door_lock_mode.value,
            # Whether the logic left out the routes needing an event not to have happened yet (the tracker too).
            "layout_changed": layout_changed(self),
            "starting_location": {key: self.starting_location[key] for key in ("scenario", "actor")},
            # The Other page: the patcher builds the game they describe.
            **{option: bool(getattr(self.options, option)) for option in (
                "hanubia_shortcut_no_grapple", "hanubia_easier_path_to_itorash", "alternate_raven_beak_damage",
                "x_starts_released", "nerf_power_bombs", "skip_item_popups")},
            # Ammo amounts and counts (the client gives them, the patcher and tracker show them).
            **{option: getattr(self.options, option).value for option in (
                "power_bomb_ammo", "power_bomb_tank_ammo", "missile_tank_ammo", "missile_plus_tank_ammo",
                "flash_shift_upgrades_included", "flash_shift_upgrade_amount")},
            "flash_shift_upgrade_requires_main_item": bool(self.options.flash_shift_upgrade_requires_main_item),
            "expansion_counts": self.expansion_counts(),
            # Lights: the regions whose lights are removed (cosmetic).
            "disabled_lights": [region for option, region in LIGHTS_OPTIONS.items() if getattr(self.options, option)],
            "energy_per_tank": self.options.energy_per_tank.value,
            # The patcher and the tracker need the Energy options too, by their option names.
            **{option: getattr(self.options, option).value for option in (
                "immediate_energy_parts", "constant_heat_damage", "heat_damage_per_second", "constant_cold_damage",
                "cold_damage_per_second", "constant_lava_damage", "lava_damage_per_second")},
            "required_dna_count": self.options.required_dna_count.value,
            "death_link": bool(self.options.death_link.value),
            # The client's tracker needs these: the server doesn't send starting items to the client.
            "starting_items": sorted(item.name for item in self.multiworld.precollected_items[self.player]),
            # ...and the trick levels, to show what the player can reach. Only the enabled ones.
            **{option: getattr(self.options, option).value for option in TRICK_OPTIONS.values()
               if getattr(self.options, option).value},
            # ...and the Pickup Pool choices and progressive items (only those changed).
            **{option: getattr(self.options, option).value
               for option in list(PICKUP_OPTIONS) + list(PROGRESSIVE_OPTIONS) if getattr(self.options, option).value},
        }

    def generate_output(self, output_directory: str) -> None:
        player_name = self.multiworld.player_name[self.player]

        # Stable UUID derived from the seed so the exlaunch mod can validate saves.
        layout_uuid = str(uuid.UUID(int=self.multiworld.seed % (2 ** 128)))

        # Build the pickup list: what AP item sits at each game location.
        locations = [self.multiworld.get_location(name, self.player) for name in LOCATION_TABLE]
        # Pickup Model Data Source "Random": each pickup looks like another of this world's pickups
        # (Randovania's way); "Nothing": an item sphere. Only used when the model style hides models.
        lookalikes = [location.item for location in locations]
        self.random.shuffle(lookalikes)
        random_source = self.options.pickup_model_data_source == self.options.pickup_model_data_source.option_random_pickup
        pickups: List[Dict[str, Any]] = []
        for location_name, ap_id in LOCATION_TABLE.items():
            pickup_index = ap_id - DREAD_LOCATION_BASE
            location = self.multiworld.get_location(location_name, self.player)
            item = location.item
            lookalike = lookalikes[pickup_index % len(lookalikes)]
            pickups.append({
                "pickup_index": pickup_index,
                "ap_item_name": item.name,
                "ap_item_player": item.player,
                "ap_item_player_name": self.multiworld.player_name[item.player],
                "ap_item_game": self.multiworld.game[item.player],
                "ap_location_name": location_name,
                # The stand-in's item name when the style hides the model; None for an item sphere.
                "visual_item": (lookalike.name if random_source and self.multiworld.game[lookalike.player] == self.game
                                else None),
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
            # open-dread-rando's "elevators": every transporter and teleportal, when transporters are shuffled.
            "elevators": self._elevator_patches(),
            "door_patches": self._door_patches(),
            "dna_hints": dna_hints(self),
        }

        # AP_<seed>_P<slot>_<name>: the Archipelago website finds the slot by this name.
        out_path = pathlib.Path(output_directory) / (
            self.multiworld.get_out_file_name_base(self.player) + PATCH_FILE_ENDING)
        MetroidDreadContainer(patch, str(out_path), self.player, player_name).write()

    # ── Internal helpers ─────────────────────────────────────────────────────────

    def _build_item_pool(self) -> List[DreadItem]:
        """
        Construct an item pool that fills every location exactly once.

        As the Pickup Pool options set it, like Randovania's:
          - the 23 upgrades they shuffle (as progressive items where chosen; starting, Vanilla
            and Excluded ones aren't in the pool)
          - the expansions they count (expansion_counts()); the first LOGICAL_MISSILE_TANKS
            Missile Tanks count for logic, the rest are filler
          - Metroid DNA × required_dna_count
          - Nothing in whatever locations are left

        """
        pool: List[DreadItem] = []

        total_locations = len(LOCATION_TABLE)
        dna_count = self.options.required_dna_count.value

        # ── Upgrades, as the Pickup Pool options place them ─────────────────────
        for name in self._pickup_plan()["pool"]:
            pool.append(self.create_item(name))
        vanilla = len(self._pickup_plan()["vanilla"])   # locked in create_items: they take a location each

        # ── Expansions, as many as the Pickup Pool options say ───────────────────
        for name, count in self.expansion_counts().items():
            for i in range(count):
                item = self.create_item(name)
                if name == FILLER_ITEM_NAME and i < LOGICAL_MISSILE_TANKS:
                    item.classification = ItemClassification.progression_skip_balancing
                pool.append(item)

        # ── Metroid DNA ──────────────────────────────────────────────────────────
        for i in range(1, dna_count + 1):
            pool.append(self.create_item(f"Metroid DNA {i}"))

        # ── Nothing in the locations left over, as in Randovania ─────────────────
        # (DNA placed at preferred locations in create_items still fills a location.)
        remaining = total_locations - vanilla - len(pool)
        assert remaining >= 0, "expansion_counts() keeps the pool within the locations"
        pool += [self.create_item(NOTHING) for _ in range(remaining)]
        return pool
