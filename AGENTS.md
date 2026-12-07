# AGENTS.md

The interview engine is `backend/src/designdojo/`; the UI is `frontend/`, built into it for serving.

## Verify before you commit

Run these from the repo root. They are the gates CI runs, and all pass offline.

```
$env:LLM_PROVIDER = "mock"
.venv\Scripts\python.exe -m pytest backend/tests -q            # 420 tests, ~12s
.venv\Scripts\python.exe -m ruff check --config backend/pyproject.toml backend scripts
.venv\Scripts\python.exe scripts\validate_data.py
.venv\Scripts\python.exe scripts\check_docs_claims.py
cd frontend; npm test
cd frontend; npm run build
```

Behaviour changes to the panel also need the eval suites:

```
$env:LLM_PROVIDER = "mock"
.venv\Scripts\python.exe scripts\run_evals.py --suite frozen   # 17 cases
.venv\Scripts\python.exe scripts\run_evals.py --suite dev      # 22 cases
.venv\Scripts\python.exe scripts\run_evals.py --suite held_out # 10 cases
```

The eval runner configures its own console encoding at startup, so `PYTHONIOENCODING` is not
needed on a stock Windows console.

`--suite mq` makes live LLM calls and needs real credentials; the others run on the deterministic
mock provider.

The behavioural contracts the code, `OutputGuard`, and the supervisor enforce are in
`docs/architecture/AGENT_CONTRACTS.md` — read it before changing moderator routing, stage gates,
or evidence scoring.

## Environment notes

- **Who supplies models depends on the deployment mode.** Remote (hosted) supplies and meters the
  models behind free tier and paid plans; local (self-hosted) supplies **none** and expects the
  user to attach their own per aspect (`analyze`, `render`, `vision`, `translate`,
  `speech to text`). Read "Model Supply & Per-Aspect Routing" in
  `docs/guides/CONFIGURATION.md` before
  touching `get_llm_client`, `resolve_task_target`, any `ANALYZER_`/`VISION_`/`TRANSLATE_`/
  `SPEECH_TO_TEXT_` env prefix, or a new plugin aspect.
- **The `Makefile` targets are Podman-backed** and assume a Linux shell (`:Z` volume flags,
  `find`-based `clean`). Run the `pytest`/`ruff` commands above directly instead.
- **`backend/src/designdojo/static/` is build output** — produced from `frontend/out` by
  `infrastructure/deploy/Dockerfile`, gitignored and untracked. Edit `frontend/src`.
- **Frontend tests run under Vitest + Testing Library.** `cd frontend; npm test` runs
  `src/**/*.test.tsx`; `npm run build` remains the type/build gate. Add tests next to the
  component they cover.

`docs/README.md` is the index for everything under `docs/`; check it before adding a new doc.

## Agent skills

### Issue tracker

Issues and specs live as GitHub issues on `Andexenn/DesignDojo`.

### Triage labels

Five canonical roles, each label string equal to its name: `needs-triage`, `needs-info`,
`ready-for-agent`, `ready-for-human`, `wontfix`.

### Domain docs

Single-context: the glossary at `GLOSSARY.md` and architecture decisions under `docs/adr/`, if
present at the repo root.