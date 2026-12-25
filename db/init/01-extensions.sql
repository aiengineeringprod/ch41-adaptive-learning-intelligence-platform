-- Idempotent bootstrap: pgvector is required by content_chunks (RAG / ingestion).
CREATE EXTENSION IF NOT EXISTS vector;
