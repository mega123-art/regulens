# ReguLens

Ask a question about EU payment rules or company policy, and get an answer with the exact passages behind it.

![A question about DemoPay's contactless limit, answered with two cited passages](docs/screenshot.png)

General "chat with your PDF" tools have trouble with compliance documents. They mix up old and current versions, lose the numbers in tables and charts, and can show people text they are not cleared to read. ReguLens is built around those three problems, and it says so when the documents do not hold the answer.

The library has ten documents: seven public ones (PSD2, DORA, the authentication rules and their 2022 amendment, the 2023 Payment Services Regulation proposal and its annexes, and the 2025 EBA-ECB fraud report) and three from DemoPay, a company invented for this project.

## How a question is answered

```mermaid
flowchart LR
    Q[Question and role] --> S[Split into searches<br/>if it has several parts]
    S --> H[Search Qdrant<br/>only documents the role may read]
    H --> R[Rerank 20 chunks<br/>keep 5]
    R --> P[Fetch the full sections<br/>from PostgreSQL]
    P --> A[Claude Haiku writes<br/>an answer with citations]
    A --> C{Were all cited<br/>passages sent?}
    C -- yes --> O[Answer and sources]
    C -- no --> N[Not answered]
```

- **Access is enforced inside the search.** Chunks a role may not read are never retrieved, so they cannot reach the model. There is no login: the request states the role, to keep the demo simple.
- **Small chunks to search, large sections to read.** A chunk of about 350 tokens matches precisely. The model then reads the whole section around it, so it sees the conditions and exceptions too.
- **Keyword search only when it helps.** Adding BM25 to every question lowered the search score, so it runs only when the question contains a number, such as an article or a year.
- **Charts are searchable.** Claude Sonnet described each chart in the fraud report once, and those descriptions are indexed like text.
- **Every step is traced** in Langfuse: searches, order before and after reranking, prompts, tokens and timing.

## Results

Each question has an expected passage and an expected answer, taken from the source documents. "Search" counts questions where every expected passage was retrieved. "Answers" also includes questions that should be refused.

| Version | Search | Answers |
|---|---|---|
| Search without reranking | 34 of 39 | 44 of 47 |
| With the reranker | 37 of 39 | 45 of 47 |
| Chart descriptions kept in one piece | 38 of 39 | 47 of 47 |
| Questions split into separate searches | 39 of 39 | 46 of 47 |
| Policy numbers shown to the model | 39 of 39 | 47 of 47 |

The system was improved using those 47 questions, so they flatter it. So 33 new ones were written and run before changing anything:

| | Search | Answers |
|---|---|---|
| **33 unseen questions, first run** | **27 of 29** | **30 of 33** |

One test in that set had passed a wrong answer. It was made stricter, and the score above counts that answer as wrong.

No chunk was retrieved for a role that may not read it in any run. Scores come from single runs, and answers vary slightly between runs. The full history is in [scores.txt](scores.txt).

## Known limits

- Search does not follow cross-references. PSD2 Article 7 sets capital by service number, and the numbers are explained in an annex, so a question that needs both can fail.
- The splitting step sometimes adds a search for a DemoPay policy that the question did not ask about.
- Chart values were read by a model. They are labelled that way in the sources, and should be checked against the PDF.

## Run it

You need Docker, [uv](https://docs.astral.sh/uv/), Node 20.19 or later, and API keys for [Voyage](https://www.voyageai.com/) and [OpenRouter](https://openrouter.ai/). Both services charge for use.

Create a file named `.env`:

```
VOYAGE_API_KEY=...
OPEN_ROUTER_KEY=...
# optional, for tracing
LANGFUSE_PUBLIC_KEY=...
LANGFUSE_SECRET_KEY=...
LANGFUSE_BASE_URL=https://cloud.langfuse.com
```

Load the documents (once):

```bash
docker compose up -d --wait
uv run python parse.py                      # PDFs to text
uv run python chunk.py                      # text to chunks and sections
uv run --env-file .env python index.py      # embed the chunks (about 340,000 Voyage tokens)
```

Build the page and start the service:

```bash
npm --prefix web install
npm --prefix web run build
uv run --env-file .env uvicorn api:app
```

Open http://localhost:8000. To see the access control, ask "How much is DemoPay paying for TapCo?" as an executive, then as an employee.

## Test it

```bash
uv run python test_chunk.py
uv run python test_api.py
QUESTIONS=new_questions.json uv run --env-file .env python eval.py "what I changed"
```

The first two are free. The last one calls the paid APIs and adds a line to `scores.txt`.

## Files

| File | What it does |
|---|---|
| `parse.py`, `caption.py`, `chunk.py`, `index.py` | Turn documents into searchable chunks |
| `search.py` | Role filter, search and reranking |
| `api.py` | Splitting, answering, citation check and the web service |
| `db.py` | Document list and full sections in PostgreSQL |
| `eval.py`, `*_questions.json` | Question sets and scoring |
| `web/` | The React page |
