# CLAUDE.md

IntervIQ is an AI interview app. The user submits a GitHub repo, the app runs a mock technical interview about that code (text or voice), and it produces a report.

## Read before starting any work
1. [docs/rules.md](docs/rules.md): **the rules you must follow, always.** They cover security, secrets, no hardcoding, minimal dependencies, minimal and optimized code, and more. If a task conflicts with a rule, stop and ask.
2. [docs/project.md](docs/project.md): architecture, data model, folder structure, decisions and open questions.
3. [docs/task.md](docs/task.md): the phased task list. Work in order, starting with AI.
4. [docs/decision.md](docs/decision.md): the log of every decision made (`D<n>`).

## Must-follow summary (the full rules are in docs/rules.md)
- Never hardcode or leak secrets. Read them from env or `.env`, and commit only `.env.example`.
- Never hardcode config. Model names belong only in `ai/gateway/models.yaml`.
- Never execute anything from a submitted repo. Treat repo content and LLM output as untrusted.
- Don't add libraries you don't need. Write the least code that does the job, and keep it efficient.
- Don't make design decisions alone. If something isn't settled in project.md, ask Akshat with the options.
- **Whenever Akshat makes a decision, of any type, log it in [docs/decision.md](docs/decision.md) right away** (next `D<n>`, date, options, reason). Then update project.md and task.md to match.
- **When you finish a task, mark it `[x]` in docs/task.md right away** (only once it works and its tests pass). When a phase's "Done when" check passes, mark the phase `✅ (date)`.

## Layout
- `ai/`: Python. `ai/gateway` is the Model Gateway (the only place model SDKs are imported) and `ai/agents` is the LangGraph service.
- `backend/`: Go API (the only service that writes to Postgres).
- `frontend/`: Next.js.
- `contracts/`: OpenAPI specs plus the job and event schemas, which are the source for generated code.
