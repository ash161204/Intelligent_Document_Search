# Intelligent Document Search

Store company documents and find the right one by typing keywords or asking a question.
Results are ranked (keyword + meaning), and each one explains **why** it matched. With an API key, the app also writes a short answer that cites the documents.

## Start it

You need **Docker Desktop**.

```bash
git clone https://github.com/ash161204/Intelligent_Document_Search.git
cd Intelligent_Document_Search
docker compose up --build
```

- App: **http://localhost:3000**
- API docs (Swagger): **http://localhost:8000/docs**

The first build takes a few minutes (it downloads PyTorch and the embedding model). The 15 sample documents load automatically.

### Without Docker (optional)
```bash
# backend (Python 3.11+)
cd backend
python -m venv .venv && .venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-dev.txt
uvicorn app.main:app --reload                            # http://localhost:8000

# frontend (Node 18+), in a second terminal
cd frontend
npm install
npm run dev                                              # http://localhost:5173
```
Tests: `cd backend && pytest`. Ranking quality report: `cd backend && python -m scripts.evaluate`.

## The API key (optional, for AI answers)

Search works **without** a key. The key only adds two extras: query rewriting and AI answers with citations.

1. Go to **https://openrouter.ai** and sign in (Google or GitHub login works).
2. Open **https://openrouter.ai/keys** and click **Create Key**. Copy it (it starts with `sk-or-`).
3. In the project folder, copy `.env.example` to a new file named **`.env`** and paste the key:
   ```
   OPENROUTER_API_KEY=sk-or-...
   OPENROUTER_MODEL=openrouter/free
   ```
4. Restart: `docker compose up -d`. The page header shows **LLM on**.

`.env` is ignored by git. Never put the key in `.env.example`.
`openrouter/free` uses free models (rate-limited). For faster, steadier answers, set `OPENROUTER_MODEL` to any model listed on openrouter.ai.

## What's inside

| Part | What it does |
|---|---|
| Storage | SQLite: create, read, update, delete documents (name, category, description, content, timestamps). Duplicate names rejected (409). |
| Keyword ranking | BM25 with field weights (title > category > description > content). |
| Meaning ranking | Sentence embeddings (all-MiniLM-L6-v2) over chunks of each document. |
| Hybrid (default) | Both rankings merged with Reciprocal Rank Fusion. |
| Questions | Question words are stripped, then hybrid search. Each result has a reason, the best sentence, and a strong/partial/weak label. |
| No-result handling | Off-topic queries (e.g. "quantum physics") return a clear "no documents matched" message instead of random results. |
| Optional AI | Query rewriting and grounded answers with [n] citations (OpenRouter). Cross-encoder re-ranking under *Advanced options*. |

Main API endpoints: `GET /documents/search?q=...`, `POST /query`, `GET/POST /documents`, `GET/PATCH/DELETE /documents/{id}`, `GET /health`.

## Assumptions and known limitations

- Documents are plain-text English, and the collection is small (search indexes are kept in memory and rebuilt after every change).
- A document name must be unique (case-insensitive). Category is free text.
- Relevance scores are relative to each query (BM25 and RRF scores aren't percentages). "No meaningful result" uses two rules: a keyword match must cover at least half the query words, and a meaning-only match needs similarity of at least 0.32.
- Keyword search doesn't know synonyms ("PTO" vs "leave") or fix typos. Meaning-based search covers part of this.
- SQLite supports one writer at a time, which is fine for this scope but not for heavy concurrent use.
- Free OpenRouter models are rate-limited and can be slow. If the LLM doesn't respond, the search results are still returned.
- No authentication or deployment setup (out of scope per the brief).

## Add-ons with more time

1. **File uploads:** upload PDF/Word files, extract the text automatically, keep the originals in object storage (S3/MinIO).
2. **Search at scale:** move to PostgreSQL with full-text search and pgvector, so the index lives in the database instead of in memory.
3. **Login and permissions:** users, roles, and documents visible only to the right teams.
4. **Streaming answers:** show the AI answer word by word, and let users ask follow-up questions in a chat.
5. **Better ranking:** synonyms ("PTO" = "leave"), typo tolerance ("databse"), learning from which results users click.
6. **Search analytics:** dashboard of popular queries and queries that returned nothing (shows missing documentation).
7. **Admin screen:** add, edit and delete documents from the UI (today this is done through the API / Swagger).
8. **Caching and monitoring:** cache frequent queries, add metrics and alerts, run CI tests on every push.
