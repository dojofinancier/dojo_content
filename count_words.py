#!/usr/bin/env python3
"""
Count words in notes files per element, per chapter, and total.
"""

import os
import re
from pathlib import Path
from collections import defaultdict

def count_words_in_file(file_path):
    """Count words in a markdown file."""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        # Remove markdown headers, links, and code blocks for more accurate word count
        # But keep the content words
        # Split by whitespace and count non-empty strings
        words = re.findall(r'\b\w+\b', content)
        return len(words)
    except Exception as e:
        print(f"Error reading {file_path}: {e}")
        return 0

def extract_element_number(filename):
    """Extract element number from filename (e.g., '1.1' from '1.1_...')"""
    match = re.match(r'^(\d+)\.(\d+)', filename)
    if match:
        return f"{match.group(1)}.{match.group(2)}"
    return None

def main():
    notes_dir = Path(r"C:\Users\User\Desktop\DF_Pro_Content\courses\erci\output\notes")
    
    # Dictionary to store word counts: {element_number: {sub_element: word_count}}
    element_counts = defaultdict(lambda: defaultdict(int))
    chapter_totals = defaultdict(int)
    all_files = []
    
    # Process elements 1-5
    for element_num in range(1, 6):
        element_dir = notes_dir / f"element_{element_num}"
        if not element_dir.exists():
            continue
            
        # Find all markdown files in this element directory
        for md_file in element_dir.glob("*.md"):
            filename = md_file.name
            sub_element = extract_element_number(filename)
            
            if sub_element:
                word_count = count_words_in_file(md_file)
                element_counts[element_num][sub_element] = word_count
                chapter_totals[element_num] += word_count
                all_files.append((sub_element, filename, word_count))
    
    # Sort files by element number
    all_files.sort(key=lambda x: (float(x[0].split('.')[0]), float(x[0].split('.')[1])))
    
    # Print results
    print("=" * 80)
    print("WORD COUNT REPORT - NOTES (Elements 1-5)")
    print("=" * 80)
    print()
    
    # Per element (sub-element level)
    print("PER ELEMENT (Sub-element level):")
    print("-" * 80)
    for element_num in sorted(element_counts.keys()):
        print(f"\nElement {element_num}:")
        for sub_element in sorted(element_counts[element_num].keys(), 
                                 key=lambda x: float(x.split('.')[1])):
            count = element_counts[element_num][sub_element]
            print(f"  {sub_element:6s}: {count:6,} words")
    
    print("\n" + "=" * 80)
    
    # Per chapter (element level)
    print("\nPER CHAPTER (Element level):")
    print("-" * 80)
    for element_num in sorted(chapter_totals.keys()):
        count = chapter_totals[element_num]
        num_files = len(element_counts[element_num])
        print(f"Element {element_num}: {count:8,} words ({num_files} files)")
    
    print("\n" + "=" * 80)
    
    # Total
    total_words = sum(chapter_totals.values())
    total_files = sum(len(element_counts[e]) for e in element_counts)
    print(f"\nTOTAL (Elements 1-5):")
    print("-" * 80)
    print(f"Total words: {total_words:8,}")
    print(f"Total files: {total_files}")
    
    print("\n" + "=" * 80)
    
    # Detailed breakdown
    print("\nDETAILED BREAKDOWN (all files):")
    print("-" * 80)
    for sub_element, filename, count in all_files:
        print(f"{sub_element:6s} | {count:6,} words | {filename}")

if __name__ == "__main__":
    main()
