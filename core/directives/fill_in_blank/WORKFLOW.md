# Fill-in-the-Blank Question Generation Workflow

A comprehensive guide to the Fill-in-the-Blank Question generation system. This document describes the complete, up-to-date workflow so that any agent or person can quickly understand how it works.

## Overview

The Fill-in-the-Blank generation system uses Supabase for semantic search and GPT-5-mini for generation. The system includes integrated quality control, duplicate prevention, feedback-based regeneration, and cost tracking. **This workflow leverages the same Supabase chunks table as short answer questions** - no local chunking required.

## Architecture

This system follows a 3-layer architecture:

- **Layer 1: Directives** (`core/directives/fill_in_blank/`) - SOPs that define processes
- **Layer 2: Orchestration** (`core/execution/fill_in_blank/generate_module_questions.py`) - Main orchestrator with retry logic
- **Layer 3: Execution** (`core/execution/fill_in_blank/`) - Deterministic Python scripts

## Quick Start

### Prerequisites: Supabase Index Setup

**Note:** Fill-in-blank questions use the **same Supabase chunks table** as short answer questions. If you've already set up Supabase for short answer questions, you can skip this step.

If not, run the one-time setup:

```bash
python core/execution/short_answer/setup_supabase_index.py --course {course_name}
```

This script:
- Extracts PDFs from `courses/{course}/source/chapters/`
- Chunks text using `core/execution/common/chunk_text.py`
- Generates embeddings using OpenAI `text-embedding-3-small` (1536 dimensions)
- Stores in Supabase `chunks` table with pgvector extension
- Creates IVFFlat vector index for fast semantic search
- Caches embeddings locally to avoid re-generation

**Note:** This is a one-time setup per course. Once indexed, you can generate questions for any module.

### Generate Fill-in-the-Blank Questions

```bash
python core/execution/fill_in_blank/generate_module_questions.py --module {N} --required {count} --course {course_name}
```

Example:
```bash
python core/execution/fill_in_blank/generate_module_questions.py --module 1 --required 10 --course ccvm_2
```

This will:
1. Generate questions using Supabase semantic search + GPT-5-mini
2. Validate questions (rule-based + AI-based)
3. Regenerate rejected questions with feedback
4. Export final approved questions to CSV
5. Display cost summary

## Complete Workflow

### Step 1: Generate Questions

**Script**: `core/execution/fill_in_blank/generate_fill_in_blank_batch.py`

**Purpose**: Generate fill-in-the-blank questions using semantic search

**Process**:
1. **Query Supabase**: 
   - Generates embedding for module query
   - Searches for top-k relevant chunks (default: 5)
   - Uses cosine similarity for ranking
   - Retrieves chunks matching module number and course
2. **Single-Stage Generation**:
   - Uses GPT-5-mini (Chat Completions API)
   - Generates question text with blank (___) + correct answer in one API call
   - Batch processing: 5-10 questions per API call (configurable)
   - Includes previous questions in prompt to avoid duplicates
3. **Duplicate Prevention**:
   - **Prompt-level**: Explicit diversity instructions in prompt template
   - **Post-generation filtering**: Multi-pronged similarity detection:
     - Word overlap similarity (>50% threshold)
     - Content word overlap (words >4 chars, >=3 overlap)
     - Key phrase overlap (bigrams, >=2 overlap)
     - Topic-specific keyword checks
   - Filters duplicates before adding to collection
   - Continues generating until target count is met
4. **Cost Tracking**: Tracks token usage for GPT-5-mini and embeddings

**Inputs**:
- Course name
- Module number
- Count of questions to generate
- Supabase URL and key (from environment)
- Prompt template: `core/prompts/fill_in_blank/generate_fill_in_blank.txt`
- Previous questions feedback (optional, for retry attempts)

**Output**: `generated_questions.json` with:
- Questions array
- Cost breakdown
- Usage statistics

**Key Features**:
- **Duplicate Prevention**: Both prompt-level instructions and post-generation filtering
- **Cost Tracking**: Real-time token usage tracking
- **Feedback Integration**: Uses rejected questions feedback in subsequent batches

### Step 2: Rule-Based Validation

**Script**: `core/execution/fill_in_blank/validate_fill_in_blank_rules.py`

**Purpose**: Fast, deterministic format and structure validation

**Checks**:
1. **Format Validation**:
   - ActivityType = "FILL_IN_BLANK"
   - Module format: "Module X" (where X is a number)
   - Text field is present and non-empty
   - CorrectAnswer is provided
2. **Structure Validation**:
   - Text length: 20-500 characters
   - Text contains exactly one blank (___)
   - Answer length: 1-200 characters
   - Module number matches expected module
3. **Basic Sanity Checks**:
   - No placeholder text (e.g., "[INSERT TEXT HERE]")
   - No obvious errors
   - Proper formatting (no extra whitespace)
   - Blank is properly formatted (___)
4. **Content Checks**:
   - No text source references (e.g., "selon le texte")
   - Instructions field is not a placeholder (if present)
   - Module reference is correct format

**Output**:
- `rule_validated_questions.json`: Questions that passed
- `rule_rejected_questions.json`: Questions that failed (with reason codes)

**Rejection Reason Codes**:
- `format_error`: Missing required fields or incorrect format
- `structure_error`: Length or structure violations
- `sanity_error`: Placeholders, duplicates, or obvious errors
- `content_error`: Text references or invalid content

### Step 3: AI-Based Validation

**Script**: `core/execution/fill_in_blank/validate_fill_in_blank_ai.py`

**Purpose**: Thorough content quality validation using GPT-5-mini

**Only processes questions that passed Step 2** (cost optimization)

**Checks**:
1. **Content & Module Alignment**:
   - Question is explicitly mapped to module content
   - Uses terminology from the source text
   - No content outside the scope of the module
   - Content is in French
   - Module reference is accurate
2. **Content Quality**:
   - Question text is clear and precise
   - Tests real understanding (not just memorization)
   - Appropriate for regulatory finance exam
   - Question is self-contained (no references to text source)
3. **Answer Accuracy**:
   - CorrectAnswer is factually correct
   - Answer is appropriate for fill-in-the-blank format
   - Answer is concise (1-200 characters)
   - Answer fits grammatically in the blank
4. **Blank Placement**:
   - Blank is in a logical position
   - Blank tests an important concept
   - Context around blank is clear
5. **Clarity and Readability**:
   - Question is clear and unambiguous
   - Professional and appropriate wording
   - No confusing elements
   - No references to text source

**Scoring**:
Each question receives scores (0.0-1.0) for:
- `content_alignment`: Alignment with module content
- `content_quality`: Overall quality of question
- `answer_accuracy`: Accuracy of answer
- `blank_placement`: Quality of blank placement
- `clarity`: Clarity and readability
- `format_structure`: Format compliance
- `overall`: Weighted average

**Threshold**: Questions with `overall` score >= 0.7 are approved

**Output**:
- `ai_validated_questions.json`: Approved questions with scores
- `ai_rejected_questions.json`: Rejected questions with detailed feedback

**Feedback Format**:
Each rejected question includes:
- Rejection reason
- Detailed feedback explaining issues
- Specific areas for improvement
- Scores for each dimension

### Step 4: Retry Logic with Feedback

**Orchestrated by**: `core/execution/fill_in_blank/generate_module_questions.py`

**Purpose**: Regenerate rejected questions with feedback

**Process**:
1. **Accumulate Rejections**: Collect all rejected questions with feedback from previous attempts
2. **Check Target**: If approved count < required, proceed to regeneration
3. **Regenerate**:
   - Script: `core/execution/fill_in_blank/regenerate_fill_in_blank.py`
   - Uses Supabase semantic search to retrieve relevant chunks (FREE on free tier)
   - Includes detailed feedback from AI validation
   - Regenerates questions addressing specific issues:
     - Content quality improvements
     - Answer accuracy fixes
     - Module reference corrections
     - Clarity improvements
     - Blank placement improvements
4. **Re-validate**: Regenerated questions go through validation again:
   - Rule-based validation
   - AI-based validation
5. **Merge**: Approved regenerated questions are merged with original approved questions
6. **Final Check**: If still below target after regeneration, questions are saved for manual review

**Output**:
- Regenerated questions: `.tmp/fill_in_blank_generation/module_{N}/regenerated/regenerated_questions.json`
- Validated regenerated: Merged into final approved questions

### Step 5: Export to CSV

**Orchestrated by**: `core/execution/fill_in_blank/generate_module_questions.py`

**Purpose**: Export approved questions to CSV format

**Format**:
```csv
ActivityType,Module,Instructions,Text,CorrectAnswer
FILL_IN_BLANK,Module 1,,Un intermédiaire financier emprunte des fonds aux fournisseurs de capitaux et les prête aux ___ pour financer leurs besoins.,utilisateurs de capitaux
```

**Output Location**:
- `courses/{course}/output/fill_in_blank/fill_in_blank_module_{N}.csv`

**Metadata**:
- Final approved questions saved to: `.tmp/fill_in_blank_generation/module_{N}/approved_questions_final.json`
- Includes cost breakdown, usage statistics, and generation metadata

## Cost Tracking

**Script**: `core/execution/fill_in_blank/cost_tracker.py`

**Purpose**: Track OpenAI API token usage and calculate costs

**Models Used**:
- **GPT-5-mini**: $0.25 per 1M input tokens, $2.00 per 1M output tokens
- **text-embedding-3-small**: $0.02 per 1M tokens

**Tracking**:
- Input tokens: GPT-5-mini prompts
- Output tokens: GPT-5-mini completions
- Embedding tokens: Embedding generation (for query embeddings only, chunks already indexed)

**Output**:
Cost summary displayed at end of generation:
```
Cost Summary:
  GPT-5-mini Input:  X,XXX tokens = $X.XXXX
  GPT-5-mini Output: X,XXX tokens = $X.XXXX
  Embeddings:        X,XXX tokens = $X.XXXX
  ---------------------------------------------
  Total Cost:       $X.XXXX
```

**Cost Breakdown**:
- Stored in JSON output files
- Accumulated across all subprocesses (generation, validation, regeneration)
- Final summary in `approved_questions_final.json`

## Duplicate Prevention

The system uses a multi-pronged approach to prevent duplicate questions:

### 1. Prompt-Level Instructions

**Location**: `core/prompts/fill_in_blank/generate_fill_in_blank.txt`

**Features**:
- Explicit diversity instructions
- Reminder to avoid similar questions
- Examples of what constitutes duplicates
- Previous questions included in prompt context

### 2. Post-Generation Filtering

**Location**: `core/execution/fill_in_blank/generate_fill_in_blank_batch.py`

**Algorithm**:
1. **Word Overlap Similarity**:
   - Normalize questions (remove punctuation, lowercase)
   - Remove stop words (French stop words)
   - Calculate Jaccard similarity: `overlap / max(len(new_words), len(existing_words))`
   - Threshold: >0.50 similarity = duplicate

2. **Content Word Overlap**:
   - Focus on words >4 characters (content words)
   - Count overlap of content words
   - Threshold: >=3 content word overlap = duplicate

3. **Key Phrase Overlap**:
   - Extract bigrams (pairs of consecutive words >4 chars)
   - Count overlapping bigrams
   - Threshold: >=2 bigram overlap = duplicate

4. **Topic-Specific Indicators**:
   - Check for shared topic keywords (e.g., "rapport", "exigence", "compétence")
   - Check for number indicators (e.g., "deux", "trois", "premier")
   - If content overlap >=2 and shared topic/number indicators = duplicate

**Result**: Questions that pass all checks are added to collection; duplicates are filtered out and generation continues until target count is met.

## File Structure

```
core/
├── execution/
│   └── fill_in_blank/
│       ├── generate_module_questions.py    # Main orchestrator
│       ├── generate_fill_in_blank_batch.py # Question generation
│       ├── validate_fill_in_blank_rules.py # Rule-based validation
│       ├── validate_fill_in_blank_ai.py     # AI-based validation
│       ├── regenerate_fill_in_blank.py     # Regeneration with feedback
│       ├── cost_tracker.py                 # Cost tracking utility
│       └── export_fill_in_blank.py         # CSV export (optional)
├── directives/
│   └── fill_in_blank/
│       ├── WORKFLOW.md                      # This file
│       ├── generate_fill_in_blank_from_text.md
│       └── quality_control_fill_in_blank.md
└── prompts/
    └── fill_in_blank/
        ├── generate_fill_in_blank.txt        # Generation prompt
        ├── validate_fill_in_blank.txt       # Validation prompt
        └── regenerate_fill_in_blank.txt     # Regeneration prompt

courses/
└── {course}/
    ├── source/
    │   └── chapters/                        # PDF chapter files
    ├── output/
    │   └── fill_in_blank/                  # Final CSV outputs
    │       └── fill_in_blank_module_{N}.csv
    └── tmp/                                 # Temporary files (can be regenerated)

.tmp/
└── fill_in_blank_generation/
    └── module_{N}/
        ├── attempt_{attempt}_generated/
        │   └── generated_questions.json
        ├── attempt_{attempt}_rule_validated/
        │   ├── rule_validated_questions.json
        │   └── rule_rejected_questions.json
        ├── attempt_{attempt}_ai_validated/
        │   ├── ai_validated_questions.json
        │   └── ai_rejected_questions.json
        ├── regenerated/
        │   └── regenerated_questions.json
        └── approved_questions_final.json
```

## Environment Variables

Required environment variables (in `.env` file):

```bash
# OpenAI API
OPENAI_API_KEY=your_openai_key_here

# Supabase
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your_service_role_key_here
```

**Note**: Use Supabase service role key (not anon key) for full database access.

## Configuration

### Supabase Setup

**Database Requirements**:
- PostgreSQL with pgvector extension
- Table: `chunks` with columns:
  - `id` (uuid, primary key)
  - `course` (text)
  - `module_num` (integer)
  - `chunk_text` (text)
  - `embedding` (vector(1536))
  - `metadata` (jsonb)
- IVFFlat index on `embedding` column

**Note**: Fill-in-blank questions use the **same Supabase chunks table** as short answer questions. No additional setup required if short answer is already configured.

**Free Tier Limits**:
- 500MB database storage (sufficient for ~180 modules)
- Unlimited queries (semantic search is FREE)
- No per-query cost

### Generation Parameters

**Default Values**:
- `batch_size`: 5 questions per API call
- `max_attempts`: 5 generation attempts
- `top_k`: 5 chunks retrieved per query
- `validation_threshold`: 0.7 overall score

**Customization**:
- Modify defaults in `generate_module_questions.py`
- Adjust prompt templates in `core/prompts/fill_in_blank/`

## Quality Standards

### Question Requirements

1. **Content**:
   - Must be based on module content
   - Must be in French
   - Must be appropriate for Canadian regulatory finance exams (CCVM standards)
   - Must be self-contained (no references to "the text")

2. **Format**:
   - ActivityType: "FILL_IN_BLANK"
   - Module: "Module X" format
   - Text: 20-500 characters, contains exactly one blank (___)
   - Answer: 1-200 characters
   - Instructions: Usually empty (can be filled later)

3. **Quality**:
   - Clear and precise
   - Tests real understanding
   - Factually correct answer
   - Blank is in logical position
   - Answer fits grammatically

### Validation Thresholds

- **Rule-based**: Must pass all format/structure checks
- **AI-based**: Overall score >= 0.7
- **Duplicate filtering**: Similarity < 0.50, content overlap < 3, phrase overlap < 2

## Troubleshooting

### Common Issues

1. **"SUPABASE_URL and SUPABASE_KEY must be set"**
   - Check `.env` file exists and contains both variables
   - Verify Supabase project URL and service role key

2. **"No chunks found for module"**
   - Run `setup_supabase_index.py` first (or use existing short answer index)
   - Verify module number matches PDF chapter number
   - Check Supabase `chunks` table has data for course/module

3. **"All questions rejected"**
   - Check validation feedback in `ai_rejected_questions.json`
   - Adjust prompt template if needed
   - Verify source content quality

4. **"Duplicate questions still appearing"**
   - Check duplicate filtering thresholds in `generate_fill_in_blank_batch.py`
   - Verify prompt includes diversity instructions
   - Review similarity detection algorithm

5. **"Command timed out"**
   - Generation can take time for large batches
   - Check API rate limits
   - Verify Supabase connection

### Debugging

**Check Intermediate Files**:
- `.tmp/fill_in_blank_generation/module_{N}/attempt_{attempt}_*/` - See each stage output
- `ai_rejected_questions.json` - Review rejection feedback
- `approved_questions_final.json` - Final approved questions with metadata

**Check Logs**:
- Script output shows progress and errors
- Cost summary shows token usage
- Validation scores show quality metrics

## Best Practices

1. **One-Time Setup**: Run `setup_supabase_index.py` once per course before generating questions (or reuse existing short answer index)
2. **Batch Size**: Use default batch_size=5 for cost efficiency
3. **Module Order**: Generate modules sequentially to avoid confusion
4. **Review Outputs**: Check CSV files for quality before using
5. **Cost Monitoring**: Review cost summaries to track spending
6. **Duplicate Prevention**: Trust the filtering, but review outputs for edge cases

## Future Improvements

- [ ] Support for multiple blanks per question
- [ ] Support for multiple correct answers (variations)
- [ ] Custom validation thresholds per course
- [ ] Batch processing across multiple modules
- [ ] Integration with approval workflow
- [ ] Enhanced duplicate detection using embeddings
- [ ] Support for question difficulty levels

## Related Documentation

- **Directives**: `core/directives/fill_in_blank/`
  - `generate_fill_in_blank_from_text.md` - Generation process details
  - `quality_control_fill_in_blank.md` - Quality control details
- **Prompts**: `core/prompts/fill_in_blank/`
- **Short Answer Workflow**: `core/directives/short_answer/WORKFLOW.md` - Reference for similar system
