# Workspace Organization Proposal

## Recommendation: Single Workspace with Course-Based Organization

**Why single workspace?**
- Shared execution scripts (Layer 3) work across all content types
- Shared infrastructure (CLI, directives, utilities)
- Easier to maintain and update common code
- Better for version control and collaboration
- Course-specific configs and prompts can coexist

## Proposed Structure

```
DF_Pro_Content/                          # Root workspace
│
├── core/                                # Shared infrastructure (Layer 1-3)
│   ├── directives/                      # SOPs for all content types
│   │   ├── mcq/
│   │   │   ├── generate_mcq_from_text.md
│   │   │   ├── quality_control_mcq.md
│   │   │   └── ...
│   │   ├── practice_exam/
│   │   │   └── generate_practice_exam.md
│   │   ├── case_study/
│   │   │   └── generate_case_study.md
│   │   ├── notes/
│   │   │   └── generate_notes.md
│   │   ├── short_answer/
│   │   │   └── generate_short_answer.md
│   │   ├── fill_blank/
│   │   │   └── generate_fill_blank.md
│   │   ├── matching/
│   │   │   └── generate_matching.md
│   │   ├── categorization/
│   │   │   └── generate_categorization.md
│   │   ├── math/
│   │   │   └── generate_math.md
│   │   ├── open_ended/
│   │   │   └── generate_open_ended.md
│   │   └── flashcards/
│   │       └── generate_flashcards.md
│   │
│   ├── execution/                       # Shared execution scripts
│   │   ├── common/                       # Shared utilities
│   │   │   ├── extract_pdf_text.py
│   │   │   ├── chunk_text.py
│   │   │   ├── normalize_format.py
│   │   │   └── export_content.py
│   │   ├── mcq/                         # MCQ-specific scripts
│   │   │   ├── generate_mcq.py
│   │   │   ├── multistage_pipeline.py
│   │   │   ├── multistage_pipeline_claude.py
│   │   │   ├── validate_mcq_rules.py
│   │   │   └── validate_mcq_ai.py
│   │   ├── practice_exam/
│   │   │   ├── generate_practice_exam.py
│   │   │   ├── generate_practice_exam_claude.py
│   │   │   ├── collect_exam_questions.py
│   │   │   └── check_exam_status_claude.py
│   │   ├── case_study/
│   │   │   ├── generate_case_study.py
│   │   │   └── validate_case_study.py
│   │   ├── notes/
│   │   │   └── generate_notes.py
│   │   ├── short_answer/
│   │   │   └── generate_short_answer.py
│   │   ├── fill_blank/
│   │   │   └── generate_fill_blank.py
│   │   ├── matching/
│   │   │   └── generate_matching.py
│   │   ├── categorization/
│   │   │   └── generate_categorization.py
│   │   ├── math/
│   │   │   └── generate_math.py
│   │   ├── open_ended/
│   │   │   └── generate_open_ended.py
│   │   └── flashcards/
│   │       └── generate_flashcards.py
│   │
│   ├── prompts/                         # Shared prompt templates
│   │   ├── mcq/
│   │   │   ├── stage1_core_question.txt
│   │   │   ├── stage2_3_combined.txt
│   │   │   └── mcq_validation_prompt.txt
│   │   ├── case_study/
│   │   │   └── case_study_prompt.txt
│   │   ├── notes/
│   │   │   └── notes_generation_prompt.txt
│   │   └── ... (other content types)
│   │
│   ├── cli.py                           # Main CLI (supports all content types)
│   ├── requirements.txt
│   └── README.md
│
├── courses/                             # Course-specific content
│   ├── negp/                            # NEGP course
│   │   ├── source/                      # Source materials
│   │   │   ├── chapters/                # PDF chapters
│   │   │   │   ├── NEGP volume 1-Ch 1.pdf
│   │   │   │   └── ...
│   │   │   └── examples/                # Example files
│   │   │       └── tutor-quiz-*.csv
│   │   │
│   │   ├── config/                      # Course-specific configs
│   │   │   ├── chapter_file_ids.json
│   │   │   ├── exam_weights.md
│   │   │   ├── mcq_config.yaml
│   │   │   └── quality_control_config.yaml
│   │   │
│   │   ├── prompts/                    # Course-specific prompt overrides
│   │   │   └── (optional overrides)
│   │   │
│   │   ├── output/                      # Course outputs
│   │   │   ├── mcq/
│   │   │   │   ├── json/
│   │   │   │   ├── csv/
│   │   │   │   └── md/
│   │   │   ├── practice_exam/
│   │   │   │   ├── json/
│   │   │   │   ├── csv/
│   │   │   │   └── md/
│   │   │   ├── case_study/
│   │   │   ├── notes/
│   │   │   ├── short_answer/
│   │   │   ├── fill_blank/
│   │   │   ├── matching/
│   │   │   ├── categorization/
│   │   │   ├── math/
│   │   │   ├── open_ended/
│   │   │   └── flashcards/
│   │   │
│   │   └── .tmp/                        # Course-specific temp files
│   │       ├── exam_generation/
│   │       ├── mcq_generation/
│   │       └── ...
│   │
│   ├── course2/                         # Another course
│   │   └── (same structure)
│   │
│   └── course3/                         # Another course
│       └── (same structure)
│
└── archive/                             # Archived/old workflows
    └── old_workflow/
```

## Migration Plan

### Phase 1: Create New Structure (Non-Destructive)
1. Create `core/` directory
2. Create `courses/negp/` directory
3. Move shared code to `core/`
4. Move course-specific content to `courses/negp/`
5. Update imports and paths

### Phase 2: Update Scripts
1. Update all scripts to use new paths
2. Add course parameter to CLI
3. Update config loading to be course-aware

### Phase 3: Test & Validate
1. Test with existing NEGP workflow
2. Ensure all paths work
3. Update documentation

## CLI Usage Examples

### With Course Parameter
```bash
# Generate MCQ for NEGP course
python cli.py generate-mcq --course negp --input courses/negp/source/chapters/ch1.pdf --count 50

# Generate practice exam for NEGP
python cli.py generate-practice-exam --course negp

# Generate case study for NEGP
python cli.py generate-case-study --course negp --chapter 5

# Generate notes for NEGP
python cli.py generate-notes --course negp --chapter 3

# Generate flashcards for NEGP
python cli.py generate-flashcards --course negp --chapter 1
```

### Default Course (Backward Compatible)
```bash
# If --course not specified, use default (configurable)
python cli.py generate-mcq --input path/to/chapter.pdf --count 50
```

## Benefits of This Structure

### 1. Scalability
- Easy to add new courses (just create new folder)
- Easy to add new content types (add to core/execution/)
- Shared code means updates benefit all courses

### 2. Organization
- Clear separation: shared vs course-specific
- Content types organized within courses
- Easy to find course-specific configs

### 3. Maintainability
- Shared infrastructure in one place
- Course-specific overrides when needed
- Version control friendly

### 4. Flexibility
- Can have course-specific prompt overrides
- Course-specific configs
- Shared execution scripts work for all

## Alternative: Separate Workspaces

**If you prefer separate workspaces:**
```
Desktop/
├── DF_Pro_Content_NEGP/          # NEGP course only
├── DF_Pro_Content_Course2/       # Course 2
└── DF_Pro_Content_Shared/        # Shared code (git submodule?)
```

**Pros:**
- Complete isolation
- Independent version control
- No path conflicts

**Cons:**
- Code duplication
- Harder to maintain shared updates
- More complex setup
- Harder to share improvements

## Recommendation

**Use single workspace with course-based organization** because:
1. You'll have many shared utilities (PDF extraction, chunking, validation)
2. Content types share similar patterns (generation → validation → export)
3. Easier to maintain and improve shared code
4. Better for collaboration and version control
5. Can still have course-specific configs and overrides

## Implementation Priority

1. **High Priority**: Create `courses/negp/` and move NEGP-specific content
2. **Medium Priority**: Reorganize `core/` structure
3. **Low Priority**: Add course parameter to CLI (can use default for now)

Would you like me to:
1. Create a migration script to reorganize your current workspace?
2. Update the CLI to support course parameter?
3. Create the new directory structure?
