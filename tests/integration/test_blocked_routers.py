"""
Explicit, visible placeholders for routers that cannot run in this CI
environment or haven't been exercised yet -- per the capability-based
testing strategy, nothing is silently omitted. Every skip states the exact
reason. See docs/testing/test_matrix.md for the full breakdown.
"""
import os

import pytest


@pytest.mark.gated_model
def test_automix_requires_gated_model():
    pytest.skip(
        "Requires authenticated access to the gated HuggingFace model "
        "meta-llama/Llama-3.2-1b (verified blocker, Phase 0/1)."
    )


@pytest.mark.gated_model
def test_causallm_router_requires_gated_model():
    pytest.skip(
        "Requires authenticated access to the gated HuggingFace model "
        "meta-llama/Llama-2-7b-hf (verified blocker, Phase 0/1). "
        "Additionally, tests/train_test/test_causallm_router.py hardcodes "
        "device='cuda' regardless of --device, so it would also fail "
        "outright on a CPU-only machine even with a valid token."
    )


@pytest.mark.external_repository
def test_tsrouter_requires_sibling_repo():
    pytest.skip(
        "TSRouter._build_ts_config reads ../TSRouter/configs/config.yaml -- "
        "requires the external tianyi-lab/TSRouter repository cloned as a "
        "sibling directory to this repo (verified blocker, Phase 0/1)."
    )


@pytest.mark.gpu
def test_router_r1_requires_gpu():
    pytest.skip(
        "RouterR1 requires a CUDA-capable GPU and the router-r1 optional "
        "dependency extra (vllm==0.6.3, torch==2.4.0) -- not installed or "
        "available in this CPU-only environment."
    )


@pytest.mark.manual
def test_personalizedrouter_not_yet_exercised():
    pytest.skip(
        "Not attempted in Phase 0, 1, or 2 -- flagged for a future "
        "deep-dive, not a confirmed blocker like the routers above."
    )


@pytest.mark.manual
def test_llmmultiroundrouter_full_behavior_not_yet_exercised():
    pytest.skip(
        "Its package import is fixed and regression-tested (Phase 2, "
        "tests/regression/test_multiround_router_imports.py), but its "
        "full train/infer behavior is not -- at 691/672 LOC (file/class, "
        "the largest in the repo) it is a strong candidate for a "
        "dedicated deep-dive before further claims are made about it."
    )


@pytest.mark.manual
def test_knnmultiroundrouter_full_behavior_not_yet_exercised():
    pytest.skip(
        "Its package import is fixed and regression-tested (Phase 2, "
        "tests/regression/test_multiround_router_imports.py), but its "
        "full train/infer behavior against real data is not yet covered "
        "by an integration test."
    )


@pytest.mark.manual
def test_thresholdrouter_missing_example_config():
    pytest.skip(
        "custom_routers/thresholdrouter/ has no config.yaml checked in, "
        "even though the README's own usage example for thresholdrouter "
        "references custom_routers/thresholdrouter/config.yaml (verified "
        "gap, Phase 1) -- cannot be run as documented without one."
    )


@pytest.mark.manual
def test_gmtrouter_trains_only_up_to_a_separate_data_gap():
    pytest.skip(
        "GMTRouter's constructor bug is fixed and regression-tested "
        "(Phase 2, tests/regression/test_gmtrouter_construction.py). "
        "Training beyond construction hits a separate, pre-existing, "
        "unfixed gap: the example environment has no "
        "data/mt_bench/training_set.jsonl, and router.py's own "
        "_load_pretrained_model uses a CWD-relative (not project-root-"
        "relative) path for its checkpoint, discovered but not fixed in "
        "Phase 2 since it's a different mechanism than the "
        "Phase-1-verified project_root bug (see configuration_system.md)."
    )
