# Practice Exam Generation Workflow - Current State

**Last Updated:** January 9, 2025  
**Status:** Operational (requires OpenAI API quota)  
**Model:** `gpt-5-mini` via Chat Completions API

---

## Executive Summary

This document describes the **exact current implementation** of the practice exam generation workflow. The system generates 100 fresh MCQ questions distributed across 24 chapters, with automatic retry logic to ensure quality, and checkpoint/resume functionality for long-running processes.

**Key Architecture Decision:** The workflow uses **local PDF extraction** with **Chat Completions API** (supports `gpt-5-mini`) rather than Assistants API, because:
- Files uploaded for Assistants API cannot be retrieved for Chat Completions
- `gpt-5-mini` is not supported by Assistants API
- Local extraction provides better control and cost efficiency with `gpt-5-mini`

---

## System Architecture

### 3-Layer Architecture

1. **Layer 1 (Directives)**: SOPs in `directives/` folder
   - `generate_practice_exam.md` - Workflow documentation (needs update)
   - `generate_mcq_from_text.md` - MCQ generation process
   - `quality_control_mcq.md` - Validation criteria

2. **Layer 2 (Orchestration)**: CLI interface in `cli.py`
   - `generate-practice-exam` - Main workflow command
   - `generate-chapter` - Single chapter generation
   - `generate-mcq` - Individual PDF processing

3. **Layer 3 (Execution)**: Deterministic Python scripts in `execution/`
   - Question generation, validation, collection, shuffling, export

---

## Complete Workflow Steps

### Step 1: Parse Exam Weights

**Script:** `execution/parse_exam_weights.py`

**Input:** `exam_weights.md` (format: `Chapter X : Y`)

**Process:**
- Reads markdown file
- Extracts chapter numbers and required question counts
- Returns dictionary: `{chapter_number: required_count}`

**Example Output:**
```python
{1: 4, 2: 4, 3: 4, ..., 24: 7}  # Total: 100 questions
```

---

### Step 2: Detect Chapter File IDs (Optional)

**Script:** `execution/detect_chapter_file_ids.py`

**Purpose:** Maps chapter numbers to OpenAI file IDs (for future use or tracking)

**Process:**
- Lists all files from OpenAI API
- Matches filenames to chapter numbers (e.g., "NEGP volume 1-Ch 1.pdf" → Chapter 1)
- Caches to `config/chapter_file_ids.json`

**Note:** Currently not used in generation (uses local PDFs), but kept for compatibility.

---

### Step 3: Generate Questions per Chapter

**Script:** `execution/generate_chapter_questions.py`

**For each chapter (1-24):**

#### 3.1: PDF Extraction
- **Script:** `execution/extract_pdf_text.py`
- **Input:** `negp_chapters/NEGP volume {1|2}-Ch {N}.pdf`
- **Output:** Extracted text file in `.tmp/exam_generation/chapter_{N}/attempt_{M}_extracted/`

#### 3.2: Text Chunking
- **Script:** `execution/chunk_text.py`
- **Input:** Extracted text file
- **Output:** Chunked text files in `.tmp/exam_generation/chapter_{N}/attempt_{M}_chunks/`
- **Strategy:** Smart chunking with rotation to ensure coverage

#### 3.3: Multi-Stage Question Generation
- **Script:** `execution/multistage_pipeline.py` (Chat Completions API)
- **Model:** `gpt-5-mini` (default, configurable)
- **Process:**

  **Stage 1: Core Question Generation**
  - Generates question + correct answer only
  - Uses selected chunks from PDF
  - Output: Core questions with concept tested

  **Stage 2: Distractor Generation** (parallel)
  - Creates 3 high-quality distractors per question
  - Ensures plausibility and similar length to correct answer
  - Output: Complete options (A, B, C, D)

  **Stage 3: Explanation Generation** (parallel)
  - Writes pedagogical explanations
  - Explains why correct answer is right
  - Output: Complete question with explanation

- **Output:** `.tmp/exam_generation/chapter_{N}/attempt_{M}_pipeline/stage3_assembled_questions.json`

#### 3.4: Format Normalization
- **Script:** `execution/stage4_normalize.py`
- **Process:**
  - Equalizes option lengths
  - Randomizes option positions (A, B, C, D)
  - Updates correct_answer field
- **Output:** Normalized questions JSON

#### 3.5: Rule-Based Validation
- **Script:** `execution/validate_mcq_rules.py`
- **Checks:**
  - Required fields present
  - Option lengths balanced
  - No duplicate options
  - Question format valid
- **Output:** Rule-validated questions JSON

#### 3.6: AI-Based Validation
- **Script:** `execution/validate_mcq_ai.py`
- **Model:** `gpt-5-mini` (configurable)
- **Checks:**
  - Question clarity
  - Answer correctness
  - Distractor quality
  - Explanation accuracy
- **Output:** Approved questions JSON

#### 3.7: Retry Logic
- If `approved_count < required_count`:
  - Generate another batch (default: 10 questions)
  - Repeat until `approved >= required` or `max_attempts` (default: 5) reached
- **Final Output:** `.tmp/exam_generation/chapter_{N}/approved_questions_final.json`

---

### Step 4: Collect Questions

**Script:** `execution/collect_exam_questions.py`

**Process:**
- Loads `approved_questions_final.json` from each chapter directory
- Randomly selects exactly the required number per chapter
- Combines into single list
- **Output:** `.tmp/exam_generation/collected_questions.json`

---

### Step 5: Shuffle Questions

**Script:** `execution/shuffle_exam_questions.py`

**Process:**
- Randomly shuffles the combined question list
- Updates `question_id` to be sequential (q_0001, q_0002, ...)
- Preserves all question data
- **Output:** `.tmp/exam_generation/shuffled_questions.json`

---

### Step 6: Export Practice Exam

**Script:** `execution/export_exam.py`

**Process:**
- Exports to `exam/` folder (separate from `output/`)
- Formats: JSON, CSV, Markdown
- Filename: `practice_exam_{timestamp}.{ext}`
- Includes metadata file with chapter distribution

**Output Structure:**
```
exam/
├── json/
│   └── practice_exam_20250109_101234.json
├── csv/
│   └── practice_exam_20250109_101234.csv
├── md/
│   └── practice_exam_20250109_101234.md
└── practice_exam_20250109_101234_metadata.json
```

---

## Checkpoint and Resume System

### Automatic Resume

The workflow automatically saves progress and can resume from interruptions:

1. **Checkpoint File:** `.tmp/exam_generation/generation_checkpoint.json`
   - Tracks completed chapters
   - Updated after each chapter completes

2. **Automatic Skip:**
   - On restart, checks which chapters have enough approved questions
   - Skips completed chapters
   - Continues with incomplete chapters

3. **No Data Loss:**
   - All generated questions saved in chapter directories
   - Checkpoint is just for tracking, not for data recovery

### Checkpoint File Format

```json
{
  "completed_chapters": {
    "1": {"approved": 4, "required": 4, "status": "complete"},
    "2": {"approved": 3, "required": 4, "status": "partial"}
  },
  "last_updated": "2025-01-09T10:12:34",
  "total_approved": 7,
  "total_required": 100
}
```

---

## Usage Instructions

### Basic Usage

```bash
# Generate complete practice exam (auto-resumes if interrupted)
python cli.py generate-practice-exam
```

### Custom Options

```bash
python cli.py generate-practice-exam \
  --weights-file exam_weights.md \
  --output-dir exam \
  --model gpt-5-mini \
  --seed 42 \
  --max-attempts 5 \
  --batch-size 10
```

### Generate Single Chapter

```bash
# For testing or resuming specific chapter
python cli.py generate-chapter --chapter 1

# With explicit parameters
python cli.py generate-chapter \
  --chapter 6 \
  --required 4 \
  --model gpt-5-mini \
  --max-attempts 5
```

### Check Status

```bash
# See which chapters are complete, in progress, or failed
python execution/check_exam_status.py
```

### Force Fresh Start

```bash
# Don't resume - start from scratch
python cli.py generate-practice-exam --no-resume

# Don't skip completed chapters (regenerate all)
python cli.py generate-practice-exam --no-skip
```

---

## File Structure

```
DF_Pro_Content/
├── cli.py                          # Main CLI interface
├── exam_weights.md                  # Chapter weights (input)
├── negp_chapters/                   # Source PDFs
│   ├── NEGP volume 1-Ch 1.pdf
│   ├── NEGP volume 1-Ch 2.pdf
│   └── ...
├── execution/                       # Layer 3: Execution scripts
│   ├── parse_exam_weights.py
│   ├── detect_chapter_file_ids.py
│   ├── generate_chapter_questions.py  # Main chapter orchestrator
│   ├── generate_practice_exam.py     # Main workflow orchestrator
│   ├── multistage_pipeline.py        # Question generation (Chat Completions)
│   ├── extract_pdf_text.py
│   ├── chunk_text.py
│   ├── stage4_normalize.py
│   ├── validate_mcq_rules.py
│   ├── validate_mcq_ai.py
│   ├── collect_exam_questions.py
│   ├── shuffle_exam_questions.py
│   ├── export_exam.py
│   └── check_exam_status.py
├── config/
│   ├── chapter_file_ids.json        # Cached file IDs (auto-generated)
│   ├── mcq_generation_config.yaml
│   └── quality_control_config.yaml
├── .tmp/exam_generation/            # Intermediate files
│   ├── generation_checkpoint.json   # Progress tracking
│   ├── chapter_1/
│   │   ├── attempt_1_extracted/
│   │   ├── attempt_1_chunks/
│   │   ├── attempt_1_pipeline/
│   │   └── approved_questions_final.json
│   ├── chapter_2/
│   └── ...
├── exam/                            # Final output
│   ├── json/
│   ├── csv/
│   ├── md/
│   └── *_metadata.json
└── output/                          # Regular MCQ generation output (separate)
```

---

## Key Implementation Details

### Model Configuration

- **Default Model:** `gpt-5-mini`
- **API:** Chat Completions API (not Assistants API)
- **Reason:** `gpt-5-mini` is cheaper and better quality, but not supported by Assistants API
- **File Access:** Uses local PDF extraction (not OpenAI Files API)

### Why Local PDF Extraction?

1. **Model Compatibility:** `gpt-5-mini` only works with Chat Completions API
2. **File Access:** Files uploaded for Assistants API cannot be retrieved for Chat Completions
3. **Cost Efficiency:** `gpt-5-mini` is more cost-effective than `gpt-4o`
4. **Control:** Local extraction provides better control over chunking and processing

### Retry Logic

For each chapter:
1. Generate batch (default: 10 questions)
2. Validate through all stages
3. Count approved questions
4. If `approved < required`:
   - Generate another batch
   - Continue until `approved >= required` or `max_attempts` (5) reached
5. Log warning if insufficient after max attempts

### Parallel Processing

- **Stages 2 & 3:** Run in parallel (default: 3 workers)
- **Chapters:** Process sequentially (one at a time)
- **Batches:** Process sequentially within chapter

---

## Error Handling

### Common Issues

1. **API Quota Exceeded**
   - **Error:** `RateLimitError: You exceeded your current quota`
   - **Solution:** Check OpenAI billing, add credits, or wait for reset
   - **Detection:** All API calls fail, 0 questions generated

2. **Missing PDF File**
   - **Error:** `PDF not found: negp_chapters/NEGP volume X-Ch Y.pdf`
   - **Solution:** Ensure PDF exists in `negp_chapters/` directory
   - **Behavior:** Skips chapter, logs warning, continues

3. **Insufficient Approved Questions**
   - **Error:** After 5 attempts, still not enough approved questions
   - **Solution:** Check validation criteria, adjust prompts, or increase max_attempts
   - **Behavior:** Uses available questions, logs warning, continues

4. **Process Interruption**
   - **Error:** Timeout or manual interruption
   - **Solution:** Run command again - automatically resumes
   - **Behavior:** Skips completed chapters, continues with incomplete

### Error Recovery

- **Automatic:** Checkpoint system allows resume
- **Manual:** Use `generate-chapter` for specific chapters
- **Status Check:** Use `check_exam_status.py` to see current state

---

## Quality Assurance

### Validation Pipeline

1. **Rule-Based Validation:**
   - Required fields present
   - Option lengths balanced (±20%)
   - No duplicate options
   - Format compliance

2. **AI-Based Validation:**
   - Question clarity and accuracy
   - Correct answer verification
   - Distractor quality assessment
   - Explanation completeness

### Quality Metrics

- **Approval Rate:** Varies by chapter (typically 60-80%)
- **Retry Logic:** Ensures enough questions even with lower approval rates
- **Fresh Questions:** All questions are newly generated (no reuse)

---

## Current Status

### Working Components

✅ PDF extraction  
✅ Text chunking  
✅ Multi-stage question generation (Chat Completions API)  
✅ Format normalization  
✅ Rule-based validation  
✅ AI-based validation  
✅ Question collection  
✅ Question shuffling  
✅ Exam export  
✅ Checkpoint/resume system  
✅ Status monitoring  

### Known Limitations

⚠️ **API Quota:** Currently hitting rate limits (needs OpenAI quota resolution)  
⚠️ **Local PDFs Required:** Must have PDFs in `negp_chapters/` directory  
⚠️ **Long Runtime:** Full exam generation can take hours (use checkpoint/resume)  

### Recent Changes

- **January 9, 2025:** Switched from Assistants API to Chat Completions API with local PDF extraction
- **Reason:** To use `gpt-5-mini` (cheaper, better quality) which doesn't support Assistants API
- **Impact:** Now uses local PDFs instead of OpenAI Files API

---

## Testing and Debugging

### Test Single Chapter

```bash
# Generate questions for chapter 1 only
python cli.py generate-chapter --chapter 1

# Check output
ls .tmp/exam_generation/chapter_1/
cat .tmp/exam_generation/chapter_1/approved_questions_final.json
```

### Check Pipeline Output

```bash
# View generated questions (before validation)
cat .tmp/exam_generation/chapter_1/attempt_1_pipeline/stage3_assembled_questions.json

# View validation results
cat .tmp/exam_generation/chapter_1/attempt_1_validated/ai_validated_questions.json
```

### Monitor Progress

```bash
# Real-time status
python execution/check_exam_status.py

# Check checkpoint
cat .tmp/exam_generation/generation_checkpoint.json
```

---

## Dependencies

### Required Python Packages

- `openai` - OpenAI API client
- `python-dotenv` - Environment variable loading
- `pyyaml` - Configuration file parsing
- Standard library: `json`, `pathlib`, `subprocess`, `time`, `concurrent.futures`

### Required Files

- `exam_weights.md` - Chapter weights
- `negp_chapters/*.pdf` - Source PDFs
- `.env` - OpenAI API key (`OPENAI_API_KEY`)

### Configuration Files

- `config/mcq_generation_config.yaml` - Generation settings
- `config/quality_control_config.yaml` - Validation settings
- `config/chapter_file_ids.json` - Auto-generated file ID cache

---

## Performance Characteristics

### Runtime Estimates

- **Per Chapter:** 5-15 minutes (depending on approval rate)
- **Full Exam (100 questions):** 2-4 hours
- **With Interruptions:** Resume system allows continuation

### Token Usage

- **Per Question:** ~2,000-4,000 tokens (3 stages)
- **Full Exam:** ~200,000-400,000 tokens
- **Cost (gpt-5-mini):** ~$0.10-0.20 per exam (estimated)

### Resource Usage

- **CPU:** Moderate (parallel processing for Stages 2 & 3)
- **Memory:** Low (~100-200 MB)
- **Disk:** ~50-100 MB for intermediate files

---

## Future Improvements

### Potential Enhancements

1. **Batch Chapter Processing:** Process multiple chapters in parallel
2. **Smart Chunk Selection:** Improve relevance of selected chunks
3. **Caching:** Cache extracted/chunked text to avoid re-processing
4. **Progress UI:** Real-time progress bar or web interface
5. **Quality Metrics:** Track approval rates per chapter and adjust strategies

### Known Technical Debt

- `directives/generate_practice_exam.md` needs update (still references Assistants API)
- `file_id` parameter in `generate_chapter_questions.py` is unused but kept for compatibility
- Vector store helper code exists but not used (from previous Assistants API attempt)

---

## Quick Reference

### Main Commands

```bash
# Generate full exam
python cli.py generate-practice-exam

# Generate single chapter
python cli.py generate-chapter --chapter 1

# Check status
python execution/check_exam_status.py

# Resume explicitly
python execution/resume_exam_generation.py
```

### Key Files

- **Input:** `exam_weights.md`, `negp_chapters/*.pdf`
- **Output:** `exam/practice_exam_{timestamp}.*`
- **Checkpoint:** `.tmp/exam_generation/generation_checkpoint.json`
- **Status:** Run `check_exam_status.py`

### Troubleshooting

1. **0 questions generated:** Check API quota
2. **Missing PDFs:** Verify `negp_chapters/` directory
3. **Low approval rate:** Check validation criteria
4. **Timeout:** Use resume feature

---

## Contact and Support

For issues or questions:
1. Check this document first
2. Review error messages in terminal output
3. Check `.tmp/exam_generation/` for intermediate files
4. Run `check_exam_status.py` for current state

---

**Document Version:** 1.0  
**Last Updated:** January 9, 2025  
**Maintained By:** Development Team
