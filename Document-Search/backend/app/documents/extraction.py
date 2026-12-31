from __future__ import annotations

import csv
import json
import re
from html.parser import HTMLParser
from io import StringIO
from pathlib import Path

from defusedxml import ElementTree
from openpyxl import load_workbook

from app.documents.storage import InvalidDocument

MAX_PREVIEW_CHARS = 300_000
MAX_JSON_NODES = 500_000
MAX_XML_NODES = 500_000
MAX_XLSX_CELLS = 1_000_000
MAX_INDEX_CHARS = 50_000_000


def _normalize_text(value: str) -> str:
    return value.replace("\r\n", "\n").replace("\r", "\n").strip()


def preview_text_content(text: str) -> str:
    if len(text) <= MAX_PREVIEW_CHARS:
        return text
    return text[:MAX_PREVIEW_CHARS] + "\n\n[Preview truncated]"


def _read_text(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InvalidDocument("Text documents must use UTF-8 encoding.") from exc
    if "\x00" in text:
        raise InvalidDocument("Text documents must contain plain text.")
    return text


def extract_text_plain(path: Path, kind: str) -> str:
    text = _normalize_text(_read_text(path))
    if not text:
        raise InvalidDocument("No readable text was found.")
    return text


def _rows_to_text(rows: list[list[str]], source_name: str | None = None) -> str:
    cleaned = [[cell.strip() for cell in row] for row in rows]
    cleaned = [row for row in cleaned if any(cell for cell in row)]
    if not cleaned:
        raise InvalidDocument("The document contains no readable rows.")
    headers = cleaned[0]
    lines: list[str] = []
    if source_name:
        lines.append(source_name)
    if len(cleaned) == 1:
        lines.append(" | ".join(headers))
        return "\n".join(lines).strip()
    lines.append("Headers: " + " | ".join(headers))
    for index, row in enumerate(cleaned[1:], start=1):
        pairs = []
        for col in range(max(len(headers), len(row))):
            header = headers[col] if col < len(headers) else ""
            value = row[col].strip() if col < len(row) else ""
            label = header.strip() or f"Column {col + 1}"
            if value:
                pairs.append(f"{label}: {value}")
        if not pairs:
            continue
        lines.append(f"Row {index}")
        lines.extend(pairs)
        lines.append("")
    result = "\n".join(lines).strip()
    if not result:
        raise InvalidDocument("The document contains no readable rows.")
    return result


def extract_csv_like(path: Path, delimiter: str) -> str:
    text = _read_text(path)
    try:
        rows = list(csv.reader(StringIO(text), delimiter=delimiter))
    except csv.Error as exc:
        label = "TSV" if delimiter == "\t" else "CSV"
        raise InvalidDocument(f"The {label} document is malformed.") from exc
    return _rows_to_text(rows)


def extract_xlsx(path: Path) -> str:
    try:
        workbook = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:
        raise InvalidDocument("The XLSX document could not be read.") from exc
    try:
        formulas = load_workbook(path, read_only=True, data_only=False)
    except Exception as exc:
        workbook.close()
        raise InvalidDocument("The XLSX document could not be read.") from exc
    parts: list[str] = []
    cells_seen = 0
    try:
        for sheet, formula_sheet in zip(
            workbook.worksheets, formulas.worksheets, strict=True
        ):
            rows: list[list[str]] = []
            for row, formula_row in zip(
                sheet.iter_rows(values_only=True),
                formula_sheet.iter_rows(values_only=True),
                strict=True,
            ):
                cells_seen += len(row)
                if cells_seen > MAX_XLSX_CELLS:
                    raise InvalidDocument(
                        "Spreadsheet exceeds the safe indexing limit."
                    )
                values = []
                for value, formula in zip(row, formula_row, strict=True):
                    rendered = "" if value is None else str(value).strip()
                    if isinstance(formula, str) and formula.startswith("="):
                        rendered = f"{rendered} (formula: {formula})".strip()
                    values.append(rendered)
                if any(values):
                    rows.append(values)
            if rows:
                parts.append(_rows_to_text(rows, source_name=f"Sheet: {sheet.title}"))
    finally:
        workbook.close()
        formulas.close()
    text = "\n\n".join(parts).strip()
    if not text:
        raise InvalidDocument("The spreadsheet contains no readable values.")
    return text


class _HTMLTextExtractor(HTMLParser):
    BLOCK_TAGS = {
        "p", "div", "section", "article", "main", "header", "footer", "li", "ul", "ol",
        "table", "thead", "tbody", "tfoot", "tr", "td", "th", "pre", "blockquote",
        "h1", "h2", "h3", "h4", "h5", "h6", "br", "hr", "title",
    }
    SKIP_TAGS = {"script", "style", "noscript", "template", "svg", "math"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._parts: list[str] = []
        self._title_parts: list[str] = []
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if tag == "title":
            self._in_title = True
        if tag == "li":
              self._parts.append("\n- ")
        elif tag in {"br", "hr"} or tag in self.BLOCK_TAGS:
            self._parts.append("\n")
        if tag == "td":
            self._parts.append("\t")
        if tag == "meta":
            data = {k.lower(): (v or "") for k, v in attrs}
            name = (data.get("name") or data.get("property") or "").strip()
            content = data.get("content", "").strip()
            if name and content and name.lower() in {
                "description",
                "author",
                "keywords",
            }:
                self._parts.append(f"\n{name}: {content}\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if self._skip_depth:
            return
        if tag == "title":
            self._in_title = False
            title = "".join(self._title_parts).strip()
            if title:
                self._parts.insert(0, f"Title: {title}\n")
        if tag in self.BLOCK_TAGS:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        text = data.replace("\xa0", " ")
        if not text.strip():
            return
        if self._in_title:
            self._title_parts.append(text)
        self._parts.append(re.sub(r"\s+", " ", text))

    def get_text(self) -> str:
        text = "".join(self._parts)
        text = re.sub(r"[ \t]+\n", "\n", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        text = re.sub(r"[ \t]{2,}", " ", text)
        return text.strip()


def extract_html(path: Path) -> str:
    raw = _read_text(path)
    parser = _HTMLTextExtractor()
    try:
        parser.feed(raw)
        parser.close()
    except Exception as exc:
        raise InvalidDocument("The HTML document could not be parsed.") from exc
    text = parser.get_text()
    if not text:
        raise InvalidDocument("No readable text was found in the HTML document.")
    return text


def _json_lines(
    value: object,
    prefix: str = "$",
    lines: list[str] | None = None,
    count: list[int] | None = None,
) -> list[str]:
    lines = [] if lines is None else lines
    count = [0] if count is None else count
    if count[0] >= MAX_JSON_NODES:
        raise InvalidDocument("JSON exceeds the safe indexing limit.")
    count[0] += 1
    if isinstance(value, dict):
        if not value:
            lines.append(f"{prefix}: {{}}")
            return lines
        for key, item in value.items():
            key_text = str(key).strip() or "<empty>"
            _json_lines(item, f"{prefix}.{key_text}", lines, count)
    elif isinstance(value, list):
        if not value:
            lines.append(f"{prefix}: []")
            return lines
        for index, item in enumerate(value):
            _json_lines(item, f"{prefix}[{index}]", lines, count)
    else:
        rendered = "" if value is None else str(value).strip()
        lines.append(f"{prefix}: {rendered}" if rendered else f"{prefix}: null")
    return lines


def extract_json(path: Path) -> str:
    raw = _read_text(path)
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise InvalidDocument("The JSON document is malformed.") from exc
    text = "\n".join(_json_lines(value)).strip()
    if not text:
        raise InvalidDocument("The JSON document contains no readable values.")
    return text


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def extract_xml(path: Path) -> str:
    raw = _read_text(path)
    upper = raw.upper()
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
        raise InvalidDocument("XML documents with DTD or entities are not allowed.")
    try:
        root = ElementTree.fromstring(raw)
    except ElementTree.ParseError as exc:
        raise InvalidDocument("The XML document is malformed.") from exc
    lines: list[str] = []
    count = 0

    def walk(node: ElementTree.Element, path_parts: list[str]) -> None:
        nonlocal count
        if count >= MAX_XML_NODES:
            raise InvalidDocument("XML exceeds the safe indexing limit.")
        count += 1
        name = _local_name(node.tag).strip() or "node"
        current = [*path_parts, name]
        label = "/".join(current)
        attrs = {
            _local_name(k): v.strip()
            for k, v in node.attrib.items()
            if str(v).strip()
        }
        if attrs:
            rendered = ", ".join(f"{k}={v}" for k, v in attrs.items())
            lines.append(f"{label} [{rendered}]")
        text = (node.text or "").strip()
        if text:
            lines.append(f"{label}: {text}")
        for child in list(node):
            walk(child, current)
            tail = (child.tail or "").strip()
            if tail:
                count += 1
                lines.append(f"{label}: {tail}")

    walk(root, [])
    text = "\n".join(line for line in lines if line).strip()
    if not text:
        raise InvalidDocument("The XML document contains no readable values.")
    return text


def extract_structured_text(path: Path, kind: str) -> str:
    if kind in {"txt", "md"}:
        text = extract_text_plain(path, kind)
    elif kind == "csv":
        text = extract_csv_like(path, ",")
    elif kind == "tsv":
        text = extract_csv_like(path, "\t")
    elif kind == "xlsx":
        text = extract_xlsx(path)
    elif kind == "html":
        text = extract_html(path)
    elif kind == "json":
        text = extract_json(path)
    elif kind == "xml":
        text = extract_xml(path)
    else:
        raise InvalidDocument("Unsupported document format.")
    if not text.strip():
        raise InvalidDocument("No readable text was found.")
    if len(text) > MAX_INDEX_CHARS:
        raise InvalidDocument("Extracted text exceeds the safe indexing limit.")
    return text
