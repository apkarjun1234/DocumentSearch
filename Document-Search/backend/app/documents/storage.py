import csv
import hashlib
import re
import stat
from io import StringIO
from pathlib import Path
from typing import BinaryIO
from uuid import UUID
from zipfile import BadZipFile, ZipFile

from app.documents.formats import SUPPORTED_EXTENSIONS, get_format, supported_list_label

DOCX_REQUIRED = {"[Content_Types].xml", "word/document.xml"}
XLSX_REQUIRED = {"[Content_Types].xml", "xl/workbook.xml"}
PPTX_REQUIRED = {"[Content_Types].xml", "ppt/presentation.xml"}
ZIP_KINDS = {"docx": DOCX_REQUIRED, "xlsx": XLSX_REQUIRED, "pptx": PPTX_REQUIRED}
MANAGED_FILE = re.compile(
    r"([a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})"
    r"\.(?:" + "|".join(SUPPORTED_EXTENSIONS) + r"|part|preview\.txt|preview\.part)"
)
TEXT_ENCODINGS = {"txt", "md", "csv", "tsv", "json", "html", "xml"}


class InvalidDocument(ValueError):
    pass


class DocumentTooLarge(InvalidDocument):
    pass


def filename_parts(filename: str) -> tuple[str, str]:
    name = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not name or len(name) > 255 or any(ord(char) < 32 for char in name):
        raise InvalidDocument("Invalid document name.")
    extension = Path(name).suffix.lower().lstrip(".")
    fmt = get_format(extension)
    if fmt is None:
        raise InvalidDocument(
            f"Choose a supported document ({supported_list_label()})."
        )
    return name, fmt.name


def validate_relative_path(path: str, name: str) -> str:
    parts = path.split("/")
    if (
        len(path) > 2048
        or any(char in path for char in ("\\", ":"))
        or any(ord(char) < 32 or ord(char) == 127 for char in path)
        or any(part.strip() in ("", ".", "..") for part in parts)
        or parts[-1].strip() != name
    ):
        raise InvalidDocument("Invalid folder-relative path.")
    return path


def _validate_zip(target: Path, kind: str, limit: int) -> None:
    required = ZIP_KINDS[kind]
    try:
        with ZipFile(target) as package:
            names = set(package.namelist())
            if not required <= names:
                raise InvalidDocument(
                    f"The file is not a valid {kind.upper()} document."
                )
            expanded_limit = max(25 * 1024 * 1024, 10 * limit)
            expanded = 0
            for entry in package.infolist():
                name = entry.filename
                normalized = name.replace("\\", "/")
                if (
                    name.startswith("/")
                    or name.startswith("\\")
                    or ".." in normalized.split("/")
                ):
                    raise InvalidDocument("The archive contains an unsafe path.")
                if entry.file_size > expanded_limit:
                    raise DocumentTooLarge("The expanded document is too large.")
                expanded += entry.file_size
                if expanded > expanded_limit:
                    raise DocumentTooLarge("The expanded document is too large.")
    except BadZipFile as exc:
        raise InvalidDocument(f"The {kind.upper()} document is corrupt.") from exc


def _validate_text(target: Path, kind: str) -> str:
    try:
        text = target.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InvalidDocument("Text documents must use UTF-8 encoding.") from exc
    if "\x00" in text:
        raise InvalidDocument("Text documents must contain plain text.")
    if kind in {"json", "xml", "html", "csv", "tsv"} and not text.strip():
        raise InvalidDocument("The document is empty.")
    if kind == "json":
        import json

        try:
            json.loads(text)
        except json.JSONDecodeError as exc:
            raise InvalidDocument("The JSON document is malformed.") from exc
    if kind == "xml":
        from defusedxml import ElementTree
        from defusedxml.common import DefusedXmlException

        try:
            ElementTree.fromstring(text, forbid_dtd=True, forbid_entities=True)
        except (ElementTree.ParseError, DefusedXmlException) as exc:
            raise InvalidDocument("The XML document is malformed or unsafe.") from exc
    # HTML fragments are accepted at upload; extraction validates visible text.
    if kind in {"csv", "tsv"}:
        delimiter = "\t" if kind == "tsv" else ","
        try:
            rows = list(csv.reader(StringIO(text), delimiter=delimiter))
        except csv.Error as exc:
            raise InvalidDocument(f"The {kind.upper()} document is malformed.") from exc
        if not any(any(cell.strip() for cell in row) for row in rows):
            raise InvalidDocument("The document contains no readable rows.")
    return text


def stage(source: BinaryIO, target: Path, kind: str, limit: int) -> tuple[str, int]:
    size = 0
    digest = hashlib.sha256()
    with target.open("xb") as output:
        while data := source.read(1024 * 1024):
            size += len(data)
            if size > limit:
                raise DocumentTooLarge(
                    "The document exceeds the configured size limit."
                )
            digest.update(data)
            output.write(data)
    if not size:
        raise InvalidDocument("The document is empty.")
    if kind == "pdf":
        with target.open("rb") as pdf:
            if not pdf.read(5) == b"%PDF-":
                raise InvalidDocument("The file does not have a PDF header.")
    if kind in ZIP_KINDS:
        _validate_zip(target, kind, limit)
    if kind in {"png", "jpg"}:
        from PIL import Image, UnidentifiedImageError

        try:
            with Image.open(target) as image:
                if image.format != {"png": "PNG", "jpg": "JPEG"}[kind]:
                    raise InvalidDocument(
                        "The image format does not match its extension."
                    )
                if image.width * image.height > 40_000_000:
                    raise DocumentTooLarge("The image exceeds the 40 megapixel limit.")
                image.verify()
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
            raise InvalidDocument("The image is corrupt or unreadable.") from exc
    if kind in TEXT_ENCODINGS:
        _validate_text(target, kind)
    return digest.hexdigest(), size


def original(root: Path, document_id: UUID, kind: str) -> Path:
    return root / f"{document_id}.{kind}"


def preview_text(root: Path, document_id: UUID) -> Path:
    return root / f"{document_id}.preview.txt"


def remove_abandoned_files(root: Path, active: set[str]) -> None:
    for path in root.iterdir():
        match = MANAGED_FILE.fullmatch(path.name)
        if (
            match and not is_link(path) and path.is_file()
            and not (path.suffix != ".part" and match[1] in active)
        ):
            path.unlink(missing_ok=True)


def is_link(path: Path) -> bool:
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def is_regular_file(path: Path) -> bool:
    try:
        return not is_link(path) and path.is_file()
    except FileNotFoundError:
        return False
