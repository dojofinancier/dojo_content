"""
SEO Article Generation Orchestrator

This is the main entry point for generating SEO articles from course topics.
It orchestrates the complete pipeline:
1. Extract topics from deep dive questions
2. Generate articles using Supabase context + GPT
3. Validate articles
4. Export results

Usage:
    python core/execution/seo_articles/generate_article_batch.py --course ccvm_2 --required 10
    python core/execution/seo_articles/generate_article_batch.py --course negp --required 5 --model gpt-5-nano
"""

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from cost_tracker import CostTracker
from extract_topics import extract_all_topics, save_topics_csv, print_topic_summary
from generate_articles import (
    load_prompt_template, 
    load_topics_from_csv,
    process_single_topic,
    save_articles_json
)
from validate_articles import validate_articles_batch


def get_base_path() -> Path:
    """Get the project base path."""
    script_path = Path(__file__).resolve()
    return script_path.parent.parent.parent.parent


def ensure_topics_extracted(course: str, base_path: Path) -> Path:
    """
    Ensure topics are extracted from deep dive questions.
    
    Returns:
        Path to topics CSV file
    """
    output_dir = base_path / 'courses' / course / 'output' / 'seo_articles'
    output_dir.mkdir(parents=True, exist_ok=True)
    topics_path = output_dir / f'topics_{course}.csv'
    
    # Check if topics already exist
    if topics_path.exists():
        with open(topics_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            count = sum(1 for _ in reader)
        print(f"Found existing topics file: {topics_path} ({count} topics)")
        return topics_path
    
    # Extract topics
    print(f"\nExtracting topics from deep dive questions...")
    topics = extract_all_topics(course, base_path)
    
    if not topics:
        raise ValueError(f"No topics found for course: {course}")
    
    print_topic_summary(topics)
    save_topics_csv(topics, topics_path)
    
    return topics_path


def run_generation(
    course: str,
    required: int,
    model: str,
    base_path: Path,
    topics_path: Path
) -> Tuple[List[Dict], CostTracker]:
    """
    Run the article generation process.
    
    Returns:
        Tuple of (generated_articles, cost_tracker)
    """
    print(f"\n{'='*60}")
    print(f"ARTICLE GENERATION - {course.upper()}")
    print(f"{'='*60}")
    print(f"Target: {required} articles")
    print(f"Model: {model}")
    print(f"{'='*60}\n")
    
    # Load prompt template
    prompt_template = load_prompt_template(base_path)
    
    # Load topics
    topics = load_topics_from_csv(topics_path)
    
    if len(topics) < required:
        print(f"Warning: Only {len(topics)} topics available, requested {required}")
        required = len(topics)
    
    # Select topics to process
    topics_to_process = topics[:required]
    
    # Initialize tracker
    tracker = CostTracker()
    
    # Generate articles
    articles = []
    failed = []
    
    start_time = time.time()
    
    for i, topic in enumerate(topics_to_process, 1):
        print(f"\n[{i}/{required}] {topic['target_keyword']}")
        
        article, error = process_single_topic(
            topic,
            prompt_template,
            tracker,
            model=model
        )
        
        if article:
            articles.append(article)
            print(f"    [OK] Generated ({article.get('actual_word_count', 0)} words)")
        else:
            failed.append({
                'topic': topic['target_keyword'],
                'slug': topic['slug'],
                'error': error
            })
            print(f"    [FAIL] {error[:50]}...")
        
        # Rate limiting between requests
        if i < required:
            delay = 2.0 if model == 'gpt-5-mini' else 1.0
            time.sleep(delay)
    
    elapsed = time.time() - start_time
    
    # Print generation summary
    print(f"\n{'='*60}")
    print("GENERATION COMPLETE")
    print(f"{'='*60}")
    print(f"  Time: {elapsed/60:.1f} minutes")
    print(f"  Successful: {len(articles)}/{required}")
    print(f"  Failed: {len(failed)}")
    
    if articles:
        avg_words = sum(a.get('actual_word_count', 0) for a in articles) / len(articles)
        print(f"  Average words: {avg_words:.0f}")
    
    return articles, failed, tracker


def run_validation(articles: List[Dict]) -> Tuple[List[Dict], List[Dict], Dict]:
    """
    Run validation on generated articles.
    
    Returns:
        Tuple of (valid_articles, invalid_articles, summary)
    """
    print(f"\n{'='*60}")
    print("VALIDATION")
    print(f"{'='*60}")
    
    valid, invalid, summary = validate_articles_batch(articles)
    
    print(f"  Validated: {summary['valid']}/{summary['total']} ({summary['pass_rate']:.0f}%)")
    
    if invalid:
        print(f"\n  Invalid articles:")
        for article in invalid[:5]:
            issues = article.get('_validation', {}).get('issues', [])
            print(f"    - {article.get('target_keyword', 'Unknown')}: {issues[0] if issues else 'Unknown'}")
        if len(invalid) > 5:
            print(f"    ... and {len(invalid) - 5} more")
    
    return valid, invalid, summary


def save_results(
    course: str,
    base_path: Path,
    valid: List[Dict],
    invalid: List[Dict],
    failed: List[Dict],
    tracker: CostTracker
):
    """Save all results to files."""
    output_dir = base_path / 'courses' / course / 'output' / 'seo_articles'
    output_dir.mkdir(parents=True, exist_ok=True)
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    
    # Save valid articles
    if valid:
        valid_path = output_dir / f'articles_{course}.json'
        with open(valid_path, 'w', encoding='utf-8') as f:
            json.dump(valid, f, ensure_ascii=False, indent=2)
        print(f"\n  Saved {len(valid)} valid articles: {valid_path}")
    
    # Save invalid articles for review
    if invalid:
        invalid_path = output_dir / f'invalid_{course}.json'
        with open(invalid_path, 'w', encoding='utf-8') as f:
            json.dump(invalid, f, ensure_ascii=False, indent=2)
        print(f"  Saved {len(invalid)} invalid articles: {invalid_path}")
    
    # Save failed topics
    if failed:
        failed_path = output_dir / f'failed_{course}.json'
        with open(failed_path, 'w', encoding='utf-8') as f:
            json.dump(failed, f, ensure_ascii=False, indent=2)
        print(f"  Saved {len(failed)} failed topics: {failed_path}")
    
    # Save run summary
    summary_path = output_dir / f'run_summary_{timestamp}.json'
    summary = {
        'timestamp': timestamp,
        'course': course,
        'valid_count': len(valid),
        'invalid_count': len(invalid),
        'failed_count': len(failed),
        'costs': tracker.to_dict()
    }
    with open(summary_path, 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(f"  Saved run summary: {summary_path}")


def export_to_csv(articles: List[Dict], output_path: Path):
    """Export articles to CSV format."""
    if not articles:
        return
    
    fieldnames = [
        'slug', 'title', 'h1', 'target_keyword', 'course', 
        'meta_description', 'category', 'word_count', 'tags'
    ]
    
    with open(output_path, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
        writer.writeheader()
        
        for article in articles:
            row = {
                'slug': article.get('slug', ''),
                'title': article.get('h1', ''),
                'h1': article.get('h1', ''),
                'target_keyword': article.get('target_keyword', ''),
                'course': article.get('course', ''),
                'meta_description': article.get('meta_description', ''),
                'category': article.get('category', ''),
                'word_count': article.get('actual_word_count', article.get('word_count', 0)),
                'tags': ','.join(article.get('tags', []))
            }
            writer.writerow(row)
    
    print(f"  Exported {len(articles)} articles to CSV: {output_path}")


def main():
    parser = argparse.ArgumentParser(
        description='Generate SEO articles from course topics'
    )
    parser.add_argument(
        '--course', 
        required=True,
        help='Course name (ccvm_2, negp)'
    )
    parser.add_argument(
        '--required',
        type=int,
        default=5,
        help='Number of articles to generate (default: 5)'
    )
    parser.add_argument(
        '--model',
        default='gpt-5-mini',
        choices=['gpt-5-mini', 'gpt-5-nano'],
        help='Model to use for generation (default: gpt-5-mini)'
    )
    parser.add_argument(
        '--skip-extract',
        action='store_true',
        help='Skip topic extraction (use existing topics)'
    )
    parser.add_argument(
        '--skip-validation',
        action='store_true',
        help='Skip validation step'
    )
    parser.add_argument(
        '--export-csv',
        action='store_true',
        help='Export results to CSV'
    )
    parser.add_argument(
        '--base-path',
        help='Base path to project (default: auto-detect)'
    )
    
    args = parser.parse_args()
    
    # Get base path
    if args.base_path:
        base_path = Path(args.base_path)
    else:
        base_path = get_base_path()
    
    print(f"\n{'='*60}")
    print("SEO ARTICLE GENERATION PIPELINE")
    print(f"{'='*60}")
    print(f"Base path: {base_path}")
    print(f"Course: {args.course}")
    print(f"Target articles: {args.required}")
    print(f"Model: {args.model}")
    print(f"{'='*60}")
    
    # Check environment
    if not os.getenv('OPENAI_API_KEY'):
        print("\n[ERROR] OPENAI_API_KEY not set in environment")
        return 1
    
    if not os.getenv('SUPABASE_URL') or not os.getenv('SUPABASE_KEY'):
        print("\n[WARNING] SUPABASE_URL or SUPABASE_KEY not set")
        print("   Context retrieval may not work properly")
    
    try:
        # Step 1: Ensure topics are extracted
        print("\n[Step 1] Topic Extraction")
        topics_path = ensure_topics_extracted(args.course, base_path)
        
        # Step 2: Generate articles
        print("\n[Step 2] Article Generation")
        articles, failed, tracker = run_generation(
            course=args.course,
            required=args.required,
            model=args.model,
            base_path=base_path,
            topics_path=topics_path
        )
        
        if not articles:
            print("\n[ERROR] No articles generated successfully")
            tracker.print_summary()
            return 1
        
        # Step 3: Validation
        if args.skip_validation:
            print("\n[Step 3] Validation (SKIPPED)")
            valid = articles
            invalid = []
        else:
            print("\n[Step 3] Validation")
            valid, invalid, val_summary = run_validation(articles)
        
        # Step 4: Save results
        print("\n[Step 4] Saving Results")
        save_results(args.course, base_path, valid, invalid, failed, tracker)
        
        # Step 5: Export to CSV (optional)
        if args.export_csv and valid:
            output_dir = base_path / 'courses' / args.course / 'output' / 'seo_articles'
            csv_path = output_dir / f'articles_{args.course}.csv'
            export_to_csv(valid, csv_path)
        
        # Print final summary
        print(f"\n{'='*60}")
        print("PIPELINE COMPLETE")
        print(f"{'='*60}")
        print(f"  Generated: {len(articles)}")
        print(f"  Validated: {len(valid)}")
        print(f"  Invalid: {len(invalid)}")
        print(f"  Failed: {len(failed)}")
        
        tracker.print_summary()
        
        return 0
        
    except Exception as e:
        print(f"\n[ERROR] {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
