#!/usr/bin/env python3
"""
Resume practice exam generation from where it left off.
Skips completed chapters and continues with incomplete ones.
"""

import argparse
import json
import sys
from pathlib import Path

from generate_practice_exam import generate_practice_exam


def main():
    parser = argparse.ArgumentParser(description="Resume practice exam generation")
    parser.add_argument("--weights-file", default="exam_weights.md", help="Path to exam_weights.md")
    parser.add_argument("--file-ids-cache", default='courses/negp/config/chapter_file_ids.json", 
                       help="Path to file_ids cache file")
    parser.add_argument("--output-dir", default="exam", help="Output directory for exam")
    parser.add_argument("--questions-dir", default=".tmp/exam_generation", 
                       help="Directory for intermediate question files")
    parser.add_argument("--model", default="gpt-5-mini", help="OpenAI model to use")
    parser.add_argument("--vector-store-id", help="Optional vector store ID")
    parser.add_argument("--seed", type=int, help="Random seed for shuffling")
    parser.add_argument("--max-attempts", type=int, default=5, help="Max generation attempts per chapter")
    parser.add_argument("--batch-size", type=int, default=10, help="Questions per batch")
    
    args = parser.parse_args()
    
    print("=" * 60)
    print("RESUMING PRACTICE EXAM GENERATION")
    print("=" * 60)
    print("This will skip already-completed chapters and continue with incomplete ones.")
    print()
    
    try:
        result = generate_practice_exam(
            weights_file=args.weights_file,
            file_ids_cache=args.file_ids_cache,
            output_dir=args.output_dir,
            questions_dir=args.questions_dir,
            model=args.model,
            vector_store_id=args.vector_store_id,
            seed=args.seed,
            max_attempts=args.max_attempts,
            batch_size=args.batch_size,
            resume=True,  # Always resume
            skip_completed=True  # Always skip completed
        )
        
        if result["total_questions"] < result["total_required"]:
            print("\nWARNING: Not all required questions were generated", file=sys.stderr)
            print("You can run this script again to continue generating missing questions.")
            sys.exit(1)
        
        print("\n[OK] Practice exam generation complete!")
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
