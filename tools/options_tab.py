"""
The client's Options tab: choose a player name and Metroid Dread's options,
and save them as the player YAML to send to the host. The form is built from
the world's own option classes, so it always matches the world.
"""
from __future__ import annotations

import inspect
import pathlib
from typing import Any, Dict, Optional, Set, Tuple, Type

import yaml
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.widget import Widget
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDButton, MDButtonText
from kivymd.uix.label import MDLabel
from kivy.uix.scrollview import ScrollView
from kivymd.uix.selectioncontrol import MDCheckbox, MDSwitch

import Utils
from CommonClient import logger
from kvui import ConnectBarTextInput
from Options import Option, Range, Toggle

GAME = "Metroid Dread"
MAX_NAME_LENGTH = 16   # Archipelago's limit for slot names
_STORAGE = "metroid_dread"


def dread_options() -> Dict[str, Type[Option]]:
    """
    The options a Dread player sets: those defined by the world, plus Death Link.
    Archipelago's common options (item links, local items, ...) are left to the
    YAML for players who want them.
    """
    from worlds.metroid_dread import Options as dread
    # type_hints resolves the annotations, which Archipelago's Options module leaves as strings.
    options = {name: option for name, option in dread.MetroidDreadOptions.type_hints.items()
               if issubclass(option, (Range, Toggle))
               and (option.__module__ == dread.__name__ or name == "death_link")}
    if "death_link" in options:
        options["death_link"] = options.pop("death_link")   # after the Dread options
    return options


def _button(text: str, on_press, width: float = dp(140)) -> MDButton:
    button = MDButton(MDButtonText(text=text), style="filled", size=(width, dp(70)),
                      size_hint_x=None, size_hint_y=None, radius=5, pos_hint={"center_y": 0.5})
    button.height = dp(30)
    button.bind(on_press=lambda _: on_press())
    return button


def _label(text: str = "", **kwargs) -> MDLabel:
    return MDLabel(text=text, adaptive_height=True, **kwargs)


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
        self.status = _label(" ")   # an empty label would keep Kivy's default 100px height
        self.add_widget(self.status)

        form = MDBoxLayout(orientation="vertical", spacing=dp(6), adaptive_height=True)
        self.inputs: Dict[str, Widget] = {}
        for name, option in self.options.items():
            value = saved_values.get(name, option.default)
            form.add_widget(self._option_row(name, option, value))
            form.add_widget(_label(inspect.cleandoc(option.__doc__ or ""), theme_text_color="Secondary",
                                   padding=(dp(172), 0, 0, dp(8))))
        self._add_pickups(form, set(saved_values.get("exclude_locations", [])))
        form.add_widget(_label(
            "Save the YAML and send it to whoever generates the multiworld. They also need the "
            "metroid_dread.apworld file installed in their Archipelago.", theme_text_color="Secondary"))
        scroll = ScrollView(do_scroll_x=False)
        scroll.add_widget(form)
        self.add_widget(scroll)

    def _option_row(self, name: str, option: Type[Option], value: Any) -> MDBoxLayout:
        row = MDBoxLayout(orientation="horizontal", spacing=dp(12), size_hint_y=None, height=dp(36))
        row.add_widget(_label(getattr(option, "display_name", name), size_hint_x=None, width=dp(160),
                              pos_hint={"center_y": 0.5}))
        if issubclass(option, Toggle):
            widget = MDSwitch(pos_hint={"center_y": 0.5})
            widget.active = bool(value)   # not in the constructor: its handler needs the built switch
            row.add_widget(widget)
            row.add_widget(Widget())
        else:
            widget = ConnectBarTextInput(text=str(value), size_hint_x=None, width=dp(120),
                                         pos_hint={"center_y": 0.5})
            row.add_widget(widget)
            row.add_widget(_label(f"{option.range_start} to {option.range_end} (default {option.default})",
                                  theme_text_color="Secondary", pos_hint={"center_y": 0.5}))
        self.inputs[name] = widget
        return row

    def _add_pickups(self, form: MDBoxLayout, excluded: Set[str]) -> None:
        """
        Every pickup by area, each Shuffled or Shuffled (no progression) like in
        Randovania. The latter is Archipelago's exclude_locations.
        """
        from worlds.metroid_dread.Locations import DREAD_LOCATION_BASE, LOCATION_TABLE
        from worlds.metroid_dread.Logic import load_logic

        trick_indices = {pickup["index"] for pickup in load_logic()["trick_only_pickups"]}
        self.trick_only = {name for name, ap_id in LOCATION_TABLE.items()
                           if ap_id - DREAD_LOCATION_BASE in trick_indices}
        self.no_progression: Dict[str, MDCheckbox] = {}

        form.add_widget(_label("[b]Pickups[/b]", markup=True, padding=(0, dp(12), 0, 0)))
        form.add_widget(_label(
            "Shuffled (no progression): the pickup never holds a progression or useful item, for any "
            "player, only filler. Use it to keep a skip safe. Pickups that need tricks are always "
            "shuffled with no progression.", theme_text_color="Secondary"))
        # Search: typing shows only the pickups whose name contains the text.
        search_row = MDBoxLayout(orientation="horizontal", spacing=dp(12), size_hint_y=None, height=dp(36))
        search_row.add_widget(_label("Search pickups", size_hint_x=None, width=dp(160), pos_hint={"center_y": 0.5}))
        self.pickup_search = ConnectBarTextInput(pos_hint={"center_y": 0.5})
        search_row.add_widget(self.pickup_search)
        form.add_widget(search_row)
        self.pickup_list = MDBoxLayout(orientation="vertical", adaptive_height=True)
        form.add_widget(self.pickup_list)
        # Keystrokes arriving together redraw the list once.
        filter_trigger = Clock.create_trigger(lambda _: self._show_pickups())
        self.pickup_search.bind(text=lambda *_: filter_trigger())

        # Every row is built once and kept, so its choice survives filtering.
        # By area in the table's order, then alphabetically, like Randovania.
        area_order = {area: i for i, area in enumerate(dict.fromkeys(n.split(" - ", 1)[0] for n in LOCATION_TABLE))}
        self.pickup_rows: Dict[str, list[tuple[str, MDBoxLayout]]] = {}   # area -> [(name, row)]
        self.area_headers: Dict[str, MDLabel] = {}
        for name in sorted(LOCATION_TABLE, key=lambda n: (area_order[n.split(" - ", 1)[0]], n)):
            area, room = name.split(" - ", 1)
            if area not in self.area_headers:
                self.area_headers[area] = _label(f"[b]{area}[/b]", markup=True, padding=(0, dp(8), 0, 0))
                self.pickup_rows[area] = []
            locked = name in self.trick_only
            row = MDBoxLayout(orientation="horizontal", size_hint_y=None, height=dp(32))
            row.add_widget(_label(f"{room}   (needs tricks)" if locked else room,
                                  padding=(dp(16), 0, 0, 0), pos_hint={"center_y": 0.5}))
            choices = []
            for text, width in (("Shuffled", dp(90)), ("Shuffled (no progression)", dp(200))):
                box = MDCheckbox(group=f"pickup {name}", size_hint=(None, None), size=(dp(32), dp(32)),
                                 pos_hint={"center_y": 0.5}, disabled=locked)
                row.add_widget(box)
                row.add_widget(_label(text, size_hint_x=None, width=width, pos_hint={"center_y": 0.5}))
                choices.append(box)
            shuffled, no_progression = choices
            # Set after construction, like MDSwitch: the handlers need the built widget.
            (no_progression if locked or name in excluded else shuffled).active = True
            self.pickup_rows[area].append((name, row))
            self.no_progression[name] = no_progression
        self.no_matches = _label("No pickups match your search.", theme_text_color="Secondary",
                                 padding=(0, dp(8), 0, 0))
        self._show_pickups()

    def _show_pickups(self) -> None:
        """Fill the pickup list with the pickups matching the search (all when it's empty)."""
        query = self.pickup_search.text.strip().lower()
        self.pickup_list.clear_widgets()
        for area, rows in self.pickup_rows.items():
            matches = [row for name, row in rows if query in name.lower()]
            if matches:
                self.pickup_list.add_widget(self.area_headers[area])
                for row in matches:
                    self.pickup_list.add_widget(row)
        if not self.pickup_list.children:
            self.pickup_list.add_widget(self.no_matches)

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
            text = widget.text.strip()
            try:
                values[name] = option.from_any(int(text)).value
            except Exception:
                return f"{label} must be a whole number from {option.range_start} to {option.range_end}.", values
        # The trick-only pickups are excluded by the world itself.
        excluded = sorted(name for name, box in self.no_progression.items()
                          if box.active and name not in self.trick_only)
        if excluded:
            values["exclude_locations"] = excluded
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
        path = Utils.save_filename("Save player YAML", (("YAML", (".yaml",)),), suggest=f"{name}.yaml")
        if not path:
            return
        if not path.lower().endswith((".yaml", ".yml")):
            path += ".yaml"
        write_player_yaml(pathlib.Path(path), name, values)
        self.status.text = f"Saved {path}"
        # Each no-progression pickup needs a filler item; Metroid Dread's pool has about 58 (fewer
        # with Metroid DNA), and other games' filler may help. Too many and generation fails.
        no_progression = len(values.get("exclude_locations", [])) + len(self.trick_only)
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
