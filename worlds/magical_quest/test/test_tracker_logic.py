import random

from BaseClasses import CollectionState

from .. import tracker_logic
from ..data import locations_data
from ..names import item_name as I
from .bases import MagicalQuestTestBase

# Every Item the logic looks at
LOGIC_ITEMS = [I.treetops_map_fragment, I.dark_forest_map_fragment, I.fire_grotto_map_fragment,
               I.petes_peak_map_fragment, I.snowy_valley_map_fragment, I.petes_castle_map_fragment,
               I.wizard_costume, I.firefighter_costume, I.mountaineer_costume, I.coins_300] + [I.petes_emblem] * 5
PROGRESSIVE_LOGIC_ITEMS = [item for item in LOGIC_ITEMS if item not in (I.wizard_costume, I.firefighter_costume)] + \
                          [I.progressive_wizard, I.progressive_firefighter]


class TrackerMatchesWorld(MagicalQuestTestBase):
    """For random Item sets, the tracker's "in logic" must be exactly what the world's rules say."""
    run_default_tests = False
    options = {"game_mode": "map_fragments", "starting_stage": "treetops"}
    progressive = False
    skater_requires_costume = True

    def test_random_inventories(self) -> None:
        rng = random.Random(1234)
        pool = PROGRESSIVE_LOGIC_ITEMS if self.progressive else LOGIC_ITEMS
        precollected = [item.name for item in self.multiworld.precollected_items[self.player]]
        for trial in range(300):
            chosen = [item for item in pool if rng.random() < rng.random()]
            state = CollectionState(self.multiworld)
            for name in chosen:
                state.collect(self.world.create_item(name), True)
            statuses = tracker_logic.location_statuses(precollected + chosen, self.progressive,
                                                       self.skater_requires_costume)
            for status in statuses:
                world_says = self.multiworld.get_location(status.name, self.player).can_reach(state)
                with self.subTest(trial=trial, location=status.name, items=chosen):
                    self.assertEqual(status.in_logic, world_says)
                    self.assertEqual(status.needs == "", world_says, status.needs)
            goal = self.multiworld.get_location(locations_data.L.emperor_pete_event, self.player).can_reach(state)
            self.assertEqual(tracker_logic.goal_in_logic(precollected + chosen, self.progressive), goal)


class TrackerMatchesWorldProgressive(TrackerMatchesWorld):
    options = {"game_mode": "map_fragments", "starting_stage": "petes_castle", "progressive_costumes": True,
               "skater_requires_costume": False}
    progressive = True
    skater_requires_costume = False


class TestRuleText(MagicalQuestTestBase):
    run_default_tests = False

    def test_describe(self) -> None:
        self.assertEqual(tracker_logic.describe("F | (M & W)"), "Firefighter or (Mountaineer and Wizard)")
        self.assertEqual(tracker_logic.describe("COINS & W"), "300 Coins and Wizard")

    def test_evaluate_precedence(self) -> None:
        tokens = {"W": False, "F": True, "M": False, "COINS": False, "EMBLEMS": False}
        self.assertTrue(tracker_logic.evaluate("F | M & W", tokens))
        self.assertFalse(tracker_logic.evaluate("(F | M) & W", tokens))
        self.assertTrue(tracker_logic.evaluate("", tokens))
