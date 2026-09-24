"""Enumerate legal prize-box placements and precommitted guesses without reading GT."""

import argparse
from itertools import combinations_with_replacement
from pathlib import Path


def guaranteed_coins(minimum_per_box: int = 0) -> int:
    """Return the three-box maximin for 30 coins and a difference of 6; use minimum_per_box for boundary checks and raise if no placement is legal."""
    if isinstance(minimum_per_box, bool) or not isinstance(minimum_per_box, int) or minimum_per_box < 0:
        raise ValueError("minimum_per_box must be a non-negative integer")
    placements = []
    for first in range(minimum_per_box, 31):
        for second in range(minimum_per_box, 31 - first):
            third = 30 - first - second
            amounts = (first, second, third)
            if (third >= minimum_per_box and max(amounts) >= 2
                    and any(left - right == 6 for left in amounts for right in amounts)):
                placements.append(amounts)
    if not placements:
        raise ValueError("no legal placement")
    best = 0
    # The host can reorder boxes arbitrarily, so only size-sorted guesses need enumeration.
    for guesses in combinations_with_replacement(range(31), 3):
        worst = min(sum(guess for guess, actual in zip(guesses, placement) if guess <= actual)
                    for placement in placements)
        best = max(best, worst)
    return best


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("/app/answer.txt"))
    args = parser.parse_args()
    args.output.write_text(str(1000 * guaranteed_coins()), encoding="utf-8")
