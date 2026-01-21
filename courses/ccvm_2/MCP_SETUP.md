# Supabase MCP Setup Guide

This document explains how to use Supabase MCP tools for database setup and management.

## Database Schema Setup

The database schema has been set up using Supabase MCP tools. The following was created:

- **pgvector extension**: Enabled for vector operations
- **chunks table**: Stores text chunks with 1536-dimensional embeddings (text-embedding-3-small)
- **vector index**: IVFFlat index on embeddings for fast semantic search
- **match_chunks function**: RPC function for semantic search using cosine similarity

## MCP Tools Available

The following Supabase MCP tools are available:

- `mcp_supabase_execute_sql` - Execute SQL queries directly
- `mcp_supabase_apply_migration` - Apply database migrations
- `mcp_supabase_list_tables` - List all tables in the database
- `mcp_supabase_list_extensions` - List installed extensions
- `mcp_supabase_get_logs` - Get database logs
- `mcp_supabase_get_advisors` - Get security/performance advisors

## Vector Index Status

**Current Setup:** Using `text-embedding-3-small` (1536 dimensions) with IVFFlat vector index enabled.

**Benefits:**
- ✅ Fast queries: 5-10x faster than sequential scan
- ✅ Lower costs: 6.5x cheaper than text-embedding-3-large
- ✅ Excellent quality: 62.3% MTEB score (vs 64.6% for large)
- ✅ Indexed search: Logarithmic scaling instead of linear

## Verifying Setup

You can verify the setup using MCP tools:

```python
# List tables
mcp_supabase_list_tables(schemas=['public'])

# Check chunk count
mcp_supabase_execute_sql(query="SELECT COUNT(*) FROM chunks;")

# Check if match_chunks function exists
mcp_supabase_execute_sql(query="""
    SELECT routine_name 
    FROM information_schema.routines 
    WHERE routine_schema = 'public' 
    AND routine_name = 'match_chunks';
""")
```

## Runtime Operations

For runtime operations (inserting chunks, querying), the Python scripts use `supabase-py` client library because:
- Scripts run as separate Python processes
- MCP tools are only available to the agent layer
- `supabase-py` provides better performance for bulk operations

## Future Improvements

Consider:
1. Switching to `text-embedding-3-small` (1536 dims) for better query performance with indexes
2. Using MCP tools for monitoring and maintenance tasks
3. Implementing hybrid approach: MCP for setup/admin, `supabase-py` for runtime
