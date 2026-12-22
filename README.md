# TechFix

**Upload a product manual, describe the problem, and get guided to a fix one step at a time, with the exact page shown.**

Manuals are long, and people rarely know the manual's own words for their problem. TechFix searches one manual by keywords *and* meaning, suggests one step at a time, checks each step against the manual before showing it, and says so when the manual doesn't cover the question.

**Try it without an account:** open `/demo` on the live site, or click "Try it now". Real manuals are already there.

![TechFix suggests one step and shows the manual page it comes from](docs/screenshot.png)

On 3,925 test questions about 42 real manuals it had never been tuned on:

| Correct page is | Earlier version of this project | TechFix |
|---|---|---|
| the first result | 65.8% | **80.5%** |
| in the first 3 | 87.8% | **93.0%** |
| in the first 5 | 92.4% | **95.7%** |

How this was measured, and its limits: [backend/evals/README.md](backend/evals/README.md).

## What it does

- **No sign-up needed:** every visitor can start as a guest with a private, temporary account. Signing up later keeps everything.
- **Sample manuals:** a real 3D printer manual and the real Ubuntu 16.04 guide, both openly licensed, plus a made-up washing machine. Each has example questions to click ([sources and licences](backend/data/samples/README.md)).
- **Private library:** sign up, upload PDF manuals (10 MB, 400 pages), rename and delete them. Only the owner can open a manual.
- **Search:** the five best pages, with the matching passage and how strong the match is. The page itself is shown alongside.
- **Honest misses:** "This manual may not cover that" instead of a confident wrong page.
- **Guided help** (with an API key): one safe step, "Did that help?", then the next step or "time for a technician". Every step links to its pages, and conversations are saved.
- **Reads drawings:** for questions like "where is the filter?", a vision model looks at the page itself.

Not supported yet: scanned PDFs without text.

## Run it

**With Docker**

```bash
docker compose up --build     # then open http://localhost:3000
```

**Without Docker** (Python 3.12, Node 22 or newer). A real Postgres with pgvector is installed by pip, so there is nothing else to set up.

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate                 # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app                   # http://localhost:8000/docs

cd frontend                            # in a second terminal
npm install
npm run dev                            # http://localhost:5173
```

The first start downloads two small search models. Tests: `pytest` in `backend/`. To put it online, see [docs/DEPLOY.md](docs/DEPLOY.md).

**Guided help:** copy `.env.example` to `.env`, add a free [Groq](https://console.groq.com/keys) key, and restart. Without a key, TechFix is a search tool.

## How it works

```
Upload   PDF -> lines with their text size -> headings -> 80-word passages -> vectors -> Postgres
Search   question -> keyword ranking (BM25)  --+
                  -> meaning ranking (vectors) +-> combine -> re-rank the top 20 -> best 5 pages

Guide    message -> plan -> research -> look at pictures? -> write one step -> check -> show it
                              ^                                                  |
                              +------ not supported, or unsafe: try again (2x) --+
```

The guide is a [LangGraph](https://github.com/langchain-ai/langgraph) workflow ([backend/app/agent.py](backend/app/agent.py)):

| Agent | Job |
|---|---|
| Planner | turns "it stinks" into the words a manual uses, and picks the searches |
| Researcher | runs the searches in this user's manual only |
| Picture reader | describes the drawings on the best two pages, only when the question needs it |
| Writer | proposes one step and names its sources |
| Checker | plain code rejects missing sources, invented numbers, and cleaning steps without their "unplug it first" warning; then a different model checks the claims |

If the last try fails the check as well, the user is told that no answer could be confirmed. Simple lookups with a strong match skip the planner and the AI check, which saves two calls.

| Part | Used |
|---|---|
| Frontend | React, TypeScript, Vite |
| Backend | FastAPI, Python |
| Database | Postgres with pgvector |
| Agents | LangGraph; gpt-oss-120b writes, gpt-oss-20b plans and checks, a Qwen vision model reads pictures (Groq) |
| Search models (on the server, no GPU) | `bge-small-en-v1.5` for meaning, `ms-marco-MiniLM-L-6-v2` for re-ranking |

Some choices, and why:

- **Passages know their section.** "Rinse it under warm water" is useless alone, so each passage keeps its heading. Headings are found by their larger print.
- **Exact vector search.** A search covers one manual, a few hundred passages, so an approximate index would only lose accuracy.
- **The benchmark runs the app's own code** (`app/search/pipeline.py`), so the numbers describe what users get.
- **ONNX instead of PyTorch** keeps the server small.

## Privacy and security

- Search runs entirely on the server. Without an API key, nothing is sent to anyone.
- With a key, the conversation and the passages that were found go to the AI provider, plus up to two page pictures when a question needs them. The whole file and the user's email are never sent.
- LangSmith tracing is off by default. Turned on, it records conversations and passages at LangSmith.
- Passwords are hashed with Argon2, and session cookies are HttpOnly and stored only as hashes. Repeated wrong passwords are blocked for 15 minutes.
- Everyone can read the sample manuals, but conversations about them are private.
- Guest accounts stop working after 24 hours. Their data is deleted when the next guest starts. Guests can keep 2 manuals and have a smaller AI limit.
- Deleting a manual or an account removes the file, its text and its vectors immediately.
- The settings for a public server (HTTPS cookies, storage and AI limits) are in [docs/DEPLOY.md](docs/DEPLOY.md).
