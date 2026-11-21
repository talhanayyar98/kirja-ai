"""Fixed fake values shared by the tests. None of them are real credentials."""

from pathlib import Path

# Nothing listens on port 1, so connecting fails fast. The password is fake and exists
# so tests can check that it never shows up in logs.
FAKE_DATABASE_PASSWORD = "fake-test-password-not-real"  # noqa: S105 (deliberately fake)
UNREACHABLE_DATABASE_URL = f"postgresql://kirje:{FAKE_DATABASE_PASSWORD}@127.0.0.1:1/kirje"
ALLOWED_ORIGIN = "http://localhost:3000"

# Deliberately fake, and without the real key prefix so secret scanners don't flag it.
FAKE_ANTHROPIC_API_KEY = "fake-anthropic-api-key-for-tests"
FAKE_LLM_MODEL = "fake-model-for-tests"
FAKE_EMBEDDING_MODEL = "fake-embedding-model-for-tests"
# Nothing listens here. If a test ever reached the real SDK, the call would fail at once
# instead of going to the real API.
UNREACHABLE_ANTHROPIC_BASE_URL = "http://127.0.0.1:1"

# Fictional letters rendered by eval/fixtures/generate_letters.py.
FIXTURE_LETTERS_DIR = Path(__file__).parents[1] / "eval" / "fixtures" / "letters"

# Used to encrypt test PDFs; deliberately fake.
FAKE_PDF_PASSWORD = "fake-test-password"  # noqa: S105 (deliberately fake)
