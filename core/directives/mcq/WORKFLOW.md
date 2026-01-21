# MCQ Generation Workflow

A comprehensive guide to the Multiple Choice Question (MCQ) generation system. This document describes the complete, up-to-date workflow so that any agent or person can quickly understand how it works.

## Overview

The MCQ generation system uses a multi-stage pipeline with Claude API to generate high-quality multiple choice questions from PDF chapter files. The system includes integrated quality control, retry logic with feedback, and cost optimizations.

## Architecture

This system follows a 3-layer architecture:

- **Layer 1: Directives** (`core/directives/mcq/`) - SOPs that define processes
- **Layer 2: Orchestration** (`core/cli.py`) - Decision-making and workflow coordination
- **Layer 3: Execution** (`core/execution/mcq/`) - Deterministic Python scripts

## Quick Start

### Generate Multiple Choice Questions

```bash
python cli.py generate-mcq --input path/to/chapter.pdf --count 50
```

### Approve Reviewed Questions

After reviewing and editing Markdown files in `courses/{course}/output/mcq/needs_review/md/`, approve them:

```bash
# Approve a single file
python cli.py approve-questions --input courses/negp/output/mcq/needs_review/md/questions_needs_review_2_1.md

# Approve all files in directory
python cli.py approve-questions --input courses/negp/output/mcq/needs_review/md/ --all

# Approve without archiving (delete MD files)
python cli.py approve-questions --input courses/negp/output/mcq/needs_review/md/questions_needs_review_2_1.md --no-archive
```

## Complete Workflow

### Step 1: Extract Text from PDF

- **Script**: `core/execution/common/extract_pdf_text.py`
- Extracts raw text from PDF chapter files
- Handles various PDF formats and encoding
- Output: Plain text file

### Step 2: Chunk Text

- **Script**: `core/execution/common/chunk_text.py`
- Splits text into manageable chunks (default: 6000 characters)
- Overlapping chunks for context preservation
- Smart chunk selection (default: 5 chunks per batch)
- Output: Chunked text files

### Step 3: Content Analysis (Step 0)

- **Script**: `core/execution/common/analyze_content_types.py`
- AI-based analysis to determine appropriate question types
- Analyzes content semantically to understand context and style
- Recommends question types (definition, calculation, regulation, scenario, etc.)
- Guides Stage 1 to create variety beyond just scenarios
- **Optimization**: Content analysis is cached across retry attempts to save costs
- Falls back to pattern matching if AI unavailable

### Step 4: Multi-Stage Generation Pipeline

- **Script**: `core/execution/mcq/multistage_pipeline_claude.py`
- Uses Claude API with tiered models for cost optimization:
  - **Opus** (Stage 1): Core question generation
  - **Sonnet** (Stages 2-3): Distractor and explanation generation
  - **Haiku** (Validation): Quality control

#### Stage 1: Core Question Draft
- Generate question + correct answer only
- Uses content analysis recommendations for question type variety
- **Optimization**: Uses cached content analysis from previous attempts

#### Stage 2+3: Combined Distractor & Explanation Generation
- **Optimization**: Stages 2 and 3 are combined into a single API call
- Generate 3 high-quality distractors
- Write pedagogical explanations
- Parallel processing for multiple questions

#### Stage 4: Format Normalization
- **Script**: `core/execution/mcq/stage4_normalize.py`
- Equalize option lengths
- Randomize answer positions
- Ensure consistent formatting

### Step 5: Quality Control

#### Rule-based Validation
- **Script**: `core/execution/mcq/validate_mcq_rules.py`
- Fast, deterministic checks for format and structure
- Validates: option count, answer format, length constraints, etc.

#### AI-based Validation
- **Script**: `core/execution/mcq/validate_mcq_ai_claude.py`
- Thorough evaluation of content quality, difficulty, and appropriateness
- Uses Claude Haiku for cost-effective validation
- Provides detailed feedback for rejected questions

### Step 6: Retry Logic with Feedback

- **Key Feature**: Rejected questions are fed back to subsequent attempts
- Questions that fail validation are:
  - Logged with detailed rejection reasons and feedback
  - Formatted and included in the next generation attempt's prompt
  - Regenerated using the feedback to address specific issues:
    - Distractor quality improvements
    - Difficulty adjustments
    - Anti-pattern corrections
    - Content accuracy fixes
  - Re-validated through the same quality control process
  - Merged with approved questions if they pass
  - Saved to `courses/{course}/output/mcq/needs_review/` if they fail after regeneration

### Step 7: Export Approved Questions

- **Script**: `core/execution/common/export_questions.py`
- Exports to multiple formats:
  - JSON: `courses/{course}/output/mcq/json/questions_approved_{chapter}_{batch}.json`
  - CSV: `courses/{course}/output/mcq/csv/questions_approved_{chapter}_{batch}.csv` (matches tutor-quiz format with settings row)
  - Markdown: `courses/{course}/output/mcq/md/questions_approved_{chapter}_{batch}.md`

## Cost Optimizations

The system includes several cost optimizations:

1. **Content Analysis Caching**: Content analysis is performed once and cached across retry attempts (100% savings on retries)
2. **Combined Stage 2+3**: Distractors and explanations generated in a single API call (50% reduction in Sonnet calls)
3. **Exact Question Generation**: Generates exactly the number of missing questions (no buffer)
4. **Tiered Model Usage**: Opus for core questions, Sonnet for enhancements, Haiku for validation
5. **Smart Chunk Selection**: Uses 5 chunks per batch for optimal context-to-cost ratio

**Result**: ~44% cost reduction compared to previous implementation

## Configuration

- `courses/{course}/config/mcq_generation_config.yaml` - Generation settings (batch size, retry limits, coverage settings)
- `courses/{course}/config/quality_control_config.yaml` - Quality control settings

## Directives

- `core/directives/mcq/generate_mcq_from_text.md` - Main generation process (multi-stage pipeline)
- `core/directives/mcq/quality_control_mcq.md` - Quality control process
- `core/directives/mcq/content_analysis_question_types.md` - Content analysis for question type recommendations
- `core/directives/mcq/question_types.md` - Question type definitions
- `core/directives/mcq/qc_criteria.md` - Quality control criteria
- `core/directives/mcq/approve_reviewed_questions.md` - Approval process for reviewed questions

## Output Structure

### Approved Questions
- `courses/{course}/output/mcq/json/` - JSON format
- `courses/{course}/output/mcq/csv/` - CSV format (matches tutor-quiz format with settings row)
- `courses/{course}/output/mcq/md/` - Markdown format

### Questions Needing Review
- `courses/{course}/output/mcq/needs_review/md/` - Markdown files for manual review
- `courses/{course}/output/mcq/needs_review/archive/` - Archived reviewed files

**Review and Approval Process:**
1. Review and edit the Markdown files in `courses/{course}/output/mcq/needs_review/md/`
2. Once approved, convert them to JSON/CSV using:
   ```bash
   python cli.py approve-questions --input courses/{course}/output/mcq/needs_review/md/questions_needs_review_{chapter}_{batch}.md
   ```
3. The script will:
   - Parse the Markdown file(s)
   - Convert to JSON and CSV formats
   - Move them to `courses/{course}/output/mcq/json/` and `courses/{course}/output/mcq/csv/` with `questions_approved_` prefix
   - Archive the original MD file to `courses/{course}/output/mcq/needs_review/archive/` (or delete if `--no-archive` is used)

**CSV Format:** The CSV export matches the tutor-quiz format:
- First row: settings with chapter name
- Subsequent rows: question rows followed by 4 answer rows (A, B, C, D)
- Correct answers are marked with `1` in the answer row

## Language

All generated content is in French, appropriate for Canadian regulatory finance exams (NEGP standards).

## Multi-Stage Pipeline Benefits

The multi-stage approach provides several advantages:

- **Higher acceptance rates**: Decomposed generation allows each stage to focus on its specific task
- **Better quality**: Specialized prompts for core questions, distractors, and explanations
- **Parallel processing**: Stages 2 and 3 can run in parallel for faster generation
- **Better error handling**: Issues can be identified and addressed at specific stages
- **Improved regeneration**: Detailed feedback from validation is used to improve rejected questions
- **Feedback loop**: Rejected questions with feedback are included in subsequent attempts

## Troubleshooting

### Low Approval Rates
- Check quality control settings in `courses/{course}/config/quality_control_config.yaml`
- Review validation feedback in rejected question logs
- Adjust validation strictness if needed

### Cost Issues
- Verify content analysis caching is working (should see "Using cached content analysis" on retries)
- Check that Stage 2+3 are combined (single API call)
- Ensure exact question count generation (no buffer)

### Import Errors
- Verify Python paths point to `core/execution/` structure
- Check that all dependencies are installed: `pip install -r core/requirements.txt`

## Notes

- All intermediate files are stored in `courses/{course}/tmp/mcq_generation/` and can be regenerated
- Final deliverables are in `courses/{course}/output/mcq/`
- The system self-anneals by learning from rejections and updating processes
- Old workflow files have been archived to `archive/old_workflow/` for reference
