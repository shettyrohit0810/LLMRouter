# ADR 0001: Deprecate llmrouter/serve in favor of openclaw_router

## Status

Accepted (Phase 2)

## Context

Two OpenAI-compatible server implementations exist in this repository: `llmrouter/serve/` and
`openclaw_router/`. Phase 1 found the CLI's `serve` subcommand wires only to `openclaw_router`
(`llmrouter/cli/router_main.py:266`), and runtime-verified that `llmrouter/serve/`'s
`RouterAdapter` only loads routers from `custom_routers/*`, silently falling back to random
selection for any of the 18 built-in routers -- while `openclaw_router/`'s `LLMRouterAdapter`
correctly uses the canonical `llmrouter.cli.router_inference.ROUTER_REGISTRY`. Phase 2
re-confirmed both behaviors are unchanged and that `llmrouter.serve` has no references anywhere
in the repo (CLI, tests, README) beyond its own docstring.

## Decision

`openclaw_router/` is the canonical, supported OpenAI-compatible server implementation.
`llmrouter/serve/` is deprecated: it now emits a `DeprecationWarning` on use (`create_app`/
`run_server` in `llmrouter/serve/__init__.py`, Phase 2) but is **not deleted or functionally
changed**, since a public docstring documents it as directly importable and this phase's rules
require preserving backward compatibility wherever possible.

## Why Not Delete Immediately

No usage of `llmrouter.serve` was found in the CLI, tests, or README beyond its own docstring
(confirmed by grep, Phase 2 Milestone 1), suggesting low actual usage risk -- but "low observed
risk in this repo" isn't the same as "zero external usage," since it's public API. Removing it
outright without a deprecation window would be a needless breaking change for the sake of a
same-phase cleanup that isn't blocking anything else in Phase 2's scope.

## Removal Plan

- **Phase 2** (this phase): deprecation warning added, this ADR written.
- **Phase 3 or later**: if no objection/usage surfaces, delete `llmrouter/serve/` and update
  `openclaw_router/README.md`/the top-level README if either still references it.

## Reusable Logic Identified (Not Migrated Yet)

`llmrouter/serve/server.py`'s `RouterAdapter.route()` method's fuzzy model-name matching (falling
back to substring matching if an exact match isn't found) is not obviously present in
`openclaw_router/routers.py`'s `LLMRouterAdapter.route()` -- worth a follow-up comparison in a
future phase to check whether this behavior should be ported over before deletion. This phase
only identifies it; it is not migrated (per this phase's scope: identify, not migrate).
