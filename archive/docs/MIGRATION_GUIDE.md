# Migration Guide: Reorganizing Workspace

## Quick Start: Minimal Changes Approach

If you want to start simple and migrate gradually, here's a minimal-change approach:

### Step 1: Create Course Structure (5 minutes)

```bash
# Create course directories
mkdir -p courses/negp/{source/chapters,source/examples,config,output,tmp}

# Move course-specific content
mv negp_chapters courses/negp/source/chapters/
mv negp_example_quiz courses/negp/source/examples/
mv config/chapter_file_ids.json courses/negp/config/
mv exam_weights.md courses/negp/config/
```

### Step 2: Organize Output by Content Type (10 minutes)

```bash
# Create content-type output directories
mkdir -p courses/negp/output/{mcq,practice_exam,case_study,notes,short_answer,fill_blank,matching,categorization,math,open_ended,flashcards}

# Move existing outputs
mv output courses/negp/output/mcq/
mv exam courses/negp/output/practice_exam/
```

### Step 3: Update Config Paths (15 minutes)

Update scripts to look for configs in `courses/{course}/config/` instead of `config/`.

### Step 4: Update CLI (Optional, can do later)

Add `--course` parameter with default value `negp` for backward compatibility.

## Simplified Structure (Recommended for Start)

```
DF_Pro_Content/
├── core/                           # Shared code (keep as-is for now)
│   ├── execution/                  # All execution scripts
│   ├── directives/                 # All directives
│   ├── prompts/                    # All prompts
│   └── cli.py
│
├── courses/
│   └── negp/                      # NEGP course
│       ├── source/                 # Source materials
│       ├── config/                 # Course configs
│       ├── output/                 # All outputs organized by type
│       └── tmp/                    # Temp files
│
└── archive/                        # Keep as-is
```

## Content Type Organization Within Course

```
courses/negp/output/
├── mcq/
│   ├── json/
│   ├── csv/
│   └── md/
├── practice_exam/
│   ├── json/
│   ├── csv/
│   └── md/
├── case_study/
│   ├── json/
│   └── md/
├── notes/
│   └── md/
├── short_answer/
│   └── json/
├── fill_blank/
│   └── json/
├── matching/
│   └── json/
├── categorization/
│   └── json/
├── math/
│   └── json/
├── open_ended/
│   └── json/
└── flashcards/
    └── json/
```

## Migration Script

I can create a Python script to:
1. Create new directory structure
2. Move files to new locations
3. Update import paths in scripts
4. Create symlinks for backward compatibility (optional)

Would you like me to create this migration script?

## Decision Matrix

| Factor | Single Workspace | Separate Workspaces |
|--------|------------------|---------------------|
| Code sharing | ✅ Easy | ❌ Hard (submodules) |
| Maintenance | ✅ Update once | ❌ Update each |
| Isolation | ⚠️ Need discipline | ✅ Complete |
| Setup complexity | ✅ Simple | ❌ More complex |
| Version control | ✅ Single repo | ⚠️ Multiple repos |
| **Recommendation** | ✅ **Better** | ❌ More work |

## Next Steps

1. **Review the proposal** - Does the structure make sense?
2. **Choose approach** - Single workspace (recommended) or separate?
3. **Start migration** - I can help create migration script
4. **Test** - Ensure everything still works
5. **Document** - Update README with new structure
