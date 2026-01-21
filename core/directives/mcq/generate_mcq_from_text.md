# Generate Multiple Choice Questions from Text

## Goal
Generate high-quality multiple choice questions in French from uploaded PDF chapters or textbooks for Canadian regulatory finance exam preparation (NEGP - Normes d'exercice en gestion de patrimoine).

## Inputs
- PDF file containing chapter or textbook content
- Configuration file: `courses/{course}/config/mcq_generation_config.yaml` (or `core/config/mcq_generation_config.yaml` for shared config)
- Number of questions to generate (from config or CLI argument)
- Multi-stage prompt templates:
  - `prompts/stage1_core_question.txt` - Core question generation
  - `prompts/stage2_distractors.txt` - Distractor generation
  - `prompts/stage3_explanations.txt` - Explanation generation

## Process

1. **Extract Text from PDF**
   - Run: `execution/extract_pdf_text.py --input <pdf_path> --output .tmp/extracted_text/<filename>.txt`
   - Handles various PDF formats
   - Outputs clean, structured text

2. **Chunk Text (if needed)**
   - Run: `execution/chunk_text.py --input .tmp/extracted_text/<filename>.txt --output .tmp/chunks/`
   - Splits long documents into manageable chunks
   - Preserves context and structure

3. **Content Analysis for Question Types (Step 0)**
   - Automatic: Integrated into `multistage_pipeline.py` (runs after chunks loaded)
   - Standalone: `execution/analyze_content_types.py --input .tmp/chunks/ --output .tmp/content_analysis/`
   - **AI-Based Analysis** (primary method):
     - Uses OpenAI API to semantically analyze content
     - Understands context and nuance, not just keywords
     - Scores each of 8 question types (definition, calculation, regulation, scenario, etc.)
     - Recommends appropriate types based on content style and complexity
     - Single API call for all chunks (efficient)
   - **Pattern Matching** (fallback):
     - Used if AI fails or API unavailable
     - Keyword and content indicator matching
   - Outputs guidance for Stage 1 to create variety beyond just scenarios
   - See `directives/content_analysis_question_types.md` for details

4. **Multi-Stage Question Generation Pipeline**
   - Run: `execution/multistage_pipeline.py --input .tmp/chunks/ --count <N> --output .tmp/pipeline/`
   - **Stage 1: Core Question Draft** - Generate question + correct answer only
   - **Stage 2: Distractor Generation** - Create 3 high-quality distractors (parallel processing)
   - **Stage 3: Explanation Enhancement** - Write pedagogical explanations (parallel processing)
   - Uses OpenAI API with stage-specific prompt templates
   - Ensures coverage across all text chunks
   - Outputs assembled questions: `.tmp/pipeline/stage3_assembled_questions.json`

5. **Format Normalization (Stage 4)**
   - Run: `execution/stage4_normalize.py --input .tmp/pipeline/stage3_assembled_questions.json --output .tmp/normalized/`
   - Equalizes option lengths for consistency
   - Randomizes correct answer positions (A, B, C, D) to avoid anti-patterns
   - Ensures balanced answer distribution
   - Outputs: `.tmp/normalized/normalized_questions.json`

6. **Quality Control - Rule-Based**
   - Run: `execution/validate_mcq_rules.py --input .tmp/normalized/normalized_questions.json --output .tmp/rule_validated_v2/`
   - Validates formatting, structure, basic requirements
   - Fast, deterministic checks
   - Outputs: `.tmp/rule_validated_v2/rule_validated_questions.json`

7. **Quality Control - AI-Based**
   - Run: `execution/validate_mcq_ai.py --input .tmp/rule_validated_v2/rule_validated_questions.json --output .tmp/ai_validated_v2/`
   - Validates content quality, difficulty, distractor quality
   - Only processes questions that passed rule-based checks
   - Outputs:
     - Approved: `.tmp/ai_validated_v2/ai_validated_questions.json`
     - Rejected: `.tmp/ai_validated_v2/ai_rejected_questions.json` (with detailed feedback)

8. **Regenerate Rejected Questions with Feedback**
   - Failed questions are logged with rejection reasons and detailed feedback
   - Run: `execution/regenerate_rejected_batch.py --rejected .tmp/ai_validated_v2/ai_rejected_questions.json --text .tmp/chunks --output .tmp/improved/`
   - Regenerated questions address specific issues identified in feedback:
     - Distractor quality improvements
     - Difficulty adjustments
     - Anti-pattern corrections
     - Content accuracy fixes
   - Correct answer positions are randomized to avoid anti-patterns (not always A)
   - Regenerated questions go through validation again (rule-based, then AI-based)
   - Approved regenerated questions are merged with original approved questions
   - Questions that fail after regeneration are saved to `output/needs_review/` for manual review

9. **Export Final Output**
   - Run: `execution/export_questions.py --input .tmp/ai_validated_v2/ai_validated_questions.json --output output/`
   - Exports approved questions in requested format (JSON, CSV, Markdown)
   - Saves questions needing review to `output/needs_review/md/` as Markdown only (for manual review and editing)
   - After review, use `execution/approve_reviewed_questions.py` to convert approved MD files to JSON/CSV

## Outputs
- Approved questions: `output/questions_approved_<chapter>_<batch>.<format>`
  - CSV format matches tutor-quiz format with settings row and question/answer rows
  - Chapter name can be specified for CSV settings row
- Questions needing review: `output/needs_review/md/questions_needs_review_<chapter>_<batch>.md` (Markdown only)
  - After manual review and editing, use `execution/approve_reviewed_questions.py` to convert to JSON/CSV
- Quality control report: `output/qc_report.json` (if generated)

## Language Requirements
- **All generated content must be in French**
- Questions, options, and explanations must be in French
- Validation prompts are in French
- Canadian regulatory context (NEGP standards)

## Tools/Scripts
- `execution/extract_pdf_text.py` - PDF text extraction
- `execution/chunk_text.py` - Text chunking
- `execution/analyze_content_types.py` - Content analysis for question type recommendations (AI-based with pattern matching fallback)
- `execution/multistage_pipeline.py` - Multi-stage question generation (Stages 1-3, includes content analysis)
- `execution/stage4_normalize.py` - Format normalization (Stage 4)
- `execution/validate_mcq_rules.py` - Rule-based validation
- `execution/validate_mcq_ai.py` - AI-based validation
- `execution/regenerate_rejected_batch.py` - Regenerate rejected questions with feedback-based improvements
- `execution/export_questions.py` - Export final output
- `execution/approve_reviewed_questions.py` - Convert reviewed MD files to JSON/CSV and move to output folders
- `execution/analyze_coverage.py` - Analyze question coverage across chunks (optional)

## Edge Cases
- **Short chapters**: If text is too short, generate fewer questions or use entire document
- **Technical terms**: Preserve financial/regulatory terminology accurately
- **Tables/Figures**: Extract text from tables, note missing figures in questions
- **API rate limits**: Implement exponential backoff, batch requests
- **Empty extractions**: Handle OCR failures, corrupted PDFs
- **Duplicate questions**: Check for semantic similarity, not just exact matches
- **Insufficient content**: Warn user if document is too short for requested question count

## Quality Standards
- Each question must have exactly 4 options (A, B, C, D)
- One clearly correct answer
- Three plausible distractors
- Clear, unambiguous question text
- Appropriate difficulty level for Canadian regulatory finance exam (NEGP)
- Explanations for correct answers
- No duplicate questions in final output
- **All content must be in French**
- Use appropriate Canadian financial terminology (REER, CELI, SCHL, ACVM, AMF, etc.)
- **Correct answers must be distributed across A, B, C, D** (not all A) - normalization ensures this

## Configuration
- See `courses/{course}/config/mcq_generation_config.yaml` for:
  - Batch size for generation
  - Retry limits
  - Quality thresholds
  - API settings
  - Coverage and optimization settings

## Notes
- All intermediate files go to `.tmp/` directory
- Final deliverables go to `output/` directory
- Rejected questions are valuable for system improvement - always save them
- The multi-stage approach has higher acceptance rates due to decomposed generation
- Regeneration uses detailed feedback from AI validation to improve question quality
