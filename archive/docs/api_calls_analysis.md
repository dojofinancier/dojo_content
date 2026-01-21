# OpenAI API Calls in Multi-Stage Workflow

## Overview
This document identifies all steps in the multi-stage workflow that require OpenAI API calls, including the number of calls per question and total calls for a typical generation run.

## API Call Steps

### Step 0: Content Analysis for Question Types
**Script:** `execution/multistage_pipeline.py` (inline) or `execution/analyze_content_types.py` (standalone)

**API Calls:**
- **1 call per chapter** (not per question)
- Analyzes all chunks together in a single API call
- **Fallback:** Pattern matching (no API call) if AI fails or unavailable

**Purpose:** Determine appropriate question types (definition, calculation, regulation, scenario, etc.) based on content analysis

**Model:** Same as pipeline (default: gpt-5-mini)

**Temperature:** 0.3 (consistent analysis)

---

### Step 1: Core Question Generation (Stage 1)
**Script:** `execution/multistage_pipeline.py` → `stage1_generate_core()`

**API Calls:**
- **1 call per batch** (not per question)
- Default batch size: 3 questions per batch
- For 10 questions: ~4 API calls (10 ÷ 3 = 3.33 → 4 batches)

**Purpose:** Generate question text + correct answer only (no distractors yet)

**Model:** Configurable (default: gpt-5-mini)

**Temperature:** 0.7

**Example:** 
- 10 questions = 4 batches = 4 API calls
- 50 questions = 17 batches = 17 API calls

---

### Step 2: Distractor Generation (Stage 2)
**Script:** `execution/multistage_pipeline.py` → `stage2_generate_distractors()`

**API Calls:**
- **1 call per question** (parallel processing)
- For 10 questions: 10 API calls
- For 50 questions: 50 API calls

**Purpose:** Generate 3 high-quality distractors for each question

**Model:** Same as Stage 1

**Temperature:** 0.6

**Parallelization:** Yes (default: 3 workers, configurable)

---

### Step 3: Explanation Enhancement (Stage 3)
**Script:** `execution/multistage_pipeline.py` → `stage3_generate_explanation()`

**API Calls:**
- **1 call per question** (parallel processing)
- For 10 questions: 10 API calls
- For 50 questions: 50 API calls

**Purpose:** Generate pedagogical explanations for complete questions

**Model:** Same as Stage 1

**Temperature:** 0.5

**Parallelization:** Yes (default: 3 workers, configurable)

---

### Step 7: AI-Based Validation
**Script:** `execution/validate_mcq_ai.py`

**API Calls:**
- **1 call per question** (parallel processing)
- Only validates questions that passed rule-based validation
- For 10 questions (assuming all pass rule validation): 10 API calls
- For 50 questions: 50 API calls

**Purpose:** Validate content quality, difficulty, distractor quality, appropriateness

**Model:** Configurable (default: gpt-5-mini)

**Temperature:** 0.3 (or omitted for gpt-5-mini)

**Parallelization:** Yes (default: 3 workers, configurable)

---

### Step 8: Regenerate Rejected Questions
**Script:** `execution/regenerate_rejected_batch.py`

**API Calls:**
- **1 call per rejected question**
- Only runs if questions were rejected in AI validation
- Uses feedback from validation to improve questions
- For example, if 5 out of 50 questions are rejected: 5 API calls

**Purpose:** Regenerate questions with improvements based on rejection feedback

**Model:** Configurable (default: gpt-5-mini)

**Temperature:** 0.7

**Parallelization:** Yes (default: 3 workers, configurable)

**Note:** Regenerated questions go through validation again (Steps 6-7), which adds more API calls:
- Rule-based validation: No API calls
- AI validation: 1 call per regenerated question

---

## Total API Calls Summary

### For 10 Questions (Typical Small Batch)

| Step | API Calls | Notes |
|------|-----------|-------|
| Step 0: Content Analysis | 1 | Per chapter (not per question) |
| Step 1: Core Questions | 4 | ~4 batches (10 ÷ 3) |
| Step 2: Distractors | 10 | 1 per question |
| Step 3: Explanations | 10 | 1 per question |
| Step 7: AI Validation | 10 | 1 per question |
| Step 8: Regeneration | ~2-3 | If 20-30% rejected |
| Step 7 (re-validation) | ~2-3 | Re-validate regenerated |
| **TOTAL** | **~39-41** | For 10 questions |

### For 50 Questions (Typical Large Batch)

| Step | API Calls | Notes |
|------|-----------|-------|
| Step 0: Content Analysis | 1 | Per chapter (not per question) |
| Step 1: Core Questions | 17 | ~17 batches (50 ÷ 3) |
| Step 2: Distractors | 50 | 1 per question |
| Step 3: Explanations | 50 | 1 per question |
| Step 7: AI Validation | 50 | 1 per question |
| Step 8: Regeneration | ~10-15 | If 20-30% rejected |
| Step 7 (re-validation) | ~10-15 | Re-validate regenerated |
| **TOTAL** | **~188-198** | For 50 questions |

---

## Steps WITHOUT API Calls

These steps are deterministic and do not require API calls:

1. **Step 1: Extract Text from PDF** - `execution/extract_pdf_text.py`
2. **Step 2: Chunk Text** - `execution/chunk_text.py`
3. **Step 5: Format Normalization (Stage 4)** - `execution/stage4_normalize.py`
4. **Step 6: Rule-Based Validation** - `execution/validate_mcq_rules.py`
5. **Step 9: Export Final Output** - `execution/export_questions.py`
6. **Approve Reviewed Questions** - `execution/approve_reviewed_questions.py`

---

## Optimization Opportunities

1. **Batch Size:** Adjust Stage 1 batch size to reduce API calls (fewer batches = fewer calls)
2. **Parallelization:** Increase workers for Stages 2, 3, and validation (faster, same total calls)
3. **Content Analysis:** Only 1 call per chapter regardless of question count (very efficient)
4. **Regeneration:** Only runs if questions are rejected (variable cost)

---

## Cost Estimation

**Assumptions:**
- Model: gpt-5-mini (lower cost)
- Average tokens per call: ~2000 input + ~500 output = 2500 tokens
- Cost per 1M tokens: ~$0.15 (example, check current pricing)

**For 50 questions:**
- ~198 API calls × 2500 tokens = ~495,000 tokens
- Cost: ~$0.074 (very approximate)

**Note:** Actual costs depend on:
- Model used (gpt-4o-mini, gpt-5-mini, etc.)
- Content length (longer chunks = more tokens)
- Current OpenAI pricing
- Number of rejected questions requiring regeneration

---

## API Call Flow Diagram

```
Chapter PDF
    ↓
[No API] Extract Text
    ↓
[No API] Chunk Text
    ↓
[1 API] Content Analysis (Step 0) ──→ Question Type Recommendations
    ↓
[~17 API] Stage 1: Core Questions (batched)
    ↓
[50 API] Stage 2: Distractors (parallel) ──┐
    ↓                                      │
[50 API] Stage 3: Explanations (parallel) ─┘
    ↓
[No API] Format Normalization
    ↓
[No API] Rule-Based Validation
    ↓
[50 API] AI Validation
    ↓
    ├─→ Approved ──→ [No API] Export
    │
    └─→ Rejected ──→ [~10-15 API] Regenerate
                        ↓
                    [~10-15 API] Re-validate
                        ↓
                    └─→ Approved ──→ Merge with approved
                    └─→ Still Rejected ──→ Manual Review
```

---

## Notes

- **Retry Logic:** All API calls include retry logic (default: 3 retries) for transient failures
- **Error Handling:** Failed API calls are logged and handled gracefully
- **Token Tracking:** Token usage is tracked for all API calls
- **Rate Limiting:** Exponential backoff implemented for rate limit handling
- **Fallback:** Content analysis falls back to pattern matching if AI unavailable

