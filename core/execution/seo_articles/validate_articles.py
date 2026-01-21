"""
Validate SEO Articles (Rule-Based)

This script performs rule-based validation on generated articles.
No AI calls are made - this is pure deterministic validation.

Usage:
    python core/execution/seo_articles/validate_articles.py --course ccvm_2
    python core/execution/seo_articles/validate_articles.py --input articles.json
"""

import argparse
import json
import re
from pathlib import Path
from typing import Dict, List, Tuple
from dataclasses import dataclass, field


@dataclass
class ValidationResult:
    """Result of validating a single article."""
    slug: str
    title: str
    is_valid: bool
    issues: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    metrics: Dict = field(default_factory=dict)


def count_words(text: str) -> int:
    """Count words in text, excluding markdown syntax."""
    clean = re.sub(r'[#*`\[\]()]', '', text)
    clean = re.sub(r'\s+', ' ', clean)
    return len(clean.split())


def validate_word_count(content: str, min_words: int = 800, target_min: int = 1200) -> Tuple[bool, str, int]:
    """
    Validate word count.
    
    Returns:
        Tuple of (is_error, message, actual_count)
    """
    actual = count_words(content)
    
    if actual < min_words:
        return True, f"Too short: {actual} words (minimum {min_words})", actual
    elif actual < target_min:
        return False, f"Below target: {actual} words (target {target_min}+)", actual
    
    return False, "", actual


def validate_structure(content: str) -> Tuple[List[str], List[str], Dict]:
    """
    Validate article structure.
    
    Returns:
        Tuple of (errors, warnings, metrics)
    """
    errors = []
    warnings = []
    metrics = {}
    
    # Count headings
    h1_count = len(re.findall(r'^# [^#]', content, re.MULTILINE))
    h2_count = len(re.findall(r'^## [^#]', content, re.MULTILINE))
    h3_count = len(re.findall(r'^### [^#]', content, re.MULTILINE))
    
    metrics['h1_count'] = h1_count
    metrics['h2_count'] = h2_count
    metrics['h3_count'] = h3_count
    
    # H1 in markdown content (should be 0 or 1, usually in h1 field)
    if h1_count > 1:
        warnings.append(f"Multiple H1 headings in content: {h1_count}")
    
    # H2 sections
    if h2_count < 4:
        errors.append(f"Not enough H2 sections: {h2_count} (minimum 4)")
    elif h2_count < 6:
        warnings.append(f"Few H2 sections: {h2_count} (target 8-12)")
    elif h2_count > 15:
        warnings.append(f"Too many H2 sections: {h2_count} (may be too long)")
    
    # H3 subsections (at least 1 per H2)
    if h3_count < h2_count:
        warnings.append(f"Few H3 subsections: {h3_count} (expecting ~{h2_count}+)")
    
    # Check for FAQ section
    has_faq = bool(re.search(r'## FAQ|## Questions [Ff]réquentes', content))
    metrics['has_faq'] = has_faq
    if not has_faq:
        warnings.append("No FAQ section found")
    
    # Check for conclusion
    has_conclusion = bool(re.search(r'## Conclusion', content))
    metrics['has_conclusion'] = has_conclusion
    if not has_conclusion:
        warnings.append("No Conclusion section found")
    
    return errors, warnings, metrics


def validate_seo(article: Dict, keyword: str) -> Tuple[List[str], List[str], Dict]:
    """
    Validate SEO elements.
    
    Returns:
        Tuple of (errors, warnings, metrics)
    """
    errors = []
    warnings = []
    metrics = {}
    
    content = article.get('content', '')
    h1 = article.get('h1', '')
    meta_desc = article.get('meta_description', '')
    
    # H1 validation
    if not h1:
        errors.append("Missing H1 field")
    elif len(h1) < 20:
        errors.append(f"H1 too short: {len(h1)} chars (minimum 20)")
    elif len(h1) > 80:
        warnings.append(f"H1 too long: {len(h1)} chars (target 60-70)")
    
    metrics['h1_length'] = len(h1)
    
    # Meta description validation
    if not meta_desc:
        errors.append("Missing meta description")
    elif len(meta_desc) < 80:
        errors.append(f"Meta description too short: {len(meta_desc)} chars (minimum 80)")
    elif len(meta_desc) < 120 or len(meta_desc) > 180:
        warnings.append(f"Meta description length: {len(meta_desc)} chars (target 140-165)")
    
    metrics['meta_desc_length'] = len(meta_desc)
    
    # Keyword presence
    keyword_lower = keyword.lower()
    content_lower = content.lower()
    h1_lower = h1.lower()
    meta_lower = meta_desc.lower()
    
    keyword_in_content = keyword_lower in content_lower
    keyword_in_h1 = keyword_lower in h1_lower
    keyword_in_meta = keyword_lower in meta_lower
    
    metrics['keyword_in_content'] = keyword_in_content
    metrics['keyword_in_h1'] = keyword_in_h1
    metrics['keyword_in_meta'] = keyword_in_meta
    
    if not keyword_in_content:
        errors.append(f"Target keyword '{keyword}' not found in content")
    
    if not keyword_in_h1:
        warnings.append(f"Target keyword not in H1")
    
    if not keyword_in_meta:
        warnings.append(f"Target keyword not in meta description")
    
    # Keyword density (approximate)
    word_count = count_words(content)
    keyword_count = content_lower.count(keyword_lower)
    if word_count > 0:
        density = (keyword_count * len(keyword.split())) / word_count * 100
        metrics['keyword_density'] = round(density, 2)
        
        if density < 0.5:
            warnings.append(f"Low keyword density: {density:.1f}% (target 1-2%)")
        elif density > 3:
            warnings.append(f"High keyword density: {density:.1f}% (may be over-optimized)")
    
    return errors, warnings, metrics


def validate_content_quality(content: str) -> Tuple[List[str], List[str]]:
    """
    Validate content quality.
    
    Returns:
        Tuple of (errors, warnings)
    """
    errors = []
    warnings = []
    
    # Check for placeholders
    placeholder_patterns = [
        (r'\[INSERT.*?\]', "INSERT placeholder"),
        (r'\[TODO.*?\]', "TODO placeholder"),
        (r'\{.*?YOUR.*?\}', "YOUR placeholder"),
        (r'Lorem ipsum', "Lorem ipsum text"),
        (r'XXXX', "XXXX placeholder"),
        (r'\[À COMPLÉTER\]', "À COMPLÉTER placeholder"),
    ]
    
    for pattern, desc in placeholder_patterns:
        if re.search(pattern, content, re.IGNORECASE):
            errors.append(f"Placeholder found: {desc}")
    
    # Check for text source references (should be self-contained)
    source_patterns = [
        (r'selon le texte', "Reference to source text"),
        (r'dans le texte', "Reference to source text"),
        (r'le texte mentionne', "Reference to source text"),
        (r'comme mentionné', "Reference to previous mention"),
    ]
    
    for pattern, desc in source_patterns:
        if re.search(pattern, content, re.IGNORECASE):
            warnings.append(f"{desc}: '{pattern}'")
    
    # Check for empty sections
    empty_section = re.search(r'^##[^#\n]+\n\s*\n##', content, re.MULTILINE)
    if empty_section:
        warnings.append("Possible empty section detected")
    
    # Check for very short paragraphs (might be incomplete)
    lines = content.split('\n')
    short_lines = 0
    for line in lines:
        line = line.strip()
        if line and not line.startswith('#') and len(line) < 30:
            short_lines += 1
    
    if short_lines > 10:
        warnings.append(f"Many very short lines: {short_lines} (may indicate incomplete content)")
    
    return errors, warnings


def validate_article(article: Dict) -> ValidationResult:
    """
    Perform complete validation on an article.
    
    Args:
        article: Article dictionary with h1, content, meta_description, etc.
    
    Returns:
        ValidationResult with all issues and metrics
    """
    slug = article.get('slug', 'unknown')
    title = article.get('h1', article.get('title', 'Unknown'))
    keyword = article.get('target_keyword', '')
    content = article.get('content', '')
    
    all_errors = []
    all_warnings = []
    all_metrics = {}
    
    # Word count validation
    is_error, message, word_count = validate_word_count(content)
    all_metrics['word_count'] = word_count
    if message:
        if is_error:
            all_errors.append(message)
        else:
            all_warnings.append(message)
    
    # Structure validation
    struct_errors, struct_warnings, struct_metrics = validate_structure(content)
    all_errors.extend(struct_errors)
    all_warnings.extend(struct_warnings)
    all_metrics.update(struct_metrics)
    
    # SEO validation
    if keyword:
        seo_errors, seo_warnings, seo_metrics = validate_seo(article, keyword)
        all_errors.extend(seo_errors)
        all_warnings.extend(seo_warnings)
        all_metrics.update(seo_metrics)
    
    # Content quality validation
    quality_errors, quality_warnings = validate_content_quality(content)
    all_errors.extend(quality_errors)
    all_warnings.extend(quality_warnings)
    
    return ValidationResult(
        slug=slug,
        title=title,
        is_valid=len(all_errors) == 0,
        issues=all_errors,
        warnings=all_warnings,
        metrics=all_metrics
    )


def validate_articles_batch(articles: List[Dict]) -> Tuple[List[Dict], List[Dict], Dict]:
    """
    Validate a batch of articles.
    
    Args:
        articles: List of article dictionaries
    
    Returns:
        Tuple of (valid_articles, invalid_articles, summary_stats)
    """
    valid = []
    invalid = []
    
    total_word_count = 0
    total_h2 = 0
    
    for article in articles:
        result = validate_article(article)
        
        # Add validation info to article
        article['_validation'] = {
            'is_valid': result.is_valid,
            'issues': result.issues,
            'warnings': result.warnings,
            'metrics': result.metrics
        }
        
        if result.is_valid:
            valid.append(article)
            total_word_count += result.metrics.get('word_count', 0)
            total_h2 += result.metrics.get('h2_count', 0)
        else:
            invalid.append(article)
    
    # Calculate summary
    summary = {
        'total': len(articles),
        'valid': len(valid),
        'invalid': len(invalid),
        'pass_rate': len(valid) / len(articles) * 100 if articles else 0,
        'avg_word_count': total_word_count / len(valid) if valid else 0,
        'avg_h2_sections': total_h2 / len(valid) if valid else 0
    }
    
    return valid, invalid, summary


def print_validation_report(result: ValidationResult):
    """Print a detailed validation report for a single article."""
    status = "✅ VALID" if result.is_valid else "❌ INVALID"
    print(f"\n{status}: {result.title[:50]}...")
    print(f"  Slug: {result.slug}")
    
    if result.issues:
        print("  Errors:")
        for issue in result.issues:
            print(f"    ❌ {issue}")
    
    if result.warnings:
        print("  Warnings:")
        for warning in result.warnings:
            print(f"    ⚠️ {warning}")
    
    print(f"  Metrics: {result.metrics}")


def main():
    parser = argparse.ArgumentParser(description='Validate SEO articles')
    parser.add_argument('--course', help='Course name to validate')
    parser.add_argument('--input', help='Input JSON file path')
    parser.add_argument('--output', help='Output validated JSON file path')
    parser.add_argument('--verbose', '-v', action='store_true', help='Verbose output')
    parser.add_argument('--base-path', help='Base path to project')
    
    args = parser.parse_args()
    
    # Determine base path
    if args.base_path:
        base_path = Path(args.base_path)
    else:
        script_path = Path(__file__).resolve()
        base_path = script_path.parent.parent.parent.parent
    
    # Find input file
    if args.input:
        input_path = Path(args.input)
    elif args.course:
        input_path = base_path / 'courses' / args.course / 'output' / 'seo_articles' / f'articles_{args.course}.json'
    else:
        print("Error: Specify --course or --input")
        return
    
    if not input_path.exists():
        print(f"Error: Input file not found: {input_path}")
        return
    
    # Load articles
    with open(input_path, 'r', encoding='utf-8') as f:
        articles = json.load(f)
    
    print(f"Loaded {len(articles)} articles from {input_path}")
    
    # Validate
    valid, invalid, summary = validate_articles_batch(articles)
    
    # Verbose output
    if args.verbose:
        for article in articles:
            result = ValidationResult(
                slug=article.get('slug', ''),
                title=article.get('h1', ''),
                is_valid=article['_validation']['is_valid'],
                issues=article['_validation']['issues'],
                warnings=article['_validation']['warnings'],
                metrics=article['_validation']['metrics']
            )
            print_validation_report(result)
    
    # Print summary
    print("\n" + "=" * 60)
    print("VALIDATION SUMMARY")
    print("=" * 60)
    print(f"  Total articles: {summary['total']}")
    print(f"  Valid: {summary['valid']} ({summary['pass_rate']:.1f}%)")
    print(f"  Invalid: {summary['invalid']}")
    print(f"  Average word count: {summary['avg_word_count']:.0f}")
    print(f"  Average H2 sections: {summary['avg_h2_sections']:.1f}")
    print("=" * 60)
    
    # Save output
    if args.output or args.course:
        if args.output:
            valid_path = Path(args.output)
        else:
            valid_path = base_path / 'courses' / args.course / 'output' / 'seo_articles' / f'validated_{args.course}.json'
        
        with open(valid_path, 'w', encoding='utf-8') as f:
            json.dump(valid, f, ensure_ascii=False, indent=2)
        print(f"\nSaved {len(valid)} validated articles to: {valid_path}")
        
        if invalid:
            invalid_path = valid_path.parent / f'invalid_{args.course if args.course else "articles"}.json'
            with open(invalid_path, 'w', encoding='utf-8') as f:
                json.dump(invalid, f, ensure_ascii=False, indent=2)
            print(f"Saved {len(invalid)} invalid articles to: {invalid_path}")


if __name__ == '__main__':
    main()
