"""Find chunks by meaning and by exact words, then merge the two lists.

Run: uv run --env-file .env python search.py "your question"
"""
import sys

import voyageai
from qdrant_client import QdrantClient, models

from index import BM25, COLLECTION, MODEL

CANDIDATES = 20  # how many each method proposes before merging


def search(question, limit=5):
    result = voyageai.Client(max_retries=5).contextualized_embed(
        inputs=[[question]], model=MODEL, input_type="query"
    )
    meaning = result.results[0].embeddings[0]
    words = models.Document(text=question, model=BM25)
    # RRF merges by position in each list, because the two kinds of score can't be compared.
    # No access filtering yet: every user sees everything.
    return QdrantClient(url="http://localhost:6333").query_points(
        COLLECTION,
        prefetch=[
            models.Prefetch(query=meaning, using="dense", limit=CANDIDATES),
            models.Prefetch(query=words, using="bm25", limit=CANDIDATES),
        ],
        query=models.FusionQuery(fusion=models.Fusion.RRF),
        limit=limit,
    ).points


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or sys.exit("Give me a question.")
    for hit in search(question):
        chunk = hit.payload
        print(f"{hit.score:.3f}  {chunk['id']}  [{chunk['section']}]")
        print(f"       {' '.join(chunk['text'].split())[:200]}\n")
