# Request Lifecycle

See `high_level.md` for the verification-marker legend. This doc ties together the more detailed
sequence diagrams in `training_pipeline.md`, `inference_pipeline.md`, and `plugin_architecture.md`
rather than duplicating them — read those for the branch-specific detail.

## Dispatch Mechanism

Confirmed by reading `llmrouter/cli/router_main.py:336-624` in full: a single `argparse.ArgumentParser`
with subparsers for `train`, `infer`, `chat`, `list-routers`, `version`, `serve`
(`subparsers.add_parser(...)`, one block per subcommand, lines 344-619). Each subparser calls
`.set_defaults(func=<command_function>)` — `train` → `train_command`, `infer` → `infer_command`,
`chat` → `chat_command`, `list-routers` → `list_routers_command`, `version` → `version_command`,
`serve` → `serve_command`. `main()` (line 624) does `args = parser.parse_args(argv)` then
`args.func(args)` (line 636) — the standard argparse "dispatch table via subparser defaults"
pattern, not a custom if/elif chain.

## Sequence Diagram: Full CLI Invocation

```mermaid
sequenceDiagram
    participant Shell as User (shell)
    participant Entry as llmrouter (console_scripts entry point)
    participant Main as router_main.main()
    participant Parser as argparse
    participant Cmd as <subcommand>_command()

    Shell->>Entry: llmrouter <subcommand> [args...]
    Entry->>Main: router_main:main(argv=None)
    Main->>Parser: parser.parse_args(argv)
    Parser-->>Main: args (with args.func set via set_defaults)
    Main->>Cmd: args.func(args)
    Note over Cmd: train_command / infer_command / chat_command /<br/>list_routers_command / version_command / serve_command
    Cmd-->>Shell: stdout output (JSON for infer, formatted text for others)<br/>or stderr + exit(1) on uncaught error
```

For the `train` and `infer` branches specifically, see `training_pipeline.md`'s and
`inference_pipeline.md`'s dedicated diagrams for what happens inside `Cmd`. For `serve`, see
`high_level.md`'s duplication writeup — `serve_command` imports from `openclaw_router`
(`router_main.py:266`), not `llmrouter.serve`.

## Error Handling

Two distinct error-surfacing conventions exist side by side, both source-confirmed:

1. **`train_command`** (`router_main.py:24-46`): wraps `train_router(...)` in `try/except
   Exception`, prints `f"\nError: {str(e)}"` to stderr, optionally a full traceback (if not
   `--quiet`), and calls `sys.exit(1)`. A training failure is a **process-level failure** — the
   shell sees a non-zero exit code.
2. **`infer_query`/`route_query`** (`router_inference.py`, confirmed at lines 265-268 and 323-330):
   wraps the routing/API-calling logic in its own `try/except Exception`, and **returns** a JSON
   dict `{"success": False, "query": ..., "error": str(e), "traceback": traceback.format_exc()}`
   rather than raising further or exiting non-zero. An inference failure (e.g. missing `API_KEYS`,
   runtime-verified in Phase 0/Milestone 0) is a **data-level failure** — the CLI still exits 0 and
   prints valid JSON, just with `"success": false` inside it.

**[inference]** This split makes sense given the different consumption patterns: training is a
one-shot operation a human runs and watches, where a hard failure + non-zero exit is the right
signal for shell scripting / CI. Inference is meant to be both human-run and programmatically
consumed (the README's batch-inference and file-output modes imply scripted usage), where a
malformed/failed individual query shouldn't necessarily abort a whole batch run — returning
per-query success/failure inside the JSON lets a caller decide how to handle partial failures.
This reasoning isn't stated anywhere in the repo; it's the most plausible explanation for the
observed difference, not a confirmed design rationale.

## Design Tradeoffs

- Argparse's `set_defaults(func=...)` dispatch is simple and idiomatic, but means the association
  between a subcommand name (a string, `"train"`) and its handler (`train_command`) is only
  discoverable by reading the parser-construction code — there's no registry or table a reader can
  scan in one place (contrast with `ROUTER_REGISTRY`, which *is* a scannable dict).

## Limitations

- The two error-handling conventions (process-exit vs. JSON-embedded) aren't documented anywhere
  as an intentional contract — a new contributor adding a 7th subcommand has no written guidance on
  which pattern to follow, only the two existing precedents to infer from.

## Future Refactoring Opportunities

- Document the process-exit-vs-JSON-embedded error convention explicitly (e.g. in a
  CONTRIBUTING.md or docstring) so future subcommands follow one deliberately, rather than by
  copying whichever existing command looks most similar.
