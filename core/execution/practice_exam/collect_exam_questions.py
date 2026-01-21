#!/usr/bin/env python3
"""
Collect questions from all chapters and randomly select the required number per chapter.
Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import random
import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, List


def collect_exam_questions(
    chapter_weights: Dict[int, int],
    questions_dir: str,
    seed: int = None
) -> List[Dict]:
    """
    Collect questions from all chapters and randomly select required number per chapter.
    
    Args:
        chapter_weights: Dictionary mapping chapter number to required question count
        questions_dir: Directory containing chapter question files
        seed: Optional random seed for reproducibility
    
    Returns:
        List of selected questions with chapter metadata
    """
    if seed is not None:
        random.seed(seed)
    
    questions_dir_path = Path(questions_dir)
    all_selected_questions = []
    
    print(f"\n{'='*60}")
    print("Collecting Questions from Chapters")
    print(f"{'='*60}")
    
    for chapter_num in sorted(chapter_weights.keys()):
        required_count = chapter_weights[chapter_num]
        
        # Find approved questions file for this chapter
        chapter_dir = questions_dir_path / f"chapter_{chapter_num}"
        approved_file = chapter_dir / "approved_questions_final.json"
        
        if not approved_file.exists():
            print(f"\nWARNING: Chapter {chapter_num}: File not found: {approved_file}")
            print(f"  Required: {required_count} questions")
            print(f"  Available: 0 questions")
            continue
        
        # Load approved questions
        with open(approved_file, 'r', encoding='utf-8') as f:
            chapter_data = json.load(f)
        
        available_questions = chapter_data.get("questions", [])
        available_count = len(available_questions)
        
        print(f"\nChapter {chapter_num}:")
        print(f"  Required: {required_count}")
        print(f"  Available: {available_count}")
        
        if available_count < required_count:
            print(f"  WARNING: Only {available_count} questions available, need {required_count}")
            print(f"  Using all {available_count} available questions")
            selected_questions = available_questions
        else:
            # Randomly select exactly the required number
            selected_questions = random.sample(available_questions, required_count)
            print(f"  Selected: {required_count} questions")
        
        # Add chapter metadata to each question
        for question in selected_questions:
            question["chapter"] = chapter_num
            question["exam_metadata"] = {
                "selected_at": datetime.now().isoformat(),
                "chapter": chapter_num
            }
        
        all_selected_questions.extend(selected_questions)
    
    total_required = sum(chapter_weights.values())
    total_selected = len(all_selected_questions)
    
    print(f"\n{'='*60}")
    print("Collection Summary")
    print(f"{'='*60}")
    print(f"Total required: {total_required}")
    print(f"Total selected: {total_selected}")
    
    if total_selected < total_required:
        print(f"\nWARNING: Only {total_selected}/{total_required} questions collected")
    
    return all_selected_questions


def main():
    parser = argparse.ArgumentParser(description="Collect questions from all chapters")
    parser.add_argument("--weights", required=True, help="JSON file with chapter weights")
    parser.add_argument("--questions-dir", required=True, help="Directory with chapter question files")
    parser.add_argument("--output", required=True, help="Output JSON file")
    parser.add_argument("--seed", type=int, help="Random seed for reproducibility")
    
    args = parser.parse_args()
    
    try:
        # Load weights
        with open(args.weights, 'r', encoding='utf-8') as f:
            chapter_weights = json.load(f)
        
        # Convert string keys to int if needed
        if isinstance(list(chapter_weights.keys())[0], str):
            chapter_weights = {int(k): v for k, v in chapter_weights.items()}
        
        # Collect questions
        questions = collect_exam_questions(
            chapter_weights=chapter_weights,
            questions_dir=args.questions_dir,
            seed=args.seed
        )
        
        # Save collected questions
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        output_data = {
            "questions": questions,
            "total": len(questions),
            "chapter_distribution": {
                chapter: sum(1 for q in questions if q.get("chapter") == chapter)
                for chapter in sorted(chapter_weights.keys())
            },
            "timestamp": datetime.now().isoformat(),
            "seed": args.seed
        }
        
        output_path.write_text(
            json.dumps(output_data, indent=2, ensure_ascii=False),
            encoding='utf-8'
        )
        
        print(f"\nSaved {len(questions)} questions to: {output_path}")
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
