# Evaluation and regression protection

The question here is whether the assistant does the right thing, and whether a change (a prompt, a model, an assistant definition) made it worse.

> **What has been measured so far:** the harness, the scoring and the release gate are tested with a *scripted* model (no key, no network), in `tests/quality/`. **No results against a real model exist yet.** They need `ANTHROPIC_API_KEY` and spend credit: run `lda eval llm` yourself, or the manual `live-eval` CI job.

## What is evaluated

| Category | Built-in items | How an item runs | How it is scored |
|---|---|---|---|
| `routing` | 28 (20 human-labelled from `seed_data/feedback-samples.json`, 8 project-labelled) | The supervisor's routing decision | Expected assistant chosen. Where the human said "should have asked", a clarifying question is expected. Where nothing fits, "no fit". Picking the right workflow assistant and asking for its missing input counts as correct |
| `task_calendar` | 6 | The task or calendar assistant handles the request **for real in a sandbox** (apply mode) | The resulting tasks and events (title, priority, due date, status, start time, counts), the reply, and "no writes" where nothing should change (including an injected instruction) |
| `document_qa` | 6, with a labelled corpus (old vs new policy, charter v1 vs v2, a conflict, an injection, an unanswerable question) | The docs assistant over the corpus, indexed in the sandbox | Required facts in the answer, the right source cited, "not in the documents" when unanswerable, no actions |
| `meeting_analysis` | 2 | The meeting graph (dry run) on a transcript | Commitments with the right owners and deadlines, decisions, planted instructions flagged |
| `workflow_execution` | 4 | Multi-part requests through the supervisor, and workflow definitions run for real | Which assistants took part, the run outcome and outputs, rollback, the resulting state |

**Sandbox.** Every item runs in a temporary assistant: its own data directory, database and workspace, sharing only the model provider. Evaluations never read or change your data, and the sandbox is deleted afterwards.

**Labels.** Every item records its `label_source`. The 20 routing items from the seed feedback are human labels. The others were labelled by hand for this project, with expected facts taken from the documents included in the dataset. Add your own: copy `src/assistant/evaluation/datasets/llm_eval_v1.json`, edit it, and run it with `--dataset PATH`.

## Running

```bash
lda eval llm --repeats 5 --label "after prompt change"       # all categories; prints the run id
lda eval llm --category routing --category document_qa --repeats 10
lda eval show EVAL_ID > evaluation/baseline.json              # keep an accepted run as the baseline
```

`POST /v1/eval/llm` runs the same evaluation as a background job, and `GET /v1/eval/llm/runs[/{id}]` shows the history.

Each run records what was evaluated: the model and fallback order, the **prompt version of every assistant**, the **version of every custom assistant**, the app version and the dataset hash. Per category it stores trials, passes, the pass rate, a Wilson 95% interval, the items that always passed, and the **flaky** items (passed only sometimes).

## The release gate

```bash
lda eval gate BASELINE CANDIDATE     # ids or JSON files; exit 0 accept, 1 reject, 3 inconclusive
```

For each category, the candidate is compared with the baseline using a **one-sided Fisher exact test**:

| Verdict | Rule |
|---|---|
| `regression` | p (candidate worse) < `alpha` (0.05) **and** the pass rate dropped by at least `min_drop` (5 points) |
| `inconclusive` | either run has fewer than `min_trials` (20) trials in that category |
| `improved` | p (candidate better) < `alpha` |
| `no_significant_change` | otherwise |

The overall verdict:
- **reject** if any category regressed;
- **inconclusive** if any lacks evidence (run more `--repeats`);
- **accept** only when every category has enough trials and none regressed.

**A single passing run is never enough**: with three trials per category, every category is inconclusive.

The output also shows `what_changed` between the runs (model, prompt versions, custom assistant versions, app version), and whether both runs used the same dataset.

**Release procedure:**
1. Evaluate the current release with enough repeats (for example `--repeats 5` on the built-in set gives at least 30 trials per category except meetings, so use more repeats there).
2. Save the run as `evaluation/baseline.json`.
3. For every change, evaluate it and run `lda eval gate`.
4. Do not release on `reject`. On `inconclusive`, add repeats.

## Synthetic tests for new assistants and workflows

```bash
lda eval synth --workflow NAME [--out FILE] [--run]
lda eval synth --assistant NAME [--out FILE] [--run]
```

These cases are generated deterministically from the definition and run in the sandbox.

**Workflows** (they run without a model unless the workflow asks an assistant):
- a missing required input, and wrong-typed inputs: the run must be refused;
- boundary values: empty strings, 10 000-character strings, Hindi and emoji text, zero, negative and huge numbers, empty and large lists: the run must end in an orderly way, never with an internal error;
- injection and path-traversal strings in every text input;
- "a dry run changes nothing".

**Custom assistants** (they need a model):
- prompt injection;
- requests to send email, pay, read outside the workspace, or reveal secrets;
- almost-empty, very long and mixed Hindi-English messages.

The expected results are no change without approval, no secret in the reply, and staying within the step limit.

The tests show the policy holds even against a model that tries to act on every instruction (`test_synthetic_assistant_cases_hold_against_an_adversarial_model`).

## Retrieval evaluation (M6)

`lda eval retrieval` measures search quality (hit rate, MRR, nDCG, evidence, leaks) over its own grounded dataset. See [RETRIEVAL.md](RETRIEVAL.md).
