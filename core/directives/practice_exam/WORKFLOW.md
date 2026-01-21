# Practice Exam Generation Workflow

A comprehensive guide to the Practice Exam generation system. This document describes the complete, up-to-date workflow so that any agent or person can quickly understand how it works.

## Overview

The Practice Exam generation system creates complete practice exams with questions distributed across multiple chapters according to specified weights. The system supports both OpenAI Assistants API and Claude API implementations, with robust checkpointing and resume capabilities for long-running processes.

## Architecture

This system follows a 3-layer architecture:

- **Layer 1: Directives** (`core/directives/practice_exam/`) - SOPs that define processes
- **Layer 2: Orchestration** (`core/cli.py`) - Decision-making and workflow coordination
- **Layer 3: Execution** (`core/execution/practice_exam/`) - Deterministic Python scripts

## Quick Start

### Generate Practice Exam (Claude API - Recommended)

```bash
# Basic usage (resumes automatically if interrupted)
python cli.py generate-practice-exam

# With custom options
python cli.py generate-practice-exam \
  --weights-file courses/negp/config/exam_weights.md \
  --output-dir courses/negp/output/practice_exam \
  --max-attempts 5
```

### Check Status

```bash
# Check status anytime
python core/execution/practice_exam/check_exam_status_claude.py
```

## Complete Workflow

### Step 1: Parse Exam Weights

- **Script**: `core/execution/common/parse_exam_weights.py`
- **Input**: `courses/{course}/config/exam_weights.md` (format: `Chapter X : Y`)
- Extracts chapter numbers and required question counts
- Returns: `{chapter_number: required_count}` dictionary

### Step 2: Generate Questions per Chapter

For each chapter, the system generates the required number of questions using one of two implementations:

#### Claude API Implementation (Recommended)

- **Script**: `core/execution/mcq/generate_chapter_questions_claude.py`
- **Pipeline**: `core/execution/mcq/multistage_pipeline_claude.py`
- Uses Claude API with tiered models:
  - **Opus** (Stage 1): Core question generation
  - **Sonnet** (Stages 2-3): Distractor and explanation generation
  - **Haiku** (Validation): Quality control

**Features:**
- Extracts text from local PDF files
- Uses cached content analysis across retries
- Combines Stage 2+3 for efficiency
- Includes feedback from rejected questions in subsequent attempts
- Generates exactly the missing count (no buffer)

**Process:**
1. Extract text from PDF chapter
2. Chunk text (5 chunks per batch, 6000 chars per chunk)
3. Run multi-stage pipeline:
   - Content Analysis (cached on retries)
   - Stage 1: Core questions
   - Stage 2+3: Combined distractors + explanations
   - Stage 4: Format normalization
   - Rule-based validation
   - AI-based validation
4. Retry with feedback if needed
5. Save approved questions to `courses/{course}/tmp/exam_generation/chapter_{N}/approved_questions_final.json`

#### OpenAI Assistants API Implementation (Alternative)

- **Script**: `core/execution/mcq/generate_chapter_questions.py`
- **Pipeline**: `core/execution/mcq/multistage_pipeline_assistants.py`
- Uses OpenAI Files API and Assistants API
- Chapter PDFs must be uploaded to OpenAI first

**Features:**
- Uses `file_search` tool to retrieve relevant content automatically
- Token savings: Assistant retrieves only relevant content, not entire chunks
- No local chunking required

**Process:**
1. Detect chapter file IDs from OpenAI
2. Run multi-stage pipeline with Assistants API:
   - Stage 1: Generate core questions (assistant uses file_search)
   - Stage 2: Generate distractors
   - Stage 3: Generate explanations
   - Stage 4: Format normalization
   - Stage 5: Rule-based validation
   - Stage 6: AI-based validation
3. Retry until enough approved questions
4. Save approved questions

### Step 3: Checkpoint and Progress Tracking

- **Checkpoint File**: `courses/{course}/tmp/exam_generation/generation_checkpoint_claude.json`
- Tracks:
  - Completed chapters
  - Partial progress per chapter
  - Total cost
  - Estimated time remaining
- Updated after each chapter completion
- Enables automatic resume on interruption

### Step 4: Collect Questions

- **Script**: `core/execution/practice_exam/collect_exam_questions.py`
- **Input**: Chapter question files from `courses/{course}/tmp/exam_generation/`
- Loads approved questions from each chapter
- Randomly selects exactly the required number per chapter
- Combines into single list
- Saves to `courses/{course}/tmp/exam_generation/collected_questions.json`

### Step 5: Shuffle Questions

- **Script**: `core/execution/practice_exam/shuffle_exam_questions.py`
- **Input**: Collected questions JSON
- Randomly shuffles the combined question list
- Updates question IDs to be sequential
- Preserves question integrity
- Saves to `courses/{course}/tmp/exam_generation/shuffled_questions.json`

### Step 6: Export Practice Exam

- **Script**: `core/execution/practice_exam/export_exam.py`
- **Input**: Shuffled questions JSON
- **Output**: `courses/{course}/output/practice_exam/`
- Exports to multiple formats:
  - JSON: `practice_exam_{timestamp}.json`
  - CSV: `practice_exam_{timestamp}.csv`
  - Markdown: `practice_exam_{timestamp}.md`
- Includes metadata file with chapter distribution: `practice_exam_{timestamp}_metadata.json`

## Resume and Checkpoint Features

The workflow automatically supports resuming:

1. **Automatic Resume**: If the process is interrupted, running it again will:
   - Load checkpoint file
   - Skip chapters that already have enough approved questions
   - Continue generating for incomplete chapters
   - Update checkpoint after each chapter

2. **Checkpoint File**: Tracks:
   - Completed chapters (with question counts)
   - Partial chapters (approved count < required count)
   - Failed chapters
   - Total cost accumulated
   - Estimated time remaining

3. **Skip Completed**: By default, chapters with enough approved questions are skipped

4. **Manual Control**: 
   - Use `--no-resume` to start fresh
   - Use `--no-skip` to regenerate all chapters

## Progress Tracking

The system provides real-time progress tracking:

- Progress bar showing overall completion
- Per-chapter status (completed, partial, failed, pending)
- Cost tracking (total and per-chapter)
- Estimated time remaining
- Current chapter being processed

**Check Status Command:**
```bash
python core/execution/practice_exam/check_exam_status_claude.py
```

## Configuration

- `courses/{course}/config/exam_weights.md` - Chapter weights (format: `Chapter X : Y`)
- `courses/{course}/config/mcq_generation_config.yaml` - Generation settings (course-specific)
- `courses/{course}/config/chapter_file_ids.json` - Cached file_id mappings (for OpenAI API, auto-generated)

## Directives

- `core/directives/practice_exam/generate_practice_exam.md` - Main generation process

## Output Structure

```
courses/{course}/output/practice_exam/
├── json/
│   └── practice_exam_{timestamp}.json
├── csv/
│   └── practice_exam_{timestamp}.csv
├── md/
│   └── practice_exam_{timestamp}.md
└── practice_exam_{timestamp}_metadata.json
```

**Metadata File** includes:
- Chapter distribution (actual vs required)
- Total questions
- Generation timestamp
- Cost information
- Chapter completion status

## Error Handling

- **Missing file_id** (OpenAI API): Logs warning, skips chapter, continues with others
- **Insufficient questions**: Logs warning, uses available questions, continues
- **API errors**: Retries with exponential backoff
- **Validation failures**: Regenerates questions with retry logic
- **Interruptions**: Checkpoint saved, can resume automatically

## Quality Assurance

- Only validated questions are used (passed both rule-based and AI validation)
- Questions are freshly generated (not from existing batches)
- Chapter distribution matches weights exactly (if enough questions available)
- Questions are shuffled to avoid patterns
- Feedback from rejected questions improves subsequent attempts

## Cost Optimization (Claude API)

- Content analysis caching across retries
- Combined Stage 2+3 (single API call)
- Exact question generation (no buffer)
- Tiered model usage (Opus/Sonnet/Haiku)
- Smart chunk selection (5 chunks per batch)

## Usage Examples

### Generate Full Exam

```bash
python cli.py generate-practice-exam \
  --weights-file courses/negp/config/exam_weights.md \
  --output-dir courses/negp/output/practice_exam \
  --max-attempts 5
```

### Generate Single Chapter (for Testing)

```bash
python core/execution/mcq/generate_chapter_questions_claude.py \
  --chapter 1 \
  --required 4 \
  --max-attempts 3
```

### Check Status

```bash
python core/execution/practice_exam/check_exam_status_claude.py
```

### Resume from Checkpoint

The system automatically resumes, but you can also explicitly resume:

```bash
python core/execution/practice_exam/resume_exam_generation.py
```

## Troubleshooting

### Process Interrupted

- Simply run the command again - it will automatically resume from checkpoint
- Check status: `python core/execution/practice_exam/check_exam_status_claude.py`
- Checkpoint file: `courses/{course}/tmp/exam_generation/generation_checkpoint_claude.json`

### Insufficient Questions

- Check validation logs for rejection reasons
- Adjust quality control settings if needed
- Increase `--max-attempts` to allow more retries
- Review chapter content for quality issues

### Cost Concerns

- Monitor checkpoint file for cost tracking
- Use Claude API implementation (more cost-effective)
- Verify content analysis caching is working
- Check that exact question count is generated (no buffer)

## Notes

- All intermediate files are in `courses/{course}/tmp/exam_generation/`
- Final exam is in `courses/{course}/output/practice_exam/` (separate from MCQ output)
- File_id mappings are cached in `courses/{course}/config/chapter_file_ids.json` (OpenAI API only)
- Random seed can be set for reproducibility
- Each exam gets unique timestamp-based filename
- The system tracks progress and cost in real-time
