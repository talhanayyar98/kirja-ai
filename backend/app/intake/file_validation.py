"""Checks an upload's size and its real file type, judged by its first bytes.

Why magic bytes: the file name and the browser's Content-Type header are chosen by the
client and can be wrong or misleading. The first bytes of the content are what the
parsers will actually see, so the type is decided from those alone.

HEIC (the iPhone photo format) is recognised but rejected with a specific message: the
usual Python HEIC decoder, pillow-heif, ships binary wheels under GPLv2 (they bundle the
x265 library), and this project avoids copyleft dependencies.
"""

from enum import StrEnum

from app.intake.errors import FileTooLargeError, UnreadableFileError, UnsupportedFileTypeError

_BYTES_PER_MB = 1024 * 1024

# HEIF files are ISO media files: bytes 4-8 are "ftyp" and bytes 8-12 name the format.
_ISO_MEDIA_BOX_TYPE = b"ftyp"
_HEIF_BRANDS = frozenset({b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx", b"mif1", b"msf1"})


class FileKind(StrEnum):
    """The file types the intake pipeline can read."""

    PDF = "pdf"
    PNG = "png"
    JPEG = "jpeg"


# The first bytes of every file of each kind.
_SIGNATURES = {
    FileKind.PDF: b"%PDF-",
    FileKind.PNG: b"\x89PNG\r\n\x1a\n",
    FileKind.JPEG: b"\xff\xd8\xff",
}


def validate_upload(data: bytes, max_bytes: int) -> FileKind:
    """Check the size, then return the file's real type. Raises an IntakeError otherwise."""
    _check_size(data, max_bytes)
    return detect_file_kind(data)


def _check_size(data: bytes, max_bytes: int) -> None:
    """Reject empty files and files over the limit."""
    if not data:
        raise UnreadableFileError("The uploaded file is empty.")
    if len(data) > max_bytes:
        raise FileTooLargeError(
            f"The file is larger than the {_megabytes(max_bytes)} MB limit. "
            "Try a smaller photo or a PDF with fewer pages."
        )


def detect_file_kind(data: bytes) -> FileKind:
    """Return the type that the content's first bytes identify."""
    for kind, signature in _SIGNATURES.items():
        if data.startswith(signature):
            return kind
    if _is_heif(data):
        raise UnsupportedFileTypeError(
            "HEIC/HEIF photos are not supported. Export the photo as JPEG or PNG and upload that."
        )
    raise UnsupportedFileTypeError("Unsupported file type. Upload a PDF, PNG or JPEG file.")


def _is_heif(data: bytes) -> bool:
    """True if the content is an ISO media file whose brand is a HEIF/HEIC brand."""
    return data[4:8] == _ISO_MEDIA_BOX_TYPE and data[8:12] in _HEIF_BRANDS


def _megabytes(size_in_bytes: int) -> str:
    """Format a byte count as megabytes for messages, e.g. 10485760 -> '10'."""
    return f"{size_in_bytes / _BYTES_PER_MB:g}"
