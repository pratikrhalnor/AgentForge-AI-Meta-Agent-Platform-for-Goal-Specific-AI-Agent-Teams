"""Datasets: a seeded synthetic loan generator and an importer for the real Kaggle Home Credit file.

Both produce {dev, test} splits of {id, label, fields, documents}. label 1 = defaulted, 0 = repaid.
Splits are class-balanced so accuracy is comparable to a 50% chance level, and the dev split is used to
tune the hand-built team while the test split is touched only for the final comparison."""
from __future__ import annotations

import csv
import json
import math
import random
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from .config import DATASET_DIR
from .documents import render_documents
from .tools import emi, interest_rate_for

FIRST = ["Aarav", "Maya", "Noah", "Zoe", "Kabir", "Lena", "Omar", "Priya", "Ethan", "Sofia", "Ravi", "Hana",
         "Lucas", "Anika", "Mateo", "Isha", "Daniel", "Mira", "Arjun", "Elena", "Samir", "Clara", "Dev", "Nina"]
LAST = ["Sharma", "Patel", "Nguyen", "Garcia", "Kapoor", "Muller", "Haddad", "Kulkarni", "Brown", "Rossi",
        "Iyer", "Tanaka", "Silva", "Joshi", "Novak", "Mehta", "Cohen", "Reddy", "Khan", "Larsen", "Deshmukh", "Moreau"]
PURPOSES = ["Debt consolidation", "Home improvement", "Car purchase", "Education", "Medical expenses", "Small business", "Personal"]
APP_DATE = date(2026, 12, 2)
SEED = 2026


def _clip(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _poisson(rng: random.Random, lam: float) -> int:
    L, k, p = math.exp(-lam), 0, 1.0
    while True:
        k += 1
        p *= rng.random()
        if p <= L:
            return k - 1


def generate_application(rng: random.Random, idx: int, prefix: str = "SYN") -> dict[str, Any]:
    name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
    age = int(_clip(rng.gauss(40, 11), 21, 66))
    emp = rng.choices(["Salaried", "Self-employed", "Contract", "Unemployed"], [0.60, 0.22, 0.13, 0.05])[0]
    years = 0.0 if emp == "Unemployed" else round(_clip(rng.expovariate(1 / 6), 0.2, age - 19), 1)
    verified = _clip(rng.lognormvariate(math.log(52000), 0.45), 12000, 400000)
    if emp == "Unemployed":
        verified *= 0.4
    fraud = rng.random() < 0.07
    stated = verified * (rng.uniform(1.25, 1.9) if fraud else rng.uniform(0.97, 1.06))
    loan = round(verified * rng.uniform(0.15, 2.8), -2)
    term = rng.choices([12, 24, 36, 48, 60, 72, 84], [1, 2, 3, 3, 3, 1, 1])[0]
    score = int(_clip(rng.gauss(675, 70) + (verified - 52000) / 12000, 380, 840))
    delinq = sum(1 for _ in range(4) if rng.random() < _clip((690 - score) / 260, 0.0, 0.7))
    util = round(_clip(rng.gauss(40 + (680 - score) * 0.1, 20), 2, 98), 0)
    debt = round(verified / 12 * _clip(rng.gauss(0.17, 0.1), 0, 0.6), 0)
    recent = _poisson(rng, 0.7) + (rng.randint(2, 4) if fraud else 0)
    addr = rng.choices(["Verified", "Unverified", "Mismatch"], [0.9, 0.07, 0.03] if not fraud else [0.5, 0.2, 0.3])[0]
    id_name = name if rng.random() > 0.03 else f"{name.split()[0]} {rng.choice(LAST)}"
    expired = rng.random() < 0.04
    expiry = APP_DATE + timedelta(days=-rng.randint(10, 400) if expired else rng.randint(120, 3000))
    savings = round(verified * rng.uniform(0.0, 0.8), -2)
    bal = round(verified / 12 * rng.uniform(0.2, 1.5), -1)
    fields = {
        "application_id": f"{prefix}-{idx:04d}", "application_date": APP_DATE.isoformat(), "applicant_name": name,
        "age": age, "employment_type": emp, "years_employed": years, "stated_annual_income": round(stated, -2),
        "loan_amount": loan, "loan_term_months": term, "loan_purpose": rng.choice(PURPOSES),
        "home_ownership": rng.choice(["Rent", "Own", "Mortgage"]), "id_name": id_name, "id_type": "National ID",
        "id_number_masked": f"XXXX-XXXX-{rng.randint(1000, 9999)}", "id_expiry": expiry.isoformat(), "address_status": addr,
        "credit_score": score, "open_credit_lines": int(_clip(rng.gauss(6, 3), 1, 18)), "delinquencies_24m": delinq,
        "existing_monthly_debt": debt, "credit_utilization_pct": util, "recent_applications_30d": recent,
        "verified_annual_income": round(verified, -2), "avg_monthly_balance": bal, "savings": savings,
    }
    # hidden generating process (NOT visible to any system): latent risk + noise
    pay = emi(loan, interest_rate_for(score), term)
    dti = (debt + pay) / (verified / 12)
    z = (-3.8 + 0.012 * (650 - score) + 2.4 * dti + 0.45 * delinq + 0.5 * (loan / verified)
         - 0.05 * min(years, 10) + 1.3 * (1 if fraud else 0) + 0.5 * (1 if emp == "Unemployed" else 0) + rng.gauss(0, 0.7))
    label = 1 if rng.random() < 1 / (1 + math.exp(-z)) else 0
    return {"id": fields["application_id"], "label": label, "fields": fields, "documents": render_documents(fields)}


def _balanced(pool: list[dict], n: int, rng: random.Random) -> list[dict]:
    pos = [a for a in pool if a["label"] == 1]
    neg = [a for a in pool if a["label"] == 0]
    k = n // 2
    chosen = rng.sample(pos, min(k, len(pos))) + rng.sample(neg, min(n - k, len(neg)))
    rng.shuffle(chosen)
    return chosen


def build_synthetic(n_dev: int = 60, n_test: int = 24, seed: int = SEED) -> dict[str, Any]:
    rng = random.Random(seed)
    pool = [generate_application(rng, i + 1) for i in range(1200)]
    dev = _balanced(pool[:600], n_dev, rng)
    test = _balanced(pool[600:], n_test, rng)
    ds = {
        "name": "synthetic", "title": "Synthetic loan applications", "synthetic": True, "seed": seed,
        "source": "Seeded generator in app/data.py",
        "description": ("Rendered into four text documents per applicant. Labels come from a hidden noisy risk process, so "
                        "maximum achievable accuracy is below 100%. Useful for verifying the pipeline and relative comparisons; "
                        "tools partly mirror the risk factors, so use Home Credit for the non-circular benchmark."),
        "dev": dev, "test": test,
    }
    save_dataset(ds)
    return ds


def _f(v: str | None, default: float | None = None) -> float | None:
    try:
        x = float(v)  # type: ignore[arg-type]
        return default if math.isnan(x) else x
    except (TypeError, ValueError):
        return default


def import_home_credit(path: str, n_dev: int = 60, n_test: int = 24, seed: int = SEED) -> dict[str, Any]:
    """Convert Kaggle Home Credit 'application_train.csv' into documents. Protected attributes (e.g. CODE_GENDER)
    are never read. Fields Home Credit does not contain (bureau delinquencies, existing debt, KYC, stated-vs-verified
    income) are left neutral and this is stated in the dataset description."""
    p = Path(path).expanduser()
    if not p.exists():
        raise FileNotFoundError(f"{p} not found")
    rng = random.Random(seed)
    cap = 800
    res: dict[int, list[dict]] = {0: [], 1: []}
    seen = {0: 0, 1: 0}
    with p.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            t = int(row["TARGET"])
            seen[t] += 1
            if len(res[t]) < cap:
                res[t].append(row)
            else:
                j = rng.randint(0, seen[t] - 1)
                if j < cap:
                    res[t][j] = row

    def convert(row: dict, idx: int) -> dict[str, Any]:
        income = _f(row.get("AMT_INCOME_TOTAL"), 100000) or 100000
        credit = _f(row.get("AMT_CREDIT"), 200000) or 200000
        annuity = _f(row.get("AMT_ANNUITY"), credit / 36) or credit / 36
        term = int(_clip(round(credit / max(annuity, 1)), 6, 120))
        age = int(abs(_f(row.get("DAYS_BIRTH"), -14000) or -14000) / 365.25)
        de = _f(row.get("DAYS_EMPLOYED"), 0) or 0
        itype = row.get("NAME_INCOME_TYPE", "Working")
        if de >= 365243 or itype in ("Unemployed", "Student", "Maternity leave"):
            emp, years = "Unemployed", 0.0
        elif itype == "Pensioner":
            emp, years = "Retired", 0.0
        else:
            emp = "Self-employed" if itype == "Commercial associate" else "Salaried"
            years = round(abs(de) / 365.25, 1)
        ext = [v for v in (_f(row.get("EXT_SOURCE_1")), _f(row.get("EXT_SOURCE_2")), _f(row.get("EXT_SOURCE_3"))) if v is not None]
        score = int(round(300 + 550 * (sum(ext) / len(ext)))) if ext else 575
        sk = row.get("SK_ID_CURR", str(idx))
        fields = {
            "application_id": f"HC-{sk}", "application_date": APP_DATE.isoformat(), "applicant_name": f"Applicant {sk}",
            "age": age, "employment_type": emp, "years_employed": years, "stated_annual_income": round(income),
            "loan_amount": round(credit), "loan_term_months": term, "loan_purpose": row.get("NAME_CONTRACT_TYPE", "Cash loans"),
            "home_ownership": "Own" if row.get("FLAG_OWN_REALTY") == "Y" else "Rent", "id_name": f"Applicant {sk}",
            "id_type": "National ID", "id_number_masked": "XXXX-XXXX-0000", "id_expiry": (APP_DATE + timedelta(days=1500)).isoformat(),
            "address_status": "Verified", "credit_score": score, "open_credit_lines": 0, "delinquencies_24m": 0,
            "existing_monthly_debt": 0, "recent_applications_30d": int(_f(row.get("AMT_REQ_CREDIT_BUREAU_MON"), 0) or 0),
            "verified_annual_income": round(income), "avg_monthly_balance": 0, "savings": 0,
        }
        return {"id": fields["application_id"], "label": int(row["TARGET"]), "fields": fields, "documents": render_documents(fields)}

    pool = {t: [convert(r, i) for i, r in enumerate(rows)] for t, rows in res.items()}
    dev_pool = pool[0][: len(pool[0]) // 2] + pool[1][: len(pool[1]) // 2]
    test_pool = pool[0][len(pool[0]) // 2:] + pool[1][len(pool[1]) // 2:]
    ds = {
        "name": "home_credit", "title": "Home Credit Default Risk (Kaggle)", "synthetic": False, "seed": seed,
        "source": str(p),
        "description": ("Real default outcomes (TARGET). Documents are rendered from application_train.csv. Credit score is a proxy "
                        "(300 + 550 x mean EXT_SOURCE). The file has no bureau delinquencies, existing debt, KYC or stated-vs-verified "
                        "income, so those fields are neutral. Gender and other protected columns are never read."),
        "dev": _balanced(dev_pool, n_dev, rng), "test": _balanced(test_pool, n_test, rng),
    }
    save_dataset(ds)
    return ds


def save_dataset(ds: dict[str, Any]) -> None:
    (DATASET_DIR / f"{ds['name']}.json").write_text(json.dumps(ds))


def load_dataset(name: str) -> dict[str, Any]:
    p = DATASET_DIR / f"{name}.json"
    if not p.exists():
        if name == "synthetic":
            return build_synthetic()
        raise FileNotFoundError(f"dataset '{name}' not found")
    return json.loads(p.read_text())


def list_datasets() -> list[dict[str, Any]]:
    if not (DATASET_DIR / "synthetic.json").exists():
        build_synthetic()
    out = []
    for p in sorted(DATASET_DIR.glob("*.json")):
        d = json.loads(p.read_text())
        out.append({
            "name": d["name"], "title": d["title"], "synthetic": d["synthetic"], "source": d["source"],
            "description": d["description"],
            "dev": {"n": len(d["dev"]), "defaults": sum(a["label"] for a in d["dev"])},
            "test": {"n": len(d["test"]), "defaults": sum(a["label"] for a in d["test"])},
        })
    return out
