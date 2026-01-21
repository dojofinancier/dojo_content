"""
Test Token Tracking - Generate 10 specific articles

This script generates 10 articles that haven't been created yet
to test the enhanced token tracking.
"""

import json
import csv
from pathlib import Path
from generate_articles import (
    load_prompt_template,
    process_single_topic,
    load_topics_from_csv,
    save_articles_json,
    CostTracker
)
from dotenv import load_dotenv
import time

load_dotenv()


def main():
    base_path = Path(__file__).parent.parent.parent.parent
    
    # Load topics
    topics_path = base_path / 'courses' / 'ccvm_2' / 'output' / 'seo_articles' / f'topics_ccvm_2.csv'
    all_topics = load_topics_from_csv(topics_path)
    
    # Load existing articles to find missing ones
    articles_path = base_path / 'courses' / 'ccvm_2' / 'output' / 'seo_articles' / 'articles_ccvm_2.json'
    existing_slugs = set()
    if articles_path.exists():
        with open(articles_path, 'r', encoding='utf-8') as f:
            existing_articles = json.load(f)
            existing_slugs = {a.get('slug', '') for a in existing_articles}
    
    # Find topics that haven't been generated
    missing_topics = [t for t in all_topics if t.get('slug', '') not in existing_slugs]
    
    # Take first 10
    test_topics = missing_topics[:10]
    
    print(f"Found {len(missing_topics)} missing topics")
    print(f"Generating first 10 for testing:\n")
    for i, topic in enumerate(test_topics, 1):
        kw_safe = topic['target_keyword'].encode('ascii', 'replace').decode('ascii')
        print(f"  {i}. {kw_safe}")
    
    # Load prompt template
    prompt_template = load_prompt_template(base_path)
    
    # Initialize tracker
    tracker = CostTracker()
    
    # Load existing articles
    articles = []
    if articles_path.exists():
        with open(articles_path, 'r', encoding='utf-8') as f:
            articles = json.load(f)
    
    # Generate the 10 test articles
    print(f"\nGenerating {len(test_topics)} articles...\n")
    
    for i, topic in enumerate(test_topics, 1):
        article_index = len(articles) + i
        kw_safe = topic['target_keyword'].encode('ascii', 'replace').decode('ascii')
        print(f"\n[{i}/{len(test_topics)}] {kw_safe}")
        
        article, error = process_single_topic(
            topic,
            prompt_template,
            tracker,
            model='gpt-5-mini',
            article_index=article_index
        )
        
        if article:
            articles.append(article)
            print(f"  [OK] Generated successfully")
        else:
            error_safe = str(error).encode('ascii', 'replace').decode('ascii')
            print(f"  [FAIL] Failed: {error_safe}")
        
        # Rate limiting
        if i < len(test_topics):
            time.sleep(1.5)
    
    # Save articles
    if articles:
        save_articles_json(articles, articles_path)
    
    # Save cost log
    output_dir = base_path / 'courses' / 'ccvm_2' / 'output' / 'seo_articles'
    from datetime import datetime
    cost_log_path = output_dir / f'cost_log_test_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
    tracker.save_log(str(cost_log_path))
    print(f"\nSaved cost log to: {cost_log_path}")
    
    # Print summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    print(f"  Articles generated: {len([a for a in articles if a])}")
    tracker.print_summary()
    
    # Analyze the cost log
    print("\n" + "=" * 60)
    print("DETAILED ANALYSIS")
    print("=" * 60)
    from analyze_cost_log import analyze_cost_log
    analyze_cost_log(cost_log_path)


if __name__ == '__main__':
    main()
