"""Prompt Lab: run the same message or the whole test set through each prompt version."""
import time

from . import nlu, prompts

PAUSE = 4.5  # seconds between test calls (free tier: about 15 requests a minute)


def parse_with(version: str, text: str, business: dict, now, retries: int = 0) -> dict:
    started = time.perf_counter()
    result = nlu.llm_parse(text, business, now, version=version, retries=retries)
    return {"version": version, "result": result, "error": None if result else nlu.last_llm_error,
            "seconds": round(time.perf_counter() - started, 2)}


def score(result: dict | None, expected: dict) -> dict:
    result = result or {}
    return {f: (result.get(f) or None) == expected[f] for f in prompts.FIELDS}


def evaluate(version: str, business: dict) -> dict:
    """Accuracy of one prompt version on prompts.TEST_SET (exact match per field and per message).

    Calls run one after another with a short pause, to stay under the free tier's per-minute limit.
    A call that still fails (quota, network) is reported but left out of the accuracy numbers.
    """
    rows = []
    for i, (text, expected) in enumerate(prompts.TEST_SET):
        if i:
            time.sleep(PAUSE)
        out = parse_with(version, text, business, prompts.TEST_NOW, retries=2)
        marks = score(out["result"], expected) if out["result"] else None
        rows.append({"text": text, "expected": expected, "got": out["result"], "error": out["error"],
                     "correct": marks, "all_correct": bool(marks) and all(marks.values()), "seconds": out["seconds"]})
    done = [r for r in rows if r["correct"]]
    n = len(done) or 1
    return {
        "version": version, "description": prompts.DESCRIPTIONS[version], "messages": len(rows),
        "answered": len(done), "fully_correct": sum(r["all_correct"] for r in done),
        "field_accuracy": {f: round(sum(r["correct"][f] for r in done) / n, 3) for f in prompts.FIELDS},
        "failed_calls": len(rows) - len(done),
        "avg_seconds": round(sum(r["seconds"] for r in done) / n, 2),
        "rows": rows,
    }
