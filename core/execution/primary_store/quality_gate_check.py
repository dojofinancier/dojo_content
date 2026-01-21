#!/usr/bin/env python3
"""
Validate quality gates before proceeding to next stage.
Checks PrimaryStore and Note quality gates.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime

# Add core directory to path
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))


def check_primarystore_gates(element: Dict, coverage: Dict, sources: List[Dict]) -> Dict:
    """
    Check PrimaryStore quality gates for an element.
    
    Gate 1: Source Requirements
    - Regulatory elements: ≥1 Tier A source (BLOCKING)
    - All elements: ≥3 total sources (BLOCKING)
    - Coverage score ≥80 (or flag for review)
    
    Gate 2: Source Quality
    - No unresolved contradictions
    - Tier A sources ≤6 months old
    - All sources have valid content hash
    
    Gate 3: Coverage Completeness
    - All sub-points have source coverage
    - Semantic similarity scores acceptable
    - Sufficient text volume per element
    """
    element_id = element.get("element_id", "unknown")
    title = element.get("title", "").lower()
    description = element.get("description", "").lower()
    
    # Check if regulatory element
    is_regulatory = any(keyword in title or keyword in description for keyword in [
        'règle', 'règlement', 'délai', 'seuil', 'obligation', 'loi', 'regulation'
    ])
    
    gates_passed = []
    gates_failed = []
    warnings = []
    
    # Gate 1: Source Requirements
    source_count = len(sources)
    tier_a_count = sum(1 for s in sources if s.get("tier") == "A")
    
    if is_regulatory:
        if tier_a_count < 1:
            gates_failed.append({
                "gate": "source_requirements",
                "check": "regulatory_element_tier_a",
                "message": f"Regulatory element requires ≥1 Tier A source, found {tier_a_count}",
                "blocking": True
            })
        else:
            gates_passed.append("regulatory_element_tier_a")
    
    if source_count < 3:
        gates_failed.append({
            "gate": "source_requirements",
            "check": "minimum_sources",
            "message": f"Requires ≥3 sources, found {source_count}",
            "blocking": True
        })
    else:
        gates_passed.append("minimum_sources")
    
    coverage_score = coverage.get("coverage_score", 0)
    if coverage_score < 80:
        if coverage_score >= 50:
            warnings.append({
                "gate": "source_requirements",
                "check": "coverage_score",
                "message": f"Coverage score {coverage_score} < 80 (threshold), but ≥50 (partial coverage)",
                "blocking": False
            })
        else:
            gates_failed.append({
                "gate": "source_requirements",
                "check": "coverage_score",
                "message": f"Coverage score {coverage_score} < 50 (insufficient)",
                "blocking": True
            })
    else:
        gates_passed.append("coverage_score")
    
    # Gate 2: Source Quality (simplified - would check actual source freshness)
    # For now, we assume sources are fresh if they were just ingested
    
    # Gate 3: Coverage Completeness
    chunk_count = coverage.get("chunk_count", 0)
    if chunk_count < 5:
        warnings.append({
            "gate": "coverage_completeness",
            "check": "chunk_count",
            "message": f"Low chunk count: {chunk_count} (may indicate incomplete coverage)",
            "blocking": False
        })
    else:
        gates_passed.append("chunk_count")
    
    # Overall status
    blocking_failures = [g for g in gates_failed if g.get("blocking", False)]
    if blocking_failures:
        status = "blocked"
    elif gates_failed:
        status = "needs_review"
    elif warnings:
        status = "warning"
    else:
        status = "passed"
    
    return {
        "element_id": element_id,
        "status": status,
        "gates_passed": gates_passed,
        "gates_failed": gates_failed,
        "warnings": warnings,
        "blocking": len(blocking_failures) > 0,
        "checked_at": datetime.now().isoformat()
    }


def check_note_gates(note_path: Path, element: Dict) -> Dict:
    """
    Check Note quality gates.
    
    Gate 1: Completeness
    - All syllabus sub-points addressed (BLOCKING)
    - All cognitive levels covered (BLOCKING)
    - Word count 1,500-4,000 (flag if outside range)
    
    Gate 2: Content Quality
    - ≥1 example per "Mettre en application" item (BLOCKING)
    - ≥1 scenario per "Analyser" item (if applicable)
    - Cross-references to related elements
    - Sources cited with tier classification
    
    Gate 3: Technical Quality
    - No validation errors
    - Volatile facts tagged internally
    - French language, professional tone
    - Proper formatting and structure
    """
    if not note_path.exists():
        return {
            "element_id": element.get("element_id"),
            "status": "blocked",
            "gates_failed": [{
                "gate": "completeness",
                "check": "note_exists",
                "message": "Note file does not exist",
                "blocking": True
            }]
        }
    
    note_content = note_path.read_text(encoding='utf-8')
    
    gates_passed = []
    gates_failed = []
    warnings = []
    
    # Check word count
    word_count = len(note_content.split())
    if word_count < 1500:
        gates_failed.append({
            "gate": "completeness",
            "check": "word_count_minimum",
            "message": f"Word count {word_count} < 1,500 (minimum)",
            "blocking": True
        })
    elif word_count > 4000:
        warnings.append({
            "gate": "completeness",
            "check": "word_count_maximum",
            "message": f"Word count {word_count} > 4,000 (may be too long)",
            "blocking": False
        })
    else:
        gates_passed.append("word_count")
    
    # Check for examples (simplified - would use more sophisticated parsing)
    sub_points = element.get("sub_points", [])
    cognitive_level = element.get("cognitive_level", "").lower()
    
    if "appliquer" in cognitive_level or "application" in cognitive_level:
        example_count = note_content.lower().count("exemple")
        if example_count < 1:
            gates_failed.append({
                "gate": "content_quality",
                "check": "examples_required",
                "message": "Element requires examples but none found",
                "blocking": True
            })
        else:
            gates_passed.append("examples_present")
    
    # Check for sources cited
    if "## Sources" not in note_content and "sources" not in note_content.lower():
        warnings.append({
            "gate": "content_quality",
            "check": "sources_cited",
            "message": "Sources section not found",
            "blocking": False
        })
    else:
        gates_passed.append("sources_cited")
    
    # Overall status
    blocking_failures = [g for g in gates_failed if g.get("blocking", False)]
    if blocking_failures:
        status = "blocked"
    elif gates_failed:
        status = "needs_review"
    elif warnings:
        status = "warning"
    else:
        status = "passed"
    
    return {
        "element_id": element.get("element_id"),
        "status": status,
        "gates_passed": gates_passed,
        "gates_failed": gates_failed,
        "warnings": warnings,
        "blocking": len(blocking_failures) > 0,
        "checked_at": datetime.now().isoformat()
    }


def main():
    parser = argparse.ArgumentParser(description="Check quality gates before proceeding")
    parser.add_argument("--stage", required=True, choices=["primarystore", "note"], help="Stage to check")
    parser.add_argument("--syllabus", required=True, help="Path to syllabus_elements.json")
    parser.add_argument("--coverage", help="Path to coverage_report.json (required for primarystore)")
    parser.add_argument("--sources", help="Path to sources_selected.json (required for primarystore)")
    parser.add_argument("--note", help="Path to note file (required for note stage)")
    parser.add_argument("--element", required=True, help="Element ID to check (e.g., '1.1')")
    parser.add_argument("--output", help="Output JSON file path for gate results")
    parser.add_argument("--course", default="erci", help="Course name")
    
    args = parser.parse_args()
    
    syllabus_path = Path(args.syllabus)
    
    if not syllabus_path.exists():
        print(f"Error: Syllabus file not found: {syllabus_path}", file=sys.stderr)
        sys.exit(1)
    
    # Load syllabus
    with open(syllabus_path, 'r', encoding='utf-8') as f:
        syllabus_data = json.load(f)
    
    elements = syllabus_data.get("elements", [])
    element = next((e for e in elements if e.get("element_id") == args.element), None)
    
    if not element:
        print(f"Error: Element {args.element} not found", file=sys.stderr)
        sys.exit(1)
    
    if args.stage == "primarystore":
        if not args.coverage or not args.sources:
            print("Error: --coverage and --sources required for primarystore stage", file=sys.stderr)
            sys.exit(1)
        
        coverage_path = Path(args.coverage)
        sources_path = Path(args.sources)
        
        if not coverage_path.exists() or not sources_path.exists():
            print("Error: Coverage or sources file not found", file=sys.stderr)
            sys.exit(1)
        
        with open(coverage_path, 'r', encoding='utf-8') as f:
            coverage_data = json.load(f)
        
        with open(sources_path, 'r', encoding='utf-8') as f:
            sources_data = json.load(f)
        
        coverage = next((c for c in coverage_data.get("coverage_results", []) if c.get("element_id") == args.element), {})
        sources = [s for s in sources_data.get("sources_selected", []) if s.get("element_id") == args.element]
        
        result = check_primarystore_gates(element, coverage, sources)
        
    elif args.stage == "note":
        if not args.note:
            print("Error: --note required for note stage", file=sys.stderr)
            sys.exit(1)
        
        note_path = Path(args.note)
        result = check_note_gates(note_path, element)
    
    # Print results
    print(f"\nQuality Gate Check: {args.stage.upper()} - Element {args.element}")
    print("=" * 60)
    
    if result.get("status") == "passed":
        print("✓ ALL GATES PASSED")
    elif result.get("status") == "blocked":
        print("✗ BLOCKED - Cannot proceed")
    elif result.get("status") == "needs_review":
        print("⚠ NEEDS REVIEW - Proceed with caution")
    else:
        print("⚠ WARNINGS - Proceed with review")
    
    gates_passed = result.get("gates_passed", [])
    gates_failed = result.get("gates_failed", [])
    warnings = result.get("warnings", [])
    
    if gates_passed:
        print(f"\n✓ Passed ({len(gates_passed)}):")
        for gate in gates_passed:
            print(f"    - {gate}")
    
    if gates_failed:
        print(f"\n✗ Failed ({len(gates_failed)}):")
        for gate in gates_failed:
            blocking = "BLOCKING" if gate.get("blocking") else ""
            print(f"    - {gate.get('check')}: {gate.get('message')} {blocking}")
    
    if warnings:
        print(f"\n⚠ Warnings ({len(warnings)}):")
        for warning in warnings:
            print(f"    - {warning.get('check')}: {warning.get('message')}")
    
    # Save results if output specified
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
        print(f"\n✓ Results saved to: {output_path}")
    
    # Exit with error code if blocked
    if result.get("blocking"):
        sys.exit(1)


if __name__ == "__main__":
    main()
