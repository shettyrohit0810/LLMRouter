# Evaluation Pipeline

See `high_level.md` for the verification-marker legend.

## Metric Registration

**[source]** `llmrouter/evaluation/batch_evaluator.py:25` defines a module-level dict,
`EVALUATION_METRICS = {}`, and a decorator `evaluation_metric(metric_name: str)` (line 28) whose
`decorator(func)` inner function registers `func` into that dict under `metric_name` and returns
`func` unchanged — a standard decorator-registry pattern, re-exported via
`llmrouter/evaluation/__init__.py`'s `__all__` (`evaluate_batch`, `evaluation_metric`,
`get_available_metrics`, `register_custom_metric`, `EVALUATION_METRICS`). Built-in metric
implementations (`exact_match_score`, `f1_score`, `cem_score`, `cemf1_score`, `get_bert_score`) live
in `llmrouter/utils/evaluation.py` and are imported into `batch_evaluator.py`
(`batch_evaluator.py:15-17`) rather than defined there — confirming `llmrouter/evaluation/` is a
thin registration/orchestration layer over `llmrouter/utils/evaluation.py`'s actual metric math, an
architectural split consistent with `component_diagram.md`'s characterization of `utils/` as the
cross-cutting-helpers layer everything else builds on.

## Task → Metric Resolution

**[source]** A **separate** registry mechanism, `llmrouter/utils/prompting.py`, defines two more
module-level dicts: `PROMPT_REGISTRY = {}` (line 9) and `TASK_METRIC_REGISTRY = {}` (line 12). The
`register_prompt(task_name, default_metric=None)` decorator (line 15) populates both: the prompt
formatter function always goes into `PROMPT_REGISTRY[task_name]`, and if `default_metric` is
given, `TASK_METRIC_REGISTRY[task_name] = default_metric` too (lines 34-37) — this is exactly the
README's documented `@register_prompt('my_task', default_metric='my_metric')` pattern, confirmed
against the actual decorator body rather than trusting the README's illustrative example. Metric
resolution for a task (`llmrouter/utils/evaluation.py:416-424`) checks `TASK_METRIC_REGISTRY`
first (custom/user-defined tasks take precedence), falling back to built-in task-to-metric mappings
if the task isn't in the custom registry.

**Important distinction, not obvious from the README alone:** there are **three separate
module-level registry dicts** in play (`EVALUATION_METRICS` in `llmrouter/evaluation/
batch_evaluator.py`, plus `PROMPT_REGISTRY` and `TASK_METRIC_REGISTRY` in
`llmrouter/utils/prompting.py`), not one unified registry. A metric function registered via
`@evaluation_metric('my_metric')` and a task registered via `@register_prompt('my_task',
default_metric='my_metric')` are two independent registration calls that happen to reference the
same string (`'my_metric'`) — there's no code-level link enforcing that a `default_metric` string
actually corresponds to a real key in `EVALUATION_METRICS` at registration time; a typo in either
would only surface when evaluation is actually attempted for that task.

## Batch Evaluation

`evaluate_batch` (re-exported from `batch_evaluator.py`) is the entry point the data-generation
pipeline's step 3 (`api_calling_evaluation.py`) uses to score every (query, model) response pair
against ground truth, dispatching to the correct registered metric function per task. **Not traced
line-by-line in this pass** — `eval_perf` (`api_calling_evaluation.py:269`) is the likely call site
based on its name and position in the step-3 flow (see `data_generation_pipeline.md`), but the
exact call chain from `eval_perf` into `EVALUATION_METRICS`/`TASK_METRIC_REGISTRY` wasn't confirmed
line-by-line — flagged here as a specific, named gap rather than asserted as fact.

## Design Tradeoffs

- Three independent registries (rather than one) gives task authors flexibility (a task doesn't
  strictly need a `default_metric`; a metric doesn't need to be tied to any specific task) at the
  cost of no single source of truth for "which metrics exist" vs. "which tasks use which metric" —
  a contributor has to check two files (`llmrouter/evaluation/batch_evaluator.py` and
  `llmrouter/utils/prompting.py`) to get the full picture.

## Limitations

- No validation at registration time that a `default_metric` string passed to `register_prompt`
  corresponds to an actually-registered `EVALUATION_METRICS` key — a silent-until-used mismatch,
  structurally similar to the `try/except` import-guard silence documented in
  `plugin_architecture.md`.
- The exact call path from `eval_perf`/`evaluate_responses` into the metric registries is not
  confirmed in this phase (see "Batch Evaluation" above) — noted as a specific follow-up item
  rather than left implicit.

## Future Refactoring Opportunities

- Add a registration-time check (or at minimum a `get_available_metrics()`-based validation helper,
  since that function already exists per `__all__`) that a task's `default_metric` is a real,
  registered metric name — catching the typo case above at decoration time instead of at
  first-use time.
- Consolidate `PROMPT_REGISTRY`/`TASK_METRIC_REGISTRY` (in `utils/prompting.py`) and
  `EVALUATION_METRICS` (in `evaluation/batch_evaluator.py`) under one importable namespace, or at
  minimum cross-reference them in each module's docstring, so a new contributor doesn't need to
  discover the split by reading both files independently (as this documentation pass had to).
