"""Quick checks for the citation rule. Run: uv run python test_api.py"""
from api import Answer, as_passage, check

sent = {"a-1", "a-2"}
good = Answer(answered=True, answer="EUR 50", cited_ids=["a-1"])
assert check(good, sent) == good
assert not check(Answer(answered=True, answer="x", cited_ids=["made-up"]), sent).answered
assert not check(Answer(answered=True, answer="x", cited_ids=[]), sent).answered
chunk = {"id": "a-1", "title": "T", "section": "S", "text": "x", "decimal_mark": None}
assert "status=" not in as_passage(chunk)
dated = chunk | {"status": "superseded", "effective_date": "2025-01-01"}
assert 'status="superseded" effective="2025-01-01"' in as_passage(dated)
assert 'number="DP-PAY-014"' in as_passage(chunk | {"doc_id": "DP-PAY-014"})
assert "number=" not in as_passage(chunk)
import search
search.KEYWORDS = "auto"
assert search.use_keywords("What does Article 95 require?")
assert not search.use_keywords("When can a parking machine skip checking who I am?")
import api
from types import SimpleNamespace as Hit
api.search = lambda text, role: [Hit(payload={"id": i}) for i in ("shared", text)]
assert [c["id"] for c in api.retrieve(["one", "two"], "employee")] == ["shared", "one", "two"]
print("all checks passed")
