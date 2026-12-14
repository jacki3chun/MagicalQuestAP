import unittest

from .. import Ram, TrackerData, gui, tracker_logic
from ..Client import BLOCK_LENGTH, Memory, Tracker
from ..data import locations_data as data
from ..data.items_data import STARTING_ID

BOX = [label for label, _ in TrackerData.CATEGORIES].index("TREASURE BOXES")
GLOBAL = 1 + 2 * len(TrackerData.CATEGORIES)


def _id(name: str) -> int:
    return next(STARTING_ID + loc.id_offset for loc in data.LOCATIONS if loc.name == name)


class TestHardOnlyTrackerCounts(unittest.TestCase):
    """Off Hard, the in-game Tracker must not count Hard-only Locations the player can't reach."""

    def test_every_hard_only_location_is_known(self) -> None:
        self.assertTrue(data.HARD_ONLY_LOCATIONS, "Treetops 1-2 Box B is expected to be Hard-only")
        self.assertEqual(TrackerData.HARD_ONLY_IDS, {_id(name) for name in data.HARD_ONLY_LOCATIONS})

    def test_every_stage_total_drops_by_its_hard_only_count_off_hard(self) -> None:
        for stage, index in TrackerData.STAGE_INDEX.items():
            hard_only = [loc for loc in data.LOCATIONS if loc.hard_only and loc.stage == stage]
            on_hard = TrackerData.tracker_bytes(index, [], 0, hard=True)
            off_hard = TrackerData.tracker_bytes(index, [], 0, hard=False)
            for position, (_, kind) in enumerate(TrackerData.CATEGORIES):
                expected = sum(1 for loc in hard_only if loc.kind == kind)
                with self.subTest(stage=stage, category=kind):
                    self.assertEqual(on_hard[2 + 2 * position] - off_hard[2 + 2 * position], expected)
            self.assertEqual(on_hard[GLOBAL + 1] - off_hard[GLOBAL + 1], len(TrackerData.HARD_ONLY_IDS))

    def test_treetops_all_reachable_boxes_read_complete_on_normal(self) -> None:
        treetops = TrackerData.STAGE_INDEX["Treetops"]
        reachable = [i for i in TrackerData.STAGE_LOCATIONS[treetops][BOX] if i not in TrackerData.HARD_ONLY_IDS]
        block = TrackerData.tracker_bytes(treetops, reachable, 0, hard=False)
        self.assertEqual(block[1 + 2 * BOX], block[2 + 2 * BOX])
        block = TrackerData.tracker_bytes(treetops, reachable, 0, hard=True)
        self.assertEqual(block[1 + 2 * BOX] + 1, block[2 + 2 * BOX])

    def test_hard_only_already_checked_still_counts_off_hard(self) -> None:
        # Collected or checked by a co-op partner: never show more checked than the total.
        treetops = TrackerData.STAGE_INDEX["Treetops"]
        everything = TrackerData.STAGE_LOCATIONS[treetops][BOX]
        block = TrackerData.tracker_bytes(treetops, everything, 0, hard=False)
        self.assertEqual(block[1 + 2 * BOX], len(everything))
        self.assertEqual(block[2 + 2 * BOX], len(everything))

    def test_client_reads_difficulty_for_the_counts(self) -> None:
        for difficulty, hard in ((0, False), (1, False), (Ram.DIFFICULTY_HARD, True)):
            with self.subTest(difficulty=difficulty):
                mem = Memory(bytes(BLOCK_LENGTH), 0, bytes(Ram.AP_BLOCK_SIZE), difficulty)
                mem.set(Ram.STAGE_INDEX, TrackerData.STAGE_INDEX["Treetops"])
                Tracker.tracker_counts(mem, [], set())
                total = mem.get(Ram.AP_TRACKER + 2 + 2 * BOX)
                expected = TrackerData.tracker_bytes(TrackerData.STAGE_INDEX["Treetops"], [], 0, hard)
                self.assertEqual(total, expected[2 + 2 * BOX])
        with self.assertRaises(KeyError):
            Memory(bytes(BLOCK_LENGTH), 0, bytes(Ram.AP_BLOCK_SIZE), 1).set(Ram.DIFFICULTY, 3)


class TestHardOnlyPanel(unittest.TestCase):
    """The SNI Client panel follows the same rule as the in-game Tracker."""

    def setUp(self) -> None:
        self.statuses = tracker_logic.location_statuses([], False, True)
        self.hard_only = {s.location_id for s in self.statuses if s.hard_only}
        self.assertTrue(self.hard_only)

    def test_treetops_total_drops_off_hard(self) -> None:
        on_hard = gui.stage_rows(gui.visible_statuses(self.statuses, set(), True), set(), None)
        off_hard = gui.stage_rows(gui.visible_statuses(self.statuses, set(), False), set(), None)
        self.assertEqual(on_hard["Treetops"][1] - off_hard["Treetops"][1], 1)
        for stage in on_hard:
            if stage != "Treetops":
                self.assertEqual(on_hard[stage], off_hard[stage])

    def test_hard_only_not_listed_as_remaining_off_hard(self) -> None:
        lines = gui.remaining_lines(gui.visible_statuses(self.statuses, set(), False), "Treetops", set(), None)
        self.assertFalse(any("Hard difficulty only" in line for line in lines))
        lines = gui.remaining_lines(gui.visible_statuses(self.statuses, set(), True), "Treetops", set(), None)
        self.assertTrue(any("Hard difficulty only" in line for line in lines))

    def test_checked_hard_only_still_counts_off_hard(self) -> None:
        visible = gui.visible_statuses(self.statuses, self.hard_only, False)
        self.assertTrue(self.hard_only <= {s.location_id for s in visible})


if __name__ == "__main__":
    unittest.main()
