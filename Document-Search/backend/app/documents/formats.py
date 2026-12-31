from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DocumentFormat:
    name: str
    extensions: tuple[str, ...]
    media_type: str
    parser: str


FORMATS: tuple[DocumentFormat, ...] = (
    DocumentFormat("pdf", ("pdf",), "application/pdf", "docling"),
    DocumentFormat("png", ("png",), "image/png", "docling"),
    DocumentFormat("jpg", ("jpg", "jpeg"), "image/jpeg", "docling"),
    DocumentFormat(
        "docx",
        ("docx",),
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "docling",
    ),
    DocumentFormat("txt", ("txt",), "text/plain; charset=utf-8", "text"),
    DocumentFormat(
        "xlsx",
        ("xlsx",),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "xlsx",
    ),
    DocumentFormat("csv", ("csv",), "text/csv; charset=utf-8", "csv"),
    DocumentFormat("md", ("md", "markdown"), "text/markdown; charset=utf-8", "text"),
    DocumentFormat("json", ("json",), "application/json; charset=utf-8", "json"),
    DocumentFormat("html", ("html", "htm"), "text/html; charset=utf-8", "html"),
    DocumentFormat(
        "pptx",
        ("pptx",),
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "docling",
    ),
    DocumentFormat("xml", ("xml",), "application/xml; charset=utf-8", "xml"),
    DocumentFormat("tsv", ("tsv",), "text/tab-separated-values; charset=utf-8", "tsv"),
)

BY_EXTENSION = {extension: fmt for fmt in FORMATS for extension in fmt.extensions}
SUPPORTED_EXTENSIONS = tuple(BY_EXTENSION)
ACCEPT = ",".join(f".{ext}" for ext in SUPPORTED_EXTENSIONS)
MAX_FORMAT_LENGTH = max(len(fmt.name) for fmt in FORMATS)


def get_format(extension: str) -> DocumentFormat | None:
    return BY_EXTENSION.get(extension.lower().lstrip("."))


def is_supported_filename(name: str) -> bool:
    lower = name.lower().rsplit(".", 1)
    return len(lower) == 2 and lower[1] in BY_EXTENSION


def supported_list_label() -> str:
    labels = [fmt.name.upper() for fmt in FORMATS]
    return ", ".join(labels[:-1]) + f", and {labels[-1]}"
