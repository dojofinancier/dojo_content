#!/usr/bin/env python3
"""
Convert CSV files from tutor-quiz format to new simplified format.
Part of Layer 3: Execution (deterministic scripts).

New format: id,chapter,question,option_a,option_b,option_c,option_d,correct_option,explanation
"""

import argparse
import csv
import json
import re
import sys
from pathlib import Path


def extract_chapter_number(filename: str) -> str:
    """Extract chapter number from filename."""
    patterns = [
        r'questions_approved_(\d+)_',
        r'ch(\d+)',
        r'chapitre\s*(\d+)',
        r'ch\.\s*(\d+)',
    ]
    for pattern in patterns:
        match = re.search(pattern, filename, re.IGNORECASE)
        if match:
            return match.group(1)
    
    # Fallback: find any number in filename
    numbers = re.findall(r'\d+', filename)
    if numbers:
        return numbers[0]
    
    return ""


def load_explanations_from_json(json_file: Path) -> dict:
    """Load explanations from JSON file, indexed by question text."""
    if not json_file.exists():
        return {}
    
    explanations = {}
    try:
        with open(json_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        questions = data.get("questions", [])
        for q in questions:
            question_text = q.get("question", "")
            explanation = q.get("explanation", "")
            if question_text and explanation:
                # Use first 100 chars of question as key for matching
                key = question_text[:100].strip()
                explanations[key] = explanation
    except Exception as e:
        print(f"Warning: Could not load explanations from {json_file}: {e}", file=sys.stderr)
    
    return explanations


def parse_tutor_quiz_csv(csv_file: Path) -> list:
    """Parse tutor-quiz format CSV and return list of questions."""
    questions = []
    
    with open(csv_file, 'r', encoding='utf-8') as f:
        reader = csv.reader(f)
        rows = list(reader)
    
    i = 0
    while i < len(rows):
        row = rows[i]
        
        # Skip settings row
        if row[0] == 'settings':
            i += 1
            continue
        
        # Found a question row
        if row[0] == 'question':
            question_text = row[1] if len(row) > 1 else ""
            
            # Next 4 rows should be answers (A, B, C, D)
            options = {}
            correct_option = None
            
            for j in range(1, 5):
                if i + j < len(rows) and rows[i + j][0] == 'answer':
                    answer_row = rows[i + j]
                    option_text = answer_row[1] if len(answer_row) > 1 else ""
                    is_correct = answer_row[3] == '1' if len(answer_row) > 3 else False
                    
                    # Determine which option (A, B, C, D)
                    option_letter = ["A", "B", "C", "D"][j - 1]
                    options[option_letter] = option_text
                    
                    if is_correct:
                        correct_option = option_letter
            
            if question_text and options and correct_option:
                questions.append({
                    "question": question_text,
                    "options": options,
                    "correct_option": correct_option
                })
            
            i += 5  # Skip question + 4 answers
        else:
            i += 1
    
    return questions


def convert_to_new_format(
    csv_file: Path,
    output_file: Path,
    chapter_number: str = None,
    json_file: Path = None
):
    """Convert CSV from tutor-quiz format to new simplified format."""
    
    # Extract chapter number if not provided
    if not chapter_number:
        chapter_number = extract_chapter_number(csv_file.name)
    
    # Load explanations from JSON if available
    explanations = {}
    if json_file:
        explanations = load_explanations_from_json(json_file)
    else:
        # Try to find corresponding JSON file
        json_file = csv_file.parent.parent / "json" / csv_file.name.replace(".csv", ".json")
        if json_file.exists():
            explanations = load_explanations_from_json(json_file)
    
    # Parse existing CSV
    questions = parse_tutor_quiz_csv(csv_file)
    
    if not questions:
        print(f"Warning: No questions found in {csv_file}", file=sys.stderr)
        return
    
    # Write new format CSV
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
            question_text = q["question"]
            options = q["options"]
            correct_option = q["correct_option"]
            
            # Try to find explanation
            explanation = ""
            # Try exact match first
            if question_text in explanations:
                explanation = explanations[question_text]
            else:
                # Try partial match (first 100 chars)
                key = question_text[:100].strip()
                if key in explanations:
                    explanation = explanations[key]
                else:
                    # Try to find closest match
                    for k, v in explanations.items():
                        if k in question_text or question_text[:50] in k:
                            explanation = v
                            break
            
            writer.writerow([
                "",  # id (blank)
                chapter_number,
                question_text,
                options.get("A", ""),
                options.get("B", ""),
                options.get("C", ""),
                options.get("D", ""),
                correct_option,
                explanation
            ])
    
    print(f"Converted {len(questions)} questions to new format: {output_file}")


def main():
    parser = argparse.ArgumentParser(
        description="Convert CSV files from tutor-quiz format to new simplified format"
    )
    parser.add_argument("--input", required=True, help="Input CSV file (tutor-quiz format)")
    parser.add_argument("--output", help="Output CSV file (new format). If not specified, adds '_new' to input filename")
    parser.add_argument("--chapter", help="Chapter number (e.g., '3'). If not specified, extracted from filename")
    parser.add_argument("--json", help="JSON file to load explanations from (optional)")
    parser.add_argument("--all", action="store_true", help="Convert all CSV files in input directory")
    
    args = parser.parse_args()
    
    input_path = Path(args.input)
    
    if args.all and input_path.is_dir():
        # Convert all CSV files in directory
        csv_files = sorted(input_path.glob("questions_approved_*.csv"))
        for csv_file in csv_files:
            # Determine output filename
            if args.output:
                output_file = Path(args.output) / csv_file.name.replace(".csv", "_new.csv")
                Path(args.output).mkdir(parents=True, exist_ok=True)
            else:
                output_file = csv_file.parent / csv_file.name.replace(".csv", "_new.csv")
            
            # Find corresponding JSON file
            json_file = csv_file.parent.parent / "json" / csv_file.name.replace(".csv", ".json")
            if not json_file.exists():
                json_file = None
            
            convert_to_new_format(csv_file, output_file, args.chapter, json_file)
    elif input_path.is_file():
        # Convert single file
        if args.output:
            output_file = Path(args.output)
        else:
            output_file = input_path.parent / input_path.name.replace(".csv", "_new.csv")
        
        json_file = Path(args.json) if args.json else None
        convert_to_new_format(input_path, output_file, args.chapter, json_file)
    else:
        print(f"Error: Input path not found: {input_path}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

