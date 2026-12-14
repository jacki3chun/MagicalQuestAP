# ===================
# = Tracker panel   =
# ===================
# A panel beside the SNI Client's log: Map Fragments, Costumes and counts, lit up as they arrive, and a table of
# Stages with checks done / total and how many more are in logic now. Tap a Stage to list what's left there (and
# what each check still needs) in the log. Drawn with Kivy shapes only (no game art).
#
# The SNI Client's window is shared by every SNES game, so the panel is added at runtime the first time this
# game's ROM is recognised (attach) and refreshed from the client's game_watcher (refresh). Both do nothing
# without a GUI, and never raise into the client.

import logging
from collections import Counter
from typing import Any, Dict, List, Optional

from . import tracker_logic
from .data import gates_data as gates
from .names import item_name as I
from .names import region_name as R

logger = logging.getLogger("Client")

FRAGMENT = (0.75, 0.5, 0.15, 1)     # Map Fragment owned
COSTUME = (0.25, 0.45, 0.85, 1)     # Costume owned
DONE = (0.2, 0.7, 0.3, 1)           # Stage with every check done
OFF = (0.22, 0.22, 0.25, 1)
OFF_TEXT = (0.55, 0.55, 0.6, 1)
LIT_TEXT = (1, 1, 1, 1)

STAGES = list(gates.STAGE_LEVELS)   # Stage regions, in game order
COSTUMES = [("Wizard", I.wizard_costume, I.magic_upgrade, I.progressive_wizard),
            ("Firefighter", I.firefighter_costume, I.water_upgrade, I.progressive_firefighter),
            ("Mountaineer", I.mountaineer_costume, None, None)]


def stage_rows(statuses: List[tracker_logic.LocationStatus], checked: set, existing: Optional[set]) -> Dict:
    """Per Stage (and the General Store, key None): (done, total, open in logic)."""
    rows: Dict[Optional[str], List[int]] = {stage: [0, 0, 0] for stage in STAGES}
    rows[None] = [0, 0, 0]
    for status in statuses:
        if existing is not None and status.location_id not in existing:
            continue
        row = rows[status.stage]
        row[1] += 1
        if status.location_id in checked:
            row[0] += 1
        elif status.in_logic:
            row[2] += 1
    return rows


def remaining_lines(statuses: List[tracker_logic.LocationStatus], stage: Optional[str], checked: set,
                    existing: Optional[set]) -> List[str]:
    """The log lines for a tapped Stage: in-logic checks first, then the rest with what they need."""
    left = [s for s in statuses if s.stage == stage and s.location_id not in checked
            and (existing is None or s.location_id in existing)]
    title = stage or R.general_store
    if not left:
        return [f"{title}: every check done."]
    lines = [f"{title}: {len(left)} left"]
    for s in sorted(left, key=lambda s: not s.in_logic):
        extra = " (Hard difficulty only)" if s.hard_only else ""
        lines.append(f"  [in logic] {s.name}{extra}" if s.in_logic else f"  [needs {s.needs}] {s.name}{extra}")
    return lines


def attach(ctx) -> None:
    """Adds the panel to the SNI Client's window once. No GUI (or any failure): nothing happens."""
    ui = getattr(ctx, "ui", None)
    if ui is None or getattr(ctx, "_mq_panel", None) is not None or not hasattr(ui, "main_area_container"):
        return
    try:
        ctx._mq_panel = _build(ctx, ui)
    except Exception:  # never let the panel break the client
        logger.debug("Magical Quest tracker panel could not be built", exc_info=True)
        ctx._mq_panel = False


def visible_statuses(statuses: List[tracker_logic.LocationStatus], checked: set,
                     hard: bool) -> List[tracker_logic.LocationStatus]:
    """Off Hard, the unchecked Hard-only Locations (Treetops 1-2 Box B) can't be reached: leave them out, like the
    in-game Tracker does. Once checked (collect, co-op) they count again."""
    if hard:
        return list(statuses)
    return [s for s in statuses if not s.hard_only or s.location_id in checked]


def refresh(ctx, slot_data: Optional[dict], hard: bool = True) -> None:
    """hard: the game is on Hard difficulty (read from RAM by the client)."""
    panel = getattr(ctx, "_mq_panel", None)
    if not panel:
        return
    try:
        panel.update(slot_data or {}, hard)
    except Exception:
        logger.debug("Magical Quest tracker panel could not be updated", exc_info=True)


def _build(ctx, ui) -> Any:
    from kivy.graphics import Color, RoundedRectangle
    from kivy.metrics import dp
    from kivy.uix.behaviors import ButtonBehavior
    from kivy.uix.label import Label
    from kivymd.uix.boxlayout import MDBoxLayout
    from kivymd.uix.gridlayout import MDGridLayout
    from kivymd.uix.label import MDLabel
    from kivymd.uix.scrollview import MDScrollView

    class Tile(ButtonBehavior, Label):
        """A rounded tile with a label, lit or not."""

        def __init__(self, text: str, lit_color=FRAGMENT, **kwargs):
            super().__init__(text=text, font_size=dp(11), halign="center", valign="middle", shorten=True,
                             shorten_from="right", **kwargs)
            self.lit_color = lit_color
            self.size_hint_y = None
            self.height = dp(26)
            with self.canvas.before:
                self._fill = Color(*OFF)
                self._shape = RoundedRectangle(radius=[dp(5)])
            self.bind(pos=self._redraw, size=self._redraw)
            self.set_state(False)

        def _redraw(self, *_args) -> None:
            self.text_size = self.size
            self._shape.pos, self._shape.size = self.pos, self.size

        def set_state(self, lit: bool, color=None) -> None:
            self._fill.rgba = (color or self.lit_color) if lit else OFF
            self.color = LIT_TEXT if lit else OFF_TEXT

    def section(title: str) -> MDLabel:
        return MDLabel(text=title, role="small", bold=True, size_hint_y=None, height=dp(20), adaptive_height=False)

    def note(text: str = "", **kwargs) -> MDLabel:
        return MDLabel(text=text, role="small", adaptive_height=True, **kwargs)

    def grid(cols: int, **kwargs) -> MDGridLayout:
        return MDGridLayout(cols=cols, spacing=dp(4), size_hint_y=None, adaptive_height=True, **kwargs)

    class Panel:
        def __init__(self) -> None:
            self.box = MDBoxLayout(orientation="vertical", size_hint_y=None, adaptive_height=True, spacing=dp(4),
                                   padding=(dp(8), dp(6)))
            scroll = MDScrollView(size_hint_x=None, width=dp(270))
            scroll.add_widget(self.box)
            ui.main_area_container.add_widget(scroll)
            self.signature = None
            self.statuses: List[tracker_logic.LocationStatus] = []
            self.checked: set = set()
            self.existing: Optional[set] = None

            self.box.add_widget(section("Map Fragments"))
            g = grid(2)
            self.fragment_tiles = {}
            for stage in STAGES:
                tile = Tile(stage)
                self.fragment_tiles[stage] = tile
                g.add_widget(tile)
            self.box.add_widget(g)

            self.box.add_widget(section("Costumes"))
            g = grid(3)
            self.costume_tiles = []
            for label, *_rest in COSTUMES:
                tile = Tile(label, lit_color=COSTUME)
                self.costume_tiles.append(tile)
                g.add_widget(tile)
            self.box.add_widget(g)
            self.counts = note()
            self.box.add_widget(self.counts)

            self.box.add_widget(section("Stages (tap: what's left)"))
            g = grid(3, cols_minimum={0: dp(120)})
            for text in ("Stage", "Done", "In logic"):
                g.add_widget(note(text, bold=True))
            self.stage_tiles: Dict[Optional[str], Tile] = {}
            self.done_labels: Dict[Optional[str], MDLabel] = {}
            self.open_labels: Dict[Optional[str], MDLabel] = {}
            for stage in STAGES + [None]:
                tile = Tile(stage or "Shop Upgrades")
                tile.bind(on_release=lambda _t, s=stage: self.show_remaining(s))
                self.stage_tiles[stage] = tile
                self.done_labels[stage] = note()
                self.open_labels[stage] = note()
                g.add_widget(tile)
                g.add_widget(self.done_labels[stage])
                g.add_widget(self.open_labels[stage])
            self.box.add_widget(g)
            self.goal = note()
            self.box.add_widget(self.goal)

        def show_remaining(self, stage: Optional[str]) -> None:
            for line in remaining_lines(self.statuses, stage, self.checked, self.existing):
                logger.info(line)

        def update(self, slot_data: dict, hard: bool = True) -> None:
            names = [ctx.item_names.lookup_in_game(item.item) for item in ctx.items_received]
            checked = set(ctx.checked_locations or ()) | set(getattr(ctx, "locations_checked", ()) or ())
            signature = (len(names), len(checked), id(slot_data), bool(ctx.finished_game), hard)
            if signature == self.signature:
                return
            self.signature = signature
            progressive = bool(slot_data.get("progressive_costumes"))
            skater = bool(slot_data.get("skater_requires_costume", True))
            counts = Counter(names)
            all_statuses = tracker_logic.location_statuses(names, progressive, skater)
            self.statuses = visible_statuses(all_statuses, checked, hard)
            self.checked = checked
            server = getattr(ctx, "server_locations", None)
            hidden = {s.location_id for s in all_statuses} - {s.location_id for s in self.statuses}
            self.existing = (set(server) - hidden) if server else None

            for stage, tile in self.fragment_tiles.items():
                tile.set_state(counts[gates.STAGE_ENTRY[stage]] > 0)
            for tile, (label, costume, upgrade, progressive_item) in zip(self.costume_tiles, COSTUMES):
                if progressive and progressive_item:
                    owned, upgraded = counts[progressive_item] >= 1, counts[progressive_item] >= 2
                else:
                    owned, upgraded = counts[costume] > 0, bool(upgrade) and counts[upgrade] > 0
                tile.text = f"{label}+" if upgraded else label
                tile.set_state(owned)
            start_hearts = slot_data.get("starting_max_health", 3)
            self.counts.text = (f"Hearts: {min(10, start_hearts + counts[I.big_heart])}/10    "
                                f"Emblems: {counts[I.petes_emblem]}/{gates.EMBLEMS_REQUIRED}    "
                                f"300 Coins: {counts[I.coins_300]}\n(+ = Upgrade owned)")

            rows = stage_rows(self.statuses, checked, self.existing)
            for stage, (done, total, open_now) in rows.items():
                complete = total > 0 and done == total
                reachable = stage is None or counts[gates.STAGE_ENTRY[stage]] > 0
                self.stage_tiles[stage].set_state(reachable or complete, DONE if complete else None)
                self.done_labels[stage].text = f"{done}/{total}"
                self.open_labels[stage].text = f"+{open_now}" if open_now else "-"

            total = len(self.existing) if self.existing else sum(r[1] for r in rows.values())
            if ctx.finished_game:
                goal = "Goal: Pluto saved!"
            elif tracker_logic.goal_in_logic(names, progressive):
                goal = "Goal: Emperor Pete is in logic"
            else:
                goal = f"Goal: beat Emperor Pete ({counts[I.petes_emblem]}/{gates.EMBLEMS_REQUIRED} Emblems)"
            self.goal.text = f"Checks: {len(checked & self.existing) if self.existing else len(checked)}/{total}\n{goal}"

    return Panel()
