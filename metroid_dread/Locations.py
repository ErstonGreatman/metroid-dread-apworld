from typing import Dict
from BaseClasses import Location

from .Items import DREAD_BASE_ID

# Location IDs start at DREAD_BASE_ID + 200 so they never overlap with item IDs.
# Location ID = DREAD_BASE_ID + 200 + pickup_index (0..148)
DREAD_LOCATION_BASE = DREAD_BASE_ID + 200


class DreadLocation(Location):
    game: str = "Metroid Dread"


def _loc(pickup_index: int) -> int:
    return DREAD_LOCATION_BASE + pickup_index


# ── Location table ─────────────────────────────────────────────────────────────
# Format: "Region - Area - Node Name" → AP location ID
# Sourced verbatim from Randovania logic_database JSONs (pickup_index is canonical).
# fmt: off
LOCATION_TABLE: Dict[str, int] = {
    # ── Artaria (indices 0–32, 138–139) ─────────────────────────────────────────
    "Artaria - Charge Beam Room - Pickup (Charge Beam)":                  _loc(0),
    "Artaria - Arbitrary Enky Room - Pickup (Missile Tank)":              _loc(1),
    "Artaria - Hot Cataris Shortcut - Pickup (Missile Tank)":             _loc(2),
    "Artaria - Charge Tutorial - Pickup (Energy Tank)":                   _loc(3),
    "Artaria - EMMI Zone First Entrance - Pickup (Missile Tank)":         _loc(4),
    "Artaria - EMMI Zone Spinner - Pickup (Missile Tank)":                _loc(5),
    "Artaria - Invisible Corpius Room - Pickup (Missile Tank)":           _loc(6),
    "Artaria - Waterfall - Pickup (Missile Tank)":                        _loc(7),
    "Artaria - Teleport to Cataris - Pickup (Missile Tank, Underwater)":  _loc(8),
    "Artaria - David Jaffe Room - Pickup (Missile Tank)":                 _loc(9),
    "Artaria - Thermal Device - Pickup (Missile Tank)":                   _loc(10),
    "Artaria - East Lava Missile Room - Pickup (Missile Tank)":           _loc(11),
    "Artaria - Melee Tutorial Room - Pickup (Missile Tank 1)":            _loc(12),
    "Artaria - Proto EMMI Introduction - Pickup (Missile Tank)":          _loc(13),
    "Artaria - Shutter Platform Puzzle - Pickup (Energy Tank)":           _loc(14),
    "Artaria - Speed Hallway - Pickup (Missile+ Tank)":                   _loc(15),
    "Artaria - Waterfall - Pickup (Energy Part)":                         _loc(16),
    "Artaria - EMMI Zone Exit North - Pickup (Missile Tank)":             _loc(17),
    "Artaria - Speed Hallway - Pickup (Energy Part)":                     _loc(18),
    "Artaria - EMMI Zone Hub - Pickup (Power Bomb Tank)":                 _loc(19),
    "Artaria - Teleport to Cataris - Pickup (Missile Tank, Supers-locked)": _loc(20),
    "Artaria - EMMI Zone Exit Northwest - Pickup (Missile Tank)":         _loc(21),
    "Artaria - Energy Recharge Station South - Pickup (Missile Tank)":    _loc(22),
    "Artaria - Varia Suit Room - Pickup (Varia Suit)":                    _loc(23),
    "Artaria - Screw Attack Room - Pickup (Missile Tank, Top)":           _loc(24),
    "Artaria - Grapple Beam Room - Pickup (Grapple Beam)":                _loc(25),
    "Artaria - Screw Attack Room - Pickup (Missile Tank, Underwater)":    _loc(26),
    "Artaria - Screw Attack Room - Pickup (Screw Attack)":                _loc(27),
    "Artaria - Freezer - Pickup (Missile Tank)":                          _loc(28),
    "Artaria - Charge Beam Access - Pickup (Missile Tank)":               _loc(29),
    "Artaria - Varia Suit Tutorial North - Pickup (Missile+ Tank)":       _loc(30),
    "Artaria - Melee Tutorial Room - Pickup (Missile Tank 2)":            _loc(31),
    "Artaria - Transport to Burenia - Pickup (Missile Tank)":             _loc(32),
    "Artaria - Corpius Arena - Pickup (Phantom Cloak)":                   _loc(138),
    "Artaria - Central Unit Access - Pickup (Spider Magnet)":             _loc(139),

    # ── Cataris (indices 33–54, 141, 144, 148) ──────────────────────────────────
    "Cataris - EMMI Zone Item Tunnel - Pickup (Power Bomb Tank)":         _loc(33),
    "Cataris - Kraid Eyedoor Room - Pickup (Missile Tank)":               _loc(34),
    "Cataris - Diffusion Beam Room - Pickup (Diffusion Beam)":            _loc(35),
    "Cataris - Transport to Artaria - Pickup (Missile Tank)":             _loc(36),
    "Cataris - Above Z-57 Fight - Pickup (Missile Tank)":                 _loc(37),
    "Cataris - Z-57 Heat Room West (Right) - Pickup (Missile Tank)":      _loc(38),
    "Cataris - Teleport to Dairon - Pickup (Missile Tank)":               _loc(39),
    "Cataris - EMMI Zone Exits West - Pickup (Missile Tank)":             _loc(40),
    "Cataris - Teleport to Ghavoran - Pickup (Missile Tank - Top)":       _loc(41),
    "Cataris - Thermal Device Room North - Pickup (Energy Part)":         _loc(42),
    "Cataris - Double Obsydomithon Room - Pickup (Missile Tank)":         _loc(43),
    "Cataris - Underlava Puzzle Room 2 - Pickup (Energy Part)":           _loc(44),
    "Cataris - Teleport to Artaria (Blue) - Pickup (Missile Tank)":       _loc(45),
    "Cataris - Lava Button East Access - Pickup (Missile Tank)":          _loc(46),
    "Cataris - EMMI Zone Hidden Missile Room - Pickup (Missile Tank)":    _loc(47),
    "Cataris - Teleport to Artaria (Blue) - Pickup (Power Bomb Tank)":    _loc(48),
    "Cataris - Thermal Device Room North - Pickup (Energy Tank)":         _loc(49),
    "Cataris - Teleport to Artaria (Red) - Pickup (Missile+ Tank)":       _loc(50),
    "Cataris - Diffusion Beam Room - Pickup (Power Bomb Tank)":           _loc(51),
    "Cataris - Z-57 Heat Room East - Pickup (Missile Tank)":              _loc(52),
    "Cataris - Teleport to Ghavoran - Pickup (Missile Tank - Bottom)":    _loc(53),
    "Cataris - Dairon Transport Access - Pickup (Missile Tank)":          _loc(54),
    "Cataris - Above Z-57 Fight - Pickup (Z-57)":                         _loc(141),
    "Cataris - Central Unit Access - Pickup (Morph Ball)":                _loc(144),
    "Cataris - Kraid Arena - Pickup (Kraid)":                             _loc(148),

    # ── Dairon (indices 55–76, 147) ─────────────────────────────────────────────
    "Dairon - Early Grapple Room - Pickup (Missile Tank Speedboost)":     _loc(55),
    "Dairon - Early Grapple Room - Pickup (Missile Tank Tunnel)":         _loc(56),
    "Dairon - Wide Beam Room - Pickup (Wide Beam)":                       _loc(57),
    "Dairon - Bomb Room - Pickup (Bomb)":                                 _loc(58),
    "Dairon - Big Hub - Pickup (Missile Tank)":                           _loc(59),
    "Dairon - Teleport to Artaria - Pickup (Missile Tank)":               _loc(60),
    "Dairon - Transport to Artaria - Pickup (Power Bomb Tank)":           _loc(61),
    "Dairon - Bomb Room - Pickup (Missile Tank)":                         _loc(62),
    "Dairon - Yellow EMMI Introduction - Pickup (Energy Part)":           _loc(63),
    "Dairon - Early Grapple Access - Pickup (Energy Part)":               _loc(64),
    "Dairon - Lake Puzzle Room - Pickup (Power Bomb Tank)":               _loc(65),
    "Dairon - EMMI Zone Exit Northwest - Pickup (Missile Tank)":          _loc(66),
    "Dairon - Freezer - Pickup (Missile Tank - Lower)":                   _loc(67),
    "Dairon - Storm Missile Gate Room - Pickup (Missile+ Tank)":          _loc(68),
    "Dairon - Save Station West Tunnels - Pickup (Missile Tank)":         _loc(69),
    "Dairon - Energy Recharge Station West - Pickup (Energy Part)":       _loc(70),
    "Dairon - Shinespark Tutorial - Pickup (Energy Tank)":                _loc(71),
    "Dairon - Central Unit Access - Pickup (Energy Part)":                _loc(72),
    "Dairon - EMMI Zone Exit North - Pickup (Power Bomb Tank)":           _loc(73),
    "Dairon - Hidden Grapple Shortcut Room - Pickup (Missile Tank)":      _loc(74),
    "Dairon - Cross Bomb Puzzle Room - Pickup (Missile Tank)":            _loc(75),
    "Dairon - Freezer - Pickup (Missile Tank - Upper)":                   _loc(76),
    "Dairon - Central Unit Access - Pickup (Speed Booster)":              _loc(147),

    # ── Burenia (indices 77–95, 140) ────────────────────────────────────────────
    "Burenia - Energy Recharge South - Pickup (Missile Tank)":            _loc(77),
    "Burenia - Flash Shift Room - Pickup (Flash Shift)":                  _loc(78),
    "Burenia - Gravity Suit Room - Pickup (Gravity Suit)":                _loc(79),
    "Burenia - Underneath Drogyga - Pickup (Missile Tank)":               _loc(80),
    "Burenia - Burenia Hub to Dairon - Pickup (Missile Tank)":            _loc(81),
    "Burenia - Main Hub Tower Top - Pickup (Energy Tank)":                _loc(82),
    "Burenia - Transport to Artaria - Pickup (Missile Tank)":             _loc(83),
    "Burenia - Main Hub Tower Top - Pickup (Missile Tank)":               _loc(84),
    "Burenia - Gravity Suit Room - Pickup (Power Bomb Tank)":             _loc(85),
    "Burenia - Early Gravity Speedboost Room 1 - Pickup (Energy Part)":   _loc(86),
    "Burenia - Early Gravity Speedboost Room 1 - Pickup (Missile+ Tank)": _loc(87),
    "Burenia - Gravity Suit Tower - Pickup (Missile+ Tank)":              _loc(88),
    "Burenia - Main Hub Tower Middle - Pickup (Missile+ Tank)":           _loc(89),
    "Burenia - Burenia Hub to Dairon - Pickup (Energy Part)":             _loc(90),
    "Burenia - Teleport to Ferenia - Pickup (Missile+ Tank)":             _loc(91),
    "Burenia - Upper Burenia Hub - Pickup (Missile Tank)":                _loc(92),
    "Burenia - Gravity Suit Tower - Pickup (Missile Tank)":               _loc(93),
    "Burenia - Main Hub Tower Middle - Pickup (Missile Tank)":            _loc(94),
    "Burenia - Storm Missile Gate Room - Pickup (Energy Tank)":           _loc(95),
    "Burenia - Drogyga Arena - Pickup (Drogyga)":                         _loc(140),

    # ── Ghavoran (indices 96–113, 145–146) ──────────────────────────────────────
    "Ghavoran - Spin Boost Tower - Pickup (Power Bomb Tank)":             _loc(96),
    "Ghavoran - Right Entrance - Pickup (Missile Tank)":                  _loc(97),
    "Ghavoran - Cross Bomb Tutorial - Pickup (Missile Tank)":             _loc(98),
    "Ghavoran - Dairon Transport Access - Pickup (Missile Tank)":         _loc(99),
    "Ghavoran - Super Missile Room - Pickup (Super Missile)":             _loc(100),
    "Ghavoran - Map Station Access Secret - Pickup (Missile Tank)":       _loc(101),
    "Ghavoran - Super Missile Room Access - Pickup (Missile+ Tank)":      _loc(102),
    "Ghavoran - Teleport to Burenia - Pickup (Missile Tank)":             _loc(103),
    "Ghavoran - Spin Boost Room - Pickup (Spin Boost)":                   _loc(104),
    "Ghavoran - Spin Boost Tower - Pickup (Energy Part)":                 _loc(105),
    "Ghavoran - Above Pulse Radar - Pickup (Missile Tank)":               _loc(106),
    "Ghavoran - Total Recharge Station North - Pickup (Missile Tank)":    _loc(107),
    "Ghavoran - Left Entrance - Pickup (Missile Tank)":                   _loc(108),
    "Ghavoran - Spin Boost Tower - Pickup (Energy Tank)":                 _loc(109),
    "Ghavoran - Pulse Radar Room - Pickup (Pulse Radar)":                 _loc(110),
    "Ghavoran - Elun Transport Access - Pickup (Missile Tank)":           _loc(111),
    "Ghavoran - Golzuna Tower - Pickup (Energy Part)":                    _loc(112),
    "Ghavoran - Golzuna Tower - Pickup (Missile Tank)":                   _loc(113),
    "Ghavoran - Golzuna Arena - Pickup (Cross Bomb)":                     _loc(145),
    "Ghavoran - Central Unit Access - Pickup (Ice Missile)":              _loc(146),

    # ── Elun (indices 114–118) ──────────────────────────────────────────────────
    "Elun - Ammo Recharge Station - Pickup (Energy Tank)":                _loc(114),
    "Elun - Plasma Beam Room - Pickup (Plasma Beam)":                     _loc(115),
    "Elun - Vertical Bomb Maze - Pickup (Power Bomb Tank)":               _loc(116),
    "Elun - Fan Room - Pickup (Missile Tank)":                            _loc(117),
    "Elun - Horizontal Bomb Maze - Pickup (Missile Tank)":                _loc(118),

    # ── Ferenia (indices 119–133, 142–143) ──────────────────────────────────────
    "Ferenia - Space Jump Room - Pickup (Space Jump)":                    _loc(119),
    "Ferenia - Separate Tunnels Room - Pickup (Missile Tank - Left)":     _loc(120),
    "Ferenia - Pitfall Puzzle Room - Pickup (Missile Tank)":              _loc(121),
    "Ferenia - Escue Eyedoor Room - Pickup (Missile Tank)":               _loc(122),
    "Ferenia - Total Recharge Station - Pickup (Energy Part)":            _loc(123),
    "Ferenia - Energy Recharge Station Secret - Pickup (Energy Part)":    _loc(124),
    "Ferenia - Cold Room (Storm Missile Gate) - Pickup (Missile Tank)":   _loc(125),
    "Ferenia - Twin Robot Arena - Pickup (Power Bomb Tank)":              _loc(126),
    "Ferenia - Purple EMMI Introduction - Pickup (Power Bomb Tank)":      _loc(127),
    "Ferenia - Fan Room - Pickup (Missile+ Tank)":                        _loc(128),
    "Ferenia - Space Jump Room - Pickup (Missile Tank)":                  _loc(129),
    "Ferenia - Space Jump Room - Pickup (Missile+ Tank)":                 _loc(130),
    "Ferenia - Speedboost Slopes Maze - Pickup (Energy Part)":            _loc(131),
    "Ferenia - Separate Tunnels Room - Pickup (Missile Tank - Right)":    _loc(132),
    "Ferenia - Path to Escue - Pickup (Energy Part)":                     _loc(133),
    "Ferenia - Escue Arena - Pickup (Storm Missile)":                     _loc(142),
    "Ferenia - Purple EMMI Arena - Pickup (Wave Beam)":                   _loc(143),

    # ── Hanubia (indices 134–137) ───────────────────────────────────────────────
    "Hanubia - Total Recharge Station North - Pickup (Missile Tank)":     _loc(134),
    "Hanubia - Speedboost Puzzle Room - Pickup (Power Bomb Tank)":        _loc(135),
    "Hanubia - Ferenia Shortcut - Pickup (Missile Tank)":                 _loc(136),
    "Hanubia - Orange EMMI Introduction - Pickup (Power Bomb)":          _loc(137),
}
# fmt: on

# Where Metroid DNA goes when the Goal options prefer it (Randovania's "boss_hint_name" pickups:
# 6 E.M.M.I. and 6 major bosses). DNA_SPOTS_PER_PREFERENCE of each.
DNA_EMMI_LOCATIONS = [
    "Artaria - Central Unit Access - Pickup (Spider Magnet)",        # E.M.M.I.-02SM
    "Cataris - Central Unit Access - Pickup (Morph Ball)",           # E.M.M.I.-03MB
    "Dairon - Central Unit Access - Pickup (Speed Booster)",         # E.M.M.I.-04SB
    "Ghavoran - Central Unit Access - Pickup (Ice Missile)",         # E.M.M.I.-05IM
    "Ferenia - Purple EMMI Arena - Pickup (Wave Beam)",              # E.M.M.I.-06WB
    "Hanubia - Orange EMMI Introduction - Pickup (Power Bomb)",      # E.M.M.I.-07PB
]
DNA_BOSS_LOCATIONS = [
    "Artaria - Corpius Arena - Pickup (Phantom Cloak)",
    "Burenia - Drogyga Arena - Pickup (Drogyga)",
    "Cataris - Above Z-57 Fight - Pickup (Z-57)",
    "Cataris - Kraid Arena - Pickup (Kraid)",
    "Ferenia - Escue Arena - Pickup (Storm Missile)",
    "Ghavoran - Golzuna Arena - Pickup (Cross Bomb)",
]


def preferred_dna_locations(prefer_emmi: bool, prefer_major_bosses: bool) -> list[str]:
    """The locations Metroid DNA is placed at with these Goal options (empty: anywhere)."""
    return (DNA_EMMI_LOCATIONS if prefer_emmi else []) + (DNA_BOSS_LOCATIONS if prefer_major_bosses else [])
