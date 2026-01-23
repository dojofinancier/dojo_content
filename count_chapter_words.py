#!/usr/bin/env python3
"""
Count words in chapter PDF files per chapter and total for all 12 chapters.
"""

import os
import re
from pathlib import Path
from collections import defaultdict

try:
    import PyPDF2
    PDF_AVAILABLE = True
except ImportError:
    try:
        import pdfplumber
        PDF_AVAILABLE = True
        USE_PDFPLUMBER = True
    except ImportError:
        PDF_AVAILABLE = False
        USE_PDFPLUMBER = False

def extract_text_from_pdf(file_path):
    """Extract text from a PDF file."""
    if not PDF_AVAILABLE:
        return ""
    
    text = ""
    try:
        if USE_PDFPLUMBER:
            import pdfplumber
            with pdfplumber.open(file_path) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
        else:
            import PyPDF2
            with open(file_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                for page in pdf_reader.pages:
                    text += page.extract_text() + "\n"
    except Exception as e:
        print(f"Error reading PDF {file_path}: {e}")
        return ""
    
    return text

def count_words(text):
    """Count words in text."""
    # Remove extra whitespace and split by word boundaries
    words = re.findall(r'\b\w+\b', text)
    return len(words)

def extract_chapter_number(filename):
    """Extract chapter number from filename (e.g., '1' from 'CCVM VOL 1 2024-1.pdf')"""
    # Pattern: CCVM VOL 1 2024-X.pdf where X is the chapter number
    match = re.search(r'2024-(\d+)\.pdf$', filename, re.IGNORECASE)
    if match:
        return int(match.group(1))
    return None

def main():
    chapters_dir = Path(r"C:\Users\User\Desktop\DF_Pro_Content\courses\ccvm_1\source\chapters")
    
    if not chapters_dir.exists():
        print(f"Error: Directory not found: {chapters_dir}")
        return
    
    if not PDF_AVAILABLE:
        print("Error: No PDF library available. Please install PyPDF2 or pdfplumber:")
        print("  pip install PyPDF2")
        print("  or")
        print("  pip install pdfplumber")
        return
    
    chapter_counts = {}
    all_files = []
    
    # Process all PDF files in the chapters directory
    for pdf_file in sorted(chapters_dir.glob("*.pdf")):
        filename = pdf_file.name
        chapter_num = extract_chapter_number(filename)
        
        if chapter_num is None:
            print(f"Warning: Could not extract chapter number from {filename}")
            continue
        
        print(f"Processing Chapter {chapter_num}: {filename}...")
        text = extract_text_from_pdf(pdf_file)
        word_count = count_words(text)
        
        chapter_counts[chapter_num] = word_count
        all_files.append((chapter_num, filename, word_count))
    
    # Sort by chapter number
    all_files.sort(key=lambda x: x[0])
    
    # Print results
    print("\n" + "=" * 80)
    print("WORD COUNT REPORT - CHAPTERS (CCVM Volume 1)")
    print("=" * 80)
    print()
    
    # Per chapter
    print("PER CHAPTER:")
    print("-" * 80)
    for chapter_num in sorted(chapter_counts.keys()):
        count = chapter_counts[chapter_num]
        print(f"Chapter {chapter_num:2d}: {count:8,} words")
    
    print("\n" + "=" * 80)
    
    # Total
    total_words = sum(chapter_counts.values())
    total_files = len(chapter_counts)
    print(f"\nTOTAL (All {total_files} chapters):")
    print("-" * 80)
    print(f"Total words: {total_words:8,}")
    print(f"Total files: {total_files}")
    
    print("\n" + "=" * 80)
    
    # Detailed breakdown
    print("\nDETAILED BREAKDOWN (all files):")
    print("-" * 80)
    for chapter_num, filename, count in all_files:
        print(f"Chapter {chapter_num:2d} | {count:8,} words | {filename}")

if __name__ == "__main__":
    main()
