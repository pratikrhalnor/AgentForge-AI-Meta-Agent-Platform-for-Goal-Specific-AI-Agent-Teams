"""Tool registry. Every tool is a deterministic Python function, so each number in a report can be
traced to code that produced it. A role may only use tools registered for it (see catalogue.py)."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Callable

from .documents import parse_documents

PROTECTED_TERMS = ["gender", "religion", "caste", "race", "ethnicity", "marital status", "sexual orientation"]


@dataclass
class ToolContext:
    documents: list[dict[str, str]]
    _parsed: tuple[dict[str, Any], list[str]] | None = None
    ledger: dict[str, Any] = field(default_factory=dict)

    @property
    def fields(self) -> dict[str, Any]:
        if self._parsed is None:
            self._parsed = parse_documents(self.documents)
        return self._parsed[0]

    @property
    def missing(self) -> list[str]:
        if self._parsed is None:
            self._parsed = parse_documents(self.documents)
        return self._parsed[1]


@dataclass
class ToolSpec:
    name: str
    description: str
    fn: Callable[[ToolContext], dict[str, Any]]


# ---------------------------------------------------------------- helpers
def _norm(s: str) -> str:
    return re.sub(r"[^a-z]", "", (s or "").lower())


def _today(f: dict[str, Any]) -> date:
    try:
        return datetime.strptime(str(f.get("application_date")), "%Y-%m-%d").date()
    except Exception:  # noqa: BLE001
        return date.today()


def interest_rate_for(score: float) -> float:
    """Assumed annual rate by credit tier (a transparent policy assumption, not a market quote)."""
    if score >= 750:
        return 0.08
    if score >= 700:
        return 0.10
    if score >= 650:
        return 0.125
    if score >= 600:
        return 0.15
    return 0.18


def emi(principal: float, annual_rate: float, months: int) -> float:
    if months <= 0:
        return 0.0
    r = annual_rate / 12
    if r == 0:
        return principal / months
    return principal * r * (1 + r) ** months / ((1 + r) ** months - 1)


def _income(f: dict[str, Any]) -> float:
    return float(f.get("verified_annual_income") or f.get("stated_annual_income") or 0)


# ---------------------------------------------------------------- tools
def doc_parser(ctx: ToolContext) -> dict[str, Any]:
    f = dict(ctx.fields)
    facts: dict[str, Any] = {k: v for k, v in f.items() if k not in ("id_number_masked",)}
    facts["documents_parsed"] = len(ctx.documents)
    facts["fields_extracted"] = len(f)
    facts["missing_required_fields"] = ctx.missing
    return facts


def kyc_verifier(ctx: ToolContext) -> dict[str, Any]:
    f = ctx.fields
    issues: list[str] = []
    name_match = _norm(f.get("applicant_name", "")) == _norm(f.get("id_name", "")) and bool(f.get("id_name"))
    if not name_match:
        issues.append("name on ID does not match application")
    expired = False
    try:
        exp = datetime.strptime(str(f.get("id_expiry")), "%Y-%m-%d").date()
        expired = exp < _today(f)
    except Exception:  # noqa: BLE001
        issues.append("ID expiry date missing or unreadable")
        expired = True
    if expired:
        issues.append("ID expired")
    addr = str(f.get("address_status", "Unverified"))
    if addr.lower() != "verified":
        issues.append(f"address proof {addr.lower()}")
    age = int(f.get("age") or 0)
    adult = age >= 18
    if not adult:
        issues.append("applicant under 18")
    if not name_match or expired or not adult:
        status = "FAIL"
    elif addr.lower() != "verified":
        status = "REVIEW"
    else:
        status = "PASS"
    return {
        "name_match": name_match,
        "id_expired": expired,
        "address_status": addr,
        "adult": adult,
        "kyc_status": status,
        "issues": issues,
        "issue_count": len(issues),
    }


def ratio_calculator(ctx: ToolContext) -> dict[str, Any]:
    f = ctx.fields
    income = _income(f)
    monthly_income = income / 12 if income else 0.0
    loan = float(f.get("loan_amount") or 0)
    term = int(f.get("loan_term_months") or 0)
    score = float(f.get("credit_score") or 600)
    rate = interest_rate_for(score)
    new_emi = emi(loan, rate, term)
    debt = float(f.get("existing_monthly_debt") or 0)
    safe = lambda a, b: round(a / b, 4) if b else None  # noqa: E731
    return {
        "monthly_income": round(monthly_income, 2),
        "assumed_interest_rate": rate,
        "estimated_monthly_payment": round(new_emi, 2),
        "existing_dti": safe(debt, monthly_income),
        "total_dti": safe(debt + new_emi, monthly_income),
        "payment_to_income": safe(new_emi, monthly_income),
        "loan_to_income": safe(loan, income),
        "savings_to_loan": safe(float(f.get("savings") or 0), loan),
    }


def _sigmoid(z: float) -> float:
    return 1 / (1 + math.exp(-z))


def credit_scorecard(ctx: ToolContext) -> dict[str, Any]:
    """Transparent logistic scorecard. Coefficients are fixed, documented and deliberately independent
    of the synthetic data generator (so the generator's labels are not 'leaked' to the tool)."""
    f = ctx.fields
    r = ratio_calculator(ctx)
    score = float(f.get("credit_score") or 600)
    dti = r["total_dti"] if r["total_dti"] is not None else 0.6
    lti = r["loan_to_income"] if r["loan_to_income"] is not None else 3.0
    delinq = float(f.get("delinquencies_24m") or 0)
    util = float(f.get("credit_utilization_pct") or 40) / 100
    yrs = min(float(f.get("years_employed") or 0), 10)
    save = min(float(r["savings_to_loan"] or 0), 1.5)
    unemployed = 1.0 if str(f.get("employment_type", "")).lower() == "unemployed" else 0.0
    terms = {
        "credit score": 0.011 * (660 - score),
        "debt-to-income": 2.0 * (dti - 0.35),
        "loan-to-income": 0.35 * (lti - 1.0),
        "delinquencies": 0.30 * delinq,
        "credit utilization": 0.9 * (util - 0.35),
        "employment tenure": -0.04 * yrs,
        "savings cushion": -0.35 * save,
        "unemployed": 1.0 * unemployed,
    }
    z = -2.0 + sum(terms.values())  # intercept calibrated on a separate synthetic pool (seed 99), not on dev/test
    pd_ = _sigmoid(z)
    band = "LOW" if pd_ < 0.15 else ("MEDIUM" if pd_ < 0.30 else "HIGH")
    drivers = sorted(terms.items(), key=lambda kv: abs(kv[1]), reverse=True)[:3]
    return {
        "probability_of_default": round(pd_, 4),
        "risk_band": band,
        "top_driver_1": f"{drivers[0][0]} ({'raises' if drivers[0][1] > 0 else 'lowers'} risk)",
        "top_driver_2": f"{drivers[1][0]} ({'raises' if drivers[1][1] > 0 else 'lowers'} risk)",
        "top_driver_3": f"{drivers[2][0]} ({'raises' if drivers[2][1] > 0 else 'lowers'} risk)",
    }


def fraud_rules(ctx: ToolContext) -> dict[str, Any]:
    f = ctx.fields
    stated = float(f.get("stated_annual_income") or 0)
    verified = float(f.get("verified_annual_income") or 0)
    ratio = round(stated / verified, 3) if verified else None
    flags: list[str] = []
    score = 0.0
    if ratio and ratio > 1.15:
        flags.append("stated income exceeds verified income")
        score += 15 + min((ratio - 1.15) / 0.5, 1) * 25
    if _norm(f.get("applicant_name", "")) != _norm(f.get("id_name", "")):
        flags.append("identity name mismatch")
        score += 25
    if str(f.get("address_status", "")).lower() == "mismatch":
        flags.append("address proof mismatch")
        score += 15
    recent = int(f.get("recent_applications_30d") or 0)
    if recent >= 5:
        flags.append("burst of credit applications")
        score += 25
    elif recent >= 3:
        flags.append("several recent credit applications")
        score += 15
    loan = float(f.get("loan_amount") or 0)
    if verified and loan / verified > 4:
        flags.append("loan amount far above income")
        score += 10
    if ctx.missing:
        flags.append("required fields missing from documents")
        score += 10
    score = min(round(score, 1), 100.0)
    level = "LOW" if score < 25 else ("MEDIUM" if score < 50 else "HIGH")
    return {
        "income_overstatement_ratio": ratio,
        "recent_applications_30d": recent,
        "fraud_score": score,
        "fraud_level": level,
        "flags": flags,
        "flag_count": len(flags),
    }


def compliance_checker(ctx: ToolContext) -> dict[str, Any]:
    f = ctx.fields
    r = ratio_calculator(ctx)
    k = kyc_verifier(ctx)
    age = int(f.get("age") or 0)
    term_years = int(f.get("loan_term_months") or 0) / 12
    violations: list[str] = []
    hard = False
    age_at_maturity = round(age + term_years, 1)
    if age < 18 or age_at_maturity > 75:
        violations.append("age policy (18 to 75 at maturity)")
        hard = True
    if r["total_dti"] is not None and r["total_dti"] > 0.55:
        violations.append("total debt-to-income above policy cap of 0.55")
    verified = float(f.get("verified_annual_income") or 0)
    if verified and float(f.get("loan_amount") or 0) > 5 * verified:
        violations.append("loan amount above 5x verified income")
    if k["kyc_status"] == "FAIL":
        violations.append("KYC failed")
        hard = True
    text = " ".join(d.get("text", "") for d in ctx.documents).lower()
    protected_used = [t for t in PROTECTED_TERMS if t in text]
    if protected_used:
        violations.append("protected attribute present in documents: " + ", ".join(protected_used))
    status = "NON_COMPLIANT" if hard else ("REFER" if violations else "COMPLIANT")
    return {
        "policy_status": status,
        "violations": violations,
        "violation_count": len(violations),
        "age_at_maturity": age_at_maturity,
        "fair_lending_check": "PASS" if not protected_used else "FAIL",
        "decision_inputs_exclude_protected_attributes": not protected_used,
    }


def report_builder(ctx: ToolContext) -> dict[str, Any]:
    """Aggregates the evidence ledger so the report agent can see what is available to cite."""
    ledger = ctx.ledger
    agents = sorted({v["agent"] for v in ledger.values() if isinstance(v, dict) and "agent" in v})
    return {
        "evidence_items_available": len(ledger),
        "contributing_agents": agents,
        "contributing_agent_count": len(agents),
    }


TOOL_REGISTRY: dict[str, ToolSpec] = {
    t.name: t
    for t in [
        ToolSpec("doc_parser", "Parses loan, identity, credit-bureau and bank documents into structured fields.", doc_parser),
        ToolSpec("kyc_verifier", "Checks identity name match, ID expiry, address proof status and age.", kyc_verifier),
        ToolSpec("ratio_calculator", "Computes monthly payment, debt-to-income, loan-to-income and savings ratios.", ratio_calculator),
        ToolSpec("credit_scorecard", "Transparent logistic scorecard returning probability of default and risk drivers.", credit_scorecard),
        ToolSpec("fraud_rules", "Rule-based fraud screen: income overstatement, identity mismatch, application bursts.", fraud_rules),
        ToolSpec("compliance_checker", "Checks lending policy rules and fair-lending (no protected attributes in inputs).", compliance_checker),
        ToolSpec("report_builder", "Aggregates upstream evidence so the final report can cite it.", report_builder),
    ]
}


def run_all_reference_tools(documents: list[dict[str, str]]) -> dict[str, Any]:
    """Ground-truth evidence ledger (every tool run once) used to audit numbers in ANY system's report."""
    ctx = ToolContext(documents=documents)
    out: dict[str, Any] = {}
    for name in ["doc_parser", "kyc_verifier", "ratio_calculator", "credit_scorecard", "fraud_rules", "compliance_checker"]:
        for k, v in TOOL_REGISTRY[name].fn(ctx).items():
            out[f"{name}.{k}"] = v
    return out
