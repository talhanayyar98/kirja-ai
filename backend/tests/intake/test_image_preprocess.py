"""Tests for the image cleanup that runs before OCR."""

import io

import pytest
from PIL import Image

from app.intake.image_preprocess import estimate_skew_angle, limit_size, prepare_for_ocr
from tests.constants import FIXTURE_LETTERS_DIR

# EXIF tag 0x0112 is Orientation; 6 means "rotate 90 degrees clockwise to display".
EXIF_ORIENTATION_TAG = 0x0112
ROTATE_90_CLOCKWISE = 6


def _clean_page() -> Image.Image:
    return Image.open(FIXTURE_LETTERS_DIR / "vero_payment_reminder.png").convert("L")


@pytest.mark.parametrize("tilt_degrees", [-7.0, -4.0, 3.0, 6.0])
def test_skew_estimate_undoes_a_known_tilt(tilt_degrees: float) -> None:
    tilted = _clean_page().rotate(tilt_degrees, expand=True, fillcolor=255)

    estimate = estimate_skew_angle(tilted)

    assert estimate == pytest.approx(-tilt_degrees, abs=0.5)


def test_straight_page_needs_no_correction() -> None:
    assert estimate_skew_angle(_clean_page()) == 0.0


def test_noisy_low_quality_photo_skew_is_found() -> None:
    # The fixture was tilted 6 degrees; variance-based scoring used to miss it.
    photo = Image.open(FIXTURE_LETTERS_DIR / "vero_payment_reminder_low_quality.jpg")

    assert estimate_skew_angle(photo.convert("L")) == pytest.approx(-6.0, abs=0.5)


def test_exif_orientation_is_applied() -> None:
    exif = Image.Exif()
    exif[EXIF_ORIENTATION_TAG] = ROTATE_90_CLOCKWISE
    buffer = io.BytesIO()
    Image.new("RGB", (300, 100), "white").save(buffer, format="JPEG", exif=exif)

    prepared = prepare_for_ocr(Image.open(buffer))

    assert prepared.size == (100, 300)


def test_output_is_grayscale() -> None:
    colour_image = Image.new("RGB", (200, 100), (200, 180, 160))

    assert prepare_for_ocr(colour_image).mode == "L"


def test_large_images_are_scaled_down_keeping_the_aspect_ratio() -> None:
    resized = limit_size(Image.new("L", (5000, 3000)), max_side=4000)

    assert resized.size == (4000, 2400)


def test_small_images_are_never_scaled_up() -> None:
    image = Image.new("L", (800, 600))

    assert limit_size(image, max_side=4000).size == (800, 600)
