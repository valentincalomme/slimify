"""Rules for finding what a package can't do without."""

from collections.abc import Collection, Mapping, Sequence
from typing import cast

from hypothesis import given
from hypothesis import strategies as st

from slimify.diagnosis import Problem, _Checks, _search, _Trial
from slimify.slimming import Item


class FakeTrial:
    """A package of which things can be removed, without any files."""

    def __init__(self, count: int) -> None:
        """Make this many things."""
        self.items = tuple(Item(str(n)) for n in range(count))
        self.removed: set[Item] = set()

    def remove(self, items: Collection[Item]) -> None:
        """Remove these, and put back the rest."""
        self.removed = set(items)


class FakeChecks:
    """A package that breaks when all things of a group are gone."""

    def __init__(self, trial: FakeTrial, groups: Mapping[str, list[set[int]]]) -> None:
        """Set the groups that each module needs."""
        self.trial = trial
        self.groups = {
            where: [{trial.items[n] for n in group} for group in found]
            for where, found in groups.items()
        }

    def broken(self, where: str) -> bool:
        """Tell whether something that has to stay is gone."""
        return any(group <= self.trial.removed for group in self.groups[where])

    def import_all(self) -> Problem | None:
        """Import both modules."""
        return self.import_these(["a", "b"])

    def import_these(self, modules: Sequence[str]) -> Problem | None:
        """Import some modules."""
        broken = [module for module in modules if self.broken(module)]
        return Problem("broken", broken[0]) if broken else None

    def run_command(self) -> Problem | None:
        """Run the command."""
        return Problem("failed") if self.broken("command") else None


GROUPS = st.lists(st.sets(st.integers(0, 11), min_size=1, max_size=3), max_size=3)


class TestDiagnosis:
    """The search finds what a package needs, without trying everything."""

    @given(
        st.integers(12, 20),
        st.fixed_dictionaries({"a": GROUPS, "b": GROUPS, "command": GROUPS}),
    )
    def test_search_finds_enough_and_not_too_much(
        self, count: int, groups: dict[str, list[set[int]]]
    ) -> None:
        """The package works without the rest, and breaks without any one that stays.

        When groups overlap, a later find can make an earlier one superfluous.
        Looking for that would take another run for each, so there it is allowed.
        """
        trial = FakeTrial(count)
        checks = FakeChecks(trial, groups)
        found = list(_search(cast("_Trial", trial), cast("_Checks", checks)))
        needed = [need.item for need in found]
        assert len(needed) == len(set(needed)), "something was found twice"

        def breaks(removed: set[Item]) -> bool:
            trial.remove(removed)
            return any(map(checks.broken, groups))

        rest = set(trial.items) - set(needed)
        assert not breaks(rest), "it still breaks with everything that was found"
        members = [n for found in groups.values() for group in found for n in group]
        if len(members) == len(set(members)):
            assert len(needed) == sum(map(len, groups.values())), (
                "one thing in each group is enough"
            )
            for item in needed:
                assert breaks(rest | {item}), f"{item} was not needed"
