import json
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from openpyxl import Workbook

from app.documents.extraction import extract_structured_text, preview_text_content
from app.documents.storage import (
    DocumentTooLarge,
    InvalidDocument,
    filename_parts,
    stage,
)


def _xlsx_bytes() -> bytes:
    buf = BytesIO()
    wb = Workbook()
    ws = wb.active
    ws.title = "Inventory"
    ws.append(["Item", "Qty"])
    ws.append(["Widget", 3])
    wb.save(buf)
    return buf.getvalue()


def _pptx_bytes() -> bytes:
    buf = BytesIO()
    with ZipFile(buf, "w", compression=ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("ppt/presentation.xml", "<p:presentation/>")
    return buf.getvalue()


def test_filename_parts_accepts_new_formats() -> None:
    assert filename_parts("report.MD")[1] == "md"
    assert filename_parts("data.markdown")[1] == "md"
    assert filename_parts("table.tsv")[1] == "tsv"


def test_stage_accepts_new_text_formats(tmp_path: Path) -> None:
    cases = {
        "csv": b"name,age\nAlice,30\n",
        "tsv": b"name\tage\nAlice\t30\n",
        "json": b'{"name":"Alice","age":30}',
        "xml": b"<person><name>Alice</name></person>",
        "html": b"<html><body><h1>Hello</h1><p>World</p></body></html>",
        "md": b"# Title\n\nBody",
    }
    for kind, content in cases.items():
        digest, size = stage(
            BytesIO(content), tmp_path / f"f.{kind}.part", kind, 1024
        )
        assert len(digest) == 64
        assert size == len(content)


def test_stage_accepts_xlsx_and_pptx(tmp_path: Path) -> None:
    xlsx = _xlsx_bytes()
    digest, size = stage(BytesIO(xlsx), tmp_path / "x.part", "xlsx", 5 * 1024 * 1024)
    assert size == len(xlsx)
    pptx = _pptx_bytes()
    digest, size = stage(BytesIO(pptx), tmp_path / "p.part", "pptx", 1024 * 1024)
    assert size == len(pptx)


@pytest.mark.parametrize(
    ("kind", "content"),
    [
        ("json", b"{bad json"),
        ("xml", b"<root><unclosed>"),
        ("csv", b""),
        ("txt", b"\xff\xfe\x00\x00"),
    ],
)
def test_stage_rejects_malformed_or_empty_new_formats(
    tmp_path: Path, kind: str, content: bytes
) -> None:
    with pytest.raises(InvalidDocument):
        stage(BytesIO(content), tmp_path / f"bad.{kind}.part", kind, 1024)


def test_stage_accepts_html_fragment(tmp_path: Path) -> None:
    # HTML fragments are accepted at upload; extraction enforces readable content.
    digest, size = stage(
        BytesIO(b"<html><body><p>ok</p></body></html>"),
        tmp_path / "ok.html.part",
        "html",
        1024,
    )
    assert size > 0 and len(digest) == 64


def test_stage_rejects_oversized_expanded_xlsx(tmp_path: Path) -> None:
    # craft a zip whose declared expanded size is huge
    buf = BytesIO()
    with ZipFile(buf, "w", compression=ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("xl/workbook.xml", "A" * 2000)
    data = buf.getvalue()
    with pytest.raises(DocumentTooLarge):
        stage(BytesIO(data), tmp_path / "big.part", "xlsx", 100)


def test_extract_csv_preserves_headers(tmp_path: Path) -> None:
    p = tmp_path / "data.csv"
    p.write_text("name,age\nAlice,30\nBob,25\n", encoding="utf-8")
    text = extract_structured_text(p, "csv")
    assert "name: Alice" in text
    assert "age: 30" in text
    assert "Row 1" in text


def test_extract_tsv_preserves_headers(tmp_path: Path) -> None:
    p = tmp_path / "data.tsv"
    p.write_text("name\tage\nAlice\t30\n", encoding="utf-8")
    text = extract_structured_text(p, "tsv")
    assert "name: Alice" in text
    assert "age: 30" in text


def test_extract_json_preserves_keys_and_hierarchy(tmp_path: Path) -> None:
    p = tmp_path / "data.json"
    payload = {"user": {"name": "Alice", "roles": ["admin"]}}
    p.write_text(json.dumps(payload), encoding="utf-8")
    text = extract_structured_text(p, "json")
    assert "$.user.name: Alice" in text
    assert "$.user.roles[0]: admin" in text


def test_extract_xml_preserves_structure(tmp_path: Path) -> None:
    p = tmp_path / "data.xml"
    p.write_text(
        "<order id='1'><item sku='A1'>Widget</item></order>", encoding="utf-8"
    )
    text = extract_structured_text(p, "xml")
    assert "order [id=1]" in text
    assert "order/item [sku=A1]" in text
    assert "order/item: Widget" in text


def test_extract_html_excludes_script_style_and_keeps_text(
    tmp_path: Path,
) -> None:
    p = tmp_path / "page.html"
    p.write_text(
        "<html><head><title>My Page</title><style>body{}</style>"
        "<script>alert(1)</script></head>"
        "<body><h1>Hello</h1><p>Visible content</p></body></html>",
        encoding="utf-8",
    )
    text = extract_structured_text(p, "html")
    assert "Title: My Page" in text
    assert "Hello" in text
    assert "Visible content" in text
    assert "alert(1)" not in text
    assert "body{}" not in text


def test_extract_xlsx_preserves_sheet_and_headers(tmp_path: Path) -> None:
    p = tmp_path / "book.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Inventory"
    ws.append(["Item", "Qty"])
    ws.append(["Widget", 3])
    wb.save(p)
    text = extract_structured_text(p, "xlsx")
    assert "Sheet: Inventory" in text
    assert "Item: Widget" in text
    assert "Qty: 3" in text


def test_extract_rejects_malformed_json_xml(tmp_path: Path) -> None:
    p = tmp_path / "bad.json"
    p.write_text("{bad", encoding="utf-8")
    with pytest.raises(InvalidDocument):
        extract_structured_text(p, "json")
    p2 = tmp_path / "bad.xml"
    p2.write_text("<root>", encoding="utf-8")
    with pytest.raises(InvalidDocument):
        extract_structured_text(p2, "xml")


@pytest.mark.parametrize("kind", ["txt", "md", "html", "json", "xml", "csv", "tsv"])
def test_extraction_keeps_content_beyond_preview_limit(
    tmp_path: Path, kind: str
) -> None:
    marker = "unique_end_marker"
    padding = "a" * 310_000
    content = {
        "txt": padding + marker,
        "md": padding + marker,
        "html": f"<p>{padding}</p><p>{marker}</p>",
        "json": json.dumps({"padding": padding, "last": marker}),
        "xml": f"<root><padding>{padding}</padding><last>{marker}</last></root>",
        "csv": "field\n" + ("a" * 1000 + "\n") * 310 + marker,
        "tsv": "field\n" + ("a" * 1000 + "\n") * 310 + marker,
    }[kind]
    path = tmp_path / f"large.{kind}"
    path.write_text(content, encoding="utf-8")
    extracted = extract_structured_text(path, kind)
    assert marker in extracted
    assert "[Preview truncated]" in preview_text_content(extracted)


def test_structured_extraction_rejects_excess_nodes(tmp_path, monkeypatch):
    from app.documents import extraction

    monkeypatch.setattr(extraction, "MAX_JSON_NODES", 2)
    path = tmp_path / "large.json"
    path.write_text('[1, 2, 3]', encoding="utf-8")
    with pytest.raises(InvalidDocument, match="safe indexing limit"):
        extract_structured_text(path, "json")


def test_xlsx_indexes_rows_and_columns_after_old_limits(tmp_path: Path) -> None:
    path = tmp_path / "large.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["name"])
    for i in range(2001):
        sheet.append([f"item {i}"])
    sheet.cell(row=2002, column=81, value="last-column-marker")
    workbook.save(path)
    text = extract_structured_text(path, "xlsx")
    assert "item 2000" in text
    assert "Column 81: last-column-marker" in text


def test_xlsx_keeps_formulas_without_cached_values(tmp_path: Path) -> None:
    path = tmp_path / "formula.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["total"])
    sheet.append(["=SUM(1,2)"])
    workbook.save(path)
    assert "formula: =SUM(1,2)" in extract_structured_text(path, "xlsx")


@pytest.mark.parametrize("content", [
    b'<!DOCTYPE root [<!ENTITY e "secret">]><root>&e;</root>',
    b'<!DOCTYPE root SYSTEM "file:///not-readable"><root/>',
    b'<root><unclosed></root>',
])
def test_xml_upload_rejects_dtd_entities_and_malformed_input(
    tmp_path: Path, content: bytes
) -> None:
    with pytest.raises(InvalidDocument):
        stage(BytesIO(content), tmp_path / "unsafe.part", "xml", 4096)
