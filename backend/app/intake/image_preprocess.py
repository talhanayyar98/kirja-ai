"""Modest image cleanup before OCR: upright, grayscale, bounded size, contrast, deskew.

Kept deliberately small. Tesseract does its own binarisation, so heavier processing
(thresholding, denoising) would mostly add ways to destroy faint text. Each step here
fixes a problem phone photos of letters commonly have.
"""

import numpy as np
from PIL import Image, ImageOps

# Longer sides are scaled down to this. A4 at 300 DPI is 2480 x 3508 pixels; more pixels
# than that slow Tesseract down without making letter-sized text more readable.
MAX_SIDE_PIXELS = 4000

# Skew search range and step, in degrees. Photos of a letter on a table are rarely more
# than a few degrees off; larger rotations (90/180 degrees) are not handled here.
DESKEW_MAX_ANGLE = 10.0
DESKEW_STEP = 0.5

# The skew angle is estimated on a copy this wide, which is far faster than rotating the
# full image dozens of times and precise enough at 0.5 degree steps.
DESKEW_ANALYSIS_WIDTH = 1000

# Corrections smaller than this are skipped: rotating resamples every pixel and slightly
# blurs the text, which costs more than such a small skew does.
DESKEW_MIN_CORRECTION = 0.5

WHITE = 255
BLACK = 0


def prepare_for_ocr(image: Image.Image) -> Image.Image:
    """Return a cleaned-up grayscale copy of `image`, ready for Tesseract."""
    # Phones often store "rotate 90 degrees" as EXIF metadata instead of rotating pixels.
    upright = ImageOps.exif_transpose(image)
    grayscale = upright.convert("L")
    bounded = limit_size(grayscale, MAX_SIDE_PIXELS)
    # cutoff=1 ignores the darkest and lightest 1% of pixels, so a few specks or glare
    # spots do not stop the stretch from improving the rest of the page.
    contrasted = ImageOps.autocontrast(bounded, cutoff=1)
    return deskew(contrasted)


def limit_size(image: Image.Image, max_side: int) -> Image.Image:
    """Scale `image` down so its longer side is at most `max_side`; never scale up."""
    longer_side = max(image.size)
    if longer_side <= max_side:
        return image
    scale = max_side / longer_side
    new_size = (round(image.width * scale), round(image.height * scale))
    return image.resize(new_size, Image.Resampling.LANCZOS)


def deskew(grayscale: Image.Image) -> Image.Image:
    """Rotate a grayscale page so its text lines are horizontal."""
    angle = estimate_skew_angle(grayscale)
    if abs(angle) < DESKEW_MIN_CORRECTION:
        return grayscale
    # expand=True keeps the corners; the new background is filled white like paper.
    return grayscale.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=WHITE)


def estimate_skew_angle(grayscale: Image.Image) -> float:
    """Return the rotation, in degrees, that best straightens the text lines.

    Projection-profile method: when lines of text are horizontal, summing the ink in
    each pixel row gives sharp steps between text rows and the gaps between lines. We try
    each candidate angle and keep the one whose row sums change most sharply.
    """
    analysis_copy = _downscale_to_width(grayscale, DESKEW_ANALYSIS_WIDTH)
    # Inverted, so ink is bright and the row sums measure the amount of ink.
    ink = ImageOps.invert(analysis_copy)

    best_angle = 0.0
    best_score = _row_profile_score(ink)
    for angle in _candidate_angles():
        rotated = ink.rotate(angle, resample=Image.Resampling.BILINEAR, fillcolor=BLACK)
        score = _row_profile_score(rotated)
        if score > best_score:
            best_angle, best_score = angle, score
    return best_angle


def _candidate_angles() -> list[float]:
    """Angles from -DESKEW_MAX_ANGLE to +DESKEW_MAX_ANGLE in DESKEW_STEP steps, except 0."""
    steps = round(DESKEW_MAX_ANGLE / DESKEW_STEP)
    return [step * DESKEW_STEP for step in range(-steps, steps + 1) if step != 0]


def _row_profile_score(ink: Image.Image) -> float:
    """Sum of squared differences between neighbouring rows' ink sums.

    High when text lines are horizontal: each line edge is a sharp jump between two rows.
    Differences are used instead of plain variance because large smooth regions (dark
    background around a photographed page, uneven lighting) change only gradually from row
    to row. With variance, those regions dominated the score on noisy photos and the
    estimate stuck at 0 degrees; with differences, it found the true 6 degree skew.
    """
    row_sums = np.asarray(ink, dtype=np.float64).sum(axis=1)
    return float(np.sum(np.diff(row_sums) ** 2))


def _downscale_to_width(image: Image.Image, width: int) -> Image.Image:
    """Return a copy at most `width` pixels wide, keeping the aspect ratio."""
    if image.width <= width:
        return image
    height = round(image.height * width / image.width)
    return image.resize((width, height), Image.Resampling.BILINEAR)
