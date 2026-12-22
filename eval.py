"""Step 6: ask every question in questions.json and score the results.

Run: uv run --env-file .env python eval.py "what I changed"
"""
import json
import os
import re
import sys
from datetime import datetime

from fastapi import HTTPException

from api import Question, query
from search import search

# QUESTIONS=hard_questions.json picks another set
file = os.environ.get("QUESTIONS", "questions.json")
questions = json.load(open(file))
chunks = {c["id"]: c for c in map(json.loads, open("chunks.jsonl"))}


def has(chunk, source, pattern):
    return chunk["source"] == source and re.search(pattern, f"{chunk['section']}\n{chunk['text']}")


# Check the test itself first: every expected passage must exist somewhere.
for item in questions:
    for source, pattern in item["find"]:
        assert any(has(c, source, pattern) for c in chunks.values()), f"no chunk matches {source} /{pattern}/"

searched = found = correct = leaked = 0
for number, item in enumerate(questions, 1):
    role = item.get("role", "employee")
    try:
        reply = query(Question(question=item["question"], role=role))
    except HTTPException as error:  # a failed reply counts as wrong; the run goes on
        reply = {"answered": None, "answer": error.detail,
                 "retrieved_ids": [hit.payload["id"] for hit in search(item["question"], role)]}
    got = [chunks[i] for i in reply["retrieved_ids"]]
    leaked += sum(role not in c["allowed_roles"] for c in got)

    search_ok = all(any(has(c, *wanted) for c in got) for wanted in item["find"])
    if item["refuse"]:
        answer_ok = reply["answered"] is False
        mark = "  -   "
    else:
        answer_ok = (
            reply["answered"]
            and all(re.search(p, reply["answer"]) for p in item["answer"])
        )
        searched += 1
        found += search_ok
        mark = "found " if search_ok else "MISSED"
    correct += answer_ok
    if len(reply.get("searches", [])) > 1:
        print(f"{number:2}  split: {' | '.join(reply['searches'])}")

    print(f"{number:2}  search {mark}  answer {'ok   ' if answer_ok else 'WRONG'}  {item['question'][:70]}")
    if not answer_ok:
        print(f"      said: {' '.join(reply['answer'].split())[:170]}")

score = f"search {found}/{searched}, answers {correct}/{len(questions)}, leaked chunks {leaked}"
print(f"\n{score}")
label = " ".join(sys.argv[1:]) or "no label"
with open("scores.txt", "a") as log:
    log.write(f"{datetime.now():%Y-%m-%d %H:%M}  {score}  ({file}: {label})\n")
