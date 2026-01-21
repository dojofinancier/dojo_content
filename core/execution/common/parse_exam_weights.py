#!/usr/bin/env python3
"""
Parse exam weights from exam_weights.md file.
Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import re
import sys
from pathlib import Path
from typing import Dict


def parse_exam_weights(weights_file: str) -> Dict[int, int]:
    """
    Parse exam_weights.md to extract chapter weights.
    
    Format expected:
    Chapter 1 : 4
    Chapter 2 : 4
    ...
    
    Returns:
        Dictionary mapping chapter number to required question count
    """
    weights_path = Path(weights_file)
    if not weights_path.exists():
        raise FileNotFoundError(f"Weights file not found: {weights_file}")
    
    weights = {}
    
    with open(weights_path, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            
            # Match patterns like:
            # Chapter 1 : 4
            # Chapter	1	:	4  (with tabs)
            # Chapter 1: 4
            pattern = r'[Cc]hapter\s+(\d+)\s*:\s*(\d+)'
            match = re.search(pattern, line)
            
            if match:
                chapter_num = int(match.group(1))
                question_count = int(match.group(2))
                weights[chapter_num] = question_count
            else:
                # Try alternative format: just numbers
                numbers = re.findall(r'\d+', line)
                if len(numbers) >= 2:
                    chapter_num = int(numbers[0])
                    question_count = int(numbers[1])
                    weights[chapter_num] = question_count
                else:
                    print(f"Warning: Could not parse line {line_num}: {line}", file=sys.stderr)
    
    if not weights:
        raise ValueError(f"No valid chapter weights found in {weights_file}")
    
    total_questions = sum(weights.values())
    print(f"Parsed exam weights: {len(weights)} chapters, {total_questions} total questions")
    
    return weights


def main():
    parser = argparse.ArgumentParser(description="Parse exam weights from exam_weights.md")
    parser.add_argument("--input", required=True, help="Path to exam_weights.md file")
    parser.add_argument("--output", help="Optional: Output JSON file with weights")
    
    args = parser.parse_args()
    
    try:
        weights = parse_exam_weights(args.input)
        
        # Print summary
        print("\nChapter Weights:")
        for chapter in sorted(weights.keys()):
            print(f"  Chapter {chapter}: {weights[chapter]} questions")
        print(f"\nTotal: {sum(weights.values())} questions")
        
        # Save to JSON if requested
        if args.output:
            import json
            output_path = Path(args.output)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(json.dumps(weights, indent=2), encoding='utf-8')
            print(f"\nSaved to: {output_path}")
        
        return weights
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
