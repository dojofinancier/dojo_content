"""
Upload SEO Articles to Supabase

This script uploads generated SEO articles from JSON files to the Supabase
seo_articles table.

Usage:
    python core/execution/seo_articles/upload_articles.py --course ccvm_1 --market professionals
    python core/execution/seo_articles/upload_articles.py --course ccvm_2 --market professionals
    python core/execution/seo_articles/upload_articles.py --course negp --market professionals
"""

import argparse
import json
import os
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

from supabase import create_client, Client


# Valid target markets
VALID_MARKETS = ['investors', 'founders', 'professionals']


def get_supabase_client() -> Client:
    """Initialize Supabase client."""
    url = os.getenv('SUPABASE_URL')
    key = os.getenv('SUPABASE_KEY')
    
    if not url or not key:
        raise ValueError("SUPABASE_URL and SUPABASE_KEY must be set in environment")
    
    return create_client(url, key)


def generate_slug(title: str) -> str:
    """Generate SEO-friendly slug from title using NFD normalization."""
    # Step 1: Normalize to NFD (decomposed form)
    slug = unicodedata.normalize('NFD', title)
    
    # Step 2: Remove combining marks (diacritics)
    slug = ''.join(c for c in slug if unicodedata.category(c) != 'Mn')
    
    # Step 3: Convert to lowercase
    slug = slug.lower()
    
    # Step 4: Replace spaces and special chars with hyphens
    slug = re.sub(r'[^a-z0-9]+', '-', slug)
    
    # Step 5: Remove leading/trailing hyphens
    slug = re.sub(r'^-+|-+$', '', slug)
    
    # Step 6: Limit length
    return slug[:100]


def load_articles_from_json(json_path: Path) -> List[Dict]:
    """Load articles from JSON file."""
    with open(json_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def prepare_article_for_db(article: Dict, course: str, target_market: str) -> Dict:
    """
    Prepare article data for database insertion.
    
    Args:
        article: Article data from JSON
        course: Course name (ccvm_1, ccvm_2, negp)
        target_market: Target market (investors, founders, professionals)
    
    Returns:
        Dict ready for Supabase insertion
    """
    # Get or generate slug
    slug = article.get('slug')
    if not slug:
        # Generate from H1 or title
        title_for_slug = article.get('h1') or article.get('title') or article.get('target_keyword', '')
        slug = generate_slug(title_for_slug)
    
    # Ensure slug is unique by appending course if needed
    if not slug.startswith(course.replace('_', '-')):
        slug = f"{course.replace('_', '-')}-{slug}"
    
    # Prepare database record
    # Use slug as id since the database requires id but has no default
    db_record = {
        'id': slug,  # Use slug as id (slug is unique, and id is required)
        'slug': slug,
        'course': course,
        'source_module': article.get('source_module'),
        
        # Content
        'title': article.get('h1') or article.get('title', ''),
        'h1': article.get('h1', ''),
        'content': article.get('content', ''),
        'excerpt': article.get('excerpt', ''),
        'meta_description': article.get('meta_description', ''),
        
        # SEO
        'target_keyword': article.get('target_keyword', ''),
        'secondary_keywords': article.get('secondary_keywords', []),
        'tags': article.get('tags', []),
        'category': article.get('category', ''),
        
        # Metrics
        'word_count': article.get('actual_word_count') or article.get('word_count', 0),
        
        # Target Market (NEW)
        'target_market': target_market,
        
        # Status
        'status': 'generated',
        
        # Publishing (not published yet)
        'published': False,
        'is_indexable': False,
        
        # Timestamps
        'created_at': datetime.utcnow().isoformat(),
        'updated_at': datetime.utcnow().isoformat()
    }
    
    return db_record


def upload_articles(
    supabase: Client,
    articles: List[Dict],
    course: str,
    target_market: str,
    upsert: bool = True
) -> Dict:
    """
    Upload articles to Supabase.
    
    Args:
        supabase: Supabase client
        articles: List of article dicts
        course: Course name
        target_market: Target market
        upsert: If True, update existing articles; if False, skip duplicates
    
    Returns:
        Dict with upload statistics
    """
    stats = {
        'total': len(articles),
        'uploaded': 0,
        'updated': 0,
        'skipped': 0,
        'failed': 0,
        'errors': []
    }
    
    for i, article in enumerate(articles, 1):
        try:
            db_record = prepare_article_for_db(article, course, target_market)
            slug = db_record['slug']
            
            # Check if already exists
            existing = supabase.table('seo_articles').select('id, slug').eq('slug', slug).execute()
            
            if existing.data:
                if upsert:
                    # Update existing
                    db_record['updated_at'] = datetime.utcnow().isoformat()
                    result = supabase.table('seo_articles').update(db_record).eq('slug', slug).execute()
                    if result.data:
                        stats['updated'] += 1
                        print(f"  [{i}/{len(articles)}] Updated: {slug[:60]}...")
                    else:
                        stats['failed'] += 1
                        stats['errors'].append(f"Failed to update: {slug}")
                else:
                    stats['skipped'] += 1
                    print(f"  [{i}/{len(articles)}] Skipped (exists): {slug[:60]}...")
            else:
                # Insert new - id is already set to slug in db_record
                result = supabase.table('seo_articles').insert(db_record).execute()
                if result.data:
                    stats['uploaded'] += 1
                    print(f"  [{i}/{len(articles)}] Uploaded: {slug[:60]}...")
                else:
                    stats['failed'] += 1
                    stats['errors'].append(f"Failed to insert: {slug}")
                    
        except Exception as e:
            stats['failed'] += 1
            error_msg = str(e)[:100]
            stats['errors'].append(f"Article {i}: {error_msg}")
            print(f"  [{i}/{len(articles)}] ERROR: {error_msg}")
    
    return stats


def main():
    parser = argparse.ArgumentParser(
        description='Upload SEO articles to Supabase'
    )
    parser.add_argument(
        '--course',
        required=True,
        help='Course name (ccvm_1, ccvm_2, negp)'
    )
    parser.add_argument(
        '--market',
        required=True,
        choices=VALID_MARKETS,
        help='Target market (investors, founders, professionals)'
    )
    parser.add_argument(
        '--input',
        help='Input JSON file path (default: courses/{course}/output/seo_articles/articles_{course}.json)'
    )
    parser.add_argument(
        '--upsert',
        action='store_true',
        default=True,
        help='Update existing articles (default: True)'
    )
    parser.add_argument(
        '--skip-existing',
        action='store_true',
        help='Skip existing articles instead of updating'
    )
    parser.add_argument(
        '--base-path',
        help='Base path to project'
    )
    
    args = parser.parse_args()
    
    # Determine base path
    if args.base_path:
        base_path = Path(args.base_path)
    else:
        script_path = Path(__file__).resolve()
        base_path = script_path.parent.parent.parent.parent
    
    # Determine input file
    if args.input:
        input_path = Path(args.input)
    else:
        input_path = base_path / 'courses' / args.course / 'output' / 'seo_articles' / f'articles_{args.course}.json'
    
    print(f"Course: {args.course}")
    print(f"Target Market: {args.market}")
    print(f"Input file: {input_path}")
    
    # Check input file exists
    if not input_path.exists():
        print(f"Error: Input file not found: {input_path}")
        return 1
    
    # Load articles
    print(f"\nLoading articles from {input_path}...")
    articles = load_articles_from_json(input_path)
    print(f"Loaded {len(articles)} articles")
    
    if not articles:
        print("No articles to upload.")
        return 0
    
    # Initialize Supabase
    print("\nConnecting to Supabase...")
    try:
        supabase = get_supabase_client()
    except ValueError as e:
        print(f"Error: {e}")
        return 1
    
    # Upload articles
    print(f"\nUploading articles to seo_articles table...")
    upsert = not args.skip_existing
    stats = upload_articles(supabase, articles, args.course, args.market, upsert=upsert)
    
    # Print summary
    print("\n" + "=" * 60)
    print("UPLOAD SUMMARY")
    print("=" * 60)
    print(f"  Total articles: {stats['total']}")
    print(f"  New uploads: {stats['uploaded']}")
    print(f"  Updated: {stats['updated']}")
    print(f"  Skipped: {stats['skipped']}")
    print(f"  Failed: {stats['failed']}")
    
    if stats['errors']:
        print(f"\nErrors:")
        for error in stats['errors'][:10]:  # Show first 10 errors
            print(f"  - {error}")
        if len(stats['errors']) > 10:
            print(f"  ... and {len(stats['errors']) - 10} more errors")
    
    print("=" * 60)
    
    return 0 if stats['failed'] == 0 else 1


if __name__ == '__main__':
    exit(main())
