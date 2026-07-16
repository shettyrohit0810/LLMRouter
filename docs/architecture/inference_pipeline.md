# Inference Pipeline

See `high_level.md` for the verification-marker legend.

## Two Inference Modes

`llmrouter infer` has two genuinely different code paths, both confirmed by reading
`llmrouter/cli/router_inference.py` in full this session:

- **`--route-only`** → `route_query()` (lines 205-268). Only calls `router_instance.route_single()`
  and extracts a model name (checking `model_name`, then `predicted_llm`, then
  `predicted_llm_name`, in that order — accommodating the slightly different result-dict shapes
  different routers return, e.g. `randomrouter`'s result includes `predicted_llm_name` alongside
  `model_name`, confirmed in Phase 0's runtime output). No network call. **Runtime-verified**
  working for `knnrouter`, `smallest_llm`, `largest_llm`, `randomrouter` in Phase 0/Milestone 0.
- **Full inference** (no `--route-only`) → `infer_query()` (starting line 275). Calls
  `route_single()` **and then** `call_api()` to actually invoke the selected LLM and get a real
  response. **Runtime-verified**: reaches the API-calling step correctly and fails with a clean,
  expected error when `API_KEYS` isn't set (Phase 0, Milestone 0).

**`--route-only` is explicitly rejected for two router categories** — confirmed at
`route_query()` lines 223-234: `ROUTERS_REQUIRING_SPECIAL_ARGS` (`router_r1`) and
`MULTI_ROUND_ROUTERS` (`knnmultiroundrouter`, `llmmultiroundrouter`) both return a clear
`"success": false` error (`"... does not support --route-only; run without --route-only."` /
"... is a multi-round router with full pipeline; --route-only is not supported."`) rather than
attempting a partial/meaningless routing-only result. This is a deliberate guard, not an oversight
— these routers' "routing decision" and "model response" aren't separable steps the way they are
for every other router.

## Sequence Diagram: Route-Only Inference

```mermaid
sequenceDiagram
    participant Shell as User (shell)
    participant Main as router_main.py: infer_command
    participant Infer as router_inference.py: route_query
    participant Router as XRouter instance

    Shell->>Main: llmrouter infer --router knnrouter --config ... --query "..." --route-only
    Main->>Infer: load_router(...) then route_query(query, router_instance, router_name)
    Infer->>Infer: check ROUTERS_REQUIRING_SPECIAL_ARGS / MULTI_ROUND_ROUTERS -- reject if member
    Infer->>Router: route_single({"query": query})
    Router-->>Infer: {"model_name": ..., ...} (algorithm-specific internals, no network call)
    Infer->>Infer: extract model_name (model_name | predicted_llm | predicted_llm_name)
    Infer-->>Main: {"success": true, "model_name": ..., "routing_result": {...}}
    Main-->>Shell: JSON to stdout
```

## Sequence Diagram: The API-Calling Step (Full Inference)

```mermaid
sequenceDiagram
    participant Infer as router_inference.py: infer_query
    participant Router as XRouter instance
    participant API as llmrouter.utils.api_calling.call_api
    participant Keys as _parse_api_keys
    participant Provider as LLM Provider (litellm/httpx)

    Infer->>Router: route_single({"query": query})
    Router-->>Infer: routing decision (model_name)
    Infer->>API: call_api(request, max_tokens, temperature)
    API->>Keys: _parse_api_keys(os.environ.get("API_KEYS"))
    alt API_KEYS unset or empty
        Keys-->>API: raise ValueError("API_KEYS environment variable is not set")
        API-->>Infer: propagates exception
        Infer-->>Infer: caught by try/except, returns {"success": false, "error": ..., "traceback": ...}
    else API_KEYS set
        Keys-->>API: parsed keys (dict/list/string, service-matched)
        API->>Provider: HTTP request to the routed model's api_endpoint
        Provider-->>API: model response
        API-->>Infer: response text, token counts
        Infer-->>Infer: returns {"success": true, "response": ..., "model_name": ...}
    end
```

Both diagrams' error/success shapes are exact quotes from source (`api_calling.py:73`'s
`ValueError("API_KEYS environment variable is not set")`, confirmed identical to what Phase 0 and
Milestone 0 both observed at runtime — not paraphrased) and from
`infer_query`'s own `except Exception as e: return {"success": False, "query": query, "error":
str(e), "traceback": traceback.format_exc()}` pattern (confirmed at lines 323-330).

## API Key Resolution

`_parse_api_keys` (`llmrouter/utils/api_calling.py:44-`) supports, in order of the README's
documentation (cross-checked against the function's parsing logic): a service-keyed JSON dict
(`{"NVIDIA": "key1,key2", ...}`), a plain JSON array, a comma-separated string, or a single string.
Each service maintains its own round-robin counter for load balancing across multiple keys
(per the README; the round-robin mechanism itself wasn't traced line-by-line in this pass — noted
as a gap, not asserted as verified).

## Design Tradeoffs

- **Fails late, after the (potentially expensive) routing step, rather than validating `API_KEYS`
  up front.** For most routers this cost is small (routing is fast), but for the classical-ML
  routers that load a Longformer embedding model on first use (e.g. `knnrouter` — observed
  downloading/loading weights from HuggingFace Hub in every Phase 0 and Milestone 0 run), a user
  who forgot to set `API_KEYS` still pays the embedding-model load cost before finding out. A
  pre-flight check in `infer_command` (before `route_single` is even called) would surface the
  error faster for the common "forgot to set my key" case, at the cost of `--route-only` runs
  needing to explicitly skip that check (since they never need `API_KEYS` at all).
- The `model_name | predicted_llm | predicted_llm_name` fallback chain in `route_query` (and a
  similar one elsewhere, e.g. `openclaw_router/routers.py`'s `RouterAdapter.route()`, per
  `high_level.md`) is a pragmatic accommodation for routers whose `route_single()` result dicts
  aren't perfectly uniform — it works, but it's a symptom of the 20 routers not fully agreeing on
  one result-dict schema beyond the `MetaRouter` method-name contract.

## Limitations

- The clean-failure behavior for missing `API_KEYS` is good UX, but it's implemented per-call-site
  (`infer_query`'s `try/except`) rather than as a documented, tested contract — there's no test in
  `tests/` that specifically asserts this error shape (`tests/` doesn't cover `infer_query` at all,
  per Phase 0's finding that the only real pytest coverage is plugin discovery and the OpenClaw
  HTTP layer).

## Future Refactoring Opportunities

- A pre-flight `API_KEYS` check before the routing step (see Design Tradeoffs above), gated so it
  only runs for non-`--route-only` invocations.
- A dedicated pytest test asserting the exact error shape for missing `API_KEYS`, given how central
  this failure path is to the inference UX and how easy it would be to accidentally change the
  error message/shape without noticing.
