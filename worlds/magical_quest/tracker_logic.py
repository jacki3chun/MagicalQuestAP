# =================
# = Tracker Logic =
# =================
# Pure logic for the client's tracker panel (gui.py): which Locations are in logic for a set of received Items.
# Built from the same data tables as Regions.py and Rules.py (gates_data, locations_data), with no Kivy and no
# rule_builder, so the client can run it on every update. test/test_tracker_logic.py checks it against the world's
# own rules.

import re
from collections import Counter
from typing import Dict, Iterable, List, NamedTuple, Optional, Set

from .data import gates_data as gates
from .data import locations_data as data
from .data.items_data import STARTING_ID
from .names import item_name as I
from .names import region_name as R

_TOKEN = re.compile(r"\s*([A-Z]+|[()&|])")
TOKEN_LABELS = {"W": "Wizard", "F": "Firefighter", "M": "Mountaineer", "COINS": "300 Coins",
                "EMBLEMS": f"{gates.EMBLEMS_REQUIRED} Emblems"}


class Inventory:
    """What the rule tokens mean for one set of received Items."""

    def __init__(self, item_names: Iterable[str], progressive_costumes: bool = False):
        self.counts = Counter(item_names)
        wizard = I.progressive_wizard if progressive_costumes else I.wizard_costume
        firefighter = I.progressive_firefighter if progressive_costumes else I.firefighter_costume
        self.tokens = {
            "W": self.counts[wizard] > 0,
            "F": self.counts[firefighter] > 0,
            "M": self.counts[I.mountaineer_costume] > 0,
            "COINS": self.counts[I.coins_300] > 0,
            "EMBLEMS": self.counts[I.petes_emblem] >= gates.EMBLEMS_REQUIRED,
        }

    def has(self, name: str) -> bool:
        return self.counts[name] > 0


def evaluate(expression: str, tokens: Dict[str, bool]) -> bool:
    """Evaluates a gates_data rule string ("" is always true; '&' binds tighter than '|')."""
    parts = _TOKEN.findall(expression)
    if not parts:
        return True
    position = 0

    def or_expression() -> bool:
        nonlocal position
        value = and_expression()
        while position < len(parts) and parts[position] == "|":
            position += 1
            right = and_expression()
            value = value or right
        return value

    def and_expression() -> bool:
        nonlocal position
        value = factor()
        while position < len(parts) and parts[position] == "&":
            position += 1
            right = factor()
            value = value and right
        return value

    def factor() -> bool:
        nonlocal position
        token = parts[position]
        position += 1
        if token == "(":
            value = or_expression()
            position += 1  # ")"
            return value
        return tokens[token]

    return or_expression()


def describe(expression: str) -> str:
    """A rule string for people: "F | (M & W)" -> "Firefighter or (Mountaineer and Wizard)"."""
    words = {"&": "and", "|": "or", "(": "(", ")": ")"}
    out = [TOKEN_LABELS.get(token, words.get(token, token)) for token in _TOKEN.findall(expression)]
    return " ".join(out).replace("( ", "(").replace(" )", ")")


class LocationStatus(NamedTuple):
    name: str
    location_id: int
    stage: Optional[str]     # Stage region, None for the General Store Upgrades
    in_logic: bool
    needs: str               # what is missing, for people ("" when in logic)
    hard_only: bool


def reachable_regions(inventory: Inventory) -> Set[str]:
    """The regions reachable with these Items: the Stage needs its Map Fragment, each Level the exit rule of the
    Level before it, each Store its door rule, and the General Store any Store."""
    tokens = inventory.tokens
    reached: Set[str] = set()
    for stage, levels in gates.STAGE_LEVELS.items():
        if not inventory.has(gates.STAGE_ENTRY[stage]):
            continue
        reached.add(stage)
        reached.add(levels[0])
    exits = {(source, target): rule for source, target, rule in gates.LEVEL_EXITS}
    for levels in gates.STAGE_LEVELS.values():
        for source, target in zip(levels, levels[1:]):
            if source in reached and evaluate(exits[(source, target)], tokens):
                reached.add(target)
    for level, store, rule in gates.STORE_DOORS:
        if level in reached and evaluate(rule, tokens):
            reached.add(store)
    if any(store in reached for _, store, _ in gates.STORE_DOORS):
        reached.add(R.general_store)
    return reached


def _path_rule(region: str) -> List[str]:
    """Every rule on the way into a region from its Stage: the Map Fragment is handled separately."""
    for stage, levels in gates.STAGE_LEVELS.items():
        if region in levels:
            exits = {target: rule for _, target, rule in gates.LEVEL_EXITS}
            index = levels.index(region)
            return [exits[level] for level in levels[1:index + 1] if exits[level]]
    for level, store, rule in gates.STORE_DOORS:
        if region == store:
            return _path_rule(level) + ([rule] if rule else [])
    return []


def location_statuses(item_names: Iterable[str], progressive_costumes: bool = False,
                      skater_requires_costume: bool = True) -> List[LocationStatus]:
    """Every Location with whether it is in logic now and, if not, what it still needs."""
    inventory = Inventory(item_names, progressive_costumes)
    reached = reachable_regions(inventory)
    out = []
    for loc in data.LOCATIONS:
        rule = loc.rule
        if loc.name in data.SKATER_LOCATIONS and not skater_requires_costume:
            rule = ""
        region_ok = loc.region in reached
        own_ok = evaluate(rule, inventory.tokens)
        needs: List[str] = []
        if not region_ok:
            if loc.region == R.general_store:
                needs.append("any Store")
            else:
                fragment = gates.STAGE_ENTRY.get(loc.stage)
                if fragment and not inventory.has(fragment):
                    needs.append(fragment)
                needs += [describe(r) for r in _path_rule(loc.region) if not evaluate(r, inventory.tokens)]
        if rule and not own_ok:
            needs.append(describe(rule))
        out.append(LocationStatus(loc.name, STARTING_ID + loc.id_offset, loc.stage, region_ok and own_ok,
                                  ", ".join(dict.fromkeys(needs)), loc.hard_only))
    return out


def goal_in_logic(item_names: Iterable[str], progressive_costumes: bool = False) -> bool:
    inventory = Inventory(item_names, progressive_costumes)
    return data.EVENT_REGION in reachable_regions(inventory) and evaluate(data.EVENT_RULE, inventory.tokens)
