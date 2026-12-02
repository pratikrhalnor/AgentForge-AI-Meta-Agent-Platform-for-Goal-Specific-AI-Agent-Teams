# AgentForge

**Constrained agent-team generation and evaluation for financial risk assessment**
Sanjivani University · AIML-P04 · Next.js frontend + FastAPI backend + LangGraph

AgentForge takes a financial goal ("assess this loan application"), asks an LLM to design a team of agents **from a finance role catalogue and tool registry**, validates the team with a schema validator (revising up to 2 times), builds the agents, runs them as a **LangGraph** workflow, and produces an **explainable report in which every claim links to the agent and tool that produced it**. It is evaluated against a single LLM and a hand-built team, with a constrained-vs-unconstrained ablation.

It is a decision-support prototype. It does not make real lending decisions and uses only public or synthetic data.

---

## Quick start (Ubuntu)

Requirements: Python 3.10+, Node 20+ and npm.

```bash
./setup.sh      # creates backend/.venv, installs backend + frontend deps, builds the synthetic dataset
./run.sh        # backend on :8000, frontend on :3000
```

Open <http://localhost:3000>.

### Add a free LLM key (needed for real results)

Either put a key in `backend/.env`, or paste it in the app under **Settings → Language model**.

| Provider | Get a free key | Default model (change in Settings) |
|---|---|---|
| Groq | https://console.groq.com/keys | `llama-3.3-70b-versatile` |
| Google Gemini | https://aistudio.google.com/apikey | `gemini-flash-latest` |

Free-tier model names change often. In Settings use **List my models** to see what your key can call, then **Test connection**.

Without a key the app runs in **Offline simulation**: a deterministic stand-in that lets you click through the whole workflow. It is not a language model. The UI labels every such run and evaluation "offline simulation / not evidence". Do not report its numbers.

**Free-tier rate limits.** Each assessment makes about 8 LLM calls (1 for the single-LLM baseline). Keep *Parallel LLM calls* at 1 to 2, start evaluations with 6 to 10 applications, and expect rate-limit waits (the client retries with back-off and honours `Retry-After`). Gemini's free tier is usually more generous per minute than Groq's for long evaluations.

---

## What to demo to the reviewer

1. **Settings** – show the key is set and press *Test connection*.
2. **Catalogue** – the 7 finance roles, 7 tools and the validation rules (the constraint).
3. **New assessment** – pick a test application, press *Preview generated team*. Change the goal to "Run KYC checks on a new customer onboarding application" and preview again: a smaller team is generated. This shows goal-specific generation and validation.
4. **Run assessment** – the live graph lights up as LangGraph runs each agent. Open the report, expand a claim: it shows the agent, tool and exact evidence value. The outcome check reveals the true label afterwards.
5. **Evaluation** – run AgentForge vs hand-built vs single LLM (+ ablation + orchestrator test). Show accuracy with confidence intervals, explainability, hallucinated-number rate, time and cost, and the orchestrator's role-correctness against the 80% target.
6. **Datasets** – import the real Home Credit file for the real-data benchmark.

---

## How it maps to the proposal

| Proposal objective | Where it lives |
|---|---|
| Finance role catalogue, tool registry, schema validation (3–7 agents, acyclic, mandatory report agent) | `backend/app/catalogue.py`, `tools.py`, `spec.py` |
| Constrained meta-orchestrator with up to 2 revisions | `backend/app/orchestrator.py` |
| Agent factory + automatic LangGraph workflow | `backend/app/factory.py`, `workflow.py` |
| Every claim linked to the producing agent and tool | `factory.py` (evidence ledger), `traceability.py` |
| FastAPI backend + dashboard to run and monitor agents | `backend/app/main.py`, `frontend/` (Next.js replaces Streamlit, as requested) |
| Single-LLM and hand-built baselines (same LLM, tools, policy) | `backend/app/baselines.py` |
| Real-data benchmark (Home Credit) + two other loan sources | `backend/app/data.py` (importer + seeded synthetic generator) |
| Accuracy, cost, time, explainability, hallucinated numbers | `backend/app/evaluation.py`, `traceability.py` |
| Constrained vs unconstrained ablation | `orchestrator.py` (`constrained=False`), runner system `agentforge_unconstrained` |
| Orchestrator role correctness on 10 goals vs reference sets (≥ 80%) | `evaluation.py` (`REFERENCE_GOALS`, `evaluate_orchestrator`) |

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

Tools are plain deterministic Python (document parser, KYC verifier, ratio calculator, logistic scorecard, fraud rules, compliance checker, report builder), so every number in a report can be reproduced. The LLM cannot invent a role or a tool: the validator rejects them.

---

## Avoiding biased comparisons (what is built in)

* **Same everything for every system**: model, temperature, tools, decision policy text, report schema (`catalogue.DECISION_POLICY`).
* **No silent fallback** between providers inside a run, so one evaluation = one model. The provider and model are stored with each run.
* **Class-balanced dev/test splits**; the hand-built team is meant to be tuned on **dev** only (`baselines.HAND_BUILT_SPEC` prompts), results are reported on **test**.
* **Seeded, shuffled task order** so no system always goes first.
* **Failures count as wrong**, so crashing cannot raise a score. Orchestration calls are included in AgentForge's time, tokens and cost.
* **Intervals, not just means**: Wilson 95% CIs, per-repeat mean ± SD, and a paired bootstrap for differences. With a 24-application test set the intervals are wide; the UI says "no clear difference" when the interval includes 0.
* **System-independent number audit**: numbers in every report are checked against a reference ledger produced by running all tools once on the same application, so a system that computes its own correct ratio is not penalised.
* **Fair lending**: documents never contain gender, religion, caste, race or marital status, the Home Credit importer never reads `CODE_GENDER`, and the compliance tool fails any application whose documents contain a protected attribute.

### Honest limits (say these in the report and paper)

* **Synthetic labels are circular to a degree.** They come from a hidden noisy risk process, and the scorecard is a plausible risk model, so tool-using systems have a built-in advantage. The scorecard intercept was calibrated on a separate synthetic pool (seed 99), not on dev/test. Use **Home Credit** for the non-circular benchmark.
* **Home Credit is partly proxied.** The file has no bureau delinquencies, existing debt, KYC or stated-vs-verified income; those fields are neutral and credit score is `300 + 550 × mean(EXT_SOURCE_1..3)`. KYC and fraud agents will rarely fire there.
* **Small test set** (default 24). Report the intervals. Use `repeats` ≥ 3 to measure run-to-run variance.
* **Accuracy depends on the LLM**; free models differ and are rate limited.
* **The role-correctness metric** counts a team correct when it contains every required role and passes validation (extra roles lower precision, not correctness). Free-form role names in the ablation arm are mapped with a keyword table (`evaluation.canonical_role`).
* Literature claims in your proposal ("to the best of our knowledge…") still need your own Scholar/arXiv check.

---

## Using the real Home Credit data

1. Download `application_train.csv` from the Kaggle *Home Credit Default Risk* competition.
2. In the app: **Datasets → Import** (enter the file path), or
   `cd backend && . .venv/bin/activate && python -m app.cli import-homecredit /path/application_train.csv`
3. Choose `home_credit` in **Evaluation**.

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
