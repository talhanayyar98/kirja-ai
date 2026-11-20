"""End-to-end tests for POST /letters/analyze with the fictional fixture letters.

These run the real pipeline, including Tesseract, on files rendered by
eval/fixtures/generate_letters.py.
"""

import io
import json
import tempfile
from collections.abc import Callable
from pathlib import Path

import httpx2
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pytesseract import pytesseract as pytesseract_module
from starlette.formparsers import MultiPartParser

from app.config import get_settings
from app.logging_setup import configure_logging
from app.main import create_app
from tests.constants import ALLOWED_ORIGIN, FAKE_PDF_PASSWORD, FIXTURE_LETTERS_DIR
from tests.pdf_builders import text_pdf

ClientFactory = Callable[..., TestClient]


def _upload(
    client: TestClient,
    data: bytes,
    file_name: str = "letter",
    content_type: str = "application/octet-stream",
) -> httpx2.Response:
    return client.post("/letters/analyze", files={"file": (file_name, data, content_type)})


def _fixture(file_name: str) -> bytes:
    return (FIXTURE_LETTERS_DIR / file_name).read_bytes()


@pytest.fixture
def client_with(test_environment: None, monkeypatch: pytest.MonkeyPatch) -> ClientFactory:
    """Build a client after overriding some settings through environment variables."""

    def build(**environment: str) -> TestClient:
        for name, value in environment.items():
            monkeypatch.setenv(name, value)
        get_settings.cache_clear()
        return TestClient(create_app())

    return build


# --- Supported files -------------------------------------------------------------


def test_clean_scan_is_read_with_high_confidence(client: TestClient) -> None:
    response = _upload(client, _fixture("vero_payment_reminder.png"))

    body = response.json()
    assert response.status_code == 200
    assert body["pages"][0]["source"] == "ocr"
    assert body["ocr_confidence"] > 85
    assert body["warnings"] == []
    assert "Maksa summa viimeistään 15.3.2027." in body["text"]
    assert "412,50 euroa" in body["text"]


def test_tilted_phone_photo_is_read(client: TestClient) -> None:
    response = _upload(client, _fixture("kela_information_request_photo.jpg"))

    body = response.json()
    assert response.status_code == 200
    assert "28.4.2027" in body["text"]
    assert body["warnings"] == []


def test_text_layer_pdf_is_used_exactly_without_ocr(client: TestClient) -> None:
    response = _upload(client, _fixture("vero_payment_reminder_text_layer.pdf"))

    body = response.json()
    assert response.status_code == 200
    assert body["pages"][0]["source"] == "text_layer"
    assert body["ocr_confidence"] is None
    expected = (FIXTURE_LETTERS_DIR / "vero_payment_reminder.txt").read_text(encoding="utf-8")
    assert "Maksa summa viimeistään 15.3.2027." in body["text"]
    assert body["text"].split() == expected.split()


def test_scanned_pdf_goes_through_ocr(client: TestClient) -> None:
    response = _upload(client, _fixture("kela_information_request_scanned.pdf"))

    body = response.json()
    assert response.status_code == 200
    assert body["pages"][0]["source"] == "ocr"
    assert "vuokrasopimus" in body["text"]


def test_low_quality_photo_returns_text_with_a_low_confidence_warning(
    client: TestClient,
) -> None:
    response = _upload(client, _fixture("vero_payment_reminder_low_quality.jpg"))

    body = response.json()
    assert response.status_code == 200
    assert body["ocr_confidence"] < 85
    assert body["text"].strip() != ""
    assert [warning["code"] for warning in body["warnings"]] == ["low_ocr_confidence"]


def test_blank_page_returns_a_no_text_warning(client: TestClient) -> None:
    buffer = io.BytesIO()
    Image.new("L", (1240, 1754), 255).save(buffer, format="PNG")

    response = _upload(client, buffer.getvalue())

    body = response.json()
    assert response.status_code == 200
    assert body["text"] == ""
    assert [warning["code"] for warning in body["warnings"]] == ["no_text_found"]


def test_misleading_name_and_content_type_are_ignored(client: TestClient) -> None:
    png_bytes = _fixture("vero_payment_reminder.png")

    response = _upload(client, png_bytes, file_name="letter.pdf", content_type="application/pdf")

    body = response.json()
    assert response.status_code == 200
    assert body["pages"][0]["source"] == "ocr"


# --- Rejected files ----------------------------------------------------------------


def test_unsupported_type_is_415(client: TestClient) -> None:
    response = _upload(client, b"Just some plain text", file_name="letter.txt")

    assert response.status_code == 415


def test_heic_photo_is_415_with_advice(client: TestClient) -> None:
    heic_header = b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic"

    response = _upload(client, heic_header, file_name="IMG_0001.HEIC")

    assert response.status_code == 415
    assert "JPEG" in response.json()["detail"]


def test_empty_file_is_422(client: TestClient) -> None:
    assert _upload(client, b"").status_code == 422


def test_file_over_the_limit_is_413(client_with: ClientFactory) -> None:
    # Small enough to pass the body-size middleware (limit + multipart allowance), so
    # this exercises the endpoint's own check on the file.
    client = client_with(MAX_UPLOAD_BYTES="1000")

    response = _upload(client, b"%PDF-" + b"x" * 5000)

    assert response.status_code == 413
    assert "limit" in response.json()["detail"]


def test_request_body_far_over_the_limit_is_refused_before_parsing(
    client_with: ClientFactory,
) -> None:
    client = client_with(MAX_UPLOAD_BYTES="1000")

    response = client.post(
        "/letters/analyze",
        files={"file": ("big.pdf", b"%PDF-" + b"x" * 200_000, "application/pdf")},
        headers={"Origin": ALLOWED_ORIGIN},
    )

    assert response.status_code == 413
    # CORS wraps the size limit, so the browser can read this error.
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN


def test_too_many_pdf_pages_is_422(client_with: ClientFactory) -> None:
    client = client_with(MAX_PDF_PAGES="1")

    response = _upload(client, text_pdf([["sivu yksi"], ["sivu kaksi"]]))

    assert response.status_code == 422
    assert "2 pages" in response.json()["detail"]


def test_encrypted_pdf_is_422(client: TestClient) -> None:
    response = _upload(client, text_pdf([["salattu"]], password=FAKE_PDF_PASSWORD))

    assert response.status_code == 422


# --- Privacy -------------------------------------------------------------------------


def test_no_letter_data_is_left_in_the_temp_directory(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    temp_dir = tmp_path / "temp"
    temp_dir.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp_dir))
    # Force Starlette to move the upload from memory to a temporary file, which is what
    # happens to any upload over 1 MB.
    monkeypatch.setattr(MultiPartParser, "spool_max_size", 0)
    # Record the temp files pytesseract creates, to prove they were in temp_dir.
    cleaned_up: list[str] = []
    original_cleanup = pytesseract_module.cleanup

    def recording_cleanup(temp_name: str) -> None:
        cleaned_up.append(temp_name)
        original_cleanup(temp_name)

    monkeypatch.setattr(pytesseract_module, "cleanup", recording_cleanup)

    response = _upload(client, _fixture("vero_payment_reminder.png"))

    assert response.status_code == 200
    assert cleaned_up, "OCR should have used a temporary file"
    assert all(name.startswith(str(temp_dir)) for name in cleaned_up)
    assert list(temp_dir.iterdir()) == []


def test_letter_text_is_not_written_to_the_logs(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    # The app fixture configured logging before capsys started capturing.
    configure_logging("INFO")

    response = _upload(client, _fixture("vero_payment_reminder.png"))

    assert response.status_code == 200
    log_output = capsys.readouterr().out
    log_lines = [json.loads(line) for line in log_output.splitlines() if line]
    assert any(line["message"] == "Letter text extracted" for line in log_lines)
    for fragment in ("Testi Testinen", "412,50", "Esimerkkikatu", "1234 5678 9012 3"):
        assert fragment not in log_output
