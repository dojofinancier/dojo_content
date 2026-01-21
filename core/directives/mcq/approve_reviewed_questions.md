# Approve Reviewed Questions

## Goal
Convert manually reviewed and approved Markdown question files to JSON and CSV formats, and move them to the appropriate output folders.

## Inputs
- Markdown file(s) in `output/needs_review/md/` that have been reviewed and edited
- Chapter name (for CSV settings row)

## Process

1. **Parse Markdown File**
   - Run: `execution/approve_reviewed_questions.py --input <md_file> --output output/`
   - Parses questions from Markdown format
   - Extracts: question text, options (A-D), correct answer, explanation
   - Validates that all required fields are present

2. **Convert to JSON and CSV**
   - Generates JSON file: `output/json/questions_approved_<chapter>_<batch>.json`
   - Generates CSV file: `output/csv/questions_approved_<chapter>_<batch>.csv`
   - CSV format matches tutor-quiz format with settings row

3. **Archive Original MD File**
   - Moves original MD file to: `output/needs_review/archive/`
   - Or deletes it if `--no-archive` flag is used

## Outputs
- Approved questions in JSON: `output/json/questions_approved_<chapter>_<batch>.json`
- Approved questions in CSV: `output/csv/questions_approved_<chapter>_<batch>.csv`
- Archived MD file: `output/needs_review/archive/questions_needs_review_<chapter>_<batch>.md`

## Usage

### Single File
```bash
python cli.py approve-questions --input output/needs_review/md/questions_needs_review_2_1.md
```

### All Files in Directory
```bash
python cli.py approve-questions --input output/needs_review/md/ --all
```

### Without Archiving (Delete MD Files)
```bash
python cli.py approve-questions --input output/needs_review/md/questions_needs_review_2_1.md --no-archive
```

## Markdown Format Expected

The script expects Markdown files in this format:

```markdown
## Question 1 (ID: q_0001)

Question text here

**A.** Option A text
**B.** Option B text
**C.** Option C text
**D.** Option D text

**Correct Answer:** B

**Explanation:** Explanation text here

---
```

## Edge Cases
- **Missing fields**: Questions with missing required fields are skipped
- **Invalid format**: Files that don't match expected format are reported as errors
- **Batch numbering**: Automatically determines next batch number for approved questions
- **Chapter extraction**: Extracts chapter number from filename or chapter name

## Notes
- Only MD files should be in `needs_review/md/` - JSON and CSV are not needed there
- The script preserves question IDs from the original generation
- Archived files can be recovered if needed
- The script validates that all 4 options (A-D) are present before approving

