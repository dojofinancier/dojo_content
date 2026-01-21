# Lock File Mechanism

## Overview

The `generate_articles.py` script implements a lock file mechanism to prevent multiple instances from running simultaneously. This prevents:
- Duplicate API calls (wasted costs)
- Race conditions in file writes
- Unpredictable behavior

## How It Works

1. **Before starting**: Script checks for a lock file (`.generate_articles_{course}.lock`)
2. **If lock exists**: 
   - Checks if the process in the lock file is still running (using `psutil`)
   - If running: Exits with clear error message
   - If not running: Removes stale lock and continues
3. **Creates lock**: On start, creates lock file with:
   - Process ID (PID)
   - Timestamp
   - Course name
4. **Removes lock**: On exit (normal or error), lock file is automatically removed via `atexit`

## Lock File Location

Lock files are stored in the output directory:
```
courses/{course}/output/seo_articles/.generate_articles_{course}.lock
```

## Manual Lock Removal

If a lock file exists but you're sure no instance is running:

**PowerShell:**
```powershell
Remove-Item "courses/ccvm_2/output/seo_articles/.generate_articles_ccvm_2.lock"
```

**Or check for running processes first:**
```powershell
Get-Process python* | Where-Object {$_.Id -eq <PID>}
```

## Requirements

- `psutil` package (optional but recommended for better lock checking)
  - Install: `pip install psutil`
  - If not available, script will still work but with limited lock verification

## Error Messages

If you try to run the script while another instance is running, you'll see:
```
======================================================================
ERROR: Script is already running!
======================================================================
Another instance is already running!
  Process ID: 12345
  Course: ccvm_2
  Started: 2026-01-13 21:30:45
  Runtime: 0:45:12
  Lock file: courses/ccvm_2/output/seo_articles/.generate_articles_ccvm_2.lock

To stop it, run: Stop-Process -Id 12345 -Force

Exiting to prevent duplicate API calls and costs.
```

## Implementation Pattern

This pattern should be used for any script that:
- Makes API calls (costs money)
- Writes to files (risk of corruption)
- Takes a long time to run

See `AGENTS.md` for the general pattern to implement in other scripts.
