#!/usr/bin/env python3
"""
Rule-based validation for fill-in-the-blank questions.
Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple
from datetime import datetime


def validate_fill_in_blank_format(question: Dict, expected_module: int = None) -> Tuple[bool, str]:
    """
    Validate fill-in-the-blank question format (rule-based checks).
    
    Returns:
        Tuple of (is_valid, rejection_reason)
    """
    # Check required fields
    required_fields = ["ActivityType", "Module", "Text", "CorrectAnswer"]
    for field in required_fields:
        if field not in question:
            return False, f"missing_field_{field.lower()}"
    
    # Check ActivityType
    activity_type = question.get("ActivityType", "").strip().upper()
    if activity_type != "FILL_IN_BLANK":
        return False, f"invalid_activity_type_{activity_type}"
    
    # Check Module format
    module = question.get("Module", "").strip()
    if not module:
        return False, "empty_module"
    
    # Validate module format: "Module X" where X is a number
    module_match = re.match(r"^Module\s+(\d+)$", module, re.IGNORECASE)
    if not module_match:
        return False, f"invalid_module_format_{module}"
    
    module_num = int(module_match.group(1))
    if expected_module and module_num != expected_module:
        return False, f"module_mismatch_expected_{expected_module}_got_{module_num}"
    
    # Check Text field
    text = question.get("Text", "").strip()
    if not text:
        return False, "empty_text"
    if len(text) < 20:
        return False, "text_too_short"
    if len(text) > 500:
        return False, "text_too_long"
    
    # Check for exactly one blank (___)
    blank_count = text.count("___")
    if blank_count == 0:
        return False, "no_blank_found"
    if blank_count > 1:
        return False, f"multiple_blanks_found_{blank_count}"
    
    # Check CorrectAnswer
    correct_answer = question.get("CorrectAnswer", "").strip()
    if not correct_answer:
        return False, "no_correct_answer"
    if len(correct_answer) < 1:
        return False, "answer_too_short"
    if len(correct_answer) > 200:
        return False, "answer_too_long"
    
    # Check for placeholder text
    placeholder_indicators = ["[INSERT", "[TODO", "PLACEHOLDER", "XXX", "[...]"]
    full_text = f"{text} {correct_answer}".upper()
    for indicator in placeholder_indicators:
        if indicator in full_text:
            return False, "contains_placeholder"
    
    # Check for text source references (should not be present)
    text_reference_patterns = [
        "selon le texte",
        "selon le texte source",
        "décrit dans le texte",
        "le texte indique",
        "mentionné dans le texte",
        "d'après le texte"
    ]
    full_text_lower = f"{text} {correct_answer}".lower()
    for pattern in text_reference_patterns:
        if pattern in full_text_lower:
            return False, f"contains_text_reference_{pattern.replace(' ', '_')}"
    
    # Check Instructions field (optional, but if present should not be empty placeholder)
    instructions = question.get("Instructions", "").strip()
    if instructions and instructions.upper() in ["[TODO]", "PLACEHOLDER", "XXX"]:
        return False, "invalid_instructions_placeholder"
    
    return True, ""


def validate_questions(input_file: str, output_dir: str, expected_module: int = None) -> Dict:
    """
    Validate all fill-in-the-blank questions using rule-based checks.
    
    Returns:
        Dictionary with validation results
    """
    input_path = Path(input_file)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Load questions
    with open(input_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    questions = data.get("questions", [])
    
    validated = []
    rejected = []
    
    for i, question in enumerate(questions):
        question_id = question.get("question_id", f"fib_{i+1:04d}")
        is_valid, reason = validate_fill_in_blank_format(question, expected_module)
        
        if is_valid:
            question["question_id"] = question_id
            validated.append(question)
        else:
            rejected.append({
                "question_id": question_id,
                "question": question,
                "rejection_reason": reason,
                "rejection_stage": "rule_based"
            })
    
    # Save results
    validated_data = {
        "total_input": len(questions),
        "validated_count": len(validated),
        "rejected_count": len(rejected),
        "validated_at": datetime.now().isoformat(),
        "questions": validated
    }
    
    validated_file = output_dir / "rule_validated_questions.json"
    validated_file.write_text(
        json.dumps(validated_data, indent=2, ensure_ascii=False),
        encoding='utf-8'
    )
    
    if rejected:
        rejected_data = {
            "total_rejected": len(rejected),
            "rejected_at": datetime.now().isoformat(),
            "rejected_questions": rejected
        }
        rejected_file = output_dir / "rule_rejected_questions.json"
        rejected_file.write_text(
            json.dumps(rejected_data, indent=2, ensure_ascii=False),
            encoding='utf-8'
        )
    
    print(f"Rule-based validation complete:")
    print(f"  Validated: {len(validated)}/{len(questions)}")
    print(f"  Rejected: {len(rejected)}/{len(questions)}")
    
    if rejected:
        print(f"\nRejection reasons:")
        reasons = {}
        for r in rejected:
            reason = r["rejection_reason"]
            reasons[reason] = reasons.get(reason, 0) + 1
        for reason, count in sorted(reasons.items(), key=lambda x: x[1], reverse=True):
            print(f"  {reason}: {count}")
    
    return {
        "validated": validated,
        "rejected": rejected,
        "validated_file": str(validated_file),
        "rejected_file": str(output_dir / "rule_rejected_questions.json") if rejected else None
    }


def main():
    parser = argparse.ArgumentParser(description="Rule-based validation for fill-in-the-blank questions")
    parser.add_argument("--input", required=True, help="Input JSON file with questions")
    parser.add_argument("--output", required=True, help="Output directory")
    parser.add_argument("--module", type=int, help="Expected module number (for validation)")
    
    args = parser.parse_args()
    
    try:
        validate_questions(args.input, args.output, args.module)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
