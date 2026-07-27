import csv
import hashlib
import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import PurePath

from django.conf import settings
from django.core.exceptions import ValidationError

DOCX_MIME = (
    "application/vnd.openxmlformats-officedocument."
    "wordprocessingml.document"
)
XLSX_MIME = (
    "application/vnd.openxmlformats-officedocument."
    "spreadsheetml.sheet"
)

ALLOWED_DOCUMENT_TYPES = {
    ".pdf": frozenset({"application/pdf"}),
    ".docx": frozenset({DOCX_MIME}),
    ".xlsx": frozenset({XLSX_MIME}),
    ".csv": frozenset(
        {
            "text/csv",
            "application/csv",
            "application/vnd.ms-excel",
        }
    ),
    ".jpg": frozenset({"image/jpeg"}),
    ".jpeg": frozenset({"image/jpeg"}),
    ".png": frozenset({"image/png"}),
}

CONTROL_CHARACTER_PATTERN = re.compile(r"[\x00-\x1f\x7f]")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_END = b"IEND\xaeB`\x82"
JPEG_START = b"\xff\xd8\xff"
JPEG_END = b"\xff\xd9"


class DocumentUploadValidationError(ValidationError):
    def __init__(self, code, message):
        self.code = code
        self.safe_message = message
        super().__init__({"file": message})


@dataclass(frozen=True)
class ValidatedDocumentUpload:
    original_filename: str
    extension: str
    reported_content_type: str
    detected_content_type: str
    size_bytes: int
    sha256: str
    content: bytes


def _fail(code, message):
    raise DocumentUploadValidationError(code, message)


def sanitize_document_filename(filename):
    raw_name = str(filename or "").replace("\\", "/")
    basename = PurePath(raw_name).name
    basename = CONTROL_CHARACTER_PATTERN.sub("_", basename).strip()
    basename = basename.strip(". ")
    if not basename:
        _fail("invalid_filename", "A valid filename is required.")
    if len(basename) > 255:
        _fail(
            "invalid_filename",
            "The filename must contain at most 255 characters.",
        )
    return basename


def _read_upload(uploaded_file, maximum_size):
    reported_size = getattr(uploaded_file, "size", None)
    if reported_size is not None:
        try:
            reported_size = int(reported_size)
        except (TypeError, ValueError):
            _fail("invalid_file_size", "The reported file size is invalid.")
        if reported_size < 0:
            _fail("invalid_file_size", "The reported file size is invalid.")
        if reported_size > maximum_size:
            _fail(
                "file_too_large",
                f"Files may not exceed {maximum_size} bytes.",
            )

    chunks = getattr(uploaded_file, "chunks", None)
    if callable(chunks):
        iterator = chunks()
    else:
        read = getattr(uploaded_file, "read", None)
        if not callable(read):
            _fail("file_required", "A file is required.")
        iterator = iter(lambda: read(64 * 1024), b"")

    collected = bytearray()
    digest = hashlib.sha256()
    actual_size = 0
    for chunk in iterator:
        if not isinstance(chunk, (bytes, bytearray, memoryview)):
            _fail("invalid_file_content", "The uploaded file is invalid.")
        binary_chunk = bytes(chunk)
        actual_size += len(binary_chunk)
        if actual_size > maximum_size:
            _fail(
                "file_too_large",
                f"Files may not exceed {maximum_size} bytes.",
            )
        digest.update(binary_chunk)
        collected.extend(binary_chunk)

    if actual_size == 0:
        _fail("file_empty", "Empty files are not allowed.")
    if reported_size is not None and reported_size != actual_size:
        _fail(
            "file_size_mismatch",
            "The reported file size does not match the uploaded content.",
        )
    return bytes(collected), actual_size, digest.hexdigest()


def _validate_pdf(content):
    if not content.startswith(b"%PDF-") or b"%%EOF" not in content[-2048:]:
        _fail(
            "file_signature_mismatch",
            "The file content does not match its PDF extension.",
        )
    return "application/pdf"


def _validate_office_zip(content, extension):
    required_member = (
        "word/document.xml" if extension == ".docx" else "xl/workbook.xml"
    )
    required_content_type = (
        "application/vnd.openxmlformats-officedocument."
        "wordprocessingml.document.main+xml"
        if extension == ".docx"
        else (
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet.main+xml"
        )
    )
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            if len(archive.infolist()) > 10000:
                raise KeyError
            names = set(archive.namelist())
            if "[Content_Types].xml" not in names or required_member not in names:
                raise KeyError
            content_types_info = archive.getinfo("[Content_Types].xml")
            if content_types_info.file_size > 1024 * 1024:
                raise KeyError
            content_types = archive.read("[Content_Types].xml")
    except (KeyError, OSError, RuntimeError, zipfile.BadZipFile):
        _fail(
            "file_signature_mismatch",
            "The file content does not match its Office document extension.",
        )
    if required_content_type.encode("ascii") not in content_types:
        _fail(
            "file_signature_mismatch",
            "The Office document content type is invalid.",
        )
    return DOCX_MIME if extension == ".docx" else XLSX_MIME


def _validate_csv(content):
    if b"\x00" in content:
        _fail(
            "file_signature_mismatch",
            "CSV files must contain text, not binary data.",
        )
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        _fail("invalid_csv", "CSV files must use UTF-8 text encoding.")
    if any(
        ord(character) < 32 and character not in "\t\r\n"
        for character in text
    ):
        _fail(
            "file_signature_mismatch",
            "CSV files must not contain binary control characters.",
        )
    has_value = False
    try:
        for row in csv.reader(io.StringIO(text), strict=True):
            if any(field.strip() for field in row):
                has_value = True
    except csv.Error:
        _fail("invalid_csv", "The CSV file could not be parsed.")
    if not has_value:
        _fail("invalid_csv", "The CSV file must contain at least one value.")
    return "text/csv"


def _validate_image(content, extension):
    if extension in {".jpg", ".jpeg"}:
        if not content.startswith(JPEG_START) or not content.endswith(JPEG_END):
            _fail(
                "file_signature_mismatch",
                "The file content does not match its JPEG extension.",
            )
        return "image/jpeg"
    if not content.startswith(PNG_SIGNATURE) or PNG_END not in content[-32:]:
        _fail(
            "file_signature_mismatch",
            "The file content does not match its PNG extension.",
        )
    return "image/png"


def validate_document_upload(uploaded_file, *, maximum_size=None):
    if uploaded_file is None:
        _fail("file_required", "A file is required.")
    maximum_size = maximum_size or settings.DOCUMENT_MAX_UPLOAD_BYTES
    filename = sanitize_document_filename(
        getattr(uploaded_file, "name", "")
    )
    extension = PurePath(filename).suffix.lower()
    if extension not in ALLOWED_DOCUMENT_TYPES:
        _fail(
            "unsupported_extension",
            "Allowed file types are PDF, DOCX, XLSX, CSV, JPG, JPEG, and PNG.",
        )

    reported_content_type = (
        str(getattr(uploaded_file, "content_type", "") or "")
        .split(";", 1)[0]
        .strip()
        .lower()
    )
    if reported_content_type not in ALLOWED_DOCUMENT_TYPES[extension]:
        _fail(
            "unsupported_content_type",
            "The reported file type does not match the file extension.",
        )

    content, size_bytes, digest = _read_upload(uploaded_file, maximum_size)
    if extension == ".pdf":
        detected_content_type = _validate_pdf(content)
    elif extension in {".docx", ".xlsx"}:
        detected_content_type = _validate_office_zip(content, extension)
    elif extension == ".csv":
        detected_content_type = _validate_csv(content)
    else:
        detected_content_type = _validate_image(content, extension)

    return ValidatedDocumentUpload(
        original_filename=filename,
        extension=extension,
        reported_content_type=reported_content_type,
        detected_content_type=detected_content_type,
        size_bytes=size_bytes,
        sha256=digest,
        content=content,
    )
