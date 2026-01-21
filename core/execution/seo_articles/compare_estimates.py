"""
Compare Estimated vs Actual Token Usage

This script compares our initial estimates with actual API usage data.
"""

def compare_estimates():
    """Compare estimated vs actual token usage."""
    
    print("=" * 70)
    print("ESTIMATED vs ACTUAL TOKEN USAGE COMPARISON")
    print("=" * 70)
    
    # Initial estimates (from analyze_token_usage.py)
    print("\nINITIAL ESTIMATES (from analysis):")
    est_input = 8887
    est_output = 1712
    est_total = est_input + est_output
    est_cost = (est_input / 1_000_000 * 0.25) + (est_output / 1_000_000 * 2.00)
    
    print(f"  Input tokens:  {est_input:,} tokens")
    print(f"  Output tokens: {est_output:,} tokens")
    print(f"  Total:         {est_total:,} tokens")
    print(f"  Cost:          ${est_cost:.4f} per article")
    
    # Actual usage (from cost log)
    print("\nACTUAL USAGE (from 4 articles):")
    actual_input = 6920
    actual_output = 4602
    actual_total = actual_input + actual_output
    actual_cost = (actual_input / 1_000_000 * 0.25) + (actual_output / 1_000_000 * 2.00)
    
    print(f"  Input tokens:  {actual_input:,} tokens (range: 3,991 - 10,721)")
    print(f"  Output tokens: {actual_output:,} tokens (range: 3,593 - 5,222)")
    print(f"  Total:         {actual_total:,} tokens")
    print(f"  Cost:          ${actual_cost:.4f} per article")
    
    # Comparison
    print("\n" + "=" * 70)
    print("COMPARISON")
    print("=" * 70)
    
    input_diff = actual_input - est_input
    output_diff = actual_output - est_output
    cost_diff = actual_cost - est_cost
    
    print(f"\nInput tokens:")
    print(f"  Difference: {input_diff:+,} tokens ({input_diff/est_input*100:+.1f}%)")
    print(f"  Actual is {'LOWER' if input_diff < 0 else 'HIGHER'} than estimate")
    
    print(f"\nOutput tokens:")
    print(f"  Difference: {output_diff:+,} tokens ({output_diff/est_output*100:+.1f}%)")
    print(f"  Actual is {'LOWER' if output_diff < 0 else 'HIGHER'} than estimate")
    print(f"  WARNING: OUTPUT IS {actual_output/est_output:.1f}x HIGHER THAN ESTIMATED!")
    
    print(f"\nCost per article:")
    print(f"  Difference: ${cost_diff:+.4f} ({cost_diff/est_cost*100:+.1f}%)")
    print(f"  Actual is {actual_cost/est_cost:.1f}x higher than estimate")
    
    # Projected costs
    print("\n" + "=" * 70)
    print("PROJECTED COSTS (Revised)")
    print("=" * 70)
    
    articles_so_far = 154  # CCVM_1: 99, CCVM_2: 75 (but some are from before tracking)
    articles_remaining = 300 - articles_so_far
    
    print(f"\nArticles generated so far: ~{articles_so_far}")
    print(f"Remaining to generate: ~{articles_remaining}")
    
    # Cost with actual token usage
    cost_per_article_actual = actual_cost
    total_cost_actual = cost_per_article_actual * 300
    
    print(f"\nWith ACTUAL token usage:")
    print(f"  Cost per article: ${cost_per_article_actual:.4f}")
    print(f"  Cost for 300 articles: ${total_cost_actual:.2f}")
    
    # Deep dives cost
    deep_dive_cost = 0.11  # From previous analysis
    total_with_deep_dives = total_cost_actual + deep_dive_cost
    
    print(f"\nIncluding deep dives:")
    print(f"  Deep dives: ${deep_dive_cost:.2f}")
    print(f"  Total: ${total_with_deep_dives:.2f}")
    
    print("\n" + "=" * 70)
    print("KEY FINDINGS")
    print("=" * 70)
    print(f"""
1. OUTPUT TOKENS: {actual_output:,} actual vs {est_output:,} estimated
   - {actual_output/est_output:.1f}x higher than estimated!
   - This is the MAIN cost driver discrepancy

2. INPUT TOKENS: {actual_input:,} actual vs {est_input:,} estimated  
   - Slightly lower (context size varies: 1,820-6,404 words)
   - Average context: 3,830 words (vs 6,260 estimated)

3. COST PER ARTICLE: ${actual_cost:.4f} actual vs ${est_cost:.4f} estimated
   - {actual_cost/est_cost:.1f}x higher than estimated

4. PROJECTED TOTAL (300 articles): ${total_cost_actual:.2f}
   - Much closer to your $8-9 actual cost
   - If you ran scripts 2-3 times: ${total_cost_actual * 2.5:.2f} - ${total_cost_actual * 3:.2f}
   - This would explain the $8-9 cost!

5. MAIN ISSUE: Output token estimation was way too low
   - French articles are longer/more complex than estimated
   - JSON structure adds overhead
   - Actual: ~4,600 tokens vs estimated: ~1,700 tokens
""")


if __name__ == '__main__':
    compare_estimates()
