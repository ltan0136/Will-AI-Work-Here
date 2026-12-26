"""Offline command-line entry point."""

import argparse
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import __version__
from .audit import review
from .demo import write_example
from .render import render_html


def _run(args: argparse.Namespace) -> int:
    target = args.out
    if target is None:
        base = Path("reports") / args.action
        target = base
        index = 1
        while target.exists() or target.is_symlink():
            index += 1
            target = base.with_name(f"{base.name}-{index}")
    if target.exists() or target.is_symlink():
        raise ValueError(f"output already exists: {target}. Choose a fresh --out directory")
    target.parent.mkdir(parents=True, exist_ok=True)

    # 先在同一文件系统生成完整结果，校验失败不留下半份报告。
    with TemporaryDirectory(dir=target.parent) as tmp:
        folder = Path(tmp) / "result"
        folder.mkdir()
        if args.action == "demo":
            source = folder / "inputs"
            write_example(source)
        else:
            source = args.directory
        report = review(source)
        payload = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        (folder / "report.json").write_text(payload + "\n", encoding="utf-8", newline="\n")
        (folder / "report.html").write_text(render_html(report), encoding="utf-8", newline="\n")
        folder.rename(target)

    s = report["summary"]
    print(
        f"{report['status']} | {s['passed']} passed | "
        f"{s['scored']}/{s['total']} scored | {s['critical']} critical failures | "
        f"{s['critical_unknown']} critical checks pending"
    )
    print(f"Batch bounds from primary grades: {s['lower']:.1%} to {s['upper']:.1%}")
    print(target / "report.html")
    print(target / "report.json")
    return int(args.require_pass and report["status"] != "criteria_met")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="benchlark", description="Review AI evaluation evidence offline"
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="action", required=True)
    demo = sub.add_parser("demo", help="reproduce the 1,000-document README example")
    batch = sub.add_parser("review", help="audit a single local evaluation batch")
    batch.add_argument(
        "directory", type=Path, help="folder containing plan.json, inspect.json and acceptance.csv"
    )
    for cmd in (demo, batch):
        cmd.add_argument(
            "--out", type=Path, help="new output directory (default: a fresh folder under reports/)"
        )
        cmd.add_argument(
            "--require-pass",
            action="store_true",
            help="return 1 unless this batch meets the criteria",
        )
    args = parser.parse_args(argv)
    try:
        return _run(args)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
