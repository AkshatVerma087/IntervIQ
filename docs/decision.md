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
| D53 | 2026-12-08 | Commits and PRs never carry an AI `Co-Authored-By` line (rule in [git-workflow.md](git-workflow.md)). | Restores the rule first made on 2026-12-06 (logged then as a D40 that never reached the new `main`; D40 is now the pathspec decision). Other option: keep it only in Claude's memory (other agents and teammates wouldn't see it). The line made GitHub list `claude` as a contributor; the old commits were rewritten and `main` force-pushed to remove it. | Akshat (Claude suggested) |

## Structure and architecture

| ID | Date | Decision | Options / reason | By |
|----|------|----------|------------------|----|
| D4 | 2026-12-01 | Top-level folders are `frontend/`, `backend/` and `ai/`. They replace `apps/`. | Clearer split by area. Contents unchanged. | Akshat |
| D5 | 2026-12-01 | Browser app: Next.js (App Router, TypeScript). | v1 had "Next.js or React". | Akshat |
| D6 | 2026-12-01 | Relational DB: Postgres. Only the Go backend writes to it. | v1 had "SQLite or Postgres". | Akshat |
| D7 | 2026-12-01 | Job queue: Redis Streams. Live events: Redis pub/sub. Job status lives in Postgres. Turn on AOF persistence. | Redis was already kept for pub/sub, so all messaging stays in one place with lower latency, for about 30 lines of retry code. Postgres as the queue would only win if Redis were dropped. | Akshat |
| D8 | 2026-12-01 | Go clones repos into `data/workspace`. Python only reads them. | v1 had the ingest worker cloning. | Akshat |
| D9 | 2026-12-01 | Go ↔ Python talk over HTTP (SSE for streaming), specified in `contracts/openapi`. | Replaced `.proto` / gRPC (v1 had "HTTP or gRPC"). | Akshat |
| D10 | 2026-12-01 | The voice relay lives in Go. | Go already owns the session and the socket. | Akshat |
| D11 | 2026-12-01 | The hardware profile lives in the Model Gateway, not Go. | It belongs next to the model code. | Akshat |
| D54 | 2026-12-08 | The agents service reaches the LLM through the gateway's **`POST /chat`** (role, messages, optional JSON schema), called with httpx like `/embed` (D49). The agents side checks JSON replies with pydantic and asks once more on a mismatch. | Other option: import the gateway package in-process (each agents process would get its own token budget, overrunning the shared 8k/min limit, and load its own embedder). One gateway process owns the key, the budget and the fallback. A daily limit comes back as 429 with `Retry-After`. | Akshat (Claude suggested) |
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
| D50 | 2026-12-07 | Vector store: **SQLite + sqlite-vec**, one local `.db` file per ingested repo commit, written by the agents service. | Other options: pgvector (Python would write to Postgres, against D6), LanceDB (pyarrow, ~100 MB) or Qdrant (another server). One small dependency; SQLite's built-in FTS5 gives keyword search too. Brute-force search is fast enough at our size (≤5000 files). | Akshat (Claude suggested) |
| D51 | 2026-12-07 | The retriever uses **hybrid search**: vector (sqlite-vec) plus keyword (FTS5 BM25), merged with reciprocal rank fusion. | Other option: vector only (exact names like `UserService` are often missed). | Akshat (Claude suggested) |
| D52 | 2026-12-08 | RAG limits kept as set in Phase 2: `/embed` max 256 texts and 20,000 chars per text; embed batch 64, timeout 120 s; retriever top_k 8, candidates 30, rrf_k 60. | Other option: top_k 5 (fewer tokens in Phase 4 prompts, more risk of missing the right code). They worked in the Phase 2 check; rrf_k 60 is the standard RRF value. | Akshat (Claude suggested) |
| D57 | 2026-12-08 | Ranking fix: **path weights** in `rag.yaml` multiply the fused score (tests, evals 0.6; docs 0.5; first matching gitignore pattern wins), and the FTS5 index uses the **porter** stemmer. Measured with `agents/evals/retrieval.yaml` (10 cases on this repo). | Other options: a cross-encoder reranker (second model, slower) or separate code and docs searches (doesn't fix tests). Result: MRR 0.66 → 0.80, hit@1 6/10 → 8/10; "how are symlinks rejected" went from #7 to #1. Stemming was the bigger win ("rejected" now finds "rejects"). Index files made before this need a re-ingest. | Akshat (Claude suggested) |

## Agents

| ID | Date | Decision | Options / reason | By |
|----|------|----------|------------------|----|
| D55 | 2026-12-08 | Analyzer: map-reduce over **folders**, sending each a **digest** (file paths and each symbol's first line, never whole files), then one reduce call. A folder holding over half the files is opened into its subfolders; at most 8 modules, the smallest merged. New `analyzer` role in `models.yaml` (gpt-oss-120b, 2048 tokens, medium). Paths in its output are kept only if they exist in the repo. | Other options: folders with full code (~40-80k tokens per repo) or one call with no map-reduce (shallow on big repos). Measured on this repo: 6 modules, 11.8k-15.8k tokens. | Akshat (Claude suggested) |
| D56 | 2026-12-08 | The repo profile (and, from Phase 4, the interview plan) is cached in a `cache` table **inside the per-commit SQLite index** (D50), at `<AGENTS_INDEX_DIR>/<sha256(url)[:16]>/<sha>.db`. An `ingested` marker is written last, so a file left by a failed ingest is rebuilt. | Other options: JSON files next to the index, or Redis (Phase 6, no caching until then). No new storage; the file is already one per repo commit. Re-running a commit makes no embed or Groq calls. | Akshat (Claude suggested) |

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
