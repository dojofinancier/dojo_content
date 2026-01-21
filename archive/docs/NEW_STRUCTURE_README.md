# New Workspace Structure

## Migration Complete! ✅

Your workspace has been reorganized to support multiple courses and content types.

## New Structure

```
DF_Pro_Content/
├── core/                           # SHARED - works for all courses
│   ├── execution/
│   │   ├── common/                 # Shared utilities
│   │   ├── mcq/                    # MCQ-specific scripts
│   │   └── practice_exam/          # Practice exam scripts
│   ├── directives/
│   │   ├── mcq/
│   │   └── practice_exam/
│   ├── prompts/
│   │   └── mcq/
│   ├── cli.py                      # Main CLI
│   └── requirements.txt
│
└── courses/                        # COURSE-SPECIFIC
    └── negp/                       # NEGP course
        ├── source/
        │   ├── chapters/           # PDF chapters
        │   └── examples/           # Example files
        ├── config/                 # Course configs
        ├── output/                 # Organized by content type
        │   ├── mcq/
        │   └── practice_exam/
        └── tmp/                    # Temp files
```

## What Changed

### ✅ Files Moved
- **Execution scripts**: Organized by content type (mcq, practice_exam, common)
- **Directives**: Organized by content type
- **Prompts**: Organized by content type
- **NEGP content**: Moved to `courses/negp/`
- **Outputs**: Moved to `courses/negp/output/` organized by type

### ✅ Backward Compatibility
- `cli.py` at root redirects to `core/cli.py`
- `requirements.txt` at root redirects to `core/requirements.txt`
- Old paths still work (via wrappers)

## Next Steps

### 1. Update Import Paths
Run the import updater:
```bash
python update_imports.py
```

This will update Python import statements to work with the new structure.

### 2. Update Script Paths
Some scripts reference paths like:
- `"execution/script.py"` → `"core/execution/mcq/script.py"`
- `"prompts/prompt.txt"` → `"core/prompts/mcq/prompt.txt"`
- `"config/file.json"` → `"courses/negp/config/file.json"`

The import updater will handle most of these automatically.

### 3. Test Your Workflows
Test that your existing workflows still work:
```bash
# Test MCQ generation
python cli.py generate-mcq --input courses/negp/source/chapters/ch1.pdf --count 10

# Test practice exam
python core/execution/practice_exam/generate_practice_exam_claude.py --weights-file courses/negp/config/exam_weights.md
```

### 4. Update Path References
You may need to manually update:
- Hard-coded paths in scripts
- Config file paths
- Output directory paths

## Using the New Structure

### For NEGP Course
All NEGP-specific content is now in `courses/negp/`:
- Source files: `courses/negp/source/chapters/`
- Configs: `courses/negp/config/`
- Outputs: `courses/negp/output/{content_type}/`

### For New Courses
To add a new course:
1. Create `courses/{course_name}/` directory
2. Copy structure from `courses/negp/`
3. Add course-specific configs
4. Use same core execution scripts!

### For New Content Types
To add a new content type (e.g., flashcards):
1. Create `core/execution/flashcards/` directory
2. Add execution scripts
3. Create `core/directives/flashcards/` for SOPs
4. Create `core/prompts/flashcards/` for prompts
5. Add output directory: `courses/{course}/output/flashcards/`

## Benefits

✅ **Scalable**: Easy to add courses and content types
✅ **Organized**: Clear separation of shared vs course-specific
✅ **Maintainable**: Shared code in one place
✅ **Flexible**: Course-specific overrides when needed

## Migration Log

See `migration_log.json` for detailed migration log.

## Questions?

- Check `WORKSPACE_ORGANIZATION_PROPOSAL.md` for detailed structure
- Check `MIGRATION_GUIDE.md` for migration details
- Check `ORGANIZATION_SUMMARY.md` for quick reference
