# IntervIQ: decision log

Every decision made on this project, of every type: process, architecture, stack, data, models, infra, privacy, UX.
Coding agents **add a row here as soon as a decision is made**, in the same change that records it in project.md / task.md.

How to add an entry:
- Give it the next ID and today's date (YYYY-MM-DD), and put it under the matching category.
- Write the choice, the options that were considered, and the reason (or the tradeoff that was accepted).
- **By** is who made it. Claude never decides alone (rules.md §8), so a Claude suggestion is recorded only once Akshat agrees.
- Never delete a row. If a decision changes, add a new row, and mark the old one `Superseded by D<n>`.
- Open questions are not decisions. They stay under "Still open" in project.md until they are made.

## Process

| ID | Date | Decision | Options / reason | By |
|----|------|----------|------------------|----|
| D1 | 2026-12-01 | Claude doesn't make design decisions. Every unmade choice is listed with options and tradeoffs for Akshat to pick. | Keeps Akshat in control of the design. | Akshat |
| D2 | not recorded | Coding agents never run `git` or `gh`. They write the exact commands and Akshat runs them. **Superseded by D33.** | Akshat is learning Git through the project and owns the repo history. | Akshat |
| D33 | 2026-12-05 | Coding agents may run git commands themselves, **except `commit` and `push`**, which Akshat always runs. | Replaces D2. Saves round trips on read-only and staging commands (status, log, fetch, add), while Akshat still controls what enters the history and what leaves the machine. | Akshat |
| D3 | 2026-12-04 | Keep this file, `docs/decision.md`, as the log of every decision. Agents update it automatically. | Decisions were scattered across project.md and task.md. | Akshat |
| D26 | 2026-12-04 | Branch names follow `type/short-description` (feat, fix, docs, chore, refactor, test). Commits follow Conventional Commits. See [git-workflow.md](git-workflow.md). | Other options: `type/area/desc` and `type/issue-id-desc`. This is the most common style, and it matches the commit types. | Akshat |
| D27 | 2026-12-04 | One concern per branch and PR. Docs and code go in separate PRs. | Other option: one PR per phase (large, mixed, hard to review). Small PRs are easier to review and to revert. | Akshat |
| D37 | 2026-12-06 | Queuing evaluator calls made during a daily limit moves from AI Phase 1 to AI Phase 6 (Redis Streams). In Phase 1 the gateway raises a clear "daily limit, retry after &lt;time&gt;" error. | Other option: an in-memory queue in Phase 1 (lost on restart, replaced in Phase 6). Avoids throwaway code. | Akshat (Claude suggested) |
| D28 | 2026-12-04 | PRs are merged with **squash and merge**. | Other options: rebase and merge, or a merge commit. Akshat asked for the production default, and Claude suggested squash, the common choice for short-lived branches: one clean commit per PR on `main`. | Akshat (Claude suggested) |

## Structure and architecture

| ID | Date | Decision | Options / reason | By |
|----|------|----------|------------------|----|
| D4 | 2026-12-01 | Top-level folders are `frontend/`, `backend/` and `ai/`. They replace `apps/`. | Clearer split by area. Contents unchanged. | Akshat |
| D5 | 2026-12-01 | Browser app: Next.js (App Router, TypeScript). | v1 had "Next.js or React". | Akshat |
| D6 | 2026-12-01 | Relational DB: Postgres. Only the Go backend writes to it. Since D58 this means the **app database**; the vector database is separate. | v1 had "SQLite or Postgres". | Akshat |
| D7 | 2026-12-01 | Job queue: Redis Streams. Live events: Redis pub/sub. Job status lives in Postgres. Turn on AOF persistence. | Redis was already kept for pub/sub, so all messaging stays in one place with lower latency, for about 30 lines of retry code. Postgres as the queue would only win if Redis were dropped. | Akshat |
| D8 | 2026-12-01 | Go clones repos into `data/workspace`. Python only reads them. | v1 had the ingest worker cloning. | Akshat |
| D9 | 2026-12-01 | Go ↔ Python talk over HTTP (SSE for streaming), specified in `contracts/openapi`. | Replaced `.proto` / gRPC (v1 had "HTTP or gRPC"). | Akshat |
| D10 | 2026-12-01 | The voice relay lives in Go. | Go already owns the session and the socket. | Akshat |
| D11 | 2026-12-01 | The hardware profile lives in the Model Gateway, not Go. | It belongs next to the model code. | Akshat |
| D29 | 2026-12-04 | The uv workspace root is `ai/`, not the repo root. `ai/pyproject.toml`, `ai/uv.lock`, `ai/.python-version` (Python 3.12, to match `ANSHIKA`) and `ai/.venv` all live there, and the members are `gateway` and `agents`. | Other option: the repo root, as first planned in project.md. Python is only used in `ai/`, so the root stays free of Python files. Side effect: `packages/contracts-py` must move under `ai/`, because uv workspace members must be inside the root (still open). | Akshat |

## Tooling

| ID | Date | Decision | Options / reason | By |
|----|------|----------|------------------|----|
| D30 | 2026-12-05 | Python lint and format: **ruff**. Python tests: **pytest**. | Other options: ruff + pytest + mypy (adds a type checker, slower checks; can be added later), or black + flake8 + isort + pytest (four tools that ruff replaces). Fewest tools that cover lint, format and tests. | Akshat (Claude suggested) |
| D34 | 2026-12-06 | Gateway HTTP server: **FastAPI + uvicorn**. | Other options: Starlette (lighter, but validation and OpenAPI by hand) or the standard library (no async or SSE helpers). Production standard; pydantic validation, SSE, and generated OpenAPI that can feed `contracts/openapi/gateway.yaml`. | Akshat (Claude suggested) |
| D35 | 2026-12-06 | The token budget counts prompt tokens with **tiktoken** (o200k encoding), and corrects itself from Groq's `x-ratelimit-*` headers after each call. | Other option: estimate characters / 4 (no dependency, less exact). tiktoken is close to gpt-oss's real tokenizer. | Akshat |
| D31 | 2026-12-05 | Dev tools are declared once, as a `dev` dependency group in `ai/pyproject.toml`, with one `[tool.ruff]` and one `[tool.pytest.ini_options]` there, shared by `gateway` and `agents`. | Other option: each package lists its own dev tools and config (duplication). uv installs the `dev` group by default, and ruff uses the root config for members that have no `[tool.ruff]`. | Akshat (Claude suggested) |
| D40 | 2026-12-07 | The RAG file filter matches `.gitignore` with **pathspec** (`GitIgnoreSpec`). Only the repo's root `.gitignore` is read; `skip_dirs` covers the big nested folders. | Other option: `fnmatch` by hand (misses `!`, `**`, anchoring and folder-only rules). pathspec follows git's own matching. | Akshat (Claude suggested) |
| D41 | 2026-12-07 | RAG config lives in `ai/agents/rag.yaml`, loaded with **pyyaml** (`safe_load`) and validated with **pydantic** (`extra="forbid"`, frozen). The path can be overridden with `AGENTS_RAG_FILE`. | Same pattern as the gateway's `models.yaml`. A typo or wrong type fails at startup instead of mid-ingest. | Akshat (Claude suggested) |

## Logging and errors

| ID | Date | Decision | Options / reason | By |
|----|------|----------|------------------|----|
| D60 | 2026-12-08 | Python logging uses the **stdlib `logging`** module with one shared setup: one line per record on stderr, **JSON** by default or readable text (`LOG_FORMAT=json\|text`), level from `LOG_LEVEL` (default INFO) for the service's own code; third-party libraries log WARNING and above only. Fields go in `extra=` and are written as key/value pairs, like Go's `slog`. uvicorn's logs go through the same handler, and its access log is replaced by one line per request. | Other options: structlog (nicer bound-field API, one more dependency) or plain text only (hard to search across services). No new dependency. | Akshat (Claude suggested) |
| D61 | 2026-12-08 | Errors: each service has typed error classes (`GatewayError`, `RagError` and subclasses). Gateway errors carry an HTTP `status` and `code`, and **global FastAPI exception handlers** turn every error (typed, `HTTPException`, validation) into one JSON shape: `{"error": {"code", "message", "request_id", ...}}`. Validation errors list only `loc` and `msg`, never the input. An unhandled exception becomes a 500 with no details, and is logged with its traceback. Errors are wrapped with `raise ... from e`, the Python version of Go's `%w`. | Other option: Go-style `(value, err)` returns (not idiomatic in Python; libraries raise anyway, and it doubles the code). | Akshat (Claude suggested) |
| D62 | 2026-12-08 | **Request IDs** through a `contextvars.ContextVar`. An ASGI middleware takes `X-Request-ID` if it is safe (1–64 of `A-Za-z0-9._-`) or makes a new one, puts it on every log line and error body, and returns it as a response header. The agents service forwards it to the gateway, so one turn can be traced across both. | Other option: add it later with the Phase 8 observability work. An unchecked incoming id could forge log lines, hence the check. | Akshat (Claude suggested) |
| D63 | 2026-12-08 | Shared Python code lives in a new uv workspace member, **`ai/common`** (package `common`, no dependencies): `common.logs` (setup, formatters, request id, error shape) and `common.asgi` (request middleware). gateway and agents both depend on it. | Other options: copy the code into each service (duplicated, kept in sync by hand) or put it in gateway and import it from agents (ties agents to the gateway package, against D49). | Akshat (Claude suggested) |

## RAG

| ID | Date | Decision | Options / reason | By |
|----|------|----------|------------------|----|
| D42 | 2026-12-07 | A file is binary, and skipped, if its first 8 KB contain a zero byte. Symlinks, devices and pipes are skipped (`lstat` + `S_ISREG`), and every file must resolve inside the repo folder. | Other option: a list of binary extensions (incomplete, needs upkeep). The zero-byte check is git's own. The symlink rules stop an untrusted repo from pointing at files outside it (rules.md §3). | Akshat (Claude suggested) |
| D43 | 2026-12-07 | A repo with more indexable files than `max_files` (5000) fails the ingest with `RepoTooLargeError`. | Other option: index only the first `max_files` files. An interview based on an arbitrary part of the repo is worse than a clear error. | Akshat (Claude suggested) |
| D44 | 2026-12-07 | `max_file_bytes` is **1 MB**. Larger files are skipped. | Other option: 10 MB (first value in `rag.yaml`). Hand-written source files are rarely above 100 KB; bigger files are almost always minified or generated and would only add junk chunks. | Akshat (Claude suggested) |
| D45 | 2026-12-07 | The chunker parses **Python, JavaScript, TypeScript, Go and Java** first, into symbol-level chunks (functions, classes, methods). | Other options: Python, JS and TS only (smaller start), or also C, C++ and Rust (more grammars to map and test now). Covers most student and portfolio repos. | Akshat (Claude suggested) |
| D46 | 2026-12-07 | Grammars come from **one package per language** (`tree-sitter` plus `tree-sitter-python`, `-javascript`, `-typescript`, `-go`, `-java`). | Other option: `tree-sitter-language-pack` (~160 grammars in one much bigger package, mostly unused). Installs only what is supported (rules.md: minimal dependencies). | Akshat (Claude suggested) |
| D47 | 2026-12-07 | Files the chunker doesn't parse (docs, config, other languages) are cut into **fixed line windows with a small overlap**, sizes set in `rag.yaml`. | Other option: skip them (docs and configs become invisible to the interview). | Akshat (Claude suggested) |
| D48 | 2026-12-07 | Chunks are at most **50 lines**, with **5 lines of overlap** between windows (`rag.yaml`, `chunker:`). | Other options: 40/5 (safer for long lines, more chunks) or 60/10 (the end of dense chunks gets cut off). bge-small reads about 512 tokens, roughly 50 lines of code. | Akshat (Claude suggested) |
| D49 | 2026-12-07 | The agents service calls the embedder over **HTTP**: the gateway gets `POST /embed`, and agents calls it with httpx. | Other option: import the gateway package in-process (every agents process would load its own model and PyTorch). Keeps the gateway a separate service, with the model loaded once. | Akshat (Claude suggested) |
| D50 | 2026-12-07 | Vector store: **SQLite + sqlite-vec**, one local `.db` file per ingested repo commit, written by the agents service. | Other options: pgvector (Python would write to Postgres, against D6), LanceDB (pyarrow, ~100 MB) or Qdrant (another server). One small dependency; SQLite's built-in FTS5 gives keyword search too. Brute-force search is fast enough at our size (≤5000 files). **Superseded by D58.** | Akshat (Claude suggested) |
| D51 | 2026-12-07 | The retriever uses **hybrid search**: vector (sqlite-vec) plus keyword (FTS5 BM25), merged with reciprocal rank fusion. | Other option: vector only (exact names like `UserService` are often missed). **Amended by D58, D59:** vector search moves to pgvector and keyword search to Postgres full-text; RRF stays. | Akshat (Claude suggested) |
| D58 | 2026-12-08 | Vector store: **Postgres + pgvector**, replacing SQLite + sqlite-vec (D50). Vectors live in a **separate Postgres database** (same server) owned and written only by the agents service. The app database stays Go-only (D6). | Other options: write chunk tables inside the app database as an exception to D6 (one DB, but two writers), or have Go write the vectors and expose search (D6 stays strict, but ~45 MB of vectors per repo crosses the API and Go owns retrieval SQL). The `VectorStore` interface stays, so only the store class changes. | Akshat |
| D59 | 2026-12-08 | The keyword half of hybrid search (D51) uses **Postgres full-text search** (`tsvector` + GIN index, ranked with `ts_rank`), replacing SQLite FTS5. | Other option: drop keyword search and go vector only (would undo D51). Built into Postgres, so both searches stay in one store and RRF is unchanged. | Akshat (Claude suggested) |
| D64 | 2026-12-08 | pgvector driver: **psycopg 3** (`psycopg[binary]`), async. The `VectorStore` methods become `async`, since every call now crosses the network. Vectors are sent in pgvector's text form (`'[0.1,…]'::vector`), so no pgvector Python package is needed. On Windows the event loop must be a `SelectorEventLoop` (psycopg can't use the default Proactor loop). | Other option: asyncpg (fastest, async only, its own API, needs a custom codec for `vector`). | Akshat (Claude suggested) |
| D65 | 2026-12-08 | Layout: **one `chunks` table** with `repo_id` + `commit_sha` columns (indexed). A store is scoped to one commit, and vector search is **exact** cosine distance over that commit's rows (≤ ~40k). The `embedding` column has no fixed size, because the dimension belongs to the model in `models.yaml`. Keyword search uses a generated `tsvector` (`simple` config, path separators turned into spaces) with a GIN index. | Other options: one table plus an HNSW index (approximate; filtering by commit lowers recall) or a table per commit (table names built from data, thousands of tables). | Akshat (Claude suggested) |
| D66 | 2026-12-08 | Vector database migrations: numbered **`.sql` files in `ai/agents/migrations/`**, applied in order by a small runner (`agents/rag/db.py`) that records versions in `schema_migrations`, runs each file in its own transaction and holds a Postgres advisory lock so two processes never migrate at once. The `vector` extension is created by `infra/postgres/init` (needs a superuser). | Other options: `CREATE ... IF NOT EXISTS` when the store opens (no way to change the schema later) or a tool such as Alembic or yoyo (new dependency; Alembic also pulls in SQLAlchemy). Mirrors `backend/migrations/` with no new dependency. | Akshat (Claude suggested) |
| D67 | 2026-12-10 | The RAG module is split into **one subpackage per pipeline stage**: `rag/loading/files.py`, `rag/chunking/chunker.py`, `rag/embedding/client.py` (was `embed.py`), `rag/storage/{db,store}.py`, `rag/retrieval/retriever.py` and `rag/ingestion/pipeline.py` (was `ingest.py`). `config.py` and `errors.py` stay at the top, shared. `agents/tests/rag/` mirrors the same folders. D66's `agents/rag/db.py` is now `agents/rag/storage/db.py`. | Other option: two halves, `ingest/` (files, chunker, pipeline) and `search/` (retriever), with store and embed at the top. Akshat chose one folder per stage, so each stage can grow (more chunkers, another store) without crowding the others. | Akshat |
| D68 | 2026-12-10 | Bringing the pgvector work together with `upstream/main` (PR #2, Phase 3 on SQLite): upstream's **D52–D57 keep their numbers**, and the local decisions made in parallel were renumbered from D53–D62 to **D58–D67**. The work goes on a new branch, `feat/pgvector-store`, as 4 commits, then **one `git merge upstream/main`**. | Other options: renumber upstream's (rewrites what is already merged) or rebase (conflicts once per commit, up to 4 rounds, since the same files are in several commits). The repo already merges PRs with merge commits. | Akshat (Claude suggested) |
| D69 | 2026-12-10 | Upstream's profile cache (D56, stored in the per-commit SQLite file) moves to the vector database: a **`cache` table keyed by (repo_id, commit_sha, key)**, plus an **ingest-complete marker** written last, so a half-finished ingest is never treated as done. | Other options: JSON files next to the index, or Redis (Phase 6). D56's idea is unchanged; only where it lives changes, since SQLite is gone (D58). | Akshat (Claude suggested) |
| D70 | 2026-12-10 | Upstream's stemming (D57, FTS5 porter) becomes the **`english` text search config** for the `search` tsvector instead of `simple` (Postgres's built-in Snowball stemmer, porter's successor); D57's path weights stay in the retriever. Re-run `agents/evals/retrieval.yaml` after the port, and keep it only if MRR does not drop below D57's 0.80. | Other option: keep `simple` (no stemming; "rejected" would not match "rejects", undoing D57's main gain). `english` also drops stop words, which is fine for questions. | Akshat (Claude suggested) |

## Data

| ID | Date | Decision | Options / reason | By |
|----|------|----------|------------------|----|
| D12 | 2026-12-01 | 10 tables, including `users` (a single local user in v1). | Grew from the 9 proposed tables. | Akshat |
| D13 | 2026-12-01 | A repo with interviews can't be deleted. A separate "delete with history" action removes everything in one transaction. | Protects history by default. This default can still be changed. | Akshat |

## Models and providers

| ID | Date | Decision | Options / reason | By |
|----|------|----------|------------------|----|
| D14 | 2026-12-01 | Groq is a provider option. It sits behind the Model Gateway, and its keys go in `.env`. | Free tier, fast. Groq serves chat, STT and TTS, but has no embeddings endpoint. | Akshat |
| D15 | 2026-12-01 | Embedder: local sentence-transformers, in-process in `ai/gateway`. CPU-only PyTorch, load the model once, encode in batches, never `trust_remote_code`. | Also considered: Ollama `nomic-embed-text` and fastembed (ONNX). | Akshat |
| D16 | 2026-12-01 | Local models run on `ANSHIKA`. Since D17, that is only the embedder. | Neither machine has a usable GPU, and `ANSHIKA` already has the toolchain. | Akshat |
| D17 | 2026-12-04 | **No local LLM.** No Ollama, llama.cpp or vLLM. Every LLM role uses Groq. Embeddings stay local (D15). | CPU-only machines are too slow for live turns (~4–8 tokens/s). This removes the local LLM runtime and the local fallback model from the plan. | Akshat |
| D18 | 2026-12-04 | Groq LLM: `openai/gpt-oss-120b`. | Other option: `llama-3.3-70b-versatile`. gpt-oss-120b is stronger at code and has 200k tokens/day, but only 8k tokens/min. | Akshat |
| D19 | 2026-12-04 | Two Groq API keys. Key A: Interviewer. Key B: Planner, Evaluator and Report. | Other option: one key. Two keys double the limits. **Risk accepted:** two accounts may break Groq's terms. **Superseded by D38.** | Akshat |
| D38 | 2026-12-06 | **One Groq API key** (`GROQ_API_KEY`), from Akshat's own account, for every role. | Replaces D19. Groq's AI policy bars exceeding rate limits "by registering multiple accounts or orchestrating usage between multiple organizations", which covers using a friend's key too. All roles now share one account's limits (8k tokens/min, 200k tokens/day on gpt-oss-120b). Each role still names its key env var in `models.yaml` (D23), so a paid key can be swapped in later by config. | Akshat |
| D20 | 2026-12-04 | When a key hits its daily limit, the role falls back to a smaller Groq model that has its own daily limit. Which model is still open. | Other options: pause and resume after the reset, or switch to the other key. Quality is lower while the fallback is active. | Akshat |
| D21 | 2026-12-04 | Score answers once, at the end of the interview. | Other option: after each turn (live feedback, ~2x tokens per turn). Scoring at the end stays under 8k tokens/min. Who decides follow-ups during the interview is now open. | Akshat |
| D22 | 2026-12-04 | Embedding model: `bge-small-en-v1.5`. | Other options: `all-MiniLM-L6-v2` (only 256 tokens, cuts chunks) and `bge-base-en-v1.5` (~3x slower). It is small and fast, with 512 tokens of input. | Akshat |
| D23 | 2026-12-04 | Provider, model, params and key are chosen **per role** in `models.yaml`. | Other option: one global switch. Per role is needed for the two-key split (D19, since replaced by one key in D38) and the per-role fallback (D20). | Akshat |
| D32 | 2026-12-05 | Groq gets **its own adapter** in `ai/gateway`, built on the official `groq` SDK. | Other option: one OpenAI-compatible remote adapter configured for Groq (any compatible provider by config, but more general than needed, and Groq-specific parts still need custom code). Groq is the only LLM provider (D17), and its own adapter reads Groq's rate-limit headers directly for the token budget, 429 retries and daily-limit fallback. | Akshat (Claude suggested) |
| D39 | 2026-12-06 | Models per role (from the Phase 1 benchmark): **`openai/gpt-oss-120b` for every role**, fallback `gpt-oss-20b`. Interviewer: `max_completion_tokens` 512 (was 1024), reasoning low. Report: reasoning **low** (was medium). Planner and Evaluator unchanged (2048, medium). | Other options: 20b for the planner (3x faster, weaker questions) or 20b for every role (got a fact backwards when grading, and used *more* completion tokens). Akshat asked for the choice that saves tokens without losing quality. 120b was as cheap or cheaper in tokens and more accurate. Low reasoning cut the report's tokens by ~21% with the same quality. The interviewer's replies used ~40 tokens, so the lower cap lets more live turns fit in the per-minute budget. | Akshat (Claude chose, on request) |
| D36 | 2026-12-06 | Daily-limit fallback model (D20): `openai/gpt-oss-20b`. | Other options: `llama-3.1-8b-instant` (fast, but weaker and no `reasoning_effort`) and `qwen/qwen3-32b` (different output format). Same family as gpt-oss-120b, so prompts, JSON output and `reasoning_effort` work unchanged. | Akshat (Claude suggested) |

## Privacy and UX

| ID | Date | Decision | Options / reason | By |
|----|------|----------|------------------|----|
| D24 | 2026-12-04 | Show a visible note that repo code is sent to Groq. There is no accept step. | Other options: a notice the user must accept, or no warning. | Akshat |

## Docs and diagrams

| ID | Date | Decision | Options / reason | By |
|----|------|----------|------------------|----|
| D25 | 2026-12-01 | Diagram style: dark fills with white text. Components dark blue, gateway dark purple, Redis dark red, storage dark green, open decisions dark amber with dashed borders. Direct arrows, layers as bands with numbered steps read top to bottom. | Akshat's preferred style. | Akshat |
