"""
The client's tracker tabs:
  Items      upgrades owned, expansions, totals and Metroid DNA
  Locations  unchecked locations by area, split into reachable now and not yet
  Stations   the Navigation Station and Metroid DNA hints from the patch file,
             each hidden until asked for, so nothing is spoiled by accident
"""
from __future__ import annotations

import re
from typing import TYPE_CHECKING, List, Optional

from kivy.metrics import dp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDButton, MDButtonText
from kivymd.uix.gridlayout import MDGridLayout
from kivymd.uix.label import MDLabel
from kivymd.uix.selectioncontrol import MDSwitch

from tracker import EXPANSIONS, UPGRADE_GROUPS, TrackerState
from ui_common import scrolling

if TYPE_CHECKING:
    from MetroidDreadClient import MetroidDreadContext

DIM = "7f8a99"          # missing items, locations out of logic
REACHABLE = "8be38b"    # locations in logic
# Dread's text colours as used in the hints: {c1} item, {c3} player, {c4} joke, {c5} place, {c0} back to normal.
HINT_COLOURS = {"1": "ffd54f", "3": "f48fb1", "4": "8be38b", "5": "81d4fa"}


def _label(text: str = " ", **kwargs) -> MDLabel:
    # Never empty: an empty auto-height label keeps Kivy's default 100px height.
    return MDLabel(text=text or " ", adaptive_height=True, markup=True, **kwargs)


def _heading(text: str) -> MDLabel:
    return _label(f"[b]{text}[/b]", padding=(0, dp(8), 0, 0))


def _dim(text: str) -> str:
    return f"[color={DIM}]{text}[/color]"


def dread_text_to_markup(text: str) -> str:
    """Turn Dread's {cN} colour codes into Kivy markup."""
    out, open_colour = [], False
    for part in re.split(r"(\{c\d\})", text):
        code = re.fullmatch(r"\{c(\d)\}", part)
        if not code:
            out.append(part.replace("[", "&bl;").replace("]", "&br;"))
            continue
        if open_colour:
            out.append("[/color]")
            open_colour = False
        colour = HINT_COLOURS.get(code.group(1))
        if colour:
            out.append(f"[color={colour}]")
            open_colour = True
    if open_colour:
        out.append("[/color]")
    return "".join(out)


class _TrackerTab(MDBoxLayout):
    """Common layout: a status line, then scrolling content rebuilt on refresh."""

    def __init__(self, ctx: "MetroidDreadContext", **kwargs) -> None:
        super().__init__(orientation="vertical", padding=dp(16), spacing=dp(8), **kwargs)
        self.ctx = ctx
        self.header = MDBoxLayout(orientation="horizontal", spacing=dp(12), size_hint_y=None, height=dp(32))
        self.summary = _label(pos_hint={"center_y": 0.5})
        self.header.add_widget(self.summary)
        self.add_widget(self.header)
        self.content = MDBoxLayout(orientation="vertical", spacing=dp(2), adaptive_height=True)
        self.add_widget(scrolling(self.content))

    def refresh(self, state: Optional[TrackerState]) -> None:
        raise NotImplementedError


class ItemsTab(_TrackerTab):
    def refresh(self, state: Optional[TrackerState]) -> None:
        self.content.clear_widgets()
        if state is None:
            self.summary.text = "Connect to the server to track your items."
            return
        self.summary.text = (f"Energy {state.max_energy}   Missiles {state.max_missiles}   "
                             f"Power Bombs {state.max_power_bombs}")
        if state.dna_required:
            self.summary.text += f"   Metroid DNA {state.dna} / {state.dna_required}"

        for title, items in UPGRADE_GROUPS:
            self.content.add_widget(_heading(title))
            grid = MDGridLayout(cols=3, adaptive_height=True, spacing=dp(4))
            for item in items:
                grid.add_widget(_label(item if state.has(item) else _dim(item)))
            self.content.add_widget(grid)

        self.content.add_widget(_heading("Expansions"))
        grid = MDGridLayout(cols=3, adaptive_height=True, spacing=dp(4))
        for item in EXPANSIONS:
            total = state.expansion_totals.get(item)
            if total == 0 and not state.items[item]:
                continue                     # not in this seed
            count = state.items[item]
            text = f"{item}s: {count}" + (f" / {total}" if total else "")
            grid.add_widget(_label(text if count else _dim(text)))
        self.content.add_widget(grid)


class LocationsTab(_TrackerTab):
    def __init__(self, ctx: "MetroidDreadContext", **kwargs) -> None:
        super().__init__(ctx, **kwargs)
        self._state: Optional[TrackerState] = None
        self.show_all = MDSwitch(pos_hint={"center_y": 0.5})
        self.show_all.bind(active=lambda *_: self.refresh(self._state))
        self.header.add_widget(_label("Show unreachable", size_hint_x=None, width=dp(140),
                                      halign="right", pos_hint={"center_y": 0.5}))
        self.header.add_widget(self.show_all)

    def refresh(self, state: Optional[TrackerState]) -> None:
        self._state = state
        self.content.clear_widgets()
        if state is None:
            self.summary.text = "Connect to the server to track your locations."
            return
        unchecked = [ap_id for ap_id in state.all_locations if ap_id not in state.checked]
        in_logic = sum(1 for ap_id in unchecked if ap_id in state.reachable)
        self.summary.text = (f"[color={REACHABLE}]{in_logic} reachable[/color]   "
                             f"{len(state.checked)} / {len(state.all_locations)} checked")

        for area, locations in state.areas().items():
            left = [loc for loc in locations if not loc[2]]
            reachable = [loc for loc in left if loc[3]]
            shown = left if self.show_all.active else reachable
            self.content.add_widget(_heading(
                f"{area}   [color={REACHABLE}]{len(reachable)} reachable[/color]   {len(left)} left"))
            for room, _, _, can_reach in sorted(shown, key=lambda loc: not loc[3]):
                self.content.add_widget(_label(f"[color={REACHABLE}]{room}[/color]" if can_reach
                                               else _dim(room), padding=(dp(16), 0, 0, 0)))


class StationsTab(_TrackerTab):
    def __init__(self, ctx: "MetroidDreadContext", **kwargs) -> None:
        super().__init__(ctx, **kwargs)
        self._shown_for: Optional[dict] = None   # the patch the list was built from
        self._revealed: set[str] = set()         # titles of hints the player chose to see

    def refresh(self, state: Optional[TrackerState] = None) -> None:
        # The hints only change with the patch file; rebuilding on every update would
        # hide again the ones the player revealed.
        patch = self.ctx.patch
        if patch is self._shown_for and patch is not None:
            return
        if self._shown_for is not None and patch is not self._shown_for:
            self._revealed.clear()
        self._shown_for = patch
        self.content.clear_widgets()
        if not patch:
            self.summary.text = "Open your .apdr file to see the Navigation Station hints."
            return
        self.summary.text = "Each hint stays hidden until you press Show."
        from worlds.metroid_dread.Logic import load_logic

        from worlds.metroid_dread.Hints import DNA_STATION

        station_names = {node["hint_id"]: node.get("name", node["hint_id"]).replace(" - Save Station", "")
                         for node in load_logic()["hint_nodes"]}
        dna_pages = patch.get("dna_hints", [])
        self.content.add_widget(_heading("Navigation Stations"))
        for hint in patch.get("hints", []):
            if dna_pages and hint["hint_id"] == DNA_STATION:
                continue                     # the game shows the DNA hints there instead
            self.content.add_widget(self._hint_row(station_names.get(hint["hint_id"], hint["hint_id"]), [hint["text"]]))
        if dna_pages:
            self.content.add_widget(_heading(f"Metroid DNA (also at {station_names[DNA_STATION]})"))
            for number, page in enumerate(dna_pages, 1):
                self.content.add_widget(self._hint_row(f"DNA hints, page {number}", page.split("|")))

    def _hint_row(self, title: str, lines: List[str]) -> MDBoxLayout:
        box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(2))
        row = MDBoxLayout(orientation="horizontal", spacing=dp(12), size_hint_y=None, height=dp(36))
        row.add_widget(_label(title, pos_hint={"center_y": 0.5}))
        text = _label(padding=(dp(16), 0, 0, dp(6)))

        def show(button: Optional[MDButton] = None) -> None:
            text.text = "\n".join(dread_text_to_markup(line) for line in lines)
            self._revealed.add(title)
            if button:
                row.remove_widget(button)

        if title in self._revealed:
            show()
        else:
            button = MDButton(MDButtonText(text="Show"), style="filled", size=(dp(90), dp(70)),
                              size_hint_x=None, size_hint_y=None, radius=5, pos_hint={"center_y": 0.5})
            button.height = dp(30)
            button.bind(on_press=show)
            row.add_widget(button)
        box.add_widget(row)
        box.add_widget(text)
        return box

