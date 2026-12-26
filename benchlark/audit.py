"""Join evidence by planned task and epoch, retaining missing observations."""

from __future__ import annotations

import hashlib
from collections import Counter
from decimal import Decimal
from math import ceil
from pathlib import Path

from . import __version__
from .adapters import check_eee, read_inspect
from .plan import Plan, read_acceptance, read_plan


def _rows(plan: Plan, observed: dict, decisions: dict) -> list[dict]:
    extras = observed.keys() - plan.tasks.keys()
    if extras:
        raise ValueError(f"Inspect log has {len(extras)} unplanned sample(s)")
    graders = {name for sample in observed.values() for name in sample["scores"]}
    if graders and plan.scorer not in graders:
        raise ValueError("the primary scorer is absent from all scored records")
    rows = []
    for key, prediction in plan.tasks.items():
        sample = observed.get(key)
        flags = []
        if sample is None:
            flags.append("missing")
        elif sample["error"]:
            flags.append("error")
        scores = sample["scores"] if sample is not None else {}
        score = None if flags else scores.get(plan.scorer)
        accepted, critical = decisions.get(key, (None, None))

        if score is None:
            flags.append("unscored")
        if len(set(scores.values()) - {None}) > 1:
            flags.append("disagreement")
        if accepted is None:
            flags.append("unreviewed")
        elif score == 1 and not accepted:
            flags.append("false_accept")
        elif score == 0 and accepted:
            flags.append("false_reject")
        if critical is None:
            flags.append("critical_unknown")
        elif critical:
            flags.append("critical")

        rows.append(
            {
                "id": key[0],
                "epoch": key[1],
                "prediction": prediction,
                "scores": scores,
                "score": score,
                "accepted": accepted,
                "critical": critical,
                "flags": flags,
            }
        )
    return rows


def summarize(rows: list[dict]) -> dict:
    n = len(rows)
    if not n:
        raise ValueError("no planned tasks")
    counts = Counter(flag for row in rows for flag in row["flags"])
    passed = sum(row["score"] == 1 for row in rows)
    scored = n - counts["unscored"]
    accepted = sum(row["accepted"] is True for row in rows)
    errors = [
        (row["prediction"] - row["accepted"]) ** 2
        for row in rows
        if row["prediction"] is not None and row["accepted"] is not None
    ]
    return {
        "total": n,
        "scored": scored,
        "passed": passed,
        "unscored": n - scored,
        "coverage": scored / n,
        "pass_rate": passed / scored if scored else None,
        "lower": passed / n,
        "upper": (passed + n - scored) / n,
        "accepted": accepted,
        "rejected": n - accepted - counts["unreviewed"],
        "unreviewed": counts["unreviewed"],
        "critical": counts["critical"],
        "critical_unknown": counts["critical_unknown"],
        "acceptance_lower": accepted / n,
        "acceptance_upper": (accepted + counts["unreviewed"]) / n,
        "paired": sum(r["score"] is not None and r["accepted"] is not None for r in rows),
        "false_accepts": counts["false_accept"],
        "false_rejects": counts["false_reject"],
        "disagreements": counts["disagreement"],
        "missing": counts["missing"],
        "errors": counts["error"],
        "brier": sum(errors) / len(errors) if errors else None,
        "prediction_pairs": len(errors),
    }


def _status(summary: dict) -> str:
    # 主裁判分数不能替代独立验收，缺少关键检查时不自动判通过。
    if (
        summary["critical"]
        or summary["accepted"] + summary["unreviewed"] < summary["required_passes"]
    ):
        return "below_target"
    if any(summary[k] for k in ("unreviewed", "critical_unknown", "unscored", "disagreements")):
        return "review"
    return "criteria_met"


def _fingerprints(paths: list[Path]) -> dict[str, str]:
    hashes = {}
    for path in paths:
        with path.open("rb") as stream:
            hashes[path.name] = hashlib.file_digest(stream, "sha256").hexdigest()
    return hashes


def review(directory: Path) -> dict:
    """Review one evaluation. Never discard a planned task or join on row order."""
    directory = Path(directory)
    plan_file, log, acceptance, eee = (
        directory / name
        for name in ("plan.json", "inspect.json", "acceptance.csv", "samples.jsonl")
    )
    inputs = [plan_file, log, acceptance]
    if eee.exists():
        inputs.append(eee)
    sources = _fingerprints(inputs)
    plan = read_plan(plan_file)
    observed = read_inspect(
        log,
        expected_model=plan.system,
        expected_run_id=plan.run_id,
        expected_eval_id=plan.eval_id,
    )
    decisions = read_acceptance(acceptance, plan)
    rows = _rows(plan, observed, decisions)
    summary = summarize(rows)
    # 避免 0.07 × 100 一类浮点运算把所需的 7 份向上取整为 8 份。
    summary["required_passes"] = ceil(Decimal(str(plan.threshold)) * len(rows))
    summary["grade_shortfall"] = max(0, summary["required_passes"] - summary["passed"])
    exchange = None
    if (eee in inputs) != (plan.eee is not None):
        raise ValueError("provide both plan.eee and samples.jsonl, or neither")
    if plan.eee:
        exchange = check_eee(
            eee,
            observed,
            plan.scorer,
            expected_model_id=plan.eee["model_id"],
            expected_evaluation_id=plan.eee["evaluation_id"],
        )
    if sources != _fingerprints(inputs) or eee.exists() != (eee in inputs):
        raise ValueError("input changed during review")
    return {
        "schema_version": 1,
        "version": __version__,
        "batch_id": plan.batch_id,
        "scenario": plan.scenario,
        "system": plan.system,
        "run_id": plan.run_id,
        "eval_id": plan.eval_id,
        "scorer": plan.scorer,
        "threshold": plan.threshold,
        "synthetic": plan.synthetic,
        "status": _status(summary),
        "summary": summary,
        "rows": rows,
        "sources": sources,
        "eee": exchange,
    }
