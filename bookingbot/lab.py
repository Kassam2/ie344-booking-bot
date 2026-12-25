"""Prompt Lab: run the same message or the whole test set through each prompt version."""
import time
from concurrent.futures import ThreadPoolExecutor

from . import nlu, prompts


def parse_with(version: str, text: str, business: dict, now) -> dict:
    started = time.perf_counter()
    result = nlu.llm_parse(text, business, now, version=version)
    return {"version": version, "result": result, "error": None if result else nlu.last_llm_error,
            "seconds": round(time.perf_counter() - started, 2)}


def score(result: dict | None, expected: dict) -> dict:
    result = result or {}
    return {f: (result.get(f) or None) == expected[f] for f in prompts.FIELDS}


def evaluate(version: str, business: dict) -> dict:
    """Accuracy of one prompt version on prompts.TEST_SET (exact match per field and per message)."""
    def one(item):
        text, expected = item
        out = parse_with(version, text, business, prompts.TEST_NOW)
        marks = score(out["result"], expected)
        return {"text": text, "expected": expected, "got": out["result"], "error": out["error"],
                "correct": marks, "all_correct": all(marks.values()), "seconds": out["seconds"]}

    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(one, prompts.TEST_SET))
    n = len(rows)
    return {
        "version": version, "description": prompts.DESCRIPTIONS[version], "messages": n,
        "fully_correct": sum(r["all_correct"] for r in rows),
        "field_accuracy": {f: round(sum(r["correct"][f] for r in rows) / n, 3) for f in prompts.FIELDS},
        "failed_calls": sum(1 for r in rows if r["got"] is None),
        "avg_seconds": round(sum(r["seconds"] for r in rows) / n, 2),
        "rows": rows,
    }
