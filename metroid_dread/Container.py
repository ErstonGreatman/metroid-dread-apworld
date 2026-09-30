"""
The Metroid Dread patch file (.apdr): an Archipelago player container, i.e. a
zip with archipelago.json (game, player, server) plus patch.json, the data the
patcher turns into an open-dread-rando config.

Being a standard container lets the Archipelago website offer the file for
download on the room page, with the room's server address filled in.
"""
from __future__ import annotations

import json
import zipfile
from typing import Any, Dict

from worlds.Files import APPlayerContainer

PATCH_FILE_ENDING = ".apdr"
PATCH_DATA_NAME = "patch.json"


class MetroidDreadContainer(APPlayerContainer):
    game = "Metroid Dread"
    patch_file_ending = PATCH_FILE_ENDING

    def __init__(self, patch_data: Dict[str, Any], path: str, player: int, player_name: str,
                 server: str = ""):
        super().__init__(path, player, player_name, server)
        self.patch_data = patch_data

    def write_contents(self, opened_zipfile: zipfile.ZipFile) -> None:
        super().write_contents(opened_zipfile)
        opened_zipfile.writestr(PATCH_DATA_NAME, json.dumps(self.patch_data, indent=2))
