"""
Calculate Total Cost Including Deep Dives

This script calculates the actual cost including:
1. SEO articles (CCVM_1 + CCVM_2)
2. Deep dive questions (CCVM_1)
"""

import json
from pathlib import Path


def count_tokens(text: str) -> int:
    """Estimate tokens (1.2 tokens per word for French)."""
    words = len(text.split())
    return int(words * 1.2)


def estimate_deep_dive_cost():
    """Estimate cost for deep dive generation."""
    
    # From the code analysis:
    # - Each batch generates 3 deep dives
    # - Input: ~6,000 tokens (chunk text ~4K + prompt ~2K)
    # - Output: ~1,500 tokens (3 questions × ~500 tokens each)
    # - Plus embedding: ~50 tokens per query
    
    input_per_batch = 6000
    output_per_batch = 1500
    embedding_per_batch = 50
    
    # Count deep dives for CCVM_1
    base_path = Path(__file__).parent.parent.parent.parent
    deep_dive_dir = base_path / 'courses' / 'ccvm_1' / 'output' / 'deep_dive'
    
    total_deep_dives = 0
    if deep_dive_dir.exists():
        for json_file in deep_dive_dir.glob('deep_dive_module_*.csv'):
            try:
                with open(json_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    questions = data.get('questions', [])
                    total_deep_dives += len(questions)
            except:
                pass
    
    # Calculate batches (3 deep dives per batch)
    batches = (total_deep_dives + 2) // 3  # Round up
    
    # Cost per batch
    input_cost_per_batch = (input_per_batch / 1_000_000) * 0.25
    output_cost_per_batch = (output_per_batch / 1_000_000) * 2.00
    embedding_cost_per_batch = (embedding_per_batch / 1_000_000) * 0.02
    cost_per_batch = input_cost_per_batch + output_cost_per_batch + embedding_cost_per_batch
    
    total_deep_dive_cost = cost_per_batch * batches
    
    return total_deep_dives, batches, total_deep_dive_cost


def calculate_seo_article_cost():
    """Calculate SEO article generation cost."""
    
    base_path = Path(__file__).parent.parent.parent.parent
    
    # Per article costs (from analysis)
    input_tokens_per_article = 8887
    output_tokens_per_article = 1712
    embedding_tokens_per_article = 50
    
    input_cost_per_article = (input_tokens_per_article / 1_000_000) * 0.25
    output_cost_per_article = (output_tokens_per_article / 1_000_000) * 2.00
    embedding_cost_per_article = (embedding_tokens_per_article / 1_000_000) * 0.02
    cost_per_article = input_cost_per_article + output_cost_per_article + embedding_cost_per_article
    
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
    total_seo_cost = cost_per_article * total_articles
    
    return ccvm1_count, ccvm2_count, total_articles, total_seo_cost, cost_per_article


def main():
    print("=" * 70)
    print("TOTAL COST ANALYSIS - SEO Articles + Deep Dives")
    print("=" * 70)
    
    # SEO Articles
    ccvm1_count, ccvm2_count, total_articles, total_seo_cost, cost_per_article = calculate_seo_article_cost()
    
    print(f"\nSEO ARTICLES:")
    print(f"  CCVM_1: {ccvm1_count} articles")
    print(f"  CCVM_2: {ccvm2_count} articles")
    print(f"  Total:  {total_articles} articles")
    print(f"  Cost per article: ${cost_per_article:.4f}")
    print(f"  Total SEO cost: ${total_seo_cost:.4f}")
    
    # Deep Dives
    total_deep_dives, batches, total_deep_dive_cost = estimate_deep_dive_cost()
    
    print(f"\nDEEP DIVES (CCVM_1):")
    print(f"  Total deep dives: {total_deep_dives}")
    print(f"  Batches (3 per batch): {batches}")
    print(f"  Estimated cost: ${total_deep_dive_cost:.4f}")
    
    # Total
    total_cost = total_seo_cost + total_deep_dive_cost
    
    print(f"\n" + "=" * 70)
    print(f"TOTAL ESTIMATED COST: ${total_cost:.2f}")
    print("=" * 70)
    
    print(f"\nBREAKDOWN:")
    print(f"  SEO Articles: ${total_seo_cost:.2f} ({total_seo_cost/total_cost*100:.1f}%)")
    print(f"  Deep Dives:   ${total_deep_dive_cost:.2f} ({total_deep_dive_cost/total_cost*100:.1f}%)")
    
    print(f"\nNOTE:")
    print(f"  Your actual cost: $8-9")
    print(f"  Estimated cost: ${total_cost:.2f}")
    print(f"  Difference: ${8.5 - total_cost:.2f}")
    print(f"\n  Possible reasons for discrepancy:")
    print(f"  1. Failed/retried generations (not tracked)")
    print(f"  2. Larger context than estimated")
    print(f"  3. Longer articles than estimated")
    print(f"  4. Deep dive validation/regeneration costs")
    print(f"  5. Other API calls (testing, debugging)")
    print(f"  6. Token counting estimation errors")


if __name__ == '__main__':
    main()
