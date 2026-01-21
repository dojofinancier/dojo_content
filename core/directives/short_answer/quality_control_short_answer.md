# Quality Control for Short Answer Questions

## Goal
Validate generated short answer questions (in French) using both rule-based and AI-based checks. Reject questions that fail quality standards and provide feedback for regeneration. Ensure questions are appropriate for Canadian regulatory finance exams (CCVM).

## Inputs
- Generated questions from `core/execution/short_answer/generate_short_answer_batch.py`
- Validation prompt: `core/prompts/short_answer/validate_short_answer.txt`
- **Orchestrated by**: `core/execution/short_answer/generate_module_questions.py` (handles retry logic and regeneration)

## Two-Stage Validation Process

### Stage 1: Rule-Based Validation (Fast, Deterministic)

**Script:** `core/execution/short_answer/validate_short_answer_rules.py`

**Checks:**
1. **Format Validation**
   - ActivityType = "SHORT_ANSWER"
   - Module format: "Module X" (where X is a number)
   - Question text is present and non-empty
   - At least one CorrectAnswer provided

2. **Structure Validation**
   - Question text length: 20-500 characters
   - Answer length: 1-200 characters each (short answer format)
   - Question ends with proper punctuation (?, ., !)
   - Module number matches expected module

3. **Basic Sanity Checks**
   - No duplicate answers (case-insensitive)
   - No placeholder text (e.g., "[INSERT TEXT HERE]")
   - No obvious errors
   - Proper formatting (no extra whitespace)

4. **Content Checks**
   - No text source references (e.g., "selon le texte")
   - Instructions field is not a placeholder (if present)
   - Module reference is correct format

**Output:**
- Pass: Question proceeds to AI validation
- Fail: Question is rejected with specific reason code
- Rejection reasons logged: `format_error`, `structure_error`, `sanity_error`, `content_error`

### Stage 2: AI-Based Validation (Thorough, Probabilistic)

**Script:** `core/execution/short_answer/validate_short_answer_ai.py`

**Only processes questions that passed Stage 1** (cost optimization)

**Cost Tracking**: Tracks token usage for GPT-5-mini validation calls

**Checks:**
1. **Content & Module Alignment**
   - Question is explicitly mapped to module content
   - Uses terminology from the source text
   - No content outside the scope of the module
   - Content is in French
   - Module reference is accurate

2. **Content Quality**
   - Question is clear and precise
   - Tests real understanding (not just memorization)
   - Appropriate for regulatory finance exam
   - Question is self-contained (no references to text source)

3. **Answer Accuracy**
   - CorrectAnswer1 is factually correct
   - CorrectAnswer2-3 are valid variations (not duplicates)
   - Answers are appropriate for short answer format
   - Answers are concise (1-200 characters)

4. **Answer Variations**
   - If multiple answers provided, they are valid variations
   - Variations reflect different acceptable formulations
   - Answers are not duplicates (same meaning, different words)

5. **Clarity and Readability**
   - Question is clear and unambiguous
   - Professional and appropriate wording
   - No confusing elements
   - No references to text source

**Scoring**:
Each question receives scores (0.0-1.0) for:
- `content_alignment`: Alignment with module content
- `content_quality`: Overall quality of question
- `answer_accuracy`: Accuracy of answers
- `answer_variations`: Quality of answer variations
- `clarity`: Clarity and readability
- `format_structure`: Format compliance
- `overall`: Weighted average

**Threshold**: Questions with `overall` score >= 0.7 are approved

**Output:**
- Pass: Question is approved for final output (with scores)
- Fail: Question is rejected with detailed feedback
- Feedback includes specific areas of failure for regeneration

## Rejection Handling

### Immediate Actions
1. Log rejection with:
   - Question ID
   - Rejection reason/code
   - Detailed feedback (for AI rejections)
   - Timestamp

2. Save to rejected queue: `.tmp/short_answer_generation/module_{N}/attempt_{attempt}_ai_validated/ai_rejected_questions.json`

### Retry Logic
**Orchestrated by**: `core/execution/short_answer/generate_module_questions.py`

1. **Accumulate Rejections**: Collect all rejected questions with feedback from previous attempts
2. **Check Target**: If approved count < required, proceed to regeneration
3. **Regenerate**:
   - Run: `core/execution/short_answer/regenerate_short_answer.py`
   - Uses Supabase semantic search (FREE on free tier - better quality than keyword matching)
   - Includes detailed feedback from AI validation
   - Regenerated questions go through validation again (rule-based, then AI-based)
4. **Merge**: Approved regenerated questions are merged with original approved questions
5. **Final Check**: If still below target after regeneration, questions are saved for manual review

## Quality Metrics

Track and report:
- Pass rate by stage (rule-based vs AI-based)
- Common rejection reasons
- Average retry count
- Final approval rate
- Quality score distribution
- **Cost tracking**: Token usage and costs for validation calls

## Cost Tracking

**Script**: `core/execution/short_answer/cost_tracker.py`

**Tracking**:
- GPT-5-mini input tokens (validation prompts)
- GPT-5-mini output tokens (validation responses)
- Costs accumulated across all validation calls

**Output**: Cost breakdown included in final JSON output and displayed in summary

## Tools/Scripts
- `core/execution/short_answer/generate_module_questions.py` - **Main orchestrator** (handles retry logic, validation, regeneration)
- `core/execution/short_answer/validate_short_answer_rules.py` - Rule-based validation
- `core/execution/short_answer/validate_short_answer_ai.py` - AI-based validation (with cost tracking)
- `core/execution/short_answer/regenerate_short_answer.py` - Regenerate with feedback (uses Supabase semantic search)
- `core/execution/short_answer/cost_tracker.py` - Cost tracking utility

## Edge Cases
- **API failures**: Retry with exponential backoff, log failures
- **Ambiguous feedback**: Use default regeneration strategy
- **All questions rejected**: Alert user, suggest config adjustments
- **Timeout issues**: Set appropriate timeouts, handle gracefully

## Learning and Improvement
- Track rejection patterns
- Update validation criteria based on results
- Refine prompts based on common failures
- Update this directive with learnings
