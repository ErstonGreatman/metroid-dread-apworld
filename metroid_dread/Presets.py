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
