# ERCI/CIRE PrimaryStore & Notes Production System

## Overview

This directive defines the complete workflow for producing **comprehensive, textbook-style notes** for the Canadian Investment Regulatory Exam (ERCI/CIRE). The system builds a **PrimaryStore** (knowledge base) and uses it to author high-quality educational content.

**Key Principle:** There is no official textbook for ERCI. We build our own authoritative corpus by combining official regulatory sources (CIRO/OCRI, ACVM/CSA), pedagogical references (CCVM/CSI), and curated web sources—then transform that corpus into structured, exam-aligned notes.

**Production Strategy:**
- **Quality over speed**: Require Tier A sources for regulatory elements before proceeding
- **Sequential processing**: Process elements 1.1 → 9.12 in order, one at a time to production-ready quality
- **Iterative refinement**: Improve the process with each element, applying learnings to subsequent elements
- **Full pipeline first**: Build complete PrimaryStore pipeline, then test and improve before note production

---

## 🚀 Quick Start: Complete Pipeline for a New Element

**For developers/AI with no prior context: This is the complete, step-by-step process to generate production-ready notes for a syllabus element.**

### Prerequisites

1. **Environment Variables** (set in `.env` file or environment):
   ```bash
   OPENAI_API_KEY=your_openai_key
   PERPLEXITY_API_KEY=your_perplexity_key
   SUPABASE_URL=https://your-project.supabase.co
   SUPABASE_KEY=your_service_role_key
   ```
   - Optional (Windows): `PYTHONIOENCODING=utf-8` to prevent console mojibake

2. **Database Setup**: Supabase database with tables created (see migrations in `core/execution/primary_store/migrations/`)
   - Ensure `source_candidates` includes columns: `query` (TEXT, non-null recommended) and `component_scores` (JSONB)
   - Recommended: unique constraint on (`url`, `element_id`) for safe upserts

3. **Working Directory**: `C:\Users\User\Desktop\DF_Pro_Content` (or your project root)
4. **Recommended Python packages**:
   - `psutil` for PID-aware lock cleanup (prevents stale lock failures)
   - `beautifulsoup4` for reliable HTML extraction during ingestion

**Lock file behavior:**
- Scripts use lock files to prevent concurrent runs
- With `psutil` installed, stale locks are auto-cleared when the PID is no longer running

### Complete Pipeline: Element 1.X (Example)

**Run these commands in sequence for a new element (e.g., 1.3):**

#### Step 1: Generate Search Queries
```bash
# First, export element from database to JSON (if not in syllabus JSON)
python -c "import json; from supabase import create_client; import os; from dotenv import load_dotenv; load_dotenv(); supabase = create_client(os.getenv('SUPABASE_URL'), os.getenv('SUPABASE_KEY')); elem = supabase.table('syllabus_elements').select('*').eq('element_id', '1.3').execute().data[0]; f = open('courses/erci/tmp/primary_store/syllabus_1.3.json', 'w', encoding='utf-8'); json.dump({'elements': [elem]}, f, indent=2, ensure_ascii=False); f.close()"

# Generate queries
python core/execution/primary_store/generate_queries.py \
  --input courses/erci/tmp/primary_store/syllabus_1.3.json \
  --element 1.3 \
  --output courses/erci/tmp/primary_store/search_queries_1.3.json \
  --course erci
```
**Output:** `courses/erci/tmp/primary_store/search_queries_1.3.json` (15 queries)

**Query quality rules (CRITICAL):**
- Queries must contain concrete sub-point content or explicit law names
- Avoid generic keyword-only queries
- For law-heavy elements, include Justice Laws statute URLs (PDFs)
- For economic theory / macro elements, prioritize Bank of Canada + StatCan + university sources; avoid CIRO/OCRI-only query sets
- For financial statement analysis elements, prioritize CPA Canada / IFRS / CFA / CSI sources; avoid CIRO-only query sets
- For takeover bid / continuous disclosure elements, seed CSA instruments (NI 62-104, NI 51-102) and AMF guidance before CIRO/OCRI
- For market analysis methods elements (fundamental/quant/technical/microstructure), prioritize CFA/CSI/academic sources; avoid CIRO/OCRI-only query sets
- For market analysis methods elements, prefer CFA/CSI sources ahead of Bank of Canada research papers when selecting sources
- For market analysis methods elements, allow a small reliability boost for CFA/CSI sources to avoid over-rejecting core pedagogy
- Avoid CSI course landing pages (study tools/curriculum) unless they contain substantive content; prioritize PDFs and academic sources
- Strongly de-prioritize csi.ca/learning/courses pages; treat as non-authoritative unless PDF content exists
- If CFA Institute assets 404, reject before AI validation and fall back to academic sources
- For market analysis methods, allow vetted academic/courseware PDFs (microstructure/technical/quant) to pass the reliability gate
- Ensure at least one academic/courseware PDF is included for market analysis methods when available
- Include at least one microstructure-focused academic PDF when available

#### Step 2: Discover Sources (Perplexity API)
```bash
python core/execution/primary_store/discover_sources.py \
  --queries courses/erci/tmp/primary_store/search_queries_1.3.json \
  --output courses/erci/tmp/primary_store/source_candidates_1.3.json \
  --course erci \
  --max-results-per-query 10 \
  --delay 1
```
**Output:** `courses/erci/tmp/primary_store/source_candidates_1.3.json` (candidate URLs)
**Cost Tracking:** Automatically tracked in `courses/erci/output/notes/api_usage.json`

#### Step 3: Score and Select Sources
```bash
python core/execution/primary_store/score_sources.py \
  --candidates courses/erci/tmp/primary_store/source_candidates_1.3.json \
  --syllabus courses/erci/tmp/primary_store/syllabus_1.3.json \
  --output courses/erci/tmp/primary_store/sources_selected_1.3.json \
  --course erci \
  --element 1.3
```
**Output:** `courses/erci/tmp/primary_store/sources_selected_1.3.json` (8-12 selected sources)

#### Step 4: Ingest Sources
```bash
python core/execution/primary_store/ingest_sources.py \
  --sources courses/erci/tmp/primary_store/sources_selected_1.3.json \
  --output courses/erci/tmp/primary_store/ingested_1.3 \
  --course erci \
  --element 1.3
```
**Output:** `courses/erci/tmp/primary_store/ingested_1.3/` (extracted text files)

#### Step 5: Chunk and Embed Sources
```bash
python core/execution/primary_store/embed_chunks.py \
  --ingestion-summary courses/erci/tmp/primary_store/ingested_1.3/ingestion_summary.json \
  --sources courses/erci/tmp/primary_store/sources_selected_1.3.json \
  --course erci
```
**Output:** Chunks stored in `primary_store_chunks` table, linked to element via `chunk_elements`
**Cost Tracking:** Embedding tokens tracked in `api_usage.json`

#### Step 6: Generate Note
```bash
python core/execution/notes/generate_note.py \
  --syllabus courses/erci/tmp/primary_store/syllabus_1.3.json \
  --sources courses/erci/tmp/primary_store/sources_selected_1.3.json \
  --output-dir courses/erci/output/notes \
  --course erci \
  --element 1.3
```
**Output:** 
- Note file: `courses/erci/output/notes/element_1/1.3_*.md`
- Stored in `primary_store_notes` table
- **Automatically** parses and stores sections in `note_sections` table
**Cost Tracking:** Note generation tokens tracked in `api_usage.json`

#### Step 7: Automated Assessment & Improvement Pipeline ⭐ **RECOMMENDED**
```bash
python core/execution/primary_store/assess_and_improve_pipeline.py \
  --element 1.3 \
  --course erci \
  --output-dir courses/erci/tmp/primary_store/assessments \
  --max-iterations 3
```

**What this does automatically:**
1. **Assesses** note quality (thoroughness, clarity, succinctness) using `gpt-5-mini`
2. **Applies** all high-priority improvements automatically (if any found and score < 90)
3. **Re-assesses** after improvements to get post-improvement score
4. **Saves only the post-improvement assessment** to consolidated file (or initial assessment if no improvements applied)
5. **Iterates** up to `--max-iterations` times or until score ≥90 (default: 1 iteration)

**Output:**
- Individual assessment: `courses/erci/tmp/primary_store/assessments/1.3_coverage_assessment.json`
- **Consolidated assessments**: `courses/erci/tmp/primary_store/assessments/element_1_assessments.json`
- Improved note (if improvements applied)
- Updated sections in `note_sections` table
- Cost tracking updated in `api_usage.json`

**Consolidated Assessment File Structure:**
```json
{
  "section": "1",
  "last_updated": "2026-01-20T14:48:51.706591",
  "assessments": {
    "1.3": {
      "iteration": 1,
      "assessed_at": "2026-01-20T14:48:51.240646",
      "assessment": {
        "overall_score": 88,
        "thoroughness_score": 92,
        "clarity_score": 88,
        "succinctness_score": 80,
        "improvements": [...],
        "missing_sub_points": [...],
        "strengths": [...]
      },
      "note_version": 2
    }
  }
}
```

**Important:** The consolidated file contains **only the post-improvement assessment** (or the initial assessment if no improvements were applied). This ensures the saved assessment reflects the final state of the note after all improvements.

**Stopping Conditions:**
- No high-priority improvements found
- Score ≥90/100
- Maximum iterations reached

### Expected Results

After running the complete pipeline:
- ✅ Note generated and stored in database
- ✅ Sections parsed and stored with embeddings
- ✅ Coverage assessed (score ≥80 recommended)
- ✅ High-priority improvements automatically applied (if any)
- ✅ Post-improvement assessment saved to `element_{section}_assessments.json` (reflects final note state)
- ✅ Cost tracking in `courses/erci/output/notes/api_usage.json`

### Cost Tracking

**Automatic tracking** in `courses/erci/output/notes/api_usage.json`:
- Perplexity queries (per element)
- OpenAI embeddings (per element)
- OpenAI chat completions (note generation, assessments, improvements)
- Per-element breakdown and totals

**View costs:**
```bash
cat courses/erci/output/notes/api_usage.json
```

---

## System Architecture

### High-Level Pipeline

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         PRODUCTION PIPELINE                              │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐               │
│  │   PHASE 1    │    │   PHASE 2    │    │   PHASE 3    │               │
│  │   SOURCE     │───▶│   PRIMARY    │───▶│    NOTE      │               │
│  │  DISCOVERY   │    │    STORE     │    │  AUTHORING   │               │
│  └──────────────┘    └──────────────┘    └──────────────┘               │
│        │                    │                    │                       │
│        ▼                    ▼                    ▼                       │
│  - Parse syllabus     - Fetch/extract      - Generate prose             │
│  - Generate queries   - Version/hash       - Integrate examples         │
│  - Discover URLs      - Chunk/embed        - Align to cognitive levels  │
│  - Score reliability  - Map to elements    - Quality validation         │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐   │
│  │                      PHASE 4: DOWNSTREAM                          │   │
│  │    Notes ──▶ MCQs | Mock Exams | Flashcards | Case Studies        │   │
│  └──────────────────────────────────────────────────────────────────┘   │
│                                                                          │
└─────────────────────────────────────────────────────────────────────────┘
```

### Multi-Element Architecture

**Key Principle:** A single chunk or source can be relevant to multiple syllabus elements. We use a normalized architecture with junction tables to avoid duplication and enable source reuse.

**Architecture Diagram:**
```
primary_store_chunks (element-agnostic)
    ↓
chunk_elements (junction table: chunk_id ↔ element_id)
    ↓
syllabus_elements

sources (element-agnostic)
    ↓
element_sources (junction table: element_id ↔ source_id)
    ↓
syllabus_elements
```

**Benefits:**
1. **No Duplication**: Chunks and sources stored once, linked to multiple elements via junction tables
2. **Efficient Storage**: Saves space and embedding costs (no duplicate chunks)
3. **Cross-Element Discovery**: When processing element 1.2, automatically finds relevant chunks from element 1.1
4. **Source Reuse**: Sources already ingested for one element can be linked to other elements without re-ingestion
5. **Unified Search**: Can search across both `chunks` (CCVM/NEGP) and `primary_store_chunks` (ERCI)

**Pipeline Flow for New Element (e.g., 1.2):**
1. **Query Existing CCVM/NEGP** - Search existing `chunks` table for relevant content
2. **Query Existing PrimaryStore** - Search `primary_store_chunks` for chunks from other elements (e.g., 1.1) that are relevant to 1.2
3. **Link Existing Content** - Link reusable chunks and sources to 1.2 via junction tables
4. **Discover New Sources** - Only discover sources NOT already in the system
5. **Validate & Ingest** - Only process NEW sources (reusable sources already ingested)
6. **Embed Chunks** - Embed NEW sources only, link via `chunk_elements` junction table
7. **Compute Coverage** - Query both `chunks` (CCVM/NEGP) and `primary_store_chunks` (ERCI), filter by element via `chunk_elements`

---

## Phase 1: Syllabus Parsing & Source Discovery

### 1.1 Syllabus Structure

The ERCI syllabus (January 2025) contains **9 elements** with **~99 sub-elements**:

| Élément | Titre | Questions | Sous-éléments |
|---------|-------|-----------|---------------|
| 1 | Aperçu du cadre de réglementation | 11 | 1.1–1.11 |
| 2 | Relations avec les clients potentiels | 11 | 2.1–2.11 |
| 3 | Étendue des relations avec les clients | 17 | 3.1–3.17 |
| 4 | Traitement des plaintes des clients | 6 | 4.1–4.7 |
| 5 | Analyse du marché et des sociétés | 9 | 5.1–5.9 |
| 6 | Intégrité du marché, exécution et règlement | 13 | 6.1–6.12 |
| 7 | Titres, produits gérés et fonds communs | 21 | 7.1–7.12 |
| 8 | Dérivés | 6 | 8.1–8.8 |
| 9 | Conflits d'intérêts et déontologie | 16 | 9.1–9.12 |

**Cognitive Levels** (cumulative—higher levels include lower):
- **Connaître**: Recall facts, rules, principles
- **Comprendre**: Demonstrate understanding, explain, describe
- **Mettre en application**: Use information in new situations, calculate, interpret
- **Analyser**: Examine information, draw conclusions, compare

### 1.2 Syllabus Parsing

**Input:** `courses/erci/source/syllabus/Appendix-1-Canadian-Investment-Regulatory-Exam-CIRE-Syllabus-FR.pdf`

**Output:** 
- `courses/erci/config/syllabus_elements.json` (JSON file - source of truth)
- `syllabus_elements` table in Supabase (operational database)

**Hybrid Storage Approach:**
- **JSON file**: Source of truth for parsing, human review, version control
- **Database table**: Operational store for queries, status updates, relationships
- **Sync script**: Keeps JSON and database synchronized

```json
{
  "elements": [
    {
      "element_id": "1.1",
      "section_id": "1",
      "section_title": "Aperçu du cadre de réglementation des valeurs mobilières au Canada",
      "title": "Comprendre le rôle et le pouvoir des ACVM...",
      "cognitive_level": "comprendre",
      "sub_points": [
        "Territoire de compétence des ACVM",
        "Mandat et objectifs des ACVM",
        "..."
      ],
      "keywords_fr": ["ACVM", "valeurs mobilières", "réglementation provinciale"],
      "keywords_en": ["CSA", "securities", "provincial regulation"],
      "exam_weight": 11,
      "status": "todo"
    }
  ]
}
```

**Execution:** 
- `core/execution/primary_store/parse_syllabus.py` - Parses PDF and writes to both JSON and database
- `core/execution/primary_store/sync_to_database.py` - Syncs between JSON and database

### 1.3 Source Tier Classification

Sources are classified into reliability tiers:

| Tier | Type | Examples | Trust Level |
|------|------|----------|-------------|
| **A** | Regulatory/Legal | CIRO/OCRI, ACVM/CSA, AMF, Justice Laws, CANAFE | Authoritative |
| **B** | Pedagogical Reference | CCVM/CSI courses, NEGP, FCPI guides | High trust |
| **C** | Supplemental | Universities, expert publishers, bank education sites | Supporting |

**Governance Rules:**
- Elements about **rules/deadlines/formal obligations** → **REQUIRE ≥1 Tier A source** before proceeding (quality over speed)
- Elements about **concepts/theory** → Tier B sufficient, Tier C as supplement
- **Contradictions** between sources → flag for manual review, set `status = "needs_review"`
- **Quality gates**: Element cannot proceed to note authoring without meeting coverage requirements

### 1.4 Priority Sources (Pre-Approved)

These sources are pre-approved and should be searched first:

**Tier A (Authoritative):**
- `ciro.ca` / `ocri.ca` — CIRO rules, guidance notes, bulletins
- `lautorite.qc.ca` — AMF regulations (Quebec)
- `securities-administrators.ca` — CSA/ACVM national instruments
- `laws-lois.justice.gc.ca` — Federal laws (LRPCFAT, Code criminel)
- `fintrac-canafe.gc.ca` — AML/ATF regulations

**Tier B (Pedagogical):**
- `csi.ca` — CSI course materials (CCVM, NEGP)
- `fcpi.ca` — CIPF investor protection
- `osfi-bsif.gc.ca` — OSFI guidelines
- `bankofcanada.ca` — Monetary policy, economic indicators
- `statcan.gc.ca` / `www150.statcan.gc.ca` — Official macroeconomic data

**Tier C (Supplemental):**
- Major bank education portals (TD, RBC, BMO learning centers)
- University finance departments (HEC, Rotman, Schulich)
- CFA Institute educational content

### 1.5 Search Query Generation

For each `element_id`, generate **10-15 targeted queries** in French. Queries must be specific and include sub-point content or explicit law names. Avoid generic keyword lists.

**Query Patterns:**
```
1. "{exact_term} {concept} Canada réglementation"
2. "site:ciro.ca {keywords}"
3. "site:lautorite.qc.ca {keywords}"
4. "{concept} courtier en placement règles"
5. "{acronym} définition Canada valeurs mobilières"
6. "{concept} OCRI guide PDF"
7. "Règlement 31-103 {topic}"
8. "{topic} Loi sur les valeurs mobilières"
```

**Output:** `courses/erci/tmp/primary_store/search_queries.json`

**Execution:** `core/execution/primary_store/generate_queries.py`

**Built-in safeguards:**
- `sub_points` are normalized if stored as JSON strings
- Queries are filtered for specificity (minimum token count + anchor terms)
- Fallback queries are law-specific (Justice Laws PDFs)

### 1.6 Query Existing CCVM/NEGP Content (Before Ingestion)

**Purpose:** ERCI is the successor to CCVM, so many elements have similar content. This step searches existing CCVM/NEGP chunks in Supabase to:
- Identify what content already exists
- Avoid duplicating work
- Inform source selection (focus on gaps)
- Leverage existing high-quality content

**Process:**
1. For each element, generate a semantic search query from element description + keywords
2. Search existing `chunks` table for courses: `ccvm_2`, `negp`
3. Use Supabase RPC `match_chunks` (server-side vector search) to find relevant chunks
4. Return top 20 most similar chunks per element
5. Store results with similarity scores and source course metadata

**Output:** `courses/erci/tmp/primary_store/existing_content.json`

**Execution:** `core/execution/primary_store/query_existing_content.py`

**Note:** This runs BEFORE discovering new sources, so we know what content gaps exist.

### 1.6b Query Existing PrimaryStore Chunks (Before Source Discovery)

**Purpose:** When processing a new element (e.g., 1.2), check if sources already ingested for other elements (e.g., 1.1) might also be relevant. This avoids duplicate ingestion and leverages existing content.

**Process:**
1. For the target element, generate a semantic search query from element description + keywords
2. Search existing `primary_store_chunks` table using semantic search
3. Filter out chunks already linked to this element (via `chunk_elements` junction table)
4. Group chunks by source to identify reusable sources
5. Filter sources by minimum similarity threshold (default: 0.70)
6. Link reusable chunks and sources to the new element via junction tables

**Output:** `courses/erci/tmp/primary_store/existing_primary_store_{element_id}.json`

**Execution:** 
- `core/execution/primary_store/query_existing_primary_store.py` - Query existing chunks
- `core/execution/primary_store/link_existing_chunks_to_element.py` - Link chunks/sources to element

**Note:** This runs BEFORE discovering new sources for the element. Reusable sources are linked but NOT re-ingested.

### 1.7 URL Discovery (Perplexity Search API) - Skip Existing Sources

**Important:** Before discovering new sources, check if any existing sources are reusable (see 1.6b). Only discover sources NOT already in the system.

**Process:**
1. Check `source_candidates` table and `sources` table for existing URLs
2. Skip sources already ingested (check by canonical URL)
3. Execute queries against Perplexity for remaining sources
4. Collect top 10 URLs per query
5. Deduplicate by canonical URL
6. Store in `source_candidates` table

**Quality enforcement:**
- Queries must not be generic; they must embed sub-point language or explicit statutes
- For law-heavy elements, include Justice Laws URLs directly to avoid discovery misses
- Direct URL queries (starting with http) are auto-seeded as candidates without Perplexity calls
- For AML elements, seed the PCMLTFA statute PDF (`P-24.501.pdf`)
- For benchmark/index elements, include index provider sources (MSCI, S&P Dow Jones, FTSE Russell, ICE BofA)
  - Seed URLs for index providers are acceptable (MSCI, S&P Dow Jones, FTSE Russell, ICE)
- Do not seed index providers for macro indicators (CPI, unemployment, GDP) even if the word "indice" appears
- For cross-border client elements, include FATCA/CRS and IRS forms (W-9/W-8BEN) with CRA/IRS/SEC sources
  - Cross-border detection should match accented variants (étranger, transfrontalière, non-résident, États-Unis)

**Efficiency safeguards:**
- If statute URLs are seeded, reduce `max-results-per-query` to 5
- Cache zero-result queries in `perplexity_zero_queries.json` and auto-skip in future runs

**API Details:**
- Endpoint: Perplexity Search API
- Cost: ~$5 / 1000 requests
- Use: **URL discovery only** — never use Perplexity's generated text as source

**Process:**
1. Execute queries against Perplexity
2. Collect top 10 URLs per query
3. Deduplicate by canonical URL
4. Store in `source_candidates` table

**Pre-filtering (Auto-reject):**
- Forums: reddit.com, quora.com, forums.*
- User-generated: wikipedia.org (use for leads only)
- Login walls, error pages, dead links
- Non-Canadian jurisdictions (unless explicitly relevant)

**Output:** `courses/erci/tmp/primary_store/source_candidates.json`

**Execution:** `core/execution/primary_store/discover_sources.py`

---

## Phase 2: PrimaryStore Construction

### 2.1 Source Scoring & Selection

**Reliability Score (0-100):**

| Criterion | Weight | Scoring |
|-----------|--------|---------|
| **Authority** | 40% | 5=regulator, 4=association, 3=academia, 2=media, 1=blog, 0=forum |
| **Traceability** | 20% | Clear author, update date, references to official docs |
| **Recency** | 15% | Higher for volatile topics (rules/thresholds) |
| **Stability** | 15% | PDF > static HTML > dynamic page |
| **Consistency** | 10% | Cross-source agreement |

**Automatic Decisions:**
- `score >= 80` → `approved` (auto-ingest)
- `60-79` → `needs_review` (ingest but flag)
- `< 60` → `rejected` (skip)

**Financial statement analysis rule:**
- Prioritize CPA Canada / IFRS / CFA / CSI sources over Bank of Canada macro reports; only keep BoC sources if needed to fill gaps

**Statute inclusion rule:**
- For legal elements, ensure at least one Justice Laws statute source is selected when available
- For legal elements, cap non-statute sources to 3 to avoid noise
 - For takeover/continuous disclosure elements, allow up to 6 non-statute sources so CSA instruments (NI 51-102, NI 62-104) are included

**Benchmark inclusion rule:**
- For benchmark/index elements, only auto-include index provider sources if they are approved or needs_review (never force rejected sources)

**Takeover/continuous disclosure inclusion rule:**
- Ensure at least one CSA instrument source (securities-administrators.ca) is included when available
- Prefer CSA instruments with explicit numbers (NI 51-102, NI 62-104, NI 62-103) over general CSA FAQs
- If CSA PDFs 404, use official provincial/SEDI mirrors of the instruments as fallback

**Per-Element Limits:**
- Keep up to **30 candidates** (audit trail)
- Promote up to **8 sources** into active evidence pack

**Execution:** `core/execution/primary_store/score_sources.py`

### 2.1b Pre-Ingestion Relevance Validation

**Purpose:** Validate that selected sources actually contain relevant content before costly ingestion.

**Process:**
1. For each selected source, fetch a preview (title, snippet, sample text)
2. Use AI to evaluate relevance to element's description and sub-points
    - If AI response is not valid JSON, retry once with strict JSON instructions
    - If the URL is a static Bank of Canada PDF and returns 404, reject before AI validation
    - If a CPA Canada asset returns 403/404, reject before AI validation to avoid ingestion failures
    - If a CSA PDF (securities-administrators.ca) returns 404, reject before AI validation
    - If an HEC chair PDF returns 403/404, reject before AI validation
    - Reject UAT/preproduction domains (e.g., uat-*.ciro.ca) before AI validation
    - Reject MSCI assets that return 403/404 before AI validation
3. Score relevance (0-100) based on:
   - Does source discuss topics related to this element?
   - Does it cover any of the sub-points?
   - Is it relevant to Canadian securities regulation for this topic?
4. Filter sources: `relevance_score >= 60` → approved, `< 60` → rejected

**Statute override (CRITICAL):**
- Auto-approve sources from `laws-lois.justice.gc.ca` (official statutes)

**Output:** `courses/erci/tmp/primary_store/sources_validated.json`

**Execution:** `core/execution/primary_store/validate_source_relevance.py`

**Note:** This prevents ingesting irrelevant sources, saving time and API costs.

### 2.2 Deterministic Ingestion Pipeline

For each approved source:

```
┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐
│  FETCH  │───▶│  HASH   │───▶│ EXTRACT │───▶│ NORMALIZE│───▶│  CHUNK  │
└─────────┘    └─────────┘    └─────────┘    └─────────┘    └─────────┘
     │              │              │              │              │
     ▼              ▼              ▼              ▼              ▼
 Download       SHA-256        HTML→Text      Cleanup        Split by
 raw file       for version    PDF→Text       whitespace     heading/
                detection      extraction     preserve       length
                                              structure
```

**Versioning Logic:**
- Compare `content_hash` with previous version
- If unchanged: skip re-processing
- If changed: create new `document.version++`, re-embed

**Execution:** `core/execution/primary_store/ingest_sources.py`

**Efficiency safeguard:**
- Only launch Playwright/Chrome if at least one source is non-PDF and from a known bot-protected domain (CIRO/OCRI/AMF/Canada.ca)
 - For bot-protected domains, PDFs also require the browser path
- CPA Canada assets may require the browser path due to 403 blocks
- HEC chair PDFs may require the browser path due to 403 blocks
- Canada.ca content may require the browser path due to timeouts

**PDF fallback safeguard:**
- If PDF extraction returns empty text, attempt HTML extraction/cleanup as a fallback
- If a `static.bankofcanada.ca` PDF returns 404, retry once with the same path on `www.bankofcanada.ca` before failing
- Treat extractions under 200 characters as failed to avoid storing empty documents

### 2.3 Chunking Strategy

**Parameters:**
- Chunk size: **800-1500 characters**
- Overlap: **150 characters**
- Prefer splitting at: headings (H2/H3) > paragraphs > sentences

**Chunk Storage:**
- Chunks are stored in `primary_store_chunks` table (separate from CCVM/NEGP `chunks` table)
- Chunks are **element-agnostic** (no `element_id` column in the chunks table)
- Element linkage is done via `chunk_elements` junction table (many-to-many relationship)

### 2.4 Multi-Element Architecture

**Key Principle:** A single chunk or source can be relevant to multiple syllabus elements. We use a normalized architecture with junction tables to avoid duplication.

**Architecture:**
```
primary_store_chunks (element-agnostic)
    ↓
chunk_elements (junction table: chunk_id ↔ element_id)
    ↓
syllabus_elements

sources (element-agnostic)
    ↓
element_sources (junction table: element_id ↔ source_id)
    ↓
syllabus_elements
```

**Benefits:**
1. **No Duplication**: Chunks and sources stored once, linked to multiple elements
2. **Efficient Storage**: Saves space and embedding costs
3. **Cross-Element Discovery**: Automatically finds relevant content from other elements
4. **Unified Search**: Can search across both `chunks` (CCVM/NEGP) and `primary_store_chunks` (ERCI)

**Pipeline Flow for New Element (e.g., 1.2):**
1. **Query Existing PrimaryStore** (`query_existing_primary_store.py`) - NEW STEP
   - Search `primary_store_chunks` for chunks from other elements (e.g., 1.1) that are relevant to 1.2
   - Group by source to identify reusable sources
   - Link chunks to 1.2 via `chunk_elements` junction table
   - Link sources to 1.2 via `element_sources` junction table
2. **Discover New Sources** - Only discover sources NOT already in the system
3. **Validate & Ingest** - Only process NEW sources (reusable sources already ingested)
4. **Embed Chunks** - Embed NEW sources only, link via `chunk_elements` junction table
5. **Compute Coverage** - Query both `chunks` (CCVM/NEGP) and `primary_store_chunks` (ERCI), filter by element via `chunk_elements`

### 2.5 Embedding & Storage

**Vector Database:** Supabase + pgvector

**Existing Content:**
- **CCVM and NEGP** full text already embedded in Supabase `chunks` table
- Pipeline queries existing content **before ingestion** (Phase 1.6) to identify what exists
- Pipeline queries existing PrimaryStore chunks **before source discovery** (Phase 1.6b) to reuse sources across elements
- Pipeline will discover and add **additional sources** (regulatory, supplemental) to fill gaps
- Existing chunks are queried during note authoring and combined with new sources

**Tables:**

```sql
-- syllabus_elements: All learning objectives
-- sources: Approved source metadata (element-agnostic)
-- documents: Versioned downloads
-- primary_store_chunks: Embedded text chunks for ERCI (element-agnostic)
-- chunks: Embedded text chunks for CCVM/NEGP (existing content)
-- chunk_elements: Junction table linking chunks to elements (many-to-many)
-- element_sources: Junction table linking sources to elements (many-to-many)
```

**Execution:** `core/execution/primary_store/embed_chunks.py`

### 2.6 Coverage Scoring

Two approaches are available for coverage assessment:

#### 2.6.1 Keyword-Based Coverage (Legacy)

For each `element_id`, compute coverage using keyword matching:

```
coverage_score = weighted_average(
  keyword_hits,           -- Do chunks contain element keywords?
  semantic_similarity,    -- Embedding similarity to element description
  tier_diversity,         -- Mix of A/B/C sources
  text_volume            -- Sufficient content volume
)
```

**Script:** `compute_coverage.py`

**Status Updates:**
- `coverage_score >= 80` → `status = "covered"`
- `coverage_score 50-79` → `status = "partial"`
- `coverage_score < 50` → `status = "needs_sources"`

**Output:** `courses/erci/config/coverage_report.json`

#### 2.6.2 AI-Based Coverage Assessment (Recommended)

Uses `gpt-5-mini` to evaluate if notes thoroughly, clearly, and succinctly answer the element requirements.

**Two scripts available:**

1. **`assess_coverage_ai.py`** - Simple assessment for notes ≤20,000 characters
   - Evaluates entire note at once
   - Provides scores for: Thoroughness, Clarity, Succinctness
   - Generates improvement recommendations
   - Extracts missing sub-points and strengths

2. **`assess_coverage_smart.py`** - Smart chunked assessment for large notes
   - Automatically uses stored sections from `note_sections` table if available
   - Two-pass approach:
     - Pass 1: Assess overall structure
     - Pass 2: Deep dive into key sections
   - Handles notes of any size efficiently
   - Synthesizes section-level assessments into final score

**Assessment Criteria:**
- **Thoroughness (40% weight)**: Do notes cover ALL sub-points? Appropriate depth?
- **Clarity (35% weight)**: Are concepts explained clearly? Appropriate language?
- **Succinctness (25% weight)**: Concise without being superficial? No redundancies?

**Output Format:**
```json
{
  "thoroughness_score": 0-100,
  "clarity_score": 0-100,
  "succinctness_score": 0-100,
  "overall_score": 0-100,
  "improvements": [
    {
      "priority": "high|medium|low",
      "category": "thoroughness|clarity|succinctness|structure|examples|other",
      "recommendation": "...",
      "section": "..."
    }
  ],
  "missing_sub_points": [...],
  "strengths": [...]
}
```

**Status Updates (AI-based):**
- `overall_score >= 80` → `status = "covered"`
- `overall_score 60-79` → `status = "partial"`
- `overall_score < 60` → `status = "needs_sources"`

**Output:** `courses/erci/tmp/primary_store/assessments/{element_id}_coverage_assessment.json`

**Database Updates:**
- Assessment results stored in `primary_store_notes.metadata.coverage_assessment`
- `syllabus_elements.status` and `coverage_score` updated based on overall_score

---

## Phase 3: Note Authoring

> **See:** `core/directives/notes/note_authoring.md` for detailed authoring process

### 3.1 Note Storage Architecture

Notes are stored using a **dual-storage approach**:

1. **Full Note Storage** (`primary_store_notes.content_md`)
   - Complete markdown note stored as single TEXT field
   - Enables full note retrieval, versioning, and backup
   - Used for final output and human review

2. **Section Storage** (`note_sections` table)
   - Individual sections parsed from markdown headers
   - Each section includes: header, content, index, level, path
   - Embeddings generated for semantic search
   - Enables efficient section-level operations:
     - Section-specific assessment
     - Semantic search for relevant sections
     - Targeted improvements
     - No need to pass full notes to AI (use sections)

**Benefits:**
- Full notes remain intact for human review
- Sections enable efficient AI processing (no truncation)
- Semantic search on sections for targeted retrieval
- Section-level assessment for large notes

**Automatic Section Storage:**
- `generate_note.py` automatically parses and stores sections when generating notes
- `parse_and_store_note_sections.py` can parse existing notes or all notes (`--all` flag)

**Reliability note:**
- If section parsing fails, fix import paths and rerun rather than manually editing notes
- If sections already exist, parsing is skipped automatically
 - Use `--force` to re-parse sections when needed

### 3.2 Note Production Workflow

**⚠️ IMPORTANT: Use the automated pipeline (`assess_and_improve_pipeline.py`) for Step 2. It handles assessment and improvement automatically.**

**Step 1: Generate Note**
```bash
python core/execution/notes/generate_note.py \
  --syllabus courses/erci/config/syllabus_elements.json \
  --sources courses/erci/tmp/primary_store/sources_validated.json \
  --output-dir courses/erci/output/notes \
  --element 1.1
```
- Retrieves chunks from `primary_store_chunks` (via `chunk_elements`) and `chunks` (CCVM/NEGP)
- Generates comprehensive note using `gpt-5-mini`
- Saves to file and stores in `primary_store_notes`
- **Automatically parses and stores sections in `note_sections` table**

**Step 2: Automated Assessment & Improvement Pipeline ⭐ RECOMMENDED**
```bash
python core/execution/primary_store/assess_and_improve_pipeline.py \
  --element 1.1 \
  --course erci \
  --output-dir courses/erci/tmp/primary_store/assessments \
  --max-iterations 3
```

**What This Does (Fully Automated):**
1. **Assesses** note quality using AI (`gpt-5-mini`)
   - Evaluates: Thoroughness, Clarity, Succinctness (0-100 each)
   - Generates improvement recommendations (high/medium/low priority)
   - Saves individual assessment to: `{element_id}_coverage_assessment.json`
   - **Does NOT save to consolidated file yet** (waits for post-improvement assessment)

2. **Applies High-Priority Improvements** (if any found and score < 90)
   - Automatically applies all high-priority recommendations
   - Updates note in database (increments version)
   - Replaces original file on disk
   - Creates backup in database metadata

3. **Re-parses Sections**
   - Automatically re-parses improved note into sections
   - Generates fresh embeddings for updated sections
   - Updates `note_sections` table (deletes old, inserts new)

4. **Re-assesses After Improvements**
   - Runs assessment again on improved note
   - Gets post-improvement score
   - **Saves only the post-improvement assessment** to consolidated file
   - Updates database with post-improvement metadata (includes `post_improvement: true` flag)

5. **Saves Assessment** (if no improvements applied)
   - If score ≥90 or no high-priority improvements: saves initial assessment
   - If improvements were applied: saves post-improvement assessment only

6. **Iterates** until:
   - Score ≥90/100 (excellent quality) **OR**
   - No high-priority improvements found **OR**
   - Maximum iterations reached (`--max-iterations`, default: 1)

**Output Files:**
- Individual assessment: `courses/erci/tmp/primary_store/assessments/1.1_coverage_assessment.json`
  - Contains the initial assessment (before improvements)
- **Consolidated assessments**: `courses/erci/tmp/primary_store/assessments/element_1_assessments.json`
  - Contains **post-improvement assessments** for elements 1.1, 1.2, 1.3, ..., 1.11
  - Each element includes the final assessment after improvements (or initial if no improvements applied)
  - Note version matches the final state of the note

**Cost Tracking:**
- All API calls automatically tracked in `courses/erci/output/notes/api_usage.json`
- Per-element breakdown and aggregate totals
- Updates on each run

**Alternative: Manual Assessment (if needed)**
```bash
# For small notes (≤20K chars)
python core/execution/primary_store/assess_coverage_ai.py \
  --element 1.1 \
  --course erci \
  --output-dir courses/erci/tmp/primary_store/assessments \
  --update-db

# For large notes (uses stored sections)
python core/execution/primary_store/assess_coverage_smart.py \
  --element 1.1 \
  --course erci \
  --output-dir courses/erci/tmp/primary_store/assessments \
  --update-db \
  --max-sections 10
```
- Evaluates note quality against element requirements
- Provides improvement recommendations
- Updates database with assessment results
- Also saves to consolidated file: `element_{section}_assessments.json`

**Step 3: Parse and Store Sections (if not done automatically)**
```bash
python core/execution/notes/parse_and_store_note_sections.py \
  --element 1.1 \
  --course erci
```
- Parses note into sections by markdown headers
- Generates embeddings for each section
- Stores sections in `note_sections` table for semantic search
- **Note:** This is automatically done by `generate_note.py` and `improve_note_from_feedback.py`, but can be run separately if needed
- **Cost Tracking:** Section embedding tokens tracked in `api_usage.json`

**Manual Improvement (if automated pipeline not used):**
```bash
python core/execution/notes/improve_note_from_feedback.py \
  --element 1.1 \
  --assessment-file courses/erci/tmp/primary_store/assessments/1.1_coverage_assessment.json \
  --priority high \
  --update-db \
  --backup
```
- Applies improvement recommendations from AI assessment
- Can filter by priority (high/medium/low) or apply all improvements
- Creates backup of original note before updating
- Updates note version and resets status to "draft" for review
- **Automatically** re-parses and stores sections after improvement
- **Cost Tracking:** Improvement tokens tracked in `api_usage.json`

**Note:** The automated pipeline (`assess_and_improve_pipeline.py`) handles all of this automatically. Manual improvement is only needed if you want to apply specific improvements selectively.

**Time-budget safeguard:**
- Use `--time-budget-minutes` (default 20) to stop cleanly before long timeouts
 - Coverage assessment auto-retries with shorter prompts if the API returns an empty response

```
┌─────────────────┐
│ For each        │
│ element_id      │
│ (sequential     │
│  1.1 → 9.12)    │
└────────┬────────┘
         │
         ▼
┌─────────────────┐     ┌─────────────────┐
│ Retrieve chunks │────▶│ Analyze sources │
│ from PrimaryStore│     │ - Identify gaps │
│ for element     │     │ - Flag conflicts│
└─────────────────┘     └────────┬────────┘
                                 │
         ┌───────────────────────┘
         ▼
┌─────────────────┐     ┌─────────────────┐
│ Generate note   │────▶│ Add examples    │
│ using template  │     │ & calculations  │
│ (comprehensive  │     │ (exam-style)    │
│  prose, French) │     │                 │
└─────────────────┘     └────────┬────────┘
                                 │
         ┌───────────────────────┘
         ▼
┌─────────────────┐     ┌─────────────────┐
│ Validate        │────▶│ Store in        │
│ quality criteria│     │ output/notes/   │
│ (completeness,  │     │                 │
│  accuracy, etc.)│     │                 │
└─────────────────┘     └─────────────────┘
```

### 3.2 Note Template Structure

Each element's notes follow this structure:

```markdown
# [Element ID]: [Title]

## Résumé de l'élément
[2-3 sentence overview of what this element covers and why it matters]

## Objectifs d'apprentissage
[Restate the syllabus requirements with cognitive level indicators]
- 🔵 Connaître: [items to memorize]
- 🟢 Comprendre: [concepts to explain]
- 🟡 Appliquer: [skills to demonstrate]
- 🔴 Analyser: [scenarios to evaluate]

## Contenu détaillé

### [Sub-topic 1]
[Comprehensive prose explanation...]

#### Points clés
- [Key point 1]
- [Key point 2]

#### Exemple pratique
[Real-world scenario or calculation matching exam style]

### [Sub-topic 2]
[Continue pattern...]

## Liens avec d'autres éléments
[Cross-references to related elements: "Voir aussi 3.5 pour..."]

## Points d'attention pour l'examen
[Exam tips: common traps, frequently tested concepts, calculation formulas]

## Résumé en points
[Bullet-point summary for quick review]

## Sources
[List of sources used with tier classification]
```

### 3.3 Content Requirements

**Language:** 
- **Notes**: French only (matches exam language)
- **Sources**: Can include English sources that are translated during note authoring
- **PrimaryStore**: Stores sources in original language, translation happens during note generation

**Cognitive Level Integration:**
- Notes cover ALL cognitive levels for each element
- Flag exam-critical depth with visual indicators
- "Mettre en application" elements include worked examples
- "Analyser" elements include scenario-based discussions

**Examples (Extensive):**
- Every calculation-based element: 2-3 worked examples
- Every rule-based element: scenario illustrating application
- Match exam question style from syllabus examples

**Quality Markers:**
- [ ] All sub-points from syllabus addressed
- [ ] At least one example per "Mettre en application" item
- [ ] Cross-references to related elements
- [ ] Sources cited (with tier)
- [ ] No volatile facts without flagging

### 3.4 Volatile Facts Handling

**Volatile facts** = numbers/thresholds/deadlines that change

**Detection:** Regex patterns during authoring
```
- Dollar amounts: \$[\d,]+
- Percentages: \d+(\.\d+)?%
- Dates/deadlines: specific dates, "within X days"
- Organization names that may change
```

**Handling:**
1. **Tag internally** in metadata (not visible in note content)
2. Store in `volatile_facts` table with source + retrieval date
3. Set `next_review_at` for periodic review (quarterly for Tier A, annually for Tier B)
4. **Note content**: Volatile facts appear normally without tags—readers see clean text
5. **Review process**: System can query all volatile facts by element, source, or review date

---

## Phase 4: Metadata Extraction (Batch Processing)

**Note:** Downstream content generation (MCQ, exams, flashcards) will be customized later. Current focus is on producing quality primary notes.

### 4.1 Downstream-Ready Metadata

After all notes are approved, batch extract metadata for future use:

```json
{
  "element_id": "3.5",
  "cognitive_levels": ["connaître", "comprendre"],
  "key_terms": ["compte sans conseils", "compte avec conseils", "compte géré"],
  "testable_facts": [
    {
      "fact": "Un compte sans conseils ne fournit pas de recommandations",
      "level": "connaître",
      "mcq_suitable": true
    }
  ],
  "calculations": [],
  "scenarios": [
    {
      "description": "Client choosing between account types",
      "level": "analyser",
      "case_study_suitable": true
    }
  ],
  "cross_references": ["3.4", "6.9"]
}
```

**Execution:** `core/execution/notes/extract_downstream_metadata.py --batch --course erci`

**Output:** `courses/erci/output/notes/metadata/*.json` (one file per element)

**Note:** Metadata format does not need to match existing MCQ pipeline exactly—will be customized when integrating later.

---

## Data Model

### Hybrid Storage Architecture

**JSON + Database Approach:**
- **JSON files** (`courses/erci/config/syllabus_elements.json`): Source of truth, human-readable, version-controlled
- **Database tables**: Operational store for queries, status tracking, relationships, concurrent access
- **Sync script**: `sync_to_database.py` keeps both in sync

**Benefits:**
- JSON: Easy parsing, human review, version control, backup
- Database: Foreign keys, status queries, concurrent updates, indexing, relationships
- Best of both worlds: JSON for initial load/review, database for operations

### Supabase Tables

```sql
-- Element tracking
CREATE TABLE syllabus_elements (
  element_id TEXT PRIMARY KEY,  -- "1.1", "2.3", etc.
  section_id TEXT NOT NULL,
  section_title TEXT,
  title TEXT NOT NULL,
  description TEXT,
  cognitive_level TEXT,  -- connaître, comprendre, appliquer, analyser
  sub_points JSONB,
  keywords_fr TEXT[],
  keywords_en TEXT[],
  exam_weight INTEGER,
  status TEXT DEFAULT 'todo',  -- todo, in_progress, covered, needs_review
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Source management
CREATE TABLE sources (
  source_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  canonical_url TEXT UNIQUE NOT NULL,
  domain TEXT,
  title TEXT,
  tier TEXT CHECK (tier IN ('A', 'B', 'C')),
  source_type TEXT,  -- pdf, html
  language TEXT DEFAULT 'fr',
  reliability_score INTEGER,
  status TEXT DEFAULT 'pending',  -- pending, approved, needs_review, rejected
  first_seen_at TIMESTAMPTZ DEFAULT NOW(),
  last_fetched_at TIMESTAMPTZ
);

-- Versioned documents
CREATE TABLE documents (
  document_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  source_id UUID REFERENCES sources(source_id),
  version INTEGER DEFAULT 1,
  content_hash TEXT NOT NULL,  -- SHA-256
  raw_path TEXT,
  extracted_text TEXT,
  http_status INTEGER,
  retrieved_at TIMESTAMPTZ DEFAULT NOW()
);

-- Embedded chunks (PrimaryStore - separate from CCVM/NEGP chunks table)
-- Chunks are element-agnostic; element linkage via chunk_elements junction table
-- Total: 24 columns
CREATE TABLE primary_store_chunks (
  -- Core chunk data (6 columns)
  chunk_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  chunk_text TEXT NOT NULL,
  chunk_index INTEGER NOT NULL,
  embedding vector(1536),  -- OpenAI text-embedding-3-small
  token_count INTEGER,
  section_path TEXT,
  
  -- Document linkage (6 columns)
  document_id TEXT,
  content_hash TEXT,
  source_type TEXT,  -- "pdf", "html", etc.
  http_status INTEGER,
  retrieved_at TIMESTAMPTZ,
  version INTEGER DEFAULT 1,
  
  -- Source metadata (8 columns)
  source_id TEXT NOT NULL,
  canonical_url TEXT NOT NULL,
  final_url TEXT,
  title TEXT,
  tier TEXT CHECK (tier IN ('A', 'B', 'C')),
  reliability_score NUMERIC(5,2),
  language TEXT DEFAULT 'fr',
  status TEXT,  -- "approved", "needs_review", etc.
  
  -- Course (1 column)
  course TEXT NOT NULL DEFAULT 'erci',
  
  -- Additional metadata (1 column - JSONB)
  metadata JSONB DEFAULT '{}',  -- Contains: query_id, provider, found_at, selected_at, rank, priority, element_ids, component_scores, relevance_validation
  
  -- Timestamps (2 columns)
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW(),
  
  UNIQUE(source_id, content_hash, chunk_index)
);

-- Indexes for primary_store_chunks
CREATE INDEX idx_primary_store_chunks_source_id ON primary_store_chunks(source_id);
CREATE INDEX idx_primary_store_chunks_course ON primary_store_chunks(course);
CREATE INDEX idx_primary_store_chunks_tier ON primary_store_chunks(tier);
CREATE INDEX idx_primary_store_chunks_canonical_url ON primary_store_chunks(canonical_url);
CREATE INDEX idx_primary_store_chunks_embedding ON primary_store_chunks USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- Junction table: Many-to-many relationship between chunks and elements
-- A single chunk can be relevant to multiple syllabus elements
-- Total: 7 columns
CREATE TABLE chunk_elements (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  chunk_id UUID NOT NULL REFERENCES primary_store_chunks(chunk_id) ON DELETE CASCADE,
  element_id TEXT NOT NULL REFERENCES syllabus_elements(element_id),
  relevance_score NUMERIC(5,2),  -- How relevant this chunk is to this element (0-100)
  discovered_via TEXT,  -- "semantic_search", "manual", "source_link", "initial_ingestion"
  discovered_at TIMESTAMPTZ DEFAULT NOW(),
  created_at TIMESTAMPTZ DEFAULT NOW(),
  UNIQUE(chunk_id, element_id)
);

-- Indexes for chunk_elements
CREATE INDEX idx_chunk_elements_chunk_id ON chunk_elements(chunk_id);
CREATE INDEX idx_chunk_elements_element_id ON chunk_elements(element_id);
CREATE INDEX idx_chunk_elements_relevance ON chunk_elements(element_id, relevance_score DESC);

-- Element-to-source mapping (evidence pack)
CREATE TABLE element_sources (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  element_id TEXT REFERENCES syllabus_elements(element_id),
  source_id UUID REFERENCES sources(source_id),
  coverage_score INTEGER,
  notes TEXT,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  UNIQUE(element_id, source_id)
);

-- PrimaryStore notes (authored content)
-- Note: Separate from existing 'notes' table (which is for user notes)
-- Full notes are stored here, with individual sections stored in note_sections table
CREATE TABLE primary_store_notes (
  note_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  element_id TEXT REFERENCES syllabus_elements(element_id) UNIQUE,
  content_md TEXT NOT NULL,  -- Full note content (markdown)
  metadata JSONB,  -- downstream-ready metadata, coverage_assessment, etc.
  version INTEGER DEFAULT 1,
  status TEXT DEFAULT 'draft',  -- draft, review, approved
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Note sections (parsed from markdown headers)
-- Enables semantic search, section-level assessment, and efficient retrieval
-- Full note still stored in primary_store_notes.content_md
CREATE TABLE note_sections (
  section_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  element_id TEXT NOT NULL REFERENCES syllabus_elements(element_id) ON DELETE CASCADE,
  note_id UUID REFERENCES primary_store_notes(note_id) ON DELETE CASCADE,
  
  -- Section content
  section_header TEXT NOT NULL,
  section_content TEXT NOT NULL,
  section_index INTEGER NOT NULL,  -- Order within note (0-based)
  section_level INTEGER NOT NULL,   -- Markdown header level (1-6)
  section_path TEXT,                 -- Full path: "1. Introduction > 1.1 Overview"
  
  -- Embedding for semantic search
  embedding vector(1536),            -- OpenAI text-embedding-3-small
  token_count INTEGER,
  
  -- Metadata
  metadata JSONB DEFAULT '{}',       -- Contains: word_count, char_count, sub_points_covered, etc.
  
  -- Timestamps
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW(),
  
  UNIQUE(element_id, section_index)
);

-- Indexes for note_sections
CREATE INDEX idx_note_sections_element_id ON note_sections(element_id);
CREATE INDEX idx_note_sections_note_id ON note_sections(note_id);
CREATE INDEX idx_note_sections_section_index ON note_sections(element_id, section_index);
CREATE INDEX idx_note_sections_embedding ON note_sections USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- Function to search note sections by semantic similarity
CREATE OR REPLACE FUNCTION match_note_sections(
  query_embedding vector(1536),
  match_element_id TEXT DEFAULT NULL,
  match_threshold FLOAT DEFAULT 0.7,
  match_count INT DEFAULT 10
)
RETURNS TABLE (
  section_id UUID,
  element_id TEXT,
  section_header TEXT,
  section_content TEXT,
  section_index INTEGER,
  section_level INTEGER,
  section_path TEXT,
  similarity_score FLOAT
)
LANGUAGE sql
AS $$
  SELECT 
    ns.section_id,
    ns.element_id,
    ns.section_header,
    ns.section_content,
    ns.section_index,
    ns.section_level,
    ns.section_path,
    1 - (ns.embedding <=> query_embedding) AS similarity_score
  FROM note_sections ns
  WHERE 
    (match_element_id IS NULL OR ns.element_id = match_element_id)
    AND ns.embedding IS NOT NULL
    AND 1 - (ns.embedding <=> query_embedding) > match_threshold
  ORDER BY ns.embedding <=> query_embedding
  LIMIT match_count;
$$;

-- Volatile facts registry (internal tagging only, not visible in notes)
CREATE TABLE volatile_facts (
  fact_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  element_id TEXT REFERENCES syllabus_elements(element_id),
  note_id UUID REFERENCES primary_store_notes(note_id),
  fact_text TEXT NOT NULL,
  fact_context TEXT,  -- Surrounding context from note
  source_url TEXT,
  source_tier TEXT,
  retrieved_at TIMESTAMPTZ,
  next_review_at TIMESTAMPTZ,
  review_frequency TEXT DEFAULT 'quarterly',  -- quarterly, annually
  status TEXT DEFAULT 'active',  -- active, reviewed, outdated
  reviewed_at TIMESTAMPTZ,
  review_notes TEXT
);

-- Index for querying volatile facts
CREATE INDEX idx_volatile_facts_review ON volatile_facts(next_review_at, status);
CREATE INDEX idx_volatile_facts_element ON volatile_facts(element_id);

-- RPC function for semantic search of primary_store_chunks
-- Filters by element via chunk_elements junction table
CREATE OR REPLACE FUNCTION match_primary_store_chunks(
    query_embedding vector(1536),
    match_course TEXT DEFAULT 'erci',
    match_element_id TEXT DEFAULT NULL,
    match_tier TEXT DEFAULT NULL,
    match_threshold FLOAT DEFAULT 0.7,
    match_count INTEGER DEFAULT 10
)
RETURNS TABLE (
    chunk_id UUID,
    chunk_text TEXT,
    chunk_index INTEGER,
    embedding vector(1536),
    token_count INTEGER,
    section_path TEXT,
    document_id TEXT,
    content_hash TEXT,
    source_type TEXT,
    http_status INTEGER,
    retrieved_at TIMESTAMPTZ,
    version INTEGER,
    source_id TEXT,
    canonical_url TEXT,
    final_url TEXT,
    title TEXT,
    tier TEXT,
    reliability_score NUMERIC,
    language TEXT,
    status TEXT,
    course TEXT,
    metadata JSONB,
    created_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ,
    similarity_score FLOAT
)
LANGUAGE sql
AS $$
    SELECT 
        c.*,
        1 - (c.embedding <=> query_embedding) AS similarity_score
    FROM primary_store_chunks c
    WHERE c.course = match_course
        AND (match_tier IS NULL OR c.tier = match_tier)
        AND (match_element_id IS NULL OR EXISTS (
            SELECT 1 FROM chunk_elements ce 
            WHERE ce.chunk_id = c.chunk_id 
            AND ce.element_id = match_element_id
        ))
        AND 1 - (c.embedding <=> query_embedding) > match_threshold
    ORDER BY c.embedding <=> query_embedding
    LIMIT match_count;
$$;
```

### Database Query Examples

**Find all chunks for element 1.1:**
```sql
SELECT c.* 
FROM primary_store_chunks c
JOIN chunk_elements ce ON c.chunk_id = ce.chunk_id
WHERE ce.element_id = '1.1';
```

**Find all elements for a chunk:**
```sql
SELECT e.*
FROM syllabus_elements e
JOIN chunk_elements ce ON e.element_id = ce.element_id
WHERE ce.chunk_id = '...';
```

**Semantic search for element 1.2 (using RPC function):**
```sql
SELECT * FROM match_primary_store_chunks(
    query_embedding := ...,
    match_course := 'erci',
    match_element_id := '1.2',  -- Filters via chunk_elements automatically
    match_threshold := 0.75,
    match_count := 20
);
```

**Find reusable sources for element 1.2 (sources already linked to other elements):**
```sql
SELECT DISTINCT s.*
FROM sources s
JOIN element_sources es ON s.source_id = es.source_id
WHERE es.element_id != '1.2'
  AND s.source_id NOT IN (
    SELECT source_id FROM element_sources WHERE element_id = '1.2'
  );
```

### Complete Column Reference

**`primary_store_chunks` Table (24 columns total):**

| Category | Column | Type | Description |
|----------|-------|------|-------------|
| Core | `chunk_id` | UUID (PK) | Unique identifier |
| Core | `chunk_text` | TEXT | The actual text content |
| Core | `chunk_index` | INTEGER | Position within document (0-based) |
| Core | `embedding` | VECTOR(1536) | OpenAI text-embedding-3-small embedding |
| Core | `token_count` | INTEGER | Estimated token count (chars / 4) |
| Core | `section_path` | TEXT | Section/heading path (e.g., "CHAPITRE 1") |
| Document | `document_id` | TEXT | Reference to document (content_hash prefix) |
| Document | `content_hash` | TEXT | Full SHA-256 hash of document content |
| Document | `source_type` | TEXT | Type: "pdf", "html", etc. |
| Document | `http_status` | INTEGER | HTTP status when fetched (200, 403, etc.) |
| Document | `retrieved_at` | TIMESTAMPTZ | When document was retrieved |
| Document | `version` | INTEGER | Document version number |
| Source | `source_id` | TEXT (NOT NULL) | Source identifier |
| Source | `canonical_url` | TEXT (NOT NULL) | Original source URL |
| Source | `final_url` | TEXT | Final URL after redirects |
| Source | `title` | TEXT | Source title |
| Source | `tier` | TEXT | Source tier: "A", "B", "C" |
| Source | `reliability_score` | NUMERIC(5,2) | Reliability score (0-100) |
| Source | `language` | TEXT | Language code: "fr", "en", etc. |
| Source | `status` | TEXT | Source status: "approved", "needs_review", etc. |
| Course | `course` | TEXT (NOT NULL) | Course identifier: "erci" |
| Metadata | `metadata` | JSONB | Flexible JSONB (see below) |
| Timestamp | `created_at` | TIMESTAMPTZ | When chunk was created (auto) |
| Timestamp | `updated_at` | TIMESTAMPTZ | When chunk was last updated (auto) |

**`metadata` JSONB contains:**
- `query_id` - Search query that found this source
- `provider` - Source provider: "perplexity", "existing_content", etc.
- `found_at` - When source was discovered
- `selected_at` - When source was selected for ingestion
- `rank` - Search result rank
- `priority` - Priority level: "high", "medium", "low"
- `element_ids` - Array of element IDs if source covers multiple elements
- `component_scores` - Breakdown: authority, traceability, recency, stability, consistency (1-5 each)
- `relevance_validation` - Relevance validation data:
  - `relevance_score` (0-100)
  - `is_relevant` (boolean)
  - `reasoning` (text)

**`note_sections.metadata` JSONB contains:**
- `word_count` - Number of words in section
- `char_count` - Number of characters in section
- `parsed_at` - When section was parsed from note
- `sub_points_covered` - Array of sub-points this section covers (optional, added during assessment)

**`primary_store_notes.metadata` JSONB contains:**
- `chunks_used` - Number of chunks used to generate note
- `sources_used` - Number of sources used
- `volatile_facts_count` - Number of volatile facts extracted
- `word_count` - Total word count of note
- `generated_at` - When note was generated
- `coverage_assessment` - AI-based coverage assessment results:
  - `assessed_at` - When assessment was performed
  - `overall_score` - Overall coverage score (0-100)
  - `thoroughness_score` - Thoroughness score (0-100)
  - `clarity_score` - Clarity score (0-100)
  - `succinctness_score` - Succinctness score (0-100)
  - `improvements_count` - Number of improvement recommendations
  - `strategy` - Assessment strategy used ("simple" or "chunked")
  - `covered_sub_points` (array)
  - `coverage_quality` ("high", "medium", "low")
  - `validated_at` (timestamp)

**`chunk_elements` Junction Table (7 columns):**

| Column | Type | Description |
|--------|------|-------------|
| `id` | UUID (PK) | Primary key |
| `chunk_id` | UUID (FK) | References `primary_store_chunks.chunk_id` |
| `element_id` | TEXT (FK) | References `syllabus_elements.element_id` |
| `relevance_score` | NUMERIC(5,2) | How relevant this chunk is to this element (0-100) |
| `discovered_via` | TEXT | How it was discovered: "semantic_search", "manual", "source_link", "initial_ingestion" |
| `discovered_at` | TIMESTAMPTZ | When the link was created |
| `created_at` | TIMESTAMPTZ | Creation timestamp |

**Unique constraint:** `(chunk_id, element_id)` - A chunk can be linked to an element only once

---

## Execution Scripts

### Directory Structure

```
core/execution/primary_store/
├── parse_syllabus.py                    # Phase 1.2: Parse PDF → syllabus_elements.json + database
├── sync_to_database.py                  # Sync between JSON and database
├── generate_queries.py                   # Phase 1.5: Generate search queries
├── query_existing_content.py            # Phase 1.6: Query CCVM/NEGP chunks (existing content)
├── query_existing_primary_store.py      # Phase 1.6b: Query existing PrimaryStore chunks (reuse across elements)
├── link_existing_chunks_to_element.py   # Phase 1.6b: Link existing chunks/sources to new element
├── discover_sources.py                  # Phase 1.7: Perplexity API → candidates (skip existing sources)
├── score_sources.py                     # Phase 2.1: Reliability scoring
├── validate_source_relevance.py        # Phase 2.1b: Pre-ingestion relevance validation
├── ingest_sources.py                    # Phase 2.2: Fetch, extract, version (only new sources)
├── embed_chunks.py                      # Phase 2.3-2.5: Chunk, embed, and link via junction table
├── compute_coverage.py                   # Phase 2.6.1: Keyword-based coverage scoring (legacy)
├── assess_coverage_ai.py                 # Phase 2.6.2: AI-based coverage assessment (simple, for small notes)
├── assess_coverage_smart.py              # Phase 2.6.2: AI-based coverage assessment (chunked, for large notes)
├── parse_and_store_note_sections.py      # Phase 3.1: Parse notes into sections and store in database
├── check_status.py                       # Status report for all elements
├── track_costs.py                       # Cost tracking and reporting
├── resume_pipeline.py                   # Resume from checkpoint
└── quality_gate_check.py                 # Validate quality gates before proceeding

core/execution/notes/
├── generate_note.py            # Phase 3: Generate note for element
├── parse_and_store_note_sections.py  # Parse note into sections and store in database
├── improve_note_from_feedback.py     # AI review & improvement based on assessment
├── validate_note.py            # Quality validation
├── extract_downstream_metadata.py  # Batch extract metadata (Phase 4)
└── flag_review_elements.py     # Identify elements needing human review
```

---

## Quality Acceptance Criteria

### For PrimaryStore (per element)

| Criterion | Requirement |
|-----------|-------------|
| Source count | ≥3 approved sources |
| Tier diversity | ≥1 Tier A for regulatory elements |
| Coverage score | ≥80 for "covered" status |
| Freshness | Tier A sources ≤6 months old |
| Conflicts | No unresolved contradictions |

### For Notes (per element)

| Criterion | Requirement |
|-----------|-------------|
| Completeness | All syllabus sub-points addressed (BLOCKING) |
| Examples | ≥1 example per "Mettre en application" item (BLOCKING) |
| Cross-references | Links to related elements included |
| Sources cited | All claims traceable to PrimaryStore |
| Volatile facts | All tagged internally (not visible in note) |
| Language | French only, professional tone |
| Length | 1500-4000 words (element-dependent) |
| Review flags | Elements with issues flagged for human review |

---

## Query Patterns

### Querying Note Sections

**Get all sections for an element:**
```sql
SELECT section_header, section_content, section_index, section_level
FROM note_sections
WHERE element_id = '1.1'
ORDER BY section_index;
```

**Semantic search for relevant sections:**
```sql
-- Using RPC function
SELECT * FROM match_note_sections(
  query_embedding := <embedding_vector>,
  match_element_id := '1.1',
  match_threshold := 0.7,
  match_count := 10
);
```

**Get full note with sections:**
```sql
SELECT 
  n.content_md AS full_note,
  json_agg(
    json_build_object(
      'header', ns.section_header,
      'content', ns.section_content,
      'index', ns.section_index
    ) ORDER BY ns.section_index
  ) AS sections
FROM primary_store_notes n
LEFT JOIN note_sections ns ON n.element_id = ns.element_id
WHERE n.element_id = '1.1'
GROUP BY n.note_id, n.content_md;
```

**Get coverage assessment results:**
```sql
SELECT 
  element_id,
  metadata->'coverage_assessment'->>'overall_score' AS overall_score,
  metadata->'coverage_assessment'->>'thoroughness_score' AS thoroughness_score,
  metadata->'coverage_assessment'->>'clarity_score' AS clarity_score,
  status
FROM primary_store_notes
WHERE metadata->'coverage_assessment' IS NOT NULL;
```

---

## Production Order

Elements are processed **sequentially** (1.1 → 9.12), **one element at a time** to production-ready quality:

```
Phase 1-2 (PrimaryStore): Build full pipeline, then process elements sequentially
Phase 3 (Notes): Sequential, one element at a time, production-ready before next

Order:
1.1 → (complete to production) → 1.2 → (complete to production) → ... → 1.11 →
2.1 → ... → 2.11 →
...
9.1 → ... → 9.12
```

**Rationale:** 
- Sequential order ensures foundational concepts (Element 1: regulatory framework) are established before building on them
- **One at a time** allows iterative process improvement—learnings from each element refine the next
- **Production-ready** means each element is complete, validated, and approved before moving to the next

---

## Definition of Done

### PrimaryStore Complete
- [ ] 100% of syllabus_elements have status `covered` or `needs_review`
- [ ] Every element has ≥3 sources in evidence pack
- [ ] All regulatory elements have ≥1 Tier A source
- [ ] All sources versioned with content hash
- [ ] Volatile facts registry populated

### Notes Complete
- [ ] All 99 sub-elements have approved notes
- [ ] All notes pass quality validation (AI-based coverage assessment)
- [ ] All notes have sections stored in `note_sections` table
- [ ] All notes have coverage assessment scores ≥80 (or flagged for review)
- [ ] All assessments saved to consolidated files (`element_{section}_assessments.json`)
- [ ] Cost tracking complete (`api_usage.json` updated for all elements)
- [ ] Downstream metadata extracted for all notes
- [ ] Cross-references validated (no broken links)

### Ready for Metadata Extraction
- [ ] All notes approved and validated
- [ ] Batch metadata extraction script ready
- [ ] Metadata format documented for future customization

---

## Appendix: API & Cost Estimates

### Perplexity Search API
- Cost: ~$5 / 1000 requests
- Queries needed: ~99 elements × 12 queries = ~1,200 queries
- Estimated cost: **~$6**

### OpenAI Embeddings (text-embedding-3-small)
- Cost: $0.02 / 1M tokens
- Estimated chunks: ~5,000-10,000
- Estimated cost: **~$1-2**

### Claude/GPT for Note Authoring
- Cost varies by model
- Estimated: ~99 elements × 4K tokens output = ~400K tokens
- Estimated cost: **~$10-20** (depends on model)

**Total estimated cost: ~$20-30** for full PrimaryStore + Notes production.

---

## Phased Implementation Approach

### Phase 0: Pipeline Development & Testing

**Goal:** Build complete PrimaryStore pipeline, test on sample elements, refine before full production.

**Steps:**
1. **Build all execution scripts** (parse_syllabus, generate_queries, discover_sources, etc.)
2. **Test on 3-5 sample elements** (e.g., 1.1, 1.2, 2.1) covering different complexity levels
3. **Validate pipeline outputs**:
   - Syllabus parsing accuracy
   - Query generation quality
   - Source discovery effectiveness
   - Scoring and selection logic
   - Ingestion reliability
   - Coverage computation correctness
4. **Refine based on test results**:
   - Adjust query patterns
   - Tune scoring weights
   - Fix edge cases
   - Optimize cost/performance
5. **Document learnings** in directive

**Deliverable:** Production-ready pipeline validated on sample elements

### Phase 1: PrimaryStore Population (Sequential)

**Goal:** Populate PrimaryStore for all 99 elements, one at a time.

**Process per element:**
1. Parse element from syllabus
2. Generate queries
3. Discover sources (Perplexity)
4. Score and select sources
5. Ingest approved sources
6. Chunk and embed
7. Compute coverage (keyword-based) OR Assess coverage with AI (recommended)
   - Option A: `compute_coverage.py` - Keyword-based scoring
   - Option B: `assess_coverage_ai.py` - AI assessment (notes ≤20K chars)
   - Option C: `assess_coverage_smart.py` - AI assessment (any size, uses stored sections)
8. **Quality gate check**:
   - Regulatory elements: Must have ≥1 Tier A source
   - All elements: Must have ≥3 sources total
   - Coverage score ≥80 (or flag for review)
9. If quality gate fails → flag for review, document gaps
10. If quality gate passes → mark `status = "covered"`, proceed to next element

**Output:** Complete PrimaryStore with all elements either `covered` or `needs_review`

### Phase 2: Note Authoring (Sequential)

**Goal:** Generate production-ready notes for each element, one at a time.

**Complete Process per Element (Run These Commands in Order):**

**Phase 1: PrimaryStore Setup (if not already done)**
1. Generate queries: `generate_queries.py --input ... --element X.X --output ...`
2. Discover sources: `discover_sources.py --queries ... --output ...`
3. Score sources: `score_sources.py --candidates ... --output ...`
4. Ingest sources: `ingest_sources.py --sources ... --output ...`
5. Embed chunks: `embed_chunks.py --ingestion-summary ... --sources ...`

**Phase 2: Note Generation & Improvement**
6. **Generate note**: `generate_note.py --syllabus ... --sources ... --element X.X`
   - Output: Note file + stored in `primary_store_notes` table
   - **Automatically** parses and stores sections in `note_sections` table
   - **Automatically** tracks costs in `api_usage.json`

7. **Run automated assessment & improvement pipeline**: `assess_and_improve_pipeline.py --element X.X --course erci --max-iterations 3`
   - **Automatically** assesses note quality
   - **Automatically** applies high-priority improvements
   - **Automatically** re-assesses after improvements
   - **Automatically** saves all assessments to `element_{section}_assessments.json`
   - Stops when score ≥90 or no high-priority improvements

8. **Review results**:
   - Check note file: `courses/erci/output/notes/element_{section}/{element_id}_*.md`
   - Check consolidated assessments: `courses/erci/tmp/primary_store/assessments/element_{section}_assessments.json`
   - Check costs: `courses/erci/output/notes/api_usage.json`

**Phase 3: Final Validation (Manual)**
9. Review note quality (read the generated note)
10. Verify all sub-points are addressed
11. Check examples and calculations are present
12. Validate cross-references
13. Mark `status = "approved"` in database if satisfied
14. Proceed to next element

**Consolidated Assessment Files:**

**Location:** `courses/erci/tmp/primary_store/assessments/element_{section}_assessments.json`

**Purpose:** Single file per section containing **final assessments** (post-improvement) for all elements in that section.

**Example:** `element_1_assessments.json` contains final assessments for elements 1.1, 1.2, 1.3, ..., 1.11

**Important:** Only the post-improvement assessment is saved when improvements are applied. If no improvements were applied (score ≥90 or no high-priority improvements), the initial assessment is saved.

**Structure:**
```json
{
  "section": "1",
  "last_updated": "2026-01-20T14:48:51.706591",
  "assessments": {
    "1.1": {
      "iteration": 1,
      "assessed_at": "2026-01-20T13:36:41.557913",
      "assessment": {
        "overall_score": 88,
        "thoroughness_score": 90,
        "clarity_score": 92,
        "succinctness_score": 80,
        "improvements": [...],
        "missing_sub_points": [...],
        "strengths": [...]
      },
      "note_version": 3
    },
    "1.2": {
      "iteration": 1,
      "assessed_at": "...",
      "assessment": { ... },
      "note_version": 2
    },
    "1.3": {
      "iteration": 1,
      "assessed_at": "2026-01-20T14:48:51.240646",
      "assessment": {
        "overall_score": 88,
        "thoroughness_score": 92,
        "clarity_score": 88,
        "succinctness_score": 80,
        "improvements": [...],
        "missing_sub_points": [],
        "strengths": [...]
      },
      "note_version": 4
    }
  }
}
```

**Key Fields:**
- `iteration`: Which improvement iteration this assessment represents (1, 2, 3, etc.)
- `assessed_at`: Timestamp of assessment (post-improvement if improvements were applied)
- `assessment`: Full assessment object with scores, feedback, recommendations
- `note_version`: Note version at time of assessment (matches final state after improvements)

**Important Notes:**
- **Only post-improvement assessments are saved** when improvements are applied
- If no improvements were applied (score ≥90 or no high-priority improvements), the initial assessment is saved
- The saved assessment always reflects the **final state** of the note
- Database metadata includes `post_improvement: true` flag when applicable

**Usage:**
- View final assessments for all elements in a section in one file
- Track final note quality after improvements
- Compare final assessments between elements
- Reference for quality assurance and review

**Output:** Production-ready notes for all elements

### Phase 3: Batch Metadata Extraction

**Goal:** Extract downstream metadata for all approved notes.

**Process:**
1. Batch process all approved notes
2. Extract key terms, testable facts, calculations, scenarios
3. Generate metadata JSON files
4. Store in `courses/erci/output/notes/metadata/`

**Output:** Complete metadata set for downstream content generation (future use)

---

## Automated Assessment & Improvement Pipeline

### Overview

**The recommended workflow uses `assess_and_improve_pipeline.py` which automates the entire assessment and improvement cycle.**

This pipeline:
1. **Assesses** note quality using AI (`gpt-5-mini`)
2. **Automatically applies** high-priority improvements
3. **Re-assesses** after improvements
4. **Iterates** until quality is satisfactory (score ≥90) or max iterations reached
5. **Saves** all assessments to consolidated file per section

### How It Works

**Single Command:**
```bash
python core/execution/primary_store/assess_and_improve_pipeline.py \
  --element 1.3 \
  --course erci \
  --output-dir courses/erci/tmp/primary_store/assessments \
  --max-iterations 3
```

**What Happens:**
1. **Iteration 1:**
   - Assesses note → Gets score (e.g., 83/100)
   - Identifies high-priority improvements (e.g., 2 items)
   - Applies improvements automatically
   - Re-parses sections
   - **Re-assesses after improvements** → Gets post-improvement score (e.g., 87/100)
   - **Saves only the post-improvement assessment** to `element_1_assessments.json`

2. **Iteration 2 (if max_iterations > 1):**
   - Re-assesses improved note → Gets new score (e.g., 87/100)
   - Identifies new high-priority improvements (if any)
   - Applies improvements (if score < 90)
   - Re-parses sections
   - **Re-assesses after improvements** → Gets new post-improvement score
   - **Updates `element_1_assessments.json` with final post-improvement assessment**

3. **Iteration 3 (if max_iterations > 2):**
   - Re-assesses → Gets final score (e.g., 89/100)
   - Stops if score ≥90 or no high-priority improvements
   - **Final post-improvement assessment saved**

**Consolidated Assessment File:**
- Location: `courses/erci/tmp/primary_store/assessments/element_{section}_assessments.json`
- **Contains only post-improvement assessments** (or initial assessment if no improvements applied)
- Each element's entry reflects the final state after all improvements
- Example: `element_1_assessments.json` contains final assessments for 1.1, 1.2, 1.3, ..., 1.11

**Stopping Conditions:**
- No high-priority improvements found
- Score ≥90/100 (excellent quality)
- Maximum iterations reached (`--max-iterations`)

### Manual Workflow (Alternative - Not Recommended)

**⚠️ Use `assess_and_improve_pipeline.py` instead. Manual workflow is only for special cases.**

**Use this only if you need manual control over which improvements to apply:**

### Workflow Steps

**1. Initial Assessment**
```bash
python core/execution/primary_store/assess_coverage_ai.py \
  --element 1.2 \
  --course erci \
  --output-dir courses/erci/tmp/primary_store/assessments \
  --update-db
```
- Generates comprehensive assessment with scores and recommendations
- Saves assessment JSON file
- Updates database with assessment metadata

**2. Review Assessment Results**
- Check `{element_id}_coverage_assessment.json` for:
  - Overall score and component scores (Thoroughness, Clarity, Succinctness)
  - Improvement recommendations (prioritized: high/medium/low)
  - Missing sub-points
  - Strengths to preserve

**3. Apply Improvements (Iterative)**
```bash
# Apply high-priority improvements first
python core/execution/notes/improve_note_from_feedback.py \
  --element 1.2 \
  --assessment-file courses/erci/tmp/primary_store/assessments/1.2_coverage_assessment.json \
  --priority high \
  --update-db \
  --backup
```
- **Replaces** old note in database and file system
- **Automatically** re-parses and updates sections in `note_sections` table
- Creates backup in metadata (if `--backup` used)
- Increments version number

```bash
# Then medium-priority (if needed)
python core/execution/notes/improve_note_from_feedback.py \
  --element 1.2 \
  --assessment-file courses/erci/tmp/primary_store/assessments/1.2_coverage_assessment.json \
  --priority medium \
  --update-db \
  --backup
```

```bash
# Finally, all improvements if needed
python core/execution/notes/improve_note_from_feedback.py \
  --element 1.2 \
  --assessment-file courses/erci/tmp/primary_store/assessments/1.2_coverage_assessment.json \
  --update-db \
  --backup
```

**4. Sections Automatically Updated**
- When `--update-db` is used, sections are **automatically re-parsed and updated**
- Old sections deleted, new sections inserted with fresh embeddings
- **No manual step needed** - happens automatically during improvement

**5. Re-assess After Improvements**
```bash
python core/execution/primary_store/assess_coverage_ai.py \
  --element 1.2 \
  --course erci \
  --output-dir courses/erci/tmp/primary_store/assessments \
  --update-db
```
- Verify improvements increased scores
- Check if new recommendations emerged
- Continue iterating if needed
- **Note:** Score may remain the same if improvements addressed different aspects

**6. Final Approval**
- Review improved note manually
- Verify all sub-points covered
- Check examples and cross-references
- Verify coverage score ≥85 (or ≥80 with review)
- Mark as `approved` in database when satisfied

### Improvement Strategy

**Priority-Based Approach:**
- **High Priority**: Critical issues (missing sub-points, structural problems, major clarity issues, missing legal references)
- **Medium Priority**: Important improvements (redundancies, clarity enhancements, structure refinements, glossaries)
- **Low Priority**: Nice-to-have improvements (additional examples, minor formatting, case studies)

**Iterative Refinement:**
- Apply improvements in priority order (high → medium → low)
- Sections automatically re-parsed and updated after each improvement (when `--update-db` used)
- Re-assess after each round to verify progress
- Stop when scores are satisfactory (≥85 overall recommended) or diminishing returns observed
- **Note:** Score may remain stable if improvements address different aspects (e.g., thoroughness vs succinctness)

**Best Practices:**
- Start with high-priority improvements (most impactful)
- Review improved note before applying next priority level
- Don't over-optimize: scores of 85-90 are excellent
- Preserve strengths identified in assessment

### Backup and Versioning

**Note Replacement Behavior:**

1. **Database (`primary_store_notes` table):**
   - Improved note **completely replaces** the old note in `content_md` column
   - Old note content is **not** kept in the database (only in backup metadata if `--backup` used)
   - Version number increments (1 → 2 → 3, etc.)
   - Status reset to `draft` for review

2. **File System:**
   - Improved note **replaces** the original file (same filename, same location)
   - Original file is **overwritten** (not saved as separate file)
   - Location: `courses/{course}/output/notes/element_{section_id}/{element_id}_{title_slug}.md`

3. **Sections (`note_sections` table):**
   - Old sections are **deleted** (via `DELETE WHERE element_id = ...`)
   - New sections are **parsed from improved note** and inserted
   - Fresh embeddings generated for all new sections
   - Section count may change if note structure changed
   - **Automatic**: Happens automatically in `assess_and_improve_pipeline.py` and `improve_note_from_feedback.py`

**Backup:**
- `--backup` flag creates backup in `primary_store_notes.metadata.backups`
- Backup includes: version number, full content, timestamp, reason
- Old note content preserved in metadata (for recovery if needed)

**Automatic Section Update:**
- When improvements are applied, sections are **automatically re-parsed and updated**
- Old sections deleted, new sections inserted with fresh embeddings
- No manual section parsing needed after improvements

**Status Management:**
- Status reset to `draft` after each improvement for review
- Full note history maintained in database via version numbers

**Consolidated Assessment Storage:**
- All assessments saved to: `courses/erci/tmp/primary_store/assessments/element_{section}_assessments.json`
- **Only post-improvement assessments are saved** (or initial assessment if no improvements applied)
- Each element's entry reflects the final state of the note after improvements
- Note version matches the final version after all improvements
- Easy to track final note quality and compare elements

### Troubleshooting

**Common Issues:**

1. **Section parsing import error in `generate_note.py`**
   - **Solution:** Run `parse_and_store_note_sections.py` separately after note generation
   - This is a known issue and doesn't affect note quality
   - **Note:** Sections are automatically updated when using `improve_note_from_feedback.py --update-db`

2. **Database schema warnings (source_candidates table)**
   - **Impact:** Warnings only, doesn't block pipeline
   - **Solution:** These are non-critical schema mismatches, can be ignored

3. **Score doesn't improve after applying improvements**
   - **Reason:** Improvements may address different aspects (e.g., thoroughness vs succinctness)
   - **Action:** Review note quality manually, scores of 85+ are excellent
   - Consider that some trade-offs are inherent (more thorough = less succinct)

4. **Note truncated in assessment**
   - **Solution:** Use `assess_coverage_smart.py` for large notes (uses stored sections)
   - Or ensure sections are stored before assessment

5. **Improved note doesn't replace original file**
   - **Current behavior:** Improved note replaces original file (same filename)
   - If you want to keep both versions, copy the original file before running improvement
   - Backup is stored in database metadata if `--backup` flag used

---

## Volatile Facts Review Process

### Detection During Note Authoring

Volatile facts are automatically detected using regex patterns:
- Dollar amounts: `\$[\d,]+`
- Percentages: `\d+(\.\d+)?%`
- Dates/deadlines: specific dates, "within X days"
- Thresholds: "minimum X", "maximum Y"
- Organization names that may change

### Internal Tagging

**In Note Content:**
- Volatile facts appear **normally** without any tags
- Readers see clean, professional text
- Example: "Le seuil pour être considéré comme client institutionnel est de **10 millions de dollars** en titres et lingots de métaux précieux."

**In Database:**
- Fact stored in `volatile_facts` table with:
  - `element_id`: Which element contains this fact
  - `note_id`: Which note contains this fact
  - `fact_text`: The actual fact text
  - `fact_context`: Surrounding context from note
  - `source_url`: Where this fact came from
  - `source_tier`: Tier of the source (A/B/C)
  - `retrieved_at`: When source was retrieved
  - `next_review_at`: When to review next (quarterly for Tier A, annually for Tier B)
  - `status`: active, reviewed, outdated

### Review Workflow

**Query Volatile Facts:**
```bash
# Get all volatile facts needing review
python core/execution/primary_store/query_volatile_facts.py \
  --review-due \
  --course erci

# Get volatile facts for specific element
python core/execution/primary_store/query_volatile_facts.py \
  --element 2.2 \
  --course erci

# Get volatile facts by source tier
python core/execution/primary_store/query_volatile_facts.py \
  --tier A \
  --course erci
```

**Review Process:**
1. Query facts due for review
2. Verify current values from Tier A sources
3. Update fact if changed
4. Update note if fact changed
5. Mark fact as `reviewed` with timestamp
6. Set new `next_review_at` date

**Output Format:**
```json
{
  "facts": [
    {
      "fact_id": "uuid",
      "element_id": "2.2",
      "note_id": "uuid",
      "fact_text": "Seuil client institutionnel: 10 millions $",
      "fact_context": "Le seuil pour être considéré comme client institutionnel est de 10 millions de dollars...",
      "source_url": "https://ciro.ca/...",
      "source_tier": "A",
      "retrieved_at": "2025-01-15T10:00:00Z",
      "next_review_at": "2025-04-15T10:00:00Z",
      "status": "active"
    }
  ]
}
```

---

## Quality Gates

### PrimaryStore Quality Gates

**Gate 1: Source Requirements**
- [ ] Regulatory elements: ≥1 Tier A source (BLOCKING)
- [ ] All elements: ≥3 total sources (BLOCKING)
- [ ] Coverage score ≥80 (or flag for review)

**Gate 2: Source Quality**
- [ ] No unresolved contradictions (flag if found)
- [ ] Tier A sources ≤6 months old (flag if stale)
- [ ] All sources have valid content hash

**Gate 3: Coverage Completeness**
- [ ] All sub-points have source coverage
- [ ] Semantic similarity scores acceptable
- [ ] Sufficient text volume per element

**Action on Gate Failure:**
- Set `status = "needs_review"`
- Document specific gaps in `coverage_report.json`
- Add to review queue: `courses/erci/config/review_queue.json`
- Block note authoring until resolved
- Flag for human intervention

**Review Queue Format:**
```json
{
  "elements_needing_review": [
    {
      "element_id": "2.3",
      "reason": "Missing Tier A source for regulatory element",
      "gaps": ["No OCRI/CIRO source found"],
      "suggested_actions": ["Manual search for OCRI guidance", "Check alternative regulatory sources"],
      "flagged_at": "2025-01-19T14:30:00Z"
    }
  ]
}
```

**Query Review Queue:**
```bash
python core/execution/primary_store/flag_review_elements.py --course erci --list
```

### Note Quality Gates

**Gate 1: Completeness**
- [ ] All syllabus sub-points addressed (BLOCKING)
- [ ] All cognitive levels covered (BLOCKING)
- [ ] Word count 1,500-4,000 (flag if outside range)

**Gate 2: Content Quality**
- [ ] ≥1 example per "Mettre en application" item (BLOCKING)
- [ ] ≥1 scenario per "Analyser" item (if applicable)
- [ ] Cross-references to related elements
- [ ] Sources cited with tier classification

**Gate 3: Technical Quality**
- [ ] No validation errors
- [ ] Volatile facts tagged internally
- [ ] French language, professional tone
- [ ] Proper formatting and structure

**Action on Gate Failure:**
- Keep `status = "draft"`
- Return to authoring with specific feedback
- Fix issues and re-validate
- Do not proceed to next element until approved
- If issues cannot be auto-resolved → flag for human review

**Note Review Flags:**
- Contradictions between sources that cannot be resolved
- Insufficient source coverage that cannot be improved automatically
- Quality issues requiring human judgment
- Elements flagged are added to review queue with specific issues documented

---

## Cost Tracking & Optimization

### Cost Tracking System

**Automatic Cost Tracking:**
- All scripts automatically track API usage (Perplexity queries, OpenAI tokens)
- Usage saved to: `courses/{course}/output/notes/api_usage.json`
- Tracks per-element and aggregate totals
- Updates on each run (additive)

**File Structure:**
```json
{
  "last_updated": "2026-01-20T14:37:51.150943",
  "totals": {
    "perplexity_queries": 15,
    "perplexity_cost": 0.075,
    "embedding_tokens": 1763,
    "embedding_cost": 0.000035,
    "chat_input_tokens": 5729,
    "chat_output_tokens": 5307,
    "chat_cost": 0.012046,
    "total_cost": 0.012081,
    "element_count": 1
  },
  "elements": [
    {
      "element_id": "1.3",
      "perplexity_queries": 15,
      "embedding_tokens": 1763,
      "chat_input_tokens": 5729,
      "chat_output_tokens": 5307,
      "total_cost": 0.012081,
      "operations": {
        "note_improvement": { "input_tokens": 5729, "output_tokens": 5307, "cost": 0.012046 },
        "section_embeddings": { "tokens": 1763, "cost": 0.000035 }
      }
    }
  ]
}
```

**Track costs at each stage:**

```json
// courses/erci/tmp/primary_store/cost_log.json
{
  "perplexity_search": {
    "queries_executed": 1200,
    "cost_per_query": 0.005,
    "total_cost": 6.00,
    "by_element": {
      "1.1": {"queries": 12, "cost": 0.06},
      "1.2": {"queries": 12, "cost": 0.06}
    }
  },
  "openai_embeddings": {
    "chunks_embedded": 8500,
    "tokens_used": 4250000,
    "cost_per_1M_tokens": 0.02,
    "total_cost": 0.085
  },
  "claude_note_generation": {
    "elements_processed": 5,
    "tokens_input": 250000,
    "tokens_output": 20000,
    "model": "claude-opus-4-5",
    "cost_per_1M_input": 15.00,
    "cost_per_1M_output": 75.00,
    "total_cost": 4.50
  }
}
```

**Execution:** `core/execution/primary_store/track_costs.py`

### Cost Optimization Strategies

1. **Batch API calls** where possible (e.g., multiple queries in single Perplexity request)
2. **Cache results** (don't re-query same URLs, don't re-embed unchanged content)
3. **Model selection** (use cheaper models for validation, expensive models for generation)
4. **Token optimization** (chunk efficiently, avoid redundant context)
5. **Rate limiting** (respect API limits, avoid unnecessary retries)

---

## Error Handling & Recovery

### Error Categories

**1. Transient Errors (Retry)**
- API rate limits
- Network timeouts
- Temporary service unavailability

**Handling:**
- Exponential backoff retry (3 attempts)
- Log error, continue with next item
- Resume from last successful point

**2. Data Quality Errors (Flag)**
- Source content unparseable
- Contradictions between sources
- Insufficient coverage

**Handling:**
- Flag element as `needs_review`
- Document specific issue
- Continue with next element
- Human review required

**3. Pipeline Errors (Stop & Fix)**
- Script failures
- Database connection issues
- Configuration errors

**Handling:**
- Stop pipeline immediately
- Log full error context
- Fix root cause
- Resume from checkpoint

### Recovery Mechanisms

**Checkpoint System:**
- Save progress after each successful element
- Store in `courses/erci/tmp/primary_store/checkpoints/`
- Resume from last checkpoint on restart

**Lock Files:**
- Prevent concurrent execution (see `AGENTS.md`)
- Use `core/execution/common/lock_file.py`
- Check for running processes before starting

**Status Tracking:**
```json
// courses/erci/config/pipeline_status.json
{
  "last_completed_element": "1.5",
  "current_element": "1.6",
  "status": "in_progress",
  "errors": [],
  "checkpoint": "2025-01-19T14:30:00Z"
}
```

**Resume Command:**
```bash
python core/execution/primary_store/resume_pipeline.py --course erci
```

### Error Logging

**Structured logging:**
- Log level: ERROR, WARNING, INFO
- Include: timestamp, element_id, stage, error message, stack trace
- Store in: `courses/erci/tmp/primary_store/logs/`

**Error Reporting:**
- Summary report after each batch
- Flag elements needing attention
- Cost tracking for failed operations

---

## Change Log

| Date | Version | Changes |
|------|---------|---------|
| 2025-01-19 | 3.1 | Added database storage: Hybrid JSON + database approach. Created Supabase tables, updated parse_syllabus.py to sync to database, added sync_to_database.py script |
| 2025-01-19 | 3.0 | Major update: Added phased implementation, quality gates, cost tracking, error handling. Updated per user requirements: quality over speed, sequential processing, CCVM/NEGP already in Supabase, volatile facts internal tagging, French notes with English source translation support |
| 2025-01-19 | 2.0 | Complete rewrite: added Note Authoring framework, quality criteria, downstream integration, note template |
| 2025-01-XX | 1.0 | Initial PrimaryStore ingestion pipeline |
