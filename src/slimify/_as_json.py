"""Turns reports into what `--json` prints.

Everything in a report is included, so a new field can't be forgotten here. The
functions only change what would be hard to read for another program.
"""

import enum
from collections.abc import Collection
from dataclasses import Field, fields, is_dataclass
from datetime import datetime
from pathlib import PurePath
from typing import Any, ClassVar, Protocol

from slimify._as_text import find_tip
from slimify.comparison import Comparison
from slimify.dependencies import Dependencies
from slimify.diagnosis import Diagnosis, Need
from slimify.history import History
from slimify.inspection import Report
from slimify.makeup import Makeup
from slimify.slimming import CODE, COMMENTS, Item, SlimReport
from slimify.verification import Verification


class _Dataclass(Protocol):
    """What every dataclass has. Python has no public type for this."""

    __dataclass_fields__: ClassVar[dict[str, Field[Any]]]


def inspection_as_dict(
    report: Report, makeup: Makeup, dependencies: Dependencies | None
) -> dict[str, object]:
    """Return what `slimify inspect` found in one wheel."""
    result = _as_dict(report) | _as_dict(makeup)
    if dependencies is not None:
        # Inspecting counts all of them, so what is counted would say nothing new.
        found = _as_dict(dependencies, leave_out={"counted", "counted_size"})
        found["direct"] = [
            {
                "name": direct.package.name,
                "version": direct.package.version,
                # The rest of the package is in the list with all of them.
                **_as_dict(direct, leave_out={"package"}),
            }
            for direct in dependencies.direct
        ]
        result["dependencies"] = found
    return result


def slimming_as_dict(
    report: SlimReport, verification: Verification | None
) -> dict[str, object]:
    """Return what `slimify slim` did with one wheel."""
    result = _as_dict(report)
    if verification is not None:
        result["verification"] = _as_dict(verification)
    return result


def comparison_as_dict(comparison: Comparison) -> dict[str, object]:
    """Return what `slimify compare` found."""
    return _as_dict(comparison)


def history_as_dict(history: History) -> dict[str, object]:
    """Return what `slimify history` found."""
    return _as_dict(history)


def diagnosis_as_dict(diagnosis: Diagnosis) -> dict[str, object]:
    """Return what `slimify diagnose` found."""
    # `slimify slim` shows what was removed. Here it is about what has to stay.
    slimmed = {"removed", "changed", "skipped", "reads_docstrings", "savings"}
    slimmed |= {"unmatched", "automatic"}
    return {
        **_as_dict(diagnosis.report, leave_out=slimmed),
        **_as_dict(diagnosis, leave_out={"report"}),
        "tried": len(diagnosis.tried),
        "needs": [_need_as_dict(need) for need in diagnosis.needs],
    }


def _need_as_dict(need: Need) -> dict[str, object]:
    item, problem = need.item, need.problem
    return {
        **_as_dict(item),
        "kind": _item_kind(item),
        # These have a value that only means something inside slimify.
        "line": None if item.line in {CODE, COMMENTS} else item.line,
        "name": item.name or None,
        "problem": _as_dict(problem) | {"code": problem.code or None},
        "tip": find_tip(item, problem),
    }


def _item_kind(item: Item) -> str:
    if item.line is None:
        return "file"
    return {CODE: "code", COMMENTS: "comments"}.get(item.line, "docstring")


def _as_dict(report: _Dataclass, leave_out: Collection[str] = ()) -> dict[str, object]:
    """Return the fields and properties of a dataclass, as values that JSON has."""
    names = [field.name for field in fields(report)]
    names += [n for n, v in vars(type(report)).items() if isinstance(v, property)]
    return {n: _convert(getattr(report, n)) for n in names if n not in leave_out}


def _convert(value: object) -> object:
    if is_dataclass(value) and not isinstance(value, type):
        return _as_dict(value)
    if isinstance(value, tuple):
        return [_convert(part) for part in value]
    if isinstance(value, enum.Enum):
        return value.value
    if isinstance(value, PurePath):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    return round(value, 2) if isinstance(value, float) else value
