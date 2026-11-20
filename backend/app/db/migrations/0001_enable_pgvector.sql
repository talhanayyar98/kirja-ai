-- Enable pgvector so later migrations can store embeddings next to the text they come
-- from. One database for vector and keyword search keeps the system to two apps plus
-- Postgres (see docs/ARCHITECTURE.md).
CREATE EXTENSION IF NOT EXISTS vector;
