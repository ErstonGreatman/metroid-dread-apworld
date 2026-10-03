"""
The Options tab's Pickup Pool page, laid out like Randovania's: how many items the pool holds,
Random Starting Pickups and Pickup style at the top, then the upgrades by group (Beams, Morph Ball,
...), each group collapsible, with its progressive items' checkboxes and its expansions (ammo per
pickup and number of pickups). A ticked progressive item shows as one row in place of the upgrades
it replaces; its drop-down sets all of them, whose own options are what the YAML holds.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Tuple

from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.widget import Widget
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDIcon, MDLabel
from kivymd.uix.selectioncontrol import MDCheckbox

from kvui import ConnectBarTextInput

if TYPE_CHECKING:
    from options_tab import OptionsTab

# Each group, in Randovania's order, lists:
#   ("item", upgrade)                         an upgrade's row
#   ("chain", progressive item)               its upgrades, or itself when ticked (checkbox at the end)
#   ("with", upgrade, option, suffix)         an upgrade's row with what it comes with ("2 Power Bombs")
#   ("missiles",)                             the Missiles row: how many Samus starts with
#   ("count", option, label, suffix, note)    a number of pickups
#   ("number", option, label)                 a plain number
#   ("box", title, ammo option, unit, count option, summary)   an expansion's ammo and pickups
GROUPS: List[Tuple[str, List[tuple]]] = [
    ("Beams", [("chain", "Progressive Beam"), ("chain", "Progressive Charge Beam"), ("item", "Grapple Beam")]),
    ("Morph Ball", [("item", "Morph Ball"), ("chain", "Progressive Bomb"),
                    ("with", "Power Bomb", "power_bomb_ammo", "Power Bombs"),
                    ("box", "Power Bomb Tanks", "power_bomb_tank_ammo", "Power Bombs", "power_bomb_tank_count",
                     "power_bombs")]),
    ("Miscellaneous", [("item", "Spider Magnet"), ("item", "Speed Booster"), ("chain", "Progressive Spin"),
                       ("item", "Screw Attack"),
                       ("count", "speed_booster_upgrade_count", "Speed Booster Upgrade", "shuffled copies",
                        "Each Speed Booster Upgrade reduces the amount of time Speed Booster takes to charge by "
                        "~0.25 seconds. Due to game limitations, the minimum allowed charge time is approximately "
                        "0.5 seconds.")]),
    ("Missile", [("missiles",), ("chain", "Progressive Missile"), ("item", "Storm Missile"),
                 ("box", "Missile Tanks", "missile_tank_ammo", "Missiles", "missile_tank_count", "missiles"),
                 ("box", "Missile+ Tanks", "missile_plus_tank_ammo", "Missiles", "missile_plus_tank_count",
                  "missiles_plus")]),
    ("Aeion", [("item", "Phantom Cloak"), ("with", "Flash Shift", "flash_shift_upgrades_included", "Flash Shift Upgrade"),
               ("item", "Pulse Radar"),
               ("box", "Flash Shift Upgrades", "flash_shift_upgrade_amount", "Flash Shift Upgrade",
                "flash_shift_upgrade_count", "flash")]),
    ("Suit", [("chain", "Progressive Suit")]),
    ("Energy Tanks", [("number", "starting_energy_tanks", "Starting Energy Tank"),
                      ("number", "shuffled_energy_tanks", "Shuffled Energy Tank"),
                      ("number", "starting_energy_parts", "Starting Energy Part"),
                      ("number", "shuffled_energy_parts", "Shuffled Energy Part")]),
]
# Randovania's checkbox wording.
CHAIN_LABELS = {
    "Progressive Beam": "Use progressive Wide Beam -> Plasma Beam -> Wave Beam",
    "Progressive Charge Beam": "Use progressive Charge Beam -> Diffusion Beam",
    "Progressive Bomb": "Use progressive Bomb -> Cross Bomb",
    "Progressive Spin": "Use progressive Spin Boost -> Space Jump",
    "Progressive Missile": "Use progressive Super Missile -> Ice Missile",
    "Progressive Suit": "Use progressive Varia Suit -> Gravity Suit",
}
ROW_LABEL_WIDTH = dp(260)
NUMBER_LABEL_WIDTH = dp(380)   # rows with just a number at the end have room for a longer label
WITH_LABEL_WIDTH = dp(120)     # rows with a number and a drop-down have less
LOCATIONS = 149


def _label(text: str = " ", **kwargs) -> MDLabel:
    return MDLabel(text=text or " ", adaptive_height=True, **kwargs)


def _row(*widgets: Widget, height: float = dp(36)) -> MDBoxLayout:
    row = MDBoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=height)
    for widget in widgets:
        row.add_widget(widget)
    return row


class _GroupHeader(ButtonBehavior, MDBoxLayout):
    """A group's heading, which opens or closes it, like Randovania's."""

    def __init__(self, title: str, on_toggle: Callable[[], None]) -> None:
        super().__init__(orientation="horizontal", spacing=dp(6), size_hint_y=None, height=dp(34),
                         padding=(0, dp(6), 0, 0))
        self.chevron = MDIcon(icon="chevron-down", size_hint_x=None, width=dp(24), pos_hint={"center_y": 0.5})
        self.add_widget(self.chevron)
        self.add_widget(_label(f"[b]{title}[/b]", markup=True, pos_hint={"center_y": 0.5}))
        self.bind(on_release=lambda *_: on_toggle())


class PickupPoolPage:
    """Builds the page into form and keeps its progressive rows and totals in step with the options."""

    def __init__(self, tab: "OptionsTab", form: MDBoxLayout, saved: Dict[str, Any]) -> None:
        from worlds.metroid_dread.Items import PROGRESSIVE_ITEMS
        from worlds.metroid_dread.Options import PICKUP_OPTIONS, PROGRESSIVE_OPTIONS
        self.tab = tab
        self.saved = saved
        self.members = PROGRESSIVE_ITEMS
        self.option_of = {item: option for option, item in PICKUP_OPTIONS.items()}
        self.toggle_of = {item: option for option, (item, _) in PROGRESSIVE_OPTIONS.items()}
        self.summaries: Dict[str, MDLabel] = {}

        # ── Items in pool ─────────────────────────────────────────────────────────
        self.pool_total = _label(" ", halign="center", font_style="Title")
        form.add_widget(self.pool_total)
        self.pool_note = _label(f"If there are fewer than {LOCATIONS} pickups, the rest of the pickup locations "
                                "will contain 'Nothing' pickups.", halign="center", theme_text_color="Secondary",
                                padding=(0, 0, 0, dp(6)))
        form.add_widget(self.pool_note)

        # ── Random Starting Pickups, Pickup style ────────────────────────────────
        form.add_widget(_label("[b]Random Starting Pickups[/b]", markup=True))
        form.add_widget(_label("Randovania will add additional starting pickups if necessary to make the game "
                               "possible.\nThe first value controls how many pickups are always added.\nThe second "
                               "value controls how many pickups can be given before it fails to generate.",
                               theme_text_color="Secondary"))
        form.add_widget(self._number_row("minimum_random_starting_pickups", "Start with at least this many pickups:"))
        form.add_widget(self._number_row("maximum_random_starting_pickups", "Start with at most this many pickups:"))
        form.add_widget(_label("[b]Pickup style[/b]", markup=True, padding=(0, dp(10), 0, 0)))
        form.add_widget(self._option_row("pickup_model_style", " ", dp(1)))
        form.add_widget(_label("When hiding some part of the pickup, it's replaced with:", theme_text_color="Secondary"))
        form.add_widget(self._option_row("pickup_model_data_source", " ", dp(1)))
        style, source = tab.inputs["pickup_model_style"], tab.inputs["pickup_model_data_source"]

        def follow_style(*_):
            source.disabled = int(style.value) == 0   # all visible: nothing is replaced
        style.bind(value=follow_style)
        follow_style()

        # ── The groups ───────────────────────────────────────────────────────────
        self.rows: Dict[Any, Widget] = {}                 # entry key -> its row, built once
        self.chain_rows: Dict[str, MDBoxLayout] = {}
        self.chain_choices: Dict[str, Any] = {}
        self.fills: List[Callable[[], None]] = []
        for title, entries in GROUPS:
            body = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(4))
            chains = [entry[1] for entry in entries if entry[0] == "chain"]
            for entry in entries:
                self._build(entry)
            checkboxes = [self._checkbox(chain) for chain in chains]
            # Expansion boxes go after the checkboxes, as in Randovania.
            boxes = [self.rows[entry] for entry in entries if entry[0] == "box"]

            def fill(body=body, entries=entries, checkboxes=checkboxes, boxes=boxes) -> None:
                body.clear_widgets()
                for entry in entries:
                    if entry[0] == "box":
                        continue
                    if entry[0] == "chain" and tab.inputs[self.toggle_of[entry[1]]].active:
                        body.add_widget(self.chain_rows[entry[1]])
                    elif entry[0] == "chain":
                        for member in self.members[entry[1]]:
                            body.add_widget(self.rows[member])
                    else:
                        body.add_widget(self.rows[entry])
                for widget in checkboxes + boxes:
                    body.add_widget(widget)

            fill()
            self.fills.append(fill)
            group = MDBoxLayout(orientation="vertical", adaptive_height=True)
            header = _GroupHeader(title, lambda body=body, group=group: self._toggle_group(group, body))
            group.add_widget(header)
            group.add_widget(body)
            group.header = header
            form.add_widget(group)
        self.update()

    # ── Rows ─────────────────────────────────────────────────────────────────────

    def _option_row(self, name: str, label: Optional[str] = None, label_width: float = ROW_LABEL_WIDTH) -> MDBoxLayout:
        option = self.tab.options[name]
        return self.tab._option_row(name, option, self.saved.get(name, option.default), label=label,
                                    label_width=label_width, right=True)

    def _number(self, name: str, width: float = dp(60)) -> ConnectBarTextInput:
        """A number option's input, registered with the tab so presets and saving use it."""
        option = self.tab.options[name]
        field = ConnectBarTextInput(text=str(self.saved.get(name, option.default)), size_hint_x=None, width=width,
                                    pos_hint={"center_y": 0.5})
        self.tab.inputs[name] = field
        field.bind(text=lambda *_: self.tab._changed())
        return field

    def _number_row(self, name: str, label: str, suffix: str = "") -> MDBoxLayout:
        widgets = [_label(label, size_hint_x=None, width=NUMBER_LABEL_WIDTH if not suffix else ROW_LABEL_WIDTH,
                          pos_hint={"center_y": 0.5}), Widget(), self._number(name)]
        if suffix:
            widgets.append(_label(suffix, size_hint_x=None, width=dp(150), pos_hint={"center_y": 0.5}))
        return _row(*widgets)

    def _build(self, entry: tuple) -> None:
        kind = entry[0]
        if kind == "item":
            self.rows[entry] = self._option_row(self.option_of[entry[1]])
        elif kind == "chain":
            for member in self.members[entry[1]]:
                self.rows[member] = self._option_row(self.option_of[member])
            self._chain_row(entry[1])
        elif kind == "with":
            # The upgrade's row, with what it comes with before its drop-down (children are in reverse).
            _, item, option, suffix = entry
            row = self._option_row(self.option_of[item], label_width=WITH_LABEL_WIDTH)
            row.add_widget(self._number(option, width=dp(50)), index=1)
            row.add_widget(_label(suffix, size_hint_x=None, width=dp(140), pos_hint={"center_y": 0.5}), index=1)
            self.rows[entry] = row
        elif kind == "missiles":
            starting = _label("Starting", theme_text_color="Secondary", size_hint_x=None, width=dp(200),
                              pos_hint={"center_y": 0.5})
            self.rows[entry] = _row(_label("Missiles", size_hint_x=None, width=ROW_LABEL_WIDTH,
                                           pos_hint={"center_y": 0.5}), Widget(), self._number("starting_missiles"),
                                    _label("Missiles", size_hint_x=None, width=dp(150), pos_hint={"center_y": 0.5}),
                                    starting)
        elif kind == "count":
            _, option, label, suffix, note = entry
            box = MDBoxLayout(orientation="vertical", adaptive_height=True)
            box.add_widget(self._number_row(option, label, suffix))
            box.add_widget(_label(note, theme_text_color="Secondary", padding=(0, 0, 0, dp(4))))
            self.rows[entry] = box
        elif kind == "number":
            self.rows[entry] = self._number_row(entry[1], entry[2])
        else:   # box
            _, title, ammo, unit, count, key = entry
            box = MDBoxLayout(orientation="vertical", adaptive_height=True, padding=(dp(8), dp(8), dp(8), dp(8)))
            box.add_widget(_label(f"[b]{title}[/b]", markup=True))
            if key == "flash":
                box.add_widget(_label("Flash Shift Upgrades allow you to flash one additional time (for each upgrade "
                                      "collected) after the first before Aeion must recharge. The vanilla game allows "
                                      "for 2 flashes after the first.", theme_text_color="Secondary"))
            box.add_widget(_row(self._number(ammo), _label(unit, size_hint_x=None, width=dp(170),
                                                           pos_hint={"center_y": 0.5}),
                                self._number(count), _label("pickups", pos_hint={"center_y": 0.5})))
            if key == "flash":
                option = self.tab.options["flash_shift_upgrade_requires_main_item"]
                row = self.tab._checkbox_row("flash_shift_upgrade_requires_main_item", option,
                                             self.saved.get("flash_shift_upgrade_requires_main_item", option.default))
                row.children[0].text = "Requires the main item to work?"   # Randovania's wording
                box.add_widget(row)
            summary = _label(" ", theme_text_color="Secondary")
            box.add_widget(summary)
            self.summaries[key] = summary
            self.rows[entry] = box

    # ── Totals ───────────────────────────────────────────────────────────────────

    def _value(self, name: str) -> int:
        try:
            return int(self.tab.inputs[name].text.strip())
        except (KeyError, ValueError):
            return 0

    def update(self) -> None:
        """Recount the pool and the expansion summaries (the tab calls this whenever the form changes)."""
        from worlds.metroid_dread.Options import PICKUP_OPTIONS
        shuffled_or_vanilla = sum(1 for option in PICKUP_OPTIONS if int(self.tab.inputs[option].value) in (0, 2))
        expansions = sum(self._value(name) for name in (
            "shuffled_energy_tanks", "shuffled_energy_parts", "power_bomb_tank_count", "missile_tank_count",
            "missile_plus_tank_count", "flash_shift_upgrade_count", "speed_booster_upgrade_count"))
        dna = self._value("required_dna_count") if "required_dna_count" in self.tab.inputs else 0
        total = shuffled_or_vanilla + expansions + dna
        self.pool_total.text = f"Items in pool: {total}/{LOCATIONS}"
        self.pool_note.text = (
            f"If there are fewer than {LOCATIONS} pickups, the rest of the pickup locations will contain 'Nothing' "
            "pickups." if total <= LOCATIONS else
            f"That's {total - LOCATIONS} too many: Missile Tanks will be left out to make room.")

        value = self._value
        # Each box: what it gives, what the rest give, and the most you can have at once (the game's
        # capacity), as Randovania's boxes say.
        missiles = value("starting_missiles")
        tanks = value("missile_tank_ammo") * value("missile_tank_count")
        plus = value("missile_plus_tank_ammo") * value("missile_plus_tank_count")
        power_bombs = value("power_bomb_tank_ammo") * value("power_bomb_tank_count")
        flash = value("flash_shift_upgrade_amount") * value("flash_shift_upgrade_count")
        for key, count, own, others, unit, capacity in (
                ("missiles", "missile_tank_count", tanks, missiles + plus, "Missiles", 999),
                ("missiles_plus", "missile_plus_tank_count", plus, missiles + tanks, "Missiles", 999),
                ("power_bombs", "power_bomb_tank_count", power_bombs, value("power_bomb_ammo"), "Power Bombs", 99),
                ("flash", "flash_shift_upgrade_count", flash, value("flash_shift_upgrades_included"),
                 "Flash Shift Upgrades", 999)):
            self.summaries[key].text = (
                "No expansions will be created." if not value(count) else
                f"For a total of {own} {unit} from this source.\n{others} {unit} will be provided from other "
                f"sources.\n{min(own + others, capacity)} {unit} is the maximum you can have at once.")

    # ── Progressive items ────────────────────────────────────────────────────────

    def _member_inputs(self, chain: str) -> list:
        return [self.tab.inputs[self.option_of[member]] for member in self.members[chain]]

    def _chain_row(self, chain: str) -> None:
        """A progressive item's row: its drop-down sets each of its upgrades' options."""
        from options_tab import ChoiceDropdown
        from worlds.metroid_dread.Options import PickupState
        count = len(self.members[chain])
        choice = ChoiceDropdown(PickupState, {"shuffled": f"{count} shuffled copies"})
        row = _row(_label(chain, size_hint_x=None, width=ROW_LABEL_WIDTH, pos_hint={"center_y": 0.5}), Widget(), choice)
        self.chain_rows[chain] = row
        self.chain_choices[chain] = choice
        members = self._member_inputs(chain)
        syncing = [False]

        def from_members(*_):
            # Show the members' common choice; they can differ (from a YAML or preset): "Custom".
            values = {int(member.value) for member in members}
            syncing[0] = True
            if len(values) == 1:
                choice.value = values.pop()
                choice.text_widget.text = choice.label_for(choice.levels[int(choice.value)])
            else:
                choice.text_widget.text = "Custom"
            syncing[0] = False

        def to_members(*_):
            if not syncing[0]:
                for member in members:
                    member.value = choice.value

        for member in members:
            member.bind(value=from_members)
        choice.bind(value=to_members)
        from_members()

    def _checkbox(self, chain: str) -> MDBoxLayout:
        """The "Use progressive ..." checkbox: the option's input, so presets and saving use it."""
        name = self.toggle_of[chain]
        option = self.tab.options[name]
        box = MDCheckbox(size_hint=(None, None), size=(dp(32), dp(32)), pos_hint={"center_y": 0.5})
        box.active = bool(option.from_any(self.saved.get(name, option.default)).value)
        self.tab.inputs[name] = box
        box.bind(active=lambda *_: (self.tab._changed(), [fill() for fill in self.fills]))
        return _row(box, _label(CHAIN_LABELS[chain], pos_hint={"center_y": 0.5}), height=dp(34))

    @staticmethod
    def _toggle_group(group: MDBoxLayout, body: MDBoxLayout) -> None:
        if body.parent:
            group.remove_widget(body)
            group.header.chevron.icon = "chevron-right"
        else:
            group.add_widget(body)
            group.header.chevron.icon = "chevron-down"
