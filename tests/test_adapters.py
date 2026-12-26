"""Focused tests of the supported input projections."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from benchlark.adapters import check_eee, read_inspect


def sample(identifier=7, epoch=1, value="C", **extra):
    return {"id": identifier, "epoch": epoch, "scores": {"exact": {"value": value}}, **extra}


def instance(identifier="7", epoch="1", value=1, **extra):
    return {
        "schema_version": "0.3.0",
        "evaluation_id": "task/mock_model/123.0",
        "model_id": "mock/model",
        "evaluation_name": "task",
        "evaluation_result_id": "exact:mean",
        "sample_id": identifier,
        "metadata": {"epoch": epoch},
        "evaluation": {"score": float(value), "is_correct": bool(value)},
        **extra,
    }


class AdapterTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "input"

    def inspect(self, *samples, **extra):
        self.path.write_text(json.dumps({"samples": samples, **extra}), encoding="utf-8")
        return read_inspect(self.path)

    def check(self, source, *rows, **options):
        self.path.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
        return check_eee(self.path, source, "exact", **options)

    def test_missing_scores_errors_and_disagreements(self):
        first = sample()
        first["scores"]["peer"] = {"value": False}
        source = self.inspect(
            first,
            sample(epoch=2, value="I"),
            sample("7", value=True),
            sample(8, scores=None),
            sample(9, error={}),
            sample(10, value=None),
        )
        self.assertEqual(source[7, 1]["scores"], {"exact": 1, "peer": 0})
        self.assertEqual(source[7, 2]["scores"], {"exact": 0})
        self.assertEqual(source["7", 1]["scores"], {"exact": 1})
        self.assertEqual(source[8, 1], {"scores": {}, "error": False})
        self.assertEqual(source[9, 1], {"scores": {"exact": None}, "error": True})
        self.assertIsNone(source[10, 1]["scores"]["exact"])
        with self.assertRaisesRegex(ValueError, "collide"):
            self.check(source, instance())

    def test_header_bindings_and_failed_runs(self):
        header = {"model": "m", "eval_id": "e", "run_id": "r"}
        self.inspect(sample(), eval=header, status="success")
        read_inspect(self.path, expected_model="m", expected_eval_id="e", expected_run_id="r")
        for field in header:
            with self.assertRaisesRegex(ValueError, field):
                read_inspect(self.path, **{"expected_" + field: "wrong"})
        self.inspect(sample())
        with self.assertRaisesRegex(ValueError, "run_id"):
            read_inspect(self.path, expected_run_id="r")
        for fault in (
            {"status": "cancelled"},
            {"status": "error"},
            {"error": {}},
            {"invalidated": True},
        ):
            with self.assertRaises(ValueError):
                self.inspect(sample(), **fault)

    def test_invalid_samples_and_duplicate_fields(self):
        for item in (
            sample(True),
            sample(" "),
            sample(epoch=True),
            sample(epoch=0),
            sample(epoch=1.0),
            sample(scores=[]),
            sample(error=False),
            {},
        ):
            with self.assertRaises(ValueError):
                self.inspect(item)
        for value in ("P", "N", "1", 0.5, 100, [0], {}, float("nan")):
            with self.assertRaises(ValueError):
                self.inspect(sample(value=value))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.inspect(sample(), sample())
        self.path.write_text('{"samples": [], "samples": []}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            read_inspect(self.path)

    def test_every_eval_ever_all_scores_and_denominators(self):
        first = sample()
        first["scores"]["peer"] = {"value": 0}
        source = self.inspect(first, sample(epoch=2, value=0.0), sample(8, scores=None))
        rows = [
            instance(epoch="2", value=0),
            instance(),
            instance(value=0, evaluation_result_id="peer:accuracy"),
        ]
        report = self.check(
            source,
            *rows,
            expected_model_id="mock/model",
            expected_evaluation_id="task/mock_model/123.0",
        )
        self.assertEqual(report["matched_scores"], 3)
        self.assertEqual(report["matched_rows"], 2)
        self.assertEqual(report["unknown_rows"], 1)
        for omitted in range(3):
            with self.assertRaisesRegex(ValueError, "denominator"):
                self.check(source, *rows[:omitted], *rows[omitted + 1 :])
        for field in ("expected_model_id", "expected_evaluation_id", "expected_eval_id"):
            with self.assertRaises(ValueError):
                self.check(source, *rows, **{field: "wrong"})

    def test_inspect_native_mapping(self):
        source = self.inspect(sample())
        row = instance(evaluation_result_id="exact/accuracy")
        self.check(source, row, expected_eval_id="123.0")
        with self.assertRaises(ValueError):
            self.check(source, row, expected_eval_id="123")

    def test_conflicts_and_unsupported_formats(self):
        source = self.inspect(sample())
        for row in (
            {},
            instance(value=0),
            instance(value=100),
            instance(identifier=7),
            instance(epoch=1),
            instance(epoch="2"),
            instance(error="timeout"),
            instance(evaluation_result_id="exact:stderr"),
            instance(schema_version="0.2.0"),
            instance(evaluation={"score": 1, "is_correct": False}),
            instance(evaluation={"score": True, "is_correct": True}),
        ):
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.check(source, row)
        for extra in (
            instance(),
            instance(model_id="m"),
            instance(evaluation_id="e"),
            instance(evaluation_result_id="exact:accuracy"),
        ):
            with self.assertRaises(ValueError):
                self.check(source, instance(), extra)

    def test_error_rows_never_contribute(self):
        source = self.inspect(sample(), sample(8, error={"message": "timeout"}))
        report = self.check(source, instance(), instance("8", error="timeout"))
        self.assertEqual(report["matched_rows"], 1)
        self.assertEqual(report["error_rows"], 1)
        with self.assertRaises(ValueError):
            self.check(source, instance(), instance("8"))
