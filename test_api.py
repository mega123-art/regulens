"""Quick checks for the citation rule. Run: uv run python test_api.py"""
from api import Answer, check

sent = {"a-1", "a-2"}
good = Answer(answered=True, answer="EUR 50", cited_ids=["a-1"])
assert check(good, sent) == good
assert not check(Answer(answered=True, answer="x", cited_ids=["made-up"]), sent).answered
assert not check(Answer(answered=True, answer="x", cited_ids=[]), sent).answered
print("all checks passed")
