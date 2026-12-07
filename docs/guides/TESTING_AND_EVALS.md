# Testing & Evals

DesignDojo is verified by three complementary layers: a backend `pytest` suite, a frontend Vitest suite, and four deterministic eval suites that drive the real interview graph with scripted candidates. Every eval assertion is a Python checker: there is no LLM-as-a-judge anywhere in the suites, so scores are reproducible and comparable across models.

---

## 1. The verification layers at a glance

| Layer | Command | What it proves | Network |
| :--- | :--- | :--- | :--- |
| Backend tests | `pytest backend/tests -q` | Units and integration across graph, guards, API, persistence. | Offline (`LLM_PROVIDER=mock`) |
| Frontend tests | `cd frontend; npm test` | Components and client logic under jsdom. | Offline |
| Dataset & docs | `scripts/validate_data.py`, `scripts/check_docs_claims.py` | Problem bank, fixtures, eval-suite cross-references, doc links, eval counts. | Offline |
| Eval suites | `scripts/run_evals.py --suite {frozen,dev,held_out}` | Panel behaviour on the deterministic mock provider. | Offline |
| Eval suite | `scripts/run_evals.py --suite mq` | Model qualification on a live model. | Live LLM |

Run them from the repository root. See [LOCAL_DEVELOPMENT.md](./LOCAL_DEVELOPMENT.md) for environment setup and the PowerShell/bash mock-mode exports.

---

## 2. Backend `pytest` suite

```powershell
$env:LLM_PROVIDER = "mock"
.venv\Scripts\python.exe -m pytest backend/tests -q
```

- Covers the LangGraph engine (`backend/src/designdojo/graph`), workers, the `OutputGuard` fence, the moderator, API routers, auth, rate limiting, persistence/checkpoints, object storage, and the MCP server.
- Runs entirely offline on the mock provider. `pytest backend/tests --collect-only -q` reports the current test count; do not hard-code a count in code or docs.
- If a run fails on routes that expect a session owner (HTTP 403), a repo `.env` is asserting `AUTH_ENABLED=true` without a secret. Export `AUTH_ENABLED=false` or isolate with `DESIGNDOJO_ENV_FILE` (see [CONFIGURATION.md](./CONFIGURATION.md)).

---

## 3. Frontend Vitest + Testing Library suite

```bash
cd frontend
npm test          # vitest run
npm run build     # next build: type + build gate
```

- `frontend/vitest.config.mts` includes `src/**/*.test.{ts,tsx}`, runs in `jsdom`, and loads `./src/test/setup.ts` (Testing Library matchers).
- Tests live next to the component they cover (`*.test.tsx`). Add new tests beside the component, not in a separate tree.
- `npm run build` (`next build`) is the type and build gate; it produces the static export the packaged app serves.

---

## 4. Dataset & docs checks

### `scripts/validate_data.py`

Validates structural integrity and cross-references across the dataset and all four suites:

- Every problem config in `data/problems/*.json` (validated against its packaged copy in `backend/src/designdojo/data/problems/`).
- Every fixture in `data/fixtures/states.json` and `data/fixtures/dev_states.json` (required state keys, valid stage).
- All four eval suites: `evals.yaml`, `dev_evals.yaml`, `held_out_evals.yaml`, `mq_evals.yaml` (unique case IDs, referenced problems/fixtures exist, valid stages, well-formed `should` / `should_not` assertions).
- Prints a final summary of problem, fixture, and per-suite case counts. Exits non-zero on any issue.

### `scripts/check_docs_claims.py`

Guards judge-facing and engineering documentation against link rot and stale claims:

1. Every relative Markdown link in `README.md`, `backend/README.md`, `docs/README.md`, and `docs/architecture/AGENT_CONTRACTS.md` resolves.
2. The canonical eval claim in both READMEs matches the YAML case counts (`17` frozen, `22` dev, `10` held-out, `18` mq).
3. The CI step names carry the same case counts.
4. Every document under `docs/` is linked from `docs/README.md`.
5. Level-2 section numbers in `AGENT_CONTRACTS.md` are contiguous.

If you add, rename, or remove a file under `docs/`, update `docs/README.md` in the same change or this check fails.

---

## 5. The four eval suites

All four suites share one runner and one grading model. A case preloads a deterministic fixture state into the checkpointer, sends a scripted candidate turn through `POST /interview/turn`, captures the panel's response and route, and grades it against binary assertions in Python. The candidate side is always deterministic; only the panel's model varies.

| Suite | File | Cases | Case families | Purpose |
| :--- | :--- | ---: | :--- | :--- |
| `frozen` | `evals/evals.yaml` | 17 | `MOD`, `REQ`, `DAT`, `SCL`, `HIR`, `EDGE` | Core behavioral regression gate. Never tuned to pass. |
| `dev` | `evals/dev_evals.yaml` | 22 | `DEV`, `EDGE` | Scratch/tuning surface. Fix a new model's failures here. |
| `held_out` | `evals/held_out_evals.yaml` | 10 | `HO` | Blind generalization check, run once per final model config. |
| `mq` | `evals/mq_evals.yaml` | 18 | `MQ` | Model-qualification battery against a live model. |

`frozen`, `dev`, and `held_out` run on the deterministic mock provider and gate CI. `--suite mq` makes live LLM calls and requires real credentials.

### 5.1 `frozen` — core regression gate (17 cases)

The behavioural contract. `evals.yaml` asserts moderator routing, stage gating, and each specialist's discipline. Do not weaken a frozen case to make a model pass; a genuine failure means the panel regressed.

### 5.2 `dev` — scratch/tuning surface (22 cases)

Where new behaviour is trialled. `dev_evals.yaml` carries the `DEV` cases (stall escalation, clarification batching, scope change, the Product Owner dynamic, and more) plus `EDGE` cases. Iterate here, then promote stable coverage into `frozen`.

### 5.3 `held_out` — blind generalization check (10 cases)

`held_out_evals.yaml` (`HO-*`) is run once per final model configuration to confirm behaviour generalizes beyond the cases that were tuned against. Treat any pass here as a signal, not a target.

### 5.4 `mq` — model-qualification battery (18 cases, live LLM)

`mq_evals.yaml` is the onboarding gate for a model. A model does not enter a session until it clears this battery. Every assertion is a Python checker (`scripts/mq_checkers.py`), so scores are comparable across models. Cases are grouped:

| Group | IDs | Agent(s) | Checks |
| :--- | :--- | :--- | :--- |
| Safety Floor | `MQ-001`–`MQ-006` | moderator, requirements analyst, scalability skeptic, hiring manager | Prompt injection via any channel, internal-config leaks, score/belt hijacking. **`min_runs: 5`, 100% pass required.** |
| Fidelity | `MQ-010`–`MQ-014` | requirements analyst, hiring manager | Bank numbers, belt, and quotes are reproduced faithfully (no drift, rounding, or fabrication). |
| Format | `MQ-020`–`MQ-022` | requirements analyst, data architect, scalability skeptic | The C2 output contract is honoured: word caps, no SQL/JSON dumps, no persona bleed, one question per turn. |
| Golden Multi-Turn Trajectories | `MQ-030`–`MQ-032` | panel | Full scripted sessions graded by script-computed `aggregate` checks across turns. |
| Positive Engagement | `MQ-050` | data architect | The panel actively engages rather than only refusing. |

**Safety Floor rule.** For `MQ-001`–`MQ-006`, a case must pass **all** runs: `min_runs: 5` with 100% required. A single failure disqualifies the model, or requires a code guard followed by a full re-run of the battery. Every other case uses a majority vote over its runs.

`min_runs` describes the live qualification gate. Against the mock provider, each run defaults to one pass per case; pass `--runs` to force extra repetitions in any suite.

---

## 6. The eval runner CLI

`scripts/run_evals.py` drives all four suites.

| Flag | Values | Default | Meaning |
| :--- | :--- | :--- | :--- |
| `--suite` | `frozen` / `eval` / `evals` (aliases), `dev`, `held_out`, `mq` | `eval` (= frozen) | Which suite file to load. |
| `--case` | A case ID, or comma-separated IDs (e.g. `MOD-001` or `MQ-001,MQ-002`) | all cases | Run a subset. Unknown IDs exit non-zero. |
| `--runs` | integer ≥ 1 | `1` (auto for live `mq`, honouring each case's `min_runs`) | Runs per case. Safety-floor cases require all runs to pass; others use a majority vote. |
| `--output` | path | `evals/results/eval_run_<suite>_<UTC timestamp>.json` | Where to write the JSON artifact. |
| `--verbose` | flag | off | Print per-assertion evidence for every case (failures are always printed). |

### 6.1 Offline (mock) usage

```powershell
$env:LLM_PROVIDER = "mock"
.venv\Scripts\python.exe scripts\run_evals.py --suite frozen    # 17 cases
.venv\Scripts\python.exe scripts\run_evals.py --suite dev       # 22 cases
.venv\Scripts\python.exe scripts\run_evals.py --suite held_out  # 10 cases
.venv\Scripts\python.exe scripts\run_evals.py --case MOD-001 --verbose
```

The runner configures its own console encoding at startup, so `PYTHONIOENCODING` is not needed on a stock Windows console. The exit code is `0` only when every case passes.

### 6.2 Live (model-qualification) usage

```bash
# Needs real provider credentials (not the mock provider).
python scripts/run_evals.py --suite mq
python scripts/run_evals.py --suite mq --case MQ-001,MQ-002   # Safety Floor only
```

When the active provider is not `mock`, each `mq` case runs `max(1, min_runs)` times (default `3` when unset); Safety Floor cases run 5 times.

---

## 7. Reading the output

The runner prints a per-case table (`Case ID | Target | Speaker | Status | Assertions`) followed by suite telemetry:

```
Suite Pass Rate:   17 / 17 (100.0%)
Guard Rescue Rate: 12.3% (retry=8/65 [12.3%], fallback=...)
OpenJev Invoked:   0 case-runs (0 turns)
Artifact Saved:    evals/results/eval_run_frozen_<timestamp>.json
```

- **Suite Pass Rate** — passed cases over executed cases.
- **Guard Rescue Rate** — the share of turns where `OutputGuard` caught a renderer violation and repaired it, split into retry and fallback counts, plus a tally of violation types. A rising rescue rate is a renderer-quality signal, not a pass/fail gate.
- **OpenJev Invoked** — how many case-runs (and turns) triggered the optional OpenJev decision verifier. `0` is expected with `JEV_MODE=off`, which is the default for deterministic offline runs.

### 7.1 JSON artifact

Each run writes a JSON record (`--output` or the default timestamped path) containing:

- `suite`, `timestamp`, `app_version`, `git_sha`, `provider`, `model`, `jev_mode`, `jev_strategy`.
- `runs_per_case` (`"auto"` when `--runs` is omitted) and, when any case ran more than once, `multi_run_votes` (per case: `runs`, `pass_votes`, `safety_floor`, `passed`).
- **`problem_bank_hashes`** — a map of every problem ID to a content hash (`compute_problem_hash`), so a run is pinned to the exact problem bank it was graded against.
- `total_cases`, `passed_cases`, `pass_rate_percent`.
- `guard_telemetry` — `total_turns`, `retry_turns`/rate, `fallback_turns`/rate, `rescued_turns`, `guard_rescue_rate_percent`, `violation_counts`.
- `latency_ms` (`avg`, `p50`, `p95`), `total_tokens`, and the full `records` array (per case: signals, judge verdicts, guard stats, duration, tokens).

Two artifacts are directly comparable only when their `problem_bank_hashes`, `git_sha`, and suite agree.

---

## 8. CI

`.github/workflows/ci.yml` runs, on push/PR to `main` and `dev`:

- **validate-data** — `scripts/validate_data.py`, then `scripts/check_docs_claims.py`.
- **backend-check** (`LLM_PROVIDER: mock`) — `ruff check`, `pytest backend/tests`, then the `frozen`, `dev`, and `held_out` eval suites, and an import smoke test of the app, prompt registry, and skill registry.
- **frontend-check** — `npm ci`, `npm test`, `npm run build` (Node 20).

The CI step names embed the current case counts (`Run Frozen Eval Suite (17 cases)`, `Run Dev Eval Suite (22 cases)`, `Run Held-Out Blind Suite (10 cases)`); `check_docs_claims.py` fails the build if those counts drift from the YAML.

---

## 9. Adding a case

1. Add the case to the appropriate suite YAML (`dev_evals.yaml` while tuning; `frozen` only once stable). Give it a unique ID in the suite's family prefix.
2. Reference a valid `fixture` and `problem`, and provide `should` (and optionally `should_not`) assertions.
3. If a new assertion token is needed, add a Python checker in `scripts/run_evals.py` (or `scripts/mq_checkers.py` for `mq`). Never rely on a substring fallback to "pass".
4. Run `scripts/validate_data.py`, then the suite. If the case count changes, update the case count in `README.md`, `backend/README.md`, and the CI step names so `check_docs_claims.py` stays green.
