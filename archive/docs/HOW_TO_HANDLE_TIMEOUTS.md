# How to Handle Timeouts During Practice Exam Generation

## Problem
Practice exam generation is a long-running process (can take hours for 100 questions across 24 chapters). If the process times out or is interrupted, you don't want to start from scratch.

## Solution: Automatic Resume

The workflow now includes **automatic checkpoint and resume functionality**:

### How It Works

1. **Checkpoint File**: Progress is saved to `.tmp/exam_generation/generation_checkpoint.json` after each chapter completes

2. **Automatic Skip**: When you run the command again, it automatically:
   - Checks which chapters already have enough approved questions
   - Skips completed chapters
   - Continues with incomplete chapters

3. **No Data Loss**: All generated questions are saved in `.tmp/exam_generation/chapter_{N}/approved_questions_final.json`

## Usage

### Normal Usage (Auto-Resume)
```bash
# Just run the command - it will resume automatically if interrupted
python cli.py generate-practice-exam
```

If it times out, simply run the same command again. It will:
- Skip chapters 1-5 (if they're complete)
- Continue with chapter 6, 7, etc.
- Pick up exactly where it left off

### Check Status Anytime
```bash
# See which chapters are complete, in progress, or failed
python execution/check_exam_status.py
```

### Generate Specific Chapters
```bash
# Generate a single chapter (useful for testing or fixing specific chapters)
python cli.py generate-chapter --chapter 6

# Or with explicit file_id
python cli.py generate-chapter --chapter 6 --file-id file-abc123 --required 4
```

### Force Fresh Start
```bash
# Don't resume - start from scratch (regenerates all chapters)
python cli.py generate-practice-exam --no-resume

# Don't skip completed chapters (regenerates even if complete)
python cli.py generate-practice-exam --no-skip
```

## Workflow Example

**Scenario**: Process times out after completing chapters 1-10

1. **Check status**:
   ```bash
   python execution/check_exam_status.py
   ```
   Output shows: Chapters 1-10 complete, 11-24 not started

2. **Resume generation**:
   ```bash
   python cli.py generate-practice-exam
   ```
   The workflow will:
   - Skip chapters 1-10 (already complete)
   - Start generating chapter 11
   - Continue until all chapters are done

3. **If a specific chapter fails**, generate it individually:
   ```bash
   python cli.py generate-chapter --chapter 15
   ```

4. **Once all chapters are complete**, the workflow will automatically:
   - Collect questions from all chapters
   - Shuffle them
   - Export to `exam/` folder

## File Structure

```
.tmp/exam_generation/
├── generation_checkpoint.json          # Tracks completed chapters
├── chapter_1/
│   └── approved_questions_final.json  # Completed questions
├── chapter_2/
│   └── approved_questions_final.json
└── ...
```

## Tips

1. **Run in background** (if on Linux/Mac):
   ```bash
   nohup python cli.py generate-practice-exam > exam_generation.log 2>&1 &
   ```

2. **Monitor progress**:
   ```bash
   # Watch the log file
   tail -f exam_generation.log
   
   # Or check status periodically
   watch -n 60 python execution/check_exam_status.py
   ```

3. **If a chapter keeps failing**, you can:
   - Check the error logs in `.tmp/exam_generation/chapter_{N}/`
   - Generate that chapter individually to see detailed errors
   - Adjust `--max-attempts` or `--batch-size` for that chapter

4. **Partial completion is OK**: If a chapter has some approved questions but not enough, the workflow will continue generating until it reaches the required count.

## Troubleshooting

**Q: Process timed out, will I lose progress?**  
A: No! All approved questions are saved. Just run the command again.

**Q: How do I know which chapters are done?**  
A: Run `python execution/check_exam_status.py`

**Q: Can I generate chapters in parallel?**  
A: Yes! You can run multiple `generate-chapter` commands in separate terminals for different chapters.

**Q: What if I want to regenerate a specific chapter?**  
A: Delete `.tmp/exam_generation/chapter_{N}/approved_questions_final.json` and run again, or use `--no-skip` flag.
