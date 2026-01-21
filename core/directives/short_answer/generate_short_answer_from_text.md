# Generate Short Answer Questions from Text

## Goal
Generate high-quality short answer questions in French from PDF modules for Canadian regulatory finance exam preparation (CCVM - Cours de certification en valeurs mobilières).

## Inputs
- PDF file containing module content from `courses/{course}/source/chapters/`
- Supabase vector store (indexed with pgvector)
- Configuration file: `courses/{course}/config/short_answer_generation_config.yaml`
- Number of questions to generate (from CLI argument)
- Prompt template: `core/prompts/short_answer/generate_short_answer.txt`

## Process

1. **Setup Supabase Index (One-Time)**
   - Run: `core/execution/short_answer/setup_supabase_index.py --course {course}`
   - Extracts PDFs from `courses/{course}/source/chapters/`
   - Chunks text using existing `chunk_text.py`
   - Generates embeddings using OpenAI `text-embedding-3-small` (1536 dims, indexed)
   - Stores in Supabase with pgvector extension
   - Creates IVFFlat vector index for fast semantic search
   - Caches embeddings locally to avoid re-generation

2. **Generate Short Answer Questions**
   - Run: `core/execution/short_answer/generate_module_questions.py --module {N} --required {count} --course {course}`
   - **Main Orchestrator**: Handles retry logic, validation, regeneration, and CSV export
   - **Query Supabase**: Uses semantic search to retrieve relevant chunks for the module
   - **Single-Stage Generation**: Generate question + up to 3 correct answers in one API call
   - Uses GPT-5-mini (Chat Completions API)
   - Batch processing: Generate 5-10 questions per API call (configurable)
   - **Duplicate Prevention**: 
     - Prompt-level diversity instructions
     - Post-generation filtering (word overlap, content overlap, key phrase overlap)
   - **Cost Tracking**: Real-time token usage tracking across all stages
   - Outputs: `.tmp/short_answer_generation/module_{N}/attempt_{attempt}_generated/generated_questions.json`

3. **Quality Control - Rule-Based**
   - Run: `core/execution/short_answer/validate_short_answer_rules.py`
   - Validates: Format (ActivityType, Module, Question, CorrectAnswer1-3)
   - Checks: Required fields, answer lengths, module reference, language
   - Fast, deterministic checks
   - Outputs: Rule-validated questions + rejected with reason codes

4. **Quality Control - AI-Based**
   - Run: `core/execution/short_answer/validate_short_answer_ai.py`
   - Validates: Content quality, relevance, accuracy, module reference
   - Checks: Multiple acceptable answers are valid variations
   - Uses GPT-5-mini for validation
   - Only processes questions that passed rule-based checks
   - Outputs:
     - Approved: `ai_validated_questions.json`
     - Rejected: `ai_rejected_questions.json` (with detailed feedback)

5. **Regenerate Rejected Questions with Feedback**
   - Failed questions are logged with rejection reasons and detailed feedback
   - Run: `core/execution/short_answer/regenerate_short_answer.py`
   - **Query Supabase**: Uses semantic search to retrieve relevant chunks (FREE on free tier)
   - Regenerated questions address specific issues identified in feedback:
     - Content quality improvements
     - Answer accuracy fixes
     - Module reference corrections
     - Clarity improvements
   - Regenerated questions go through validation again (rule-based, then AI-based)
   - Approved regenerated questions are merged with original approved questions
   - Questions that fail after regeneration are saved to `output/short_answer/needs_review/` for manual review

6. **Export Final Output**
   - **Orchestrated by**: `core/execution/short_answer/generate_module_questions.py`
   - Exports approved questions to CSV format automatically
   - Format: ActivityType, Module, Instructions, Question, CorrectAnswer1, CorrectAnswer2, CorrectAnswer3
   - Saves to: `courses/{course}/output/short_answer/short_answer_module_{N}.csv`
   - Also saves final JSON with metadata: `.tmp/short_answer_generation/module_{N}/approved_questions_final.json`

## Outputs
- **Approved questions**: `courses/{course}/output/short_answer/short_answer_module_{N}.csv`
- **Final metadata**: `.tmp/short_answer_generation/module_{N}/approved_questions_final.json` (includes cost breakdown, usage stats)
- **Intermediate files**: `.tmp/short_answer_generation/module_{N}/attempt_{attempt}_*/` (for debugging)

## Language Requirements
- **All generated content must be in French**
- Appropriate for Canadian regulatory finance exams (CCVM standards)

## Quality Standards
- Questions must be based on module content
- Answers must be factually correct
- Multiple acceptable answers should be valid variations (not duplicates)
- Questions must be clear and self-contained (no references to "the text")
- Format must match CSV structure exactly

## Tools/Scripts
- `core/execution/short_answer/setup_supabase_index.py` - One-time Supabase setup
- `core/execution/short_answer/generate_module_questions.py` - **Main orchestrator** (handles retry logic, validation, regeneration, CSV export)
- `core/execution/short_answer/generate_short_answer_batch.py` - Question generation with duplicate prevention
- `core/execution/short_answer/validate_short_answer_rules.py` - Rule-based validation
- `core/execution/short_answer/validate_short_answer_ai.py` - AI-based validation
- `core/execution/short_answer/regenerate_short_answer.py` - Regeneration with feedback
- `core/execution/short_answer/cost_tracker.py` - Cost tracking utility

## Edge Cases
- **Supabase unavailable**: Log error, suggest checking connection
- **No chunks found**: Log warning, skip module
- **All questions rejected**: Alert user, suggest config adjustments
- **API failures**: Retry with exponential backoff

## Notes
- Supabase free tier: 500MB database (sufficient for ~180 modules)
- Queries are FREE on free tier (no per-query cost)
- Semantic search provides better quality than keyword matching
- Use Supabase for both initial generation and regeneration (consistent approach)
