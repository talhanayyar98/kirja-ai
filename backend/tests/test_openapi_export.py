"""Tests for the OpenAPI export that the frontend's types are generated from."""

import json
from pathlib import Path

from app.openapi_export import write_openapi_schema


def test_exported_schema_contains_the_health_contract(
    test_environment: None, tmp_path: Path
) -> None:
    output_path = tmp_path / "openapi.json"

    write_openapi_schema(output_path)

    schema = json.loads(output_path.read_text(encoding="utf-8"))
    assert "/health" in schema["paths"]
    health_schema = schema["components"]["schemas"]["HealthResponse"]
    assert health_schema["properties"]["db"]["enum"] == ["ok", "error"]
