"""Compare the parser prompt versions (v1, v2, v3) on the labelled test set.

Usage:  GEMINI_API_KEY=... python -m scripts.prompt_eval [v1 v2 v3]
"""
import sys

from bookingbot import lab, prompts
from bookingbot.config import load_business


def main(versions):
    business = load_business()
    print(f"{'version':8} {'fully correct':>14} {'intent':>7} {'service':>8} {'date':>6} {'time':>6} {'avg s':>6}")
    for v in versions:
        r = lab.evaluate(v, business)
        acc = r["field_accuracy"]
        print(f"{v:8} {r['fully_correct']:>8}/{r['messages']:<5} {acc['intent']:>7.0%} {acc['service']:>8.0%} "
              f"{acc['date']:>6.0%} {acc['time']:>6.0%} {r['avg_seconds']:>6}")
        for row in r["rows"]:
            if not row["all_correct"]:
                wrong = [f for f, ok in row["correct"].items() if not ok]
                print(f"   miss {wrong}: {row['text']!r} -> {row['got'] or row['error']}")


if __name__ == "__main__":
    main(sys.argv[1:] or list(prompts.PROMPTS))
