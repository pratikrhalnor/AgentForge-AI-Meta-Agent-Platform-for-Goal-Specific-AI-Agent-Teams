"""The two comparison systems.

HAND_BUILT_SPEC  - a fixed, hand-designed team with hand-written prompts. It uses the SAME LLM, tools,
                   decision policy and workflow engine as AgentForge. Tune its prompts on the dev split only.
SINGLE_LLM       - one prompt over the raw documents, no tools, same JSON report schema and same policy.
"""
from __future__ import annotations

from .catalogue import AGENT_RULES, DECISION_POLICY
from .documents import FIELD_SPEC, parse_documents

HAND_BUILT_SPEC = {
    "goal": "Assess a loan application (hand-built team)",
    "agents": [
        {"id": "extract", "role": "document_extraction", "tools": ["doc_parser"], "depends_on": [],
         "task": "Extract all fields from the application documents and flag anything missing.",
         "prompt": "Mention the count of extracted fields and list any missing required fields."},
        {"id": "kyc", "role": "kyc_verification", "tools": ["kyc_verifier"], "depends_on": ["extract"],
         "task": "Verify identity, ID validity, address proof and age.",
         "prompt": "State the KYC status first, then each issue."},
        {"id": "afford", "role": "affordability_analysis", "tools": ["ratio_calculator"], "depends_on": ["extract"],
         "task": "Assess repayment burden using debt-to-income and payment-to-income.",
         "prompt": "Highlight total_dti and loan_to_income; say whether they look stretched."},
        {"id": "credit", "role": "credit_risk", "tools": ["credit_scorecard", "ratio_calculator"],
         "depends_on": ["extract", "afford"],
         "task": "Report probability of default, risk band and the top drivers.",
         "prompt": "Quote probability_of_default and risk_band exactly."},
        {"id": "fraud", "role": "fraud_detection", "tools": ["fraud_rules"], "depends_on": ["extract"],
         "task": "Report fraud level and every raised flag.",
         "prompt": "Quote fraud_score and fraud_level exactly."},
        {"id": "compliance", "role": "compliance_review", "tools": ["compliance_checker"],
         "depends_on": ["kyc", "afford"],
         "task": "Report policy status, violations and the fair-lending check.",
         "prompt": "Quote policy_status exactly."},
        {"id": "report", "role": "report_generation", "tools": ["report_builder"],
         "depends_on": ["credit", "fraud", "compliance", "kyc"],
         "task": "Produce the final recommendation with every claim citing evidence.",
         "prompt": "Apply the decision policy literally. Write 5 to 7 claims; cover credit risk, KYC, fraud, compliance and affordability."},
    ],
}

SINGLE_SYSTEM = (
    "You are a loan underwriting analyst. Read the application documents and produce an underwriting "
    "recommendation for a human reviewer. You have no external tools: estimate risk yourself from the documents.\n\n"
    + DECISION_POLICY
    + "\n\nRULES: Use only information in the documents. Cite evidence using document field keys "
    "(listed below) in fact_ids, for example credit_score. Reply with a single JSON object and nothing else.\n\n"
    "Valid field keys: " + ", ".join(FIELD_SPEC.keys()) + "\n\n"
    "OUTPUT JSON SCHEMA:\n"
    '{"recommendation": "APPROVE | DECLINE", "risk_level": "LOW | MEDIUM | HIGH", "estimated_default_probability": 0.0-1.0, '
    '"confidence": 0.0-1.0, "needs_human_review": true|false, "executive_summary": "<=80 words", '
    '"claims": [{"text": "one factual sentence", "fact_ids": ["field_key"]}], "key_risks": ["..."], "mitigants": ["..."]}'
)


def single_llm_user(goal: str, documents: list[dict[str, str]]) -> str:
    body = "\n\n".join(f"=== {d['name']} ===\n{d['text']}" for d in documents)
    return f"GOAL: {goal}\n\nAPPLICATION DOCUMENTS:\n{body}"


def single_llm_ledger(documents: list[dict[str, str]]) -> dict[str, dict]:
    """For the single-LLM system the only checkable evidence is the documents themselves."""
    fields, _ = parse_documents(documents)
    return {k: {"value": v, "agent": "single_llm", "tool": "documents"} for k, v in fields.items()}
