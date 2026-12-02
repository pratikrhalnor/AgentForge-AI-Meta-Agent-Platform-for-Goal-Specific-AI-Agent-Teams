"""Synthetic loan documents: rendering (fields -> text documents) and parsing (documents -> fields).

Applications are rendered into four plain-text documents so the pipeline starts from documents,
exactly as in the proposal ("records are rendered into synthetic documents, with labels kept").
No protected attributes (gender, religion, caste, race, marital status) are ever rendered.
"""
from __future__ import annotations

import re
from typing import Any

# canonical key -> (document label, type)
FIELD_SPEC: dict[str, tuple[str, str]] = {
    "application_id": ("Application ID", "str"),
    "application_date": ("Application Date", "str"),
    "applicant_name": ("Applicant Name", "str"),
    "age": ("Age", "int"),
    "employment_type": ("Employment Type", "str"),
    "years_employed": ("Years Employed", "float"),
    "stated_annual_income": ("Stated Annual Income", "float"),
    "loan_amount": ("Loan Amount Requested", "float"),
    "loan_term_months": ("Loan Term (months)", "int"),
    "loan_purpose": ("Loan Purpose", "str"),
    "home_ownership": ("Home Ownership", "str"),
    "id_name": ("Name on ID", "str"),
    "id_type": ("ID Type", "str"),
    "id_number_masked": ("ID Number", "str"),
    "id_expiry": ("ID Expiry Date", "str"),
    "address_status": ("Address Proof Status", "str"),
    "credit_score": ("Credit Score", "int"),
    "open_credit_lines": ("Open Credit Lines", "int"),
    "delinquencies_24m": ("Delinquencies (last 24 months)", "int"),
    "existing_monthly_debt": ("Existing Monthly Debt Payments", "float"),
    "credit_utilization_pct": ("Credit Utilization (%)", "float"),
    "recent_applications_30d": ("Credit Applications (last 30 days)", "int"),
    "verified_annual_income": ("Verified Annual Income", "float"),
    "avg_monthly_balance": ("Average Monthly Balance", "float"),
    "savings": ("Total Savings", "float"),
}
LABEL_TO_KEY = {v[0].lower(): k for k, v in FIELD_SPEC.items()}

DOC_LAYOUT = [
    (
        "loan_application_form.txt",
        "LOAN APPLICATION FORM",
        ["application_id", "application_date", "applicant_name", "age", "employment_type", "years_employed",
         "stated_annual_income", "loan_amount", "loan_term_months", "loan_purpose", "home_ownership"],
    ),
    (
        "identity_and_address_proof.txt",
        "IDENTITY AND ADDRESS VERIFICATION",
        ["id_name", "id_type", "id_number_masked", "id_expiry", "address_status"],
    ),
    (
        "credit_bureau_summary.txt",
        "CREDIT BUREAU SUMMARY",
        ["credit_score", "open_credit_lines", "delinquencies_24m", "existing_monthly_debt",
         "credit_utilization_pct", "recent_applications_30d"],
    ),
    (
        "income_and_bank_summary.txt",
        "INCOME AND BANK STATEMENT SUMMARY",
        ["verified_annual_income", "avg_monthly_balance", "savings"],
    ),
]

MONEY_KEYS = {"stated_annual_income", "loan_amount", "existing_monthly_debt", "verified_annual_income",
              "avg_monthly_balance", "savings"}


def _fmt(key: str, v: Any) -> str:
    if v is None:
        return ""
    if key in MONEY_KEYS:
        return f"{float(v):,.0f}"
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


def render_documents(fields: dict[str, Any]) -> list[dict[str, str]]:
    docs = []
    for name, title, keys in DOC_LAYOUT:
        lines = [title, "-" * len(title)]
        for k in keys:
            if k in fields and fields[k] is not None:
                lines.append(f"{FIELD_SPEC[k][0]}: {_fmt(k, fields[k])}")
        docs.append({"name": name, "text": "\n".join(lines) + "\n"})
    return docs


def _coerce(kind: str, raw: str) -> Any:
    raw = raw.strip()
    if kind == "str":
        return raw
    cleaned = re.sub(r"[^0-9.\-]", "", raw)
    if cleaned in ("", "-", "."):
        return None
    try:
        f = float(cleaned)
    except ValueError:
        return None
    return int(round(f)) if kind == "int" else f


def parse_documents(documents: list[dict[str, str]]) -> tuple[dict[str, Any], list[str]]:
    """Parse 'Label: value' lines. Returns (fields, missing_required_keys)."""
    fields: dict[str, Any] = {}
    for doc in documents:
        for line in doc.get("text", "").splitlines():
            if ":" not in line:
                continue
            label, _, value = line.partition(":")
            key = LABEL_TO_KEY.get(label.strip().lower())
            if not key:
                continue
            val = _coerce(FIELD_SPEC[key][1], value)
            if val is not None and val != "":
                fields[key] = val
    required = ["applicant_name", "age", "loan_amount", "loan_term_months", "credit_score",
                "verified_annual_income", "id_name", "id_expiry"]
    missing = [k for k in required if k not in fields]
    return fields, missing
