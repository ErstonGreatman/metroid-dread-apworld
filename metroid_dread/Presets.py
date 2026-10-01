"""
Option presets, offered by Archipelago's options page and the client's Options
tab. A preset lists only what differs from the defaults; Archipelago's own
"Default" choice (the client's "Everything shuffled") covers the defaults.
"""
from typing import Any, Dict

dread_options_presets: Dict[str, Dict[str, Any]] = {
    # Keeps the two pickups beside the Prototype E.M.M.I. free of anything important,
    # so skipping the Prototype E.M.M.I. never costs progression.
    "Prototype E.M.M.I. Skip": {
        "exclude_locations": [
            "Artaria - Proto EMMI Introduction - Pickup (Missile Tank)",
            "Artaria - Melee Tutorial Room - Pickup (Missile Tank 2)",
        ],
    },
}

# Shown on the client's Preset Info page. (Archipelago's presets hold only option values.)
dread_preset_descriptions: Dict[str, str] = {
    "Prototype E.M.M.I. Skip": "Every pickup shuffled, except that the two Missile Tanks beside the "
                               "Prototype E.M.M.I. only hold filler, so skipping it never costs progression.",
}
