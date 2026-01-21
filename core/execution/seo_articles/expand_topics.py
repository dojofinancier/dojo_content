"""
Expand Topics for SEO Article Generation

This script takes the unique topics extracted from deep dives and
expands them to a target count by applying different title templates.

Usage:
    python core/execution/seo_articles/expand_topics.py --course ccvm_1 --target 100
"""

import argparse
import csv
import unicodedata
import re
from pathlib import Path


def generate_slug(title: str) -> str:
    """Generate SEO-friendly slug from title."""
    slug = unicodedata.normalize('NFD', title)
    slug = ''.join(c for c in slug if unicodedata.category(c) != 'Mn')
    slug = slug.lower()
    slug = re.sub(r'[^a-z0-9]+', '-', slug)
    slug = re.sub(r'^-+|-+$', '', slug)
    return slug[:100]


TITLE_TEMPLATES = [
    "Comprendre {kw} : Guide Complet pour Investisseurs",
    "{kw} Expliqué : Ce Que Tout Professionnel Doit Savoir",
    "Guide Pratique : {kw} en Finance Canadienne",
    "{kw} : Définition, Fonctionnement et Stratégies",
    "Tout Savoir sur {kw} : Guide Expert"
]


def main():
    parser = argparse.ArgumentParser(description='Expand topics for SEO articles')
    parser.add_argument('--course', required=True, help='Course name (ccvm_1, ccvm_2, negp)')
    parser.add_argument('--target', type=int, default=100, help='Target number of topics')
    parser.add_argument('--base-path', help='Base path to project')
    
    args = parser.parse_args()
    
    # Determine base path
    if args.base_path:
        base_path = Path(args.base_path)
    else:
        script_path = Path(__file__).resolve()
        base_path = script_path.parent.parent.parent.parent
    
    # Load existing topics
    topics_path = base_path / 'courses' / args.course / 'output' / 'seo_articles' / f'topics_{args.course}.csv'
    
    if not topics_path.exists():
        print(f"Error: Topics file not found: {topics_path}")
        print("Run extract_topics.py first.")
        return
    
    original_topics = []
    with open(topics_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            original_topics.append(dict(row))
    
    print(f"Loaded {len(original_topics)} topics from {topics_path}")
    
    # Get unique keywords
    unique_keywords = []
    seen = set()
    for t in original_topics:
        kw = t['target_keyword']
        if kw not in seen:
            seen.add(kw)
            unique_keywords.append({
                'keyword': kw,
                'module': t['module'],
                'course': t['course'],
                'source_file': t.get('source_file', '')
            })
    
    print(f"Found {len(unique_keywords)} unique keywords")
    
    # Expand topics
    expanded_topics = []
    seen_slugs = set()
    
    # First pass: one article per keyword with first template
    for kw_data in unique_keywords:
        kw = kw_data['keyword']
        title = TITLE_TEMPLATES[0].format(kw=kw)
        slug = generate_slug(title)
        
        if slug not in seen_slugs:
            seen_slugs.add(slug)
            expanded_topics.append({
                'title': title,
                'slug': slug,
                'target_keyword': kw,
                'course': kw_data['course'],
                'module': kw_data['module'],
                'source': 'deep_dive',
                'source_file': kw_data['source_file']
            })
    
    # Additional passes: add more variations to reach target
    template_idx = 1
    while len(expanded_topics) < args.target and template_idx < len(TITLE_TEMPLATES):
        for kw_data in unique_keywords:
            if len(expanded_topics) >= args.target:
                break
            kw = kw_data['keyword']
            title = TITLE_TEMPLATES[template_idx].format(kw=kw)
            slug = generate_slug(title)
            
            if slug not in seen_slugs:
                seen_slugs.add(slug)
                expanded_topics.append({
                    'title': title,
                    'slug': slug,
                    'target_keyword': kw,
                    'course': kw_data['course'],
                    'module': kw_data['module'],
                    'source': 'deep_dive',
                    'source_file': kw_data['source_file']
                })
        template_idx += 1
    
    # Save expanded topics
    with open(topics_path, 'w', encoding='utf-8', newline='') as f:
        fieldnames = ['title', 'slug', 'target_keyword', 'course', 'module', 'source', 'source_file']
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(expanded_topics)
    
    print(f"\nSaved {len(expanded_topics)} topics to {topics_path}")
    print(f"\nFirst 10 topics:")
    for t in expanded_topics[:10]:
        kw = t['target_keyword']
        display = kw[:50] + ('...' if len(kw) > 50 else '')
        print(f"  Module {t['module']}: {display}")


if __name__ == '__main__':
    main()
