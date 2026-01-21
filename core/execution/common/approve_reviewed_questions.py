#!/usr/bin/env python3
"""
Approve reviewed questions from Markdown files.
Converts MD files from needs_review/ to JSON and CSV in output/ folders.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import csv
import json
import re
import sys
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional


def parse_markdown_question(md_text: str) -> Optional[Dict]:
    """
    Parse a single question from markdown format.
    Expected format:
    ## Question N (ID: q_xxxx)
    
    Question text here
    
    **A.** Option A
    **B.** Option B
    **C.** Option C
    **D.** Option D
    
    **Correct Answer:** X
    
    **Explanation:** Explanation text
    """
    question = {}
    
    # Extract question ID
    id_match = re.search(r'## Question \d+ \(ID: ([^)]+)\)', md_text)
    if id_match:
        question['question_id'] = id_match.group(1)
    
    # Extract question text (between ID line and first option)
    question_match = re.search(r'## Question \d+ \(ID: [^)]+\)\n\n(.*?)\n\n\*\*A\.\*\*', md_text, re.DOTALL)
    if question_match:
        question['question'] = question_match.group(1).strip()
    
    # Extract options
    options = {}
    for letter in ['A', 'B', 'C', 'D']:
        # Try to match option with newline after it
        pattern = rf'\*\*{letter}\.\*\*\s*(.+?)(?=\n\n\*\*[BD]\.\*\*|\n\n\*\*Correct Answer:)'
        option_match = re.search(pattern, md_text, re.DOTALL)
        if option_match:
            options[letter] = option_match.group(1).strip()
        else:
            # Try simpler pattern - match until next option or Correct Answer
            pattern = rf'\*\*{letter}\.\*\*\s*(.+?)(?=\n\*\*[BD]\.\*\*|\n\*\*Correct Answer:)'
            option_match = re.search(pattern, md_text, re.DOTALL)
            if option_match:
                options[letter] = option_match.group(1).strip()
            else:
                # Last resort: match until end of line
                pattern = rf'\*\*{letter}\.\*\*\s*(.+?)\n'
                option_match = re.search(pattern, md_text)
                if option_match:
                    options[letter] = option_match.group(1).strip()
    
    question['options'] = options
    
    # Extract correct answer
    correct_match = re.search(r'\*\*Correct Answer:\*\*\s*([A-D])', md_text)
    if correct_match:
        question['correct_answer'] = correct_match.group(1).upper()
    
    # Extract explanation (everything after "**Explanation:**" until next "---" or end)
    explanation_match = re.search(r'\*\*Explanation:\*\*\s*(.*?)(?=\n\n---|\Z)', md_text, re.DOTALL)
    if explanation_match:
        explanation_text = explanation_match.group(1).strip()
        # Clean up any remaining markdown formatting
        explanation_text = re.sub(r'\n{3,}', '\n\n', explanation_text)  # Normalize multiple newlines
        question['explanation'] = explanation_text
    
    # Validate we have all required fields
    required_fields = ['question', 'options', 'correct_answer']
    if all(field in question for field in required_fields) and len(question.get('options', {})) == 4:
        return question
    
    return None


def parse_markdown_file(md_file: Path) -> List[Dict]:
    """
    Parse a markdown file containing multiple questions.
    Questions are separated by "---" markers.
    """
    content = md_file.read_text(encoding='utf-8')
    
    # Split by question separators (---)
    # Skip the header (everything before first "---")
    parts = content.split('---')
    
    questions = []
    for part in parts[1:]:  # Skip header
        question = parse_markdown_question(part)
        if question:
            questions.append(question)
    
    return questions


def export_to_json(questions: List[Dict], output_file: Path):
    """Export questions to JSON format."""
    output_file.write_text(json.dumps({
        "questions": questions,
        "total": len(questions),
        "export_timestamp": datetime.now().isoformat(),
        "source": "manually_approved"
    }, indent=2, ensure_ascii=False), encoding='utf-8')


def export_to_csv(questions: List[Dict], output_file: Path, chapter_name: str = "Chapitre", chapter_number: str = None):
    """
    Export questions to new simplified CSV format.
    Format: id,chapter,question,option_a,option_b,option_c,option_d,correct_option,explanation
    """
    # Extract chapter number from chapter_name if not provided
    if not chapter_number:
        patterns = [
            r'[Cc]h\s*(\d+)',
            r'[Cc]hapitre\s*(\d+)',
            r'[Cc]h\.\s*(\d+)',
        ]
        for pattern in patterns:
            match = re.search(pattern, chapter_name)
            if match:
                chapter_number = match.group(1)
                break
        
        # Fallback: find any number in chapter_name
        if not chapter_number:
            numbers = re.findall(r'\d+', chapter_name)
            if numbers:
                chapter_number = numbers[-1]
        
        # Final fallback
        if not chapter_number:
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


def extract_chapter_info_from_filename(filename: str) -> tuple:
    """
    Extract chapter number and batch number from filename.
    Format: questions_needs_review_<chapter>_<batch>.md
    Returns: (chapter_number, batch_number)
    """
    match = re.search(r'questions_needs_review_(\d+)_(\d+)\.md', filename)
    if match:
        return match.group(1), match.group(2)
    return None, None


def get_next_batch_number(format_dir: Path, chapter_num: str, format_ext: str) -> int:
    """
    Get the next batch number for approved questions.
    """
    if not format_dir.exists():
        return 1
    
    pattern = f"questions_approved_{chapter_num}_*.{format_ext}"
    existing_files = list(format_dir.glob(pattern))
    
    if not existing_files:
        return 1
    
    batch_numbers = []
    for file in existing_files:
        match = re.search(rf'questions_approved_{re.escape(chapter_num)}_(\d+)\.{re.escape(format_ext)}', file.name)
        if match:
            batch_numbers.append(int(match.group(1)))
    
    if not batch_numbers:
        return 1
    
    return max(batch_numbers) + 1


def approve_questions(md_file: Path, output_dir: Path, chapter_name: str = "Chapitre", archive: bool = True):
    """
    Approve questions from a markdown file.
    
    Args:
        md_file: Path to markdown file in needs_review/
        output_dir: Output directory (output/)
        chapter_name: Chapter name for CSV settings row
        archive: If True, move MD file to archive instead of deleting
    """
    if not md_file.exists():
        print(f"Error: File not found: {md_file}", file=sys.stderr)
        return False
    
    # Parse questions from markdown
    print(f"Parsing questions from: {md_file}")
    questions = parse_markdown_file(md_file)
    
    if not questions:
        print(f"Error: No valid questions found in {md_file}", file=sys.stderr)
        return False
    
    print(f"Found {len(questions)} questions")
    
    # Extract chapter info from filename
    chapter_number, _ = extract_chapter_info_from_filename(md_file.name)
    if not chapter_number:
        # Try to extract from chapter_name
        patterns = [
            r'[Cc]h\s*(\d+)',
            r'[Cc]hapitre\s*(\d+)',
            r'[Cc]h\.\s*(\d+)',
        ]
        for pattern in patterns:
            match = re.search(pattern, chapter_name)
            if match:
                chapter_number = match.group(1)
                break
        if not chapter_number:
            numbers = re.findall(r'\d+', chapter_name)
            if numbers:
                chapter_number = numbers[-1]
            else:
                chapter_number = "unknown"
    
    # Create output directories
    json_dir = output_dir / "json"
    csv_dir = output_dir / "csv"
    json_dir.mkdir(parents=True, exist_ok=True)
    csv_dir.mkdir(parents=True, exist_ok=True)
    
    # Get next batch number for approved questions
    json_batch = get_next_batch_number(json_dir, chapter_number, "json")
    csv_batch = get_next_batch_number(csv_dir, chapter_number, "csv")
    batch_number = max(json_batch, csv_batch)
    
    # Export to JSON
    json_file = json_dir / f"questions_approved_{chapter_number}_{batch_number}.json"
    export_to_json(questions, json_file)
    print(f"Exported {len(questions)} questions to JSON: {json_file}")
    
    # Export to CSV
    csv_file = csv_dir / f"questions_approved_{chapter_number}_{batch_number}.csv"
    export_to_csv(questions, csv_file, chapter_name, chapter_number)
    print(f"Exported {len(questions)} questions to CSV: {csv_file}")
    
    # Archive or delete the MD file
    if archive:
        archive_dir = output_dir / "needs_review" / "archive"
        archive_dir.mkdir(parents=True, exist_ok=True)
        archive_file = archive_dir / md_file.name
        md_file.rename(archive_file)
        print(f"Archived MD file to: {archive_file}")
    else:
        md_file.unlink()
        print(f"Deleted MD file: {md_file}")
    
    return True


def main():
    parser = argparse.ArgumentParser(
        description="Approve reviewed questions from Markdown files",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Approve a single MD file
  python approve_reviewed_questions.py --input output/needs_review/md/questions_needs_review_2_1.md
  
  # Approve all MD files in needs_review/md/
  python approve_reviewed_questions.py --input output/needs_review/md/ --all
  
  # Approve without archiving (delete MD files)
  python approve_reviewed_questions.py --input output/needs_review/md/questions_needs_review_2_1.md --no-archive
        """
    )
    parser.add_argument("--input", required=True, help="Path to markdown file or directory containing MD files")
    parser.add_argument("--output", default="output", help="Output directory (default: output)")
    parser.add_argument("--chapter-name", default="Chapitre", help="Chapter name for CSV settings row")
    parser.add_argument("--all", action="store_true", help="Process all MD files in the input directory")
    parser.add_argument("--no-archive", action="store_true", help="Delete MD files instead of archiving them")
    
    args = parser.parse_args()
    
    input_path = Path(args.input)
    output_dir = Path(args.output)
    
    if not input_path.exists():
        print(f"Error: Input path not found: {input_path}", file=sys.stderr)
        sys.exit(1)
    
    md_files = []
    if input_path.is_file():
        if input_path.suffix.lower() == '.md':
            md_files = [input_path]
        else:
            print(f"Error: Input file must be a .md file: {input_path}", file=sys.stderr)
            sys.exit(1)
    elif input_path.is_dir():
        if args.all:
            md_files = sorted(input_path.glob("*.md"))
        else:
            print("Error: Use --all flag to process all files in directory", file=sys.stderr)
            sys.exit(1)
    
    if not md_files:
        print("No markdown files found to process", file=sys.stderr)
        sys.exit(1)
    
    success_count = 0
    for md_file in md_files:
        print(f"\n{'='*60}")
        print(f"Processing: {md_file.name}")
        print(f"{'='*60}")
        
        if approve_questions(md_file, output_dir, args.chapter_name, archive=not args.no_archive):
            success_count += 1
        else:
            print(f"Failed to process: {md_file}", file=sys.stderr)
    
    print(f"\n{'='*60}")
    print(f"Summary: {success_count}/{len(md_files)} files processed successfully")
    print(f"{'='*60}")
    
    sys.exit(0 if success_count == len(md_files) else 1)


if __name__ == "__main__":
    main()

