"""Write the API's OpenAPI schema to a JSON file, without starting a server.

Run with: python -m app.openapi_export <output-path>
`make gen-types` feeds the file to openapi-typescript, so the frontend's types are
generated from the same Pydantic models the backend validates with and cannot drift.
"""

import json
import sys
from pathlib import Path

from app.main import create_app


def write_openapi_schema(output_path: Path) -> None:
    """Build the app and write its OpenAPI schema to `output_path` as JSON."""
    schema = create_app().openapi()
    output_path.write_text(
        json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def main() -> None:
    """Read the output path from the command line and write the schema."""
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m app.openapi_export <output-path>")
    write_openapi_schema(Path(sys.argv[1]))


if __name__ == "__main__":
    main()
