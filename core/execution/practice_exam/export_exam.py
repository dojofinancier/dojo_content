#!/usr/bin/env python3
"""
Export practice exam to exam/ folder in multiple formats.
Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import csv
import json
import sys
from pathlib import Path
from datetime import datetime

import sys
from pathlib import Path

# Add execution directory to path for imports
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))

# Import export functions from export_questions.py
from export_questions import export_to_json, export_to_markdown


def export_exam_to_csv(questions: list, output_file: Path):
    """
    Export exam questions to CSV format.
    Format: id,chapter,question,option_a,option_b,option_c,option_d,correct_option,explanation
    """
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
            chapter = q.get("chapter", "")
            
            writer.writerow([
                q.get("question_id", ""),  # id
                str(chapter),  # chapter number
                q.get("question", ""),
                options.get("A", ""),
                options.get("B", ""),
                options.get("C", ""),
                options.get("D", ""),
                correct_answer,
                explanation
            ])


def export_exam(
    input_file: str,
    output_dir: str = "exam",
    formats: list = None,
    exam_name: str = None
):
    """
    Export practice exam to exam/ folder.
    
    Args:
        input_file: Path to input questions JSON file
        output_dir: Output directory (default: exam/)
        formats: List of formats to export (json, csv, markdown)
        exam_name: Optional exam name (default: practice_exam_{timestamp})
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
    
    # Generate exam name
    if not exam_name:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        exam_name = f"practice_exam_{timestamp}"
    
    # Create subdirectories for each format
    format_directories = {
        "json": "json",
        "csv": "csv",
        "markdown": "md"
    }
    
    format_dirs = {}
    for fmt in formats:
        dir_name = format_directories.get(fmt, fmt)
        format_dir = output_dir / dir_name
        format_dir.mkdir(parents=True, exist_ok=True)
        format_dirs[fmt] = format_dir
    
    # Export in each format
    for fmt in formats:
        format_dir = format_dirs[fmt]
        if fmt == "json":
            output_file = format_dir / f"{exam_name}.json"
            export_to_json(questions, output_file)
            print(f"Exported {len(questions)} questions to JSON: {output_file}")
        elif fmt == "csv":
            output_file = format_dir / f"{exam_name}.csv"
            export_exam_to_csv(questions, output_file)
            print(f"Exported {len(questions)} questions to CSV: {output_file}")
        elif fmt == "markdown":
            output_file = format_dir / f"{exam_name}.md"
            export_to_markdown(questions, output_file)
            print(f"Exported {len(questions)} questions to Markdown: {output_file}")
    
    # Save metadata
    metadata_file = output_dir / f"{exam_name}_metadata.json"
    chapter_distribution = {}
    for q in questions:
        chapter = q.get("chapter", "unknown")
        chapter_distribution[chapter] = chapter_distribution.get(chapter, 0) + 1
    
    metadata = {
        "exam_name": exam_name,
        "total_questions": len(questions),
        "chapter_distribution": chapter_distribution,
        "formats": formats,
        "timestamp": datetime.now().isoformat(),
        "shuffled": data.get("shuffled", False),
        "seed": data.get("seed")
    }
    
    metadata_file.write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False),
        encoding='utf-8'
    )
    print(f"Saved metadata to: {metadata_file}")


def main():
    parser = argparse.ArgumentParser(description="Export practice exam to exam/ folder")
    parser.add_argument("--input", required=True, help="Path to input questions JSON file")
    parser.add_argument("--output", default="exam", help="Output directory (default: exam/)")
    parser.add_argument("--formats", nargs="+", choices=["json", "csv", "markdown"], 
                       default=["json", "csv", "markdown"], help="Output formats")
    parser.add_argument("--exam-name", help="Exam name (default: practice_exam_{timestamp})")
    
    args = parser.parse_args()
    
    try:
        export_exam(
            args.input,
            args.output,
            args.formats,
            args.exam_name
        )
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
