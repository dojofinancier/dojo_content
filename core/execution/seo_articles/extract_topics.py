"""
Extract Topics from Deep Dive Questions

This script extracts unique article topics from existing deep dive questions
to use as seeds for SEO article generation.

Usage:
    python core/execution/seo_articles/extract_topics.py --course ccvm_2
    python core/execution/seo_articles/extract_topics.py --course negp --output topics_negp.csv
"""

import argparse
import csv
import json
import os
import re
import unicodedata
from pathlib import Path
from typing import Dict, List, Set
from collections import defaultdict


def generate_slug(title: str) -> str:
    """
    Generate SEO-friendly slug from title.
    Uses NFD normalization to properly handle French accents.
    """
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


def extract_module_num(module_str: str) -> int:
    """Extract module number from 'Module X' string."""
    match = re.search(r'Module\s*(\d+)', module_str, re.IGNORECASE)
    if match:
        return int(match.group(1))
    return 0


def normalize_topic(topic: str) -> str:
    """Normalize topic for comparison (lowercase, no accents, trimmed)."""
    normalized = unicodedata.normalize('NFD', topic.lower().strip())
    normalized = ''.join(c for c in normalized if unicodedata.category(c) != 'Mn')
    return normalized


def generate_article_title(topic: str, variant: int = 0) -> str:
    """Generate an SEO-friendly article title from a topic."""
    title_templates = [
        f"Comprendre {topic} : Guide Complet pour Investisseurs",
        f"{topic} Expliqué : Ce Que Tout Professionnel Doit Savoir",
        f"Guide Pratique : {topic} en Finance Canadienne",
        f"{topic} : Définition, Fonctionnement et Stratégies",
        f"Tout Savoir sur {topic} : Guide Expert"
    ]
    return title_templates[variant % len(title_templates)]


def extract_topics_from_csv(csv_path: Path) -> List[Dict]:
    """Extract topics from a single deep dive CSV or JSON file."""
    topics = []
    
    if not csv_path.exists():
        print(f"  Warning: File not found: {csv_path}")
        return topics
    
    try:
        with open(csv_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Check if it's JSON format (starts with '{')
        content_stripped = content.strip()
        if content_stripped.startswith('{'):
            # Parse as JSON
            data = json.loads(content_stripped)
            questions = data.get('questions', [])
            for q in questions:
                topic = q.get('Topic', '').strip()
                module = q.get('Module', '').strip()
                
                if topic and module:
                    topics.append({
                        'topic': topic,
                        'module': module,
                        'module_num': extract_module_num(module),
                        'source_file': csv_path.name
                    })
        else:
            # Parse as CSV
            import io
            f = io.StringIO(content)
            reader = csv.DictReader(f)
            for row in reader:
                topic = row.get('Topic', '').strip()
                module = row.get('Module', '').strip()
                
                if topic and module:
                    topics.append({
                        'topic': topic,
                        'module': module,
                        'module_num': extract_module_num(module),
                        'source_file': csv_path.name
                    })
    except Exception as e:
        print(f"  Error reading {csv_path}: {e}")
    
    return topics


def extract_all_topics(course: str, base_path: Path) -> List[Dict]:
    """Extract all unique topics from deep dive CSVs for a course."""
    deep_dive_dir = base_path / 'courses' / course / 'output' / 'deep_dive'
    
    if not deep_dive_dir.exists():
        print(f"Error: Deep dive directory not found: {deep_dive_dir}")
        return []
    
    all_topics = []
    seen_normalized = set()
    
    # Find all CSV files
    csv_files = sorted(deep_dive_dir.glob('deep_dive_module_*.csv'))
    
    if not csv_files:
        # Try the combined file
        combined_file = deep_dive_dir / 'deep_dive_all_modules.csv'
        if combined_file.exists():
            csv_files = [combined_file]
    
    print(f"\nFound {len(csv_files)} deep dive CSV files for {course}")
    
    for csv_file in csv_files:
        print(f"  Processing: {csv_file.name}")
        topics = extract_topics_from_csv(csv_file)
        
        for topic_data in topics:
            normalized = normalize_topic(topic_data['topic'])
            
            # Skip duplicates
            if normalized in seen_normalized:
                continue
            
            seen_normalized.add(normalized)
            
            # Generate article metadata
            title = generate_article_title(topic_data['topic'])
            slug = generate_slug(title)
            
            all_topics.append({
                'title': title,
                'slug': slug,
                'target_keyword': topic_data['topic'],
                'course': course,
                'module': topic_data['module_num'],
                'source': 'deep_dive',
                'source_file': topic_data['source_file']
            })
    
    return all_topics


def save_topics_csv(topics: List[Dict], output_path: Path):
    """Save extracted topics to CSV file."""
    if not topics:
        print("No topics to save.")
        return
    
    fieldnames = ['title', 'slug', 'target_keyword', 'course', 'module', 'source', 'source_file']
    
    with open(output_path, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(topics)
    
    print(f"\nSaved {len(topics)} topics to: {output_path}")


def safe_print(text: str):
    """Print text, replacing problematic characters for console."""
    try:
        print(text)
    except UnicodeEncodeError:
        # Replace problematic chars and try again
        safe_text = text.encode('ascii', 'replace').decode('ascii')
        print(safe_text)


def print_topic_summary(topics: List[Dict]):
    """Print summary of extracted topics."""
    if not topics:
        return
    
    # Group by module
    by_module = defaultdict(list)
    for t in topics:
        by_module[t['module']].append(t['target_keyword'])
    
    print("\n" + "=" * 60)
    print("TOPIC EXTRACTION SUMMARY")
    print("=" * 60)
    print(f"Total unique topics: {len(topics)}")
    print(f"Modules covered: {len(by_module)}")
    print("\nTopics per module:")
    
    for module_num in sorted(by_module.keys()):
        topic_list = by_module[module_num]
        print(f"  Module {module_num}: {len(topic_list)} topics")
        for topic in topic_list[:3]:  # Show first 3
            display = topic[:50] + ('...' if len(topic) > 50 else '')
            safe_print(f"    - {display}")
        if len(topic_list) > 3:
            print(f"    ... and {len(topic_list) - 3} more")
    
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description='Extract article topics from deep dive questions'
    )
    parser.add_argument(
        '--course', 
        required=True,
        help='Course name (e.g., ccvm_2, negp)'
    )
    parser.add_argument(
        '--output',
        help='Output CSV file path (default: topics_{course}.csv)'
    )
    parser.add_argument(
        '--base-path',
        default=None,
        help='Base path to project (default: auto-detect)'
    )
    
    args = parser.parse_args()
    
    # Determine base path
    if args.base_path:
        base_path = Path(args.base_path)
    else:
        # Auto-detect from script location
        script_path = Path(__file__).resolve()
        base_path = script_path.parent.parent.parent.parent  # core/execution/seo_articles -> root
    
    print(f"Base path: {base_path}")
    print(f"Course: {args.course}")
    
    # Extract topics
    topics = extract_all_topics(args.course, base_path)
    
    if not topics:
        print("No topics extracted. Check that deep dive CSVs exist.")
        return
    
    # Print summary
    print_topic_summary(topics)
    
    # Determine output path
    if args.output:
        output_path = Path(args.output)
    else:
        output_dir = base_path / 'courses' / args.course / 'output' / 'seo_articles'
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f'topics_{args.course}.csv'
    
    # Save to CSV
    save_topics_csv(topics, output_path)


if __name__ == '__main__':
    main()
