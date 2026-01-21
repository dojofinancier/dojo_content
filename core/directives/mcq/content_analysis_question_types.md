# Content Analysis for Question Types

## Goal
Analyze text content to determine which question types are most appropriate, then guide question generation to create variety beyond just scenarios.

## Problem
- Current system generates mostly scenario-based questions
- Different chapters have different content (regulations, calculations, concepts)
- Including all 8 question types in every prompt wastes tokens
- Need intelligent selection based on content
- Pattern matching is too rigid and misses context

## Solution
Add an AI-based content analysis step that:
1. Uses AI to semantically analyze chunks (understands context, not just keywords)
2. Scores each of the 8 question types for appropriateness with reasoning
3. Recommends types above a threshold
4. Passes guidance to Stage 1 generation
5. Falls back to pattern matching if AI fails

## Process

### Step 0: Content Analysis (New)
- **Primary Method**: AI-based analysis via OpenAI API
  - Single API call for all chunks combined (efficient)
  - Understands context and nuance, not just keywords
  - Provides scores and reasoning for each type
  - More flexible and adaptive than pattern matching
- **Fallback Method**: Pattern matching (if AI fails or API unavailable)
  - Keyword and content indicator matching
  - Ensures system still works without AI
- **Standalone**: `execution/analyze_content_types.py --input .tmp/chunks/ --output .tmp/content_analysis/`
  - Can use AI (`--use-ai`, default) or pattern matching (`--no-ai`)
- **Integrated**: Automatic inline analysis in `multistage_pipeline.py`
  - Runs after chunks are loaded
  - Uses AI with pattern matching fallback

### AI Analysis Process
1. Combines all chunks (truncates if too long for efficiency)
2. Sends to AI with question type descriptions
3. AI analyzes content semantically:
   - Considers style, complexity, and nature of content
   - Scores each type 0.0-1.0 (1.0 = very appropriate)
   - Provides reasoning for recommendations
   - Recommends 2-3 types for variety
4. Returns recommendations with scores and reasons
5. Falls back to pattern matching if AI fails

### Integration with Pipeline
- Analysis runs automatically in `multistage_pipeline.py` after loading chunks
- Results stored in `self.question_types_guidance`
- Passed to Stage 1 prompt via `{question_types_guidance}` placeholder
- Guidance includes recommended types with scores and instructions to vary types

## Question Types

1. **Définition** - Factual knowledge, definitions
2. **Distinction** - Comparison between similar concepts
3. **Calcul** - Financial calculations and formulas
4. **Scénario** - Client scenarios (always included as default)
5. **Réglementation** - Regulatory and compliance questions
6. **Mesure_risque** - Risk and return metrics interpretation
7. **Classification** - Categorization questions
8. **Piège** - "Find the exception" questions

## Analysis Method

### AI-Based Analysis (Primary)
- **Semantic Understanding**: AI understands meaning and context, not just keywords
- **Context-Aware**: Considers content style, complexity, and nature
- **Scoring**: Each type scored 0.0-1.0 with reasoning provided
- **Efficiency**: Single API call for all chunks (not per-chunk)
- **Temperature**: 0.3 for consistent analysis
- **Model**: Uses same model as pipeline (default: gpt-5-mini)

### Pattern Matching (Fallback)
- **Keyword Matching**: Each type has specific keywords
- **Content Indicators**: Broader content patterns
- **Scoring**: Normalized to 0-1 range
- **Used When**: AI fails, API unavailable, or `--no-ai` flag used

### Threshold
- Minimum score of 0.3 to be recommended
- Type 4 (scénario) always included as fallback
- Types sorted by score (highest first)

## Output Format

The guidance text passed to Stage 1 includes:
- List of recommended types with scores
- Instructions to vary question types
- Emphasis on using appropriate types for content

## Benefits

1. **Context-Aware**: AI understands meaning and nuance, not just keywords
2. **Flexible**: Adapts to content style and complexity
3. **Token Efficient**: Only relevant types mentioned in prompt
4. **Content-Appropriate**: Questions match chapter content
5. **Automatic**: No manual configuration needed
6. **Efficient**: Single API call for all chunks (not per-chunk)
7. **Resilient**: Falls back to pattern matching if AI fails
8. **Variety**: Reduces over-reliance on scenarios

## Usage

The analysis runs automatically when using the multi-stage pipeline. No additional steps required.

To run standalone:
```bash
# With AI (default, recommended)
python execution/analyze_content_types.py --input .tmp/chunks/ --output .tmp/content_analysis/

# With pattern matching only (no AI)
python execution/analyze_content_types.py --input .tmp/chunks/ --output .tmp/content_analysis/ --no-ai

# Custom model
python execution/analyze_content_types.py --input .tmp/chunks/ --model gpt-4o-mini
```

## Configuration

- `--min-score`: Minimum score threshold (default: 0.3)
  - Lower threshold = more types recommended
  - Higher threshold = only highly relevant types
- `--use-ai`: Use AI analysis (default: True)
- `--no-ai`: Use pattern matching instead
- `--model`: Model to use for AI analysis (default: gpt-5-mini)

## Notes

- **AI Analysis**: Primary method, more flexible and context-aware
- **Pattern Matching**: Fallback method, deterministic and fast
- **Efficiency**: Single API call per chapter (not per chunk)
- **Integration**: Automatic in pipeline, can also run standalone
- **Results**: Cached in pipeline for reuse during generation

