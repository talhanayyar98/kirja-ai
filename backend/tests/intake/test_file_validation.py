"""Tests for size checks and magic-byte file type detection."""

import pytest

from app.intake.errors import FileTooLargeError, UnreadableFileError, UnsupportedFileTypeError
from app.intake.file_validation import FileKind, detect_file_kind, validate_upload
from tests.constants import FIXTURE_LETTERS_DIR


@pytest.mark.parametrize(
    ("file_name", "expected_kind"),
    [
        ("vero_payment_reminder.png", FileKind.PNG),
        ("vero_payment_reminder_photo.jpg", FileKind.JPEG),
        ("vero_payment_reminder_text_layer.pdf", FileKind.PDF),
        ("vero_payment_reminder_scanned.pdf", FileKind.PDF),
    ],
)
def test_fixture_files_are_detected_by_content(file_name: str, expected_kind: FileKind) -> None:
    data = (FIXTURE_LETTERS_DIR / file_name).read_bytes()

    assert detect_file_kind(data) is expected_kind


def test_type_comes_from_content_not_from_a_misleading_name() -> None:
    # The bytes of a PNG, whatever the client called the file.
    png_bytes = (FIXTURE_LETTERS_DIR / "vero_payment_reminder.png").read_bytes()

    assert detect_file_kind(png_bytes) is FileKind.PNG


@pytest.mark.parametrize("brand", [b"heic", b"heix", b"mif1"])
def test_heic_is_rejected_with_a_specific_message(brand: bytes) -> None:
    heic_header = b"\x00\x00\x00\x18ftyp" + brand + b"\x00\x00\x00\x00"

    with pytest.raises(UnsupportedFileTypeError, match="HEIC"):
        detect_file_kind(heic_header)


@pytest.mark.parametrize(
    "content",
    [b"GIF89a\x01\x00", b"Hello, this is plain text", b"PK\x03\x04 zip archive"],
)
def test_other_types_are_rejected(content: bytes) -> None:
    with pytest.raises(UnsupportedFileTypeError, match="PDF, PNG or JPEG"):
        detect_file_kind(content)


def test_empty_file_is_rejected() -> None:
    with pytest.raises(UnreadableFileError, match="empty"):
        validate_upload(b"", max_bytes=1000)


def test_file_over_the_limit_is_rejected() -> None:
    with pytest.raises(FileTooLargeError):
        validate_upload(b"%PDF-" + b"x" * 1000, max_bytes=1000)


def test_file_at_the_limit_is_accepted() -> None:
    data = b"%PDF-" + b"x" * 995

    assert validate_upload(data, max_bytes=1000) is FileKind.PDF
