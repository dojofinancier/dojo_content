# Lock File Implementation Status

## Current State

### ✅ Implemented (High Priority Scripts)
- **`core/execution/seo_articles/generate_articles.py`** - Full lock file implementation
- **`core/execution/deep_dive/generate_deep_dive_batch.py`** - Lock file added
- **`core/execution/short_answer/generate_short_answer_batch.py`** - Lock file added
- **`core/execution/fill_in_blank/generate_fill_in_blank_batch.py`** - Lock file added
- **`core/execution/mcq/multistage_pipeline.py`** - Lock file added
- **`core/execution/mcq/multistage_pipeline_files.py`** - Lock file added
- **`core/execution/mcq/multistage_pipeline_assistants.py`** - Lock file added
- **`core/execution/case_study/generate_case_narrative.py`** - Lock file added

### ✅ Reusable Utility Created
- **`core/execution/common/lock_file.py`** - Reusable `LockFile` class that can be imported by any script

### ⚠️ Not Yet Implemented (But Should Be)

These scripts make API calls and should have lock file protection:

#### Medium Priority (Validation/Regeneration)
1. `core/execution/mcq/validate_mcq_ai.py` - MCQ validation
2. `core/execution/deep_dive/validate_deep_dive_ai.py` - Deep dive validation
3. `core/execution/short_answer/validate_short_answer_ai.py` - Short answer validation
4. `core/execution/fill_in_blank/validate_fill_in_blank_ai.py` - Fill-in-blank validation
5. `core/execution/mcq/regenerate_rejected_batch.py` - Regeneration scripts
6. `core/execution/deep_dive/regenerate_deep_dive.py` - Regeneration scripts
7. `core/execution/short_answer/regenerate_short_answer.py` - Regeneration scripts
8. `core/execution/fill_in_blank/regenerate_fill_in_blank.py` - Regeneration scripts

#### Medium Priority (Validation/Regeneration)
8. `core/execution/mcq/validate_mcq_ai.py` - MCQ validation
9. `core/execution/deep_dive/validate_deep_dive_ai.py` - Deep dive validation
10. `core/execution/short_answer/validate_short_answer_ai.py` - Short answer validation
11. `core/execution/fill_in_blank/validate_fill_in_blank_ai.py` - Fill-in-blank validation
12. `core/execution/mcq/regenerate_rejected_batch.py` - Regeneration scripts
13. `core/execution/deep_dive/regenerate_deep_dive.py` - Regeneration scripts
14. `core/execution/short_answer/regenerate_short_answer.py` - Regeneration scripts
15. `core/execution/fill_in_blank/regenerate_fill_in_blank.py` - Regeneration scripts

#### Lower Priority (Utility Scripts)
16. `core/execution/common/detect_chapter_file_ids.py` - File ID detection
17. `core/execution/practice_exam/generate_practice_exam.py` - Practice exam generation

## How to Add Lock File to a Script

### Option 1: Using the Reusable Utility (Recommended)

```python
import sys
from pathlib import Path
from core.execution.common.lock_file import LockFile

def main():
    # ... setup code ...
    
    # Create lock file
    output_dir = Path('output')
    lock = LockFile(
        lock_path=output_dir / '.script_name.lock',
        script_name='my_script',
        context={'course': 'ccvm_2', 'module': 5}  # Optional context
    )
    
    if not lock.acquire():
        print("\n" + "=" * 70)
        print("ERROR: Script is already running!")
        print("=" * 70)
        print(lock.error_message)
        print("\nExiting to prevent duplicate API calls and costs.")
        return 1
    
    print(f"Lock file created: {lock.lock_path}")
    
    # ... rest of script ...
    
    # Lock is automatically released on exit via atexit
    return 0

if __name__ == '__main__':
    try:
        exit_code = main()
        sys.exit(exit_code if exit_code is not None else 0)
    except KeyboardInterrupt:
        print("\n\nInterrupted by user. Cleaning up...")
        sys.exit(1)
    except Exception as e:
        print(f"\n\nFatal error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
```

### Option 2: Using Context Manager

```python
from core.execution.common.lock_file import LockFile

def main():
    output_dir = Path('output')
    
    try:
        with LockFile(
            lock_path=output_dir / '.script_name.lock',
            script_name='my_script'
        ):
            # ... do work ...
            pass
    except RuntimeError as e:
        print(f"Could not acquire lock: {e}")
        return 1
    
    return 0
```

## Lock File Location Convention

Lock files should be stored in the output directory for the script:
- `courses/{course}/output/{content_type}/.{script_name}.lock`
- Example: `courses/ccvm_2/output/seo_articles/.generate_articles_ccvm_2.lock`

## Benefits

1. **Prevents duplicate API calls** - Saves money
2. **Prevents race conditions** - Avoids file corruption
3. **Clear error messages** - Shows which process is running
4. **Automatic cleanup** - Lock removed on exit (normal or error)
5. **Stale lock handling** - Removes locks from dead processes

## Rule in AGENTS.md

The persistent rule in `AGENTS.md` states:
> **For scripts that make API calls or write files:**
> - **ALWAYS implement a lock file mechanism** before starting execution

This means any new script or when modifying existing scripts, lock files should be added.
