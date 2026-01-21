#!/usr/bin/env python3
"""
Check status of PrimaryStore pipeline for all elements.
Reports coverage, source counts, and pipeline progress.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional
from collections import defaultdict

# Add core directory to path
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))


def load_syllabus_elements(input_path: Path) -> List[Dict]:
    """Load syllabus elements from JSON."""
    if not input_path.exists():
        print(f"Error: Syllabus file not found: {input_path}", file=sys.stderr)
        sys.exit(1)
    
    with open(input_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    return data.get("elements", [])


def check_status(elements: List[Dict], coverage_report_path: Optional[Path] = None) -> Dict:
    """Check status of all elements."""
    status_counts = defaultdict(int)
    coverage_scores = []
    tier_counts = defaultdict(int)
    
    for element in elements:
        status = element.get("status", "todo")
        status_counts[status] += 1
        
        # Check coverage if available
        coverage = element.get("coverage_score")
        if coverage is not None:
            coverage_scores.append(coverage)
    
    # Load coverage report if available
    coverage_data = {}
    if coverage_report_path and coverage_report_path.exists():
        with open(coverage_report_path, 'r', encoding='utf-8') as f:
            coverage_data = json.load(f)
    
    return {
        "total_elements": len(elements),
        "status_counts": dict(status_counts),
        "coverage_scores": {
            "average": sum(coverage_scores) / len(coverage_scores) if coverage_scores else 0,
            "min": min(coverage_scores) if coverage_scores else 0,
            "max": max(coverage_scores) if coverage_scores else 0,
            "count": len(coverage_scores)
        },
        "coverage_report": coverage_data
    }


def print_status_report(status: Dict):
    """Print formatted status report."""
    print("\n" + "=" * 60)
    print("PrimaryStore Status Report")
    print("=" * 60)
    
    print(f"\nTotal Elements: {status['total_elements']}")
    
    print("\nStatus Distribution:")
    status_counts = status['status_counts']
    for stat in ["todo", "in_progress", "covered", "partial", "needs_review", "needs_sources"]:
        count = status_counts.get(stat, 0)
        if count > 0:
            percentage = (count / status['total_elements']) * 100
            print(f"  {stat:20s}: {count:3d} ({percentage:5.1f}%)")
    
    coverage = status['coverage_scores']
    if coverage['count'] > 0:
        print(f"\nCoverage Scores:")
        print(f"  Average: {coverage['average']:.1f}")
        print(f"  Range:   {coverage['min']:.1f} - {coverage['max']:.1f}")
        print(f"  Scored:  {coverage['count']} elements")
    
    # Summary
    covered = status_counts.get("covered", 0)
    partial = status_counts.get("partial", 0)
    needs_review = status_counts.get("needs_review", 0)
    todo = status_counts.get("todo", 0)
    
    print(f"\nSummary:")
    print(f"  ✓ Covered:        {covered:3d} elements")
    print(f"  ⚠ Partial:        {partial:3d} elements")
    print(f"  ⚠ Needs Review:  {needs_review:3d} elements")
    print(f"  ⏳ Todo:          {todo:3d} elements")
    print(f"  {'-' * 60}")
    print(f"  Progress:        {covered + partial}/{status['total_elements']} ({((covered + partial) / status['total_elements'] * 100):.1f}%)")


def main():
    parser = argparse.ArgumentParser(description="Check PrimaryStore pipeline status")
    parser.add_argument("--syllabus", required=True, help="Path to syllabus_elements.json")
    parser.add_argument("--coverage-report", help="Path to coverage_report.json (optional)")
    parser.add_argument("--course", default="erci", help="Course name")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    
    args = parser.parse_args()
    
    syllabus_path = Path(args.syllabus)
    coverage_path = Path(args.coverage_report) if args.coverage_report else None
    
    elements = load_syllabus_elements(syllabus_path)
    status = check_status(elements, coverage_path)
    
    if args.json:
        print(json.dumps(status, indent=2))
    else:
        print_status_report(status)


if __name__ == "__main__":
    main()
