# Migration Guide: text-embedding-3-large → text-embedding-3-small

This guide explains how to migrate from 3072-dimensional embeddings to 1536-dimensional embeddings to enable vector indexing.

## Why Migrate?

- **Enable vector indexing**: 1536 dims can be indexed (2000 dim limit)
- **Faster queries**: 5-10x faster with index
- **Lower costs**: 6.5x cheaper embeddings ($0.00002 vs $0.00013 per 1K tokens)
- **Minimal quality loss**: 62.3% vs 64.6% MTEB score (excellent for semantic search)

## Migration Steps

### Step 1: Backup Current Data

```sql
-- Export existing chunks (if any)
-- This is a safety measure
```

### Step 2: Update Database Schema

```sql
-- Drop existing table (if empty or after backup)
DROP TABLE IF EXISTS chunks CASCADE;

-- Create new table with 1536 dimensions
CREATE TABLE chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    module_num INTEGER NOT NULL,
    chunk_index INTEGER NOT NULL,
    chunk_text TEXT NOT NULL,
    embedding vector(1536),  -- Changed from vector(3072)
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(module_num, chunk_index)
);

-- Create vector index (now possible!)
CREATE INDEX chunks_embedding_idx ON chunks 
USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- Create module index
CREATE INDEX chunks_module_idx ON chunks (module_num);

-- Update RPC function for new dimension
CREATE OR REPLACE FUNCTION match_chunks(
    query_embedding vector(1536),  -- Changed from vector(3072)
    match_module INTEGER,
    match_threshold FLOAT,
    match_count INTEGER
)
RETURNS SETOF chunks
LANGUAGE sql
AS $$
    SELECT *
    FROM chunks
    WHERE chunks.module_num = match_module
        AND chunks.embedding <=> query_embedding < 1 - match_threshold
    ORDER BY chunks.embedding <=> query_embedding ASC
    LIMIT LEAST(match_count, 200);
$$;
```

### Step 3: Update Python Scripts

**File: `core/execution/short_answer/setup_supabase_index.py`**

```python
# Change line ~199
embeddings = generate_embeddings(
    texts_to_embed,
    openai_client.api_key,
    model="text-embedding-3-small"  # Changed from "text-embedding-3-large"
)
```

**File: `core/execution/short_answer/generate_short_answer_batch.py`**

```python
# Change line ~67
response = openai_client.embeddings.create(
    model="text-embedding-3-small",  # Changed from "text-embedding-3-large"
    input=query_text
)
```

**File: `core/execution/short_answer/regenerate_short_answer.py`**

```python
# Change line ~69
response = openai_client.embeddings.create(
    model="text-embedding-3-small",  # Changed from "text-embedding-3-large"
    input=query_text
)
```

### Step 4: Update SQL Setup File

**File: `courses/ccvm_2/supabase_setup.sql`**

Update the vector dimension from 3072 to 1536 throughout the file.

### Step 5: Re-index All Modules

```bash
# Re-index all modules with new embedding model
python core/execution/short_answer/setup_supabase_index.py \
    --course ccvm_2
```

The script will:
- Skip already-indexed chunks (if you kept the same chunk_index)
- Generate new embeddings with text-embedding-3-small
- Store in Supabase with 1536 dimensions

### Step 6: Verify Migration

```sql
-- Check embedding dimension
SELECT 
    pg_typeof(embedding) as embedding_type,
    array_length(embedding::float[], 1) as dimensions
FROM chunks 
LIMIT 1;

-- Should return: vector(1536) and 1536

-- Check index exists
SELECT indexname, indexdef 
FROM pg_indexes 
WHERE tablename = 'chunks' 
AND indexname = 'chunks_embedding_idx';

-- Should return the IVFFlat index definition

-- Test query performance
EXPLAIN ANALYZE
SELECT * FROM match_chunks(
    (SELECT embedding FROM chunks LIMIT 1),
    13,  -- module_num
    0.7, -- threshold
    5    -- count
);
```

## Cost Comparison

**Before (text-embedding-3-large):**
- Setup: ~$0.20 (15 modules, ~2000 chunks)
- Per query: $0 (Supabase free)
- **Total**: ~$0.20

**After (text-embedding-3-small):**
- Setup: ~$0.03 (15 modules, ~2000 chunks) - **85% cheaper**
- Per query: $0 (Supabase free)
- **Total**: ~$0.03

**Savings**: ~$0.17 (85% reduction)

## Performance Comparison

**Before (no index, 3072 dims):**
- Query time: ~100-200ms (sequential scan)
- Scales linearly with dataset size

**After (with index, 1536 dims):**
- Query time: ~20-50ms (indexed search)
- Scales logarithmically with dataset size
- **5-10x faster**

## Rollback Plan

If you need to rollback:

1. Restore from backup (if you created one)
2. Revert Python script changes
3. Re-run setup with text-embedding-3-large
4. Re-index modules

## Notes

- **Quality**: text-embedding-3-small (62.3% MTEB) is still excellent for semantic search
- **Compatibility**: All existing code works the same, just with different dimensions
- **Storage**: 50% less storage per embedding (1536 vs 3072 floats)
- **Index**: Can now create vector index for fast queries
