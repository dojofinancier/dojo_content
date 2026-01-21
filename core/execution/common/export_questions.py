#!/usr/bin/env python3
"""
Export validated questions to various formats.
Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import csv
import json
import re
import sys
from pathlib import Path
from datetime import datetime


def export_to_json(questions: list, output_file: Path):
    """Export questions to JSON format."""
    output_file.write_text(json.dumps({
        "questions": questions,
        "total": len(questions),
        "export_timestamp": datetime.now().isoformat()
    }, indent=2), encoding='utf-8')


def export_to_csv(questions: list, output_file: Path, chapter_name: str = "Chapitre", chapter_number: str = None):
    """
    Export questions to new simplified CSV format.
    Format: id,chapter,question,option_a,option_b,option_c,option_d,correct_option,explanation
    """
    # Extract chapter number from chapter_name if not provided
    if not chapter_number:
        chapter_number = extract_chapter_number(chapter_name)
        # If extraction failed, use empty string
        if chapter_number == "unknown":
            chapter_number = ""
    
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        
        # Write header
        writer.writerow([
            "id",
            "chapter",
            "question",
            "option_a",
            "option_b",
            "option_c",
            "option_d",
            "correct_option",
            "explanation"
        ])
        
        # Write questions
        for q in questions:
            options = q.get("options", {})
            correct_answer = q.get("correct_answer", "").upper()
            explanation = q.get("explanation", "")
            
            writer.writerow([
                "",  # id (blank)
                chapter_number,
                q.get("question", ""),
                options.get("A", ""),
                options.get("B", ""),
                options.get("C", ""),
                options.get("D", ""),
                correct_answer,
                explanation
            ])


def export_to_markdown(questions: list, output_file: Path):
    """Export questions to Markdown format."""
    lines = ["# Multiple Choice Questions\n", f"Total: {len(questions)}\n", f"Generated: {datetime.now().isoformat()}\n", "\n---\n\n"]
    
    for i, q in enumerate(questions, 1):
        options = q.get("options", {})
        lines.append(f"## Question {i} (ID: {q.get('question_id', 'N/A')})\n\n")
        lines.append(f"{q.get('question', '')}\n\n")
        lines.append(f"**A.** {options.get('A', '')}\n")
        lines.append(f"**B.** {options.get('B', '')}\n")
        lines.append(f"**C.** {options.get('C', '')}\n")
        lines.append(f"**D.** {options.get('D', '')}\n\n")
        lines.append(f"**Correct Answer:** {q.get('correct_answer', '')}\n\n")
        lines.append(f"**Explanation:** {q.get('explanation', '')}\n\n")
        lines.append("---\n\n")
    
    output_file.write_text("".join(lines), encoding='utf-8')


def extract_chapter_number(chapter_name: str) -> str:
    """
    Extract chapter number from chapter name.
    Examples:
    - "NEGP volume 1-Ch 6" -> "6"
    - "NEGP volume 2-Ch 22" -> "22"
    - "Chapitre 14" -> "14"
    - "Ch 12" -> "12"
    """
    # Try to find "Ch" or "Chapitre" followed by a number
    patterns = [
        r'[Cc]h\s*(\d+)',
        r'[Cc]hapitre\s*(\d+)',
        r'[Cc]h\.\s*(\d+)',
    ]
    
    for pattern in patterns:
        match = re.search(pattern, chapter_name)
        if match:
            return match.group(1)
    
    # If no pattern found, try to extract any number
    numbers = re.findall(r'\d+', chapter_name)
    if numbers:
        return numbers[-1]  # Return last number found
    
    return "unknown"


def get_next_batch_number(format_dir: Path, chapter_num: str, format_ext: str, status: str = "approved") -> int:
    """
    Get the next batch number for a given chapter by checking existing files.
    Returns the next available batch number (1-indexed).
    
    Args:
        format_dir: Directory for this format (e.g., output/json, output/csv, output/md)
        chapter_num: Chapter number
        format_ext: File extension (json, csv, md)
        status: Status prefix ("approved" or "needs_review")
    """
    if not format_dir.exists():
        return 1
    
    # Find all existing files for this chapter with the given status
    pattern = f"questions_{status}_{chapter_num}_*.{format_ext}"
    existing_files = list(format_dir.glob(pattern))
    
    if not existing_files:
        return 1
    
    # Extract batch numbers from filenames
    batch_numbers = []
    for file in existing_files:
        # Pattern: questions_{status}_{chapter}_{batch}.{ext}
        match = re.search(rf'questions_{re.escape(status)}_{re.escape(chapter_num)}_(\d+)\.{re.escape(format_ext)}', file.name)
        if match:
            batch_numbers.append(int(match.group(1)))
    
    if not batch_numbers:
        return 1
    
    return max(batch_numbers) + 1


def export_questions(input_file: str, output_dir: str, formats: list = None, chapter_name: str = "Chapitre", chapter_number: str = None, status: str = "approved"):
    """
    Export questions to specified formats with chapter-specific naming.
    
    Args:
        input_file: Path to input questions JSON file
        output_dir: Output directory
        formats: List of formats to export (json, csv, markdown)
        chapter_name: Name of the chapter for CSV settings row
        chapter_number: Chapter number (if None, will be extracted from chapter_name)
        status: Status prefix for filename ("approved" or "needs_review")
    """
    if formats is None:
        formats = ["json", "csv", "markdown"]
    
    input_path = Path(input_file)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Load questions
    with open(input_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    questions = data.get("questions", [])
    
    if not questions:
        print("No questions to export", file=sys.stderr)
        return
    
    # Extract chapter number
    if not chapter_number or chapter_number.strip() == "":
        chapter_number = extract_chapter_number(chapter_name)
        # If extraction failed, use empty string
        if chapter_number == "unknown":
            chapter_number = ""
    
    # Map format names to directory names and file extensions
    format_directories = {
        "json": "json",
        "csv": "csv",
        "markdown": "md"
    }
    format_extensions = {
        "json": "json",
        "csv": "csv",
        "markdown": "md"
    }
    
    # Create subdirectories for each format
    format_dirs = {}
    for fmt in formats:
        dir_name = format_directories.get(fmt, fmt)
        format_dir = output_dir / dir_name
        format_dir.mkdir(parents=True, exist_ok=True)
        format_dirs[fmt] = format_dir
    
    # Get batch number for this chapter (check all formats, use max)
    batch_number = 1
    for fmt in formats:
        ext = format_extensions.get(fmt, fmt)
        dir_name = format_directories.get(fmt, fmt)
        fmt_batch = get_next_batch_number(output_dir / dir_name, chapter_number, ext, status)
        batch_number = max(batch_number, fmt_batch)
    
    # Base filename with chapter and batch
    base_name = f"questions_{status}_{chapter_number}_{batch_number}"
    
    # Export in each format
    for fmt in formats:
        format_dir = format_dirs[fmt]
        if fmt == "json":
            output_file = format_dir / f"{base_name}.json"
            export_to_json(questions, output_file)
            print(f"Exported {len(questions)} questions to JSON: {output_file}")
        elif fmt == "csv":
            output_file = format_dir / f"{base_name}.csv"
            export_to_csv(questions, output_file, chapter_name, chapter_number)
            print(f"Exported {len(questions)} questions to CSV: {output_file}")
        elif fmt == "markdown":
            output_file = format_dir / f"{base_name}.md"
            export_to_markdown(questions, output_file)
            print(f"Exported {len(questions)} questions to Markdown: {output_file}")


def main():
    parser = argparse.ArgumentParser(description="Export questions to various formats")
    parser.add_argument("--input", required=True, help="Path to input questions JSON file")
    parser.add_argument("--output", default="output", help="Output directory")
    parser.add_argument("--formats", nargs="+", choices=["json", "csv", "markdown"], 
                       default=["json", "csv", "markdown"], help="Output formats")
    parser.add_argument("--chapter-name", default="Chapitre", help="Chapter name for CSV settings row")
    parser.add_argument("--chapter-number", help="Chapter number (if not provided, will be extracted from chapter-name)")
    parser.add_argument("--status", choices=["approved", "needs_review"], default="approved", 
                       help="Status prefix for filename (default: approved)")
    
    args = parser.parse_args()
    
    try:
        export_questions(args.input, args.output, args.formats, args.chapter_name, args.chapter_number, args.status)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

