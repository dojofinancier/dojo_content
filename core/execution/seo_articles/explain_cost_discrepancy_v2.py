"""
Explain Cost Discrepancy - More Accurate Analysis

Your actual cost: $8-9
Let's figure out what could cause this.
"""

def explain_cost_discrepancy():
    """More accurate analysis of cost discrepancy."""
    
    print("=" * 70)
    print("COST DISCREPANCY ANALYSIS - REVISED")
    print("=" * 70)
    
    # Actual article counts
    import json
    from pathlib import Path
    
    base_path = Path(__file__).parent.parent.parent.parent
    ccvm1_path = base_path / 'courses' / 'ccvm_1' / 'output' / 'seo_articles' / 'articles_ccvm_1.json'
    ccvm2_path = base_path / 'courses' / 'ccvm_2' / 'output' / 'seo_articles' / 'articles_ccvm_2.json'
    
    ccvm1_count = len(json.load(open(ccvm1_path, 'r', encoding='utf-8'))) if ccvm1_path.exists() else 0
    ccvm2_count = len(json.load(open(ccvm2_path, 'r', encoding='utf-8'))) if ccvm2_path.exists() else 0
    total_articles = ccvm1_count + ccvm2_count
    
    # Actual cost per article (from test)
    cost_per_article = 0.0109  # $0.0109 per article (actual measurement)
    
    print(f"\nCURRENT STATE:")
    print(f"  CCVM_1 articles: {ccvm1_count}")
    print(f"  CCVM_2 articles: {ccvm2_count}")
    print(f"  Total articles:  {total_articles}")
    print(f"  Cost per article: ${cost_per_article:.4f} (actual measurement)")
    print(f"  Estimated cost for {total_articles} articles: ${total_articles * cost_per_article:.2f}")
    
    # Deep dives
    deep_dive_cost = 0.11
    total_estimated = (total_articles * cost_per_article) + deep_dive_cost
    
    print(f"\n  Deep dives cost: ${deep_dive_cost:.2f}")
    print(f"  Total estimated: ${total_estimated:.2f}")
    print(f"  Your actual cost: $8-9")
    print(f"  Difference: ${8.5 - total_estimated:.2f}")
    
    print("\n" + "=" * 70)
    print("POSSIBLE EXPLANATIONS")
    print("=" * 70)
    
    print(f"""
1. FAILED/RETRIED GENERATIONS
   - If articles failed validation and were regenerated
   - Example: 1 failed article in failed_ccvm_2.json
   - But this wouldn't explain $6-7 difference

2. TOPIC EXTRACTION COSTS
   - extract_topics.py might use AI (need to check)
   - expand_topics.py doesn't use AI
   - This could add $0.10-0.50

3. VALIDATION COSTS  
   - validate_articles.py might use AI for edge cases
   - This could add $0.50-1.00

4. DEVELOPMENT/TESTING RUNS
   - During development, you might have:
     * Tested with --limit 1 or --limit 5 multiple times
     * Regenerated articles after fixing bugs
     * Run scripts before resume functionality was added
   - Each test run would generate articles (not skip them)
   - If you tested 5-10 times with 5-10 articles each: $0.50-1.00

5. HIGHER TOKEN USAGE THAN MEASURED
   - Our test was only 4 articles
   - Some articles might use more tokens (longer content, more context)
   - If average is actually $0.015-0.020 per article: $2.70-3.60 for 179 articles

6. OTHER API CALLS
   - Other scripts in the codebase using OpenAI
   - Deep dive generation might cost more than estimated
   - Other content generation processes

7. MULTIPLE COURSES/TESTING
   - If you generated articles for other courses or test runs
   - These wouldn't be in the final count but would cost money

COMBINED SCENARIO (Most Likely):
   - 179 articles × $0.0109 = $1.95
   - Deep dives: $0.11
   - Topic extraction/validation: $0.50
   - Development testing (10 test runs × 5 articles × $0.0109): $0.55
   - Higher token usage for some articles: +$1.00
   - Other processes: $1.00
   - TOTAL: ~$5.11
   
   Still not $8-9, but closer. The remaining $3-4 could be:
   - More test runs than estimated
   - Other content generation (fill-in-blank, short-answer, etc.)
   - Higher failure/retry rate
   - Other API usage we're not tracking
""")
    
    print("\n" + "=" * 70)
    print("RECOMMENDATION")
    print("=" * 70)
    print("""
To get accurate cost tracking going forward:
1. Enhanced logging is now in place - all future runs will be tracked
2. Check OpenAI dashboard for actual usage breakdown
3. The cost per article is now accurately measured: $0.0109
4. For remaining articles: 15 CCVM_2 × $0.0109 = $0.16
5. Total projected (300 articles): 300 × $0.0109 = $3.27 + deep dives = ~$3.40

The $8-9 cost likely includes:
- Development/testing runs
- Other content generation processes
- Higher token usage than our 4-article sample
- Failed/retried generations
""")


if __name__ == '__main__':
    explain_cost_discrepancy()
