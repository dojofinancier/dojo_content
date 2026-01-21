# Cost Estimation for 100 Questions with Optimized Model Selection

## Model Assignment

- **Step 0 (Content Analysis)**: `gpt-5-nano` - Lightweight analysis, single call
- **Step 1 (Core Question Generation)**: `gpt-5-mini` - Standard quality
- **Step 2 (Distractor Generation)**: `gpt-5-mini` - Standard quality
- **Step 3 (Explanation Enhancement)**: `gpt-5-mini` - Standard quality
- **Step 7 (AI Validation)**: `gpt-5-mini` - Standard quality
- **Step 8 (Regeneration)**: `gpt-5-mini` - Standard quality
- **Step 7 (Re-validation of regenerated)**: `gpt-5-mini` - Standard quality

## API Calls for 100 Questions

| Step | Model | API Calls | Notes |
|------|-------|-----------|-------|
| Step 0: Content Analysis | gpt-5-nano | 1 | Per chapter (not per question) |
| Step 1: Core Questions | gpt-5-mini | 34 | ~34 batches (100 ÷ 3 = 33.33 → 34 batches) |
| Step 2: Distractors | gpt-5-mini | 100 | 1 per question |
| Step 3: Explanations | gpt-5-mini | 100 | 1 per question |
| Step 7: AI Validation | gpt-5-mini | 100 | 1 per question |
| Step 8: Regeneration | gpt-5-mini | ~25 | If 25% rejected (typical) |
| Step 7: Re-validation | gpt-5-mini | ~25 | Re-validate regenerated questions |
| **TOTAL API CALLS** | | **~385** | |

## Pricing (per 1M tokens)

Based on OpenAI pricing documentation:

| Model | Input (per 1M tokens) | Output (per 1M tokens) |
|-------|----------------------|----------------------|
| **gpt-5-nano** | $0.05 | $0.40 |
| **gpt-5.2** | $1.75 | $14.00 |
| **gpt-5-mini** | $0.25 | $2.00 |

## Token Usage Estimates

### Step 0: Content Analysis (gpt-5-nano)
- **Input tokens**: ~8,000 (combined chunks, truncated to 12K chars ≈ 3K tokens, + prompt ≈ 5K tokens)
- **Output tokens**: ~500 (JSON with type recommendations)
- **Calls**: 1
- **Total input**: 8,000 tokens
- **Total output**: 500 tokens

**Cost:**
- Input: (8,000 / 1,000,000) × $0.05 = **$0.0004**
- Output: (500 / 1,000,000) × $0.40 = **$0.0002**
- **Step 0 Total: $0.0006**

---

### Step 1: Core Question Generation (gpt-5-mini)
- **Input tokens per batch**: ~6,000 (chunk text ~4K + prompt ~2K)
- **Output tokens per batch**: ~1,500 (3 questions × ~500 tokens each)
- **Calls**: 34 batches
- **Total input**: 34 × 6,000 = 204,000 tokens
- **Total output**: 34 × 1,500 = 51,000 tokens

**Cost:**
- Input: (204,000 / 1,000,000) × $0.25 = **$0.051**
- Output: (51,000 / 1,000,000) × $2.00 = **$0.102**
- **Step 1 Total: $0.153**

---

### Step 2: Distractor Generation (gpt-5-mini)
- **Input tokens per question**: ~2,500 (question + correct answer + prompt)
- **Output tokens per question**: ~400 (3 distractors)
- **Calls**: 100
- **Total input**: 100 × 2,500 = 250,000 tokens
- **Total output**: 100 × 400 = 40,000 tokens

**Cost:**
- Input: (250,000 / 1,000,000) × $0.25 = **$0.0625**
- Output: (40,000 / 1,000,000) × $2.00 = **$0.08**
- **Step 2 Total: $0.1425**

---

### Step 3: Explanation Enhancement (gpt-5-mini)
- **Input tokens per question**: ~3,000 (full question with all options + prompt)
- **Output tokens per question**: ~600 (detailed explanation)
- **Calls**: 100
- **Total input**: 100 × 3,000 = 300,000 tokens
- **Total output**: 100 × 600 = 60,000 tokens

**Cost:**
- Input: (300,000 / 1,000,000) × $0.25 = **$0.075**
- Output: (60,000 / 1,000,000) × $2.00 = **$0.12**
- **Step 3 Total: $0.195**

---

### Step 7: AI Validation (gpt-5-mini)
- **Input tokens per question**: ~2,000 (question + options + explanation + validation prompt)
- **Output tokens per question**: ~300 (validation JSON with scores/feedback)
- **Calls**: 100
- **Total input**: 100 × 2,000 = 200,000 tokens
- **Total output**: 100 × 300 = 30,000 tokens

**Cost:**
- Input: (200,000 / 1,000,000) × $0.25 = **$0.05**
- Output: (30,000 / 1,000,000) × $2.00 = **$0.06**
- **Step 7 Total: $0.11**

---

### Step 8: Regeneration (gpt-5-mini)
- **Input tokens per question**: ~8,000 (original question + feedback + context + prompt)
- **Output tokens per question**: ~2,000 (complete regenerated question)
- **Calls**: 25 (assuming 25% rejection rate)
- **Total input**: 25 × 8,000 = 200,000 tokens
- **Total output**: 25 × 2,000 = 50,000 tokens

**Cost:**
- Input: (200,000 / 1,000,000) × $0.25 = **$0.05**
- Output: (50,000 / 1,000,000) × $2.00 = **$0.10**
- **Step 8 Total: $0.15**

---

### Step 7: Re-validation of Regenerated (gpt-5-mini)
- **Input tokens per question**: ~2,000 (same as initial validation)
- **Output tokens per question**: ~300 (validation JSON)
- **Calls**: 25
- **Total input**: 25 × 2,000 = 50,000 tokens
- **Total output**: 25 × 300 = 7,500 tokens

**Cost:**
- Input: (50,000 / 1,000,000) × $0.25 = **$0.0125**
- Output: (7,500 / 1,000,000) × $2.00 = **$0.015**
- **Re-validation Total: $0.0275**

---

## Total Cost Summary

| Step | Model | Input Cost | Output Cost | Step Total |
|------|-------|------------|-------------|------------|
| Step 0: Content Analysis | gpt-5-nano | $0.0004 | $0.0002 | **$0.0006** |
| Step 1: Core Questions | gpt-5-mini | $0.051 | $0.102 | **$0.153** |
| Step 2: Distractors | gpt-5-mini | $0.0625 | $0.08 | **$0.1425** |
| Step 3: Explanations | gpt-5-mini | $0.075 | $0.12 | **$0.195** |
| Step 7: AI Validation | gpt-5-mini | $0.05 | $0.06 | **$0.11** |
| Step 8: Regeneration | gpt-5-mini | $0.05 | $0.10 | **$0.15** |
| Step 7: Re-validation | gpt-5-mini | $0.0125 | $0.015 | **$0.0275** |
| **TOTAL** | | **$0.3014** | **$0.4772** | **$0.7786** |

## Final Cost Estimate

**Total Cost for 100 Questions: ~$0.78**

### Cost Breakdown by Model

| Model | Total Cost | Percentage |
|-------|-----------|------------|
| **gpt-5-mini** | $0.778 | 99.9% |
| **gpt-5-nano** | $0.0006 | 0.1% |
| **Total** | **$0.78** | 100% |

### Cost Savings vs. Previous Estimate

**Previous (with gpt-5.2 for Step 1 & 8):** $2.60  
**New (all gpt-5-mini except Step 0):** $0.78  
**Savings: $1.82 (70% reduction)**

### Cost per Question

**Average cost per question: $0.0078 (0.78 cents)**

---

## Cost Optimization Notes

1. **gpt-5-mini is now used for all generation steps** (99.9% of cost)
   - Very cost-effective while maintaining good quality
   - All steps use the same model for consistency

2. **gpt-5-nano is negligible** (0.1% of cost)
   - Perfect for lightweight analysis tasks
   - Single call per chapter regardless of question count

3. **Rejection rate impact:**
   - Current estimate: 25% rejection = $0.15 for regeneration
   - If rejection rate drops to 15%: ~$0.09 (saves $0.06)
   - If rejection rate increases to 35%: ~$0.21 (adds $0.06)
   - Much lower impact than with gpt-5.2

4. **Cost per question is very low:**
   - Less than 1 cent per question
   - Makes large-scale generation very affordable

---

## Token Usage Summary

| Model | Total Input Tokens | Total Output Tokens | Total Tokens |
|-------|-------------------|-------------------|--------------|
| gpt-5-nano | 8,000 | 500 | 8,500 |
| gpt-5-mini | 1,004,000 | 238,500 | 1,242,500 |
| **TOTAL** | **1,012,000** | **239,000** | **1,251,000** |

**Total tokens: ~1.25M tokens for 100 questions**

---

## Assumptions

1. **Batch size**: 3 questions per batch for Step 1
2. **Rejection rate**: 25% (typical for high-quality generation)
3. **Token estimates** based on:
   - Average chunk length: ~4,000 tokens
   - Average question length: ~200 tokens
   - Average explanation length: ~600 tokens
   - Prompt overhead: ~500-2,000 tokens per call
4. **All regenerated questions pass validation** (optimistic scenario)
5. **No retries or failures** (all API calls succeed on first attempt)

---

## Variable Cost Factors

- **Rejection rate**: Higher rejection = more regeneration calls
- **Chunk length**: Longer chapters = more input tokens
- **Question complexity**: More complex questions = more output tokens
- **Batch size**: Larger batches = fewer Step 1 calls but more tokens per call
- **API retries**: Failed calls add cost (not included in estimate)

---

## Recommendations

1. **Monitor rejection rates** - Lower rejection = lower cost (though impact is now minimal)
2. **Optimize batch size** - Balance between API calls and token usage
3. **Current setup is highly optimized** - Using gpt-5-mini for all generation steps provides excellent cost/quality balance
4. **Consider gpt-5-nano for validation** - Could reduce Step 7 cost by ~50% if quality sufficient (would save ~$0.055)
5. **Cache content analysis** - Step 0 only needs to run once per chapter
6. **Scale confidently** - At ~$0.78 per 100 questions, generating 1000 questions costs only ~$7.80

---

**Note**: Actual costs may vary based on:
- Current OpenAI pricing (prices may change)
- Actual token usage (depends on content length and complexity)
- Rejection rates (varies by content quality)
- API retries and failures
- Model availability (gpt-5-nano, gpt-5.2 may not be available yet - verify model names)

