"""
The client's Patch tab: turn the opened .apdr into the game mod from inside the
app, with a progress bar. The game files (RomFS) and mods folders are
remembered between runs in Archipelago's persistent storage.
"""
from __future__ import annotations

import asyncio
import pathlib
from typing import TYPE_CHECKING, Callable, Optional

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.widget import Widget
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDButton, MDButtonText
from kivymd.uix.label import MDLabel
from kivymd.uix.progressindicator import MDLinearProgressIndicator

import Utils
from CommonClient import logger
from kvui import ConnectBarTextInput

import MetroidDreadPatcher as patcher

if TYPE_CHECKING:
    from MetroidDreadClient import MetroidDreadContext

_STORAGE = "metroid_dread"   # persistent storage category for this app's settings


def _button(text: str, on_press: Callable[[], None], width: float = dp(110)) -> MDButton:
    """A compact button styled like Archipelago's Connect button."""
    button = MDButton(MDButtonText(text=text), style="filled", size=(width, dp(70)),
                      size_hint_x=None, size_hint_y=None, radius=5, pos_hint={"center_y": 0.5})
    button.height = dp(30)
    button.bind(on_press=lambda _: on_press())
    return button


def _label(text: str = "", **kwargs) -> MDLabel:
    return MDLabel(text=text, adaptive_height=True, **kwargs)


class PatchTab(MDBoxLayout):
    def __init__(self, ctx: "MetroidDreadContext", **kwargs) -> None:
        super().__init__(orientation="vertical", padding=dp(16), spacing=dp(12), **kwargs)
        self.ctx = ctx
        self._task: Optional[asyncio.Task] = None
        self._patching = False   # progress updates arriving after the end are dropped
        saved = Utils.persistent_load().get(_STORAGE, {})

        self.patch_label = _label()
        self.add_widget(self._row("Patch file", self.patch_label,
                                  _button("Open .apdr", ctx.open_patch_dialog)))

        self.romfs_field = ConnectBarTextInput(text=saved.get("romfs", ""))
        self.add_widget(self._row("Game files (RomFS)", self.romfs_field, _button(
            "Browse", lambda: self._browse(self.romfs_field, "Choose Metroid Dread's extracted RomFS folder"))))

        self.mods_field = ConnectBarTextInput(text=saved.get("mods_dir") or str(patcher.default_mods_dir()))
        self.add_widget(self._row("Mods folder", self.mods_field, _button(
            "Browse", lambda: self._browse(self.mods_field, "Choose the emulator's Metroid Dread mods folder"))))

        self.patch_button = _button("Patch game", self.start_patch, width=dp(140))
        self.status = _label()
        actions = MDBoxLayout(orientation="horizontal", spacing=dp(12), size_hint_y=None, height=dp(36))
        actions.add_widget(self.patch_button)
        actions.add_widget(self.status)
        self.add_widget(actions)

        self.progress = MDLinearProgressIndicator(size_hint_y=None, height=dp(4), max=1, value=0)
        self.add_widget(self.progress)

        self.add_widget(_label(
            "Game files: in Ryujinx, right-click Metroid Dread > Extract Data > RomFS, and choose the "
            "folder it creates (it contains packs and system folders). You only need to do this once.\n\n"
            "Mods folder: Ryujinx's Metroid Dread mods folder, filled in for a standard install. For a "
            f"portable Ryujinx it is <ryujinx>/portable/mods/contents/{patcher.DREAD_TITLE_ID}. "
            f"Patching writes the mod there as {patcher.MOD_NAME}, replacing the previous seed.\n\n"
            "Patch each new seed once, with the game closed. It takes a few seconds.",
            theme_text_color="Secondary"))
        self.add_widget(Widget())   # push everything to the top

        self.refresh()

    @staticmethod
    def _row(title: str, content: Widget, button: MDButton) -> MDBoxLayout:
        row = MDBoxLayout(orientation="horizontal", spacing=dp(12), size_hint_y=None, height=dp(36))
        row.add_widget(_label(title, size_hint_x=None, width=dp(160), pos_hint={"center_y": 0.5}))
        content.pos_hint = {"center_y": 0.5}
        row.add_widget(content)
        row.add_widget(button)
        return row

    def refresh(self) -> None:
        """Show the opened patch file (called again whenever one is opened)."""
        patch = self.ctx.patch
        if patch:
            self.patch_label.text = f"{patch['player_name']}'s seed {patch['seed']}"
        else:
            self.patch_label.text = "None yet. Open the .apdr file for your slot."

    @staticmethod
    def _browse(field: ConnectBarTextInput, title: str) -> None:
        folder = Utils.open_directory(title, field.text.strip())
        if folder:
            field.text = folder

    def _set_status(self, text: str) -> None:
        self.status.text = text

    # ── Patching ─────────────────────────────────────────────────────────────

    def start_patch(self) -> None:
        if self._task and not self._task.done():
            return
        if not self.ctx.patch:
            self._set_status("Open your .apdr file first.")
            return
        romfs = pathlib.Path(self.romfs_field.text.strip())
        error = patcher.check_romfs(romfs) if self.romfs_field.text.strip() else "Choose the game files folder."
        if error:
            self._set_status(error)
            return
        mods_text = self.mods_field.text.strip()
        if not mods_text:
            self._set_status("Choose the mods folder.")
            return
        mods_dir = pathlib.Path(mods_text)
        if mods_dir.name.lower() == patcher.MOD_NAME.lower():
            # The mod's own folder was chosen: the mods folder is the one it's in.
            mods_dir = mods_dir.parent
            self.mods_field.text = str(mods_dir)

        Utils.persistent_store(_STORAGE, "romfs", str(romfs))
        Utils.persistent_store(_STORAGE, "mods_dir", str(mods_dir))
        self._task = asyncio.create_task(self._patch(self.ctx.patch, romfs, mods_dir), name="patch game")

    async def _patch(self, patch: dict, romfs: pathlib.Path, mods_dir: pathlib.Path) -> None:
        self.patch_button.disabled = True
        self._patching = True
        self.progress.value = 0
        self._set_status("Patching...")
        logger.info("Patching %s's seed %s into %s", patch["player_name"], patch["seed"],
                    mods_dir / patcher.MOD_NAME)

        def progress(fraction: float, message: str) -> None:
            # Called from the patching thread; widgets may only change on Kivy's.
            Clock.schedule_once(lambda _: self._show_progress(fraction, message))

        try:
            mod_path = await asyncio.get_running_loop().run_in_executor(
                None, patcher.patch_game, patch, romfs, mods_dir, progress)
        except Exception as exc:
            self._patching = False
            logger.exception("Patching failed")
            self._set_status(f"Patching failed: {type(exc).__name__}: {exc}")
        else:
            self._patching = False
            self.progress.value = 1
            self._set_status("Done. Start Metroid Dread with the mod enabled; the client connects on its own.")
            logger.info("Patched: the mod is in %s", mod_path)
        finally:
            self.patch_button.disabled = False

    def _show_progress(self, fraction: float, message: str) -> None:
        if not self._patching:
            return
        self.progress.value = min(fraction, 1.0)
        self._set_status(f"Patching... {min(fraction, 1.0):.0%}")
