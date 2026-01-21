#!/usr/bin/env python3
"""
Check the status of practice exam generation (Claude API).
Shows progress, completed chapters, costs, and ETA.
"""

import argparse
import json
import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, Tuple

from parse_exam_weights import parse_exam_weights


def get_chapter_status(chapter_num: int, required_count: int, questions_dir: Path) -> Tuple[str, int, float, int]:
    """
    Get status of a chapter.
    Returns: (status, approved_count, cost, attempts)
    Status: 'complete', 'partial', 'failed', 'not_started'
    """
    chapter_output = questions_dir / f"chapter_{chapter_num}" / "approved_questions_final.json"
    
    if not chapter_output.exists():
        return ("not_started", 0, 0.0, 0)
    
    try:
        with open(chapter_output, 'r', encoding='utf-8') as f:
            chapter_data = json.load(f)
        approved_count = chapter_data.get("total", 0)
        cost = chapter_data.get("total_cost", 0.0)
        attempts = chapter_data.get("attempts", 0)
        
        if approved_count >= required_count:
            return ("complete", approved_count, cost, attempts)
        elif approved_count > 0:
            return ("partial", approved_count, cost, attempts)
        else:
            return ("failed", approved_count, cost, attempts)
    except Exception as e:
        return ("failed", 0, 0.0, 0)


def check_exam_status(
    weights_file: str = "exam_weights.md",
    questions_dir: str = ".tmp/exam_generation"
) -> dict:
    """Check the status of exam generation."""
    print("=" * 80)
    print("PRACTICE EXAM GENERATION STATUS (Claude API)")
    print("=" * 80)
    print()
    
    # Load weights
    try:
        chapter_weights = parse_exam_weights(weights_file)
    except Exception as e:
        print(f"Error loading weights file: {e}", file=sys.stderr)
        return {"error": str(e)}
    
    total_chapters = len(chapter_weights)
    total_required = sum(chapter_weights.values())
    
    # Load checkpoint
    checkpoint_file = Path(questions_dir) / "generation_checkpoint_claude.json"
    checkpoint = {}
    if checkpoint_file.exists():
        try:
            with open(checkpoint_file, 'r', encoding='utf-8') as f:
                checkpoint = json.load(f)
        except Exception as e:
            print(f"Warning: Could not load checkpoint: {e}")
    
    questions_dir_path = Path(questions_dir)
    
    # Check each chapter
    status_counts = {
        "complete": 0,
        "partial": 0,
        "failed": 0,
        "not_started": 0
    }
    
    total_approved = 0
    total_cost = 0.0
    chapter_details = []
    
    for chapter_num in sorted(chapter_weights.keys()):
        required_count = chapter_weights[chapter_num]
        status, approved_count, cost, attempts = get_chapter_status(
            chapter_num, required_count, questions_dir_path
        )
        
        status_counts[status] += 1
        total_approved += min(approved_count, required_count)
        total_cost += cost
        
        chapter_details.append({
            "chapter": chapter_num,
            "required": required_count,
            "approved": approved_count,
            "status": status,
            "cost": cost,
            "attempts": attempts
        })
    
    # Print summary
    print("SUMMARY")
    print("-" * 80)
    print(f"Total chapters: {total_chapters}")
    print(f"  [OK] Complete: {status_counts['complete']}")
    print(f"  [PARTIAL] Partial: {status_counts['partial']}")
    print(f"  [FAIL] Failed: {status_counts['failed']}")
    print(f"  [ ] Not started: {status_counts['not_started']}")
    print()
    print(f"Total questions required: {total_required}")
    print(f"Total questions approved: {total_approved} ({100*total_approved/total_required:.1f}%)")
    print(f"Total cost: ${total_cost:.4f}")
    
    if checkpoint.get("start_time"):
        start_time = datetime.fromisoformat(checkpoint["start_time"])
        elapsed = datetime.now() - start_time
        print(f"Started: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Elapsed: {elapsed}")
    
    print()
    
    # Print chapter details
    if status_counts["partial"] > 0 or status_counts["failed"] > 0 or status_counts["not_started"] > 0:
        print("CHAPTER DETAILS")
        print("-" * 80)
        print(f"{'Ch':<4} {'Required':<10} {'Approved':<10} {'Status':<12} {'Cost':<10} {'Attempts':<10}")
        print("-" * 80)
        
        for detail in chapter_details:
            if detail["status"] != "complete":
                status_symbol = {
                    "complete": "[OK]",
                    "partial": "[PARTIAL]",
                    "failed": "[FAIL]",
                    "not_started": "[ ]"
                }.get(detail["status"], "[?]")
                
                print(f"{detail['chapter']:<4} {detail['required']:<10} {detail['approved']:<10} "
                      f"{status_symbol} {detail['status']:<10} ${detail['cost']:<9.4f} {detail['attempts']:<10}")
        
        print()
    
    # Progress bar
    completed = status_counts["complete"]
    progress = 100 * completed / total_chapters if total_chapters > 0 else 0
    bar_length = 50
    filled = int(bar_length * completed / total_chapters) if total_chapters > 0 else 0
    bar = '#' * filled + '.' * (bar_length - filled)
    
    print("PROGRESS")
    print("-" * 80)
    print(f"Chapters: |{bar}| {completed}/{total_chapters} ({progress:.1f}%)")
    print()
    
    # Recommendations
    if status_counts["not_started"] > 0 or status_counts["partial"] > 0 or status_counts["failed"] > 0:
        print("NEXT STEPS")
        print("-" * 80)
        if status_counts["not_started"] > 0:
            print(f"  • {status_counts['not_started']} chapters not started - run generation to begin")
        if status_counts["partial"] > 0:
            print(f"  • {status_counts['partial']} chapters partially complete - run generation to continue")
        if status_counts["failed"] > 0:
            print(f"  • {status_counts['failed']} chapters failed - check logs and retry")
        print()
        print("To continue generation:")
        print("  python execution/generate_practice_exam_claude.py")
        print()
    
    return {
        "total_chapters": total_chapters,
        "status_counts": status_counts,
        "total_required": total_required,
        "total_approved": total_approved,
        "total_cost": total_cost,
        "chapters": chapter_details
    }


def main():
    parser = argparse.ArgumentParser(description="Check practice exam generation status (Claude API)")
    parser.add_argument("--weights-file", default="exam_weights.md", help="Path to exam_weights.md")
    parser.add_argument("--questions-dir", default=".tmp/exam_generation", 
                       help="Directory for intermediate question files")
    
    args = parser.parse_args()
    
    try:
        result = check_exam_status(
            weights_file=args.weights_file,
            questions_dir=args.questions_dir
        )
        
        if "error" in result:
            sys.exit(1)
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
