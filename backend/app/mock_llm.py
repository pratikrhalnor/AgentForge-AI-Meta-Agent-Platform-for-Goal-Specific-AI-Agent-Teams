"""Offline stand-in for an LLM. It exists ONLY so the platform can be exercised without an API key.
It is deterministic, rule-based and NOT a language model: results produced with it must not be reported
as scientific evidence. The UI labels every such run 'Offline simulation'."""
from __future__ import annotations

import json
import math
from typing import Any

ROLE_KEYS = {
    "document_extraction": ["doc_parser.documents_parsed", "doc_parser.fields_extracted", "doc_parser.missing_required_fields"],
    "kyc_verification": ["kyc_verifier.kyc_status", "kyc_verifier.name_match", "kyc_verifier.id_expired", "kyc_verifier.issues"],
    "affordability_analysis": ["ratio_calculator.total_dti", "ratio_calculator.loan_to_income", "ratio_calculator.estimated_monthly_payment"],
    "credit_risk": ["credit_scorecard.probability_of_default", "credit_scorecard.risk_band", "credit_scorecard.top_driver_1"],
    "fraud_detection": ["fraud_rules.fraud_score", "fraud_rules.fraud_level", "fraud_rules.flags"],
    "compliance_review": ["compliance_checker.policy_status", "compliance_checker.violations", "compliance_checker.fair_lending_check"],
}
RISKY = {
    "kyc_verifier.kyc_status": lambda v: v != "PASS",
    "fraud_rules.fraud_level": lambda v: v != "LOW",
    "compliance_checker.policy_status": lambda v: v != "COMPLIANT",
    "credit_scorecard.risk_band": lambda v: v != "LOW",
    "ratio_calculator.total_dti": lambda v: (v or 0) > 0.45,
}


def _say(fid: str, v: Any) -> str:
    name = fid.split(".", 1)[1].replace("_", " ")
    if isinstance(v, list):
        return f"{name}: " + ("; ".join(map(str, v)) if v else "none")
    return f"{name} is {v}"


def _agent(p: dict) -> dict:
    facts = p.get("facts", {})
    keys = [k for k in ROLE_KEYS.get(p.get("role"), list(facts)[:4]) if k in facts]
    findings, verdict = [], "COMPLETE"
    for k in keys:
        v = facts[k]
        sev = "warning" if RISKY.get(k, lambda _v: False)(v) else "info"
        findings.append({"statement": _say(k, v), "fact_ids": [k], "severity": sev})
    for k in ("kyc_verifier.kyc_status", "fraud_rules.fraud_level", "compliance_checker.policy_status", "credit_scorecard.risk_band"):
        if k in keys:
            verdict = str(facts[k])
    return {"summary": "; ".join(f["statement"] for f in findings[:3]) or "No tool evidence available.",
            "verdict": verdict, "findings": findings}


def _decide(f: dict) -> tuple[str, str, float, bool]:
    pd_ = f.get("credit_scorecard.probability_of_default")
    band = f.get("credit_scorecard.risk_band")
    decline = (pd_ is not None and pd_ >= 0.30) or f.get("kyc_verifier.kyc_status") == "FAIL" \
        or f.get("compliance_checker.policy_status") == "NON_COMPLIANT" or f.get("fraud_rules.fraud_level") == "HIGH"
    review = f.get("fraud_rules.fraud_level") == "MEDIUM" or f.get("kyc_verifier.kyc_status") == "REVIEW"
    return ("DECLINE" if decline else "APPROVE"), (band or "MEDIUM"), (0.75 if not review else 0.55), review


def _report(p: dict) -> dict:
    f = p.get("facts", {})
    rec, band, conf, review = _decide(f)
    claim_keys = [k for k in [
        "credit_scorecard.probability_of_default", "credit_scorecard.risk_band", "kyc_verifier.kyc_status",
        "fraud_rules.fraud_level", "compliance_checker.policy_status", "ratio_calculator.total_dti",
    ] if k in f]
    claims = [{"text": _say(k, f[k]), "fact_ids": [k]} for k in claim_keys]
    risks = [_say(k, f[k]) for k in claim_keys if RISKY.get(k, lambda _v: False)(f[k])]
    return {"recommendation": rec, "risk_level": band, "confidence": conf, "needs_human_review": review,
            "executive_summary": f"Recommendation {rec}. " + " ".join(c["text"] + "." for c in claims[:3]),
            "claims": claims, "key_risks": risks, "mitigants": []}


def _single(p: dict) -> dict:
    fl = p.get("fields", {})
    score = fl.get("credit_score", 650)
    inc = fl.get("verified_annual_income") or fl.get("stated_annual_income") or 1
    loan = fl.get("loan_amount", 0)
    # deliberately rough: a model with no tools cannot compute the payment schedule
    z = -1.0 + 0.010 * (660 - score) + 0.45 * (loan / inc) + 0.25 * fl.get("delinquencies_24m", 0)
    pd_ = round(1 / (1 + math.exp(-z)), 2)
    rec = "DECLINE" if pd_ >= 0.30 else "APPROVE"
    band = "LOW" if pd_ < 0.15 else ("MEDIUM" if pd_ < 0.30 else "HIGH")
    claims = [{"text": f"credit score is {score}", "fact_ids": ["credit_score"]},
              {"text": f"estimated probability of default is {pd_}", "fact_ids": []}]
    return {"recommendation": rec, "risk_level": band, "estimated_default_probability": pd_, "confidence": 0.6,
            "needs_human_review": False, "executive_summary": f"Estimated PD {pd_}; recommend {rec}.",
            "claims": claims, "key_risks": [], "mitigants": []}


def _orchestrator(p: dict) -> dict:
    g = p.get("goal", "").lower()
    roles: list[str] = []
    wants_all = any(w in g for w in ("assess", "underwrit", "loan application", "mortgage", "lend"))
    if wants_all or "extract" in g or "document" in g:
        roles.append("document_extraction")
    if wants_all or any(w in g for w in ("kyc", "identity", "onboard", "know your")):
        roles.append("kyc_verification")
    if wants_all or any(w in g for w in ("afford", "repay", "debt", "emi")):
        roles.append("affordability_analysis")
    if wants_all or any(w in g for w in ("credit", "default", "risk score", "scor", "risk")):
        roles.append("credit_risk")
    if wants_all or any(w in g for w in ("fraud", "suspicious", "anomal")):
        roles.append("fraud_detection")
    if wants_all or any(w in g for w in ("compliance", "regulat", "policy", "audit")):
        roles.append("compliance_review")
    roles = [r for r in dict.fromkeys(roles)]
    for filler in ("document_extraction", "credit_risk", "kyc_verification"):
        if len(roles) < 2 and filler not in roles:
            roles.append(filler)
    ids = {r: r.split("_")[0] for r in roles}
    tools = {"document_extraction": ["doc_parser"], "kyc_verification": ["kyc_verifier"],
             "affordability_analysis": ["ratio_calculator"], "credit_risk": ["credit_scorecard", "ratio_calculator"],
             "fraud_detection": ["fraud_rules"], "compliance_review": ["compliance_checker"]}
    agents = []
    for r in roles:
        deps: list[str] = []
        if r != "document_extraction" and "document_extraction" in roles:
            deps.append(ids["document_extraction"])
        if r == "credit_risk" and "affordability_analysis" in roles:
            deps.append(ids["affordability_analysis"])
        if r == "compliance_review":
            deps += [ids[x] for x in ("kyc_verification", "affordability_analysis") if x in roles]
        agents.append({"id": ids[r], "role": r, "task": f"Perform {r.replace('_', ' ')} for the goal.", "prompt": "",
                       "tools": tools[r], "depends_on": list(dict.fromkeys(deps))})
    used = {d for a in agents for d in a["depends_on"]}
    sinks = [a["id"] for a in agents if a["id"] not in used]
    agents.append({"id": "report", "role": "report_generation", "task": "Write the final explainable report.", "prompt": "",
                   "tools": ["report_builder"], "depends_on": sinks})
    return {"goal": p.get("goal", ""), "agents": agents}


def _orchestrator_free(p: dict) -> dict:
    return {"goal": p.get("goal", ""), "agents": [
        {"id": "intake", "role": "data_collector", "task": "Collect applicant data", "prompt": "", "tools": ["application_database"], "depends_on": []},
        {"id": "analyst", "role": "risk_analyst", "task": "Analyse risk", "prompt": "", "tools": ["risk_model_api"], "depends_on": ["intake"]},
        {"id": "reviewer", "role": "decision_writer", "task": "Write the decision", "prompt": "", "tools": [], "depends_on": ["analyst"]},
    ]}


def mock_complete(tag: str, payload: dict) -> str:
    if tag == "orchestrator":
        return json.dumps(_orchestrator(payload))
    if tag == "orchestrator_unconstrained":
        return json.dumps(_orchestrator_free(payload))
    if tag == "agent":
        return json.dumps(_agent(payload))
    if tag == "report":
        return json.dumps(_report(payload))
    if tag == "single_llm":
        return json.dumps(_single(payload))
    return "{}"
