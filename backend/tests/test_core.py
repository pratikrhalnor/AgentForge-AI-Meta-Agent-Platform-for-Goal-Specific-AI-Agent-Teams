import json

import pytest

from app import orchestrator
from app.baselines import HAND_BUILT_SPEC
from app.config import cfg
from app.data import build_synthetic
from app.documents import parse_documents, render_documents
from app.evaluation import aggregate, canonical_role, run_evaluation
from app.runner import execute_system
from app.spec import find_cycle, normalise_spec, validate_spec
from app.tools import ToolContext, credit_scorecard, kyc_verifier, ratio_calculator
from app.traceability import audit_report, extract_numbers

cfg.provider = "mock"


@pytest.fixture(scope="module")
def ds(tmp_path_factory):
    import app.data as d
    old = d.DATASET_DIR
    d.DATASET_DIR = tmp_path_factory.mktemp("datasets")  # never touch the real datasets
    yield build_synthetic(n_dev=8, n_test=8)
    d.DATASET_DIR = old


def good_spec():
    return normalise_spec(HAND_BUILT_SPEC)


def test_hand_built_spec_is_valid():
    assert validate_spec(good_spec()) == []


def test_validator_rejects_bad_specs():
    s = good_spec()
    s["agents"] = [a for a in s["agents"] if a["id"] != "report"]
    assert any("report_generation" in e for e in validate_spec(s))
    s = good_spec()
    s["agents"][1]["role"] = "wizard"
    assert any("catalogue" in e for e in validate_spec(s))
    s = good_spec()
    s["agents"][1]["tools"] = ["fraud_rules"]
    assert any("not allowed for role" in e for e in validate_spec(s))
    s = good_spec()
    s["agents"][0]["depends_on"] = ["kyc"]  # extract -> kyc -> extract
    assert any("cycle" in e for e in validate_spec(s))
    s = good_spec()
    s["agents"] = s["agents"][:2]
    assert any("between 3 and 7" in e for e in validate_spec(s))
    s = good_spec()
    s["agents"][-1]["depends_on"] = ["credit"]
    assert any("every other agent" in e for e in validate_spec(s))
    assert find_cycle({"a": ["b"], "b": ["a"]})


def test_document_roundtrip(ds):
    app = ds["test"][0]
    fields, missing = parse_documents(app["documents"])
    assert missing == []
    assert fields["credit_score"] == app["fields"]["credit_score"]
    assert fields["loan_amount"] == app["fields"]["loan_amount"]
    assert not any(t in json.dumps(app["documents"]).lower() for t in ("gender", "religion", "caste"))


def test_tools(ds):
    ctx = ToolContext(documents=ds["test"][0]["documents"])
    assert 0 < credit_scorecard(ctx)["probability_of_default"] < 1
    assert kyc_verifier(ctx)["kyc_status"] in ("PASS", "REVIEW", "FAIL")
    assert ratio_calculator(ctx)["estimated_monthly_payment"] > 0


def test_number_audit():
    ledger = {"credit_scorecard.probability_of_default": {"value": 0.2312, "agent": "credit", "tool": "credit_scorecard"}}
    ref = {"credit_scorecard.probability_of_default": 0.2312, "x.loan": 25000}
    good = {"recommendation": "APPROVE", "executive_summary": "PD is 0.23 on a $25,000 loan.",
            "claims": [{"text": "probability of default is 23.1%", "fact_ids": ["credit_scorecard.probability_of_default"]}]}
    a = audit_report(good, ledger, ref)
    assert a["hallucination_rate"] == 0 and a["explainability"] == 1
    bad = {"recommendation": "APPROVE", "executive_summary": "Income is 91,234.", "claims": [{"text": "made up", "fact_ids": ["nope.x"]}]}
    a = audit_report(bad, ledger, ref)
    assert a["numbers_unsupported"] == 1 and a["explainability"] == 0
    assert extract_numbers("2026-12-02 APP-0001 and 3 flags") == []


async def test_orchestrator_revision_loop(monkeypatch):
    calls = {"n": 0}
    bad = {"goal": "g", "agents": [{"id": "x", "role": "wizard", "task": "do things", "tools": ["magic"], "depends_on": []}]}

    class FakeResp:
        def __init__(self, t):
            self.text = t

    async def fake_complete(system, user, **kw):
        calls["n"] += 1
        if calls["n"] < 3:
            return FakeResp(json.dumps(bad))
        from app.mock_llm import mock_complete
        return FakeResp(mock_complete("orchestrator", {"goal": "assess this loan application"}))

    monkeypatch.setattr(orchestrator.llm, "complete", fake_complete)
    gen = await orchestrator.generate_spec("assess this loan application", constrained=True)
    assert gen["valid"] and len(gen["attempts"]) == 3 and gen["attempts"][0]["errors"]

    calls["n"] = -10  # never recovers
    gen = await orchestrator.generate_spec("assess this loan application", constrained=True)
    assert not gen["valid"] and len(gen["attempts"]) == 3  # 1 try + 2 revisions


@pytest.mark.parametrize("system", ["agentforge", "hand_built", "single_llm", "agentforge_unconstrained"])
async def test_each_system_runs(ds, system):
    app = ds["test"][0]
    res = await execute_system(system, "Assess this loan application.", app["documents"])
    if system == "agentforge_unconstrained":
        assert res["status"] in ("completed", "failed")
    else:
        assert res["status"] == "completed", res["error"]
        assert res["decision"]["recommendation"] in ("APPROVE", "DECLINE")
        assert res["metrics"]["llm_calls"] >= 1
    if system in ("agentforge", "hand_built"):
        assert res["audit"]["explainability"] > 0.9
        assert res["audit"]["hallucination_rate"] == 0


async def test_goal_changes_team(ds):
    docs = ds["test"][0]["documents"]
    r = await execute_system("agentforge", "Run KYC checks on a new customer onboarding application.", docs)
    roles = {a["role"] for a in r["agent_outputs"]}
    assert "kyc_verification" in roles and "report_generation" in roles and "fraud_detection" not in roles


async def test_evaluation_end_to_end(ds):
    rec = {"id": "eval_t", "created": 0, "status": "queued", "progress": {}, "config": {
        "dataset": "synthetic", "split": "test", "systems": ["agentforge", "hand_built", "single_llm", "agentforge_unconstrained"],
        "repeats": 2, "n_apps": 6, "orchestrator_eval": True, "seed": 1}}
    saved = []
    await run_evaluation(rec, lambda r: saved.append(r["status"]))
    assert rec["status"] == "completed", rec.get("error")
    s = rec["results"]["systems"]
    assert set(s) == {"agentforge", "hand_built", "single_llm", "agentforge_unconstrained"}
    assert s["agentforge"]["n"] == 12
    assert 0 <= s["agentforge"]["accuracy"] <= 1
    assert rec["orchestrator"]["constrained"]["goals_total"] == 10
    assert rec["orchestrator"]["constrained"]["correct_rate"] >= 0.8  # offline stand-in only; real LLM is the real test


def test_canonical_role():
    assert canonical_role("Fraud Analyst") == "fraud_detection"
    assert canonical_role("kyc_verification") == "kyc_verification"
