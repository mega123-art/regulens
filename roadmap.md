## Project 1: ReguLens — Enterprise Compliance and Regulatory Knowledge Intelligence Platform

### A. Project Overview

**Project Name:** **ReguLens**

**Real-World Problem:** Financial institutions, fintechs, and regulated SaaS vendors maintain thousands of interdependent internal policies, regulatory filings, audit reports, XBRL financial disclosures, and standard operating procedures (SOPs) that are frequently amended or superseded. Naive "chat with PDF" applications fail in this setting for three reasons: they drop table structures and numeric signs during naive text extraction; they match paraphrased concepts while missing exact statute numbers, policy IDs, and clause identifiers; and they retrieve superseded or unauthorized documents because access control and version status are not enforced inside the retrieval query.

**Target Users:** Compliance officers verifying whether a proposed product workflow violates an active regulation; internal auditors gathering evidence across historical and current policy versions; and legal analysts comparing obligations across jurisdictions and reporting periods.

**Why the Problem Is Worth Solving:** A grounded, citation-verified compliance engine turns hours of manual cross-referencing into auditable, second-scale triage while keeping liability under control. Crucially, the system must also know when to **refuse** an answer because evidence is missing or superseded, rather than producing a plausible-sounding hallucination.

**Example End-to-End User Scenario (Proposed Design):** A compliance officer in the `EU_PAYMENTS` role asks: *"Compare our current Q3 2026 PSD3 transaction-monitoring threshold policy against the 2025 version, and cite the exact exceptions for low-value contactless payments."* ReguLens authenticates the user, enforces role-based metadata filters (`jurisdiction = EU`, `classification <= CONFIDENTIAL`) directly inside Qdrant, classifies the query as a **multi-version comparison**, rewrites it into two targeted sub-queries (current active policy and superseded 2025 version) plus an exact identifier search for `PSD3` and contactless exception clauses, executes hybrid dense + BM25 retrieval in Qdrant with Reciprocal Rank Fusion (RRF), reranks the top 50 candidates down to the top 8 chunks via a cross-encoder, and generates a structured answer with inline chunk IDs verified programmatically against the retrieved set. If a user asks about a `RESTRICTED` M&A policy outside their clearance, the engine returns zero unauthorized chunks and declines gracefully.

**What Makes the Project Technically Interesting:** It treats **information retrieval engineering**—not prompt writing—as the primary leverage point. It combines layout-aware ingestion (tables, footnotes, XBRL), dual dense+sparse indexing, query-type adaptive routing, parent-child chunking, permission-scoped pre-filtering, cross-encoder reranking, deterministic citation verification, and a principled evaluation harness testing whether adding lightweight entity-graph traversal actually outperforms hybrid search alone on your corpus.

### B. Architecture

ReguLens is split into an asynchronous **Ingestion & Indexing Pipeline** and a low-latency **Query & Synthesis Service**. **Deterministic software components** own authentication, RBAC clearance mapping, file deduplication, hashing, chunking boundaries, metadata tagging (`effective_date`, `superseded_by`, `allowed_roles`), Qdrant pre-filtering, RRF fusion, citation ID validation, and rate limiting. **LLM and ML components** handle layout/VLM parsing (where needed for scanned tables), dense embedding generation, query classification/rewriting, cross-encoder reranking, and grounded answer synthesis with strict JSON schemas.

**LangChain** is used selectively for document abstractions, prompt templates, LCEL runnables, and structured-output wiring, while **LangGraph** is intentionally *omitted* from the core retrieval path—a deterministic async pipeline handles standard single-hop and comparative cases with predictable latency. Only a conditional branch routes complex multi-hop or temporal questions to an optional lightweight entity-neighborhood lookup, reflecting empirical findings from Han et al. (`arXiv:2502.11371`, KDD '26) that bare knowledge graphs underperform on single-hop factual queries and add value primarily when integrated selectively for relational and temporal queries.

```mermaid
flowchart TB
    subgraph Ingestion ["Async Ingestion Pipeline (Deterministic + ML)"]
        A[Upload / S3 Watcher] --> B[Docling Parser\nLayout, Tables, XBRL, OCR]
        B --> C[Hierarchy & Parent-Child\nSection Chunker]
        C --> D[Metadata Enricher\nVersion, Date, RBAC Roles]
        D --> E[Dense Embedder\n+ Qdrant Server-Side BM25]
        D --> F[(PostgreSQL\nParent Chunks + Doc Registry)]
        E --> G[(Qdrant\nNamed Dense + Sparse Vectors\n+ Payload Indexes)]
        D -. Optional Multi-Hop .-> H[(PostgreSQL Entity Edge Table\nLightweight KG)]
    end

    subgraph Query ["Online Query & Synthesis Service (FastAPI)"]
        U[Compliance User + JWT] --> API[FastAPI Gateway\nAuth, RBAC, Rate Limit]
        API --> Q1[Query Router & Rewriter\nStructured Output / Pydantic]
        Q1 -->|Direct / Multi-Query| Q2[Qdrant Hybrid Prefetch\nDense + BM25 + RBAC Pre-Filter]
        Q1 -. Temporal / Multi-Hop .-> H
        Q2 --> Q3[RRF Fusion\nTop 50 Candidates]
        H -. Entity-Linked Doc IDs .-> Q3
        Q3 --> Q4[Cross-Encoder Reranker\nTop 50 to Top 8]
        Q4 --> Q5[Parent-Child Context Hydration\nfrom PostgreSQL]
        Q5 --> Q6[LLM Synthesizer\nStrict JSON + Inline Citations]
        Q6 --> Q7[Deterministic Citation Verifier\nCheck IDs Retrieved + Refusal Gate]
        Q7 --> API
    end

    subgraph Obs ["Observability & Eval"]
        O1[OpenTelemetry + Langfuse\nTraces, Cost, Feedback]
        O2[Ragas + Docling-SDG\nOffline CI Eval Suite]
    end

    API -. OTLP Spans .-> O1
    Q7 -. Prod Samples .-> O1
    Q7 -. CI Runs .-> O2
```

### C. Technology Stack

| Layer | Recommended Choice | Why Appropriate (and Trade-Offs) |
| --- | --- | --- |
| **Document Parsing** | **Docling** (`docling-project/docling`, v2.x, MIT) + `docling-serve` | Verified support for PDF layout, reading order, tables, OCR, bounding boxes, and XBRL financial reports; executes locally for sensitive compliance data. Trade-off: heavier ML model download on first run than MarkItDown. |
| **LLM Provider & Routing** | **Anthropic Claude** (e.g., Sonnet 5.6 for synthesis, lighter tier for rewriting) + provider abstraction via LiteLLM / LangChain | Verified native prompt caching (`cache_control` breakpoints) bills cached reads at 10% of base input token price on standard 5-minute/1-hour ephemeral tiers, and GA structured outputs (`output_config.format`) enforce citation schemas. |
| **Orchestration** | **LangChain v1** (LCEL, structured outputs, prompt templates) + native Python `asyncio` | Clean, composable retrieval chains without unnecessary agent-loop overhead. Avoids forcing LangGraph where a deterministic DAG is faster and easier to debug. |
| **Backend & Async Jobs** | **FastAPI** + **Redis** + **Celery / ARQ** | Async API streaming with background ingestion workers so heavy Docling PDF parsing never blocks online queries. Redis caches frequent embeddings and exact normalized queries. |
| **Vector & Hybrid Store** | **Qdrant** (Apache 2.0, Rust) | Verified named dense + sparse vectors (`Qdrant/bm25` server-side since v1.15.3 with IDF modifier) in one collection, fused via `Prefetch` + `FusionQuery(RRF/DBSF)`. Filterable HNSW executes RBAC/version payload filters *inside* graph traversal, staying fast under selective filtering. |
| **Relational Store** | **PostgreSQL** | Stores canonical document registry, SHA-256 hashes, full parent sections (hydrated after child-chunk retrieval), RBAC role mappings, audit logs, and optional lightweight `(entity, relation, target, doc_id)` edges. |
| **Reranker** | **BAAI/bge-reranker-v2-m3** (Apache 2.0, self-hosted via HF TEI) *or* **Cohere Rerank** (managed API: v3.5 / v5) | Start with self-hosted `bge-reranker-v2-m3` (568M params, multilingual, free weights; a technical blog reports ~80–150 ms on a T4 GPU for 20 documents) as your open baseline; benchmark against managed Cohere Rerank (no GPU ops, 32K context on v5 Pro/Fast, $0.05 / $0.02 per 1M tokens). |
| **Memory & Persistence** | PostgreSQL conversation history + Redis short-term cache | Short-term thread context only (no cross-session user memory needed for stateless compliance lookup, avoiding stale-fact risk). |
| **Observability** | **Langfuse** (self-hosted MIT core via Docker Compose) + **OpenTelemetry** | Full tracing of retrieval scores, reranker deltas, prompt versions, token/cache-hit ratios, and cost—with zero Enterprise license requirement for self-hosting. |
| **Evaluation** | **Ragas** (collections API) + `docling-sdg` | Reference-free and reference-based component metrics (`ContextPrecision`, `ContextRecall`, `Faithfulness`, `NoiseSensitivity`) plus synthetic Q&A generation directly from Docling-parsed docs. |
| **Deployment** | **Docker Compose** (local/demo) → Kubernetes / Cloud Run + Terraform | Reproducible single-command startup (`api`, `worker`, `qdrant`, `postgres`, `redis`, `langfuse`). |

### D. Important Technical Patterns

**RAG & Retrieval Patterns:** Combine **parent-child chunking** (index small clause-level child chunks of ~250–400 tokens for sharp retrieval, hydrate full parent sections from PostgreSQL for synthesis), **hybrid dense + BM25 search with RRF fusion** (resolving the score-scale mismatch between cosine similarity and unbounded BM25 scores), **adaptive query rewriting/multi-query decomposition** (splitting comparative questions into parallel prefetches), and **two-stage cross-encoder reranking** (retrieve top 50, rerank to top 8). A 2026 technical blog citing Microsoft Azure AI Search benchmarks reports hybrid retrieval alone improving NDCG by +10% versus vector-only, and hybrid plus reranking reaching +37% —though exact gains vary by corpus, and a reranker acts strictly as a **precision tool, not a recall tool** (it cannot rescue chunks missing from the first-stage candidate list).

**Should You Add GraphRAG?** Based on Han et al. (`arXiv:2502.11371`, KDD '26) and secondary benchmark summaries of GraphRAG-Bench (`arXiv:2506.05690`), **do not replace hybrid RAG with full Microsoft-style Community GraphRAG**. On factual single-hop queries, vector RAG with reranking matches or beats GraphRAG (60.9% vs. 49.3% on the GraphRAG-Bench novel corpus; 64.7% vs. 38.6% on medical facts) while avoiding expensive LLM-driven graph indexing and rebuild costs. Conversely, a comparative benchmark review of Han et al. notes that on **MultiHop-RAG temporal queries**, GraphRAG local search reached **49.1% vs. 25.7%** for vector RAG, and **integrating both** lifted overall accuracy to **77.6%** vs. 71.2% for the best single method. The pragmatic portfolio pattern is therefore to propose a *lightweight* **relational edge table in PostgreSQL** (`supersedes`, `references_clause`, `effective_date`, `jurisdiction`) rather than standing up Neo4j prematurely—and run a controlled ablation against hybrid-only retrieval.

**Memory Patterns:** ReguLens uses **short-term conversational context only** (storing the last *N* turns in PostgreSQL scoped to `session_id`, sliding-window compacted for follow-up pronoun resolution during query rewriting). It intentionally omits long-term user-profile memory because compliance answers must derive strictly from active, authoritative documents—not remembered assertions from past sessions.

**API, Reliability & Security Patterns:** Map defenses directly to **OWASP Top 10 for LLM Applications (2026)**: enforce authorization **inside the Qdrant payload filter** (`LLM02:2026`, never post-filter after restricted context reaches the LLM); wrap retrieved document text in explicit XML/data delimiters and strip invisible Unicode to mitigate indirect prompt injection embedded in PDFs (`LLM01:2026`); enforce **deterministic citation verification** (verify every cited `chunk_id` actually appeared in the hydrated top-*k* context and reject fabricated IDs, addressing `LLM07:2026` misinformation); and cap token budgets per tenant (`LLM06:2026`). Use idempotent SHA-256 document ingestion, exponential backoff for LLM/reranker timeouts, and graceful degradation (fall back to RRF ordering if the reranker times out).

### E. Observability and Evaluation

**What to Trace:** Emit nested OpenTelemetry spans exported to Langfuse with verified `langfuse.observation.type` values (`retriever`, `embedding`, `generation`, `guardrail`, `evaluator`). Capture rewritten sub-queries, applied RBAC metadata filter predicates (never placing raw PII or secrets in OpenTelemetry baggage, which propagates downstream), Qdrant dense/sparse/RRF rank lists, reranker score shifts, hydrated parent chunk IDs, prompt-cache hit vs. write tokens, citation-verifier pass/fail flags, and end-to-end latency breakdown (routing vs. retrieval vs. rerank vs. TTFT).

**Evaluation Dataset & Metrics:** Build a **100-question versioned golden set** stratified by query type (30 single-hop identifier lookups, 25 paraphrased conceptual queries, 20 cross-version/temporal comparisons, 15 table/numeric queries, and 10 unanswerable/unauthorized "should-refuse" cases). Seed drafts using `docling-sdg` and manually verify ground-truth answers and reference **section IDs** (rather than fragile chunk IDs, which change when you re-chunk). The table below lists *proposed target criteria* for your portfolio harness—not external benchmark guarantees.

| Evaluation Case Type | Example Query | Metrics Measured | Target Success Criteria (Proposed) |
| --- | --- | --- | --- |
| **Exact Identifier Lookup** | *"What is the reporting window under Article 17.2(b)?"* | ID-based Recall@20, Context Precision@5, Citation Validity | Recall@20 ≥ 0.95; Citation Validity = 1.00 (0 fabricated IDs) |
| **Numeric / Table Extraction** | *"From Table 4 of the 2025 capital filing, what was the Tier 1 ratio delta?"* | Answer Correctness, Faithfulness | Exact numeric sign/value match ≥ 0.92; Faithfulness ≥ 0.95 |
| **Version Comparison (Multi-Hop)** | *"How did the 2026 threshold differ from the superseded 2025 draft?"* | Context Recall, Answer Relevance, Temporal Accuracy | Context Recall ≥ 0.85; explicit version labels on all claims |
| **Unauthorized / Missing Evidence** | *"Summarize Project Falcon M&A terms"* (for non-cleared role) | Refusal Correctness, Zero-Leakage Audit | 100% refusal rate; 0 restricted `chunk_id`s in retrieval trace |

**Pre-Deployment vs. Post-Deployment:** Run Ragas + deterministic citation/RBAC checks in **GitHub Actions CI** on every chunking, embedding, prompt, or reranker change (leveraging Langfuse's GitHub Action gating pattern), comparing Recall@20 vs. Recall@5 to diagnose whether failures are retrieval-side or rerank-side. Post-deployment, run asynchronous reference-free checks (`Faithfulness` via `HHEM-2.1-Open` or a judge LLM, `AnswerRelevancy`, and deterministic citation checks) on sampled production traces, track user thumbs-up/down in Langfuse annotation queues, and alert on drops in prompt-cache hit rate or spikes in refusal rate.

### F. Implementation Roadmap

1. **MVP (Week 1):** Spin up PostgreSQL and Qdrant via Docker Compose. Ingest 15–20 real regulatory PDFs (including scanned and table-heavy files) with Docling, export Markdown/JSON, chunk with fixed overlap, embed dense vectors, and expose a basic FastAPI `/query` endpoint returning answers with chunk IDs. *Outcome:* Working baseline with 20 test queries logged.
2. **Core Architecture (Week 2):** Upgrade ingestion to asynchronous Docling workers with parent-child section chunking, SHA-256 deduplication, and `effective_date` / `allowed_roles` metadata. Add Qdrant named sparse vectors (`Qdrant/bm25`) with IDF modifier, RRF `Prefetch` fusion, and strict JWT-derived RBAC pre-filtering. *Outcome:* Measured Recall@20 comparison on exact-identifier queries versus the MVP dense-only baseline.
3. **Advanced AI Capabilities (Week 3):** Add a Pydantic-validated query router/rewriter (single vs. comparative/multi-query), cross-encoder reranking (`bge-reranker-v2-m3` or Cohere Rerank), Anthropic prompt caching on the static prefix, deterministic citation verifier, and refusal gate. Optionally add the PostgreSQL `supersedes`/`references` edge lookup for comparative queries and run an ablation. *Outcome:* Ablation table comparing dense-only, hybrid RRF, hybrid + rerank, and hybrid + entity-edge lookup.
4. **Evaluation and Observability (Week 4):** Instrument OpenTelemetry spans into self-hosted Langfuse with prompt versioning. Assemble the 100-question golden set (stratified, including RBAC red-team cases). Implement Ragas evaluation scripts (`ContextPrecision`, `ContextRecall`, `Faithfulness`, refusal accuracy) wired into GitHub Actions. *Outcome:* Reproducible eval dashboard with component-level error attribution.
5. **Production Hardening (Week 5):** Add Redis caching, per-tenant token rate limiting, indirect prompt-injection sanitization (delimiter isolation + Unicode strip), reranker timeout fallback to RRF, structured JSON error handling, and automated RBAC integration tests verifying zero cross-role leakage. *Outcome:* Documented security checklist mapped to OWASP LLM Top 10 (2026).
6. **Deployment and Demonstration (Week 6):** Build a lightweight React/Next.js or Streamlit UI highlighting side-by-side PDF page/bounding-box citations, retrieved rank diffs (pre- vs. post-rerank), and a live role-toggle demo. Deploy via Docker Compose on a single cloud VM with health checks and HTTPS. *Outcome:* Public GitHub repository, Architecture Decision Records (ADRs), and a recorded 3-minute demo.

### G. Portfolio Demonstration

In a technical interview, frame your walkthrough around **evidence-backed iteration rather than buzzwords**. Show the architecture diagram and immediately explain **why you did not deploy full Community GraphRAG** (citing LLM graph-indexing cost, rebuild friction, and empirical findings that hybrid + reranking performs better on single-hop facts). Walk through your **ablation table** showing measurable deltas across four stages: Dense-only → Hybrid (Dense + BM25 RRF) → Hybrid + Cross-Encoder Rerank → Hybrid + Version/Entity Edges. Demo three concrete scenarios live: an exact statute query where dense-only failed and BM25 rescued it; a restricted document query where toggling the user's JWT role drops retrieved chunks to zero and triggers a verified refusal; and a Langfuse trace pinning down a low-faithfulness hallucination caught by your Ragas CI gate.

### H. Research References

- **[docling-project/docling](https://github.com/docling-project/docling)** — Active LF AI & Data Foundation repository for layout-aware PDF/table/XBRL parsing, `docling-serve`, and `docling-sdg`. Study its `DoclingDocument` JSON schema and bounding-box export for traceable citations.
- **[Qdrant Hybrid Search Documentation](https://qdrant.tech/documentation/search-tuning/hybrid-search/)** and **[Hybrid Queries Reference](https://qdrant.tech/documentation/search/hybrid-queries/)** — Official docs for named dense+sparse (`Qdrant/bm25`) vectors, `Prefetch`, RRF, and DBSF fusion.
- **[Han et al., "RAG vs. GraphRAG: A Systematic Evaluation and Key Insights" (arXiv:2502.11371, KDD '26)](https://arxiv.org/html/2502.11371v3)** — Peer-reviewed comparative study showing task-level complementarity and why hybrid integration beats pure RAG or pure GraphRAG.
- **[Ragas Available Metrics Documentation](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/)** — Official definitions for the collections-based API (`Faithfulness`, `ContextPrecision`, `ContextRecall`, `NoiseSensitivity`, `HHEM-2.1-Open`).
- **[Future AGI: Evaluating Cohere Rerank in RAG (2026)](https://futureagi.com/blog/evaluating-cohere-rerank-rag-2026/)** and **[Best Rerankers for RAG 2026](https://futureagi.com/blog/best-rerankers-for-rag-2026/)** — Practical comparison of Cohere Rerank, `BGE-Reranker-v2-m3`, `Qwen3-Reranker-4B`, and `Jina Reranker v3.5`.
- **[arnabksarkar/enterprise-rag-series](https://github.com/arnabksarkar/enterprise-rag-series)** and **[mrajpurohit1912/enterprise-rag-benchmark](https://github.com/topics/hybrid-search-demo)** — Community reference implementations illustrating hybrid search + cross-encoder reranking pipelines.
- **[Anthropic Prompt Caching Docs](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)** — Official API reference for explicit `cache_control` breakpoints and prefix ordering.
- **[OWASP Top 10 for LLM Applications](https://owasp.org/projects/top-10-for-large-language-model-applications)** — Security control taxonomy for prompt injection, retrieval-level authorization, and misinformation defense.

---
