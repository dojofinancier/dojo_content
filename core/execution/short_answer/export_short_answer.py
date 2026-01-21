#!/usr/bin/env python3
"""
Export short answer questions to CSV format matching the example.
Format: ActivityType, Module, Instructions, Question, CorrectAnswer1, CorrectAnswer2, CorrectAnswer3

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import csv
import json
import sys
from pathlib import Path
from datetime import datetime


def export_to_csv(questions: list, output_file: Path):
    """
    Export short answer questions to CSV format.
    Format matches: ActivityType, Module, Instructions, Question, CorrectAnswer1, CorrectAnswer2, CorrectAnswer3
    """
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        
        # Write header
        writer.writerow([
            "ActivityType",
            "Module",
            "Instructions",
            "Question",
            "CorrectAnswer1",
            "CorrectAnswer2",
            "CorrectAnswer3"
        ])
        
        # Write questions
        for q in questions:
            writer.writerow([
                q.get("ActivityType", "SHORT_ANSWER"),
                q.get("Module", ""),
                q.get("Instructions", ""),  # Usually empty
                q.get("Question", ""),
                q.get("CorrectAnswer1", ""),
                q.get("CorrectAnswer2", ""),
                q.get("CorrectAnswer3", "")
            ])
    
    print(f"Exported {len(questions)} questions to CSV: {output_file}")


def export_to_json(questions: list, output_file: Path):
    """Export questions to JSON format."""
    output_data = {
        "questions": questions,
        "total": len(questions),
        "export_timestamp": datetime.now().isoformat()
    }
    
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(
        json.dumps(output_data, indent=2, ensure_ascii=False),
        encoding='utf-8'
    )
    
    print(f"Exported {len(questions)} questions to JSON: {output_file}")


def export_short_answer(
    input_file: str,
    output_dir: str,
    module_num: int,
    batch_num: int = 1,
    formats: list = None
):
    """
    Export short answer questions to specified formats.
    
    Args:
        input_file: Path to input JSON file with questions
        output_dir: Output directory
        module_num: Module number
        batch_num: Batch number
        formats: List of formats to export (csv, json)
    """
    if formats is None:
        formats = ["csv", "json"]
    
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
    
    # Export to each format
    for format_type in formats:
        if format_type == "csv":
            csv_dir = output_dir / "csv"
            csv_file = csv_dir / f"short_answer_module_{module_num}_batch_{batch_num}.csv"
            export_to_csv(questions, csv_file)
        
        elif format_type == "json":
            json_dir = output_dir / "json"
            json_file = json_dir / f"short_answer_module_{module_num}_batch_{batch_num}.json"
            export_to_json(questions, json_file)


def main():
    parser = argparse.ArgumentParser(description="Export short answer questions to CSV/JSON")
    parser.add_argument("--input", required=True, help="Input JSON file with questions")
    parser.add_argument("--output", required=True, help="Output directory")
    parser.add_argument("--module", type=int, required=True, help="Module number")
    parser.add_argument("--batch", type=int, default=1, help="Batch number")
    parser.add_argument("--formats", nargs="+", default=["csv", "json"], choices=["csv", "json"], help="Formats to export")
    
    args = parser.parse_args()
    
    try:
        export_short_answer(
            args.input,
            args.output,
            args.module,
            args.batch,
            args.formats
        )
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
