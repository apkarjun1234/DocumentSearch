from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from app.documents.storage import (
    DocumentTooLarge,
    InvalidDocument,
    stage,
    validate_relative_path,
)


def test_small_upload_limit_accepts_compressed_word_xml(tmp_path: Path) -> None:
    source = BytesIO()
    with ZipFile(source, mode="w", compression=ZIP_DEFLATED) as word:
        word.writestr("[Content_Types].xml", "<Types/>")
        word.writestr("word/document.xml", "<document>" + "x" * 700_000 + "</document>")
    source.seek(0)
    _, size = stage(source, tmp_path / "word.part", "docx", 65_536)
    assert size == len(source.getvalue())


@pytest.mark.parametrize(
    ("kind", "content", "limit", "expected"),
    [
        ("txt", b"", 100, InvalidDocument),
        ("txt", b"12345", 4, DocumentTooLarge),
        ("pdf", b"not a PDF", 100, InvalidDocument),
        ("docx", b"not an archive", 100, InvalidDocument),
    ],
)
def test_rejects_bad_uploads(
    tmp_path: Path,
    kind: str,
    content: bytes,
    limit: int,
    expected: type[InvalidDocument],
) -> None:
    with pytest.raises(expected):
        stage(BytesIO(content), tmp_path / "upload.part", kind, limit)


def test_preserves_nested_folder_path() -> None:
    path = "Selected folder/nested/ü.txt"
    assert validate_relative_path(path, "ü.txt") == path


@pytest.mark.parametrize(
    "path",
    [
        "../file.txt",
        "folder/../file.txt",
        "folder/ .. /file.txt",
        "/folder/file.txt",
        "C:/folder/file.txt",
        "folder\\file.txt",
        "folder//file.txt",
        "folder/other.txt",
        "folder/\x00/file.txt",
    ],
)
def test_rejects_unsafe_folder_paths(path: str) -> None:
    with pytest.raises(InvalidDocument, match="Invalid folder-relative path"):
        validate_relative_path(path, "file.txt")
