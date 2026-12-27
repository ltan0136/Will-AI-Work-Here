"""Generate the worked example in the README with no model calls."""

import json
from pathlib import Path


def write_example(folder: Path) -> None:
    header = {"run_id": "demo-run", "eval_id": "doc-changes"}
    tasks = [{"id": f"document-{i:04}"} for i in range(1, 1001)]
    plan = {
        "schema_version": 1,
        "batch_id": "documents-1000",
        "synthetic": True,
        "scenario": "document-change-check",
        "system": "mockllm/illustration",
        **header,
        "threshold": 0.95,
        "scorer": "change_check",
        "tasks": tasks,
    }
    samples = []
    for i, task in enumerate(tasks):
        score = "C" if i < 882 else "I"
        scores = {"change_check": {"value": score}} if i < 900 else {}
        samples.append({**task, "epoch": 1, "scores": scores})
    log = {"eval": {**header, "model": plan["system"]}, "samples": samples}
    folder.mkdir()
    for name, data in [("plan.json", plan), ("inspect.json", log)]:
        (folder / name).write_text(
            json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
    # 算例没有独立验收记录。不可用主裁判的结论回填。
    (folder / "acceptance.csv").write_text(
        "run_id,eval_id,id,epoch,accepted,critical\n", encoding="utf-8", newline="\n"
    )


def transfer_plan(folder: Path, predictions: list[float | None]) -> None:
    """Build uniquely named planned cases, with no results in this step."""
    folder.mkdir()
    plan = {
        "schema_version": 1,
        "batch_id": folder.name,
        "run_id": f"run-{folder.name}",
        "eval_id": "change-check",
        "scenario": "document-change-check",
        "system": "mockllm/illustration",
        "scorer": "changed",
        "synthetic": True,
        "threshold": 0.95,
        "tasks": [{"id": f"{folder.name}-{i}", "prediction": p} for i, p in enumerate(predictions)],
    }
    (folder / "plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")


def transfer_labels(folder: Path, results: list[str]) -> None:
    """The mock primary grader always passes, regardless of independent labels."""
    plan = json.loads((folder / "plan.json").read_bytes())
    header = {"run_id": plan["run_id"], "eval_id": plan["eval_id"], "model": plan["system"]}
    rows = ["run_id,eval_id,id,epoch,accepted,critical"]
    samples = []
    for task, label in zip(plan["tasks"], results, strict=True):
        samples.append({"id": task["id"], "epoch": 1, "scores": {"changed": {"value": "C"}}})
        rows.append(f"{header['run_id']},{header['eval_id']},{task['id']},1,{label}")
    with (folder / "inspect.json").open("x", encoding="utf-8") as stream:
        json.dump({"eval": header, "samples": samples}, stream, indent=2)
    with (folder / "acceptance.csv").open("x", encoding="utf-8") as stream:
        stream.write("\n".join(rows) + "\n")
