# Review a local evaluation

Give each batch its own directory. BenchLark reads UTF-8 files without changing them.
The unit of analysis is one planned **sample ID and epoch**. Two epochs of the same
task contribute two attempts. Scores and reviews join by key, regardless of file order.

## Define the denominator in `plan.json`

This example declares two attempts, one selected scorer and a 95% target.

```json
{
  "schema_version": 1,
  "batch_id": "check-01",
  "scenario": "Arithmetic",
  "system": "mockllm/benchlark",
  "run_id": "run-01",
  "eval_id": "eval-01",
  "scorer": "exact",
  "threshold": 0.95,
  "synthetic": true,
  "tasks": [
    {"id": "case-01", "epoch": 1, "prediction": 0.9},
    {"id": "case-02", "epoch": 1}
  ]
}
```

Use a nonempty list of unique tasks. Each ID is a string or integer. Epochs start at
1 and default to 1 in the plan. Avoid mixing `7` and `"7"` for the same epoch because
CSV and EEE represent both as text. An optional prediction is the probability of
independent acceptance, from 0 to 1. Archive predictions before reviewing outcomes.
The software checks identifiers and cannot verify when predictions were made.

## Supply `inspect.json`

Use an [Inspect JSON log](https://inspect.aisi.org.uk/eval-logs.html). Convert binary
`.eval` files externally with `inspect log convert run.eval --to json --output-dir logs`.
This reduced illustration shows only fields the reader needs.

```json
{
  "status": "success",
  "eval": {"model": "mockllm/benchlark", "run_id": "run-01", "eval_id": "eval-01"},
  "samples": [
    {"id": "case-01", "epoch": 1, "scores": {"exact": {"value": "C"}}},
    {"id": "case-02", "epoch": 1, "scores": {"exact": {"value": "I"}}}
  ]
}
```

The three header values must match the plan exactly. A reduced fixture may omit
`status`. A declared status other than `success`, a top-level error or an invalidated
log stops the review. Each sample requires an explicit positive integer epoch.
Duplicate fields, duplicate attempts and unplanned observations are rejected.

Every [scorer](https://inspect.aisi.org.uk/scorers.html) must use binary values.
`"C"`, `true` and numeric 1 pass. `"I"`, `false` and numeric 0 fail. Other labels,
numeric strings, partial credit and structured scores are rejected. Missing samples,
absent scorers and absent or null values remain unknown. A sample-level error
object invalidates every score on that attempt. The plan retains its denominator.

## Add independent decisions in `acceptance.csv`

```csv
run_id,eval_id,id,epoch,accepted,critical
run-01,eval-01,case-01,1,1,0
run-01,eval-01,case-02,1,0,
```

Keep the header in this order. The last two fields use 1 for yes, 0 for no and
an empty field for unknown. A critical failure requires an explicit rejection.
Missing rows leave both decisions unknown. Only reviewed predictions enter the
Brier score. Independent review and the accuracy of the labels remain your responsibility.

## Optionally cross-check Every Eval Ever

Use the [EEE Inspect converter](https://github.com/evaleval/every_eval_ever/tree/main/every_eval_ever/converters/inspect)
on a full log and copy its `*_samples.jsonl` into the batch as `samples.jsonl`.
Add an `eee` object to the plan with the exact `model_id` and `evaluation_id`
from the corresponding export. Use both the file and object together.

```json
{"eee": {"model_id": "mockllm/benchlark", "evaluation_id": "benchlark_check/mockllm_mockllm_benchlark/1798318294.0"}}
```

The EEE converter can use a timestamp in its identifier. Keep the original
Inspect `eval_id` separate. The reader checks the following EEE 0.3.0 subset.

- One evaluation, model and evaluation name per JSONL file. IDs and
  `metadata.epoch` are strings. Each scorer uses one result ID such as
  `exact:mean` or `judge:accuracy`. The
  [Inspect native mapping](https://github.com/UKGovernmentBEIS/inspect_ai/blob/main/src/inspect_ai/log/_formats/_eee_mapping.py)
  uses a slash instead. Mixing both conventions is rejected.
- Each known Inspect score across **all** scorers must appear exactly once.
  The selected scorer must have at least one known score. Numeric
  `evaluation.score` must equal 0 or 1, agree with boolean `evaluation.is_correct`
  and match Inspect. Error rows must agree on error state and remain unscored.
- `matched_rows` counts known scores of the selected scorer. `matched_scores`
  counts all verified scores. `inspect_rows` and `unknown_rows` cover observed
  attempts only. The batch summary also includes tasks absent from Inspect.

This is a read-only consistency check. It cannot establish that two exports came
from the same execution. It does not validate transcripts, aggregate metrics,
checksums in companion files or the complete EEE schema. Keep source logs private
if they contain prompts, model responses or other sensitive data.
