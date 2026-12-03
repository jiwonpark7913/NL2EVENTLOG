"""Activity-label normalization for independently reviewed graph components."""

from collections import defaultdict
from dataclasses import dataclass
import re
import unicodedata

VERDICTS = frozenset(('equivalent', 'different', 'overgeneralized', 'oversegmented', 'pending'))

def label_key(value):
    """PURPOSE: Normalize spelling only. INPUT: An activity label. OUTPUT: NFKC, case-folded word tokens."""
    return ' '.join(re.findall(r'[^\W_]+', unicodedata.normalize('NFKC', str(value)).casefold()))


@dataclass(frozen=True)
class ActivityDecision:
    """A predeclared decision for one raw label and one concept."""

    gold: str
    predicted: str
    verdict: str
    rule: str


class ActivityPolicy:
    """Resolve names without occurrence overlap or source data."""

    def __init__(self, concepts, aliases, decisions=()):
        """PURPOSE: Index a many-to-one policy.
        INPUT: Declared concepts, aliases, and scoped frozen decisions. OUTPUT: Indexes for independent label resolution.
        """
        names = frozenset(concepts)
        self.decisions = defaultdict(dict)
        self.options = defaultdict(set)
        for decision in decisions:
            if decision.verdict not in VERDICTS:
                raise ValueError(f'Invalid activity verdict: {decision.verdict}')
            if decision.gold not in names:
                continue
            key = label_key(decision.predicted)
            previous = self.decisions[key].get(decision.gold)
            if previous and previous.verdict != decision.verdict:
                raise ValueError(f'Conflicting frozen decisions for {key!r} and {decision.gold!r}')
            self.decisions[key][decision.gold] = decision
        for name in names:
            for label in (name, *aliases.get(name, ())):
                self.options[label_key(label)].add(name)

    def resolve(self, label):
        """PURPOSE: Resolve at most one concept. INPUT: One raw name. OUTPUT: Concept or None, verdict, provenance."""
        key = label_key(label)
        rules = self.decisions.get(key, {})
        approved = set(self.options.get(key, ())) - set(rules)
        approved.update(name for name, rule in rules.items() if rule.verdict == 'equivalent')
        if len(approved) == 1:
            name = next(iter(approved))
            return name, 'equivalent', rules[name].rule if name in rules else 'canonical_or_frozen_alias'
        if len(approved) > 1:
            return None, 'pending', 'ambiguous_registered_label'
        rejected = {rule.verdict for rule in rules.values()}
        if len(rejected) == 1:
            return None, next(iter(rejected)), 'frozen_decision'
        return None, 'pending', 'unregistered_or_ambiguous'


