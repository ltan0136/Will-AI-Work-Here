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
