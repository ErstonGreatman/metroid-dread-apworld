"""
The client's Options tab: choose a player name and Metroid Dread's options,
and save them as the player YAML to send to the host. The form is built from
the world's own option classes, so it always matches the world.
"""
from __future__ import annotations

import base64
import copy
import inspect
import json
import pathlib
import re
import zlib
from typing import Any, Callable, Dict, List, Optional, Set, Tuple, Type

import yaml
from kivy.clock import Clock
from kivy.properties import NumericProperty
from kivy.core.clipboard import Clipboard
from kivy.metrics import dp
from kivy.uix.widget import Widget
from kivymd.app import MDApp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDButton, MDButtonText
from kivy.uix.behaviors import ButtonBehavior
from kivymd.uix.label import MDIcon, MDLabel
from kivymd.uix.menu import MDDropdownMenu
from kivy.uix.scrollview import ScrollView
from kivymd.uix.selectioncontrol import MDCheckbox, MDSwitch
from kivymd.uix.slider import MDSlider, MDSliderHandle
from kivymd.uix.textfield import MDTextField

import Utils
from CommonClient import logger
from kvui import ConnectBarTextInput
from Options import Choice, Option, OptionSet, Range, Toggle, Visibility
from ui_common import scrolling

GAME = "Metroid Dread"
DEFAULT_PRESET = "Everything shuffled (default)"
DEFAULT_DESCRIPTION = "Every pickup shuffled, no tricks, and every option at its default."
PRESET_DESCRIPTION = "Preset Description"   # the Preset Info page: name and description
SHARE_PREFIX = "DreadAP-preset:"   # starts a preset shared as text
PRESET_FILE = ".dreadpreset"
MAX_NAME_LENGTH = 16   # Archipelago's limit for slot names
_STORAGE = "metroid_dread"


def dread_options() -> Dict[str, Type[Option]]:
    """
    The options a Dread player sets: those defined by the world, plus Death Link.
    Archipelago's common options (item links, local items, ...) are left to the
    YAML for players who want them.
    """
    from worlds.metroid_dread import Options as dread, TrickOptions as tricks
    # type_hints resolves the annotations, which Archipelago's Options module leaves as strings.
    options = {name: option for name, option in dread.MetroidDreadOptions.type_hints.items()
               if ((issubclass(option, (Range, Toggle, Choice, OptionSet))
                    and option.__module__ in (dread.__name__, tricks.__name__)) or name == "death_link")
               and option.visibility != Visibility.none}   # hidden: old options kept for old YAMLs
    if "death_link" in options:
        options["death_link"] = options.pop("death_link")   # after the Dread options
    return options


LOCATION_POOL = "Location Pool"   # the pickup list: Archipelago's exclude_locations, not an option group
# Randovania's preset-editor categories under its section headings, in its order. A category shows
# when it has something in it, and a heading when any of its categories shows.
SECTIONS = {
    "Randomizer Logic": ["Trick Level", "Generation", "Hints", LOCATION_POOL, "Goal", "Pickup Pool"],
    "Game Modifications": ["Transporters", "Starting Area", "Door Locks", "Energy", "Other", "Lights"],
    "Preset Info": [PRESET_DESCRIPTION],
}
CATEGORIES = [category for categories in SECTIONS.values() for category in categories]
# Categories whose on/off options are checkboxes with the name beside them, as on Randovania's pages.
CHECKBOX_CATEGORIES = {"Other", "Lights"}
# Headings within a category, before the option they name, like Randovania's Energy page.
SUBHEADINGS = {"immediate_energy_parts": "Energy Part", "energy_per_tank": "Energy Tank",
               "constant_heat_damage": "Environmental Damage",
               # Randovania's Other page
               "hanubia_shortcut_no_grapple": "Unlocking access", "alternate_raven_beak_damage": "Bosses",
               "x_starts_released": "X Parasites", "nerf_power_bombs": "Miscellaneous",
               "death_link": "Archipelago"}


def category_options(category: str) -> List[str]:
    """The option names in the world's option group with this name."""
    from worlds.metroid_dread import MetroidDreadWeb
    from worlds.metroid_dread.Options import MetroidDreadOptions
    names = {option: name for name, option in MetroidDreadOptions.type_hints.items()}
    group = next((g for g in MetroidDreadWeb.option_groups if g.name == category), None)
    return [names[option] for option in group.options] if group else []


def _button(text: str, on_press, width: float = dp(140)) -> MDButton:
    button = MDButton(MDButtonText(text=text), style="filled", size=(width, dp(70)),
                      size_hint_x=None, size_hint_y=None, radius=5, pos_hint={"center_y": 0.5})
    button.height = dp(30)
    button.bind(on_press=lambda _: on_press())
    return button


def _label(text: str = "", **kwargs) -> MDLabel:
    return MDLabel(text=text, adaptive_height=True, **kwargs)


def _description(option: Type[Option]) -> str:
    """An option's docstring with each paragraph on one line, so the label can wrap it to fit."""
    paragraphs = inspect.cleandoc(option.__doc__ or "").split("\n\n")
    return "\n".join(" ".join(paragraph.split()) for paragraph in paragraphs)


def _changed_property(widget: Widget) -> str:
    """The property that holds an option input's value."""
    if isinstance(widget, (MDSwitch, MDCheckbox)):
        return "active"
    if isinstance(widget, (MDSlider, ChoiceDropdown)):
        return "value"
    return "text"


# Randovania's wording for some choices; others read like their names ("hide_model" -> "Hide model").
CHOICE_LABELS: Dict[str, Dict[str, str]] = {
    "pickup_model_style": {
        "all_visible": "Use correct model, scan and name",
        "hide_model": "Use correct scan and name, hide the model",
        "hide_model_and_scan": "Use correct name, hide the model and scan",
        "hide_all": "Hide the model, scan and name",
    },
    "pickup_model_data_source": {
        "nothing": "Energy Transfer Module/Nothing's data",
        "random_pickup": "A random item data",
    },
    "transporter_mode": {
        "original_connections": "Original connections",
        "two_way_between_regions": "Two-way, between regions",
        "two_way_unchecked": "Two-way, unchecked",
        "one_way_with_cycles": "One-way, with cycles",
        "one_way_with_replacement": "One-way, with replacement",
    },
    "door_lock_mode": {"unmodified": "Unmodified", "individually": "Individually", "by_type": "By Type"},
}
# Randovania's description of each door lock mode, and our note on Individually.
DOOR_MODE_TEXT = [
    "Original door locks.",
    "Randomizes each door individually.\n\nRandovania doesn't allow this mode in multiworld sessions: it picks "
    "each door's lock after placing the items. Archipelago does the same once every world's items are placed, "
    "giving each door a lock you can open by the time you can reach it.",
    "Randomizes all doors by type, turning all of one type into another.",
]
# Randovania's description of each transporter mode.
TRANSPORTER_MODE_TEXT = [
    "All transporters are connected to where they do in the original game.",
    "After taking a transporter, the transporter in the room you are in will bring you back to where you were. "
    "A transporter will never connect to another in the same region. "
    "This is the only non-vanilla setting which guarantees that all regions are reachable.",
    "After taking a transporter, the transporter in the room you are in will bring you back to where you were.",
    "All transporters bring you to an elevator room, but going backwards can go somewhere else. "
    "All rooms are used as a destination exactly once, causing all transporters to be separated into loops.",
    "All transporters bring you to an elevator room, but going backwards can go somewhere else. "
    "Rooms can be used as a destination multiple times, causing transporter which you can possibly not come back to.",
]


class ChoiceDropdown(MDButton):
    """
    A Choice option as a drop-down list, like Randovania's. Its value is the chosen level's index,
    the same as the trick sliders', so the form reads and sets both alike.
    """
    value = NumericProperty(0)

    def __init__(self, option: Type[Choice], labels: Optional[Dict[str, str]] = None, width: float = dp(200)) -> None:
        self.text_widget = MDButtonText(text=" ")
        super().__init__(self.text_widget, style="outlined", theme_width="Custom", size=(width, dp(70)), radius=5,
                         size_hint_x=None, size_hint_y=None, pos_hint={"center_y": 0.5})
        self.width = width
        self.height = dp(30)
        self.option = option
        self.levels = sorted(option.name_lookup)
        self.labels = labels or {}
        self.menu: Optional[MDDropdownMenu] = None
        self.bind(value=lambda *_: self._show(), on_release=lambda *_: self._open())
        self._show()

    def label_for(self, level: int) -> str:
        key = self.option.name_lookup[level]
        return self.labels.get(key) or key.replace("_", " ").capitalize()

    def _show(self) -> None:
        self.text_widget.text = self.label_for(self.levels[int(self.value)])

    def _open(self) -> None:
        items = [{"text": self.label_for(level), "on_release": lambda index=index: self._choose(index)}
                 for index, level in enumerate(self.levels)]
        self.menu = MDDropdownMenu(caller=self, items=items, position="bottom")
        self.menu.open()

    def _choose(self, index: int) -> None:
        self.menu.dismiss()
        self.value = index


class StartingAreaInput:
    """
    A set option's input (Starting Area, Transporters to randomize, the Door Locks lists): a checkbox per key,
    selected = what the YAML holds.
    """

    def __init__(self, on_change: Callable[[], None]) -> None:
        self.boxes: Dict[str, MDCheckbox] = {}
        self.on_change = on_change

    @property
    def selected(self) -> Set[str]:
        return {name for name, box in self.boxes.items() if box.active}

    def set_selected(self, names) -> None:
        for name, box in self.boxes.items():
            box.active = name in names


class _AreaHeader(ButtonBehavior, MDBoxLayout):
    """A pickup-list area heading that opens or closes the area when clicked."""

    def __init__(self, area: str, on_toggle: Callable[[str], None]) -> None:
        super().__init__(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(36))
        self.chevron = MDIcon(icon="chevron-right", size_hint_x=None, width=dp(24), pos_hint={"center_y": 0.5})
        self.add_widget(self.chevron)
        self.add_widget(_label(f"[b]{area}[/b]", markup=True, pos_hint={"center_y": 0.5}))
        self.details = _label(" ", theme_text_color="Secondary", halign="right", size_hint_x=None,
                              width=dp(320), pos_hint={"center_y": 0.5})
        self.add_widget(self.details)
        self.bind(on_release=lambda *_: on_toggle(area))

    def set_open(self, is_open: bool) -> None:
        self.chevron.icon = "chevron-down" if is_open else "chevron-right"


class OptionsTab(MDBoxLayout):
    def __init__(self, **kwargs) -> None:
        super().__init__(orientation="vertical", padding=dp(16), spacing=dp(10), **kwargs)
        try:
            self.options = dread_options()
        except Exception as exc:   # e.g. running from source without the world installed
            self.options = {}
            self.add_widget(_label(f"Could not load Metroid Dread's options: {type(exc).__name__}: {exc}"))
            return
        saved = Utils.persistent_load().get(_STORAGE, {})
        saved_values: Dict[str, Any] = saved.get("options", {})

        # Name and actions stay put; the options scroll.
        self.name_field = ConnectBarTextInput(text=saved.get("player_name", ""))
        top = MDBoxLayout(orientation="horizontal", spacing=dp(12), size_hint_y=None, height=dp(36))
        top.add_widget(_label("Player name", size_hint_x=None, width=dp(160), pos_hint={"center_y": 0.5}))
        self.name_field.pos_hint = {"center_y": 0.5}
        top.add_widget(self.name_field)
        top.add_widget(_button("Save YAML", self.save_yaml))
        self.add_widget(top)

        # Presets fill in the form; anything can still be changed before saving. The built-in
        # presets come from the world; the player's own live in the app's settings.
        from worlds.metroid_dread.Presets import dread_options_presets, dread_preset_descriptions
        self.builtin_presets: Dict[str, Dict[str, Any]] = {DEFAULT_PRESET: {}, **dread_options_presets}
        self.builtin_descriptions = {DEFAULT_PRESET: DEFAULT_DESCRIPTION, **dread_preset_descriptions}
        self.custom_presets: Dict[str, Dict[str, Any]] = dict(saved.get("custom_presets", {}))
        self.preset_name = saved.get("preset", DEFAULT_PRESET)
        if self.preset_name not in self.presets:
            self.preset_name = DEFAULT_PRESET
        preset_row = MDBoxLayout(orientation="horizontal", spacing=dp(12), size_hint_y=None, height=dp(36))
        preset_row.add_widget(_label("Preset", size_hint_x=None, width=dp(160), pos_hint={"center_y": 0.5}))
        self.preset_text = MDButtonText(text=self.preset_name)
        self.preset_button = MDButton(self.preset_text, style="outlined", size=(dp(300), dp(70)), radius=5,
                                      size_hint_x=None, size_hint_y=None, pos_hint={"center_y": 0.5})
        self.preset_button.height = dp(30)
        self.preset_button.bind(on_release=lambda *_: self._open_preset_menu())
        preset_row.add_widget(self.preset_button)
        self.manage_button = MDButton(MDButtonText(text="Manage preset"), style="outlined", size=(dp(140), dp(70)),
                                      radius=5, size_hint_x=None, size_hint_y=None, pos_hint={"center_y": 0.5})
        self.manage_button.height = dp(30)
        self.manage_button.bind(on_release=lambda *_: self._open_manage_menu())
        preset_row.add_widget(self.manage_button)
        preset_row.add_widget(Widget())
        self.add_widget(preset_row)
        # Any change to the form re-checks it against the preset, once per frame at most.
        self._changed = Clock.create_trigger(lambda _: self._update_modified())

        self.status = _label("Save the YAML and send it to whoever generates the multiworld. They also need the "
                             "metroid_dread.apworld file installed in their Archipelago.",
                             theme_text_color="Secondary")
        self.add_widget(self.status)

        # Categories like Randovania's preset editor: a list on the left, the chosen one's
        # options on the right. The world's option groups say which option goes where.
        self.inputs: Dict[str, Widget] = {}
        self.categories: Dict[str, ScrollView] = {}
        for category in CATEGORIES:
            # Right padding keeps text clear of the scrollbar.
            form = MDBoxLayout(orientation="vertical", spacing=dp(6), adaptive_height=True, padding=(0, 0, dp(20), 0))
            if category == LOCATION_POOL:
                self._add_pickups(form, set(saved_values.get("exclude_locations", [])))
            elif category == PRESET_DESCRIPTION:
                self._add_preset_info(form)
            elif category == "Pickup Pool":
                from pickup_pool_page import PickupPoolPage
                self.pickup_pool = PickupPoolPage(self, form, saved_values)
            elif category == "Lights":
                self._add_lights(form, saved_values)
            elif category == "Starting Area":
                self._add_starting_area(form, saved_values)
            elif category == "Transporters":
                self._add_transporters(form, saved_values)
            elif category == "Door Locks":
                self._add_door_locks(form, saved_values)
            else:
                names = [name for name in category_options(category) if name in self.options]
                if not names:
                    continue                      # nothing in it yet (e.g. Generation, Hints)
                if category == "Trick Level":
                    form.add_widget(_label(
                        "Randovania's tricks. The logic may require each one up to the level you choose; "
                        "they're all disabled by default. Like in Randovania, it's always possible to get "
                        "stuck by going somewhere you can't leave, so save often.", theme_text_color="Secondary",
                        padding=(0, 0, 0, dp(8))))
                for name in names:
                    option = self.options[name]
                    if name in SUBHEADINGS:
                        form.add_widget(_label(f"[b]{SUBHEADINGS[name]}[/b]", markup=True,
                                               padding=(0, dp(8) if len(form.children) > 1 else 0, 0, dp(4))))
                    value = saved_values.get(name, option.default)
                    if category in CHECKBOX_CATEGORIES and issubclass(option, Toggle):
                        # Randovania's style: a checkbox beside the name, the description underneath.
                        form.add_widget(self._checkbox_row(name, option, value))
                        form.add_widget(_label(_description(option), theme_text_color="Secondary",
                                               padding=(dp(40), 0, 0, dp(8))))
                    else:
                        form.add_widget(self._option_row(name, option, value))
                        form.add_widget(_label(_description(option), theme_text_color="Secondary",
                                               padding=(dp(172), 0, 0, dp(8))))
            self.categories[category] = scrolling(form)

        body = MDBoxLayout(orientation="horizontal", spacing=dp(16))
        # The list scrolls too when the window is short; right padding keeps it clear of the bar.
        nav = MDBoxLayout(orientation="vertical", spacing=dp(4), adaptive_height=True, padding=(0, 0, dp(14), 0))
        self.category_buttons: Dict[str, MDButton] = {}
        for section, categories in SECTIONS.items():
            categories = [category for category in categories if category in self.categories]
            if not categories:
                continue
            nav.add_widget(_label(f"[b]{section}[/b]", markup=True, theme_text_color="Secondary",
                                  padding=(dp(4), dp(8) if nav.children else 0, 0, dp(2))))
            for category in categories:
                nav.add_widget(self._category_button(category))
        self.nav_scroll = nav_scroll = scrolling(nav)
        nav_scroll.size_hint_x, nav_scroll.width = None, dp(164)
        body.add_widget(nav_scroll)
        self.category_area = MDBoxLayout()
        body.add_widget(self.category_area)
        self.add_widget(body)
        # Options that only apply while a switch is on (enabled_by) are greyed out while it's off.
        for name, option in self.options.items():
            switch = getattr(option, "enabled_by", None)
            if switch in self.inputs:
                def follow(_switch, active, name=name):
                    self.inputs[name].disabled = not active
                self.inputs[switch].bind(active=follow)
                follow(self.inputs[switch], self.inputs[switch].active)

        self.show_category(saved.get("category") if saved.get("category") in self.categories
                           else next(iter(self.categories)))
        self._show_preset_info()
        self._update_modified()

    def _add_transporters(self, form: MDBoxLayout, saved_values: Dict[str, Any]) -> None:
        """Randovania's Transporters page: the mode, and which transporter pairs it shuffles."""
        from worlds.metroid_dread.Logic import load_logic
        mode_option = self.options["transporter_mode"]
        form.add_widget(self._option_row("transporter_mode", mode_option,
                                         saved_values.get("transporter_mode", mode_option.default),
                                         label=" ", label_width=dp(1)))
        mode = self.inputs["transporter_mode"]
        description = _label(" ", theme_text_color="Secondary", padding=(0, dp(4), 0, dp(8)))
        form.add_widget(description)

        option = self.options["transporters_to_randomize"]
        chosen = set(option.from_any(saved_values.get("transporters_to_randomize", option.default)).value)
        widget = StartingAreaInput(self._changed)
        self.inputs["transporters_to_randomize"] = widget
        defaults = {t["name"]: t["default"] for t in load_logic()["transporters"]}
        form.add_widget(_label("[b]Transporters to randomize[/b]", markup=True))
        rows = []
        for pair in sorted(option.valid_keys):
            box = MDCheckbox(size_hint=(None, None), size=(dp(32), dp(32)), pos_hint={"center_y": 0.5})
            box.active = pair in chosen
            box.bind(active=lambda *_: widget.on_change())
            # The other end follows (greyed), as on Randovania's page.
            reverse = MDCheckbox(size_hint=(None, None), size=(dp(32), dp(32)), pos_hint={"center_y": 0.5},
                                 disabled=True, active=box.active)
            box.bind(active=lambda _, active, reverse=reverse: setattr(reverse, "active", active))
            widget.boxes[pair] = box
            row = MDBoxLayout(orientation="horizontal", spacing=dp(6), size_hint_y=None, height=dp(30))
            row.add_widget(box)
            row.add_widget(_label(pair, pos_hint={"center_y": 0.5}))
            row.add_widget(reverse)
            row.add_widget(_label(defaults[pair], theme_text_color="Secondary", pos_hint={"center_y": 0.5}))
            rows.append((box, row))
            form.add_widget(row)

        def follow_mode(*_):
            index = int(mode.value)
            description.text = "Controls where each transporter connects to.\n\n" + TRANSPORTER_MODE_TEXT[index]
            for box, _ in rows:
                box.disabled = index == 0          # nothing is shuffled with the original connections
        mode.bind(value=follow_mode)
        follow_mode()

    def _add_door_locks(self, form: MDBoxLayout, saved_values: Dict[str, Any]) -> None:
        """Randovania's Door Locks page: the mode, the locks to change and the locks to change them to."""
        from worlds.metroid_dread.Logic import load_logic
        distributor = load_logic()["door_distributor"]
        unlocked, closed = distributor["unlocked"], distributor["locked"]
        mode_option = self.options["door_lock_mode"]
        form.add_widget(self._option_row("door_lock_mode", mode_option,
                                         saved_values.get("door_lock_mode", mode_option.default),
                                         label="Randomization Mode"))
        mode = self.inputs["door_lock_mode"]
        description = _label(" ", theme_text_color="Secondary", padding=(0, dp(4), 0, dp(8)))
        form.add_widget(description)

        def order(locks) -> List[str]:
            # Randovania's order: unlocked first, closed for good last, then the locks in both lists,
            # shortest name first.
            shared = set(distributor["change_from"]) & set(distributor["change_to"])
            return sorted(locks, key=lambda lock: (lock != unlocked, lock == closed, lock not in shared,
                                                   len(lock), lock))

        columns = MDBoxLayout(orientation="horizontal", spacing=dp(24), adaptive_height=True)
        inputs = {}
        for name, title, text in (
                ("doors_to_change", "Doors to Change", "Which door locks can be changed."),
                ("change_doors_to", "Change Doors To", "Which locks a door can be changed to.")):
            option = self.options[name]
            chosen = set(option.from_any(saved_values.get(name, option.default)).value)
            widget = StartingAreaInput(self._changed)
            self.inputs[name] = inputs[name] = widget
            column = MDBoxLayout(orientation="vertical", spacing=dp(2), adaptive_height=True, pos_hint={"top": 1})
            column.add_widget(_label(f"[b]{title}[/b]", markup=True))
            column.add_widget(_label(text, theme_text_color="Secondary", padding=(0, 0, 0, dp(6))))
            for lock in order(option.valid_keys):
                box = MDCheckbox(size_hint=(None, None), size=(dp(32), dp(32)), pos_hint={"center_y": 0.5})
                box.active = lock in chosen
                box.bind(active=lambda *_, widget=widget: widget.on_change())
                widget.boxes[lock] = box
                row = MDBoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(30))
                row.add_widget(box)
                row.add_widget(_label(lock, pos_hint={"center_y": 0.5}))
                column.add_widget(row)
            columns.add_widget(column)
        form.add_widget(columns)

        def follow_mode(*_):
            index = int(mode.value)
            key = mode_option.name_lookup[mode.levels[index]]
            description.text = DOOR_MODE_TEXT[mode.levels[index]]
            for widget in inputs.values():
                for box in widget.boxes.values():
                    box.disabled = key == "unmodified"
            # As Randovania's page: By Type never changes Power Beam doors; the others can always unlock.
            from_unlocked = inputs["doors_to_change"].boxes[unlocked]
            to_unlocked = inputs["change_doors_to"].boxes[unlocked]
            if key == "by_type":
                from_unlocked.active = False
            else:
                to_unlocked.active = True
            from_unlocked.disabled = key != "individually"
            to_unlocked.disabled = key != "by_type"
        mode.bind(value=follow_mode)
        follow_mode()

    def _add_starting_area(self, form: MDBoxLayout, saved_values: Dict[str, Any]) -> None:
        """Randovania's Starting Area page: the starting places by region, with quick fills."""
        from worlds.metroid_dread.Logic import load_logic
        from worlds.metroid_dread.Options import DEFAULT_START
        option = self.options["starting_locations"]
        starts = load_logic()["start_locations"]
        chosen = set(option.from_any(saved_values.get("starting_locations", option.default)).value)
        form.add_widget(_label(
            "The area where the game starts at can be customized, being selected randomly from a list.\n\n"
            "For ease of use, you can select some pre-defined list of locations. They are:\n"
            "Default: Just Artaria - Intro Room, the vanilla location.\n"
            "Save Stations: All areas with Save Stations.\n\n"
            "WARNING: depending on the starting items that are configured, it may be impossible to start at the "
            "chosen place. Those are skipped (Random Starting Pickups can add upgrades to make one possible); "
            "if none works, the generation will fail.", theme_text_color="Secondary", padding=(0, 0, 0, dp(6))))
        widget = StartingAreaInput(self._changed)
        self.inputs["starting_locations"] = widget
        save_stations = {start["name"] for start in starts if start["node"].endswith("/Save Station")}
        quick = MDBoxLayout(orientation="horizontal", spacing=dp(12), size_hint_y=None, height=dp(36))
        quick.add_widget(_label("Quick Fill with:", size_hint_x=None, width=dp(130), pos_hint={"center_y": 0.5}))
        quick.add_widget(_button("Default", lambda: widget.set_selected({DEFAULT_START})))
        quick.add_widget(_button("Save Station", lambda: widget.set_selected(save_stations)))
        quick.add_widget(Widget())
        form.add_widget(quick)

        regions: Dict[str, List[str]] = {}
        for start in starts:
            regions.setdefault(start["name"].split(" - ", 1)[0], []).append(start["name"])
        for region, names in regions.items():
            header_box = MDCheckbox(size_hint=(None, None), size=(dp(32), dp(32)), pos_hint={"center_y": 0.5})
            header = MDBoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(34),
                                 padding=(0, dp(6), 0, 0))
            header.add_widget(header_box)
            header.add_widget(_label(f"[b]{region}[/b]", markup=True, pos_hint={"center_y": 0.5}))
            form.add_widget(header)
            syncing = [False]

            def follow(*_, names=names, header_box=header_box, syncing=syncing):
                # The region's box is ticked when all its places are, as Randovania's group box.
                syncing[0] = True
                header_box.active = all(widget.boxes[name].active for name in names)
                syncing[0] = False
                widget.on_change()

            def toggle_region(_, active, names=names, syncing=syncing):
                if not syncing[0]:
                    for name in names:
                        widget.boxes[name].active = active

            for name in names:
                box = MDCheckbox(size_hint=(None, None), size=(dp(32), dp(32)), pos_hint={"center_y": 0.5})
                box.active = name in chosen
                box.bind(active=follow)
                widget.boxes[name] = box
                row = MDBoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(30),
                                  padding=(dp(24), 0, 0, 0))
                row.add_widget(box)
                row.add_widget(_label(name.split(" - ", 1)[1], pos_hint={"center_y": 0.5}))
                form.add_widget(row)
            header_box.active = all(name in chosen for name in names)
            header_box.bind(active=toggle_region)

    def _checkbox_row(self, name: str, option: Type[Option], value: Any) -> MDBoxLayout:
        """A Toggle option as Randovania shows them: a checkbox with the option's name beside it."""
        box = MDCheckbox(size_hint=(None, None), size=(dp(32), dp(32)), pos_hint={"center_y": 0.5})
        box.active = bool(option.from_any(value).value)
        self.inputs[name] = box
        box.bind(active=lambda *_: self._changed())
        row = MDBoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(34))
        row.add_widget(box)
        row.add_widget(_label(getattr(option, "display_name", name), pos_hint={"center_y": 0.5}))
        return row

    def _add_lights(self, form: MDBoxLayout, saved_values: Dict[str, Any]) -> None:
        """Randovania's Lights page: a switch per region, and Enable All / Disable All."""
        names = [name for name in category_options("Lights") if name in self.options]
        form.add_widget(_label("If a region is enabled, every light source within it will be removed.\nThis setting "
                               "makes the game very dark, but still somewhat visible. Cosmetic: the logic doesn't "
                               "change.", theme_text_color="Secondary", padding=(0, 0, 0, dp(6))))
        buttons = MDBoxLayout(orientation="horizontal", spacing=dp(12), size_hint_y=None, height=dp(36))

        def set_all(active: bool) -> None:
            for name in names:
                self.inputs[name].active = active

        buttons.add_widget(_button("Enable All", lambda: set_all(True)))
        buttons.add_widget(_button("Disable All", lambda: set_all(False)))
        buttons.add_widget(Widget())
        form.add_widget(buttons)
        for name in names:
            option = self.options[name]
            form.add_widget(self._checkbox_row(name, option, saved_values.get(name, option.default)))

    def _category_button(self, category: str) -> MDButton:
        label = MDButtonText(text=category, theme_text_color="Custom")
        button = MDButton(label, style="text", theme_bg_color="Custom", theme_width="Custom",
                          size=(dp(150), dp(70)), radius=5, size_hint_x=None, size_hint_y=None)
        button.height = dp(34)
        button.label = label
        button.bind(on_release=lambda _: self.show_category(category))
        self.category_buttons[category] = button
        return button

    def show_category(self, category: str) -> None:
        self.category_area.clear_widgets()
        self.category_area.add_widget(self.categories[category])
        # The chosen category is highlighted in the theme's colours. (Switching a KivyMD button's
        # style instead resizes it and leaves its text the colour of its new background.)
        theme = MDApp.get_running_app().theme_cls
        for name, button in self.category_buttons.items():
            chosen = name == category
            button.md_bg_color = theme.primaryColor if chosen else (0, 0, 0, 0)
            button.label.text_color = theme.onPrimaryColor if chosen else theme.primaryColor
        # Keep the chosen category in sight in the list (after layout, for a window just opened).
        Clock.schedule_once(lambda _: self.nav_scroll.scroll_to(self.category_buttons[category], animate=False))
        self.current_category = category
        Utils.persistent_store(_STORAGE, "category", category)

    def _option_row(self, name: str, option: Type[Option], value: Any, label: Optional[str] = None,
                    label_width: float = dp(160), right: bool = False) -> MDBoxLayout:
        """
        A row for one option: its name and its input. label replaces the name; right puts the input
        at the right-hand end, as in Randovania's Pickup Pool.
        """
        row = MDBoxLayout(orientation="horizontal", spacing=dp(12), size_hint_y=None, height=dp(36))
        name_label = _label(label or getattr(option, "display_name", name), size_hint_x=None, width=label_width,
                            pos_hint={"center_y": 0.5})
        # A long name wraps; the row grows to fit it.
        name_label.bind(height=lambda _, height: setattr(row, "height", max(dp(36), height)))
        row.add_widget(name_label)
        if issubclass(option, Toggle):
            widget = MDSwitch(pos_hint={"center_y": 0.5})
            widget.active = bool(value)   # not in the constructor: its handler needs the built switch
            row.add_widget(widget)
            row.add_widget(Widget())
        elif issubclass(option, Choice) and not option.__module__.endswith("TrickOptions"):
            widget = ChoiceDropdown(option, CHOICE_LABELS.get(name),
                                    width=dp(360) if name == "transporter_mode" else
                                    dp(300) if name in CHOICE_LABELS else dp(200))
            widget.value = widget.levels.index(option.from_any(value).value)
            if right:
                row.add_widget(Widget())
            row.add_widget(widget)
            if not right:
                row.add_widget(Widget())
        elif issubclass(option, Choice):
            # A slider stepping through the trick's levels, like Randovania's (just the ones it uses).
            levels = sorted(option.name_lookup)
            widget = MDSlider(MDSliderHandle(), min=0, max=len(levels) - 1, step=1, pos_hint={"center_y": 0.5})
            widget.levels = levels
            level_label = _label(" ", size_hint_x=None, width=dp(110), pos_hint={"center_y": 0.5})

            def show_level(*_):
                level_label.text = option.name_lookup[levels[int(widget.value)]].title()

            widget.bind(value=show_level)
            widget.value = levels.index(option.from_any(value).value)
            show_level()
            row.add_widget(widget)
            row.add_widget(level_label)
        else:
            widget = ConnectBarTextInput(text=str(value), size_hint_x=None, width=dp(120),
                                         pos_hint={"center_y": 0.5})
            row.add_widget(widget)
            row.add_widget(_label(f"{option.range_start} to {option.range_end} (default {option.default})",
                                  theme_text_color="Secondary", pos_hint={"center_y": 0.5}))
        self.inputs[name] = widget
        # Re-check the form against the preset whenever the option changes.
        widget.bind(**{_changed_property(widget): lambda *_: self._changed()})
        return row

    def _add_pickups(self, form: MDBoxLayout, excluded: Set[str]) -> None:
        """
        Every pickup by area, each Shuffled or Shuffled (no progression) like in
        Randovania. The latter is Archipelago's exclude_locations. Areas are
        collapsible and start collapsed; a pickup's row is only built when its
        area is first shown.
        """
        from worlds.metroid_dread.Locations import DREAD_LOCATION_BASE, LOCATION_TABLE
        from worlds.metroid_dread.Logic import load_logic

        trick_indices = {pickup["index"] for pickup in load_logic()["trick_only_pickups"]}
        self.trick_only = {name for name, ap_id in LOCATION_TABLE.items()
                           if ap_id - DREAD_LOCATION_BASE in trick_indices}
        # The pickups set to Shuffled (no progression): what saving reads, whether or not
        # their rows have been built.
        self.no_progression_names: Set[str] = set(excluded) & set(LOCATION_TABLE)

        form.add_widget(_label(
            "Shuffled (no progression): the pickup never holds a progression or useful item, for any "
            "player, only filler. Use it to keep a skip safe. Pickups marked (needs tricks) only ever hold "
            "filler unless your trick levels reach them. Click an area to open it.", theme_text_color="Secondary"))
        # Search: typing shows only the pickups whose name contains the text.
        search_row = MDBoxLayout(orientation="horizontal", spacing=dp(12), size_hint_y=None, height=dp(36))
        search_row.add_widget(_label("Search pickups", size_hint_x=None, width=dp(160), pos_hint={"center_y": 0.5}))
        self.pickup_search = ConnectBarTextInput(pos_hint={"center_y": 0.5})
        search_row.add_widget(self.pickup_search)
        form.add_widget(search_row)
        self.pickup_list = MDBoxLayout(orientation="vertical", adaptive_height=True)
        form.add_widget(self.pickup_list)

        # By area in the table's order, then alphabetically, like Randovania.
        area_order = {area: i for i, area in enumerate(dict.fromkeys(n.split(" - ", 1)[0] for n in LOCATION_TABLE))}
        self.pickups_by_area: Dict[str, List[Tuple[str, str]]] = {}   # area -> [(name, room)]
        for name in sorted(LOCATION_TABLE, key=lambda n: (area_order[n.split(" - ", 1)[0]], n)):
            area, room = name.split(" - ", 1)
            self.pickups_by_area.setdefault(area, []).append((name, room))
        self.area_headers = {area: _AreaHeader(area, self._toggle_area) for area in self.pickups_by_area}
        self.expanded: Set[str] = set()        # areas the player opened (all start collapsed)
        self.closed_in_search: Set[str] = set()   # matching areas the player closed during a search
        self.pickup_rows: Dict[str, MDBoxLayout] = {}   # built on first show
        self.pickup_choices: Dict[str, Tuple[MDCheckbox, MDCheckbox]] = {}   # (shuffled, no progression)
        self.no_matches = _label("No pickups match your search.", theme_text_color="Secondary",
                                 padding=(0, dp(8), 0, 0))

        # Keystrokes arriving together redraw the list once.
        filter_trigger = Clock.create_trigger(lambda _: self._show_pickups())

        def search_changed(*_):
            self.closed_in_search.clear()
            filter_trigger()

        self.pickup_search.bind(text=search_changed)
        self._show_pickups()

    def _pickup_row(self, name: str, room: str) -> MDBoxLayout:
        """The pickup's row, built the first time it is shown."""
        if name in self.pickup_rows:
            return self.pickup_rows[name]
        row = MDBoxLayout(orientation="horizontal", size_hint_y=None, height=dp(32))
        row.add_widget(_label(f"{room}   (needs tricks)" if name in self.trick_only else room,
                              padding=(dp(40), 0, 0, 0), pos_hint={"center_y": 0.5}))
        choices = []
        for text, width in (("Shuffled", dp(90)), ("Shuffled (no progression)", dp(200))):
            box = MDCheckbox(group=f"pickup {name}", size_hint=(None, None), size=(dp(32), dp(32)),
                             pos_hint={"center_y": 0.5})
            row.add_widget(box)
            row.add_widget(_label(text, size_hint_x=None, width=width, pos_hint={"center_y": 0.5}))
            choices.append(box)
        shuffled, no_progression = choices
        # Set after construction, like MDSwitch: the handlers need the built widget.
        (no_progression if name in self.no_progression_names else shuffled).active = True

        def chosen(_box, active):
            (self.no_progression_names.add if active else self.no_progression_names.discard)(name)
            self._update_header(name.split(" - ", 1)[0])
            self._changed()

        no_progression.bind(active=chosen)
        self.pickup_rows[name] = row
        self.pickup_choices[name] = (shuffled, no_progression)
        return row

    def _toggle_area(self, area: str) -> None:
        if self.pickup_search.text.strip():
            self.closed_in_search.symmetric_difference_update({area})
        else:
            self.expanded.symmetric_difference_update({area})
        self._show_pickups()

    def _update_header(self, area: str, matches: Optional[int] = None) -> None:
        pickups = self.pickups_by_area[area]
        no_progression = sum(1 for name, _ in pickups if name in self.no_progression_names)
        details = [f"{matches} of {len(pickups)} match" if matches is not None else f"{len(pickups)} pickups"]
        if no_progression:
            details.append(f"{no_progression} no progression")
        self.area_headers[area].details.text = "   ".join(details)

    def _show_pickups(self) -> None:
        """
        Fill the pickup list: every area's header, and the pickups of the open
        ones. While searching, only areas with matches are listed, open, showing
        just their matching pickups.
        """
        query = self.pickup_search.text.strip().lower()
        self.pickup_list.clear_widgets()
        for area, pickups in self.pickups_by_area.items():
            if query:
                shown = [(name, room) for name, room in pickups if query in name.lower()]
                if not shown:
                    continue
                is_open = area not in self.closed_in_search
            else:
                shown, is_open = pickups, area in self.expanded
            header = self.area_headers[area]
            header.set_open(is_open)
            self._update_header(area, len(shown) if query else None)
            self.pickup_list.add_widget(header)
            if is_open:
                for name, room in shown:
                    self.pickup_list.add_widget(self._pickup_row(name, room))
        if not self.pickup_list.children:
            self.pickup_list.add_widget(self.no_matches)

    # ── Presets ──────────────────────────────────────────────────────────────

    @property
    def presets(self) -> List[str]:
        """Every preset's name: the built-in ones, then the player's own."""
        return [*self.builtin_presets, *self.custom_presets]

    def _preset_values(self, name: str) -> Dict[str, Any]:
        if name in self.custom_presets:
            return self.custom_presets[name].get("options", {})
        return self.builtin_presets.get(name, {})

    def _preset_description(self, name: str) -> str:
        if name in self.custom_presets:
            return self.custom_presets[name].get("description", "")
        return self.builtin_descriptions.get(name, "")

    def _store_custom_presets(self) -> None:
        # A copy, forced: Archipelago caches the storage, so it would otherwise see no change.
        Utils.persistent_store(_STORAGE, "custom_presets", copy.deepcopy(self.custom_presets), force_store=True)

    def _open_preset_menu(self) -> None:
        items = [{"text": name, "on_release": lambda name=name: self._choose_preset(name)} for name in self.presets]
        self._preset_menu = MDDropdownMenu(caller=self.preset_button, items=items, position="bottom")
        self._preset_menu.open()

    def _choose_preset(self, name: str) -> None:
        self._preset_menu.dismiss()
        self.apply_preset(name)

    def apply_preset(self, name: str) -> None:
        """Set every option and pickup to the preset's values (the defaults where it says nothing)."""
        preset = self._preset_values(name)
        for option_name, option in self.options.items():
            value = option.from_any(preset.get(option_name, option.default)).value
            widget = self.inputs[option_name]
            if issubclass(option, Toggle):
                widget.active = bool(value)
            elif issubclass(option, Choice):
                widget.value = widget.levels.index(value)
            elif issubclass(option, OptionSet):
                widget.set_selected(value)
            else:
                widget.text = str(value)
        self.no_progression_names = set(preset.get("exclude_locations", []))
        # Rows already built show the new choices; the others are built from the set when shown.
        for pickup, (shuffled, no_progression) in self.pickup_choices.items():
            (no_progression if pickup in self.no_progression_names else shuffled).active = True
        self._show_pickups()
        self.preset_name = name
        self._show_preset_info()
        self._update_modified()
        self.status.text = f'Applied the "{name}" preset. Change anything you like, then save the YAML.'

    def _form_matches(self, values: Dict[str, Any]) -> bool:
        """Whether the form holds exactly these option values."""
        error, form = self._read_form()
        if error:
            return False
        try:
            return (all(option.from_any(form.get(name, option.default)).value
                        == option.from_any(values.get(name, option.default)).value
                        for name, option in self.options.items())
                    and set(form.get("exclude_locations", [])) == set(values.get("exclude_locations", [])))
        except Exception:
            return False

    def _update_modified(self) -> None:
        """Mark the preset as modified while the form differs from it, like Randovania."""
        self.modified = not self._form_matches(self._preset_values(self.preset_name))
        if getattr(self, "pickup_pool", None):
            self.pickup_pool.update()   # its pool total and expansion summaries
        self.preset_text.text = f"{self.preset_name} (modified)" if self.modified else self.preset_name

    # The Preset Info page: the preset's name and description, editable for the player's own presets.

    def _add_preset_info(self, form: MDBoxLayout) -> None:
        self.preset_info_note = _label(theme_text_color="Secondary", padding=(0, 0, 0, dp(8)))
        form.add_widget(self.preset_info_note)
        name_row = MDBoxLayout(orientation="horizontal", spacing=dp(12), size_hint_y=None, height=dp(36))
        name_row.add_widget(_label("Name", size_hint_x=None, width=dp(160), pos_hint={"center_y": 0.5}))
        self.preset_name_field = ConnectBarTextInput(pos_hint={"center_y": 0.5})
        self.preset_name_field.bind(on_text_validate=lambda *_: self._rename_preset(),
                                    focus=lambda _, focused: None if focused else self._rename_preset())
        name_row.add_widget(self.preset_name_field)
        form.add_widget(name_row)
        form.add_widget(_label("Description", padding=(0, dp(8), 0, 0)))
        self.description_field = MDTextField(multiline=True, mode="outlined")
        self.description_field.bind(text=lambda *_: self._description_changed())
        form.add_widget(self.description_field)

    def _show_preset_info(self) -> None:
        name = self.preset_name
        custom = name in self.custom_presets
        self.preset_name_field.text = name
        self.description_field.text = self._preset_description(name)
        self.preset_name_field.disabled = self.description_field.disabled = not custom
        self.preset_info_note.text = (
            "Your own preset: change its name and description here. Manage preset > Save changes keeps "
            "changed options." if custom else
            "A built-in preset, which can't be changed. Manage preset > Save as new preset makes your own "
            "copy, with its own name and description.")

    def _name_problem(self, name: str) -> Optional[str]:
        if not name:
            return "A preset needs a name."
        if name.lower() in (preset.lower() for preset in self.presets):
            return f'There is already a preset called "{name}".'
        return None

    def _unique_name(self, name: str) -> str:
        taken = {preset.lower() for preset in self.presets}
        number = 2
        unique = name
        while unique.lower() in taken:
            unique = f"{name} ({number})"
            number += 1
        return unique

    def _rename_preset(self) -> None:
        old, new = self.preset_name, self.preset_name_field.text.strip()
        if old not in self.custom_presets or new == old:
            return
        problem = None if new.lower() == old.lower() else self._name_problem(new)
        if problem:
            self.status.text = problem
            self.preset_name_field.text = old
            return
        # Rebuilt to keep the presets' order.
        self.custom_presets = {(new if name == old else name): preset for name, preset in self.custom_presets.items()}
        self.preset_name = new
        self._store_custom_presets()
        self._update_modified()
        self.status.text = f'Renamed the "{old}" preset to "{new}".'

    def _description_changed(self) -> None:
        preset = self.custom_presets.get(self.preset_name)
        if preset is not None and preset.get("description", "") != self.description_field.text:
            preset["description"] = self.description_field.text
            self._store_custom_presets()

    # The Manage preset menu: save, delete, share and import.

    def _open_manage_menu(self) -> None:
        actions: List[Tuple[str, Callable[[], None]]] = [("Save as new preset", self.save_as_new_preset)]
        if self.preset_name in self.custom_presets:
            if self.modified:
                actions.append(("Save changes", self.save_preset_changes))
            actions.append(("Delete preset", self._confirm_delete))
        actions += [("Copy as text (to share)", self.copy_preset),
                    ("Paste a shared preset", self.paste_preset),
                    ("Export to file", self.export_preset),
                    ("Export as Randovania preset (.rdvpreset)", self.export_rdvpreset),
                    ("Import from file (also .rdvpreset)", self.import_preset_file)]
        items = [{"text": text, "on_release": lambda action=action: self._manage(action)} for text, action in actions]
        self._manage_menu = MDDropdownMenu(caller=self.manage_button, items=items, position="bottom")
        self._manage_menu.open()

    def _manage(self, action: Callable[[], None]) -> None:
        self._manage_menu.dismiss()
        action()

    def _form_values(self) -> Optional[Dict[str, Any]]:
        """The form's option values, or None (with the problem shown) if one isn't valid."""
        error, values = self._read_form()
        if error:
            self.status.text = error
            return None
        return values

    def _add_custom_preset(self, name: str, description: str, values: Dict[str, Any]) -> None:
        self.custom_presets[name] = {"description": description, "options": values}
        self._store_custom_presets()

    def save_as_new_preset(self) -> None:
        values = self._form_values()
        if values is None:
            return
        name = self._unique_name("My preset" if self.preset_name == DEFAULT_PRESET else f"{self.preset_name} copy")
        self._add_custom_preset(name, self._preset_description(self.preset_name), values)
        self.preset_name = name
        self._show_preset_info()
        self._update_modified()
        self.show_category(PRESET_DESCRIPTION)
        self.status.text = f'Saved these options as the "{name}" preset. Give it a name and a description here.'

    def save_preset_changes(self) -> None:
        values = self._form_values()
        if values is None:
            return
        self.custom_presets[self.preset_name]["options"] = values
        self._store_custom_presets()
        self._update_modified()
        self.status.text = f'Saved the changes to the "{self.preset_name}" preset.'

    def _confirm_delete(self) -> None:
        from kvui import ButtonsPrompt
        name = self.preset_name

        def answer(choice: str) -> None:
            dialog.dismiss()
            if choice == "Delete":
                self.delete_preset(name)

        dialog = ButtonsPrompt("Delete preset", f'Delete the "{name}" preset? This can\'t be undone.',
                               answer, "Delete", "Cancel")
        dialog.open()

    def delete_preset(self, name: str) -> None:
        """Forget the preset; the options stay as they are."""
        self.custom_presets.pop(name, None)
        self._store_custom_presets()
        if self.preset_name == name:
            self.preset_name = DEFAULT_PRESET
            self._show_preset_info()
            self._update_modified()
        self.status.text = f'Deleted the "{name}" preset. The options are unchanged.'

    def _shared_preset(self) -> Optional[Dict[str, Any]]:
        """The preset as shared: what the form holds, with the preset's name and description."""
        values = self._form_values()
        if values is None:
            return None
        name = self.preset_text.text.replace(" (default)", "")
        return {"game": GAME, "name": name, "description": self._preset_description(self.preset_name),
                "options": values}

    def copy_preset(self) -> None:
        document = self._shared_preset()
        if document is None:
            return
        Clipboard.copy(share_text(document))
        self.status.text = (f'Copied the "{document["name"]}" preset as text. Paste it to a friend; they can '
                            "use Manage preset > Paste a shared preset.")

    def paste_preset(self) -> None:
        self._import(lambda: read_shared_text(Clipboard.paste() or ""), "Imported preset")

    def export_preset(self) -> None:
        document = self._shared_preset()
        if document is None:
            return
        suggest = re.sub(r'[\\/:*?"<>|]', "_", document["name"]) + PRESET_FILE
        path = Utils.save_filename("Export preset", (("Metroid Dread preset", (PRESET_FILE,)),), suggest=suggest)
        if not path:
            return
        if not path.lower().endswith(PRESET_FILE):
            path += PRESET_FILE
        pathlib.Path(path).write_text(yaml.safe_dump(document, sort_keys=False, allow_unicode=True), encoding="utf-8")
        self.status.text = f"Exported the preset to {path}"

    def export_rdvpreset(self) -> None:
        """The form as a Randovania 11.0.0 preset file, which Randovania's Import preset can open."""
        from worlds.metroid_dread.RdvPreset import RDV_FILE, to_rdvpreset
        document = self._shared_preset()
        if document is None:
            return
        rdvpreset, notes = to_rdvpreset(document["options"], document["name"], document["description"])
        suggest = re.sub(r'[\\/:*?"<>|]', "_", document["name"]) + RDV_FILE
        path = Utils.save_filename("Export Randovania preset", (("Randovania preset", (RDV_FILE,)),),
                                   suggest=suggest)
        if not path:
            return
        if not path.lower().endswith(RDV_FILE):
            path += RDV_FILE
        pathlib.Path(path).write_text(json.dumps(rdvpreset, indent=4), encoding="utf-8")
        self.status.text = (f"Exported the preset for Randovania to {path}"
                            + (". Changed to fit Randovania: " + "; ".join(notes) if notes else ""))

    def import_preset_file(self) -> None:
        path = Utils.open_filename("Import preset", (("Metroid Dread preset", (PRESET_FILE,)),
                                                     ("Randovania preset", (".rdvpreset",)),
                                                     ("Player YAML", (".yaml", ".yml"))))
        if not path:
            return
        if path.lower().endswith(".rdvpreset"):
            self._import_rdvpreset(path)
        else:
            self._import(lambda: yaml.safe_load(pathlib.Path(path).read_text(encoding="utf-8-sig")),
                         pathlib.Path(path).stem)

    def _import_rdvpreset(self, path: str) -> None:
        """A Randovania preset file's settings as one of the player's presets; says which didn't fit."""
        from worlds.metroid_dread.RdvPreset import from_rdvpreset
        try:
            name, description, values, notes = from_rdvpreset(
                json.loads(pathlib.Path(path).read_text(encoding="utf-8-sig")))
        except Exception as exc:
            self.status.text = f"That isn't a Randovania Metroid Dread preset: {exc}"
            return
        description = re.sub(r"<br\s*/?>", "\n", description)
        self._import(lambda: {"game": GAME, "name": name, "description": description, "options": values},
                     pathlib.Path(path).stem)
        if notes and self.status.text.startswith("Imported"):
            self.status.text += (" These Randovania settings have no option here and weren't imported: "
                                 + "; ".join(notes) + ".")

    def _import(self, read: Callable[[], Any], fallback_name: str) -> None:
        """Add the preset that read() returns to the player's own, and choose it."""
        try:
            name, description, values = parse_preset(read(), self.options, fallback_name)
        except Exception as exc:
            self.status.text = f"That isn't a Metroid Dread preset: {exc}"
            return
        name = self._unique_name(name)
        self._add_custom_preset(name, description, values)
        self.apply_preset(name)
        self.status.text = f'Imported the "{name}" preset.'

    # ── Saving ───────────────────────────────────────────────────────────────

    def _read_form(self) -> Tuple[Optional[str], Dict[str, Any]]:
        """(error message or None, option values), checked by the options' own classes."""
        values: Dict[str, Any] = {}
        for name, option in self.options.items():
            widget = self.inputs[name]
            label = getattr(option, "display_name", name)
            if issubclass(option, Toggle):
                values[name] = bool(widget.active)
                continue
            if issubclass(option, Choice):
                level = widget.levels[int(widget.value)]
                if level != option.default:   # only changed choices, by name: "intermediate", "lenient"
                    values[name] = option.name_lookup[level]
                continue
            if issubclass(option, OptionSet):
                if not widget.selected and name == "starting_locations":
                    return f"Choose at least one {label}.", values
                values[name] = sorted(widget.selected)
                continue
            text = widget.text.strip()
            try:
                values[name] = option.from_any(int(text)).value
            except Exception:
                return f"{label} must be a whole number from {option.range_start} to {option.range_end}.", values
        excluded = sorted(self.no_progression_names)
        if excluded:
            values["exclude_locations"] = excluded
        # As the world checks: with a DNA preference, each required DNA needs a preferred location.
        if values.get("prefer_emmi") or values.get("prefer_major_bosses"):
            from worlds.metroid_dread.Locations import preferred_dna_locations
            spots = [name for name in preferred_dna_locations(values.get("prefer_emmi", False),
                                                              values.get("prefer_major_bosses", False))
                     if name not in self.no_progression_names]
            if values.get("required_dna_count", 0) > len(spots):
                return (f"Required Metroid DNA can be at most {len(spots)} with these Prefer options (the "
                        "preferred locations, minus any set to no progression). Turn both off to shuffle "
                        "DNA anywhere."), values
        return None, values

    def save_yaml(self) -> None:
        name = self.name_field.text.strip()
        if not name:
            self.status.text = "Enter your player name (the slot name in the multiworld)."
            return
        if len(name) > MAX_NAME_LENGTH:
            self.status.text = f"The player name can be at most {MAX_NAME_LENGTH} characters."
            return
        error, values = self._read_form()
        if error:
            self.status.text = error
            return

        Utils.persistent_store(_STORAGE, "player_name", name)
        Utils.persistent_store(_STORAGE, "options", values)
        Utils.persistent_store(_STORAGE, "preset", self.preset_name)
        path = Utils.save_filename("Save player YAML", (("YAML", (".yaml",)),), suggest=f"{name}.yaml")
        if not path:
            return
        if not path.lower().endswith((".yaml", ".yml")):
            path += ".yaml"
        write_player_yaml(pathlib.Path(path), name, values)
        self.status.text = f"Saved {path}"
        # Each no-progression pickup needs a filler item; Metroid Dread's pool has about 58 (fewer
        # with Metroid DNA), and other games' filler may help. Too many and generation fails.
        no_progression = len(values.get("exclude_locations", []))
        if no_progression > 50:
            self.status.text += (f"\nNote: {no_progression} pickups are shuffled with no progression. If the "
                                 "multiworld hasn't enough filler items for them, generation will fail.")
        logger.info("Saved player YAML: %s", path)


def write_player_yaml(path: pathlib.Path, name: str, values: Dict[str, Any]) -> None:
    """Write an Archipelago player file for Metroid Dread."""
    document = {
        "name": name,
        "game": GAME,
        "description": "Made with the Metroid Dread Client",
        GAME: values,
    }
    path.write_text(yaml.safe_dump(document, sort_keys=False, allow_unicode=True), encoding="utf-8")


def share_text(document: Dict[str, Any]) -> str:
    """A preset as one line of text, to paste in a chat."""
    data = zlib.compress(json.dumps(document, separators=(",", ":")).encode("utf-8"), 9)
    return SHARE_PREFIX + base64.urlsafe_b64encode(data).decode("ascii")


def read_shared_text(text: str) -> Any:
    """The preset in text from share_text(), or pasted as YAML."""
    text = "".join(text.split()) if text.strip().startswith(SHARE_PREFIX) else text.strip()
    if not text:
        raise ValueError("there's no text on the clipboard.")
    if text.startswith(SHARE_PREFIX):
        try:
            return json.loads(zlib.decompress(base64.urlsafe_b64decode(text[len(SHARE_PREFIX):])))
        except Exception:
            raise ValueError("the shared text is incomplete or damaged.") from None
    return yaml.safe_load(text)


def parse_preset(document: Any, options: Dict[str, Type[Option]],
                 fallback_name: str) -> Tuple[str, str, Dict[str, Any]]:
    """
    (name, description, option values) from a shared or exported preset, or
    from a player YAML's Metroid Dread options. Raises ValueError if it isn't one.
    """
    from worlds.metroid_dread.Locations import LOCATION_TABLE
    if not isinstance(document, dict):
        raise ValueError("it has no options.")
    if isinstance(document.get("options"), dict):          # our preset format
        if document.get("game", GAME) != GAME:
            raise ValueError(f"it's for {document['game']}.")
        name, values = str(document.get("name") or fallback_name), document["options"]
    elif isinstance(document.get(GAME), dict):              # a player YAML
        name, values = fallback_name, document[GAME]
    else:
        raise ValueError("it has no options.")
    cleaned: Dict[str, Any] = {}
    for key, value in values.items():
        if key in options:
            try:
                options[key].from_any(value)
            except Exception:
                label = getattr(options[key], "display_name", key)
                raise ValueError(f"{label} can't be {value!r}.") from None
            cleaned[key] = value
        elif key == "exclude_locations" and isinstance(value, list):
            cleaned[key] = [location for location in value if location in LOCATION_TABLE]
    return name.strip()[:60] or fallback_name, str(document.get("description") or ""), cleaned
