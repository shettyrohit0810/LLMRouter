import os
import warnings

import pytest

from llmrouter.utils import paths


@pytest.fixture
def fake_repo(tmp_path, monkeypatch):
    """Create a fake repo tree and point paths.py at it."""
    repo_root = tmp_path / "repo"
    llmrouter_dir = repo_root / "llmrouter" / "utils"
    llmrouter_dir.mkdir(parents=True)
    fake_paths_file = llmrouter_dir / "paths.py"
    fake_paths_file.write_text("# fake")
    monkeypatch.setattr(paths, "__file__", str(fake_paths_file))
    return repo_root


def test_new_path_only(fake_repo):
    canonical = os.path.join(str(fake_repo), "saved_models/x/model.pkl")
    os.makedirs(os.path.dirname(canonical))
    with open(canonical, "w") as f:
        f.write("canonical")
    resolved = paths.resolve_model_path("saved_models/x/model.pkl", for_saving=False)
    assert resolved == canonical


def test_legacy_path_only_migrates(fake_repo):
    legacy_root = str(fake_repo / "llmrouter")
    legacy_path = os.path.join(legacy_root, "saved_models/x/model.pkl")
    os.makedirs(os.path.dirname(legacy_path))
    with open(legacy_path, "w") as f:
        f.write("legacy")

    with pytest.warns(DeprecationWarning, match="Migrated model"):
        resolved = paths.resolve_model_path("saved_models/x/model.pkl", for_saving=False)

    canonical = os.path.join(str(fake_repo), "saved_models/x/model.pkl")
    assert resolved == canonical
    assert os.path.exists(canonical)
    assert open(canonical).read() == "legacy"


def test_both_paths_present_prefers_canonical(fake_repo):
    canonical = os.path.join(str(fake_repo), "saved_models/x/model.pkl")
    legacy = os.path.join(str(fake_repo / "llmrouter"), "saved_models/x/model.pkl")
    os.makedirs(os.path.dirname(canonical))
    os.makedirs(os.path.dirname(legacy))
    open(canonical, "w").write("canonical")
    open(legacy, "w").write("legacy")

    with warnings.catch_warnings():
        warnings.simplefilter("error")  # no migration warning should fire
        resolved = paths.resolve_model_path("saved_models/x/model.pkl", for_saving=False)
    assert resolved == canonical
    assert open(resolved).read() == "canonical"


def test_missing_model_returns_canonical_path_for_clear_error(fake_repo):
    resolved = paths.resolve_model_path("saved_models/x/model.pkl", for_saving=False)
    canonical = os.path.join(str(fake_repo), "saved_models/x/model.pkl")
    assert resolved == canonical
    assert not os.path.exists(resolved)


def test_migration_happens_once_then_uses_canonical(fake_repo):
    legacy = os.path.join(str(fake_repo / "llmrouter"), "saved_models/x/model.pkl")
    os.makedirs(os.path.dirname(legacy))
    open(legacy, "w").write("legacy")

    with pytest.warns(DeprecationWarning, match="Migrated model"):
        first = paths.resolve_model_path("saved_models/x/model.pkl", for_saving=False)

    with warnings.catch_warnings():
        warnings.simplefilter("error")  # second call: no warning, canonical already exists
        second = paths.resolve_model_path("saved_models/x/model.pkl", for_saving=False)

    assert first == second


def test_disable_migration_env_var(fake_repo, monkeypatch):
    monkeypatch.setenv("LLMROUTER_DISABLE_LEGACY_MIGRATION", "1")
    legacy = os.path.join(str(fake_repo / "llmrouter"), "saved_models/x/model.pkl")
    os.makedirs(os.path.dirname(legacy))
    open(legacy, "w").write("legacy")

    with pytest.warns(DeprecationWarning, match="disabled"):
        resolved = paths.resolve_model_path("saved_models/x/model.pkl", for_saving=False)

    assert resolved == legacy
    canonical = os.path.join(str(fake_repo), "saved_models/x/model.pkl")
    assert not os.path.exists(canonical)


def test_save_always_resolves_to_canonical(fake_repo):
    legacy = os.path.join(str(fake_repo / "llmrouter"), "saved_models/x/model.pkl")
    os.makedirs(os.path.dirname(legacy))
    open(legacy, "w").write("legacy")

    resolved = paths.resolve_model_path("saved_models/x/model.pkl", for_saving=True)
    canonical = os.path.join(str(fake_repo), "saved_models/x/model.pkl")
    assert resolved == canonical
