"""Print the result of mutation testing, and fail if too many mutants survive.

`just mutate` runs this. mutmut itself has no limit to set.
"""

import json
import sys
from pathlib import Path

STATISTICS = Path("mutants/mutmut-cicd-stats.json")


def main(minimum: float) -> int:
    """Return 1 if fewer mutants than this percentage were caught."""
    counts = json.loads(STATISTICS.read_text(encoding="utf-8"))
    # A mutant that never finishes was noticed too.
    caught = counts["killed"] + counts["timeout"]
    tested = caught + counts["survived"] + counts["suspicious"] + counts["no_tests"]
    score = 100 * caught / tested
    print(f"The tests caught {caught:,} of {tested:,} mutants, {score:.1f}%.")
    if score < minimum:
        print(f"That is less than {minimum}%. See them with `uv run mutmut browse`.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(float(sys.argv[1])))
