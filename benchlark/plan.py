"""Read a predeclared evaluation population and separate acceptance decisions."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path

Key = tuple[str | int, int]
Decision = tuple[bool | None, bool | None]


@dataclass(frozen=True)
class Plan:
    batch_id: str
    system: str
    scenario: str
    run_id: str
    eval_id: str
    scorer: str
    threshold: float
    synthetic: bool
    tasks: dict[Key, float | None]
    eee: dict[str, str] | None


def _unique_pairs(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError(f"duplicate plan field {name!r}")
        result[name] = value
    return result


def _probability(value, name: str) -> float:
    if type(value) not in (int, float) or not 0 <= value <= 1:
        raise ValueError(f"{name} must be a fraction in [0, 1]")
    return float(value)


def _text(value) -> bool:
    return isinstance(value, str) and bool(value) and value.strip() == value and value.isprintable()


def read_plan(path: Path) -> Plan:
    data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_pairs)
    labels = ("batch_id", "scenario", "system", "run_id", "eval_id", "scorer")
    required = {"schema_version", "tasks", "threshold", "synthetic", *labels}
    if not isinstance(data, dict) or set(data) - {"eee"} != required:
        raise ValueError(f"plan.json requires {sorted(required)} and optionally eee")
    eee = data.get("eee")
    if "eee" in data and (
        not isinstance(eee, dict)
        or set(eee) != {"model_id", "evaluation_id"}
        or not all(_text(value) for value in eee.values())
    ):
        raise ValueError("eee requires model_id and evaluation_id")
    if type(data["schema_version"]) is not int or data["schema_version"] != 1:
        raise ValueError("unsupported plan schema_version")
    if type(data["synthetic"]) is not bool:
        raise ValueError("synthetic must be true or false")
    for name in labels:
        if not _text(data[name]):
            raise ValueError(f"invalid plan field {name}")
    if not isinstance(data["tasks"], list) or not data["tasks"]:
        raise ValueError("a nonempty tasks list must define the denominator")

    tasks = {}
    seen = set()
    for index, item in enumerate(data["tasks"]):
        if not isinstance(item, dict) or set(item) - {"id", "epoch", "prediction"}:
            raise ValueError(f"unexpected fields at tasks[{index}]")
        identifier, epoch = item.get("id"), item.get("epoch", 1)
        if type(identifier) is not int and not _text(identifier):
            raise ValueError(f"invalid id at tasks[{index}]")
        if type(epoch) is not int or epoch < 1:
            raise ValueError(f"invalid epoch at tasks[{index}]")
        # CSV 以文本表示编号，拒绝整数 1 和字符串 "1" 在同一轮碰撞。
        external_key = str(identifier), epoch
        if external_key in seen:
            raise ValueError(f"duplicate or ambiguous task {external_key!r}")
        seen.add(external_key)
        p = item.get("prediction")
        tasks[identifier, epoch] = None if p is None else _probability(p, "prediction")

    return Plan(
        **{name: data[name] for name in labels},
        synthetic=data["synthetic"],
        threshold=_probability(data["threshold"], "threshold"),
        tasks=tasks,
        eee=eee,
    )


def read_acceptance(path: Path, plan: Plan) -> dict[Key, Decision]:
    """Missing reviews and missing critical checks remain separate unknowns."""
    columns = ["run_id", "eval_id", "id", "epoch", "accepted", "critical"]
    lookup = {(str(k[0]), str(k[1])): k for k in plan.tasks}
    decisions: dict[Key, Decision] = {}
    values = {"0": False, "1": True, "": None}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, strict=True)
        if next(reader, None) != columns:
            raise ValueError(f"acceptance.csv header must be {','.join(columns)}")
        for row in reader:
            where = f"acceptance.csv line {reader.line_num}"
            if len(row) != len(columns):
                raise ValueError(f"{where} has the wrong number of columns")
            run_id, eval_id, identifier, epoch, accepted, critical = row
            if (run_id, eval_id) != (plan.run_id, plan.eval_id):
                raise ValueError(f"{where} belongs to another run or evaluation")
            key = lookup.get((identifier, epoch))
            if key is None or key in decisions:
                raise ValueError(f"{where} has an unknown or duplicate task")
            if accepted not in values or critical not in values:
                raise ValueError(f"{where} expects 0, 1 or an empty field")
            if critical == "1" and accepted != "0":
                raise ValueError(f"{where} must reject a critical failure")
            decisions[key] = values[accepted], values[critical]
    return decisions
