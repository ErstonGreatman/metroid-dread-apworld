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
    # Randovania's own Starter Preset for Metroid Dread, as far as these options go.
    "Randovania Starter": {
        "required_dna_count": 3,
        "pickup_pulse_radar": "starting",
        "progressive_charge_beam": True,
        "progressive_suit": True,
        "progressive_bomb": True,
        "progressive_spin": True,
    },
}

# Shown on the client's Preset Info page. (Archipelago's presets hold only option values.)
dread_preset_descriptions: Dict[str, str] = {
    "Randovania Starter": "Randovania's Starter Preset: 3 Metroid DNA at E.M.M.I. and bosses, Pulse Radar to "
                          "start with, and progressive Charge Beam, suits, bombs and Spin Boost.",
    "Prototype E.M.M.I. Skip": "Every pickup shuffled, except that the two Missile Tanks beside the "
                               "Prototype E.M.M.I. only hold filler, so skipping it never costs progression.",
}
