"""
Analyze Actual Token Usage for SEO Article Generation

This script calculates the real token usage per article by analyzing:
1. Prompt template size
2. Context size (from logs showing ~6,260 words)
3. Output size (from generated articles)
"""

import json
from pathlib import Path


def count_tokens(text: str, model: str = "gpt-5-mini") -> int:
    """Count tokens using estimation.
    
    For French text: ~1.3 tokens per word
    For English text: ~0.75 tokens per word
    For mixed (French-heavy): ~1.2 tokens per word
    """
    words = len(text.split())
    # French text typically uses more tokens per word
    return int(words * 1.2)


def analyze_token_usage():
    """Analyze token usage for article generation."""
    
    base_path = Path(__file__).parent.parent.parent.parent
    
    # 1. Load prompt template
    prompt_path = base_path / 'core' / 'prompts' / 'seo_articles' / 'generate_article.txt'
    with open(prompt_path, 'r', encoding='utf-8') as f:
        prompt_template = f.read()
    
    # Count prompt template tokens (without context)
    prompt_without_context = prompt_template.replace('{context}', '')
    prompt_tokens = count_tokens(prompt_without_context)
    
    # 2. Context size (from logs: ~6,260 words)
    context_words = 6260
    context_tokens = int(context_words * 1.3)  # French text: ~1.3 tokens per word
    
    # 3. System message
    system_message = "Tu es un expert en finance canadienne et création de contenu SEO. Réponds uniquement en JSON valide."
    system_tokens = count_tokens(system_message)
    
    # 4. Calculate total input tokens
    # Prompt includes: template + context + title/keyword/course/module placeholders
    # The placeholders add minimal tokens, so:
    input_tokens = prompt_tokens + context_tokens + system_tokens + 50  # +50 for formatting
    
    # 5. Analyze output size from actual articles
    articles_path = base_path / 'courses' / 'ccvm_1' / 'output' / 'seo_articles' / 'articles_ccvm_1.json'
    if articles_path.exists():
        with open(articles_path, 'r', encoding='utf-8') as f:
            articles = json.load(f)
        
        total_output_words = 0
        total_output_tokens = 0
        for article in articles[:10]:  # Sample first 10
            content = article.get('content', '')
            words = len(content.split())
            tokens = count_tokens(content)
            total_output_words += words
            total_output_tokens += tokens
        
        avg_output_words = total_output_words / min(10, len(articles))
        avg_output_tokens = total_output_tokens / min(10, len(articles))
    else:
        # Estimate based on target: 1,500-2,000 words
        avg_output_words = 1750
        avg_output_tokens = int(avg_output_words * 1.3)
    
    # 6. Embedding tokens (one per article)
    embedding_tokens = 50  # Small query: ~50 tokens
    
    # Print analysis
    print("=" * 70)
    print("TOKEN USAGE ANALYSIS - SEO Article Generation")
    print("=" * 70)
    print(f"\nINPUT TOKENS (per article):")
    print(f"  Prompt template:     {prompt_tokens:,} tokens")
    print(f"  Context (~6,260 words): {context_tokens:,} tokens")
    print(f"  System message:       {system_tokens:,} tokens")
    print(f"  Formatting overhead:  50 tokens")
    print(f"  ----------------------------------------")
    print(f"  TOTAL INPUT:          {input_tokens:,} tokens")
    
    print(f"\nOUTPUT TOKENS (per article):")
    print(f"  Average article:      {avg_output_tokens:,.0f} tokens (~{avg_output_words:,.0f} words)")
    
    print(f"\nEMBEDDING TOKENS (per article):")
    print(f"  Semantic search:      {embedding_tokens:,} tokens")
    
    print(f"\nCOST PER ARTICLE (gpt-5-mini):")
    input_cost = (input_tokens / 1_000_000) * 0.25
    output_cost = (avg_output_tokens / 1_000_000) * 2.00
    embedding_cost = (embedding_tokens / 1_000_000) * 0.02
    total_cost = input_cost + output_cost + embedding_cost
    print(f"  Input tokens:  ${input_cost:.4f} ({input_tokens:,} × $0.25/1M)")
    print(f"  Output tokens: ${output_cost:.4f} ({avg_output_tokens:,.0f} × $2.00/1M)")
    print(f"  Embeddings:   ${embedding_cost:.6f} ({embedding_tokens:,} × $0.02/1M)")
    print(f"  ----------------------------------------")
    print(f"  TOTAL:        ${total_cost:.4f} per article")
    
    # Calculate for actual articles generated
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
    
    print(f"\nACTUAL USAGE (so far):")
    print(f"  CCVM_1 articles: {ccvm1_count}")
    print(f"  CCVM_2 articles: {ccvm2_count}")
    print(f"  Total articles:  {total_articles}")
    print(f"\n  Estimated cost so far: ${total_cost * total_articles:.2f}")
    print(f"  Estimated cost for 300 articles: ${total_cost * 300:.2f}")
    
    print("\n" + "=" * 70)
    print("KEY FINDINGS:")
    print("=" * 70)
    print(f"1. Context size is LARGE: ~{context_tokens:,} tokens ({context_words:,} words)")
    print(f"2. This is {context_tokens/1000:.1f}K tokens per article just for context!")
    print(f"3. Total input: ~{input_tokens/1000:.1f}K tokens per article")
    print(f"4. Output: ~{avg_output_tokens/1000:.1f}K tokens per article")
    print(f"5. Cost per article: ${total_cost:.4f}")
    print("\nRECOMMENDATION:")
    print("   Consider reducing context size (top_k chunks) to lower costs.")
    print("   Current: 7 chunks (~6,260 words)")
    print("   Suggested: 3-5 chunks (~2,500-4,500 words)")


if __name__ == '__main__':
    analyze_token_usage()
