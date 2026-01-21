"""
Analyze Cost Log - Detailed Token Usage Analysis

This script analyzes the detailed cost log JSON files to understand
actual token usage patterns.
"""

import json
from pathlib import Path
from collections import defaultdict


def analyze_cost_log(log_path: Path):
    """Analyze a cost log file."""
    
    with open(log_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    print("=" * 70)
    print("COST LOG ANALYSIS")
    print("=" * 70)
    print(f"\nLog file: {log_path.name}")
    print(f"Total API calls: {data.get('total_calls', len(data.get('api_calls', [])))}")
    
    # Token summary
    tokens = data.get('tokens', {})
    costs = data.get('costs', {})
    
    print(f"\nTOKEN SUMMARY:")
    print(f"  GPT-5-mini Input:  {tokens.get('gpt5_mini_input', 0):>10,} tokens = ${costs.get('gpt5_mini_input', 0):.4f}")
    print(f"  GPT-5-mini Output: {tokens.get('gpt5_mini_output', 0):>10,} tokens = ${costs.get('gpt5_mini_output', 0):.4f}")
    print(f"  Embeddings:        {tokens.get('embedding', 0):>10,} tokens = ${costs.get('embedding', 0):.4f}")
    print(f"  TOTAL:             {tokens.get('total', 0):>10,} tokens = ${costs.get('total', 0):.4f}")
    
    # Analyze API calls
    api_calls = data.get('api_calls', [])
    
    if not api_calls:
        print("\nNo API calls logged (all articles were skipped)")
        return
    
    # Separate by call type
    chat_calls = [c for c in api_calls if c['call_type'] == 'chat']
    embedding_calls = [c for c in api_calls if c['call_type'] == 'embedding']
    
    print(f"\nAPI CALL BREAKDOWN:")
    print(f"  Chat completions: {len(chat_calls)}")
    print(f"  Embeddings:       {len(embedding_calls)}")
    
    if chat_calls:
        print(f"\nCHAT COMPLETION ANALYSIS:")
        input_tokens = [c['input_tokens'] for c in chat_calls]
        output_tokens = [c['output_tokens'] for c in chat_calls]
        total_tokens = [c['total_tokens'] for c in chat_calls]
        
        print(f"  Articles generated: {len(chat_calls)}")
        print(f"  Input tokens:")
        print(f"    Min:  {min(input_tokens):>8,}")
        print(f"    Max:  {max(input_tokens):>8,}")
        print(f"    Avg:  {sum(input_tokens)/len(input_tokens):>8,.0f}")
        print(f"    Total: {sum(input_tokens):>8,}")
        
        print(f"  Output tokens:")
        print(f"    Min:  {min(output_tokens):>8,}")
        print(f"    Max:  {max(output_tokens):>8,}")
        print(f"    Avg:  {sum(output_tokens)/len(output_tokens):>8,.0f}")
        print(f"    Total: {sum(output_tokens):>8,}")
        
        print(f"  Total tokens per article:")
        print(f"    Min:  {min(total_tokens):>8,}")
        print(f"    Max:  {max(total_tokens):>8,}")
        print(f"    Avg:  {sum(total_tokens)/len(total_tokens):>8,.0f}")
        
        # Cost per article
        avg_input_cost = (sum(input_tokens)/len(input_tokens) / 1_000_000) * 0.25
        avg_output_cost = (sum(output_tokens)/len(output_tokens) / 1_000_000) * 2.00
        avg_total_cost = avg_input_cost + avg_output_cost
        print(f"\n  Cost per article:")
        print(f"    Input:  ${avg_input_cost:.4f}")
        print(f"    Output: ${avg_output_cost:.4f}")
        print(f"    Total:  ${avg_total_cost:.4f}")
        
        # Context analysis
        context_words = [c.get('context', {}).get('context_words', 0) for c in chat_calls if c.get('context', {}).get('context_words')]
        if context_words:
            print(f"\n  Context size (words):")
            print(f"    Min:  {min(context_words):>8,}")
            print(f"    Max:  {max(context_words):>8,}")
            print(f"    Avg:  {sum(context_words)/len(context_words):>8,.0f}")
    
    if embedding_calls:
        print(f"\nEMBEDDING ANALYSIS:")
        embedding_tokens = [c['input_tokens'] for c in embedding_calls]
        print(f"  Total calls: {len(embedding_calls)}")
        print(f"  Tokens per call:")
        print(f"    Min:  {min(embedding_tokens):>8,}")
        print(f"    Max:  {max(embedding_tokens):>8,}")
        print(f"    Avg:  {sum(embedding_tokens)/len(embedding_tokens):>8,.0f}")
        print(f"    Total: {sum(embedding_tokens):>8,}")
    
    # Per-module analysis
    if chat_calls:
        module_stats = defaultdict(lambda: {'count': 0, 'input_tokens': [], 'output_tokens': []})
        for c in chat_calls:
            module = c.get('context', {}).get('module', 'unknown')
            module_stats[module]['count'] += 1
            module_stats[module]['input_tokens'].append(c['input_tokens'])
            module_stats[module]['output_tokens'].append(c['output_tokens'])
        
        print(f"\nPER-MODULE ANALYSIS:")
        for module in sorted(module_stats.keys()):
            stats = module_stats[module]
            avg_input = sum(stats['input_tokens']) / len(stats['input_tokens'])
            avg_output = sum(stats['output_tokens']) / len(stats['output_tokens'])
            print(f"  Module {module}: {stats['count']} articles")
            print(f"    Avg input:  {avg_input:,.0f} tokens")
            print(f"    Avg output: {avg_output:,.0f} tokens")
    
    print("\n" + "=" * 70)


def main():
    import sys
    from pathlib import Path
    
    if len(sys.argv) > 1:
        log_path = Path(sys.argv[1])
    else:
        # Find latest cost log
        base_path = Path(__file__).parent.parent.parent.parent
        log_files = list((base_path / 'courses' / 'ccvm_2' / 'output' / 'seo_articles').glob('cost_log_*.json'))
        if not log_files:
            print("No cost log files found")
            return
        log_path = max(log_files, key=lambda p: p.stat().st_mtime)
        print(f"Using latest log: {log_path.name}\n")
    
    if not log_path.exists():
        print(f"Cost log not found: {log_path}")
        return
    
    analyze_cost_log(log_path)


if __name__ == '__main__':
    main()
