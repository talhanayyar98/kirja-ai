"""Fixed fake values shared by the tests. None of them are real credentials."""

# Nothing listens on port 1, so connecting fails fast. The password is fake and exists
# so tests can check that it never shows up in logs.
FAKE_DATABASE_PASSWORD = "fake-test-password-not-real"  # noqa: S105 (deliberately fake)
UNREACHABLE_DATABASE_URL = f"postgresql://kirje:{FAKE_DATABASE_PASSWORD}@127.0.0.1:1/kirje"
ALLOWED_ORIGIN = "http://localhost:3000"
