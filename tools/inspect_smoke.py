"""Run an optional offline integration check from the project root.

Requires Python 3.12, inspect-ai 0.3.298 and every-eval-ever 0.3.0.
The two synthetic answers exercise the data path. The only
provider is Inspect's local mockllm. EEE 0.3.0 needs a provider identity
handler for it, registered only while running the official converter.
"""

import csv
import hashlib
import json
import logging
import shutil
import sys
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
INSTALL = 'python -m pip install "inspect-ai==0.3.298" "every-eval-ever[inspect]==0.3.0"'


def save_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def make_batch(work):
    try:
        from every_eval_ever.cli import main as convert
        from every_eval_ever.converters.inspect.utils import (
            MODEL_HANDLER_MAP,
            ModelPathHandler,
        )
        from every_eval_ever.eval_types import ModelInfo
        from inspect_ai import Task
        from inspect_ai import eval as run_eval
        from inspect_ai.dataset import json_dataset
        from inspect_ai.model import ModelOutput, get_model
        from inspect_ai.scorer import exact
        from inspect_ai.solver import generate
    except ImportError as exc:
        raise SystemExit(f"{exc}\nInstall optional dependencies with {INSTALL}") from exc

    tasks = [
        {"id": "case-01", "input": "Compute 2 + 3.", "target": "5"},
        {"id": "case-02", "input": "Compute 2 + 4.", "target": "6"},
    ]
    save_json(work / "tasks.json", tasks)
    batch = work / "batch"
    batch.mkdir()
    task = Task(
        name="benchlark_check",
        dataset=json_dataset("tasks.json"),
        solver=generate(),
        scorer=exact(),
    )
    model = get_model(
        "mockllm/benchlark",
        custom_outputs=[ModelOutput.from_content(model="benchlark", content="5") for _ in tasks],
    )
    # 将 Inspect 的样本库和缓存放在临时目录中。
    with (
        patch("inspect_ai._util.appdirs.user_data_path", return_value=work / "state"),
        patch("inspect_ai._util.appdirs.user_cache_path", return_value=work / "cache"),
    ):
        (log,) = run_eval(task, model=model, log_format="json", log_dir="logs", display="none")
    if log.status != "success":
        raise RuntimeError(str(log.error))
    inspect_file = batch / "inspect.json"
    (original,) = (work / "logs").glob("*.json")
    shutil.copyfile(original, inspect_file)
    spec = json.loads(inspect_file.read_text(encoding="utf-8"))["eval"]

    class MockIdentity(ModelPathHandler):
        def handle(self):
            if self.model_path != "mockllm/benchlark":
                raise ValueError(self.model_path)
            return ModelInfo(name=self.model_path, id=self.model_path, developer="BenchLark")

    with patch.dict(MODEL_HANDLER_MAP, {"mockllm": MockIdentity}):
        status = convert(
            [
                "convert",
                "inspect",
                "--log_path",
                "batch/inspect.json",
                "--output_dir",
                "data",
                "--source_organization_name",
                "BenchLark",
                "--evaluator_relationship",
                "first_party",
            ]
        )
    if status:
        raise RuntimeError(f"EEE conversion exited with status {status}")
    (aggregate,) = (work / "data").rglob("*.json")
    metadata = json.loads(aggregate.read_text(encoding="utf-8"))
    detail = metadata["detailed_evaluation_results"]
    (rows,) = (work / "data").rglob("*_samples.jsonl")
    if (
        detail["hash_algorithm"] != "sha256"
        or detail["checksum"] != hashlib.sha256(rows.read_bytes()).hexdigest()
    ):
        raise ValueError("EEE row checksum mismatch")
    shutil.copyfile(rows, batch / "samples.jsonl")
    plan = {
        "schema_version": 1,
        "batch_id": "smoke",
        "scenario": "arithmetic",
        "run_id": spec["run_id"],
        "eval_id": spec["eval_id"],
        "system": spec["model"],
        "scorer": "exact",
        "threshold": 0.95,
        "synthetic": True,
        "tasks": [{"id": task["id"]} for task in tasks],
        "eee": {
            "model_id": metadata["model_info"]["id"],
            "evaluation_id": metadata["evaluation_id"],
        },
    }
    save_json(batch / "plan.json", plan)
    with (batch / "acceptance.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["run_id", "eval_id", "id", "epoch", "accepted", "critical"])
        for sample, accepted in zip(tasks, (1, 0), strict=True):
            writer.writerow([spec["run_id"], spec["eval_id"], sample["id"], 1, accepted, 0])
    return batch


def main():
    sys.path.insert(0, str(ROOT))
    with TemporaryDirectory(prefix="benchlark-") as tmp, chdir(tmp):
        try:
            batch = make_batch(Path(tmp))
        finally:
            # 先释放 Inspect 的日志句柄，确保 Windows 可以清理临时目录。
            logging.shutdown()
        from benchlark.audit import review

        result = review(batch)
        if result["summary"]["pass_rate"] != 0.5 or result["eee"]["matched_rows"] != 2:
            raise AssertionError("Expected pass_rate=0.5 and matched_rows=2")
    print("PASS  Inspect / EEE / BenchLark  (2 matched rows, 1 of 2 passed)")


if __name__ == "__main__":
    main()
