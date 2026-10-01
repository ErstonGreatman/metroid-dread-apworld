"""Widgets shared by the client's tabs."""
from __future__ import annotations

from kivy.effects.scroll import ScrollEffect
from kivy.metrics import dp
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget


def scrolling(content: Widget) -> ScrollView:
    """
    A vertical scroll view around content, with the settings of Archipelago's own log
    tabs (data/client.kv): a 12dp bar that can be clicked and dragged (Kivy's default
    bar can't be), and scrolling that stops at the ends instead of bouncing. Kivy's
    ScrollView, as Archipelago's logs use: KivyMD's needs its own scroll effect.
    """
    scroll = ScrollView(do_scroll_x=False, scroll_type=["content", "bars"], bar_width=dp(12),
                        effect_cls=ScrollEffect)
    scroll.add_widget(content)
    return scroll
