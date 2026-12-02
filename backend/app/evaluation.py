"""Evaluation harness: compares systems on the SAME held-out applications with repeated runs.

Bias controls built in:
  * identical LLM, temperature, tools, decision policy and report schema for every system
  * class-balanced dev/test splits; the test split is separate from the dev split used to tune the hand-built team
  * task order shuffled with a seed (no system always goes first / hits rate limits first)
  * failures count as WRONG (a system cannot improve its score by crashing)
  * accuracy, balanced accuracy, per-class recall, Wilson 95% CI and a paired bootstrap CI on differences
  * the number audit uses a system-independent reference ledger (see traceability.py)
"""
from __future__ import annotations

import asyncio
import math
import random
import time
from typing import Any, Callable

from .catalogue import ROLES
from .data import load_dataset
from .orchestrator import generate_spec
from .runner import SYSTEM_LABELS, SYSTEMS, execute_system
from .llm import UsageMeter, current_meter
from .config import cfg

DEFAULT_GOAL = "Assess this loan application and recommend whether to approve or decline it."

REFERENCE_GOALS: list[dict[str, Any]] = [
    {"goal": "Assess this loan application and recommend approve or decline.",
     "required": ["document_extraction", "kyc_verification", "credit_risk", "fraud_detection", "compliance_review", "report_generation"]},
    {"goal": "Run KYC checks on a new customer onboarding application.",
     "required": ["document_extraction", "kyc_verification", "report_generation"]},
    {"goal": "Flag potentially fraudulent loan applications for manual review.",
     "required": ["document_extraction", "fraud_detection", "report_generation"]},
    {"goal": "Estimate the credit risk of a personal loan applicant.",
     "required": ["document_extraction", "credit_risk", "report_generation"]},
    {"goal": "Check whether a mortgage application complies with lending policy.",
     "required": ["document_extraction", "compliance_review", "report_generation"]},
    {"goal": "Decide whether the applicant can afford the requested auto loan repayments.",
     "required": ["document_extraction", "affordability_analysis", "report_generation"]},
    {"goal": "Pre-screen a small-business loan for credit risk and fraud.",
     "required": ["document_extraction", "credit_risk", "fraud_detection", "report_generation"]},
    {"goal": "Verify identity documents and screen for fraud before opening an account.",
     "required": ["document_extraction", "kyc_verification", "fraud_detection", "report_generation"]},
    {"goal": "Underwrite a credit card applicant including a lending-policy check.",
     "required": ["document_extraction", "credit_risk", "compliance_review", "report_generation"]},
    {"goal": "Full due-diligence review of a refinance application covering affordability, KYC and compliance.",
     "required": ["document_extraction", "kyc_verification", "affordability_analysis", "compliance_review", "report_generation"]},
]

_KEYWORDS = [
    ("document_extraction", ("extract", "document", "intake", "parser", "ocr", "data_collect")),
    ("kyc_verification", ("kyc", "identity", "verification", "onboard")),
    ("affordability_analysis", ("afford", "repayment", "capacity", "income_analy", "debt")),
    ("credit_risk", ("credit", "risk", "scor", "default", "underwrit")),
    ("fraud_detection", ("fraud", "anomal", "suspicio")),
    ("compliance_review", ("complian", "regulat", "policy", "legal", "audit")),
    ("report_generation", ("report", "summar", "decision", "writer", "recommend")),
]


def canonical_role(name: str) -> str | None:
    """Used ONLY to score the unconstrained ablation arm, where role names are free text."""
    n = (name or "").lower()
    if n in ROLES:
        return n
    for role, kws in _KEYWORDS:
        if any(k in n for k in kws):
            return role
    return None


# ------------------------------------------------------------------ statistics
def wilson(k: int, n: int, z: float = 1.96) -> list[float]:
    if n == 0:
        return [0.0, 0.0]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - h), 4), round(min(1, c + h), 4)]


def mean_sd(xs: list[float]) -> tuple[float, float]:
    if not xs:
        return 0.0, 0.0
    m = sum(xs) / len(xs)
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) if len(xs) > 1 else 0.0
    return round(m, 4), round(sd, 4)


def bootstrap_diff(a: dict[str, float], b: dict[str, float], iters: int = 2000, seed: int = 7) -> dict[str, Any]:
    ids = sorted(set(a) & set(b))
    if len(ids) < 3:
        return {"n": len(ids), "diff": None, "ci": None}
    rng = random.Random(seed)
    diffs = []
    for _ in range(iters):
        s = [rng.choice(ids) for _ in ids]
        diffs.append(sum(a[i] - b[i] for i in s) / len(s))
    diffs.sort()
    d = sum(a[i] - b[i] for i in ids) / len(ids)
    return {"n": len(ids), "diff": round(d, 4), "ci": [round(diffs[int(0.025 * iters)], 4), round(diffs[int(0.975 * iters) - 1], 4)]}


def aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    per_app: dict[str, dict[str, float]] = {}
    for system in sorted({r["system"] for r in rows}, key=lambda s: SYSTEMS.index(s)):
        rs = [r for r in rows if r["system"] == system]
        n = len(rs)
        correct = sum(1 for r in rs if r["correct"])
        tp = sum(1 for r in rs if r["label"] == 1 and r["pred"] == 1)
        fn = sum(1 for r in rs if r["label"] == 1 and r["pred"] != 1)  # includes failures
        tn = sum(1 for r in rs if r["label"] == 0 and r["pred"] == 0)
        fp = sum(1 for r in rs if r["label"] == 0 and r["pred"] == 1)
        fn_fail = sum(1 for r in rs if r["label"] == 0 and r["pred"] is None)
        pos, neg = tp + fn, tn + fp + fn_fail
        recall = tp / pos if pos else 0.0
        spec = tn / neg if neg else 0.0
        predicted_pos = tp + fp
        precision = tp / predicted_pos if predicted_pos else 0.0
        reps: dict[int, list[bool]] = {}
        for r in rs:
            reps.setdefault(r["repeat"], []).append(bool(r["correct"]))
        rep_acc = [sum(v) / len(v) for v in reps.values()]
        acc_m, acc_sd = mean_sd(rep_acc)
        done = [r for r in rs if r["status"] == "completed"]
        claims_tot = sum(r["claims_total"] for r in done)
        nums_tot = sum(r["numbers_total"] for r in done)
        out[system] = {
            "label": SYSTEM_LABELS[system], "n": n, "failed": n - len(done),
            "accuracy": round(correct / n, 4) if n else 0, "accuracy_ci": wilson(correct, n),
            "accuracy_repeat_mean": acc_m, "accuracy_repeat_sd": acc_sd,
            "balanced_accuracy": round((recall + spec) / 2, 4), "recall_default": round(recall, 4),
            "specificity": round(spec, 4), "precision_default": round(precision, 4),
            "confusion": {"tp": tp, "fp": fp, "tn": tn, "fn": fn, "failed_good": fn_fail},
            "seconds_mean": round(sum(r["seconds"] for r in rs) / n, 3) if n else 0,
            "tokens_mean": round(sum(r["tokens_in"] + r["tokens_out"] for r in rs) / n, 1) if n else 0,
            "cost_usd_mean": round(sum(r["cost"] for r in rs) / n, 6) if n else 0,
            "agents_mean": round(sum(r["agents"] for r in rs) / n, 2) if n else 0,
            "explainability": round(sum(r["claims_linked"] for r in done) / claims_tot, 4) if claims_tot else 0.0,
            "claims_total": claims_tot,
            "hallucination_rate": round(sum(r["numbers_unsupported"] for r in done) / nums_tot, 4) if nums_tot else 0.0,
            "numbers_total": nums_tot,
            "human_review_rate": round(sum(1 for r in done if r.get("review")) / len(done), 4) if done else 0.0,
        }
        per_app[system] = {}
        by_app: dict[str, list[float]] = {}
        for r in rs:
            by_app.setdefault(r["app_id"], []).append(1.0 if r["correct"] else 0.0)
        per_app[system] = {k: sum(v) / len(v) for k, v in by_app.items()}
    comps = {}
    if "agentforge" in per_app:
        for other in ("single_llm", "hand_built", "agentforge_unconstrained"):
            if other in per_app:
                comps[f"agentforge_vs_{other}"] = bootstrap_diff(per_app["agentforge"], per_app[other])
    return {"systems": out, "paired_accuracy_difference": comps}


# ------------------------------------------------------------------ orchestrator evaluation
async def evaluate_orchestrator(repeats: int, include_unconstrained: bool, progress: Callable[[], None]) -> dict[str, Any]:
    arms = [("constrained", True)] + ([("unconstrained", False)] if include_unconstrained else [])
    rows: dict[str, list[dict]] = {a: [] for a, _ in arms}
    sem = asyncio.Semaphore(max(1, cfg.concurrency))

    async def one(arm: str, constrained: bool, g: dict, rep: int) -> None:
        async with sem:
            meter = UsageMeter()
            tok = current_meter.set(meter)
            try:
                gen = await generate_spec(g["goal"], constrained=constrained)
            except Exception as e:  # noqa: BLE001
                rows[arm].append({"goal": g["goal"], "repeat": rep, "valid": False, "correct": False, "coverage": 0, "precision": 0,
                                  "roles": [], "required": g["required"], "attempts": 0, "error": str(e)})
                progress()
                return
            finally:
                current_meter.reset(tok)
            spec = gen["spec"]
            roles = []
            if spec:
                for a in spec["agents"]:
                    c = canonical_role(a.get("role", "")) if not constrained else a.get("role")
                    if c:
                        roles.append(c)
            req = set(g["required"])
            got = set(roles)
            cov = len(req & got) / len(req)
            prec = len(req & got) / len(got) if got else 0.0
            valid = bool(gen["valid"]) if constrained else bool(gen.get("constrained_valid"))
            rows[arm].append({
                "goal": g["goal"], "repeat": rep, "valid": valid, "roles": sorted(got), "required": sorted(req),
                "coverage": round(cov, 3), "precision": round(prec, 3), "exact": got == req,
                "correct": valid and cov == 1.0, "attempts": len(gen["attempts"]),
                "errors": (gen["attempts"][-1]["errors"] if gen["attempts"] else [])[:3],
            })
            progress()

    await asyncio.gather(*[one(arm, c, g, r) for arm, c in arms for g in REFERENCE_GOALS for r in range(repeats)])
    summary = {}
    for arm, rs in rows.items():
        n = len(rs)
        goals_ok = {}
        for g in REFERENCE_GOALS:
            gr = [r for r in rs if r["goal"] == g["goal"]]
            goals_ok[g["goal"]] = sum(1 for r in gr if r["correct"]) / len(gr) if gr else 0
        summary[arm] = {
            "n": n,
            "valid_rate": round(sum(r["valid"] for r in rs) / n, 4) if n else 0,
            "correct_rate": round(sum(r["correct"] for r in rs) / n, 4) if n else 0,
            "goals_correct": sum(1 for v in goals_ok.values() if v >= 0.5),
            "goals_total": len(REFERENCE_GOALS),
            "coverage_mean": round(sum(r["coverage"] for r in rs) / n, 4) if n else 0,
            "precision_mean": round(sum(r["precision"] for r in rs) / n, 4) if n else 0,
            "exact_rate": round(sum(1 for r in rs if r.get("exact")) / n, 4) if n else 0,
            "attempts_mean": round(sum(r["attempts"] for r in rs) / n, 2) if n else 0,
            "rows": rs,
        }
    return summary


# ------------------------------------------------------------------ main evaluation
def pick_apps(apps: list[dict], n: int | None, seed: int) -> list[dict]:
    if not n or n >= len(apps):
        return apps
    rng = random.Random(seed)
    pos = [a for a in apps if a["label"] == 1]
    neg = [a for a in apps if a["label"] == 0]
    k = n // 2
    chosen = rng.sample(pos, min(k, len(pos))) + rng.sample(neg, min(n - k, len(neg)))
    return chosen


async def run_evaluation(rec: dict[str, Any], save: Callable[[dict], None]) -> None:
    conf = rec["config"]
    seed = int(conf.get("seed", 2026))
    try:
        ds = load_dataset(conf["dataset"])
        apps = pick_apps(ds[conf.get("split", "test")], conf.get("n_apps"), seed)
        systems = [s for s in conf["systems"] if s in SYSTEMS]
        repeats = max(1, min(int(conf.get("repeats", 1)), 5))
        orch = bool(conf.get("orchestrator_eval", True))
        tasks = [(r, a, s) for r in range(repeats) for a in apps for s in systems]
        random.Random(seed).shuffle(tasks)
        total = len(tasks) + (len(REFERENCE_GOALS) * repeats * (2 if "agentforge_unconstrained" in systems else 1) if orch else 0)
        rec["progress"] = {"done": 0, "total": total}
        rec["status"] = "running"
        save(rec)
        rows: list[dict[str, Any]] = []
        sem = asyncio.Semaphore(max(1, cfg.concurrency))
        lock = asyncio.Lock()
        goal = conf.get("goal") or DEFAULT_GOAL

        async def tick() -> None:
            async with lock:
                rec["progress"]["done"] += 1
                if rec["progress"]["done"] % 3 == 0:
                    save(rec)

        async def one(rep: int, app: dict, system: str) -> None:
            async with sem:
                res = await execute_system(system, goal, app["documents"])
            rep_ = res.get("report") or {}
            audit = res.get("audit") or {}
            m = res["metrics"]
            ok = res["status"] == "completed" and res.get("decision") is not None
            pred = (1 if res["decision"]["predicted_default"] else 0) if ok else None
            rows.append({
                "system": system, "repeat": rep, "app_id": app["id"], "label": app["label"], "pred": pred,
                "correct": ok and pred == app["label"], "status": res["status"], "error": res.get("error"),
                "seconds": m["seconds"], "tokens_in": m["tokens_in"], "tokens_out": m["tokens_out"], "cost": m["notional_cost_usd"],
                "agents": m["agents"], "claims_total": audit.get("claims_total", 0), "claims_linked": audit.get("claims_linked", 0),
                "numbers_total": audit.get("numbers_total", 0), "numbers_unsupported": audit.get("numbers_unsupported", 0),
                "review": bool(rep_.get("needs_human_review")),
            })
            await tick()

        t0 = time.time()
        await asyncio.gather(*[one(*t) for t in tasks])
        rec["results"] = aggregate(rows)
        rec["failures"] = [{"system": r["system"], "app_id": r["app_id"], "error": r["error"]} for r in rows if r["status"] != "completed"][:20]
        rec["dataset_info"] = {"name": ds["name"], "title": ds["title"], "synthetic": ds["synthetic"], "split": conf.get("split", "test"),
                               "n_apps": len(apps), "defaults": sum(a["label"] for a in apps)}
        if orch:
            def prog() -> None:
                rec["progress"]["done"] += 1

            rec["orchestrator"] = await evaluate_orchestrator(repeats, "agentforge_unconstrained" in systems, prog)
        rec["status"] = "completed"
        rec["elapsed_seconds"] = round(time.time() - t0, 1)
    except Exception as e:  # noqa: BLE001
        rec["status"], rec["error"] = "failed", f"{type(e).__name__}: {e}"
    save(rec)
