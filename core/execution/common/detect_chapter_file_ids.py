#!/usr/bin/env python3
"""
Auto-detect OpenAI file_ids for chapters by matching filenames.
Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Dict, Optional

try:
    from openai import OpenAI
except ImportError:
    print("Error: openai not installed. Install with: pip install openai")
    sys.exit(1)


def extract_chapter_number(filename: str) -> Optional[int]:
    """
    Extract chapter number from filename.
    
    Examples:
    - "NEGP volume 1-Ch 1.pdf" -> 1
    - "NEGP volume 2-Ch 18.pdf" -> 18
    - "Ch 5.pdf" -> 5
    """
    patterns = [
        r'[Cc]h\s+(\d+)',  # "Ch 1" or "ch 1"
        r'[Cc]hapitre\s+(\d+)',  # "Chapitre 1"
        r'[Cc]h\.\s*(\d+)',  # "Ch.1" or "Ch. 1"
    ]
    
    for pattern in patterns:
        match = re.search(pattern, filename)
        if match:
            return int(match.group(1))
    
    # Fallback: find any number
    numbers = re.findall(r'\d+', filename)
    if numbers:
        # Try to find chapter number (usually the last number or a number after "Ch")
        return int(numbers[-1])
    
    return None


def detect_chapter_file_ids(api_key: str, cache_file: Optional[str] = None) -> Dict[int, str]:
    """
    Auto-detect file_ids for chapters by listing files and matching filenames.
    
    Args:
        api_key: OpenAI API key
        cache_file: Optional path to cache file to save/load mapping
    
    Returns:
        Dictionary mapping chapter number to file_id
    """
    client = OpenAI(api_key=api_key)
    
    # Try to load from cache first
    if cache_file:
        cache_path = Path(cache_file)
        if cache_path.exists():
            try:
                cached_data = json.loads(cache_path.read_text(encoding='utf-8'))
                if isinstance(cached_data, dict) and cached_data:
                    print(f"Loaded {len(cached_data)} file_ids from cache: {cache_file}")
                    return {int(k): v for k, v in cached_data.items()}
            except Exception as e:
                print(f"Warning: Could not load cache: {e}", file=sys.stderr)
    
    print("Fetching files from OpenAI API...")
    
    # List all files
    try:
        files = list(client.files.list())
        print(f"Found {len(files)} files in OpenAI account")
    except Exception as e:
        raise RuntimeError(f"Failed to list files from OpenAI API: {e}")
    
    # Build mapping of chapter number to file_id
    chapter_file_map = {}
    
    for file in files:
        filename = file.filename
        chapter_num = extract_chapter_number(filename)
        
        if chapter_num:
            if chapter_num in chapter_file_map:
                print(f"Warning: Multiple files found for Chapter {chapter_num}:", file=sys.stderr)
                print(f"  Existing: {chapter_file_map[chapter_num]}", file=sys.stderr)
                print(f"  New: {file.id} ({filename})", file=sys.stderr)
                # Keep the first one found, or prefer PDF files
                if filename.endswith('.pdf'):
                    chapter_file_map[chapter_num] = file.id
                    print(f"  Using PDF file: {file.id}", file=sys.stderr)
            else:
                chapter_file_map[chapter_num] = file.id
                print(f"  Chapter {chapter_num}: {file.id} ({filename})")
    
    if not chapter_file_map:
        raise ValueError("No chapter files found. Make sure files are uploaded to OpenAI.")
    
    # Save to cache if requested
    if cache_file:
        cache_path = Path(cache_file)
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(chapter_file_map, indent=2), encoding='utf-8')
        print(f"\nSaved file_id mapping to cache: {cache_file}")
    
    return chapter_file_map


def main():
    parser = argparse.ArgumentParser(description="Auto-detect OpenAI file_ids for chapters")
    parser.add_argument("--cache", default='courses/negp/config/chapter_file_ids.json", 
                       help="Path to cache file (default: config/chapter_file_ids.json)")
    parser.add_argument("--output", help="Output JSON file (default: same as cache)")
    parser.add_argument("--api-key", help="OpenAI API key (or use OPENAI_API_KEY env var)")
    
    args = parser.parse_args()
    
    # Get API key
    api_key = args.api_key or os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("Error: OPENAI_API_KEY not set. Set it as environment variable or use --api-key", file=sys.stderr)
        sys.exit(1)
    
    try:
        file_ids = detect_chapter_file_ids(api_key, args.cache)
        
        output_file = args.output or args.cache
        if output_file:
            output_path = Path(output_file)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(json.dumps(file_ids, indent=2), encoding='utf-8')
            print(f"\nSaved to: {output_path}")
        
        print(f"\nDetected {len(file_ids)} chapter file_ids:")
        for chapter in sorted(file_ids.keys()):
            print(f"  Chapter {chapter}: {file_ids[chapter]}")
        
        return file_ids
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
