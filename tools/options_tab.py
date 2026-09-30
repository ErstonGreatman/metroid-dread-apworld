"""
The client's Options tab: choose a player name and Metroid Dread's options,
and save them as the player YAML to send to the host. The form is built from
the world's own option classes, so it always matches the world.
"""
from __future__ import annotations

import inspect
import pathlib
from typing import Any, Dict, Optional, Tuple, Type

import yaml
from kivy.metrics import dp
from kivy.uix.widget import Widget
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDButton, MDButtonText
from kivymd.uix.label import MDLabel
from kivymd.uix.scrollview import MDScrollView
from kivymd.uix.selectioncontrol import MDSwitch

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
        form.add_widget(_label(
            "Save the YAML and send it to whoever generates the multiworld. They also need the "
            "metroid_dread.apworld file installed in their Archipelago.", theme_text_color="Secondary"))
        scroll = MDScrollView(do_scroll_x=False)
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
