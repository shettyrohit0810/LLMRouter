"""
Phase 2 Milestone 4 (configuration cleanup) finding: every trainer defaults
`device` to "cpu" or None (falls back to CLI-driven auto-detection) except
CausalLMTrainer, which defaulted to "cuda" -- inconsistent, and only
reachable when constructing a trainer directly in Python without an
explicit device= (the CLI always passes one explicitly via get_device()).
Fixed for consistency; this test locks down the corrected default so it
doesn't silently drift back.
"""

import inspect


def test_causallm_trainer_defaults_to_cpu_like_every_other_trainer():
    from llmrouter.models.causallm_router.trainer import CausalLMTrainer

    default_device = inspect.signature(CausalLMTrainer.__init__).parameters["device"].default
    assert default_device == "cpu"
