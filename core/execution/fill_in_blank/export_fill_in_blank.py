#!/usr/bin/env python3
"""
Export fill-in-the-blank questions to CSV format.
Part of Layer 3: Execution (deterministic scripts).
"""

import csv
from pathlib import Path
from typing import List, Dict


def export_to_csv(questions: List[Dict], output_file: Path) -> None:
    """
    Export fill-in-the-blank questions to CSV format.
    
    Format:
    ActivityType,Module,Instructions,Text,CorrectAnswer
    """
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow([
            "ActivityType", "Module", "Instructions", "Text", "CorrectAnswer"
        ])
        for q in questions:
            writer.writerow([
                q.get("ActivityType", "FILL_IN_BLANK"),
                q.get("Module", ""),
                q.get("Instructions", ""),
                q.get("Text", ""),
                q.get("CorrectAnswer", "")
            ])
    
    print(f"Exported {len(questions)} questions to CSV: {output_file}")


if __name__ == "__main__":
    import argparse
    import json
    
    parser = argparse.ArgumentParser(description="Export fill-in-the-blank questions to CSV")
    parser.add_argument("--input", required=True, help="Input JSON file with questions")
    parser.add_argument("--output", required=True, help="Output CSV file path")
    
    args = parser.parse_args()
    
    input_path = Path(args.input)
    output_path = Path(args.output)
    
    with open(input_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    questions = data.get("questions", [])
    
    export_to_csv(questions, output_path)
