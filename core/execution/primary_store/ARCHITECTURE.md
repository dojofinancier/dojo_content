# PrimaryStore Architecture: JSON + Database Hybrid

## Overview

The PrimaryStore pipeline uses a **hybrid storage approach** combining JSON files and Supabase database tables. This provides the benefits of both approaches.

## Storage Strategy

### JSON Files (Source of Truth)
**Location:** `courses/{course}/config/`

**Purpose:**
- Initial parsing output
- Human review and editing
- Version control (Git)
- Backup and audit trail
- Easy to read/modify manually

**Files:**
- `syllabus_elements.json` - Parsed syllabus elements
- `coverage_report.json` - Coverage scores per element

**When to use:**
- Initial parsing
- Manual review/editing
- Version control commits
- Backup/restore

### Database Tables (Operational Store)
**Location:** Supabase PostgreSQL

**Purpose:**
- Runtime queries and filtering
- Status tracking and updates
- Foreign key relationships
- Concurrent access from multiple scripts
- Indexed queries for performance

**Tables:**
- `syllabus_elements` - Element definitions and status
- `sources` - Source metadata
- `documents` - Versioned documents
- `chunks` - Embedded chunks (uses existing table)
- `element_sources` - Evidence pack mapping
- `search_queries` - Query audit trail
- `source_candidates` - Perplexity results
- `primary_store_notes` - Authored notes
- `volatile_facts` - Volatile facts registry

**When to use:**
- Querying by status, section, cognitive level
- Updating status atomically
- Joining with sources, notes, coverage data
- Concurrent pipeline execution

## Data Flow

```
┌─────────────────┐
│  PDF Syllabus   │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ parse_syllabus  │
│     .py         │
└────────┬────────┘
         │
         ├──────────────┐
         │              │
         ▼              ▼
┌──────────────┐  ┌──────────────┐
│   JSON File  │  │   Database   │
│ (config/)    │  │  (Supabase)  │
└──────────────┘  └──────────────┘
         │              │
         │              │
         └──────┬───────┘
                │
                ▼
         ┌──────────────┐
         │ sync script  │
         │ (optional)   │
         └──────────────┘
```

## Sync Strategy

### Automatic Sync
- `parse_syllabus.py` automatically writes to both JSON and database
- `compute_coverage.py` updates both JSON and database when status changes

### Manual Sync
Use `sync_to_database.py` to sync in either direction:
```bash
# JSON → Database (after manual JSON edits)
python sync_to_database.py --json ... --direction json-to-db

# Database → JSON (after database updates)
python sync_to_database.py --json ... --direction db-to-json

# Both directions (bidirectional sync)
python sync_to_database.py --json ... --direction both
```

## Script Behavior

### Scripts that READ syllabus elements:
- `generate_queries.py` - Reads from JSON (can be updated to read from DB)
- `score_sources.py` - Reads from JSON
- `compute_coverage.py` - Reads from JSON, writes to both
- `check_status.py` - Can read from either (currently JSON)

### Scripts that WRITE/UPDATE:
- `parse_syllabus.py` - Writes to both JSON and database
- `compute_coverage.py` - Updates both JSON and database
- `sync_to_database.py` - Syncs between JSON and database

## Best Practices

1. **Initial Load**: Always parse to JSON first, then sync to database
2. **Status Updates**: Update database directly (faster, atomic)
3. **Manual Edits**: Edit JSON, then sync to database
4. **Backup**: JSON files serve as backup of database state
5. **Version Control**: Commit JSON files to Git, not database state

## Migration Path

If you need to migrate existing JSON to database:
```bash
python sync_to_database.py \
  --json courses/erci/config/syllabus_elements.json \
  --direction json-to-db \
  --course erci
```

## Querying Database

Example queries you can now run:

```sql
-- Get all covered elements
SELECT * FROM syllabus_elements WHERE status = 'covered';

-- Get elements needing review
SELECT * FROM syllabus_elements WHERE status = 'needs_review';

-- Get elements by section
SELECT * FROM syllabus_elements WHERE section_id = '1' ORDER BY element_id;

-- Get elements with low coverage
SELECT * FROM syllabus_elements WHERE coverage_score < 50;

-- Join with sources
SELECT e.*, s.tier, s.canonical_url
FROM syllabus_elements e
JOIN element_sources es ON e.element_id = es.element_id
JOIN sources s ON es.source_id = s.source_id
WHERE e.element_id = '1.1';
```
