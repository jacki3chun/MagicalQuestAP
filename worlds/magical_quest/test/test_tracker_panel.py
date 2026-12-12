import unittest

from .. import gui, tracker_logic
from ..names import item_name as I
from ..names import location_name as L
from ..names import region_name as R


def location_id(name: str) -> int:
    return next(s.location_id for s in tracker_logic.location_statuses([]) if s.name == name)


class TestPanelData(unittest.TestCase):
    def test_stage_rows_count_done_total_and_open(self) -> None:
        statuses = tracker_logic.location_statuses([I.treetops_map_fragment])
        checked = {location_id(L.treetops_1_1_box_a)}
        rows = gui.stage_rows(statuses, checked, None)
        done, total, open_now = rows[R.treetops]
        self.assertEqual((done, total), (1, 15))     # 10 boxes, clear, boss, mini-boss, beaver, store
        self.assertEqual(open_now, 13)               # everything but the done box and the Store (needs COINS)
        self.assertEqual(rows[R.petes_peak][2], 0)   # no Fragment: nothing open
        self.assertEqual(sum(row[1] for row in rows.values()), 66)

    def test_server_locations_filter(self) -> None:
        statuses = tracker_logic.location_statuses([I.treetops_map_fragment])
        existing = {location_id(L.treetops_1_1_box_a)}
        rows = gui.stage_rows(statuses, set(), existing)
        self.assertEqual(rows[R.treetops], [0, 1, 1])
        self.assertEqual(sum(row[1] for row in rows.values()), 1)

    def test_remaining_lines(self) -> None:
        statuses = tracker_logic.location_statuses([I.petes_peak_map_fragment])
        lines = gui.remaining_lines(statuses, R.petes_peak, set(), None)
        self.assertTrue(lines[0].startswith("Pete's Peak: "))
        in_logic = [line for line in lines if "[in logic]" in line]
        needs = [line for line in lines if "[needs" in line]
        self.assertEqual(len(in_logic), 2)           # the Red Block box and the Costume check
        self.assertTrue(lines.index(in_logic[-1]) < lines.index(needs[0]))  # in-logic first
        self.assertTrue(any("[needs Mountaineer]" in line for line in needs))

    def test_remaining_lines_store_needs_coins(self) -> None:
        statuses = tracker_logic.location_statuses([I.treetops_map_fragment])
        lines = gui.remaining_lines(statuses, R.treetops, set(), None)
        self.assertTrue(any("[needs 300 Coins]" in line and "Store" in line for line in lines))

    def test_all_done(self) -> None:
        statuses = tracker_logic.location_statuses([])
        checked = {s.location_id for s in statuses}
        self.assertEqual(gui.remaining_lines(statuses, R.treetops, checked, None), ["Treetops: every check done."])

    def test_attach_without_gui_does_nothing(self) -> None:
        class Ctx:
            ui = None
        ctx = Ctx()
        gui.attach(ctx)
        gui.refresh(ctx, {})
        self.assertFalse(hasattr(ctx, "_mq_panel"))
