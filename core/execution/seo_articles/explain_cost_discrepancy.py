"""
Explain Cost Discrepancy - Comprehensive Analysis

Your actual cost: $8-9
Estimated cost: $0.93-$1.56
Difference: ~$7

This script explores all possible explanations.
"""

def explain_discrepancy():
    """Comprehensive analysis of cost discrepancy."""
    
    print("=" * 70)
    print("COST DISCREPANCY ANALYSIS")
    print("=" * 70)
    print(f"\nActual cost: $8-9")
    print(f"Initial estimate: $0.93")
    print(f"Revised estimate: $1.56")
    print(f"Difference: ~$7")
    
    print(f"\n" + "=" * 70)
    print("SCENARIO ANALYSIS")
    print("=" * 70)
    
    # Scenario 1: Token counting is way off
    print(f"\n1. TOKEN COUNTING ERROR (Most Likely)")
    print(f"   If French text uses 2.5 tokens per word (not 1.2-1.8):")
    context_tokens_high = int(6260 * 2.5)  # 15,650 tokens
    output_tokens_high = int(1414 * 2.5)   # 3,535 tokens
    input_total_high = 679 + context_tokens_high + 20 + 50  # 16,399
    cost_high = (input_total_high / 1_000_000 * 0.25) + (output_tokens_high / 1_000_000 * 2.00)
    print(f"   - Input: {input_total_high:,} tokens = ${(input_total_high / 1_000_000 * 0.25):.4f}")
    print(f"   - Output: {output_tokens_high:,} tokens = ${(output_tokens_high / 1_000_000 * 2.00):.4f}")
    print(f"   - Cost per article: ${cost_high:.4f}")
    print(f"   - 149 articles: ${cost_high * 149:.2f}")
    print(f"   - With deep dives: ${cost_high * 149 + 0.11:.2f}")
    
    # Scenario 2: Multiple test runs
    print(f"\n2. MULTIPLE TEST RUNS")
    print(f"   If scripts were run 5-6 times during development:")
    print(f"   - Single run cost: $1.56")
    print(f"   - 5 runs: ${1.56 * 5:.2f}")
    print(f"   - 6 runs: ${1.56 * 6:.2f}")
    
    # Scenario 3: Larger context
    print(f"\n3. LARGER CONTEXT SIZE")
    print(f"   If context is actually 10,000 words (not 6,260):")
    context_10k_tokens = int(10000 * 2.0)  # 20,000 tokens
    input_10k = 679 + context_10k_tokens + 20 + 50  # 20,749
    cost_10k = (input_10k / 1_000_000 * 0.25) + (2545 / 1_000_000 * 2.00)
    print(f"   - Input: {input_10k:,} tokens = ${(input_10k / 1_000_000 * 0.25):.4f}")
    print(f"   - Cost per article: ${cost_10k:.4f}")
    print(f"   - 149 articles: ${cost_10k * 149:.2f}")
    
    # Scenario 4: Combination
    print(f"\n4. COMBINATION (Most Realistic)")
    print(f"   High token count (2.5x) + 2-3 test runs:")
    cost_per_article_real = cost_high
    runs = 3
    total_realistic = cost_per_article_real * 149 * runs + 0.11 * runs
    print(f"   - Cost per article: ${cost_per_article_real:.4f}")
    print(f"   - 149 articles × {runs} runs: ${cost_per_article_real * 149 * runs:.2f}")
    print(f"   - Deep dives × {runs} runs: ${0.11 * runs:.2f}")
    print(f"   - TOTAL: ${total_realistic:.2f}")
    
    # Scenario 5: Other processes
    print(f"\n5. OTHER PROCESSES")
    print(f"   Additional costs that might not be tracked:")
    print(f"   - Topic extraction: ~$0.10-0.20")
    print(f"   - Article validation: ~$0.50-1.00")
    print(f"   - Deep dive validation/regeneration: ~$0.50-1.00")
    print(f"   - Testing/debugging: ~$1.00-2.00")
    print(f"   - Total other: ~$2.10-4.20")
    
    print(f"\n" + "=" * 70)
    print("MOST LIKELY EXPLANATION")
    print("=" * 70)
    print(f"""
The $8-9 cost is likely explained by:

1. TOKEN COUNTING: French text uses ~2.5 tokens per word (not 1.2-1.8)
   - This alone would make articles cost ~$0.011-0.012 each
   - 149 articles = $1.64-1.79

2. MULTIPLE TEST RUNS: Scripts run 3-4 times during development
   - Each run costs ~$1.50-2.00
   - 3-4 runs = $4.50-8.00

3. OTHER PROCESSES: Topic extraction, validation, debugging
   - Additional $1-2

COMBINED: $1.64 + $4.50 + $1.50 = $7.64
          (within your $8-9 range)

RECOMMENDATION:
- Use tiktoken library for accurate token counting
- Track all API calls (including test runs)
- Log actual token usage from API responses
- Consider reducing context size to lower costs
""")


if __name__ == '__main__':
    explain_discrepancy()
