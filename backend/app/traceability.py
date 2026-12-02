"""Audit of a final report: (1) are claims linked to evidence produced by a tool/agent,
(2) are the numbers in the text supported by the reference evidence. Identical for every system."""
from __future__ import annotations

import re
from typing import Any

_NUM = re.compile(r"(?<![\w.])\$?(\d[\d,]*(?:\.\d+)?)\s?(%|k\b|K\b|m\b|M\b)?")
_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_CODE = re.compile(r"\b[A-Za-z]+-\d+\b")


def flatten_numbers(value: Any, out: set[float] | None = None) -> set[float]:
    out = set() if out is None else out
    if isinstance(value, bool):
        return out
    if isinstance(value, (int, float)):
        out.add(float(value))
    elif isinstance(value, dict):
        for v in value.values():
            flatten_numbers(v, out)
    elif isinstance(value, (list, tuple)):
        for v in value:
            flatten_numbers(v, out)
    elif isinstance(value, str):
        for m in _NUM.finditer(_DATE.sub(" ", value)):
            try:
                out.add(float(m.group(1).replace(",", "")))
            except ValueError:
                pass
    return out


def extract_numbers(text: str) -> list[tuple[float, bool, str]]:
    """Returns (value, is_percent, raw). Dates, application codes and small counts (<=10) are ignored."""
    text = _CODE.sub(" ", _DATE.sub(" ", text or ""))
    res = []
    for m in _NUM.finditer(text):
        raw = m.group(1).replace(",", "")
        try:
            v = float(raw)
        except ValueError:
            continue
        suffix = (m.group(2) or "").lower()
        pct = suffix == "%"
        if suffix == "k":
            v *= 1_000
        elif suffix == "m":
            v *= 1_000_000
        if not pct and v == int(v) and v <= 10 and "." not in raw:
            continue
        res.append((v, pct, m.group(0).strip()))
    return res


def number_supported(v: float, pct: bool, refs: set[float]) -> bool:
    cands = {v}
    if pct:
        cands.add(v / 100)
    for c in cands:
        for r in refs:
            tol = max(abs(r) * 0.02, 0.006)
            if abs(c - r) <= tol:
                return True
            if abs(c - r * 100) <= max(abs(r * 100) * 0.02, 0.6) and 0 < abs(r) <= 1.5:
                return True
    return False


def audit_report(report: dict[str, Any] | None, ledger: dict[str, Any], reference: dict[str, Any]) -> dict[str, Any]:
    """ledger: {fact_id: {value, agent, tool}} produced by THIS run. reference: {fact_id: value} ground truth."""
    if not report:
        return {"claims_total": 0, "claims_linked": 0, "explainability": 0.0, "numbers_total": 0,
                "numbers_unsupported": 0, "hallucination_rate": None, "unsupported_examples": []}
    refs = flatten_numbers(reference)
    # a number the system explicitly declares as its own estimate (structured field) is not a factual claim
    flatten_numbers(report.get("estimated_default_probability"), refs)
    claims = report.get("claims") or []
    linked = 0
    texts: list[str] = [str(report.get("executive_summary", ""))]
    for c in claims:
        valid = [fid for fid in (c.get("fact_ids") or []) if fid in ledger]
        c["sources"] = [
            {"fact_id": fid, "agent": ledger[fid].get("agent"), "tool": ledger[fid].get("tool"),
             "value": ledger[fid].get("value")} for fid in valid
        ]
        c["linked"] = bool(valid)
        linked += 1 if valid else 0
        texts.append(str(c.get("text", "")))
    for key in ("key_risks", "mitigants"):
        texts.extend(str(x) for x in (report.get(key) or []))
    total, bad, examples = 0, 0, []
    for t in texts:
        for v, pct, raw in extract_numbers(t):
            total += 1
            if not number_supported(v, pct, refs):
                bad += 1
                if len(examples) < 5:
                    examples.append(raw)
    n = len(claims)
    return {
        "claims_total": n,
        "claims_linked": linked,
        "explainability": round(linked / n, 4) if n else 0.0,
        "numbers_total": total,
        "numbers_unsupported": bad,
        "hallucination_rate": round(bad / total, 4) if total else 0.0,
        "unsupported_examples": examples,
    }
