"""Measure the sponsorship rules on labelled adverts and compare them with version 1.

    python evals/run_eval.py            show the scores
    python evals/run_eval.py --misses   also show what each version got wrong

To add a case: paste the wording from a real advert into sponsorship_cases.json,
decide the right label yourself, then run this.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from jobhunt_core.rules import OFFERS, REFUSES, UNCLEAR, read_sponsorship  # noqa: E402


def version_1(text: str) -> str:
    """The original rule: three exact phrases."""
    phrases = ("no sponsorship", "unable to sponsor", "cannot provide sponsorship")
    return REFUSES if any(phrase in text.lower() for phrase in phrases) else UNCLEAR


def version_2(text: str) -> str:
    return read_sponsorship(text)[0]


def measure(cases: list, classify) -> dict:
    results = [(case, classify(case["text"])) for case in cases]
    refusals = [guess for case, guess in results if case["expected"] == REFUSES]
    offers = [guess for case, guess in results if case["expected"] == OFFERS]
    return {
        "total": len(cases),
        "correct": sum(case["expected"] == guess for case, guess in results),
        "refusals": len(refusals), "refusals_caught": refusals.count(REFUSES),
        "offers": len(offers), "offers_found": offers.count(OFFERS),
        # The costly mistake: hiding a job that never refused sponsorship.
        "wrongly_hidden": sum(guess == REFUSES and case["expected"] != REFUSES for case, guess in results),
        "misses": [(case, guess) for case, guess in results if case["expected"] != guess],
    }


def main() -> None:
    cases = json.loads((HERE / "sponsorship_cases.json").read_text(encoding="utf-8"))
    for name, classify in (("version 1", version_1), ("version 2", version_2)):
        score = measure(cases, classify)
        print(f"{name}: {score['correct']}/{score['total']} correct, "
              f"refusals caught {score['refusals_caught']}/{score['refusals']}, "
              f"offers found {score['offers_found']}/{score['offers']}, wrongly hidden {score['wrongly_hidden']}")
        if "--misses" in sys.argv:
            for case, guess in score["misses"]:
                print(f"    said {guess}, should be {case['expected']}: {case['text']}")


if __name__ == "__main__":
    main()
