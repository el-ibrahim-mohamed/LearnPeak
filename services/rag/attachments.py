"""
Prepares chat attachments for Gemini and tracks their expiry.
"""

import re
import zipfile
from datetime import datetime, timedelta, timezone
from io import BytesIO
from typing import Optional
from xml.etree import ElementTree

# Gemini deletes uploaded files after 48 hours; stop one hour earlier.
FILE_LIFETIME = timedelta(hours=47)

_NATIVE_TYPES = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}
_TEXT_TYPES = ("txt", "md", "csv", "json")
_OFFICE_TYPES = ("docx", "pptx", "xlsx")

_MAX_XML_BYTES = 30 * 1024 * 1024
_MAX_TEXT_CHARS = 200_000


def prepare_attachment(file_name: str, data: bytes) -> tuple[bytes, str, str]:
    """
    Returns (bytes_to_upload, mime_type, category).

    The type comes from the extension because browsers report it inconsistently.
    Word, PowerPoint and Excel files are converted to plain text, since Gemini
    does not accept them directly. Raises ValueError if the file cannot be used.
    """
    extension = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""

    if extension in _NATIVE_TYPES:
        mime_type = _NATIVE_TYPES[extension]
        category = "pdf" if extension == "pdf" else "image"
        return data, mime_type, category

    if extension in _TEXT_TYPES:
        category = "code" if extension in ("json", "csv") else "document"
        return data, "text/plain", category

    if extension in _OFFICE_TYPES:
        text = _office_to_text(extension, data).strip()
        if not text:
            raise ValueError(f"No readable text found in {file_name}.")
        return text[:_MAX_TEXT_CHARS].encode("utf-8"), "text/plain", "document"

    raise ValueError(f"Unsupported file type: {file_name}")


def is_expired(file_info: dict, message_timestamp: Optional[str] = None) -> bool:
    """True when the Gemini copy of this file can no longer be used."""
    stamp = file_info.get("uploaded_at") or message_timestamp
    if not stamp:
        return False

    try:
        # A timestamp without a zone is read as server local time.
        uploaded_at = datetime.fromisoformat(stamp).astimezone()
    except ValueError:
        return False

    return datetime.now(timezone.utc) - uploaded_at >= FILE_LIFETIME


# ---------------------------------------------------------
# Office files (they are ZIP archives of XML)
# ---------------------------------------------------------


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _office_to_text(extension: str, data: bytes) -> str:
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            if sum(i.file_size for i in archive.infolist() if i.filename.endswith(".xml")) > _MAX_XML_BYTES:
                raise ValueError("The document is too large to read.")

            if extension == "docx":
                return _paragraphs(archive.read("word/document.xml"))
            if extension == "pptx":
                return _pptx_text(archive)
            return _xlsx_text(archive)
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as error:
        raise ValueError(f"The file could not be read: {error}") from error


def _paragraphs(xml: bytes) -> str:
    """Text of a Word or PowerPoint XML part, one line per paragraph."""
    lines = []
    for element in ElementTree.fromstring(xml).iter():
        if _local(element.tag) == "p":
            line = "".join(
                node.text or "" for node in element.iter() if _local(node.tag) == "t"
            )
            if line.strip():
                lines.append(line)
    return "\n".join(lines)


def _numbered_parts(archive: zipfile.ZipFile, pattern: str) -> list[str]:
    found = [(re.fullmatch(pattern, name), name) for name in archive.namelist()]
    return [name for match, name in sorted(
        ((m, n) for m, n in found if m), key=lambda item: int(item[0].group(1))
    )]


def _pptx_text(archive: zipfile.ZipFile) -> str:
    slides = _numbered_parts(archive, r"ppt/slides/slide(\d+)\.xml")
    return "\n\n".join(
        f"--- Slide {number} ---\n{_paragraphs(archive.read(name))}"
        for number, name in enumerate(slides, 1)
    )


def _xlsx_text(archive: zipfile.ZipFile) -> str:
    shared: list[str] = []
    if "xl/sharedStrings.xml" in archive.namelist():
        root = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
        shared = [
            "".join(n.text or "" for n in item.iter() if _local(n.tag) == "t")
            for item in root
        ]

    sheets = []
    for number, name in enumerate(
        _numbered_parts(archive, r"xl/worksheets/sheet(\d+)\.xml"), 1
    ):
        rows = []
        for row in ElementTree.fromstring(archive.read(name)).iter():
            if _local(row.tag) != "row":
                continue

            cells: dict[int, str] = {}
            for position, cell in enumerate(row):
                letters = re.match(r"[A-Z]+", cell.get("r", ""))
                column = position
                if letters:
                    column = 0
                    for letter in letters.group(0):
                        column = column * 26 + ord(letter) - ord("A") + 1
                    column -= 1

                if cell.get("t") == "inlineStr":
                    value = "".join(
                        n.text or "" for n in cell.iter() if _local(n.tag) == "t"
                    )
                else:
                    value = next(
                        (n.text or "" for n in cell if _local(n.tag) == "v"), ""
                    )
                    if cell.get("t") == "s" and value.isdigit():
                        value = shared[int(value)]

                if value and column < 200:
                    cells[column] = value

            if cells:
                rows.append(
                    " | ".join(cells.get(i, "") for i in range(max(cells) + 1))
                )

        if rows:
            sheets.append(f"--- Sheet {number} ---\n" + "\n".join(rows))

    return "\n\n".join(sheets)
