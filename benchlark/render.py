"""Self-contained report. Only the fields displayed below enter the HTML."""

from base64 import b64encode
from hashlib import sha256
from html import escape

_STATUS = {
    "review": ("保留人工复核", "Keep human review"),
    "criteria_met": ("本批符合验收条件", "This batch meets the criteria"),
    "below_target": ("本批未达标", "This batch falls below target"),
}
_FLAGS = {
    "critical": ("关键失败", "Critical failure"),
    "critical_unknown": ("关键项未核查", "Critical check pending"),
    "false_accept": ("误放", "False acceptance"),
    "false_reject": ("误拒", "False rejection"),
    "disagreement": ("裁判分歧", "Grader disagreement"),
    "missing": ("缺失记录", "Missing record"),
    "error": ("执行异常", "Execution error"),
    "unscored": ("未评分", "Unscored"),
    "unreviewed": ("未验收", "Unreviewed"),
}


def _text(value):
    return escape(str(value))


def _tr(zh, en, tag="span"):
    return f'<{tag} data-en="{escape(en)}">{escape(zh)}</{tag}>'


def _pct(value):
    return "—" if value is None else f"{float(value):.1%}"


def _result(value, yes, no):
    if value is None:
        return _tr("未知", "Unknown")
    return _tr(*(yes if value else no))


def _task(row):
    flags = [key for key in _FLAGS if key in row["flags"]]
    labels = "".join(_tr(*_FLAGS[key]) for key in flags) or "—"
    grades = "".join(
        f"<div>{_text(name)} · {_text(score) if score is not None else '—'}</div>"
        for name, score in row["scores"].items()
    )
    grade = _result(row["score"], ("通过", "Pass"), ("失败", "Fail"))
    if grades:
        grade = f"<details><summary>{grade}</summary>{grades}</details>"
    review = _result(row["accepted"], ("通过", "Accepted"), ("拒绝", "Rejected"))
    risk = _result(row["critical"], ("有", "Yes"), ("无", "No"))
    return f"""<tr data-flags="{" ".join(flags)}">
    <td><bdi>{_text(row["id"])}</bdi> <small>· {_text(row["epoch"])}</small></td>
    <td>{grade}</td>
    <td>{review}</td><td>{risk}</td><td>{_pct(row["prediction"])}</td>
    <td class="tags">{labels}</td></tr>"""


def _shortfall(summary: dict) -> str:
    gap = summary.get("grade_shortfall", 0)
    if not gap or not summary["unscored"]:
        return ""
    if gap > summary["unscored"]:
        note = _tr(
            "即使未评分项全部通过，主裁判的整批通过率仍低于目标。",
            "Even if all unscored items pass, the primary grades will fall short of the target.",
        )
    else:
        note = _tr(
            f"若已有评分不变，未评分项中至少还需 {gap:,} 项通过，主裁判的整批通过率才能达标。关键失败仍需单独核查。",
            f"With existing grades fixed, at least {gap:,} more unscored items must pass "
            "to meet the grading target. Check critical failures separately.",
        )
    return f"<p><b>{note}</b></p>"


def render_html(report: dict) -> str:
    """Render static results with optional offline language and filtering controls."""
    s = report["summary"]
    status = report["status"]
    headline = _tr(*_STATUS[status])
    sample = _tr("合成数据", "Synthetic data") if report["synthetic"] else ""
    total = int(s["total"])
    counts = {key: int(value) for key, value in s.items() if isinstance(value, int)}
    lower = _pct(s["acceptance_lower"])
    upper = _pct(s["acceptance_upper"])
    acceptance = lower if not counts["unreviewed"] else f"{lower} – {upper}"
    metrics = [
        (
            ("已评分通过率", "Pass rate among scored tasks"),
            _pct(s["pass_rate"]),
            f"{counts['passed']:,} / {counts['scored']:,}",
        ),
        (
            ("评分覆盖率", "Scoring coverage"),
            _pct(s["coverage"]),
            f"{counts['scored']:,} / {total:,}",
        ),
        (
            ("主裁判整批通过率范围", "Batch pass rate bounds"),
            f"{_pct(s['lower'])} – {_pct(s['upper'])}",
            _tr(f"未评分 {counts['unscored']:,} 项", f"{counts['unscored']:,} unscored"),
        ),
        (
            ("独立验收覆盖率", "Acceptance coverage"),
            _pct((total - counts["unreviewed"]) / total if total else None),
            f"{total - counts['unreviewed']:,} / {total:,}",
        ),
    ]
    cards = "".join(
        f"<div>{_tr(*label)}<strong>{value}</strong><small>{note}</small></div>"
        for label, value, note in metrics
    )
    groups = [
        (
            ("独立验收", "Independent review"),
            [
                ("accepted", "通过", "Accepted"),
                ("rejected", "拒绝", "Rejected"),
                ("unreviewed", "待验收", "Unreviewed"),
            ],
        ),
        (
            ("裁判核对", "Grader checks"),
            [
                ("false_accepts", "主裁判误放", "False accepts"),
                ("false_rejects", "主裁判误拒", "False rejects"),
                ("disagreements", "裁判间分歧", "Grader disagreements"),
            ],
        ),
        (
            ("证据缺口", "Evidence gaps"),
            [
                ("missing", "缺失记录", "Missing records"),
                ("errors", "执行异常", "Execution errors"),
                ("critical_unknown", "关键项未核查", "Critical checks pending"),
            ],
        ),
    ]
    panels = ""
    for label, entries in groups:
        lines = "".join(
            f"<div>{_tr(zh, en)}<b>{counts[key]:,}</b></div>" for key, zh, en in entries
        )
        panels += f"<section><h3>{_tr(*label)}</h3>{lines}</section>"
    brier = "—" if s["brier"] is None else f"{float(s['brier']):.4f}"
    options = "".join(
        f'<option value="{key}" data-en="{en}">{zh}</option>' for key, (zh, en) in _FLAGS.items()
    )
    headings = [
        ("任务 · 轮次", "Task · Epoch"),
        ("主裁判", "Primary grader"),
        ("独立验收", "Acceptance"),
        ("关键失败", "Critical failure"),
        ("预测概率", "Prediction"),
        ("复核标记", "Review flags"),
    ]
    headers = "".join(_tr(*label, tag="th") for label in headings)
    rows = "".join(_task(row) for row in report["rows"])
    sources = "".join(
        f"<dt>{_text(name)}</dt><dd><code>{_text(digest)}</code></dd>"
        for name, digest in sorted(report["sources"].items())
    )
    eee = _tr("已核对", "Checked") if report["eee"] is not None else _tr("未核对", "Not checked")
    script_hash = b64encode(sha256(_SCRIPT.encode()).digest()).decode()
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-{script_hash}'; base-uri 'none'; form-action 'none'">
<title>BenchLark · {_text(report["batch_id"])}</title>
<style>{_STYLE}</style></head><body>
<header><div class="brand">Bench<span>Lark</span></div>
<small>{_tr("批次复核", "Batch review")} / {_text(report["batch_id"])}</small>
<button id="language" type="button" lang="en">English</button></header>
<main>
<section class="hero {status}">
<div class="meta">{sample} {_text(report["scenario"])} · {_text(report["system"])}</div>
<h1>{headline}</h1>
<div class="risk">{_tr("整批独立验收通过率", "Batch acceptance rate")} <b>{acceptance}</b>
 · {_tr("验收目标", "Target")} <b>{_pct(report["threshold"])}</b>
 · {_tr("关键失败", "Critical failures")} <b>{counts["critical"]:,}</b>
 · {_tr("关键项未核查", "Critical checks pending")} <b>{counts["critical_unknown"]:,}</b></div>
<small>{_tr("结论仅适用于本批任务。上线仍需单独审批。", "These findings cover this batch only. Deployment requires separate approval.")}</small>
</section>
<h2>{_tr("评分与覆盖范围", "Scores and coverage")}</h2>
<div class="cards">{cards}</div>
{_shortfall(s)}
<p>{_tr("两组范围分别依据主裁判评分和独立验收。假设各自已有判定正确，未知项全部失败得到下界，全部通过得到上界。范围不能预测下一批表现。", "Bounds use primary grades and independent acceptance separately. Assuming known decisions are correct, the bounds count all unknowns as failures or as passes. They do not predict the next batch.")}</p>
<div class="panels">{panels}</div>
<p>{_tr("主裁判", "Primary grader")} <b>{_text(report["scorer"])}</b> ·
{_tr("与验收配对数", "Grades paired with acceptance")} <b>{counts["paired"]:,}</b> ·
{_tr("误放和误拒以独立验收为准。", "False accepts and rejects use independent acceptance as the reference.")}
<br>Brier <b>{brier}</b> · {_tr("预测与验收配对数", "Prediction and acceptance pairs")} <b>{counts["prediction_pairs"]:,}</b>
 · {_tr("分数越低越好，缺少配对时显示破折号。", "Lower is better. A dash indicates no pairs.")}</p>
<h2>{_tr("逐项复核", "Task review")}</h2>
<div class="tools"><label>{_tr("任务编号", "Task ID")} <input id="query" type="search" autocomplete="off"></label>
<label>{_tr("复核标记", "Review flag")} <select id="filter"><option value="" data-en="All">全部</option>{options}</select></label>
<output aria-live="polite"><b id="matches">{len(report["rows"])}</b> / {len(report["rows"])}</output></div>
<p>{_tr("展开主裁判结果，查看各裁判的评分。筛选只影响表格。", "Expand a primary grade to see each grader’s score. Filters affect only the table.")}</p>
<div class="scroll" tabindex="0"><table><thead><tr>{headers}</tr></thead><tbody>{rows}</tbody></table></div>
<p id="empty" hidden>{_tr("没有匹配的任务，请调整筛选条件。", "No matching tasks. Try changing the filters.")}</p>
<details class="sources"><summary>{_tr("证据来源与文件摘要", "Evidence sources and file digests")} · SHA-256</summary>
<p>BenchLark {_text(report.get("version", ""))} · Every Eval Ever · {eee}</p>
<dl><dt>Run ID</dt><dd>{_text(report.get("run_id", "—"))}</dd>
<dt>Eval ID</dt><dd>{_text(report.get("eval_id", "—"))}</dd>{sources}</dl></details>
</main><script>{_SCRIPT}</script></body></html>"""


_SCRIPT = """
const lang = document.querySelector('#language');
const query = document.querySelector('#query');
const filter = document.querySelector('#filter');
const rows = [...document.querySelectorAll('tbody tr')];
lang.addEventListener('click', () => {
  const english = document.documentElement.lang !== 'en';
  document.documentElement.lang = english ? 'en' : 'zh-CN';
  lang.textContent = english ? '简体中文' : 'English';
  lang.lang = english ? 'zh-CN' : 'en';
  document.querySelectorAll('[data-en]').forEach(el => {
    if (!el.dataset.zh) el.dataset.zh = el.textContent;
    el.textContent = english ? el.dataset.en : el.dataset.zh;
  });
});
function update() {
  let count = 0;
  const term = query.value.trim().toLowerCase();
  for (const row of rows) {
    const id = row.querySelector('bdi').textContent.toLowerCase();
    const flags = row.dataset.flags.split(' ');
    row.hidden = !id.includes(term) || (filter.value !== '' && !flags.includes(filter.value));
    if (!row.hidden) count++;
  }
  document.querySelector('#matches').textContent = count;
  document.querySelector('#empty').hidden = count !== 0;
}
query.addEventListener('input', update);
filter.addEventListener('change', update);
update();
"""


_STYLE = """
*{box-sizing:border-box}
body{margin:0;color:#102d48;background:white;font:15px/1.6 system-ui,"Microsoft YaHei",sans-serif;
  font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
header,main{max-width:1120px;margin:auto;padding:0 4%}
header,.tools,.panels section div{display:flex;gap:14px;align-items:center}
header{min-height:76px;border-bottom:1px solid #dbe6eb}
.brand{font-size:24px;font-weight:800;letter-spacing:-1px}
.brand span,summary,h3,.meta{color:#007664}
button,input,select{background:white;border:1px solid #b8ced2;color:inherit;
  font:inherit;border-radius:8px;padding:6px 12px;min-height:40px;max-width:100%}
button,output,.panels b{margin-left:auto}
button,select,summary{cursor:pointer}
button:hover,tbody tr:hover{background:#ecf9f5}
:focus-visible{outline:3px solid #007664;outline-offset:2px}
small,p{font-size:14px;color:#506475}
.hero{padding:24px 28px;margin:24px 0;background:#eef8f6;border-left:5px solid #007664;border-radius:8px}
.below_target{border-color:#b44028;background:#fff5f1}
.review{border-color:#c18224;background:#fffaef}
.meta{font-weight:600}
.meta span,.tags span{display:inline-block;color:#88430b;background:#fff2d4;
  padding:2px 8px;margin:2px 6px 2px 0;border-radius:5px;font-size:13px}
h1{font-size:clamp(28px,4vw,40px);line-height:1.2;margin:12px 0;letter-spacing:-.5px}
.risk{margin:8px 0}
h2{font-size:21px;margin:28px 0 14px}
h3{font-size:16px;margin:0 0 8px}
.cards,.panels{display:grid;gap:12px;grid-template-columns:repeat(4,minmax(0,1fr))}
.cards div,.panels section,.sources{border:1px solid #dbe6eb;border-radius:12px;padding:16px}
strong{display:block;font-size:clamp(19px,2vw,26px);letter-spacing:-.6px}
.panels{grid-template-columns:repeat(3,minmax(0,1fr))}
.panels section div{padding:4px 0}
.tools{flex-wrap:wrap}
.tools label{font-size:14px}
.scroll{overflow:auto;max-height:65vh;border:1px solid #dbe6eb;border-radius:10px}
table{border-collapse:collapse;width:100%;min-width:710px;font-size:14px}
td,th{text-align:left;padding:12px;border-bottom:1px solid #dbe6eb;vertical-align:top}
th{position:sticky;top:0;background:#f0f6f8;white-space:nowrap}
td:first-child,.tags{width:22%}
td details div{font-size:13px;margin-top:5px}
.sources{margin:30px 0 60px}
dt{margin-top:10px;font-weight:600}
dd{margin:0;color:#506475}
@media(max-width:900px){.cards{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:670px){
  .hero{padding:16px}.panels{grid-template-columns:1fr}
  .cards div{padding:10px;font-size:13px}.cards strong{font-size:18px}
  header{flex-wrap:wrap;gap:4px;padding-block:12px}header small{order:3;width:100%}
  .tools label,.tools input,.tools select{display:block;width:100%}
  .scroll{max-height:70vh}td:first-child{position:sticky;left:0;background:white;width:115px}
  th:first-child{left:0;z-index:2}}
@media print{button,.tools{display:none}.scroll{overflow:visible;max-height:none}
  table{min-width:0;font-size:10px}tr,section{break-inside:avoid}th{position:static}}
"""
