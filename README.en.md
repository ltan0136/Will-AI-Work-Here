<p align="center"><a href="README.md">简体中文</a> · <strong>English</strong></p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/benchlark-wordmark-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/benchlark-wordmark.svg">
    <img src="assets/benchlark-wordmark.svg" width="364" alt="BenchLark — a skylark peering through a magnifying glass above the wordmark">
  </picture>
</p>

<h1 align="center">Will AI Work Here?</h1>

<p align="center"><strong>Can today’s AI evaluations predict performance on the next batch of real tasks?</strong></p>

Will AI Work Here? studies whether AI evaluations predict real work. Which system should a team choose? When should a person review the output? Which changes invalidate a recommendation? **BenchLark** is the project's offline tool for comparing evaluation scores with independent acceptance decisions, one task at a time.

> **v0.1.0 · Runnable offline**
>
> Review binary grades and independent decisions or test a routing proposal on a later batch. All included examples are synthetic. The 100 base cases and 600 runs below are planned. No comparative results from real models are available yet.

## Quick start

[Download the source](https://github.com/ltan0136/Will-AI-Work-Here/archive/refs/heads/main.zip), unzip it and run these commands at the repository root with Python 3.11 or newer. The core uses only the standard library and needs no account, network or model key.

```sh
python -m benchlark demo
python -m benchlark review examples/retail --out reports/retail
python -m benchlark review examples/documents --out reports/documents
python -m unittest discover -v
```

Each review prints its output paths. Open `report.html` in a browser, select English, search by task ID or filter false acceptances and disagreements. The adjacent `report.json` contains individual results, denominators and input digests. Choose a fresh output directory to preserve earlier evidence. Omit `--out` to let BenchLark choose one.

| Report | What to check |
| --- | --- |
| 1,000 documents | Open `reports/demo/report.html` on the first run. The scored pass rate is 98% with 100 unknown outcomes. At least 68 more must pass to reach 95% across the batch if existing grades stand. |
| [Retail support](examples/retail) | Filter by grader disagreement. Of 6 planned attempts, 1 is missing, 1 failed to execute and 1 lacks a primary score. Epochs distinguish repeats. |
| [Document checks](examples/documents) | The primary grader passes all 3 items. Independent review records a critical failure on `amount`. Matching EEE scores alone cannot establish acceptance. |

**Use your own data**　Copy an example into `local-data/` and prepare the plan, Inspect JSON and independent acceptance CSV using the [input specification](docs/formats.md). Optionally include an Every Eval Ever instance export. See [scope, decision rules and integration checks](docs/review.md).

[Goals](#goals) · [Example report](#example-report) · [Architecture](#architecture) · [Evaluation protocol](#evaluation-protocol) · [Technology choices](#technology-choices) · [First study](#first-study) · [Roadmap](#roadmap) · [Contributing](#contributing)

## Test a review policy on the next batch

Operations sets an acceptance target and review budget, evaluators propose assignments from past data and an independent team checks the next batch. This offline exercise takes no release action.

```sh
python -m benchlark.prospective demo --out reports/transfer
python -m benchlark.prospective freeze reports/transfer/prior reports/transfer/next --budget 2 --out reports/reproduction.json
python -m benchlark.prospective reveal reports/transfer/prior reports/transfer/next --frozen reports/reproduction.json
```

The synthetic demo writes the proposal before generating new outcomes. All 20 historical tasks predicted at 0.9 or above passed. The rule proposes automation for three new tasks and sends two to people. The primary grader accepts all five. Independent review finds a critical error on `next-0`, the highest prediction at 0.99. See `exceptions` in `reports/transfer/report.json`.

- For a study, record each task's `prediction` in advance. Match scenario, system, scorer, threshold and synthetic flag. Use distinct batches, runs and task IDs. Archive the output of `freeze` before collecting new outcomes. It reads historical evidence and only the new `plan.json`.
- Keep the widest high-prediction prefix with complete acceptance decisions and critical checks, zero critical failures and sufficient acceptance. Ties stay together. The default minimum is 20 historical rows. Missing predictions or no eligible cutoff require human review. Excess demand above `--budget` stays visible and never expands automation.
- Supply logs and independent labels for the next batch, then run `reveal` to reproduce the proposal. The `decision` concerns the automatic subset and review budget. See `all_tasks` for all original outcomes. Missing labels or critical checks prevent a pass. Review slots exclude the cost of independent validation. Digests detect changed files but cannot attest timing. Archive the original proposal separately. Historical thresholds give no guarantee on future tasks.

## Goals

An AI system tops a public benchmark. How much work can it complete with your team's documents, tools and acceptance criteria? Which outputs can you use without review? If you switch models next month, how much of today's evidence will still apply?

We aim to build **shared infrastructure for evaluating AI, identifying the limits of its capabilities and validating findings over time**. By connecting public tests, internal tasks and actual delivery outcomes, teams can choose a system and check how reliable the evidence behind that choice is.

Our long-term goal is an **AI capability map** that teams can explore in both directions.

- **From work to systems.** Given a task type, error tolerance, time limit and cost budget, compare suitable systems, identify steps that need human review and flag gaps in the evidence.
- **From systems to limits.** Examine how the same system performs across languages, tools, task difficulty and levels of supervision. Find counterexamples that overturn a conclusion.
- **From outcomes back to evaluations.** Revisit the benchmarks and scoring methods used to select a system. Check whether they helped predict which outputs people later accepted.

| Who | Decision | Planned output |
| --- | --- | --- |
| Application teams and business owners | What can we delegate to AI? What must we review? | Recommendations by scenario, risks, review hours and cost per accepted deliverable |
| Model and agent developers | What improved after an upgrade? What broke? | Paired comparisons on the same tasks, failure traces, affected conclusions and a list of follow-up tests |
| Researchers and independent evaluators | Which tests predict performance on new tasks? | Auditable experiment records, grader errors, predictions on held-out tasks and counterexamples |

The scope spans foundation models, applications with tools, single agents, multi-agent systems, human–AI teams and embodied systems. Each domain defines what counts as completed work. Domains can share evidence and validation methods while retaining their own metrics and constraints.

## Example report

**Suppose a team wants AI to check what changed between document versions.** The team requires at least 95% accuracy across the entire batch and no missed critical changes. Of 1,000 documents, 900 received scores. Of those, 882 passed and 18 failed. The other 100 have no usable result.

| Measure | Result | Interpretation |
| --- | --- | --- |
| Pass rate among scored documents | 882 / 900 = **98%** | Covers only the documents that received a score. |
| Scoring coverage | 900 / 1,000 = **90%** | One in ten outcomes remains unknown. |
| Possible accuracy across the batch | **88.2%–98.2%** | Assuming the existing judgments are correct, the bounds treat all unknowns as failures or all as successes. |
| Missed critical changes | **Unknown** | This requires independent labels. Overall accuracy cannot answer the question. |

**Keep human review in place.** If the current judgments stand, at least 68 of the unscored documents must be confirmed correct to reach 950 correct results. Even then, the team must separately check for missed critical changes. The range describes how missing results affect this batch. It does not predict accuracy on the next batch.

A report should give the recommendation, the evidence behind it, the work left unassessed and the next check that would resolve the most uncertainty.

## Architecture

### Three ways to use the platform

1. **Public evaluation catalog.** Researchers publish task descriptions, system configurations, reproduction steps, results and known counterexamples. Readers can check whether two scores are directly comparable.
2. **Internal evaluation workspace.** Teams use their own samples and acceptance criteria locally to compare work by people alone, AI alone and people working with AI.
3. **Continuous validation service.** Track changes in versions, use cases and actual acceptance outcomes. Flag recommendations that still hold, need review or should be withdrawn.

### From tasks to recommendations

```mermaid
flowchart TD
    A["Public benchmarks"] --> D["Define task scope and acceptance criteria"]
    B["Internal tasks"] --> D
    C["System versions and resource budgets"] --> D
    D --> E["Lock predictions, review policy and test set"]
    E --> F["Run tasks or import held-out records"]
    F --> G["Independent scoring and human review"]
    F --> H["Delivery outcomes and follow-up feedback"]
    G --> I["Check evidence, denominators and comparability"]
    H --> I
    I --> J{"Does the evidence support a recommendation?"}
    J -->|Yes| K["Publish findings for the specific use case"]
    J -->|No| L["Keep human review and list evidence gaps"]
    K --> M["Track versions, rules and actual performance"]
    M -->|Review needed| N["Recalculate, rescore or rerun"]
    L -->|Gaps filled| I
    N --> D
```

Historical records can guide study design. To test predictive performance, teams must lock predictions before seeing the outcomes they will use to validate them. If the only available inputs are aggregate scores, the platform should limit the conclusions it draws.

### Components and responsibilities

| Component | Inputs and responsibilities | Outputs others can verify |
| --- | --- | --- |
| Task and scenario catalog | Define target users, task families, sampling rules, allowed actions, critical failures and the acceptance window. | Versioned task descriptions and terms of data use |
| System configuration and execution | Fix the model, prompts, tools, knowledge base, memory, runtime, retry policy and budget. | System snapshots, per-run logs, artifacts and resource usage |
| Independent acceptance and meta-evaluation | Use programmatic checks, domain experts or later observations to assess outcomes. Evaluate the graders themselves. | Item-level decisions, false acceptances and rejections, disagreements and adjudication records |
| Evidence and comparability | Align measurement units, whether higher or lower is better, denominators, data splits and scorer versions. | Reasons why results support direct comparison, paired analysis only or neither |
| Capability limits and prediction | Test predictions separately on later periods, new task families and new organizations. | Success probabilities, error bounds, subgroups where predictions fail and gaps in the evidence |
| Human–AI collaboration and value | Account for model calls, human review, takeovers, waiting time and rework. | Costs, labor hours and the share of tasks handled automatically at equal risk |
| Continuous validation | Link each conclusion to the versions, samples and assumptions it depends on. | Reasons for review, follow-up tests and revised conclusions |

### What to record for each conclusion

The smallest unit of evaluation is **system configuration × task scope × operating conditions × supervision**. A change in tools or approval workflow creates a distinct configuration even when the model stays the same.

- **Before execution**, record the task source, sampling method, configuration version, budget, permitted information, predictions, critical failure criteria and owner.
- **During execution**, retain every attempt, artifact, tool action, retry, timeout and cost. Give tasks and attempts separate IDs so readers can reconstruct the denominators.
- **After execution**, keep the AI draft, human edits, final deliverable, independent acceptance decision and delayed feedback separately. Allow multiple graders to score the same artifact.
- **When a conclusion changes**, append a record. Keep the earlier judgment, evidence cutoff, reason for the change and replacement version. Show known counterexamples alongside supporting evidence.

The current tool reads local files without calling a model or writing to business systems. The planned internal workspace will add a lightweight query engine and keep reference answers and grading materials separate. Raw organizational data will stay local by default. Only approved statistics and reproduction instructions will enter the public catalog. Users will retain authority over approvals and actions in their own operations.

## Evaluation protocol

**Our central hypothesis** is that combining evidence from local tasks with targeted follow-up tests can reduce the number of unacceptable outputs delivered without review. Baselines include static rankings, fixed-rate sampling and simple stratified rules. We will hold human labor and inference budgets constant and keep the share of tasks handled automatically similar across methods.

We will test this hypothesis on future tasks. If simple rules perform as well, we will keep them and publish the conditions under which the more complex method added no value.

### Measuring success and failure

| Question | Measures and comparisons |
| --- | --- |
| Can AI complete tasks consistently? | Track first-attempt success, eventual success within budget, the share of tasks that pass on every repeat and the critical failure rate. Report counts of timeouts, execution errors and unscored tasks separately. |
| Can graders catch important errors? | Use independent blind review for valid alternatives, incorrect edits to critical numbers, empty outputs and disputed cases. Report false acceptance, false rejection and grader abstention rates. |
| Do predictions match outcomes? | Encode acceptance as 0 or 1. The Brier score is the mean squared difference between predicted probabilities and these outcomes. Lower is better. Also assess calibration, coverage and bias by group. |
| Which tasks can run automatically? | Compare serious errors at the same automation rate. Under the same risk limit, compare automation rates and human hours. If people handle every task, the error rate for automated work cannot be estimated. |
| Does human–AI collaboration deliver a net benefit? | Compare acceptance rates, active human time, elapsed delivery time and rework against a human-only baseline. Cost per accepted deliverable equals total cost across all attempts divided by the number of accepted deliverables. |
| How quickly can we tell when a conclusion no longer holds? | Compare against independent spot checks or a full retest. Record detection delay, missed changes, false alarms, follow-up costs and the number of tasks affected before correction. |

Report denominators and uncertainty for every comparison. Group cases by original task or task family so translations, paraphrases and repeated runs do not count as independent cases. Use random audits to estimate overall performance and separate targeted audits to find high-risk errors. Report critical failures separately. High scores on routine items cannot offset them.

### When to revalidate

| Change | Response |
| --- | --- |
| Only prices or cost assumptions change | Recalculate costs from the original usage records. Rerun tasks if prices change how requests are routed to models. |
| A grader or acceptance rule changes | Suspend direct comparisons across versions. When the original artifacts suffice, rescore them under both rules. Rerun tasks if the rule changes how they are executed. |
| The model, tools, prompts or memory change | Run paired retests on affected workflows. Spot-check workflows expected to be unaffected to catch omissions. |
| The task mix or human supervision changes | Add representative samples and measure actual acceptance and human hours again. An input distribution shift warrants investigation. On its own, it cannot establish a decline in quality. |
| A critical counterexample emerges or essential feedback becomes unavailable | Narrow or withdraw the affected recommendation. Record its scope and the conditions for reinstatement. Update the conclusion only after independent revalidation. |

## Technology choices

The current reader checks binary scores from Inspect JSON against optional Every Eval Ever 0.3.0 instance records. The [optional integration test](tools/inspect_smoke.py) exercises conversion with a local mock model. The other projects below are candidate dependencies and methodological references. We plan to reuse existing runners, task environments and exchange formats so we can focus on comparability, grader validation, real-world acceptance, prediction and revalidation.

| Purpose | Candidates | Integration plan |
| --- | --- | --- |
| Execution and rescoring | [Inspect AI](https://github.com/UKGovernmentBEIS/inspect_ai) · [Inspect Evals](https://github.com/UKGovernmentBEIS/inspect_evals) | Preserve the original logs and first verify that we can rescore outputs offline without calling the model again. |
| Results exchange | [Every Eval Ever](https://github.com/evaleval/every_eval_ever) | Reuse the summary and per-case formats. Link supervision, predictions, outcomes and conditions that invalidate a conclusion separately. Check each metric's definition before and after conversion. |
| Model and service evaluation | [EvalScope](https://github.com/modelscope/evalscope) · [OpenCompass](https://github.com/open-compass/opencompass) | Import existing results first. Record quality, throughput and latency separately. |
| Interactive tasks and workflows | [τ-bench](https://github.com/sierra-research/tau2-bench) · [Enterprise-Bench](https://github.com/devrev/enterprise-bench) | Preserve the original tasks, tool environments and scores. Record business acceptance separately. |
| Multiple frameworks and specialist tasks | [AgentCompass](https://github.com/open-compass/AgentCompass) · [Harbor](https://github.com/harbor-framework/harbor) · [SciEvalKit](https://github.com/InternScience/SciEvalKit) · [VLMEvalKit](https://github.com/open-compass/VLMEvalKit) | Add integrations as new domains require them. Assign one runner to each run. |
| Collaborative experiments and observability | [MLflow](https://github.com/mlflow/mlflow) · [Coze Loop](https://github.com/coze-dev/coze-loop) | Choose one when teams need to collaborate, giving priority to the platform the organization already uses. |

Our approach draws on [Scale READY](https://arxiv.org/abs/2609.02095), which examines reliability, human review and cost together, and [METR's maintainer review study](https://metr.org/notes/2026-03-10-many-swe-bench-passing-prs-would-not-be-merged-into-main/), which examines the gap between passing tests and acceptance by maintainers. We also plan to measure how well review works in practice and track whether conclusions hold when systems or environments change.

## First study

We plan to test one protocol on two kinds of work with different acceptance criteria. The counts below cover the planned base experiment. We will count any additional tests separately.

| Scenario | Base cases | Design | Runs |
| --- | ---: | --- | ---: |
| A · Retail support and tool use | 50 | Pair Chinese and English versions of the same text-based retail tasks. Keep the simulated user and tools fixed. Run each version 2 times on each of 2 systems. | 400 |
| B · Document change verification | 50 | Create cases covering unchanged documents, critical values, units, exceptions and dependencies across tables. Run each case 2 times on each of 2 systems. | 200 |
| **Total** | **100** | **Report the two scenarios separately.** | **600** |

1. **Split the tasks.** Allocate about 30 cases per scenario to development and lock the remaining 20 for held-out evaluation. Keep near-duplicates and translations in the same group. For public tasks, we can establish that we held them out of this study's development set. We cannot rule out exposure during model training.
2. **Fix the comparison conditions.** Use the same tools and budget limits. Record the recommendations from choosing the highest static score, sampling at a fixed rate, applying simple stratified rules and using the proposed method. Lock predictions and review policies before revealing held-out outcomes.
3. **Assess acceptance independently.** For retail support, check the final state, required communication and any unnecessary actions. For documents, verify critical facts and the location of supporting evidence. Have two reviewers assess difficult cases independently and record disagreements.
4. **Change one condition at a time.** First compare paired language versions. Then vary only the layout in the held-out document set. Study model upgrades separately to avoid changing the language, tools and model together.
5. **Report failures.** Publish misjudgments, abstentions, unknown outcomes and confidence intervals wherever disclosure is permitted. The 600 runs cover only 100 base cases. On their own, they cannot establish the risk of rare incidents or productivity gains across an organization.

## Roadmap

**The first working version covers parts of M0 and M1.** Given a plan, an existing log and independent decisions, BenchLark produces an offline report of individual scores, missing grades and disagreements. A separate freeze and reveal exercise supports prospective validation. Regrading original business outputs, independently validating grader quality and collecting real prospective outcomes remain open.

Each milestone depends on verifiable results. The first 12 weeks are a preliminary planning window. Later stages depend on access to real samples, permission from partners and the availability of independent review.

| Stage | Planned deliverables | Criteria for advancing |
| --- | --- | --- |
| **M0 · Evaluation specification** · Weeks 1–2 | Acceptance rules for both scenarios, minimum record requirements, data use limits, failure categories and worked scoring examples | An independent reader can reproduce the denominators, the pass rate among scored cases and the range of possible outcomes for the full batch. |
| **M1 · Local review** · Weeks 3–6 | A first report from existing logs and an independent acceptance table, with checks for comparability and discrepancies after rescoring | The checks catch confusion between percentages and proportions, errors in critical numbers and missing samples. Readers can trace each recalculated result to its source. |
| **M2 · Cross-scenario study** · Weeks 7–12 | Baseline comparisons, predictions for held-out tasks, controlled changes and a report on counterexamples for both scenarios | We report gains over simpler methods, costs and uncertainty. We narrow claims where evidence is insufficient. |
| **M3 · Organizational pilot** · Subject to partner agreements | Start in shadow mode on real workflows. AI makes recommendations while the existing process continues unchanged. Then compare human-only work with human–AI collaboration in approved low-risk settings. | We collect prospective records of acceptance, labor hours, rework and random audits, and verify that we can review and withdraw recommendations. |
| **M4 · Open validation network** · Long term | Multiple organizations run evaluations locally and share common reference tasks, aggregate results, counterexamples and records of disputed reviews as permitted. | Independent teams can reproduce the experiments and explain which conclusions transfer across organizations and which depend on local conditions. |

We plan to expand from knowledge work and tool-using agents to scientific computing, multimodal deliverables, long-term team collaboration and embodied tasks with paired trials in simulation and in the field. Each new domain needs an independent acceptance method and a domain lead.

**When would we change course?** If simple local rules perform as well as complex methods, we will use the simple rules. If targeted retesting misses critical regressions, we will resume full testing of critical tasks. Without real acceptance and labor records, we will limit our conclusions to performance in the evaluation environment.

## Contributing

The most useful contributions at this stage are reviews of the evaluation protocol, counterexamples that would change a decision and proposed tasks with independent acceptance criteria. Open an [issue](https://github.com/ltan0136/Will-AI-Work-Here/issues) describing the task, how the current test judges it, how acceptance should work in practice and what evidence would change the decision.

Share only material you have permission to publish. Prefer minimal synthetic examples. Keep personal information, internal logs, credentials and restricted test sets out of submissions. Third-party code, data, attachments and evaluation results are each subject to their own terms for use and distribution.
