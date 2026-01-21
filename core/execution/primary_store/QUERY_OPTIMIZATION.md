# Query Optimization Implementation

## Problem
Perplexity API showed 533 queries for only 5 test elements, when we should have had ~154 queries. This was due to:
1. No query caching - script re-queried every time
2. Multiple runs for same elements
3. No deduplication
4. Too many queries per element (12-15)

## Solutions Implemented

### 1. Query Caching in `discover_sources.py`
- **Loads existing `source_candidates.json`** before processing
- **Checks database** (`source_candidates` table) for already-processed queries
- **Skips queries** that already have results
- **Expected savings**: 50-70% reduction on re-runs

### 2. Query Deduplication
- **In `generate_queries.py`**: Deduplicates queries per element and across all elements
- **In `discover_sources.py`**: Deduplicates queries before processing
- **Removes exact duplicates** (same element_id + query text)

### 3. Database Query Tracking
- **Checks `search_queries` table** before inserting new queries
- **Skips duplicate queries** in database
- **Tracks processed queries** via `source_candidates` table

### 4. Reduced Query Generation
- **Changed from 12-15 to 8-10 queries per element**
- **Improved prompt** to generate higher-quality, more specific queries
- **Quality over quantity** approach

### 5. Smart Query Organization
- **Groups queries by domain** for better organization
- **Logs query distribution** for analysis
- (Note: Perplexity Search API doesn't support batching, so this is for organization only)

## Expected Impact

### Before Optimization
- 5 test elements × 12-15 queries = 60-75 queries
- Multiple runs = 533 queries (7-9x duplication)
- Cost: ~$2.67 per run

### After Optimization
- 5 test elements × 8-10 queries = 40-50 queries
- Single run with caching = 40-50 queries (no duplication)
- Cost: ~$0.20-0.25 per run
- **Savings: ~90% reduction**

## Implementation Details

### `generate_queries.py` Changes
1. **Reduced target queries**: Changed from 12-15 to 8-10 per element
2. **Improved prompt**: Emphasizes quality and specificity
3. **Per-element deduplication**: Removes duplicate queries within each element
4. **Cross-element deduplication**: Removes duplicate queries across all elements
5. **Database check**: Checks `search_queries` table before inserting to avoid duplicates

### `discover_sources.py` Changes
1. **Query deduplication**: Removes duplicate queries before processing
2. **Load existing candidates**: Loads `source_candidates.json` if it exists
3. **Database query tracking**: Checks `source_candidates` table for processed queries
4. **Smart skipping**: Only queries Perplexity for new queries
5. **Merge results**: Merges new candidates with existing ones
6. **Database storage**: Stores new candidates in `source_candidates` table for future caching

## Usage

The optimizations are automatic. When you run:

```bash
python core/execution/primary_store/discover_sources.py \
  --queries courses/erci/tmp/primary_store/all_search_queries.json \
  --output courses/erci/tmp/primary_store/source_candidates.json \
  --course erci
```

The script will:
1. Load existing candidates
2. Check database for processed queries
3. Skip already-processed queries
4. Only query Perplexity for new queries
5. Merge results with existing candidates

## Monitoring

The script now prints:
- `[INFO] Loaded X existing candidates`
- `[INFO] Found X already-processed queries`
- `[INFO] Skipping X already-processed queries`
- `[INFO] Processing X new queries`
- `Savings: Skipped X already-processed queries`
