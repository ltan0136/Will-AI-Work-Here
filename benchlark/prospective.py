"""Freeze a routing proposal on plans alone and evaluate it after independent review."""

import argparse
import csv
import hashlib
import json
from decimal import Decimal
from itertools import groupby
from math import ceil
from pathlib import Path

from .audit import review
from .plan import read_plan


def _required(threshold: float, count: int) -> int:
    return ceil(Decimal(str(threshold)) * count)


def learn_cutoff(rows: list[dict], threshold: float, minimum: int) -> dict | None:
    """Largest eligible prefix by prediction. Never split a confidence tie."""
    scored = [r for r in rows if r["prediction"] is not None]
    scored.sort(key=lambda r: -r["prediction"])
    best = None
    count = accepted = 0
    for prediction, tied in groupby(scored, key=lambda r: r["prediction"]):
        for row in tied:
            if row["accepted"] is None or row["critical"] is not False:
                return best
            count += 1
            accepted += row["accepted"]
        if count >= minimum and accepted >= _required(threshold, count):
            best = {"cutoff": prediction, "count": count, "accepted": accepted}
    return best


def freeze(history: Path, target: Path, *, budget: int, minimum: int = 20) -> dict:
    """No target log, score or acceptance record is read during this phase."""
    if type(budget) is not int or budget < 0 or type(minimum) is not int or minimum < 1:
        raise ValueError("budget must be nonnegative and minimum must be positive")
    prior = review(history)
    source = target / "plan.json"
    raw = source.read_bytes()
    plan = read_plan(source)
    if source.read_bytes() != raw:
        raise ValueError("plan changed during freeze")
    for key in ("scenario", "system", "scorer", "threshold", "synthetic"):
        if prior[key] != getattr(plan, key):
            raise ValueError(f"batch mismatch: {key}")
    if plan.batch_id == prior["batch_id"] or plan.run_id == prior["run_id"]:
        raise ValueError("use distinct batches and runs")
    historical_ids = {str(r["id"]) for r in prior["rows"]}
    if any(str(identifier) in historical_ids for identifier, _ in plan.tasks):
        raise ValueError("task IDs must be disjoint across batches, even across epochs")
    rule = learn_cutoff(prior["rows"], plan.threshold, minimum)
    routes = []
    for (identifier, epoch), prediction in plan.tasks.items():
        eligible = rule is not None and prediction is not None and prediction >= rule["cutoff"]
        routes.append(
            {
                "id": identifier,
                "epoch": epoch,
                "prediction": prediction,
                "route": "automatic" if eligible else "human",
            }
        )
    needed = sum(row["route"] == "human" for row in routes)
    return {
        "format": "benchlark/prospective-v1",
        "history": prior["batch_id"],
        "history_sources": prior["sources"],
        "target": plan.batch_id,
        "target_plan_sha256": hashlib.sha256(raw).hexdigest(),
        "synthetic": plan.synthetic,
        "threshold": plan.threshold,
        "minimum": minimum,
        "budget": budget,
        "rule": rule,
        "routes": routes,
        "reviews_needed": needed,
        "unfunded_reviews": max(0, needed - budget),
    }


def _assess(rows: list[dict], threshold: float) -> dict:
    n = len(rows)
    accepted = sum(row["accepted"] is True for row in rows)
    pending = sum(row["accepted"] is None for row in rows)
    critical = sum(row["critical"] is True for row in rows)
    unchecked = sum(row["critical"] is None for row in rows)
    required = _required(threshold, n)
    if not n:
        status = "abstain"
    elif critical or accepted + pending < required:
        status = "failed"
    elif pending or unchecked:
        status = "inconclusive"
    else:
        status = "met"
    return {
        "status": status,
        "count": n,
        "accepted": accepted,
        "required": required,
        "pending": pending,
        "critical": critical,
        "unchecked": unchecked,
        "lower": accepted / n if n else None,
        "upper": (accepted + pending) / n if n else None,
    }


def reveal(history: Path, target: Path, frozen: dict) -> dict:
    """Reproduce the locked assignments before loading any new outcome."""
    if not isinstance(frozen, dict) or not {"budget", "minimum"} <= frozen.keys():
        raise ValueError("invalid frozen proposal")
    rebuilt = freeze(history, target, budget=frozen["budget"], minimum=frozen["minimum"])
    if json.dumps(rebuilt, sort_keys=True) != json.dumps(frozen, sort_keys=True):
        raise ValueError("frozen proposal, historical evidence or target plan changed")
    observed = review(target)
    if observed["sources"]["plan.json"] != frozen["target_plan_sha256"]:
        raise ValueError("target plan changed during reveal")
    lookup = {(r["id"], r["epoch"]): r for r in observed["rows"]}
    automatic = [lookup[r["id"], r["epoch"]] for r in frozen["routes"] if r["route"] == "automatic"]
    assessment = _assess(automatic, frozen["threshold"])
    exceptions = [
        {"id": r["id"], "epoch": r["epoch"], "accepted": r["accepted"], "critical": r["critical"]}
        for r in automatic
        if r["accepted"] is not True or r["critical"] is not False
    ]
    return {
        **frozen,
        "target_sources": observed["sources"],
        "automatic": assessment,
        "coverage": len(automatic) / len(lookup),
        "exceptions": exceptions,
        "all_tasks": _assess(observed["rows"], frozen["threshold"]),
        "original_batch_status": observed["status"],
        "decision": "over_budget" if frozen["unfunded_reviews"] else assessment["status"],
    }


def _save(path: Path, data: dict) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def demo(folder: Path) -> dict:
    from .demo import transfer_labels, transfer_plan

    folder.mkdir(parents=True)
    prior, target = folder / "prior", folder / "next"
    transfer_plan(prior, [0.9] * 20 + [0.5] * 4)
    transfer_labels(prior, ["1,0"] * 20 + ["0,0"] * 4)
    transfer_plan(target, [0.99, 0.95, 0.9, 0.5, None])
    _save(folder / "frozen.json", freeze(prior, target, budget=2))
    transfer_labels(target, ["0,1", "1,0", "1,0", "0,0", "1,0"])
    report = reveal(prior, target, json.loads((folder / "frozen.json").read_bytes()))
    _save(folder / "report.json", report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    example = commands.add_parser("demo")
    example.add_argument("--out", required=True, type=Path)
    prepare = commands.add_parser("freeze")
    prepare.add_argument("--budget", type=int, required=True, help="available review slots")
    prepare.add_argument("--minimum", type=int, default=20, help="minimum historical rows")
    prepare.add_argument("--out", required=True, type=Path)
    score = commands.add_parser("reveal")
    score.add_argument("--frozen", required=True, type=Path)
    for cmd in (prepare, score):
        cmd.add_argument("history", type=Path)
        cmd.add_argument("target", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "demo":
            print(json.dumps(demo(args.out), indent=2, ensure_ascii=False, allow_nan=False))
        elif args.action == "freeze":
            data = freeze(args.history, args.target, budget=args.budget, minimum=args.minimum)
            _save(args.out, data)
            print(
                f"{data['reviews_needed']} reviews needed, {data['unfunded_reviews']} over budget"
            )
        else:
            data = reveal(args.history, args.target, json.loads(args.frozen.read_bytes()))
            print(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
