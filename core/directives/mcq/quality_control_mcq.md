# Quality Control for Multiple Choice Questions

## Goal
Validate generated multiple choice questions (in French) using both rule-based and AI-based checks. Reject questions that fail quality standards and provide feedback for regeneration. Ensure questions are appropriate for Canadian regulatory finance exams (NEGP).

## Inputs
- Generated questions from `execution/generate_mcq_batch.py`
- Configuration: `courses/{course}/config/quality_control_config.yaml` (or `core/config/quality_control_config.yaml` for shared config)
- Validation prompt: `prompts/mcq_validation_prompt.txt`

## Two-Stage Validation Process

### Stage 1: Rule-Based Validation (Fast, Deterministic)

**Script:** `execution/validate_mcq_rules.py`

**Checks:**
1. **Format Validation**
   - Exactly 4 options (A, B, C, D)
   - Correct answer exists in options
   - Question text is present and non-empty
   - Each option is non-empty

2. **Structure Validation**
   - Question text length: 20-300 characters
   - Option length: 5-200 characters each
   - Explanation present (if required by config)

3. **Basic Sanity Checks**
   - No duplicate options
   - Correct answer is actually one of the options
   - Question ends with proper punctuation

4. **Content Checks**
   - No placeholder text (e.g., "[INSERT TEXT HERE]")
   - No obvious errors (e.g., "Option A: Option A")
   - Proper formatting (no extra whitespace, line breaks)

**Output:**
- Pass: Question proceeds to AI validation
- Fail: Question is rejected with specific reason code
- Rejection reasons logged: `format_error`, `structure_error`, `sanity_error`, `content_error`

### Stage 2: AI-Based Validation (Thorough, Probabilistic)

**Script:** `execution/validate_mcq_ai.py`

**Only processes questions that passed Stage 1** (cost optimization)

**Checks:**
1. **Content & Syllabus Alignment**
   - Question is explicitly mapped to chapter/source material
   - Uses terminology from the source text
   - No content outside the scope of the chapter
   - Content is in French

2. **Difficulty Calibration (Exam-Level, Not Trivia)**
   - Tests judgment, not just recall
   - Requires interpretation, application, or multi-step reasoning
   - Not solvable by spotting a keyword
   - Time-pressure realistic (≈ 60–90 seconds per MCQ)
   - Includes embedded conditions, trade-offs, exceptions, or multiple constraints

3. **Cognitive Skill Targeting**
   - Avoids overproduction of "definition questions"
   - Tests application, analysis, evaluation, or calculation
   - Mix of qualitative + quantitative reasoning
   - Forces elimination logic (process of exclusion)
   - Answer cannot be guessed without full reasoning

4. **Distractor Quality**
   - Each distractor is factually correct in another context
   - Based on common candidate errors
   - Not absurd or obviously wrong
   - Not grammatically inconsistent
   - Not longer/shorter than others in a noticeable way
   - High-quality distractors: correct rule applied to wrong scenario, right calculation with wrong assumption, correct concept but wrong threshold/timing/party

5. **Numerical & Computational Accuracy (Critical for Finance)**
   - All numbers necessary to solve are provided
   - No rounding ambiguity unless specified
   - Calculator assumptions consistent with exam policy
   - No hidden assumptions
   - Units clear (%, annual, nominal, effective, pre-tax, after-tax)
   - Wrong answers reflect real calculation mistakes, not random numbers

6. **Scenario Realism & Professional Context**
   - Uses realistic client profiles, institutions, timelines
   - No unrealistic behavior or impossible situations
   - Includes incomplete or imperfect information (like real life)

7. **Anti-Pattern Detection (Scored, No Automatic Rejection)**
   - Two answers differ only by wording → Lower score
   - Absolute words ("always", "never") used incorrectly → Lower score
   - Correct answer is notably longer than others → Lower score if difference is significant
   - Pattern repetition (e.g., B is correct too often) → Lower score
   - Note: Minor length differences or subtle patterns should not automatically reject valid questions

8. **Explanation Quality**
   - Explains why correct answer is correct
   - Explains why each distractor is wrong
   - No circular explanations
   - No appeal to authority ("because the rule says so")

9. **Clarity and Readability**
   - Question is clear and unambiguous
   - Professional and appropriate wording
   - No confusing elements

**Output:**
- Pass: Question is approved for final output
- Fail: Question is rejected with detailed feedback
- Feedback includes specific areas of failure for regeneration

## Rejection Handling

### Immediate Actions
1. Log rejection with:
   - Question ID
   - Rejection reason/code
   - Detailed feedback (for AI rejections)
   - Timestamp

2. Save to rejected queue: `.tmp/rejected_questions/<batch_id>.json`

### Retry Logic
1. Check retry count (from config, default: 3)
2. If retry count < limit:
   - Run: `execution/regenerate_question.py --question <failed_question> --reason <rejection_reason>`
   - Regenerated question goes through validation again
3. If retry count >= limit:
   - Move to permanently rejected: `output/questions_rejected.json`
   - Include all rejection attempts and reasons

## Quality Metrics

Track and report:
- Pass rate by stage (rule-based vs AI-based)
- Common rejection reasons
- Average retry count
- Final approval rate
- Quality score distribution

## Configuration

See `courses/{course}/config/quality_control_config.yaml` for:
- Validation thresholds
- Retry limits
- Quality score weights
- Rejection reason mappings

## Tools/Scripts
- `execution/validate_mcq_rules.py` - Rule-based validation
- `execution/validate_mcq_ai.py` - AI-based validation
- `execution/regenerate_question.py` - Regenerate with feedback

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

