"""End-to-end checks of batch identity, missing evidence and decisions."""

import hashlib
import json
import shutil
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from benchlark.audit import review
from benchlark.cli import main
from benchlark.demo import write_example

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
HEADER = "run_id,eval_id,id,epoch,accepted,critical\n"


class BatchTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.batch = self.root / "batch"
        shutil.copytree(EXAMPLES / "retail", self.batch)

    def write(self, name, data):
        text = data if isinstance(data, str) else json.dumps(data)
        (self.batch / name).write_text(text, encoding="utf-8")

    def read(self, name):
        return json.loads((self.batch / name).read_text(encoding="utf-8"))

    def complete(self):
        plan = self.read("plan.json")
        plan["tasks"] = [{"id": "test", "prediction": 0.0}]
        self.write("plan.json", plan)
        log = self.read("inspect.json")
        log["samples"] = [{"id": "test", "epoch": 1, "scores": {"final_state": {"value": "C"}}}]
        self.write("inspect.json", log)
        self.write("acceptance.csv", HEADER + "retail-run,orders,test,1,1,0\n")

    def test_document_discrepancy(self):
        report = review(EXAMPLES / "documents")
        self.assertEqual(report["status"], "below_target")
        self.assertEqual(report["eee"]["matched_rows"], 3)
        self.assertEqual(report["summary"]["pass_rate"], 1)
        self.assertEqual(report["summary"]["accepted"], 2)
        self.assertEqual(report["rows"][0]["flags"], ["false_accept", "critical"])

    def test_order_epoch_missing_and_abstentions(self):
        result = review(self.batch)
        rows = result["rows"]
        self.assertEqual([r["score"] for r in rows], [0, 1, 1, None, None, None])
        self.assertEqual(rows[0]["flags"], ["disagreement", "false_reject"])
        self.assertEqual(rows[3]["flags"], ["unscored"])
        self.assertIn("error", rows[4]["flags"])
        self.assertIn("missing", rows[5]["flags"])
        summary = result["summary"]
        self.assertEqual(summary["total"], 6)
        self.assertEqual(summary["paired"], 3)
        self.assertEqual(summary["prediction_pairs"], 4)
        self.assertAlmostEqual(summary["brier"], (0.01 + 0.01 + 0.64 + 0.09) / 4)
        self.assertEqual(summary["critical_unknown"], 2)
        self.assertEqual(summary["disagreements"], 2)
        self.assertEqual(summary["false_accepts"], 1)
        self.assertEqual(summary["false_rejects"], 1)

    def test_zero_scores_are_unknown(self):
        log = self.read("inspect.json")
        self.write("inspect.json", {**log, "samples": []})
        self.write("acceptance.csv", HEADER)
        report = review(self.batch)
        s = report["summary"]
        self.assertIsNone(s["pass_rate"])
        self.assertIsNone(s["brier"])
        self.assertEqual([s["lower"], s["upper"]], [0.0, 1.0])
        self.assertEqual(report["status"], "review")

    def test_rejects_invalid_plans(self):
        valid = self.read("plan.json")
        for changes in (
            {"tasks": []},
            {"threshold": 95},
            {"threshold": True},
            {"threshold": float("nan")},
            {"schema_version": True},
            {"tasks": [{"id": 4}, {"id": "4"}]},
            {"tasks": [{"id": True}]},
            {"tasks": [{"id": "x", "epoch": 0}]},
            {"tasks": [{"id": "x", "prediction": 98}]},
            {"scorer": "unknown"},
            {"eee": None},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.write("plan.json", {**valid, **changes})
                review(self.batch)

    def test_rejects_ambiguous_acceptance(self):
        row = "retail-run,orders,return-01,1,1,0\n"
        for text in (
            row + row,
            row.replace("orders", "old"),
            row.replace("retail-run", "other"),
            row.replace("return-01", "missing"),
            row.replace("1,1,0", "1,1,1"),
            row.replace("1,1,0", "1,yes,"),
            row.strip() + ",extra",
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.write("acceptance.csv", HEADER + text)
                review(self.batch)

    def test_missing_or_mismatched_eee_evidence_stops_review(self):
        plan = self.read("plan.json")
        self.write("plan.json", {**plan, "eee": {"model_id": "m", "evaluation_id": "e"}})
        with self.assertRaisesRegex(ValueError, "both"):
            review(self.batch)
        self.write(
            "samples.jsonl", (EXAMPLES / "documents" / "samples.jsonl").read_text(encoding="utf-8")
        )
        with self.assertRaisesRegex(ValueError, "match"):
            review(self.batch)
        self.write("plan.json", plan)
        with self.assertRaisesRegex(ValueError, "both"):
            review(self.batch)

    def test_unplanned_records_are_not_silently_discarded(self):
        log = self.read("inspect.json")
        log["samples"][0]["id"] = "wrong"
        self.write("inspect.json", log)
        with self.assertRaisesRegex(ValueError, "unplanned"):
            review(self.batch)

    def test_critical_failure_overrides_a_low_threshold(self):
        plan = self.read("plan.json")
        self.write("plan.json", {**plan, "threshold": 0.1})
        self.assertEqual(review(self.batch)["status"], "below_target")

    def test_coverage_disagreement_and_decision(self):
        self.complete()
        result = review(self.batch)
        self.assertEqual(result["status"], "criteria_met")
        self.assertEqual(result["summary"]["brier"], 1.0)
        self.write("acceptance.csv", HEADER + "retail-run,orders,test,1,1,\n")
        self.assertEqual(review(self.batch)["status"], "review")
        self.complete()
        log = self.read("inspect.json")
        log["samples"][0]["scores"]["second"] = {"value": 0}
        self.write("inspect.json", log)
        self.assertEqual(review(self.batch)["status"], "review")
        self.write("acceptance.csv", HEADER + "retail-run,orders,test,1,0,0\n")
        self.assertEqual(review(self.batch)["status"], "below_target")

    def test_source_digest_and_minimal_projection(self):
        log = self.read("inspect.json")
        log["samples"][0]["input"] = "not-for-export"
        self.write("inspect.json", log)
        report = review(self.batch)
        self.assertNotIn("not-for-export", json.dumps(report))
        expected = hashlib.sha256((self.batch / "inspect.json").read_bytes()).hexdigest()
        self.assertEqual(report["sources"]["inspect.json"], expected)
        self.assertEqual(review(self.batch), report)

    def test_cli_fails_closed_without_overwriting(self):
        output = self.root / "out"
        args = ["review", str(self.batch), "--out", str(output), "--require-pass"]
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(main(args), 1)
            result = (output / "report.json").read_bytes()
            self.assertEqual(json.loads(result)["status"], "below_target")
            with self.assertRaises(SystemExit) as error:
                main(args)
            self.assertEqual(error.exception.code, 2)
            self.assertEqual((output / "report.json").read_bytes(), result)
            self.write("acceptance.csv", "bad")
            with self.assertRaises(SystemExit):
                main(["review", str(self.batch), "--out", str(self.root / "bad")])
            self.assertFalse((self.root / "bad").exists())
            self.complete()
            self.assertEqual(
                main(["review", str(self.batch), "--out", str(self.root / "ok"), "--require-pass"]),
                0,
            )

    def test_demo_reproduces_readme_and_replays_identically(self):
        output = self.root / "demo"
        with redirect_stdout(StringIO()):
            self.assertEqual(main(["demo", "--out", str(output)]), 0)
        report = json.loads((output / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report, review(output / "inputs"))
        self.assertEqual(report["status"], "review")
        summary = report["summary"]
        self.assertEqual([summary[k] for k in ("total", "scored", "passed")], [1000, 900, 882])
        self.assertEqual((summary["lower"], summary["upper"]), (0.882, 0.982))
        self.assertEqual(summary["pass_rate"], 0.98)
        self.assertEqual(summary["grade_shortfall"], 68)
        self.assertIn("68 more", (output / "report.html").read_text(encoding="utf-8"))

    def test_decimal_threshold_at_exact_boundary(self):
        demo = self.root / "mini"
        write_example(demo)
        plan = json.loads((demo / "plan.json").read_text(encoding="utf-8"))
        plan["threshold"] = 0.07
        (demo / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
        self.assertEqual(review(demo)["summary"]["required_passes"], 70)
