"""Store each chunk in Qdrant twice: as a Voyage embedding (meaning) and for BM25 (words).

Run: uv run --env-file .env python index.py
"""
import json
import uuid
from itertools import groupby

import voyageai
from qdrant_client import QdrantClient, models

MODEL = "voyage-context-4"
COLLECTION = "regulens"
BM25 = "qdrant/bm25"  # keyword search, computed inside Qdrant
MAX_TOKENS = 30_000  # Voyage allows 32,000 per request; leave a margin


def embedding_text(chunk):
    """What gets embedded: the article title helps the text make sense."""
    return f"{chunk['title']}\n{chunk['section']}\n{chunk['text']}"


def groups(chunks, count):
    """Cut one document into runs of neighbouring chunks that fit in a request."""
    group, size = [], 0
    for chunk in chunks:
        tokens = count(embedding_text(chunk))
        if group and size + tokens > MAX_TOKENS:
            yield group
            group, size = [], 0
        group.append(chunk)
        size += tokens
    yield group


def main():
    voyage = voyageai.Client(max_retries=5)  
    database = QdrantClient(url="http://localhost:6333")
    chunks = [json.loads(line) for line in open("chunks.jsonl")]

    # Start from an empty collection, so re-running never leaves old chunks behind.
    if database.collection_exists(COLLECTION):
        database.delete_collection(COLLECTION)
    database.create_collection(
        COLLECTION,
        vectors_config={"dense": models.VectorParams(size=1024, distance=models.Distance.COSINE)},
        # IDF: a rare word counts for more than a common one.
        sparse_vectors_config={"bm25": models.SparseVectorParams(modifier=models.Modifier.IDF)},
    )

    # An index on the roles keeps filtered search fast.
    database.create_payload_index(COLLECTION, "allowed_roles", models.PayloadSchemaType.KEYWORD)

    total = 0
    for source, document in groupby(chunks, key=lambda c: c["source"]):
        for group in groups(list(document), lambda t: voyage.count_tokens([t], model=MODEL)):
            result = voyage.contextualized_embed(
                inputs=[[embedding_text(c) for c in group]],
                model=MODEL,
                input_type="document",
            )
            total += result.total_tokens
            database.upsert(COLLECTION, points=[
                models.PointStruct(
                    id=str(uuid.uuid5(uuid.NAMESPACE_URL, chunk["id"])),
                    vector={
                        "dense": vector,
                        "bm25": models.Document(text=embedding_text(chunk), model=BM25),
                    },
                    payload=chunk,
                )
                for chunk, vector in zip(group, result.results[0].embeddings, strict=True)
            ])
        print(f"{source}: stored", flush=True)

    stored = database.count(COLLECTION).count
    assert stored == len(chunks), f"expected {len(chunks)} chunks, database has {stored}"
    print(f"\n{stored} chunks stored, {total:,} tokens used")


if __name__ == "__main__":
    main()
