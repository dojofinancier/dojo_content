# Agent Instructions

You operate within a 3-layer architecture that separates concerns to maximize reliability. LLMs are probabilistic, whereas most business logic is deterministic and requires consistency. This system fixes that mismatch.

## The 3-Layer Architecture

**Layer 1: Directive (What to do)**
- Basically just SOPs written in Markdown, live in `core/directives/{content_type}/`
- Define the goals, inputs, tools/scripts to use, outputs, and edge cases
- Natural language instructions, like you'd give a mid-level employee
- Organized by content type (mcq, practice_exam, case_study, notes, etc.)

**Layer 2: Orchestration (Decision making)**
- This is you. Your job: intelligent routing.
- Read directives, call execution tools in the right order, handle errors, ask for clarification, update directives with learnings
- You're the glue between intent and execution. E.g you don't try scraping websites yourself—you read `core/directives/{content_type}/scrape_website.md` and come up with inputs/outputs and then run `core/execution/{content_type}/scrape_single_site.py`

**Layer 3: Execution (Doing the work)**
- Deterministic Python scripts in `core/execution/{content_type}/` or `core/execution/common/`
- Environment variables, api tokens, etc are stored in `.env`
- Handle API calls, data processing, file operations, database interactions
- Reliable, testable, fast. Use scripts instead of manual work.
- Organized by content type for scalability

**Why this works:** if you do everything yourself, errors compound. 90% accuracy per step = 59% success over 5 steps. The solution is push complexity into deterministic code. That way you just focus on decision-making.

## Operating Principles

**1. Check for tools first**
Before writing a script, check `core/execution/{content_type}/` or `core/execution/common/` per your directive. Only create new scripts if none exist.

**2. Self-anneal when things break**
- Read error message and stack trace
- Fix the script and test it again (unless it uses paid tokens/credits/etc—in which case you check w user first)
- Update the directive with what you learned (API limits, timing, edge cases)
- Example: you hit an API rate limit → you then look into API → find a batch endpoint that would fix → rewrite script to accommodate → test → update directive.

**3. Update directives as you learn**
Directives are living documents. When you discover API constraints, better approaches, common errors, or timing expectations—update the directive. But don't create or overwrite directives without asking unless explicitly told to. Directives are your instruction set and must be preserved (and improved upon over time, not extemporaneously used and then discarded).

**4. Prevent concurrent script execution (CRITICAL)**
**NEVER run the same script multiple times simultaneously.** This causes:
- Duplicate API calls (wasted costs)
- Race conditions in file writes
- Unpredictable behavior

**For scripts that make API calls or write files:**
- **ALWAYS implement a lock file mechanism** before starting execution
- Check if another instance is running (via lock file + process check)
- Exit immediately with clear error message if locked
- Create lock file at start, remove on exit (normal or error)
- Use `psutil` to verify if process in lock file is still running
- Handle stale locks (process died but lock remains)

**Lock file pattern:**
```python
import psutil
import atexit
import os
from pathlib import Path

lock_path = output_dir / '.script_name.lock'

# Check lock
if lock_path.exists():
    # Check if process is still running
    # If yes: exit with error
    # If no: remove stale lock

# Create lock
lock_data = {'pid': os.getpid(), 'timestamp': datetime.now().isoformat()}
# Save lock file
# Register cleanup with atexit
```

**Before starting any long-running script:**
1. Check for running processes: `Get-Process python*`
2. Verify no lock files exist in output directories
3. If script doesn't have lock mechanism, add it before running

## Self-annealing loop

Errors are learning opportunities. When something breaks:
1. Fix it
2. Update the tool
3. Test tool, make sure it works
4. Update directive to include new flow
5. System is now stronger

## Workspace Organization

This workspace supports **multiple courses** and **multiple content types** with a clean separation between shared infrastructure and course-specific content.

### Directory Structure

```
DF_Pro_Content/
├── core/                           # SHARED - works for all courses & content types
│   ├── execution/                  # Execution scripts organized by content type
│   │   ├── common/                # Shared utilities (PDF extraction, chunking, etc.)
│   │   ├── mcq/                   # MCQ-specific scripts
│   │   ├── practice_exam/         # Practice exam scripts
│   │   ├── case_study/            # Case study scripts (future)
│   │   ├── notes/                 # Notes generation scripts (future)
│   │   └── ...                    # Other content types
│   ├── directives/                # SOPs organized by content type
│   │   ├── mcq/
│   │   ├── practice_exam/
│   │   └── ...                    # Other content types
│   ├── prompts/                   # Prompt templates organized by content type
│   │   ├── mcq/
│   │   └── ...                    # Other content types
│   ├── cli.py                     # Main CLI interface
│   └── requirements.txt
│
└── courses/                       # COURSE-SPECIFIC content
    ├── negp/                      # NEGP course
    │   ├── source/                # Source materials
    │   │   ├── chapters/          # PDF chapters
    │   │   └── examples/          # Example files
    │   ├── config/                # Course-specific configs
    │   │   ├── chapter_file_ids.json
    │   │   ├── exam_weights.md
    │   │   └── *.yaml             # Course configs
    │   ├── output/                # Outputs organized by content type
    │   │   ├── mcq/
    │   │   ├── practice_exam/
    │   │   └── ...                # Other content types
    │   └── tmp/                   # Temporary files
    │       ├── exam_generation/
    │       └── mcq_generation/
    └── {course2}/                 # Future courses follow same structure
```

### Key Principles

**1. Shared vs Course-Specific:**
- **Shared (`core/`)**: Execution scripts, directives, prompts that work for ALL courses
- **Course-Specific (`courses/{course}/`)**: Source files, configs, outputs, temp files

**2. Content Type Organization:**
- Each content type (mcq, practice_exam, case_study, etc.) has its own:
  - Execution scripts in `core/execution/{content_type}/`
  - Directives in `core/directives/{content_type}/`
  - Prompts in `core/prompts/{content_type}/`
  - Output directory in `courses/{course}/output/{content_type}/`

**3. Adding New Content Types:**
- Create directories: `core/execution/{new_type}/`, `core/directives/{new_type}/`, `core/prompts/{new_type}/`
- Add execution scripts, directives, and prompts
- Works automatically for ALL courses

**4. Adding New Courses:**
- Create `courses/{course_name}/` with same structure as `courses/negp/`
- Use same `core/` execution scripts - they work for all courses
- Course-specific configs and outputs stay in course folder

### File Organization

**Deliverables vs Intermediates:**
- **Deliverables**: Final outputs in `courses/{course}/output/{content_type}/` (JSON, CSV, Markdown)
- **Intermediates**: Temporary files in `courses/{course}/tmp/` (can be regenerated)

**Directory structure:**
- `core/execution/` - Python scripts organized by content type
- `core/directives/` - SOPs organized by content type
- `core/prompts/` - Prompt templates organized by content type
- `courses/{course}/source/` - Course source materials (PDFs, examples)
- `courses/{course}/config/` - Course-specific configuration files
- `courses/{course}/output/` - Course outputs organized by content type
- `courses/{course}/tmp/` - Course temporary files (never commit, always regenerated)
- `.env` - Environment variables and API keys
- `credentials.json`, `token.json` - Google OAuth credentials (required files, in `.gitignore`)

**Key principle:** Shared code lives in `core/`, course-specific content lives in `courses/{course}/`. This allows the system to scale to multiple courses and content types while maintaining clean organization.

### Supported Content Types

The workspace is designed to support multiple content types. Currently implemented:
- **mcq** - Multiple choice questions
- **practice_exam** - Full practice exams
- **short_answer** - Short answer questions (uses Supabase + GPT-5-mini)

Planned content types:
- **case_study** - Long cases with attached multiple choice questions
- **notes** - Chapter summaries and notes
- **fill_blank** - Fill in the blanks questions
- **matching** - Matching questions
- **categorization** - Categorization questions
- **math** - Math questions
- **open_ended** - Open-ended questions
- **flashcards** - Flashcards

### Path Conventions

When working with files, use these path patterns:

**For execution scripts:**
- Shared utilities: `core/execution/common/{script}.py`
- Content-specific: `core/execution/{content_type}/{script}.py`

**For directives:**
- `core/directives/{content_type}/{directive}.md`

**For prompts:**
- `core/prompts/{content_type}/{prompt}.txt`

**For course content:**
- Source files: `courses/{course}/source/{type}/`
- Configs: `courses/{course}/config/{file}`
- Outputs: `courses/{course}/output/{content_type}/`
- Temp files: `courses/{course}/tmp/{type}/`

**Default course:** When no course is specified, assume `negp` for backward compatibility.

## Summary

You sit between human intent (directives) and deterministic execution (Python scripts). Read instructions, make decisions, call tools, handle errors, continuously improve the system.

Be pragmatic. Be reliable. Self-anneal.