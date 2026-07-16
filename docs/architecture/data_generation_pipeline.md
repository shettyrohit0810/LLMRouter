# Data Generation Pipeline

See `high_level.md` for the verification-marker legend.

## Why a 3-Step Pipeline

**[inference]** Splitting query extraction, embedding generation, and API-calling/evaluation into
three separately-runnable scripts (`llmrouter/data/data_generation.py`,
`generate_llm_embeddings.py`, `api_calling_evaluation.py` — confirmed as three distinct top-level
scripts, each with its own `main()`, by reading all three) makes sense given step 3 is the only one
that costs money and can partially fail (network errors, rate limits, a single provider being
down). Steps 1-2 are cheap and deterministic (extract queries from a static benchmark dataset;
generate embeddings from static LLM metadata) — keeping them separate means a step-3 failure never
requires re-running 1-2, and `api_calling_evaluation.py`'s own `max_workers` parameter (README:
`--workers 100`) suggests step 3 is explicitly designed for parallel, resumable-in-spirit execution
that the other two don't need.

## Sequence Diagram: Data Generation

```mermaid
sequenceDiagram
    participant User as User (CLI)
    participant Step1 as data_generation.py
    participant Bench as Benchmark datasets (11 supported)
    participant Step2 as generate_llm_embeddings.py
    participant LLMData as llm_candidates/default_llm.json
    participant Step3 as api_calling_evaluation.py
    participant Router as LiteLLMRouterManager
    participant Provider as LLM Providers (via litellm)

    User->>Step1: python data_generation.py --config sample_config.yaml
    Step1->>Bench: get_n_samples(N, datasets=...) -- extract queries
    Step1->>Step1: generate_query_data(...) -- build train/test split
    Step1-->>User: query_data_train.jsonl, query_data_test.jsonl

    User->>Step2: python generate_llm_embeddings.py --config sample_config.yaml
    Step2->>LLMData: read candidate LLM metadata
    Step2->>Step2: generate_llm_embeddings(llm_data, output_path)
    Step2-->>User: default_llm_embeddings.json

    User->>Step3: python api_calling_evaluation.py --config sample_config.yaml --workers 100
    Step3->>Step3: load_query_data_jsonl(...) -> query_data_to_dataframe(...)
    Step3->>Router: LiteLLMRouterManager(...) -- manages provider round-robin
    loop each (query, candidate model) pair, up to max_workers in parallel
        Step3->>Router: process_single_query_model(args)
        Router->>Provider: call the candidate model via litellm
        Provider-->>Router: response
    end
    Step3->>Step3: evaluate_responses(df) -- eval_perf(metric, prediction, ground_truth, task_name)
    Step3-->>User: default_routing_{train,test}_data.jsonl, query_embeddings_longformer.pt
```

Function names in the diagram are confirmed present via `grep -n "^def \|^class "` over all three
files this session — `get_n_samples`, `generate_query_data`, `save_query_data_jsonl` in
`data_generation.py`; `generate_llm_embeddings` in `generate_llm_embeddings.py`;
`LiteLLMRouterManager`, `process_single_query_model`, `generate_responses`, `eval_perf`,
`evaluate_responses`, `load_query_data_jsonl`, `query_data_to_dataframe` in
`api_calling_evaluation.py`. Internal call order between them (e.g. that `evaluate_responses` calls
`eval_perf` per-row) was not traced line-by-line in this pass — the diagram shows the documented,
script-level 3-step flow from the README, corroborated by the function names actually present in
each file, not a full internal call-graph trace of `api_calling_evaluation.py`'s 687 LOC.

## Output File Formats

Cross-checked against actual files present in `data/example_data/` (sizes/paths already confirmed
in Phase 0): `query_data_{train,test}.jsonl` (query text + train/test split),
`default_llm_embeddings.json` (LLM metadata + embeddings, 304KB in the example data),
`query_embeddings_longformer.pt` (unified query embeddings as a PyTorch tensor file, 20MB),
`default_routing_{train,test}_data.jsonl` (the final routing dataset every router trains against —
7.7MB test / 60MB train in the example data). All five file names and their approximate sizes match
what Phase 0's directory listing found, confirming the README's documented output-file list against
the actual checked-in example data rather than trusting the README's description alone.

## Design Tradeoffs

- Separating "cheap, deterministic" (steps 1-2) from "expensive, parallel, provider-dependent"
  (step 3) trades a slightly more complex 3-command workflow for resilience against the most
  failure-prone step.
- `max_workers=100` (README's documented default) for step 3 implies significant concurrent API
  load — reasonable for the intended data-generation use case, but a footgun if misapplied against
  a rate-limited or low-quota provider without adjustment.

## Limitations

- Not verified end-to-end in Phase 0 or Phase 1 (this pipeline requires real API keys and would
  incur real cost — appropriately out of scope for a CPU-only, no-credentials verification pass).
  Everything in this doc is source-read, not runtime-confirmed for this specific pipeline.
- `eval_perf`'s exact metric-dispatch logic (line 269) wasn't traced against
  `evaluation_pipeline.md`'s registry mechanism in this pass — worth a follow-up read to confirm
  they're the same registry or two independent ones (see `evaluation_pipeline.md`'s note on this).

## Future Refactoring Opportunities

- None identified beyond what's already noted — this directory's dual runtime/offline-pipeline
  purpose is covered in `component_diagram.md`'s `llmrouter/data/` entry.
