# AgentForge AI

**A meta-agent platform that generates goal-specific teams of AI agents, constrained to an approved role and tool catalogue, with fully traceable reports.**

Case study: financial risk assessment (loan applications) · Next.js frontend · FastAPI backend · LangGraph

*Not affiliated with Salesforce Agentforce; the names are unrelated.*

> **Decision-support prototype.** It does not make real lending decisions and uses only public or synthetic data.

<!-- Add screenshots here once you have them (put the images in docs/screenshots/):
![Overview](docs/screenshots/overview.png)
![Live run graph](docs/screenshots/run-graph.png)
![Traceable report](docs/screenshots/report.png)
![Evaluation](docs/screenshots/evaluation.png)
-->

---

## What it does

1. You type a plain-language goal, for example *"Assess this loan application"*.
2. An **orchestrator LLM** designs a team of agents, choosing roles and tools **only** from a finance catalogue (7 roles, 7 tools).
3. A **schema validator** checks the team (3–7 agents, one agent per role, acyclic dependencies, exactly one report agent that depends on all others). If the check fails, the orchestrator revises it, up to 2 times.
4. An **agent factory** builds the agents and runs them as a **LangGraph** workflow, in dependency order.
5. The **report agent** writes a recommendation in which **every claim links to the agent and tool that produced it**, and an audit flags any number that is not backed by evidence.
6. The same application can be run through three other systems (a single LLM, a hand-built fixed team, and an unconstrained version) and compared fairly.

**Why the constraint matters:** the LLM chooses the team, but the catalogue and validator decide what is allowed. The LLM cannot invent a role or a tool.

### Features

- Goal-specific team generation (a KYC-only goal gives a small team, a full assessment gives a large one)
- Live agent graph while a run executes
- Claim-level traceability and unsupported-number audit
- Fair evaluation: accuracy with 95% confidence intervals, explainability, hallucinated numbers, time, tokens and cost
- Ablation (constrained vs unconstrained) and an orchestrator role-correctness test on 10 goals
- Free LLM providers (Groq, Google Gemini) through OpenAI-compatible endpoints
- Synthetic dataset generator and a Home Credit importer

---

## Quick start (Ubuntu)

Requirements: Python 3.10+, Node 20+ and npm.

```bash
sudo apt install python3-venv     # needed on a fresh Ubuntu
./setup.sh      # creates backend/.venv, installs backend + frontend deps, builds the synthetic dataset
./run.sh        # backend on :8000, frontend on :3000 (development mode)
./run.sh prod   # builds the frontend and runs it in production mode (more reliable)
```

Open <http://localhost:3000>. API documentation is at <http://localhost:8000/docs>.

### Add a free LLM key (needed for real results)

Copy the template and add your key, or paste it in the app under **Settings → Language model**:

```bash
cp backend/.env.example backend/.env
```

| Provider | Get a free key | Suggested model (change in Settings) |
|---|---|---|
| Groq | https://console.groq.com/keys | `openai/gpt-oss-120b` |
| Google Gemini | https://aistudio.google.com/apikey | `gemini-flash-latest` |

Free-tier model names change often. In Settings press **List my models** to see what your key can call, then **Test connection**. To make a model the default, set `GROQ_MODEL` or `GEMINI_MODEL` in `backend/.env`.

Without a key the app runs in **Offline simulation**: a deterministic stand-in that lets you click through the workflow. It is not a language model, every such run is labelled "offline simulation / not evidence", and its numbers must not be reported.

**Free-tier rate limits.** Each assessment makes about 8 LLM calls (1 for the single-LLM baseline). Set *Parallel LLM calls* to 1 (`LLM_CONCURRENCY=1` in `backend/.env`), start evaluations with 6 to 10 applications, and expect rate-limit waits (the client retries with back-off and honours `Retry-After`). Groq's free tier limits tokens per minute and is easily exceeded by multi-agent teams; Gemini's free tier is usually more generous per minute.

---

## Demo walkthrough

1. **Settings** – show the key is set and press *Test connection*.
2. **Catalogue** – the 7 finance roles, 7 tools and the validation rules (the constraint).
3. **New assessment** – select an application and press *Preview generated team*. Change the goal to *"Run KYC checks on a new customer onboarding application"* and preview again: a smaller team is generated.
4. **Run assessment** – the live graph lights up as LangGraph runs each agent. Open the report and expand a claim: it shows the agent, tool and exact evidence value.
5. **Evaluation** – compare AgentForge, the hand-built team and a single LLM (plus the ablation and the orchestrator test).
6. **Datasets** – import the real Home Credit file for the real-data benchmark.

---

## How it maps to the proposal

| Proposal objective | Where it lives |
|---|---|
| Finance role catalogue, tool registry, schema validation (3–7 agents, acyclic, mandatory report agent) | `backend/app/catalogue.py`, `tools.py`, `spec.py` |
| Constrained meta-orchestrator with up to 2 revisions | `backend/app/orchestrator.py` |
| Agent factory + automatic LangGraph workflow | `backend/app/factory.py`, `workflow.py` |
| Every claim linked to the producing agent and tool | `factory.py` (evidence ledger), `traceability.py` |
| FastAPI backend + dashboard to run and monitor agents | `backend/app/main.py`, `frontend/` (Next.js replaces the proposed Streamlit dashboard) |
| Single-LLM and hand-built baselines (same LLM, tools, policy) | `backend/app/baselines.py` |
| Real-data benchmark (Home Credit) + synthetic data | `backend/app/data.py` |
| Accuracy, cost, time, explainability, hallucinated numbers | `backend/app/evaluation.py`, `traceability.py` |
| Constrained vs unconstrained ablation | `orchestrator.py` (`constrained=False`), runner system `agentforge_unconstrained` |
| Orchestrator role correctness on 10 goals (≥ 80%) | `evaluation.py` (`REFERENCE_GOALS`, `evaluate_orchestrator`) |

### Pipeline

```
goal ─► orchestrator (LLM, catalogue-constrained) ─► validator ──fail (≤2 revisions)──┐
                         ▲                              │ pass                         │
                         └──────────────────────────────┴──────────────────────────────┘
                                                        ▼
        agent factory ─► LangGraph (one node per agent, edges = dependencies)
                                                        ▼
   each agent: run its tools (deterministic Python) ─► LLM interprets the facts and cites fact ids
                                                        ▼
      report agent ─► recommendation + claims[ {text, fact_ids} ] ─► audit (linked claims, unsupported numbers)
```

Tools are plain deterministic Python (document parser, KYC verifier, ratio calculator, logistic scorecard, fraud rules, compliance checker, report builder), so every number in a report can be reproduced.

---

## How the comparison stays fair

- **Same everything for every system:** model, temperature, tools, decision policy text and report schema (`catalogue.DECISION_POLICY`).
- **No silent fallback** between providers inside a run, so one evaluation uses one model. The provider and model are stored with each run.
- **Class-balanced dev/test splits.** The hand-built team is tuned on **dev** only; results are reported on **test**.
- **Seeded, shuffled task order** so no system always goes first.
- **Failures count as wrong,** so crashing cannot raise a score. Orchestration calls are included in AgentForge's time, tokens and cost.
- **Intervals, not just means:** Wilson 95% CIs, per-repeat mean ± SD, and a paired bootstrap for differences. The UI says "no clear difference" when the interval includes 0.
- **System-independent number audit:** numbers in every report are checked against a reference ledger produced by running all tools once on the same application.
- **Fair lending:** documents never contain gender, religion, caste, race or marital status, the Home Credit importer never reads `CODE_GENDER`, and the compliance tool fails any application whose documents contain a protected attribute.

### Limitations

- **Synthetic labels are partly circular.** They come from a hidden noisy risk process, and the scorecard is a plausible risk model, so tool-using systems have a built-in advantage. The scorecard intercept was calibrated on a separate synthetic pool (seed 99), not on dev/test. Use **Home Credit** for the non-circular benchmark.
- **Home Credit is partly proxied.** The file has no bureau delinquencies, existing debt, KYC or stated-vs-verified income; those fields are neutral and the credit score is `300 + 550 × mean(EXT_SOURCE_1..3)` (not a real bureau score such as CIBIL). KYC and fraud agents will rarely fire there.
- **Small test set** (default 24). Use `repeats` ≥ 3 to measure run-to-run variance.
- **Accuracy depends on the LLM;** free models differ and are rate limited.
- **Role correctness** counts a team as correct when it contains every required role and passes validation (extra roles lower precision, not correctness). Free-form role names in the unconstrained arm are mapped with a keyword table (`evaluation.canonical_role`).
- Single use case (credit risk); other domains would need their own catalogue.

---

## Using the real Home Credit data

The Kaggle data is large and not included in this repository.

1. Download `application_train.csv` from the Kaggle *Home Credit Default Risk* competition.
2. In the app: **Datasets → Import**, and enter the **full path to the file** (for example `/home/you/Datasets/application_train.csv`), or run:
   ```bash
   cd backend && . .venv/bin/activate && python -m app.cli import-homecredit /path/to/application_train.csv
   ```
3. Choose `home_credit` in **Evaluation**.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `ensurepip is not available` during setup | `sudo apt install python3-venv`, then re-run `./setup.sh` |
| Nothing on port 3000 | Use `./run.sh prod`. Stop stale servers first: `pkill -f next-server` |
| Page looks unstyled | A stale frontend process is running. Kill it and restart |
| `Model '...' not found` | Settings → **List my models**, pick one from the list, then **Test connection** |
| `429 Rate limit reached` | Set `LLM_CONCURRENCY=1`, wait a minute, use fewer applications, or switch to Gemini |
| *Run assessment* is disabled | Select an application in step 2 of the form |
| Import fails with `Is a directory` | Enter the full file path, ending in `application_train.csv` |

---

## Project layout

```
backend/app/
  main.py          FastAPI routes (REST + server-sent events)
  catalogue.py     role catalogue, constraints, shared decision policy
  tools.py         tool registry (deterministic tools)
  spec.py          team spec + validator (cycle check, role/tool rules, report-agent rule)
  orchestrator.py  constrained / unconstrained generation, revision loop
  factory.py       builds one agent (tools -> facts -> LLM -> cited findings)
  workflow.py      builds the LangGraph StateGraph from a spec
  runner.py        executes any of the 4 systems, assembles auditable result
  baselines.py     hand-built team + single-LLM prompt
  traceability.py  claim-to-evidence links, unsupported-number audit
  evaluation.py    repeated runs, metrics, bootstrap, orchestrator test, ablation
  data.py          synthetic generator + Home Credit importer, dev/test splits
  llm.py           Groq/Gemini via OpenAI-compatible API, retries, token metering
  mock_llm.py      offline stand-in (plumbing checks only)
backend/tests/     17 tests (validator, revision loop, workflows, audit, evaluation, provider retries)
frontend/          Next.js App Router, Tailwind (light-green theme, Inter light)
```

### API (see `http://localhost:8000/docs`)

`POST /api/runs` · `GET /api/runs/{id}` · `GET /api/runs/{id}/events` (SSE) · `POST /api/orchestrator/preview` · `POST /api/evaluations` · `GET /api/evaluations/{id}` · `GET /api/catalogue` · `GET /api/datasets` · `PUT /api/settings`

### Tests

```bash
cd backend && . .venv/bin/activate && pytest -q
```

The suite uses the offline stand-in and a local stub of the OpenAI-compatible endpoint, so it needs no key. It checks the plumbing, not LLM quality.

---

## Tech stack

Python · FastAPI · LangGraph · Groq / Google Gemini (OpenAI-compatible API) · SQLite · Next.js 16 · React 19 · Tailwind CSS 4
