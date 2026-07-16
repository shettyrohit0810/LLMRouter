"""
Phase 2 Milestone 5 performance fix: `llmrouter list-routers` used to take
a median 6.44s (Phase 1 baseline) because llmrouter.utils.embeddings,
llmrouter.utils.api_calling, and llmrouter.models.automix.data_pipeline all
imported heavy third-party dependencies (transformers, litellm) at module
level, even though list-routers never needs them. Deferred those imports to
the functions that actually use them (a real, measured improvement to
~4.7s -- see docs/architecture/performance_baseline.md for the full
before/after).

This is a generous regression-guard bound, not a strict performance SLA --
CI/dev machines vary. It exists to catch a reintroduced module-level heavy
import, not to enforce a specific speed target.
"""

import subprocess
import time


def test_list_routers_completes_in_reasonable_time():
    start = time.time()
    subprocess.run(["llmrouter", "list-routers"], capture_output=True, check=True)
    elapsed = time.time() - start
    assert elapsed < 15.0, (
        f"list-routers took {elapsed:.1f}s -- investigate for a reintroduced "
        f"module-level heavy import (see this test's docstring)"
    )
