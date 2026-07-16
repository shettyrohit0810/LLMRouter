import pytest


@pytest.mark.parametrize(
    "size_str,expected",
    [
        ("7B", 7.0),
        ("13B", 13.0),
        ("512M", 0.512),
        ("1.5B", 1.5),
        ("100K", 0.0001),
        ("bogus", 0.0),
    ],
)
def test_parse_size_smallest_llm(size_str, expected):
    """Characterization test: locks down parse_size's current behavior
    before deduplicating it (Phase 2 Milestone 3)."""
    from llmrouter.models.smallest_llm.router import parse_size

    assert parse_size(size_str) == pytest.approx(expected)


@pytest.mark.parametrize(
    "size_str,expected",
    [
        ("7B", 7.0),
        ("13B", 13.0),
        ("512M", 0.512),
        ("1.5B", 1.5),
        ("100K", 0.0001),
        ("bogus", 0.0),
    ],
)
def test_parse_size_largest_llm(size_str, expected):
    from llmrouter.models.largest_llm.router import parse_size

    assert parse_size(size_str) == pytest.approx(expected)
