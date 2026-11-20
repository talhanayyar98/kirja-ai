#!/bin/sh
# Backend container entry point: bring the schema up to date, then serve the API.
# Migrations run first so the code never starts against an older schema.
set -eu

python -m app.db.migrate

# exec replaces this shell, so uvicorn receives Docker's stop signal directly.
exec uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000
