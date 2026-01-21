# Generate Practice Exam

## Goal
Generate a practice exam with 100 questions distributed across 24 chapters according to weights specified in `exam_weights.md`. The system generates fresh questions for each chapter using OpenAI Files API and Assistants API, ensuring only validated questions are used. If a chapter needs 4 questions but only 3 pass QC, the workflow regenerates until 4 validated questions are obtained.

## Architecture

This workflow uses the 3-layer architecture:
- **Layer 1**: This directive (SOP)
- **Layer 2**: CLI command `generate-practice-exam` in `cli.py`
- **Layer 3**: Execution scripts in `execution/`

## Key Features

- **OpenAI Files API**: Uses uploaded chapter files instead of local PDF extraction
- **Assistants API**: Uses `file_search` tool to retrieve relevant content automatically
- **Token Savings**: Assistant retrieves only relevant content, not entire chunks
- **Retry Logic**: Continues generating until enough validated questions are obtained
- **Fresh Questions**: All questions are newly generated, not from existing batches
- **Quality Control**: Only validated/approved questions are used

## Inputs

- `exam_weights.md` - Chapter weights (Chapter X : Y format)
- OpenAI Files - Chapter PDFs already uploaded to OpenAI
- Configuration:
  - `courses/{course}/config/mcq_generation_config.yaml` - Generation settings (course-specific) or `core/config/` for shared config
  - `config/chapter_file_ids.json` - Cached file_id mappings (auto-generated)

## Process

### Step 1: Parse Exam Weights
- Run: `execution/parse_exam_weights.py --input exam_weights.md`
- Extracts chapter numbers and required question counts
- Returns: `{chapter_number: required_count}`

### Step 2: Detect Chapter File IDs
- Run: `execution/detect_chapter_file_ids.py --cache config/chapter_file_ids.json`
- Lists all files from OpenAI API
- Matches filenames to chapter numbers (e.g., "NEGP volume 1-Ch 1.pdf" → Chapter 1)
- Caches mapping to avoid repeated API calls
- Returns: `{chapter_number: file_id}`

### Step 3: Generate Questions per Chapter
- For each chapter (1-24):
  - Run: `execution/generate_chapter_questions.py --chapter N --file-id <file_id> --required <count>`
  - Uses `execution/multistage_pipeline_assistants.py` with Assistants API
  - **Stage 1**: Generate core questions (assistant uses file_search to retrieve content)
  - **Stage 2**: Generate distractors
  - **Stage 3**: Generate explanations
  - **Stage 4**: Format normalization
  - **Stage 5**: Rule-based validation
  - **Stage 6**: AI-based validation
  - If approved count < required count:
    - Generate another batch
    - Continue until approved >= required
  - Save approved questions to `.tmp/exam_generation/chapter_{N}/approved_questions_final.json`

### Step 4: Collect Questions
- Run: `execution/collect_exam_questions.py --weights <weights.json> --questions-dir .tmp/exam_generation`
- Loads approved questions from each chapter
- Randomly selects exactly the required number per chapter
- Combines into single list
- Saves to `.tmp/exam_generation/collected_questions.json`

### Step 5: Shuffle Questions
- Run: `execution/shuffle_exam_questions.py --input <collected.json> --output <shuffled.json>`
- Randomly shuffles the combined question list
- Updates question IDs to be sequential
- Preserves question integrity

### Step 6: Export Practice Exam
- Run: `execution/export_exam.py --input <shuffled.json> --output exam/`
- Exports to `exam/` folder (separate from `output/`)
- Formats: JSON, CSV, Markdown
- Filename: `practice_exam_{timestamp}.{ext}`
- Includes metadata file with chapter distribution

## Assistants API Implementation

### File Search Tool
- Assistant uses `file_search` tool to retrieve relevant content
- Vector store handles chunking automatically
- Only relevant sections are retrieved (up to 20 chunks per query)
- Saves tokens compared to sending full chunks in prompts

### Assistant Creation
- One assistant per stage (reused for efficiency)
- Created with `file_search` tool enabled
- Vector store attached (if using shared store) or file_ids attached directly

### Thread and Run Pattern
1. Create thread with user message (prompt references file)
2. Create run with assistant
3. Poll for completion
4. Retrieve assistant's response
5. Parse JSON response

## Retry Logic

For each chapter:
1. Generate batch of questions (default: 10)
2. Count approved questions after validation
3. If approved < required:
   - Generate another batch
   - Continue until approved >= required or max_attempts reached
4. Log warning if not enough questions after max attempts

## Output Structure

```
exam/
├── json/
│   └── practice_exam_{timestamp}.json
├── csv/
│   └── practice_exam_{timestamp}.csv
├── md/
│   └── practice_exam_{timestamp}.md
└── practice_exam_{timestamp}_metadata.json
```

## Usage

```bash
# Basic usage (resumes automatically if interrupted)
python cli.py generate-practice-exam

# With custom options
python cli.py generate-practice-exam \
  --weights-file exam_weights.md \
  --output-dir exam \
  --model gpt-4o \
  --seed 42 \
  --max-attempts 5

# Generate a single chapter (for testing or resuming specific chapter)
python cli.py generate-chapter --chapter 1

# Check status anytime
python execution/check_exam_status.py

# Resume from checkpoint (explicit)
python execution/resume_exam_generation.py
```

## Resume and Checkpoint Features

The workflow automatically supports resuming:

1. **Automatic Resume**: If the process is interrupted, running it again will:
   - Skip chapters that already have enough approved questions
   - Continue generating for incomplete chapters
   - Update checkpoint after each chapter

2. **Checkpoint File**: `.tmp/exam_generation/generation_checkpoint.json` tracks completed chapters

3. **Skip Completed**: By default, chapters with enough approved questions are skipped

4. **Manual Resume**: Use `--no-resume` to start fresh, or `--no-skip` to regenerate all chapters

## Error Handling

- **Missing file_id**: Logs warning, skips chapter, continues with others
- **Insufficient questions**: Logs warning, uses available questions, continues
- **API errors**: Retries with exponential backoff
- **Validation failures**: Regenerates questions with retry logic

## Quality Assurance

- Only validated questions are used (passed both rule-based and AI validation)
- Questions are freshly generated (not from existing batches)
- Chapter distribution matches weights exactly (if enough questions available)
- Questions are shuffled to avoid patterns

## Token Optimization

- **No local chunking**: Files are already in OpenAI
- **Automatic relevance**: file_search retrieves only relevant content
- **Efficient retrieval**: Up to 20 chunks per query (configurable)
- **Reduced prompt size**: Prompts reference files instead of including text

## Notes

- All intermediate files are in `.tmp/exam_generation/`
- Final exam is in `exam/` folder (separate from `output/`)
- File_id mappings are cached in `config/chapter_file_ids.json`
- Random seed can be set for reproducibility
- Each exam gets unique timestamp-based filename
