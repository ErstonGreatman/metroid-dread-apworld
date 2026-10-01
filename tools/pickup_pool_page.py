"""
The Options tab's Pickup Pool page, laid out like Randovania's: Random Starting Pickups and Pickup
style at the top, then the upgrades by group (Beams, Morph Ball, ...), each group collapsible, with
its progressive items' checkboxes. A ticked progressive item shows as one row in place of the
upgrades it replaces; its drop-down sets all of them, whose own options are what the YAML holds.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable, Dict, List, Tuple

from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.widget import Widget
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDIcon, MDLabel
from kivymd.uix.selectioncontrol import MDCheckbox

if TYPE_CHECKING:
    from options_tab import OptionsTab

# Each group: ("item", upgrade), ("chain", progressive item) — its upgrades, or itself when ticked —,
# ("option", option name, label) and, at the end, its progressive items' checkboxes. Randovania's order.
GROUPS: List[Tuple[str, List[tuple]]] = [
    ("Beams", [("chain", "Progressive Beam"), ("chain", "Progressive Charge Beam"), ("item", "Grapple Beam")]),
    ("Morph Ball", [("item", "Morph Ball"), ("chain", "Progressive Bomb"), ("item", "Power Bomb")]),
    ("Miscellaneous", [("item", "Spider Magnet"), ("item", "Speed Booster"), ("chain", "Progressive Spin"),
                       ("item", "Screw Attack")]),
    ("Missile", [("option", "starting_missiles", "Missiles (starting)"), ("chain", "Progressive Missile"),
                 ("item", "Storm Missile")]),
    ("Aeion", [("item", "Phantom Cloak"), ("item", "Flash Shift"), ("item", "Pulse Radar")]),
    ("Suit", [("chain", "Progressive Suit")]),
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


def _label(text: str = " ", **kwargs) -> MDLabel:
    return MDLabel(text=text or " ", adaptive_height=True, **kwargs)


def _snake(name: str) -> str:
    return "_".join(name.lower().split())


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
    """Builds the page into form and keeps its progressive rows in step with the options."""

    def __init__(self, tab: "OptionsTab", form: MDBoxLayout, saved: Dict[str, Any]) -> None:
        from worlds.metroid_dread.Items import PROGRESSIVE_ITEMS
        from worlds.metroid_dread.Options import PICKUP_OPTIONS, PROGRESSIVE_OPTIONS
        self.tab = tab
        self.members = PROGRESSIVE_ITEMS
        self.option_of = {item: option for option, item in PICKUP_OPTIONS.items()}
        self.toggle_of = {item: option for option, (item, _) in PROGRESSIVE_OPTIONS.items()}

        def row(name: str, label: str = None, label_width: float = ROW_LABEL_WIDTH) -> MDBoxLayout:
            option = tab.options[name]
            return tab._option_row(name, option, saved.get(name, option.default), label=label,
                                   label_width=label_width, right=True)

        # ── Random Starting Pickups, Pickup style ────────────────────────────────
        form.add_widget(_label("[b]Random Starting Pickups[/b]", markup=True))
        form.add_widget(_label("Samus starts with a random number of the shuffled upgrades, from the first "
                               "value to the second, as in Randovania.", theme_text_color="Secondary"))
        form.add_widget(row("minimum_random_starting_pickups", "Start with at least this many pickups:"))
        form.add_widget(row("maximum_random_starting_pickups", "Start with at most this many pickups:"))
        form.add_widget(_label("[b]Pickup style[/b]", markup=True, padding=(0, dp(10), 0, 0)))
        form.add_widget(row("pickup_model_style", " ", dp(1)))
        form.add_widget(_label("When hiding some part of the pickup, it's replaced with:", theme_text_color="Secondary"))
        form.add_widget(row("pickup_model_data_source", " ", dp(1)))
        style, source = tab.inputs["pickup_model_style"], tab.inputs["pickup_model_data_source"]

        def follow_style(*_):
            source.disabled = int(style.value) == 0   # all visible: nothing is replaced
        style.bind(value=follow_style)
        follow_style()

        # ── The groups ───────────────────────────────────────────────────────────
        self.rows: Dict[str, MDBoxLayout] = {}            # upgrade or option -> its row, built once
        self.chain_rows: Dict[str, MDBoxLayout] = {}      # progressive item -> its row
        self.chain_choices: Dict[str, Any] = {}           # progressive item -> its drop-down
        self.fills: List[Callable[[], None]] = []
        for title, entries in GROUPS:
            body = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(4))
            chains = [entry[1] for entry in entries if entry[0] == "chain"]
            for kind, *rest in entries:
                if kind == "item":
                    self.rows[rest[0]] = row(self.option_of[rest[0]])
                elif kind == "option":
                    self.rows[rest[0]] = row(rest[0], rest[1])
                else:
                    for member in self.members[rest[0]]:
                        self.rows[member] = row(self.option_of[member])
                    self._chain_row(rest[0])
            checkboxes = [self._checkbox(chain, saved) for chain in chains]

            def fill(body=body, entries=entries, checkboxes=checkboxes) -> None:
                body.clear_widgets()
                for kind, *rest in entries:
                    if kind == "chain" and tab.inputs[self.toggle_of[rest[0]]].active:
                        body.add_widget(self.chain_rows[rest[0]])
                    elif kind == "chain":
                        for member in self.members[rest[0]]:
                            body.add_widget(self.rows[member])
                    else:
                        body.add_widget(self.rows[rest[0]])
                for checkbox in checkboxes:
                    body.add_widget(checkbox)

            fill()
            self.fills.append(fill)
            group = MDBoxLayout(orientation="vertical", adaptive_height=True)
            header = _GroupHeader(title, lambda body=body, group=group: self._toggle_group(group, body))
            group.add_widget(header)
            group.add_widget(body)
            group.header = header
            form.add_widget(group)

    # ── Progressive items ────────────────────────────────────────────────────────

    def _member_inputs(self, chain: str) -> list:
        return [self.tab.inputs[self.option_of[member]] for member in self.members[chain]]

    def _chain_row(self, chain: str) -> None:
        """A progressive item's row: its drop-down sets each of its upgrades' options."""
        from options_tab import ChoiceDropdown
        from worlds.metroid_dread.Options import PickupState
        count = len(self.members[chain])
        choice = ChoiceDropdown(PickupState, {"shuffled": f"{count} shuffled copies"})
        row = MDBoxLayout(orientation="horizontal", spacing=dp(12), size_hint_y=None, height=dp(36))
        row.add_widget(_label(chain, size_hint_x=None, width=ROW_LABEL_WIDTH, pos_hint={"center_y": 0.5}))
        row.add_widget(Widget())
        row.add_widget(choice)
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

    def _checkbox(self, chain: str, saved: Dict[str, Any]) -> MDBoxLayout:
        """The "Use progressive ..." checkbox: the option's input, so presets and saving use it."""
        name = self.toggle_of[chain]
        option = self.tab.options[name]
        box = MDCheckbox(size_hint=(None, None), size=(dp(32), dp(32)), pos_hint={"center_y": 0.5})
        box.active = bool(option.from_any(saved.get(name, option.default)).value)
        self.tab.inputs[name] = box
        box.bind(active=lambda *_: (self.tab._changed(), [fill() for fill in self.fills]))
        row = MDBoxLayout(orientation="horizontal", spacing=dp(6), size_hint_y=None, height=dp(34))
        row.add_widget(box)
        row.add_widget(_label(CHAIN_LABELS[chain], pos_hint={"center_y": 0.5}))
        return row

    @staticmethod
    def _toggle_group(group: MDBoxLayout, body: MDBoxLayout) -> None:
        if body.parent:
            group.remove_widget(body)
            group.header.chevron.icon = "chevron-right"
        else:
            group.add_widget(body)
            group.header.chevron.icon = "chevron-down"
