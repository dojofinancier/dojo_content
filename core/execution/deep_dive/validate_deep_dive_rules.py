#!/usr/bin/env python3
"""
Rule-based validation for deep dive questions.
Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple
from datetime import datetime


def validate_deep_dive_format(question: Dict, expected_module: int = None) -> Tuple[bool, str]:
    """
    Validate deep dive question format (rule-based checks).
    
    Returns:
        Tuple of (is_valid, rejection_reason)
    """
    # Check required fields
    required_fields = ["ActivityType", "Module", "Instructions", "Topic", "Question1", "Question2", "Question3"]
    for field in required_fields:
        if field not in question:
            return False, f"missing_field_{field.lower()}"
    
    # Check ActivityType
    activity_type = question.get("ActivityType", "").strip().upper()
    if activity_type != "DEEP_DIVE":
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
    
    # Check Instructions field
    instructions = question.get("Instructions", "").strip()
    if not instructions:
        return False, "empty_instructions"
    if len(instructions) < 10:
        return False, "instructions_too_short"
    if len(instructions) > 200:
        return False, "instructions_too_long"
    
    # Check Topic field
    topic = question.get("Topic", "").strip()
    if not topic:
        return False, "empty_topic"
    if len(topic) < 5:
        return False, "topic_too_short"
    if len(topic) > 200:
        return False, "topic_too_long"
    
    # Check Question1, Question2, Question3
    question1 = question.get("Question1", "").strip()
    question2 = question.get("Question2", "").strip()
    question3 = question.get("Question3", "").strip()
    
    for i, q in enumerate([question1, question2, question3], 1):
        if not q:
            return False, f"empty_question{i}"
        if len(q) < 20:
            return False, f"question{i}_too_short"
        if len(q) > 500:
            return False, f"question{i}_too_long"
    
    # Check for placeholder text
    placeholder_indicators = ["[INSERT", "[TODO", "PLACEHOLDER", "XXX", "[...]"]
    full_text = f"{instructions} {topic} {question1} {question2} {question3}".upper()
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
    full_text_lower = f"{instructions} {topic} {question1} {question2} {question3}".lower()
    for pattern in text_reference_patterns:
        if pattern in full_text_lower:
            return False, f"contains_text_reference_{pattern.replace(' ', '_')}"
    
    return True, ""


def validate_questions(input_file: str, output_dir: str, expected_module: int = None) -> Dict:
    """
    Validate all deep dive questions using rule-based checks.
    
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
        question_id = question.get("question_id", f"dd_{i+1:04d}")
        is_valid, reason = validate_deep_dive_format(question, expected_module)
        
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
    parser = argparse.ArgumentParser(description="Rule-based validation for deep dive questions")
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
