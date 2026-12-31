from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from app.documents import processing
from app.documents.storage import InvalidDocument, filename_parts, stage


@pytest.mark.parametrize(("extension", "kind", "image_format"), [
    ("png", "png", "PNG"), ("jpg", "jpg", "JPEG"), ("jpeg", "jpg", "JPEG"),
])
def test_image_upload_validation(
    tmp_path: Path, extension: str, kind: str, image_format: str
) -> None:
    assert filename_parts(f"image.{extension}")[1] == kind
    data = BytesIO()
    Image.new("RGB", (20, 20), "white").save(data, image_format)
    _, size = stage(BytesIO(data.getvalue()), tmp_path / "image.part", kind, 10000)
    assert size == len(data.getvalue())


def test_invalid_image_rejected(tmp_path: Path) -> None:
    with pytest.raises(InvalidDocument):
        stage(BytesIO(b"not an image"), tmp_path / "bad.part", "png", 1000)


def test_mismatched_image_rejected(tmp_path: Path) -> None:
    data = BytesIO()
    Image.new("RGB", (20, 20)).save(data, "PNG")
    with pytest.raises(InvalidDocument):
        stage(BytesIO(data.getvalue()), tmp_path / "bad.part", "jpg", 10000)


@pytest.mark.parametrize("kind", ["pdf", "png", "jpg"])
def test_ocr_formats_preserve_structured_extraction(monkeypatch, tmp_path, kind):
    class Document:
        def export_to_text(self):
            return "recognized content"

    document = Document()

    class Converter:
        def convert(self, path):
            assert path == tmp_path / f"source.{kind}"
            return type("Result", (), {"document": document})()

    monkeypatch.setattr(processing, "docling_converter", lambda: Converter())
    text, structured = processing.extract(tmp_path / f"source.{kind}", kind)
    assert text == "recognized content"
    assert structured is document


def test_ocr_no_recognized_text_is_a_failure(monkeypatch, tmp_path):
    class Document:
        def export_to_text(self):
            return "  "

    class Converter:
        def convert(self, path):
            return type("Result", (), {"document": Document()})()

    monkeypatch.setattr(processing, "docling_converter", lambda: Converter())
    with pytest.raises(InvalidDocument, match="No readable text"):
        processing.extract(tmp_path / "blank.png", "png")


def test_partial_docling_conversion_is_not_marked_complete(monkeypatch, tmp_path):
    class Converter:
        def convert(self, path):
            status = type("Status", (), {"name": "PARTIAL_SUCCESS"})()
            return type("Result", (), {"status": status})()

    monkeypatch.setattr(processing, "docling_converter", lambda: Converter())
    with pytest.raises(InvalidDocument, match="completely extracted"):
        processing.extract(tmp_path / "partial.pdf", "pdf")
