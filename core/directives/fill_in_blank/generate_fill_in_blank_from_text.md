# Generate Fill-in-the-Blank Questions from Text

## Goal
Generate high-quality fill-in-the-blank questions in French from PDF modules for Canadian regulatory finance exam preparation (CCVM - Cours de certification en valeurs mobilières).

## Inputs
- PDF file containing module content from `courses/{course}/source/chapters/`
- Supabase vector store (indexed with pgvector) - **Uses same chunks table as short answer questions**
- Configuration file: `courses/{course}/config/fill_in_blank_generation_config.yaml` (optional)
- Number of questions to generate (from CLI argument)
- Prompt template: `core/prompts/fill_in_blank/generate_fill_in_blank.txt`

## Process

1. **Setup Supabase Index (One-Time)**
   - **Note**: Fill-in-blank questions use the **same Supabase chunks table** as short answer questions
   - If short answer questions are already set up, no additional setup needed
   - If not, run: `core/execution/short_answer/setup_supabase_index.py --course {course}`
   - Extracts PDFs from `courses/{course}/source/chapters/`
   - Chunks text using existing `chunk_text.py`
   - Generates embeddings using OpenAI `text-embedding-3-small` (1536 dims, indexed)
   - Stores in Supabase with pgvector extension
   - Creates IVFFlat vector index for fast semantic search
   - Caches embeddings locally to avoid re-generation

2. **Generate Fill-in-the-Blank Questions**
   - Run: `core/execution/fill_in_blank/generate_module_questions.py --module {N} --required {count} --course {course}`
   - **Main Orchestrator**: Handles retry logic, validation, regeneration, and CSV export
   - **Query Supabase**: Uses semantic search to retrieve relevant chunks for the module
   - **Single-Stage Generation**: Generate question text with blank (___) + correct answer in one API call
   - Uses GPT-5-mini (Chat Completions API)
   - Batch processing: Generate 5-10 questions per API call (configurable)
   - **Duplicate Prevention**: 
     - Prompt-level diversity instructions
     - Post-generation filtering (word overlap, content overlap, key phrase overlap)
   - **Cost Tracking**: Real-time token usage tracking across all stages
   - Outputs: `.tmp/fill_in_blank_generation/module_{N}/attempt_{attempt}_generated/generated_questions.json`

3. **Quality Control - Rule-Based**
   - Run: `core/execution/fill_in_blank/validate_fill_in_blank_rules.py`
   - Validates: Format (ActivityType, Module, Text, CorrectAnswer)
   - Checks: Required fields, text length, blank format (___), answer length, module reference, language
   - Fast, deterministic checks
   - Outputs: Rule-validated questions + rejected with reason codes

4. **Quality Control - AI-Based**
   - Run: `core/execution/fill_in_blank/validate_fill_in_blank_ai.py`
   - Validates: Content quality, relevance, accuracy, module reference, blank placement
   - Checks: Answer fits grammatically, blank is in logical position
   - Uses GPT-5-mini for validation
   - Only processes questions that passed rule-based checks
   - Outputs:
     - Approved: `ai_validated_questions.json`
     - Rejected: `ai_rejected_questions.json` (with detailed feedback)

5. **Regenerate Rejected Questions with Feedback**
   - Failed questions are logged with rejection reasons and detailed feedback
   - Run: `core/execution/fill_in_blank/regenerate_fill_in_blank.py`
   - **Query Supabase**: Uses semantic search to retrieve relevant chunks (FREE on free tier)
   - Regenerated questions address specific issues identified in feedback:
     - Content quality improvements
     - Answer accuracy fixes
     - Module reference corrections
     - Clarity improvements
     - Blank placement improvements
   - Regenerated questions go through validation again (rule-based, then AI-based)
   - Approved regenerated questions are merged with original approved questions
   - Questions that fail after regeneration are saved to `output/fill_in_blank/needs_review/` for manual review

6. **Export Final Output**
   - **Orchestrated by**: `core/execution/fill_in_blank/generate_module_questions.py`
   - Exports approved questions to CSV format automatically
   - Format: ActivityType, Module, Instructions, Text, CorrectAnswer
   - Saves to: `courses/{course}/output/fill_in_blank/fill_in_blank_module_{N}.csv`
   - Also saves final JSON with metadata: `.tmp/fill_in_blank_generation/module_{N}/approved_questions_final.json`

## Outputs
- **Approved questions**: `courses/{course}/output/fill_in_blank/fill_in_blank_module_{N}.csv`
- **Final metadata**: `.tmp/fill_in_blank_generation/module_{N}/approved_questions_final.json` (includes cost breakdown, usage stats)
- **Intermediate files**: `.tmp/fill_in_blank_generation/module_{N}/attempt_{attempt}_*/` (for debugging)

## Language Requirements
- **All generated content must be in French**
- Appropriate for Canadian regulatory finance exams (CCVM standards)

## Quality Standards
- Questions must be based on module content
- Answers must be factually correct
- Text must contain exactly one blank (___)
- Blank must be in a logical position
- Answer must fit grammatically in the blank
- Questions must be clear and self-contained (no references to "the text")
- Format must match CSV structure exactly

## Tools/Scripts
- `core/execution/short_answer/setup_supabase_index.py` - One-time Supabase setup (shared with short answer)
- `core/execution/fill_in_blank/generate_module_questions.py` - **Main orchestrator** (handles retry logic, validation, regeneration, CSV export)
- `core/execution/fill_in_blank/generate_fill_in_blank_batch.py` - Question generation with duplicate prevention
- `core/execution/fill_in_blank/validate_fill_in_blank_rules.py` - Rule-based validation
- `core/execution/fill_in_blank/validate_fill_in_blank_ai.py` - AI-based validation
- `core/execution/fill_in_blank/regenerate_fill_in_blank.py` - Regeneration with feedback
- `core/execution/fill_in_blank/cost_tracker.py` - Cost tracking utility

## Edge Cases
- **Supabase unavailable**: Log error, suggest checking connection
- **No chunks found**: Log warning, skip module
- **All questions rejected**: Alert user, suggest config adjustments
- **API failures**: Retry with exponential backoff
- **Multiple blanks in text**: Reject in rule-based validation (must be exactly one blank)

## Notes
- Supabase free tier: 500MB database (sufficient for ~180 modules)
- Queries are FREE on free tier (no per-query cost)
- Semantic search provides better quality than keyword matching
- Use Supabase for both initial generation and regeneration (consistent approach)
- **Leverages existing Supabase chunks** - no local chunking required
