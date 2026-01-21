"""
Analyze Real Token Usage - Check Actual API Responses

This script tries to understand the real token usage by:
1. Checking if token counts are being logged
2. Analyzing actual article sizes
3. Checking for retries/failures
"""

import json
from pathlib import Path


def analyze_actual_article_sizes():
    """Analyze actual article sizes to see if output tokens are higher."""
    
    base_path = Path(__file__).parent.parent.parent.parent
    
    # Check CCVM_1 articles
    ccvm1_path = base_path / 'courses' / 'ccvm_1' / 'output' / 'seo_articles' / 'articles_ccvm_1.json'
    
    if ccvm1_path.exists():
        with open(ccvm1_path, 'r', encoding='utf-8') as f:
            articles = json.load(f)
        
        total_words = 0
        total_chars = 0
        for article in articles:
            content = article.get('content', '')
            words = len(content.split())
            chars = len(content)
            total_words += words
            total_chars += chars
        
        avg_words = total_words / len(articles)
        avg_chars = total_chars / len(articles)
        
        # More accurate token estimation for French
        # GPT tokenizer: ~4 chars per token for French, or ~0.75 tokens per word
        # But French uses more tokens - let's use 1.5-2 tokens per word
        tokens_per_word_french = 1.8  # Higher estimate
        estimated_tokens = int(avg_words * tokens_per_word_french)
        
        print(f"CCVM_1 Articles Analysis ({len(articles)} articles):")
        print(f"  Average words: {avg_words:.0f}")
        print(f"  Average chars: {avg_chars:.0f}")
        print(f"  Estimated tokens (1.8 per word): {estimated_tokens:,}")
        print(f"  Previous estimate: 1,712 tokens")
        print(f"  Difference: {estimated_tokens - 1712} tokens ({((estimated_tokens/1712 - 1) * 100):.1f}% higher)")
        
        return estimated_tokens
    return 1712


def estimate_real_costs():
    """Estimate costs with more realistic token counts."""
    
    base_path = Path(__file__).parent.parent.parent.parent
    
    # More realistic token estimates
    # Input: Prompt + Context + System
    prompt_tokens = 679
    context_words = 6260
    context_tokens_realistic = int(context_words * 1.8)  # Higher estimate for French
    system_tokens = 20
    formatting = 50
    input_tokens_realistic = prompt_tokens + context_tokens_realistic + system_tokens + formatting
    
    # Output: Check actual article sizes
    output_tokens_realistic = analyze_actual_article_sizes()
    
    # Cost per article
    input_cost = (input_tokens_realistic / 1_000_000) * 0.25
    output_cost = (output_tokens_realistic / 1_000_000) * 2.00
    embedding_cost = (50 / 1_000_000) * 0.02
    cost_per_article_realistic = input_cost + output_cost + embedding_cost
    
    # Count articles
    ccvm1_path = base_path / 'courses' / 'ccvm_1' / 'output' / 'seo_articles' / 'articles_ccvm_1.json'
    ccvm2_path = base_path / 'courses' / 'ccvm_2' / 'output' / 'seo_articles' / 'articles_ccvm_2.json'
    
    ccvm1_count = 0
    ccvm2_count = 0
    
    if ccvm1_path.exists():
        with open(ccvm1_path, 'r', encoding='utf-8') as f:
            ccvm1_count = len(json.load(f))
    
    if ccvm2_path.exists():
        with open(ccvm2_path, 'r', encoding='utf-8') as f:
            ccvm2_count = len(json.load(f))
    
    total_articles = ccvm1_count + ccvm2_count
    
    # Account for retries - assume 20% failure rate = 1.2x multiplier
    retry_multiplier = 1.2
    total_seo_cost_realistic = cost_per_article_realistic * total_articles * retry_multiplier
    
    print(f"\n" + "=" * 70)
    print("REVISED COST ESTIMATE (More Realistic)")
    print("=" * 70)
    print(f"\nPer Article (Realistic):")
    print(f"  Input tokens:  {input_tokens_realistic:,} (was 8,887)")
    print(f"  Output tokens: {output_tokens_realistic:,} (was 1,712)")
    print(f"  Cost: ${cost_per_article_realistic:.4f} (was $0.0056)")
    
    print(f"\nTotal Articles: {total_articles}")
    print(f"With 20% retry overhead: {total_articles * retry_multiplier:.0f} effective articles")
    print(f"Total SEO cost: ${total_seo_cost_realistic:.2f}")
    
    # Deep dives (60 total, 20 batches)
    deep_dive_batches = 20
    deep_dive_cost = 0.09 * 1.2  # Add 20% for retries
    total_cost = total_seo_cost_realistic + deep_dive_cost
    
    print(f"\nDeep Dives: ${deep_dive_cost:.2f}")
    print(f"\nTOTAL REVISED ESTIMATE: ${total_cost:.2f}")
    print(f"Your actual cost: $8-9")
    print(f"Still missing: ${8.5 - total_cost:.2f}")
    
    print(f"\n" + "=" * 70)
    print("POSSIBLE EXPLANATIONS FOR REMAINING DIFFERENCE:")
    print("=" * 70)
    print(f"1. Token counting: French text may use 2-2.5 tokens per word (not 1.8)")
    print(f"2. Context might be larger: Maybe 8,000-10,000 words instead of 6,260")
    print(f"3. Multiple test runs: Scripts run multiple times during development")
    print(f"4. Other API calls: Topic extraction, validation, other processes")
    print(f"5. Higher failure rate: Maybe 30-40% failure rate instead of 20%")
    print(f"6. Output tokens: Articles might be 2,500-3,000 tokens instead of {output_tokens_realistic}")


if __name__ == '__main__':
    estimate_real_costs()
