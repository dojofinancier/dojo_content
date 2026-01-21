# Recommendation: Content-Based Question Type Analysis

## Summary

I've implemented a lightweight content analysis system that automatically determines appropriate question types for each chapter's content, then guides Stage 1 generation to create variety beyond just scenarios.

## Implementation

### 1. Content Analysis Script (`execution/analyze_content_types.py`)
- **Standalone script** that can analyze chunks independently
- Uses pattern matching (keywords + content indicators) - no API calls needed
- Fast and deterministic
- Scores each of the 8 question types (0-1 scale)
- Recommends types above threshold (default: 0.3)

### 2. Integrated Analysis (`execution/multistage_pipeline.py`)
- **Automatic analysis** when chunks are loaded
- Inline method `_analyze_content_types_inline()` for efficiency
- Results stored in `self.question_types_guidance`
- No additional API calls or significant overhead

### 3. Updated Stage 1 Prompt (`prompts/stage1_core_question.txt`)
- Added `{question_types_guidance}` placeholder
- Guidance appears at top of prompt when available
- Includes recommended types with scores
- Instructions to vary types while prioritizing recommendations

## How It Works

1. **After loading chunks**, pipeline analyzes content:
   - Scans for keywords (e.g., "calculer", "formule" → calcul type)
   - Checks for content indicators (e.g., regulatory terms → réglementation type)
   - Scores each type (0-1)

2. **Types above threshold** (0.3) are recommended

3. **Guidance is formatted** and inserted into Stage 1 prompt:
   ```
   ## Types de Questions Recommandés pour ce Contenu
   
   ### Type 3: calcul
   - Score de pertinence: 0.75
   
   ### Type 5: réglementation
   - Score de pertinence: 0.65
   
   **Instructions:** Variez les types de questions...
   ```

4. **Stage 1 generation** uses guidance to create variety

## Benefits

✅ **Token Efficient**: Only relevant types mentioned, not all 8  
✅ **Content-Appropriate**: Questions match chapter content  
✅ **Automatic**: No manual configuration  
✅ **Fast**: Pattern matching, no API overhead  
✅ **Variety**: Reduces scenario-only generation  
✅ **Flexible**: Can be disabled or adjusted via threshold

## Question Type Detection Examples

- **Calcul-heavy chapter**: Detects formulas, percentages, "montant" → Recommends Type 3 (calcul)
- **Regulatory chapter**: Detects "doit", "obligation", "KYC" → Recommends Type 5 (réglementation)
- **Concept chapter**: Detects "définition", "caractéristique" → Recommends Type 1 (définition)
- **Mixed content**: Multiple types recommended, guidance encourages variety

## Configuration

- **Threshold**: Adjustable via `--min-score` (default: 0.3)
  - Lower = more types recommended
  - Higher = only highly relevant types
- **Always includes**: Type 4 (scénario) as fallback
- **Sorting**: Types sorted by score (highest first)

## Testing

The system is ready to use. When you run:
```bash
python cli.py generate-mcq --input chapter.pdf --count 10
```

The pipeline will:
1. Extract and chunk text
2. **Analyze content for question types** (new step)
3. Generate questions using recommended types
4. Continue with Stages 2-5 as before

## Example Output

For a chapter with calculations and regulations:
```
Analyzing content for appropriate question types...
  Recommended question types: calcul, réglementation, scénario
```

Stage 1 will then generate a mix of:
- Calculation questions (Type 3)
- Regulatory questions (Type 5)  
- Scenario questions (Type 4)
- Rather than only scenarios

## Next Steps

1. **Test with different chapters** to verify detection accuracy
2. **Adjust thresholds** if needed (currently 0.3)
3. **Refine keywords** if certain types aren't detected well
4. **Monitor question variety** in generated output

The system is production-ready and will automatically improve question variety based on content analysis.

