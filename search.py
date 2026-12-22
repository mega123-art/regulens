"""Find chunks by meaning and by exact words, merge the two lists, then rerank.

Run: uv run --env-file .env python search.py "your question" [role]
"""
import os
import re
import sys

import voyageai
from langfuse import get_client, observe
from qdrant_client import QdrantClient, models

from index import BM25, COLLECTION, MODEL, embedding_text

CANDIDATES = 20  # how many each method proposes, and how many the reranker reads
RERANKER = "rerank-3"
# "off" keeps the order search produced, to compare scores
RERANK = os.environ.get("RERANK", "on")
# "off" = meaning only, "on" = always add BM25, "auto" = let the router decide
KEYWORDS = os.environ.get("KEYWORDS", "auto")


def use_keywords(question):
    """The router. A number (year, article, document code) means exact words matter."""
    if KEYWORDS == "auto":
        return bool(re.search(r"\d", question))
    return KEYWORDS == "on"


def listing(hits):
    """Short lines for a trace record: which chunks, in what order, with what score."""
    return [f"{h.score:.3f} {h.payload['id']} [{h.payload['section']}]" for h in hits]


# Langfuse records each call: what went in, how long it took, and what we add below.
@observe(name="search", as_type="retriever", capture_output=False)
def search(question, role, limit=5):
    """Only chunks that `role` may read are searched, so others can never be returned."""
    allowed = models.Filter(must=[
        models.FieldCondition(key="allowed_roles", match=models.MatchValue(value=role))
    ])
    voyage = voyageai.Client(max_retries=5)
    result = voyage.contextualized_embed(
        inputs=[[question]], model=MODEL, input_type="query"
    )
    meaning = result.results[0].embeddings[0]
    words = models.Document(text=question, model=BM25)
    # The reranker needs a longer list to choose from than we return.
    wanted = max(CANDIDATES, limit) if RERANK == "on" else limit
    database = QdrantClient(url="http://localhost:6333")
    if not use_keywords(question):
        hits = database.query_points(COLLECTION, query=meaning, using="dense", query_filter=allowed, limit=wanted).points
    else:
        # RRF merges by position in each list, because the two kinds of score can't be compared.
        hits = database.query_points(
            COLLECTION,
            prefetch=[
                models.Prefetch(query=meaning, using="dense", filter=allowed, limit=CANDIDATES),
                models.Prefetch(query=words, using="bm25", filter=allowed, limit=CANDIDATES),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=wanted,
        ).points
    before = listing(hits)  # scores change below, so write them down first
    if RERANK == "on" and hits:
        # The reranker reads the question and each chunk together, and puts the best first.
        ranked = voyage.rerank(question, [embedding_text(h.payload) for h in hits], model=RERANKER, top_k=limit)
        for r in ranked.results:
            hits[r.index].score = r.relevance_score
        hits = [hits[r.index] for r in ranked.results]
    get_client().update_current_span(
        output=listing(hits[:limit]),
        metadata={"before_rerank": before, "keywords": use_keywords(question), "reranked": RERANK == "on"},
    )
    return hits


if __name__ == "__main__":
    question = sys.argv[1] if len(sys.argv) > 1 else sys.exit("Give me a question.")
    role = sys.argv[2] if len(sys.argv) > 2 else "employee"
    for hit in search(question, role):
        chunk = hit.payload
        print(f"{hit.score:.3f}  {chunk['id']}  [{chunk['section']}]")
        print(f"       {' '.join(chunk['text'].split())[:200]}\n")
