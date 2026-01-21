# DF Pro Content Generation System

A 3-layer architecture system for generating high-quality exam preparation content using AI, with integrated quality control and multi-stage generation pipelines. Supports multiple courses and content types.

## 📖 Workflow Documentation

**👉 For detailed, up-to-date workflow documentation, see the content-specific guides:**

- **MCQ Generation**: [`core/directives/mcq/WORKFLOW.md`](core/directives/mcq/WORKFLOW.md) - Complete MCQ generation workflow
- **Practice Exam Generation**: [`core/directives/practice_exam/WORKFLOW.md`](core/directives/practice_exam/WORKFLOW.md) - Complete practice exam workflow
- **Short Answer Generation**: [`core/directives/short_answer/WORKFLOW.md`](core/directives/short_answer/WORKFLOW.md) - Complete short answer question workflow

These documents contain the exact current implementation, including:
- Complete workflow steps
- Current architecture decisions
- Usage instructions
- Troubleshooting guides
- File structure
- Known issues and limitations

## Architecture

This system follows a 3-layer architecture:

- **Layer 1: Directives** (`core/directives/{content_type}/`) - SOPs that define processes
- **Layer 2: Orchestration** (`core/cli.py`) - Decision-making and workflow coordination
- **Layer 3: Execution** (`core/execution/{content_type}/`) - Deterministic Python scripts

See [`AGENTS.md`](AGENTS.md) for detailed architecture documentation.

## Workspace Organization

This workspace supports **multiple courses** and **multiple content types** with a clean separation between shared infrastructure and course-specific content.

```
DF_Pro_Content/
├── core/                           # SHARED - works for all courses & content types
│   ├── execution/                  # Execution scripts organized by content type
│   ├── directives/                 # SOPs organized by content type
│   ├── prompts/                    # Prompt templates organized by content type
│   └── cli.py                      # Main CLI interface
│
└── courses/                        # COURSE-SPECIFIC content
    └── negp/                       # NEGP course
        ├── source/                 # Source materials
        ├── config/                 # Course-specific configs
        ├── output/                 # Outputs organized by content type
        └── tmp/                    # Temporary files
```

See [`AGENTS.md`](AGENTS.md) for complete workspace organization details.

## Setup

1. **Install dependencies:**
   ```bash
   pip install -r core/requirements.txt
   ```

2. **Configure environment:**
   - Create `.env` file in the root directory
   - Add your API keys:
     ```
     OPENAI_API_KEY=your_openai_key_here
     ANTHROPIC_API_KEY=your_anthropic_key_here
     SUPABASE_URL=https://your-project.supabase.co
     SUPABASE_KEY=your_service_role_key_here
     ```
   - **Note**: Supabase is required for short answer generation (free tier available)

3. **Verify structure:**
   - Check that `core/` directory exists with execution scripts
   - Check that `courses/{course}/` directory exists for your course
   - Verify config files in `courses/{course}/config/`

## Quick Start

### Generate Multiple Choice Questions

```bash
python cli.py generate-mcq --input courses/negp/source/chapters/chapter.pdf --count 50
```

### Generate Practice Exam

```bash
python cli.py generate-practice-exam --weights-file courses/negp/config/exam_weights.md
```

### Generate Short Answer Questions

**One-time setup** (index content in Supabase):
```bash
python core/execution/short_answer/setup_supabase_index.py --course {course_name}
```

**Generate questions**:
```bash
python core/execution/short_answer/generate_module_questions.py --module {N} --required {count} --course {course_name}
```

Example:
```bash
python core/execution/short_answer/generate_module_questions.py --module 1 --required 10 --course negp
```

### Check Practice Exam Status

```bash
python core/execution/practice_exam/check_exam_status_claude.py
```

## Supported Content Types

Currently implemented:
- **mcq** - Multiple choice questions
- **practice_exam** - Full practice exams
- **short_answer** - Short answer questions (uses Supabase + GPT-5-mini)

Planned content types:
- case_study, notes, fill_blank, matching, categorization, math, open_ended, flashcards

## Configuration

- `courses/{course}/config/mcq_generation_config.yaml` - Generation settings (course-specific)
- `courses/{course}/config/quality_control_config.yaml` - Quality control settings
- `courses/{course}/config/exam_weights.md` - Practice exam chapter weights

## Directives

Directives are organized by content type in `core/directives/{content_type}/`:

- **MCQ**: `core/directives/mcq/` - MCQ generation, quality control, question types
- **Practice Exam**: `core/directives/practice_exam/` - Practice exam generation
- **Short Answer**: `core/directives/short_answer/` - Short answer generation, quality control

## Output Structure

Outputs are organized by course and content type:

- `courses/{course}/output/mcq/` - MCQ outputs (JSON, CSV, Markdown)
- `courses/{course}/output/practice_exam/` - Practice exam outputs
- `courses/{course}/output/short_answer/` - Short answer outputs (CSV format)

## Extensibility

The architecture supports adding new content types and courses:

- **New Content Type**: Create directories in `core/execution/{type}/`, `core/directives/{type}/`, `core/prompts/{type}/`
- **New Course**: Create `courses/{course_name}/` with same structure as existing courses

## Notes

- All intermediate files are stored in `courses/{course}/tmp/` and can be regenerated
- Final deliverables are in `courses/{course}/output/`
- The system self-anneals by learning from rejections and updating processes
- See content-specific workflow docs for detailed usage instructions
