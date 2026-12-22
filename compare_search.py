"""Score search alone (no answers, no OpenRouter cost) with keywords off, on and routed.

Run: uv run --env-file .env python compare_search.py
"""
import json
import re

import search

SETS = ["questions.json", "hard_questions.json", "id_questions.json"]
chunks = [json.loads(line) for line in open("chunks.jsonl")]


def has(chunk, source, pattern):
    return chunk["source"] == source and re.search(pattern, f"{chunk['section']}\n{chunk['text']}")


totals = {"off": 0, "on": 0, "auto": 0}
asked = 0
print(f"{'question set':22} {'off':>5} {'on':>5} {'auto':>5}")
for name in SETS:
    items = [i for i in json.load(open(name)) if i["find"]]  # refusals have nothing to find
    scores = {}
    for mode in totals:
        search.KEYWORDS = mode
        scores[mode] = 0
        for item in items:
            for wanted in item["find"]:  # a typo here must not look like a search miss
                assert any(has(c, *wanted) for c in chunks), f"no chunk matches {wanted}"
            got = [h.payload for h in search.search(item["question"], item.get("role", "employee"))]
            scores[mode] += all(any(has(c, *wanted) for c in got) for wanted in item["find"])
        totals[mode] += scores[mode]
    asked += len(items)
    print(f"{name:22} " + " ".join(f"{scores[m]:>5}" for m in totals) + f"   of {len(items)}")
print(f"{'total':22} " + " ".join(f"{totals[m]:>5}" for m in totals) + f"   of {asked}")
