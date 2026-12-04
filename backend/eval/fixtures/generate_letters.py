"""Renders the FICTIONAL fixture letters (eval/fixtures/letters/*.txt) into test files.

Run from backend/: uv run python -m eval.fixtures.generate_letters

Every letter is fictional: invented people, numbers and amounts, and a banner on the
first line saying it is not a real letter. For each <name>.txt this writes:

- <name>.png              clean A4 page at 300 DPI, like a good scan
- <name>_text_layer.pdf   a digitally created PDF with a real text layer

and, for the letters in OCR_TEST_LETTERS only, because these files are over 1 MB per letter:

- <name>_scanned.pdf      that page as an image-only PDF (no text layer, needs OCR)
- <name>_photo.jpg        a phone-photo imitation: smaller, tilted 3 degrees, mild noise
- <name>_low_quality.jpg  a bad photo: small, blurred, low contrast, noisy, tilted

The output is committed, so tests do not depend on fonts or random numbers. Noise uses
a fixed seed, so regenerating gives the same pixels for the same Pillow version.
"""

import time
from pathlib import Path

import numpy as np
import reportlab
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

LETTERS_DIR = Path(__file__).parent / "letters"

# The letters whose scans and photos the intake tests read. The evaluation uses the .png
# of every letter; eval/measure_grounding_threshold.py renders the photos it needs itself.
OCR_TEST_LETTERS = frozenset(
    {
        "housing_company_notice",
        "kela_information_request",
        "migri_additional_information",
        "vero_payment_reminder",
    }
)

# A4 at 300 DPI, the resolution of a typical office scan.
PAGE_SIZE_PIXELS = (2480, 3508)
DPI = 300
MARGIN_PIXELS = 220
# About 10.5 pt at 300 DPI.
FONT_SIZE_PIXELS = 44
# Bitstream Vera, shipped inside reportlab (a dev dependency), so the output does not
# depend on the fonts installed on the machine. Pillow's own bundled font cannot be used:
# it has no glyphs for ä and ö.
FONT_PATH = Path(reportlab.__file__).parent / "fonts" / "Vera.ttf"
LINE_HEIGHT_PIXELS = 62

# Text-layer PDF layout, in points (1/72 inch).
PDF_MARGIN_POINTS = 72
PDF_FONT_SIZE_POINTS = 11
PDF_LINE_HEIGHT_POINTS = 16

NOISE_SEED = 20270315

# Fixed PDF timestamps: Pillow otherwise writes the current time, and every regeneration
# would change the committed files even though their pages are identical.
FIXED_PDF_DATE = time.strptime("2027-01-01", "%Y-%m-%d")


def main() -> None:
    """Render every .txt letter in LETTERS_DIR into its test variants."""
    letter_paths = sorted(LETTERS_DIR.glob("*.txt"))
    if not letter_paths:
        raise SystemExit(f"No .txt letters found in {LETTERS_DIR}")
    for letter_path in letter_paths:
        render_letter(letter_path, LETTERS_DIR, with_photos=letter_path.stem in OCR_TEST_LETTERS)
        print(f"Rendered {letter_path.stem}")


def render_letter(letter_path: Path, output_dir: Path, *, with_photos: bool) -> None:
    """Write one letter's variants into `output_dir`; the scan and photos only if asked."""
    lines = letter_path.read_text(encoding="utf-8").splitlines()
    stem = output_dir / letter_path.stem
    page = render_page(lines)

    page.save(f"{stem}.png", dpi=(DPI, DPI))
    write_text_layer_pdf(lines, Path(f"{stem}_text_layer.pdf"))
    if with_photos:
        write_scan_and_photos(page, stem)
    page.close()


def write_scan_and_photos(page: Image.Image, stem: Path) -> None:
    """Write the page as a scanned PDF and as a good and a bad phone photo."""
    page.save(
        f"{stem}_scanned.pdf",
        resolution=DPI,
        creationDate=FIXED_PDF_DATE,
        modDate=FIXED_PDF_DATE,
    )
    imitate_phone_photo(page).save(f"{stem}_photo.jpg", quality=85)
    imitate_bad_photo(page).save(f"{stem}_low_quality.jpg", quality=30)


def render_page(lines: list[str]) -> Image.Image:
    """Draw the letter's lines onto a white A4 page."""
    page = Image.new("L", PAGE_SIZE_PIXELS, color=255)
    draw = ImageDraw.Draw(page)
    font = ImageFont.truetype(str(FONT_PATH), FONT_SIZE_PIXELS)
    max_width = PAGE_SIZE_PIXELS[0] - 2 * MARGIN_PIXELS

    y = MARGIN_PIXELS
    for line in lines:
        if draw.textlength(line, font=font) > max_width:
            raise ValueError(f"Line too wide for the page, shorten it: {line!r}")
        draw.text((MARGIN_PIXELS, y), line, fill=0, font=font)
        y += LINE_HEIGHT_PIXELS
    if y > PAGE_SIZE_PIXELS[1] - MARGIN_PIXELS:
        raise ValueError("Letter is too long for one page")
    return page


def write_text_layer_pdf(lines: list[str], path: Path) -> None:
    """Write a one-page PDF whose text is real, selectable text."""
    # invariant=1 leaves out creation timestamps, so regenerating gives identical bytes.
    pdf = canvas.Canvas(str(path), pagesize=A4, invariant=1)
    pdf.setTitle("Fictional test letter")
    pdf.setFont("Helvetica", PDF_FONT_SIZE_POINTS)
    y = A4[1] - PDF_MARGIN_POINTS
    for line in lines:
        pdf.drawString(PDF_MARGIN_POINTS, y, line)
        y -= PDF_LINE_HEIGHT_POINTS
    pdf.showPage()
    pdf.save()


def imitate_phone_photo(page: Image.Image) -> Image.Image:
    """A decent phone photo: lower resolution, slightly tilted, a little sensor noise."""
    smaller = page.resize((1860, 2631), Image.Resampling.LANCZOS)
    tilted = smaller.rotate(3, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=235)
    return add_noise(tilted, sigma=6.0)


def imitate_bad_photo(page: Image.Image) -> Image.Image:
    """A poor but not hopeless photo: small, out of focus, washed out, noisy and tilted.

    Tuned so Tesseract still recognises part of the text, with low confidence (62-66
    with Tesseract 5.5.4). OCR quality falls off a cliff here: slightly harsher settings
    gave confidence near 30 or no text at all.
    """
    small = page.resize((1000, 1415), Image.Resampling.BILINEAR)
    blurred = small.filter(ImageFilter.GaussianBlur(radius=1.3))
    # Washed out: squeeze the 0-255 range into 80-205, like a dim, low-contrast shot.
    washed_out = blurred.point(lambda value: 80 + value * 125 // 255)
    tilted = washed_out.rotate(6, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=142)
    return add_noise(tilted, sigma=14.0)


def add_noise(image: Image.Image, sigma: float) -> Image.Image:
    """Add Gaussian noise with a fixed seed, so the output is reproducible."""
    rng = np.random.default_rng(NOISE_SEED)
    pixels = np.asarray(image, dtype=np.float64)
    noisy = pixels + rng.normal(0.0, sigma, size=pixels.shape)
    return Image.fromarray(np.clip(noisy, 0, 255).astype(np.uint8), mode="L")


if __name__ == "__main__":
    main()
