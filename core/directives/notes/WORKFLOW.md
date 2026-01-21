# Notes Generation Workflow — ERCI/CIRE

## Overview

This document describes the complete workflow for generating comprehensive, textbook-style notes for the ERCI (Examen réglementaire canadien sur les investissements) course.

**Goal:** Produce high-quality French notes for all 99 syllabus sub-elements that serve as the single source of truth for downstream content generation (MCQs, mock exams, flashcards, case studies).

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    NOTES GENERATION WORKFLOW                             │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│  PHASE 1              PHASE 2              PHASE 3              PHASE 4 │
│  ┌──────────┐        ┌──────────┐        ┌──────────┐        ┌────────┐│
│  │ SYLLABUS │───────▶│ PRIMARY  │───────▶│   NOTE   │───────▶│VALIDATE││
│  │  PARSE   │        │  STORE   │        │ AUTHORING│        │& EXPORT││
│  └──────────┘        └──────────┘        └──────────┘        └────────┘│
│       │                   │                   │                   │     │
│       ▼                   ▼                   ▼                   ▼     │
│  syllabus_         sources +            note .md +          approved    │
│  elements.json     chunks in            metadata.json       notes +     │
│                    Supabase                                 downstream  │
│                                                             ready       │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Prerequisites

### Environment Setup

1. **API Keys** (in `.env`):
   ```
   OPENAI_API_KEY=your_key
   ANTHROPIC_API_KEY=your_key
   PERPLEXITY_API_KEY=your_key
   SUPABASE_URL=your_url
   SUPABASE_KEY=your_service_role_key
   ```

2. **Python Dependencies**:
   ```bash
   pip install -r core/requirements.txt
   ```

3. **Course Directory**:
   ```
   courses/erci/
   ├── source/
   │   └── syllabus/
   │       └── Appendix-1-Canadian-Investment-Regulatory-Exam-CIRE-Syllabus-FR.pdf
   ├── config/
   ├── output/
   │   └── notes/
   └── tmp/
   ```

---

## Phase 1: Syllabus Parsing

### Input
- `courses/erci/source/syllabus/Appendix-1-Canadian-Investment-Regulatory-Exam-CIRE-Syllabus-FR.pdf`

### Process
```bash
python core/execution/primary_store/parse_syllabus.py --course erci
```

### Output
- `courses/erci/config/syllabus_elements.json`

### Validation
```bash
# Verify all 99 elements extracted
python core/execution/primary_store/check_status.py --course erci --phase syllabus
```

Expected: 99 elements across 9 sections

---

## Phase 2: PrimaryStore Construction

### Step 2.1: Generate Search Queries

```bash
python core/execution/primary_store/generate_queries.py \
  --course erci \
  --elements all
```

**Output:** `courses/erci/tmp/primary_store/search_queries.json`

### Step 2.2: Discover Sources

```bash
python core/execution/primary_store/discover_sources.py \
  --course erci \
  --elements all
```

**Output:** `courses/erci/tmp/primary_store/source_candidates.json`

**Cost:** ~$6 for Perplexity API (1,200 queries)

### Step 2.3: Score & Select Sources

```bash
python core/execution/primary_store/score_sources.py --course erci
```

**Output:** Sources promoted to `sources` table in Supabase

### Step 2.4: Ingest Sources

```bash
python core/execution/primary_store/ingest_sources.py \
  --course erci \
  --approved-only
```

**Output:**
- Raw files in `courses/erci/tmp/primary_store/raw/`
- Extracted text in `courses/erci/tmp/primary_store/extracted/`
- Records in `documents` table

### Step 2.5: Chunk & Embed

```bash
python core/execution/primary_store/embed_chunks.py --course erci
```

**Output:** Chunks with embeddings in `chunks` table

**Cost:** ~$1-2 for OpenAI embeddings

### Step 2.6: Compute Coverage

```bash
python core/execution/primary_store/compute_coverage.py --course erci
```

**Output:**
- `courses/erci/config/coverage_report.json`
- `element_sources` table populated
- `syllabus_elements.status` updated

### Phase 2 Validation

```bash
python core/execution/primary_store/check_status.py --course erci --phase primarystore
```

**Expected Output:**
```
PrimaryStore Status for ERCI
============================
Elements covered: 95/99 (96%)
Elements partial: 4/99 (4%)
Elements needing sources: 0/99 (0%)

Tier Distribution:
- Tier A sources: 145
- Tier B sources: 89
- Tier C sources: 67

Total chunks: 8,432
Average chunks per element: 85
```

---

## Phase 3: Note Authoring

### Step 3.1: Generate Single Note

```bash
python core/execution/notes/generate_note.py \
  --course erci \
  --element 1.1
```

**Input:**
- Syllabus element definition
- PrimaryStore chunks for element
- Related element notes (if available)

**Output:**
- `courses/erci/output/notes/element_1/1.1_apercu_acvm.md`
- `courses/erci/output/notes/metadata/1.1_metadata.json`

### Step 3.2: Validate Note

```bash
python core/execution/notes/validate_note.py \
  --course erci \
  --element 1.1
```

**Checks:**
- All syllabus sub-points addressed
- Cognitive level markers present
- Minimum examples included
- Sources cited
- Word count in range (1,500-4,000)

### Step 3.3: Batch Generate

```bash
# Generate all notes for a section
python core/execution/notes/batch_generate.py \
  --course erci \
  --section 1

# Generate range of elements
python core/execution/notes/batch_generate.py \
  --course erci \
  --start 1.1 \
  --end 3.17

# Resume from last incomplete
python core/execution/notes/batch_generate.py \
  --course erci \
  --resume
```

### Step 3.4: Extract Downstream Metadata

```bash
python core/execution/notes/extract_downstream_metadata.py \
  --course erci \
  --element 1.1
```

**Output:** `courses/erci/output/notes/metadata/1.1_metadata.json`

Contains:
- `key_terms` for flashcards
- `testable_facts` for MCQs
- `calculations` for calculation questions
- `scenarios` for case studies

### Phase 3 Validation

```bash
python core/execution/notes/check_status.py --course erci
```

**Expected Output:**
```
Notes Status for ERCI
=====================
Notes approved: 45/99 (45%)
Notes in review: 12/99 (12%)
Notes draft: 8/99 (8%)
Notes todo: 34/99 (34%)

Quality Metrics:
- Average word count: 2,450
- Average examples per note: 2.3
- Average sources cited: 4.1

Downstream Ready: 45/99 elements have metadata extracted
```

---

## Phase 4: Validation & Export

### Step 4.1: Full Validation Suite

```bash
python core/execution/notes/validate_all.py --course erci
```

**Checks:**
- All notes pass individual validation
- Cross-references resolve (no broken links)
- No duplicate content between elements
- Consistent terminology across notes

### Step 4.2: Export for Review

```bash
# Export to single PDF for human review
python core/execution/notes/export_pdf.py \
  --course erci \
  --section all

# Export to HTML for web viewing
python core/execution/notes/export_html.py \
  --course erci \
  --section all
```

**Output:**
- `courses/erci/output/notes/exports/erci_notes_complete.pdf`
- `courses/erci/output/notes/exports/html/`

### Step 4.3: Generate Downstream Content

Once notes are approved:

```bash
# Generate MCQs from notes
python core/execution/mcq/generate_from_notes.py \
  --course erci \
  --elements all

# Generate flashcards from notes
python core/execution/flashcards/generate_from_notes.py \
  --course erci \
  --elements all
```

---

## File Structure

```
courses/erci/
├── source/
│   └── syllabus/
│       └── Appendix-1-...FR.pdf
├── config/
│   ├── syllabus_elements.json      # Parsed syllabus
│   ├── coverage_report.json        # PrimaryStore coverage
│   └── notes_status.json           # Note generation status
├── output/
│   └── notes/
│       ├── element_1/
│       │   ├── 1.1_apercu_acvm.md
│       │   ├── 1.2_role_ocri.md
│       │   └── ...
│       ├── element_2/
│       │   └── ...
│       ├── metadata/
│       │   ├── 1.1_metadata.json
│       │   └── ...
│       └── exports/
│           ├── erci_notes_complete.pdf
│           └── html/
└── tmp/
    ├── primary_store/
    │   ├── search_queries.json
    │   ├── source_candidates.json
    │   ├── raw/
    │   └── extracted/
    └── notes/
        └── archive/
```

---

## Status Tracking

### Check Overall Progress

```bash
python core/execution/notes/check_status.py --course erci --verbose
```

### Status File Format

```json
// courses/erci/config/notes_status.json
{
  "last_updated": "2025-01-19T15:30:00Z",
  "summary": {
    "total_elements": 99,
    "approved": 45,
    "review": 12,
    "draft": 8,
    "todo": 34
  },
  "elements": {
    "1.1": {
      "status": "approved",
      "version": 1,
      "word_count": 2450,
      "examples_count": 3,
      "sources_count": 5,
      "metadata_extracted": true,
      "last_modified": "2025-01-19T14:00:00Z"
    },
    "1.2": {
      "status": "draft",
      "version": 1,
      "word_count": 1890,
      "validation_errors": ["Missing example for sub-point 3"]
    }
  }
}
```

---

## Troubleshooting

### "Element has insufficient source coverage"

```bash
# Check coverage for specific element
python core/execution/primary_store/compute_coverage.py \
  --course erci \
  --element 5.3 \
  --verbose

# Run additional source discovery
python core/execution/primary_store/discover_sources.py \
  --course erci \
  --elements 5.3 \
  --queries-per-element 20
```

### "Note validation failed"

```bash
# Get detailed validation report
python core/execution/notes/validate_note.py \
  --course erci \
  --element 3.5 \
  --verbose

# Common fixes:
# - Add missing examples
# - Add cognitive level markers
# - Expand word count
# - Add source citations
```

### "Duplicate content detected"

```bash
# Find duplicates
python core/execution/notes/find_duplicates.py --course erci

# Usually means content should be in one element with cross-reference
# Edit notes to remove duplication and add cross-references
```

### "Cross-reference broken"

```bash
# Validate cross-references
python core/execution/notes/validate_crossrefs.py --course erci

# Fix by updating cross-references or generating missing target notes
```

---

## Cost Estimates

| Phase | Service | Estimated Cost |
|-------|---------|----------------|
| Phase 2.2 | Perplexity Search API | ~$6 |
| Phase 2.5 | OpenAI Embeddings | ~$2 |
| Phase 3 | Claude/GPT Note Generation | ~$15-25 |
| **Total** | | **~$25-35** |

---

## Timeline

| Phase | Estimated Duration |
|-------|-------------------|
| Phase 1: Syllabus Parsing | 30 minutes |
| Phase 2: PrimaryStore | 2-4 hours (mostly waiting) |
| Phase 3: Note Authoring | 1-2 weeks (99 elements) |
| Phase 4: Validation | 1-2 days |

---

## Related Directives

- `core/directives/primary_store/primary_store_generation.md` — Detailed PrimaryStore specification
- `core/directives/notes/note_authoring.md` — Detailed note authoring process
- `core/directives/mcq/WORKFLOW.md` — MCQ generation from notes
- `core/directives/flashcards/WORKFLOW.md` — Flashcard generation from notes

---

## Change Log

| Date | Version | Changes |
|------|---------|---------|
| 2025-01-19 | 1.0 | Initial workflow documentation |
