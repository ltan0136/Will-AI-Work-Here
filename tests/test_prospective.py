import json
import tempfile
import unittest
from pathlib import Path

from benchlark.prospective import demo, freeze, learn_cutoff, reveal


def batch(folder, prefix, values, outcomes=None):
    folder.mkdir(exist_ok=True)
    labels = {"run_id": prefix, "eval_id": "quotes"}
    tasks = [{"id": f"{prefix}{i}", "prediction": p} for i, p in enumerate(values)]
    plan = {
        **labels,
        "schema_version": 1,
        "system": "demo",
        "scenario": "pricing",
        "scorer": "grade",
        "synthetic": True,
        "threshold": 0.95,
        "tasks": tasks,
        "batch_id": prefix,
    }
    (folder / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    if outcomes is None:
        return
    samples = [{"id": t["id"], "epoch": 1, "scores": {"grade": {"value": "C"}}} for t in tasks]
    log = {"eval": {**labels, "model": "demo"}, "samples": samples[::-1]}
    (folder / "inspect.json").write_text(json.dumps(log), encoding="utf-8")
    lines = ["run_id,eval_id,id,epoch,accepted,critical"]
    for i, result in enumerate(outcomes):
        lines.append(f"{prefix},quotes,{prefix}{i},1,{result}")
    (folder / "acceptance.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


class ProspectiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.old, self.new = Path(tmp.name) / "old", Path(tmp.name) / "next"
        batch(self.old, "a", [0.98, 0.9, 0.4], ["1,0", "1,0", "0,0"])
        self.values = [0.99, 0.9, 0.8, None]
        batch(self.new, "b", self.values)

    def test_blind_freeze_then_distribution_shift(self):
        frozen = freeze(self.old, self.new, budget=2, minimum=2)
        self.assertEqual(frozen["rule"]["cutoff"], 0.9)
        self.assertEqual(frozen["reviews_needed"], 2)
        batch(self.new, "b", self.values, ["0,1", "1,0", "1,0", "1,0"])
        self.assertEqual(frozen, freeze(self.old, self.new, budget=2, minimum=2))
        result = reveal(self.old, self.new, frozen)
        self.assertEqual(result["decision"], "failed")
        self.assertEqual(result["automatic"]["critical"], 1)
        self.assertEqual(result["exceptions"][0]["id"], "b0")
        self.assertEqual(result["coverage"], 0.5)

    def test_pending_and_budget_overflow_are_not_success(self):
        batch(self.new, "b", self.values, ["1,0"])
        for budget, decision in ((2, "inconclusive"), (1, "over_budget")):
            report = reveal(
                self.old, self.new, freeze(self.old, self.new, budget=budget, minimum=2)
            )
            self.assertEqual(report["decision"], decision)
            self.assertEqual(report["automatic"]["lower"], 0.5)
            self.assertEqual(report["automatic"]["upper"], 1)
        all_human = reveal(self.old, self.new, freeze(self.old, self.new, budget=4))
        self.assertEqual(all_human["decision"], "abstain")
        self.assertIsNone(all_human["automatic"]["lower"])

    def test_reject_changed_evidence_or_route(self):
        frozen = freeze(self.old, self.new, budget=4, minimum=2)
        frozen["routes"][0]["route"] = "human"
        with self.assertRaisesRegex(ValueError, "changed"):
            reveal(self.old, self.new, frozen)
        frozen = freeze(self.old, self.new, budget=4, minimum=2)
        batch(self.old, "a", [0.98, 0.9, 0.4], ["1,0", "1,0", "1,0"])
        with self.assertRaisesRegex(ValueError, "changed"):
            reveal(self.old, self.new, frozen)

    def test_cross_batch_overlap_rejected(self):
        p = self.new / "plan.json"
        data = json.loads(p.read_bytes())
        data["tasks"][0].update(id="a0", epoch=2)
        p.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "disjoint"):
            freeze(self.old, self.new, budget=4)

    def test_review_slots_do_not_determine_acceptance(self):
        locked = freeze(self.old, self.new, budget=2, minimum=2)
        batch(self.new, "b", self.values, ["1,0", "1,0", "0,1", "1,0"])
        result = reveal(self.old, self.new, locked)
        self.assertEqual(result["decision"], "met")
        self.assertEqual(result["all_tasks"]["status"], "failed")
        self.assertEqual(result["exceptions"], [])

    def test_example_freezes_before_revealing_and_preserves_evidence(self):
        folder = self.new.parent / "demo"
        report = demo(folder)
        self.assertEqual(report["decision"], "failed")
        self.assertEqual(report["rule"]["count"], 20)
        self.assertEqual(report["reviews_needed"], 2)
        self.assertEqual(report["coverage"], 0.6)
        self.assertEqual(report["exceptions"][0]["id"], "next-0")
        self.assertEqual(report, json.loads((folder / "report.json").read_bytes()))
        with self.assertRaises(FileExistsError):
            demo(folder)

    def test_plan_change_and_incompatible_settings(self):
        frozen = freeze(self.old, self.new, budget=2, minimum=2)
        batch(self.new, "b", [0.95, 0.9, 0.8, None])
        with self.assertRaisesRegex(ValueError, "changed"):
            reveal(self.old, self.new, frozen)
        p = self.new / "plan.json"
        data = json.loads(p.read_bytes())
        data["threshold"] = 0.9
        p.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "threshold"):
            freeze(self.old, self.new, budget=2)

    def test_never_split_ties_or_use_unknown_critical_status(self):
        row = {"prediction": 0.99, "accepted": True, "critical": False}
        for other in (dict(row, accepted=False), dict(row, critical=None)):
            self.assertIsNone(learn_cutoff([row, other], 0.95, 1))
