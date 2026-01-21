#!/usr/bin/env python3
"""
Rule-based validation for multiple choice questions.
Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple


def validate_question_format(question: Dict) -> Tuple[bool, str]:
    """
    Validate question format (rule-based checks).
    
    Returns:
        Tuple of (is_valid, rejection_reason)
    """
    # Check required fields
    required_fields = ["question", "options", "correct_answer", "explanation"]
    for field in required_fields:
        if field not in question:
            return False, f"missing_field_{field}"
    
    # Check question text (French questions can be longer)
    question_text = question.get("question", "").strip()
    if not question_text:
        return False, "empty_question"
    if len(question_text) < 20:
        return False, "question_too_short"
    if len(question_text) > 1000:  # Increased for French content
        return False, "question_too_long"
    
    # Check options
    options = question.get("options", {})
    if not isinstance(options, dict):
        return False, "invalid_options_format"
    
    # Must have exactly 4 options (A, B, C, D)
    expected_keys = {"A", "B", "C", "D"}
    if set(options.keys()) != expected_keys:
        return False, "wrong_number_of_options"
    
    # Check each option
    for key in expected_keys:
        option_text = options.get(key, "").strip()
        if not option_text:
            return False, f"empty_option_{key}"
        if len(option_text) < 5:
            return False, f"option_{key}_too_short"
        # No maximum length limit - options can be as long as needed
    
    # Check for duplicate options
    option_values = [v.strip().lower() for v in options.values()]
    if len(option_values) != len(set(option_values)):
        return False, "duplicate_options"
    
    # Check correct answer
    correct_answer = question.get("correct_answer", "").strip().upper()
    if correct_answer not in expected_keys:
        return False, "invalid_correct_answer"
    
    # Verify correct answer exists in options
    if correct_answer not in options:
        return False, "correct_answer_missing"
    
    # Check explanation
    explanation = question.get("explanation", "").strip()
    if not explanation:
        return False, "missing_explanation"
    if len(explanation) < 10:
        return False, "explanation_too_short"
    
    # Check for text source references (should not be present)
    text_reference_patterns = [
        "selon le texte",
        "selon le texte source",
        "décrit dans le texte",
        "le texte indique",
        "le texte précise",
        "selon le matériel",
        "mentionné dans le texte",
        "le texte mentionne",
        "le texte dit",
        "conforme au texte source",
        "conforme au texte",
        "d'après le texte"
    ]
    full_text_lower = f"{question_text} {json.dumps(options)} {explanation}".lower()
    for pattern in text_reference_patterns:
        if pattern in full_text_lower:
            return False, f"contains_text_reference_{pattern.replace(' ', '_')}"
    
    # Check for placeholder text
    placeholder_indicators = ["[INSERT", "[TODO", "PLACEHOLDER", "XXX"]
    full_text = f"{question_text} {json.dumps(options)} {explanation}".upper()
    for indicator in placeholder_indicators:
        if indicator in full_text:
            return False, "contains_placeholder"
    
    # Check for obvious errors
    if question_text.upper().startswith("OPTION"):
        return False, "question_format_error"
    
    return True, ""


def validate_questions(input_file: str, output_dir: str) -> Dict:
    """
    Validate all questions using rule-based checks.
    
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
        question["question_id"] = question.get("question_id", f"q_{i+1:04d}")
        is_valid, reason = validate_question_format(question)
        
        if is_valid:
            question["validation_status"] = "passed_rule_based"
            validated.append(question)
        else:
            question["validation_status"] = "rejected"
            question["rejection_reason"] = reason
            rejected.append(question)
    
    # Save validated questions
    validated_file = output_dir / "rule_validated_questions.json"
    validated_file.write_text(json.dumps({
        "questions": validated,
        "total_passed": len(validated),
        "timestamp": data.get("timestamp", "")
    }, indent=2), encoding='utf-8')
    
    # Save rejected questions
    rejected_file = output_dir / "rule_rejected_questions.json"
    rejected_file.write_text(json.dumps({
        "questions": rejected,
        "total_rejected": len(rejected),
        "timestamp": data.get("timestamp", "")
    }, indent=2), encoding='utf-8')
    
    print(f"Rule-based validation complete:")
    print(f"  Passed: {len(validated)}")
    print(f"  Rejected: {len(rejected)}")
    print(f"  Validated questions: {validated_file}")
    print(f"  Rejected questions: {rejected_file}")
    
    return {
        "passed": len(validated),
        "rejected": len(rejected),
        "validated_file": str(validated_file),
        "rejected_file": str(rejected_file)
    }


def main():
    parser = argparse.ArgumentParser(description="Validate MCQ using rule-based checks")
    parser.add_argument("--input", required=True, help="Path to input questions JSON file")
    parser.add_argument("--output", default=".tmp/rule_validated", help="Output directory")
    
    args = parser.parse_args()
    
    try:
        validate_questions(args.input, args.output)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

