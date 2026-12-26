# How BenchLark reaches a decision

[中文说明](../README.md) · [English overview](../README.en.md) · [Input formats](formats.md)

## What runs today

A reviewer can reproduce one batch from local files. The pipeline reads the
plan first so that rows absent from a log cannot quietly disappear from the
denominator. Each output includes the selected grader, batch identity, task
and epoch keys, normalized judgments, independent decisions, review flags
and SHA-256 digests of the inputs.

| Step | Implementation | Boundary |
| --- | --- | --- |
| Define work and acceptance | [plan.py](../benchlark/plan.py) | Separate CSV decisions, fixed task population and one evaluation per batch |
| Import scores | [adapters.py](../benchlark/adapters.py) | Inspect JSON with binary grades and optional Every Eval Ever 0.3.0 instance records |
| Reconcile evidence | [audit.py](../benchlark/audit.py) | Pair on task ID and epoch, flag discrepancies, compute bounds and check for changed files |
| Inspect the outcome | [render.py](../benchlark/render.py) and [cli.py](../benchlark/cli.py) | Standalone bilingual HTML and machine-readable JSON |

The core runs without network access or model inference. It processes a batch
in memory. Keep raw data under `local-data/` or outside the checkout. Reports
omit raw prompts, completions, error traces and reviewer notes. They still
contain identifiers and decisions. Review them before sharing.

## Read a report

Use the [retail fixture](../examples/retail) to inspect the joins. It includes
five task IDs and six planned attempts. The log intentionally changes the row
order. The two epochs of `return-01` have different outcomes from the primary
grader. Both belong to the same underlying task.

| Attempt | What the fixture tests |
| --- | --- |
| return-01, epoch 1 | The primary grader rejects an independently accepted result. The second grader disagrees. |
| return-01, epoch 2 | Both graders and the independent decision agree. |
| cancel-02 | The primary grader passes a cancellation. Communication fails review and the independent decision marks a critical failure. |
| tracking-03 | Another grader scored the task. The selected primary grade is unknown. |
| address-04 | The execution error contributes no grade. |
| exchange-05 | The attempt appears only in the plan. It stays in the denominator. |

The [document fixture](../examples/documents) includes a reduced EEE export.
Every primary grade is 1. Independent review marks a critical failure on
`amount`. This exercises disagreement with an external decision. The reader
does not infer an amount error from raw documents. The example files are
minimal synthetic projections for the reader, not complete source logs for a
third-party converter.

## Metrics and decision order

For N planned attempts, S known primary scores and P primary passes, the scored
pass rate is P/S and coverage is S/N. When S is zero the pass rate is null.
The batch bounds are P/N and (P + N − S)/N. The same calculation runs separately
on independent decisions. Bounds assume that existing labels hold. They do
not express sampling uncertainty or predict the next batch.

For threshold t, the required pass count is the ceiling of t × N.
The grade shortfall counts the additional primary passes needed to reach that
number. Check the upper bound to see whether missing grades could close the gap.
False acceptances and rejections compare only known pairs. The Brier score
averages squared prediction errors over attempts with both a prediction and
an independent acceptance decision. The report shows each denominator.
Repeated epochs contribute attempts, not independent evidence for statistical inference.

| First applicable rule | Status |
| --- | --- |
| Any confirmed critical failure, or even accepting every remaining unknown cannot meet the independent target | `below_target` |
| Missing independent decisions, unchecked critical outcomes, unscored primary attempts or disagreements between graders | `review` |
| Complete evidence, no critical failure, consistent graders and the independent target met | `criteria_met` |

A complete independent assessment can disagree with a grader. Those discrepancies
remain visible even when the batch threshold is met. The status applies only to
the declared batch. It cannot authorize deployment, attest to reviewer independence
or prove that predictions were locked before evaluation.

A successful report returns 0 by default. Add `--require-pass` to return 1 for
`review` and `below_target` while retaining the report. Invalid evidence or a
conflicting output path returns 2. A replay uses the same inputs and a new folder.

```sh
python -m benchlark demo --out reports/original
python -m benchlark review reports/original/inputs --out reports/replay
```

## Optional converter integration check

For an end-to-end check in an isolated Python 3.12 environment, install the
two optional packages and run the script from the repository root.

```sh
python -m pip install "inspect-ai==0.3.298" "every-eval-ever[inspect]==0.3.0"
python tools/inspect_smoke.py
```

The [script](../tools/inspect_smoke.py) runs Inspect with its local mock model,
registers a temporary model identity for the mock provider in the EEE converter,
then invokes the converter. It verifies the instance file checksum, pairs the
export with the original log and checks two synthetic acceptance decisions.
Expect two matched scores and one pass. Generated inputs live in a temporary
directory. This checks the conversion path without an external model or API key.

## Next evidence needed

The larger study in the README still needs representative task sets,
independent rubrics, blinded assessment, a prospective split and a controlled
comparison. The current tool does not train a predictor, adjudicate arbitrary
model output, run a production service or schedule daily evaluations.
