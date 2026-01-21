# PrimaryStore Pipeline - Quick Reference

## Overview

Complete pipeline for building the PrimaryStore knowledge base for ERCI/CIRE course. Processes elements sequentially (1.1 → 9.12) to production-ready quality.

## Pipeline Stages

### Phase 0: Setup & Parsing

**1. Parse Syllabus** (writes to both JSON and database)
```bash
python core/execution/primary_store/parse_syllabus.py \
  --input courses/erci/source/syllabus/Appendix-1-Canadian-Investment-Regulatory-Exam-CIRE-Syllabus-FR.pdf \
  --output courses/erci/config/syllabus_elements.json \
  --course erci
```

**1b. Sync JSON ↔ Database** (if needed)
```bash
# Sync JSON to database
python core/execution/primary_store/sync_to_database.py \
  --json courses/erci/config/syllabus_elements.json \
  --direction json-to-db \
  --course erci

# Sync database to JSON
python core/execution/primary_store/sync_to_database.py \
  --json courses/erci/config/syllabus_elements.json \
  --direction db-to-json \
  --course erci
```

**2. Generate Search Queries**
```bash
python core/execution/primary_store/generate_queries.py \
  --input courses/erci/config/syllabus_elements.json \
  --output courses/erci/tmp/primary_store/search_queries.json \
  --course erci
```

**2b. Query Existing CCVM/NEGP Content (Before Ingestion)**
```bash
python core/execution/primary_store/query_existing_content.py \
  --syllabus courses/erci/config/syllabus_elements.json \
  --output courses/erci/tmp/primary_store/existing_content.json \
  --course erci \
  --existing-courses ccvm_2 negp \
  --similarity-threshold 0.7 \
  --top-k 20
```

**Note:** This step searches existing CCVM/NEGP chunks in Supabase to identify relevant content before ingesting new sources. ERCI is the successor to CCVM, so many elements have similar content. This helps avoid duplication and can inform source selection.

### Phase 1: Source Discovery

**3. Discover Sources (Perplexity API)**
```bash
python core/execution/primary_store/discover_sources.py \
  --queries courses/erci/tmp/primary_store/search_queries.json \
  --output courses/erci/tmp/primary_store/source_candidates.json \
  --course erci \
  --cost-log courses/erci/tmp/primary_store/cost_log.json
```

**Note:** The script now includes query caching and deduplication:
- Automatically loads existing candidates and skips already-processed queries
- Checks database for processed queries
- Only queries Perplexity for new queries
- Expected savings: 50-90% reduction in API calls on re-runs

**4. Score & Select Sources**
```bash
python core/execution/primary_store/score_sources.py \
  --candidates courses/erci/tmp/primary_store/source_candidates.json \
  --syllabus courses/erci/config/syllabus_elements.json \
  --output courses/erci/tmp/primary_store/sources_selected.json \
  --course erci
```

**4b. Validate Source Relevance (Pre-Ingestion)**
```bash
python core/execution/primary_store/validate_source_relevance.py \
  --sources courses/erci/tmp/primary_store/sources_selected.json \
  --syllabus courses/erci/config/syllabus_elements.json \
  --output courses/erci/tmp/primary_store/sources_validated.json \
  --course erci \
  --min-relevance-score 60
```

### Phase 2: Ingestion & Embedding

**5. Ingest Sources**
```bash
python core/execution/primary_store/ingest_sources.py \
  --sources courses/erci/tmp/primary_store/sources_validated.json \
  --output courses/erci/tmp/primary_store/ingested \
  --course erci
```

**6. Embed Chunks**
```bash
python core/execution/primary_store/embed_chunks.py \
  --ingestion-summary courses/erci/tmp/primary_store/ingested/ingestion_summary.json \
  --sources courses/erci/tmp/primary_store/sources_selected.json \
  --course erci \
  --cost-log courses/erci/tmp/primary_store/cost_log.json
```

### Phase 3: Coverage & Quality

**7. Compute Coverage**
```bash
python core/execution/primary_store/compute_coverage.py \
  --syllabus courses/erci/config/syllabus_elements.json \
  --sources courses/erci/tmp/primary_store/sources_selected.json \
  --output courses/erci/config/coverage_report.json \
  --course erci
```

**8. Check Quality Gates**
```bash
python core/execution/primary_store/quality_gate_check.py \
  --stage primarystore \
  --syllabus courses/erci/config/syllabus_elements.json \
  --coverage courses/erci/config/coverage_report.json \
  --sources courses/erci/tmp/primary_store/sources_selected.json \
  --element 1.1 \
  --course erci
```

### Utilities

**Check Status**
```bash
python core/execution/primary_store/check_status.py \
  --syllabus courses/erci/config/syllabus_elements.json \
  --coverage-report courses/erci/config/coverage_report.json \
  --course erci
```

**Track Costs**
```bash
python core/execution/primary_store/track_costs.py \
  --log-file courses/erci/tmp/primary_store/cost_log.json \
  --report
```

**Resume Pipeline**
```bash
python core/execution/primary_store/resume_pipeline.py \
  --syllabus courses/erci/config/syllabus_elements.json \
  --course erci \
  --stage primarystore \
  --list
```

## Processing Single Element

To process a single element (for testing):

```bash
# Step 1: Generate queries for element
python core/execution/primary_store/generate_queries.py \
  --input courses/erci/config/syllabus_elements.json \
  --output courses/erci/tmp/primary_store/search_queries.json \
  --element 1.1

# Step 2: Discover sources
python core/execution/primary_store/discover_sources.py \
  --queries courses/erci/tmp/primary_store/search_queries.json \
  --output courses/erci/tmp/primary_store/source_candidates.json \
  --element 1.1

# Step 3: Score sources
python core/execution/primary_store/score_sources.py \
  --candidates courses/erci/tmp/primary_store/source_candidates.json \
  --syllabus courses/erci/config/syllabus_elements.json \
  --output courses/erci/tmp/primary_store/sources_selected.json \
  --element 1.1

# Step 4: Ingest
python core/execution/primary_store/ingest_sources.py \
  --sources courses/erci/tmp/primary_store/sources_selected.json \
  --output courses/erci/tmp/primary_store/ingested \
  --element 1.1

# Step 5: Embed
python core/execution/primary_store/embed_chunks.py \
  --ingestion-summary courses/erci/tmp/primary_store/ingested/ingestion_summary.json \
  --sources courses/erci/tmp/primary_store/sources_selected.json \
  --element 1.1

# Step 6: Compute coverage
python core/execution/primary_store/compute_coverage.py \
  --syllabus courses/erci/config/syllabus_elements.json \
  --sources courses/erci/tmp/primary_store/sources_selected.json \
  --output courses/erci/config/coverage_report.json \
  --element 1.1

# Step 7: Check quality gates
python core/execution/primary_store/quality_gate_check.py \
  --stage primarystore \
  --syllabus courses/erci/config/syllabus_elements.json \
  --coverage courses/erci/config/coverage_report.json \
  --sources courses/erci/tmp/primary_store/sources_selected.json \
  --element 1.1
```

## Environment Variables Required

```bash
# OpenAI (for embeddings and parsing)
OPENAI_API_KEY=your_key_here

# Perplexity (for source discovery)
PERPLEXITY_API_KEY=your_key_here

# Supabase (for storage)
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your_service_role_key_here
```

## Database Tables

The following tables are created in Supabase:
- `syllabus_elements` - All parsed syllabus elements (synced from JSON)
- `sources` - Approved source metadata
- `documents` - Versioned document downloads
- `chunks` - Embedded text chunks (uses existing table with metadata)
- `element_sources` - Evidence pack mapping
- `search_queries` - Generated search queries (audit trail)
- `source_candidates` - Perplexity search results
- `primary_store_notes` - Authored notes (separate from user notes)
- `volatile_facts` - Volatile facts registry

**Note:** Tables are created automatically via migration. JSON files remain the source of truth for initial parsing and human review.

## Output Structure

```
courses/erci/
├── config/
│   ├── syllabus_elements.json      # Parsed syllabus
│   └── coverage_report.json        # Coverage scores
├── tmp/primary_store/
│   ├── search_queries.json         # Generated queries
│   ├── source_candidates.json      # Discovered URLs
│   ├── sources_selected.json       # Scored & selected sources
│   ├── ingested/                   # Fetched documents
│   │   ├── raw/                    # Raw HTML/PDF files
│   │   ├── extracted/              # Extracted text
│   │   └── documents/              # Document records
│   ├── cost_log.json               # Cost tracking
│   └── checkpoint.json             # Pipeline checkpoint
```

## Notes

- **Sequential Processing**: Process one element at a time to production-ready quality
- **Quality Gates**: Elements must pass quality gates before proceeding to next
- **Cost Tracking**: All API costs are tracked automatically
- **Resume Capability**: Pipeline can resume from last checkpoint after errors
- **Existing Content**: CCVM and NEGP are already in Supabase chunks table
