# Model and Lock File Updates

## Summary

All PrimaryStore scripts have been updated to:
1. **Use `gpt-5-mini` by default** instead of deprecated GPT-4 models
2. **Validate models** before making API calls
3. **Prevent concurrent execution** using lock files

## Changes Made

### 1. New Utility Module: `utils.py`

Created `core/execution/primary_store/utils.py` with:
- **Model validation**: `validate_model()`, `check_model_before_api_call()`
- **Lock file management**: `LockFile` class for preventing concurrent execution
- **Default model**: `gpt-5-mini` (replaces all GPT-4 variants)

### 2. Model Configuration

**Default Model**: `gpt-5-mini`

**Allowed Models**:
- `gpt-5-mini` (default)
- `gpt-5` (full version)
- `text-embedding-3-small` (for embeddings)
- `text-embedding-3-large` (for embeddings)

**Deprecated Models** (will raise error):
- `gpt-4`, `gpt-4o`, `gpt-4-turbo`, `gpt-4o-mini`, `gpt-3.5-turbo`

### 3. Updated Scripts

All scripts now:
- Import utilities from `utils.py`
- Check for lock files before execution
- Validate models before API calls
- Use `gpt-5-mini` by default

#### `parse_syllabus.py`
- ✅ Changed from `gpt-4o` → `gpt-5-mini`
- ✅ Added model validation
- ✅ Added lock file checking

#### `generate_queries.py`
- ✅ Changed from `gpt-4o-mini` → `gpt-5-mini`
- ✅ Added model validation
- ✅ Added lock file checking

#### `discover_sources.py`
- ✅ Added lock file checking
- (Uses Perplexity API, no OpenAI model)

#### `embed_chunks.py`
- ✅ Added lock file checking
- (Uses `text-embedding-3-small` for embeddings - allowed)

#### `compute_coverage.py`
- ✅ Added lock file checking
- (Uses `text-embedding-3-small` for embeddings - allowed)

#### `track_costs.py`
- ✅ Updated pricing logic to handle `gpt-5-mini` and `gpt-5`
- ✅ Falls back to GPT-4o-mini pricing for GPT-5-mini (update when pricing available)

## Lock File Behavior

### Lock File Location
Lock files are stored in: `courses/erci/tmp/primary_store/.{script_name}.lock`

### Lock File Features
- **Automatic cleanup**: Lock files are removed on script exit (via `atexit`)
- **Stale lock detection**: Locks older than 1 hour are considered stale and removed
- **Lock info**: Each lock file contains PID, start time, and script name

### Example Lock File
```
Script: parse_syllabus
PID: 12345
Started: 2026-01-19T15:30:00.123456
Lock timeout: 3600s
```

## Model Validation

### Before Every API Call
Scripts now call `check_model_before_api_call()` which:
1. Validates the model is not deprecated
2. Normalizes to default if needed
3. Prints a warning if using non-default model
4. Raises error if model is deprecated

### Example Output
```
[parse_syllabus] INFO: Using model 'gpt-5-mini'
```

If deprecated model is used:
```
[parse_syllabus] ERROR: Model 'gpt-4o' is deprecated. Use 'gpt-5-mini' instead.
```

## Cost Tracking Updates

`track_costs.py` now handles:
- `gpt-5-mini`: Uses GPT-4o-mini pricing (placeholder until GPT-5 pricing available)
- `gpt-5`: Uses GPT-4o pricing (placeholder until GPT-5 pricing available)
- All deprecated models: Still tracked but will raise validation error before use

## Migration Notes

### For Existing Scripts
If you have custom scripts that call OpenAI API:
1. Import from `utils.py`:
   ```python
   from core.execution.primary_store.utils import check_model_before_api_call
   ```
2. Validate model before API call:
   ```python
   model = check_model_before_api_call("gpt-5-mini", "your_script_name")
   ```
3. Add lock file checking:
   ```python
   from core.execution.primary_store.utils import LockFile, get_lock_path
   
   lock_path = get_lock_path("your_script_name", output_dir)
   lock = LockFile(lock_path, "your_script_name")
   if not lock.acquire():
       sys.exit(1)
   try:
       # Your code here
   finally:
       lock.release()
   ```

## Testing

To test the changes:
1. Run a script normally - should use `gpt-5-mini`
2. Try running the same script twice simultaneously - second should fail with lock error
3. Check lock files are created in `tmp/primary_store/`
4. Verify model validation messages in output

## Future Updates

When GPT-5 pricing is available:
1. Update `track_costs.py` with actual GPT-5 pricing constants
2. Update `utils.py` if model names change
3. Update this document with new pricing
