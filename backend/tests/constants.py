"""Fixed fake values shared by the tests. None of them are real credentials."""

from pathlib import Path

# Nothing listens on port 1, so connecting fails fast. The password is fake and exists
# so tests can check that it never shows up in logs.
FAKE_DATABASE_PASSWORD = "fake-test-password-not-real"  # noqa: S105 (deliberately fake)
UNREACHABLE_DATABASE_URL = f"postgresql://kirje:{FAKE_DATABASE_PASSWORD}@127.0.0.1:1/kirje"
ALLOWED_ORIGIN = "http://localhost:3000"

# Fictional letters rendered by eval/fixtures/generate_letters.py.
FIXTURE_LETTERS_DIR = Path(__file__).parents[1] / "eval" / "fixtures" / "letters"

# Used to encrypt test PDFs; deliberately fake.
FAKE_PDF_PASSWORD = "fake-test-password"  # noqa: S105 (deliberately fake)
