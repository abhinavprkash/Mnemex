import pytest

from hydradb.chunking import TextChunker


def test_chunker_preserves_content_with_overlap() -> None:
    chunks = TextChunker(size=30, overlap=5).split(
        "First sentence is here. Second sentence is also here."
    )

    assert len(chunks) >= 2
    assert chunks[0].startswith("First")
    assert chunks[-1].endswith("here.")


def test_chunker_rejects_invalid_overlap() -> None:
    with pytest.raises(ValueError):
        TextChunker(size=10, overlap=10)
