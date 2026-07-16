"""Canonical, single-source-of-truth path resolution for LLMRouter.

Introduced in Phase 2 to replace 11 independently-duplicated,
off-by-one-buggy `project_root` computations (see
docs/architecture/configuration_system.md for the full trace).
"""

import os
import shutil
import sys
import warnings

_LEGACY_MIGRATION_DISABLED_ENV = "LLMROUTER_DISABLE_LEGACY_MIGRATION"


def _emit_deprecation(message: str) -> None:
    """Emit a DeprecationWarning AND print to stderr.

    Python silently suppresses DeprecationWarning by default outside code
    running as literal `__main__` (e.g. when invoked via a console_scripts
    entry point like the `llmrouter` CLI) -- warnings.warn() alone would be
    invisible to a normal CLI user. The print() call guarantees this
    user-facing migration notice is actually seen; warnings.warn() is kept
    so programmatic consumers that configure warning filters (or tests
    using pytest.warns()) still see it the standard way too.
    """
    warnings.warn(message, DeprecationWarning, stacklevel=3)
    print(f"[DeprecationWarning] {message}", file=sys.stderr)


def get_project_root() -> str:
    """Return the LLMRouter repository root (parent of the `llmrouter/` package).

    Computed the same way MetaRouter.__init__ already correctly computes it
    for `data_path` resolution -- this function exists so every trainer can
    reuse that one correct computation instead of re-deriving it.
    """
    # llmrouter/utils/paths.py -> llmrouter/utils -> llmrouter -> <repo root>
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def get_legacy_project_root() -> str:
    """Return the buggy pre-Phase-2 "project root" (actually the llmrouter/ package dir).

    Exists only so `resolve_model_path` can check the legacy save location
    for migration purposes. Do not use this for anything else.
    """
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resolve_model_path(relative_path: str, for_saving: bool) -> str:
    """Resolve a `model_path.*` YAML value to an absolute path.

    For saving: always resolves to the canonical (repo-root-relative) location.
    For loading: checks the canonical location first; if not found, checks the
    legacy (pre-Phase-2) location and, if found there, migrates (copies) the
    file to the canonical location, emits a DeprecationWarning, and returns
    the canonical path. Migration is skipped if
    `LLMROUTER_DISABLE_LEGACY_MIGRATION` is set to a truthy value, in which
    case the legacy path is returned as-is (with a warning) if that's the
    only place the file exists.
    """
    canonical_root = get_project_root()
    canonical_path = os.path.join(canonical_root, relative_path)

    if for_saving:
        os.makedirs(os.path.dirname(canonical_path), exist_ok=True)
        return canonical_path

    if os.path.exists(canonical_path):
        return canonical_path

    legacy_path = os.path.join(get_legacy_project_root(), relative_path)
    if not os.path.exists(legacy_path):
        # Neither location has it -- return canonical path, let the caller's
        # own "file not found" handling surface a clear error as it does today.
        return canonical_path

    migration_disabled = os.environ.get(_LEGACY_MIGRATION_DISABLED_ENV, "").lower() in (
        "1",
        "true",
        "yes",
    )
    if migration_disabled:
        _emit_deprecation(
            f"Found model at legacy path {legacy_path!r} (pre-Phase-2 buggy "
            f"location). Automatic migration is disabled via "
            f"{_LEGACY_MIGRATION_DISABLED_ENV}=1 -- using the legacy path "
            f"directly. Unset that variable to migrate automatically."
        )
        return legacy_path

    os.makedirs(os.path.dirname(canonical_path), exist_ok=True)
    shutil.copy2(legacy_path, canonical_path)
    _emit_deprecation(
        f"Migrated model from legacy path {legacy_path!r} to canonical path "
        f"{canonical_path!r}. This is a one-time migration caused by a "
        f"pre-Phase-2 path-resolution bug (see "
        f"docs/architecture/configuration_system.md). The legacy path is "
        f"not deleted, but all future loads will use the canonical path. "
        f"Set {_LEGACY_MIGRATION_DISABLED_ENV}=1 to disable this "
        f"auto-migration behavior. Legacy-path support is expected to be "
        f"removed no sooner than Phase 3."
    )
    return canonical_path
