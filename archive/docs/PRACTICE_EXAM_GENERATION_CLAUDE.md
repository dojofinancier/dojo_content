# Practice Exam Generation with Claude API

## Overview

This workflow generates a complete practice exam (100 questions across 24 chapters) using the optimized Claude API pipeline with:
- **Cost optimization**: ~40% cost reduction vs previous methods
- **Batch processing**: Process chapters efficiently with progress tracking
- **Automatic resume**: Checkpoint system allows resuming from interruptions
- **Progress tracking**: Real-time status updates, ETA, and cost tracking
- **Feedback loops**: Rejected questions inform next attempts for better quality

## Quick Start

### 1. Check Current Status
```bash
python execution/check_exam_status_claude.py
```

This shows:
- Which chapters are complete/partial/failed
- Total questions approved vs required
- Total cost so far
- Progress bar
- Next steps

### 2. Generate Full Exam
```bash
python execution/generate_practice_exam_claude.py
```

This will:
- Process all 24 chapters sequentially
- Show real-time progress (chapter, ETA, cost)
- Save checkpoint after each chapter
- Resume automatically if interrupted

### 3. Generate Specific Chapter
```bash
python execution/generate_chapter_questions_claude.py --chapter 1 --required 4 --max-attempts 5
```

## Features

### Progress Tracking

The generator shows:
- **Current chapter**: `[3/24] Chapter 5 (Required: 4)`
- **Elapsed time**: `Elapsed: 15m 30s`
- **ETA**: `ETA: 2h 15m`
- **Per-chapter results**: `✓ Approved: 4/4 | Cost: $0.195 | Time: 3m 20s`
- **Overall progress**: `Progress: 5/24 chapters complete | Total cost: $0.95`

### Checkpoint System

- **Automatic saving**: Checkpoint saved after each chapter
- **Location**: `.tmp/exam_generation/generation_checkpoint_claude.json`
- **Resume**: Just run the command again - it automatically resumes
- **Skip completed**: Already-complete chapters are automatically skipped

### Cost Optimization

The workflow uses:
- **Content analysis caching**: Saves $0.009 per retry attempt
- **Combined Stage 2+3**: Single API call instead of two (50% reduction)
- **Exact generation**: Generates exactly what's needed (no buffer)
- **Feedback loops**: Rejected questions improve next attempts

**Expected costs**:
- Per question: ~$0.027-0.048 (depending on approval rate)
- Full exam (100 questions): ~$2.70-4.80
- With optimizations: ~40% savings vs unoptimized

## Command Options

### Generate Practice Exam
```bash
python execution/generate_practice_exam_claude.py [OPTIONS]
```

Options:
- `--weights-file`: Path to exam_weights.md (default: `exam_weights.md`)
- `--output-dir`: Output directory for final exam (default: `exam`)
- `--questions-dir`: Directory for intermediate files (default: `.tmp/exam_generation`)
- `--max-attempts`: Max attempts per chapter (default: `5`)
- `--batch-size`: Chapters per batch for progress tracking (default: `5`)
- `--no-resume`: Don't resume from checkpoint (start fresh)
- `--no-skip`: Don't skip already-completed chapters

### Check Status
```bash
python execution/check_exam_status_claude.py [OPTIONS]
```

Options:
- `--weights-file`: Path to exam_weights.md (default: `exam_weights.md`)
- `--questions-dir`: Directory for intermediate files (default: `.tmp/exam_generation`)

### Generate Single Chapter
```bash
python execution/generate_chapter_questions_claude.py [OPTIONS]
```

Options:
- `--chapter`: Chapter number (required)
- `--required`: Number of approved questions needed (required)
- `--output`: Output directory (default: `.tmp/exam_generation`)
- `--max-attempts`: Maximum generation attempts (default: `5`)

## Workflow Example

### First Run
```bash
# Check status (shows all chapters not started)
python execution/check_exam_status_claude.py

# Start generation
python execution/generate_practice_exam_claude.py
```

Output:
```
[1/24] Chapter 1 (Required: 4)
  Elapsed: 0m 0s | ETA: 0m 0s
  ✓ Approved: 4/4 | Cost: $0.195 | Time: 3m 20s
  Progress: 1/24 chapters complete | Total cost: $0.195

[2/24] Chapter 2 (Required: 4)
  Elapsed: 3m 20s | ETA: 1h 15m
  ...
```

### If Interrupted

Simply run the command again:
```bash
python execution/generate_practice_exam_claude.py
```

It will:
- Load checkpoint
- Skip completed chapters
- Continue from where it left off

### Check Progress Anytime
```bash
python execution/check_exam_status_claude.py
```

Shows:
- Summary of completed/partial/failed chapters
- Total questions approved
- Total cost
- Progress bar
- Next steps

## Output Files

### Checkpoint
- **Location**: `.tmp/exam_generation/generation_checkpoint_claude.json`
- **Contains**: Completed chapters, costs, results, timestamps

### Chapter Results
- **Location**: `.tmp/exam_generation/chapter_{N}/approved_questions_final.json`
- **Contains**: Approved questions, attempts, cost, metadata

### Final Exam
After all chapters complete:
- **Collected**: `.tmp/exam_generation/collected_questions.json`
- **Shuffled**: `.tmp/exam_generation/shuffled_questions.json`
- **Exported**: `exam/json/`, `exam/csv/`, `exam/md/`

## Troubleshooting

### Chapter Failed
If a chapter fails after max attempts:
1. Check the chapter output: `.tmp/exam_generation/chapter_{N}/approved_questions_final.json`
2. Review validation logs: `.tmp/exam_generation/chapter_{N}/attempt_{N}_ai_validated/`
3. Regenerate manually:
   ```bash
   python execution/generate_chapter_questions_claude.py --chapter N --required X
   ```

### Low Approval Rate
If approval rate is low (<50%):
- Check validation criteria in `prompts/mcq_validation_prompt.txt`
- Review rejected questions: `.tmp/exam_generation/chapter_{N}/attempt_{N}_ai_validated/ai_rejected_questions.json`
- The feedback loop should improve quality on retries

### Cost Concerns
- Monitor costs in checkpoint file
- Expected: ~$0.03-0.05 per question
- Full exam: ~$3-5 total
- Use `--max-attempts` to limit retries if needed

## Best Practices

1. **Monitor Progress**: Run `check_exam_status_claude.py` regularly
2. **Let it Run**: The workflow is designed to run unattended
3. **Resume if Needed**: If interrupted, just run the command again
4. **Check Failed Chapters**: Review failed chapters and regenerate if needed
5. **Review Costs**: Check checkpoint file for cost breakdown

## Technical Details

### Models Used
- **Content Analysis**: Claude Haiku 4.5 (cost-efficient)
- **Stage 1 (Core Questions)**: Claude Opus 4.5 (highest quality)
- **Stage 2+3 (Distractors + Explanations)**: Claude Sonnet 4.5 (combined, efficient)
- **Validation**: Claude Haiku 4.5 (cost-efficient)

### Optimizations
1. **Content Analysis Caching**: Reused across retries (100% savings)
2. **Combined Stage 2+3**: Single API call (50% reduction)
3. **Exact Generation**: No buffer, generates exactly what's needed
4. **Feedback Loops**: Rejected questions improve next attempts
5. **Chunk Selection**: 5 chunks per batch for better context

### Cost Breakdown (per question)
- Content Analysis: $0.009 (first attempt only)
- Stage 1 (Opus): ~$0.015-0.020
- Stage 2+3 (Sonnet): ~$0.008-0.012
- Validation (Haiku): ~$0.001-0.002
- **Total**: ~$0.027-0.048 per question
