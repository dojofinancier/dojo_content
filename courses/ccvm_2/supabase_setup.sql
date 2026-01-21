-- Supabase Setup for Short Answer Question Generation
-- Run this SQL in your Supabase SQL Editor to set up the vector store

-- Step 1: Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- Step 2: Create chunks table with vector column
-- text-embedding-3-small uses 1536 dimensions (can be indexed)
-- Supports multiple courses in a single table
CREATE TABLE IF NOT EXISTS chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    course VARCHAR(50) NOT NULL,
    module_num INTEGER NOT NULL,
    chunk_index INTEGER NOT NULL,
    chunk_text TEXT NOT NULL,
    embedding vector(1536),  -- Changed from 3072 to enable vector indexing
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(course, module_num, chunk_index)
);

-- Step 3: Create indexes for efficient search
-- text-embedding-3-small (1536 dims) can be indexed with IVFFlat
CREATE INDEX IF NOT EXISTS chunks_embedding_idx ON chunks 
USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- Indexes for course and module filtering
CREATE INDEX IF NOT EXISTS chunks_course_idx ON chunks (course);
CREATE INDEX IF NOT EXISTS chunks_course_module_idx ON chunks (course, module_num);
CREATE INDEX IF NOT EXISTS chunks_module_idx ON chunks (module_num);

-- Step 4: Create RPC function for semantic search
-- This function matches chunks using cosine similarity (<=>)
-- Based on Supabase documentation: https://supabase.com/docs/guides/ai/semantic-search
-- Filters by course and module for multi-course support
CREATE OR REPLACE FUNCTION match_chunks(
    query_embedding vector(1536),  -- Changed from 3072 to match text-embedding-3-small
    match_course VARCHAR(50),
    match_module INTEGER,
    match_threshold FLOAT,
    match_count INTEGER
)
RETURNS SETOF chunks
LANGUAGE sql
AS $$
    SELECT *
    FROM chunks
    WHERE chunks.course = match_course
        AND chunks.module_num = match_module
        AND chunks.embedding <=> query_embedding < 1 - match_threshold
    ORDER BY chunks.embedding <=> query_embedding ASC
    LIMIT LEAST(match_count, 200);
$$;

-- Note: The cosine distance operator (<=>) returns values where:
-- - 0 = identical vectors
-- - 1 = orthogonal vectors (no similarity)
-- - 2 = opposite vectors
-- So we use < 1 - match_threshold to find similar vectors
-- For example, if match_threshold = 0.7, we want similarity > 0.3 (distance < 0.7)
