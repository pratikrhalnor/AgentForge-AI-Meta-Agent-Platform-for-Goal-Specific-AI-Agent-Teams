"""Finance role catalogue + shared decision policy.

A role says WHAT an agent is for and which registered tools it may use. The meta-orchestrator can only
choose from these roles; it cannot invent new ones (that is the 'constraint' studied in the project)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# One policy text, given identically to AgentForge, the hand-built team and the single LLM, so no system
# gets a more favourable decision rubric than another.
DECISION_POLICY = (
    "DECISION POLICY (identical for every system being compared):\n"
    "- Risk bands by estimated probability of default (PD): LOW below 0.15, MEDIUM 0.15 to 0.30, HIGH 0.30 or above.\n"
    "- Recommend DECLINE if PD is 0.30 or above, OR KYC failed, OR policy status is NON_COMPLIANT, OR fraud level is HIGH.\n"
    "- Otherwise recommend APPROVE. Set needs_human_review to true when evidence conflicts, fraud is MEDIUM, "
    "KYC needs review, or your confidence is below 0.6.\n"
    "- Never use or infer protected characteristics (gender, religion, caste, race, ethnicity, marital status).\n"
    "- This is decision support for a human underwriter, not an automated lending decision."
)

AGENT_RULES = (
    "RULES: Use ONLY the facts provided. Cite facts by their exact id (for example kyc_verifier.kyc_status). "
    "Never invent or compute new numbers; quote numbers exactly as given. If evidence is missing, say so. "
    "Reply with a single JSON object and nothing else."
)


@dataclass(frozen=True)
class Role:
    name: str
    title: str
    description: str
    allowed_tools: tuple[str, ...]
    base_prompt: str
    mandatory: bool = False


ROLES: dict[str, Role] = {
    r.name: r
    for r in [
        Role(
            "document_extraction", "Document Extraction",
            "Reads the application documents and extracts structured fields; flags missing or unreadable fields.",
            ("doc_parser",),
            "You are the Document Extraction agent for a loan underwriting desk. Confirm which fields were "
            "extracted, which required fields are missing, and whether the documents look complete.",
        ),
        Role(
            "kyc_verification", "KYC Verification",
            "Verifies identity, ID validity, address proof and legal age.",
            ("kyc_verifier",),
            "You are the KYC agent. Report whether identity, ID validity, address proof and age checks pass, "
            "and list every issue found.",
        ),
        Role(
            "affordability_analysis", "Affordability Analysis",
            "Estimates repayment burden: monthly payment, debt-to-income and loan-to-income ratios.",
            ("ratio_calculator",),
            "You are the Affordability agent. Explain whether the applicant can afford the requested loan "
            "using the computed ratios.",
        ),
        Role(
            "credit_risk", "Credit Risk",
            "Estimates probability of default with a transparent scorecard and explains the main drivers.",
            ("credit_scorecard", "ratio_calculator"),
            "You are the Credit Risk agent. Report the probability of default, its risk band and the main "
            "drivers. Do not recompute the score yourself.",
        ),
        Role(
            "fraud_detection", "Fraud Detection",
            "Screens for income overstatement, identity mismatch and unusual application behaviour.",
            ("fraud_rules",),
            "You are the Fraud agent. Report the fraud level and each flag raised; do not speculate beyond flags.",
        ),
        Role(
            "compliance_review", "Compliance Review",
            "Checks lending policy limits and fair-lending rules (no protected attributes used).",
            ("compliance_checker",),
            "You are the Compliance agent. Report policy status, each violation, and the fair-lending result.",
        ),
        Role(
            "report_generation", "Report Generation",
            "Combines all evidence into an explainable recommendation where every claim cites its source.",
            ("report_builder",),
            "You are the Report agent. Write the final underwriting recommendation for a human reviewer.",
            mandatory=True,
        ),
    ]
}

MIN_AGENTS, MAX_AGENTS = 3, 7
MAX_REVISIONS = 2


def catalogue_payload() -> dict[str, Any]:
    from .tools import TOOL_REGISTRY

    return {
        "roles": [
            {
                "name": r.name, "title": r.title, "description": r.description,
                "allowed_tools": list(r.allowed_tools), "mandatory": r.mandatory,
            }
            for r in ROLES.values()
        ],
        "tools": [{"name": t.name, "description": t.description} for t in TOOL_REGISTRY.values()],
        "constraints": {
            "min_agents": MIN_AGENTS,
            "max_agents": MAX_AGENTS,
            "acyclic_dependencies": True,
            "mandatory_role": "report_generation",
            "max_revisions": MAX_REVISIONS,
            "one_agent_per_role": True,
        },
        "decision_policy": DECISION_POLICY,
    }
