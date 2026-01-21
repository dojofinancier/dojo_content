#!/usr/bin/env python3
"""
Shuffle exam questions randomly.
Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import random
import sys
from pathlib import Path
from datetime import datetime


def shuffle_questions(questions: list, seed: int = None) -> list:
    """
    Shuffle questions randomly while preserving question integrity.
    
    Args:
        questions: List of question dictionaries
        seed: Optional random seed for reproducibility
    
    Returns:
        Shuffled list of questions
    """
    if seed is not None:
        random.seed(seed)
    
    # Create a copy to avoid modifying original
    shuffled = questions.copy()
    
    # Shuffle in place
    random.shuffle(shuffled)
    
    # Update question IDs to be sequential after shuffling
    for i, question in enumerate(shuffled, 1):
        question["question_id"] = f"q_{i:04d}"
        # Update exam metadata
        if "exam_metadata" not in question:
            question["exam_metadata"] = {}
        question["exam_metadata"]["shuffled_position"] = i
        question["exam_metadata"]["shuffled_at"] = datetime.now().isoformat()
    
    return shuffled


def main():
    parser = argparse.ArgumentParser(description="Shuffle exam questions")
    parser.add_argument("--input", required=True, help="Input JSON file with questions")
    parser.add_argument("--output", required=True, help="Output JSON file")
    parser.add_argument("--seed", type=int, help="Random seed for reproducibility")
    
    args = parser.parse_args()
    
    try:
        # Load questions
        with open(args.input, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        questions = data.get("questions", [])
        print(f"Loaded {len(questions)} questions")
        
        # Shuffle
        shuffled = shuffle_questions(questions, seed=args.seed)
        
        print(f"Shuffled {len(shuffled)} questions")
        
        # Save shuffled questions
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        output_data = {
            "questions": shuffled,
            "total": len(shuffled),
            "shuffled": True,
            "seed": args.seed,
            "timestamp": datetime.now().isoformat(),
            "original_timestamp": data.get("timestamp")
        }
        
        output_path.write_text(
            json.dumps(output_data, indent=2, ensure_ascii=False),
            encoding='utf-8'
        )
        
        print(f"Saved shuffled questions to: {output_path}")
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
