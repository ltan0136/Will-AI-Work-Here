"""Checks for the bilingual, standalone batch report."""

import base64
import hashlib
import re
import unittest
from html import escape

from benchlark.render import render_html


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.report = {
            "schema_version": 1,
            "batch_id": "batch-001",
            "scenario": "retail",
            "system": "candidate",
            "scorer": "primary",
            "threshold": 0.95,
            "synthetic": True,
            "status": "review",
            "summary": {
                "total": 1,
                "scored": 0,
                "passed": 0,
                "unscored": 1,
                "coverage": 0.0,
                "pass_rate": None,
                "lower": 0.0,
                "upper": 1.0,
                "accepted": 0,
                "rejected": 0,
                "unreviewed": 1,
                "critical": 0,
                "critical_unknown": 1,
                "false_accepts": 0,
                "false_rejects": 0,
                "disagreements": 0,
                "missing": 1,
                "errors": 0,
                "brier": None,
                "prediction_pairs": 0,
                "acceptance_lower": 0,
                "acceptance_upper": 1,
                "paired": 0,
            },
            "rows": [
                {
                    "id": "task-01",
                    "epoch": 1,
                    "scores": {"primary": None},
                    "score": None,
                    "accepted": None,
                    "critical": None,
                    "prediction": None,
                    "flags": ["unscored", "missing", "unreviewed", "critical_unknown"],
                }
            ],
            "sources": {"input.json": "a" * 64},
            "eee": None,
        }

    def test_unknowns_and_traceability(self):
        page = render_html(self.report)
        for value in (
            "保留人工复核",
            "Keep human review",
            "Synthetic data",
            "0.0% – 100.0%",
            "<strong>—</strong>",
            "0 / 1",
            "task-01",
            "input.json",
            "a" * 64,
            'id="language"',
            'id="query"',
            'id="filter"',
            'value="unreviewed"',
        ):
            self.assertIn(value, page)
        self.assertNotIn("None", page)

    def test_results_and_filters(self):
        self.report.update(status="below_target", synthetic=False)
        self.report["summary"].update(
            scored=1,
            passed=1,
            unscored=0,
            unreviewed=0,
            rejected=1,
            critical=1,
            critical_unknown=0,
            coverage=1,
            pass_rate=1,
            lower=1,
            upper=1,
            false_accepts=1,
            disagreements=1,
            brier=0.0625,
            prediction_pairs=1,
            missing=0,
            acceptance_upper=0,
            paired=1,
        )
        self.report["rows"][0].update(
            score=1,
            accepted=False,
            critical=True,
            prediction=0.25,
            scores={"primary": 1, "secondary": 0},
            flags=["false_accept", "critical", "disagreement"],
        )
        page = render_html(self.report)
        self.assertNotIn("Synthetic data", page)
        for value in (
            "本批未达标",
            "secondary · 0",
            "0.0625",
            "25.0%",
            "100.0% – 100.0%",
            'data-flags="critical false_accept disagreement"',
        ):
            self.assertIn(value, page)

    def test_untrusted_fields_are_text_and_scripts_are_static(self):
        payload = '"></title><script>alert(1)</script><img onerror="bad">'
        self.report.update(batch_id=payload, system=payload, scenario=payload, scorer=payload)
        self.report["rows"][0].update(id=payload, scores={payload: 0}, log="private-output")
        self.report["rows"][0]["flags"].append(payload)
        self.report.update(sources={payload: payload}, eee={"raw": "private-output"})
        page = render_html(self.report)
        self.assertIn(escape(payload), page)
        self.assertNotIn(payload, page)
        self.assertNotIn("private-output", page)
        self.assertNotRegex(page, r"<(?:img|link|iframe)\b|\bsrc=")
        scripts = re.findall(r"<script>(.*?)</script>", page, re.DOTALL)
        self.assertEqual(len(scripts), 1)
        digest = base64.b64encode(hashlib.sha256(scripts[0].encode()).digest()).decode()
        self.assertIn(f"script-src 'sha256-{digest}'", page)
        self.assertNotIn("innerHTML", scripts[0])
        self.assertNotIn("alert(1)", scripts[0])
