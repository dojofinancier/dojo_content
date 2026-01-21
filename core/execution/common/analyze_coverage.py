#!/usr/bin/env python3
"""
Analyze coverage of generated questions across text chunks.
Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import sys
from pathlib import Path
from collections import Counter
from typing import Dict, List


def analyze_coverage(
    questions_file: str,
    chunks_metadata_file: str = None,
    output_file: str = None
) -> Dict:
    """
    Analyze how well questions cover the source material.
    
    Args:
        questions_file: Path to generated questions JSON file
        chunks_metadata_file: Path to chunks metadata (optional)
        output_file: Path to save coverage report (optional)
        
    Returns:
        Dictionary with coverage analysis
    """
    questions_path = Path(questions_file)
    
    # Load questions
    with open(questions_path, 'r', encoding='utf-8') as f:
        questions_data = json.load(f)
    
    questions = questions_data.get("questions", [])
    
    # Analyze chunk usage
    chunk_usage = Counter()
    total_questions = len(questions)
    
    for q in questions:
        metadata = q.get("generation_metadata", {})
        chunk_idx = metadata.get("chunk_index")
        if chunk_idx is not None:
            chunk_usage[chunk_idx] += 1
    
    # Load chunks metadata if available
    total_chunks = 0
    if chunks_metadata_file:
        chunks_path = Path(chunks_metadata_file)
        if chunks_path.exists():
            with open(chunks_path, 'r', encoding='utf-8') as f:
                chunks_data = json.load(f)
            total_chunks = chunks_data.get("total_chunks", 0)
    
    # If no chunk metadata, infer from usage
    if total_chunks == 0:
        total_chunks = max(chunk_usage.keys()) + 1 if chunk_usage else 1
    
    # Calculate coverage metrics
    chunks_with_questions = len(chunk_usage)
    chunks_without_questions = total_chunks - chunks_with_questions
    coverage_percentage = (chunks_with_questions / total_chunks * 100) if total_chunks > 0 else 0
    
    # Distribution analysis
    if chunk_usage:
        avg_questions_per_chunk = sum(chunk_usage.values()) / len(chunk_usage)
        max_questions_per_chunk = max(chunk_usage.values())
        min_questions_per_chunk = min(chunk_usage.values())
    else:
        avg_questions_per_chunk = 0
        max_questions_per_chunk = 0
        min_questions_per_chunk = 0
    
    # Build report
    report = {
        "total_questions": total_questions,
        "total_chunks": total_chunks,
        "chunks_with_questions": chunks_with_questions,
        "chunks_without_questions": chunks_without_questions,
        "coverage_percentage": round(coverage_percentage, 2),
        "distribution": {
            "avg_per_chunk": round(avg_questions_per_chunk, 2),
            "max_per_chunk": max_questions_per_chunk,
            "min_per_chunk": min_questions_per_chunk
        },
        "chunk_usage": dict(chunk_usage),
        "recommendations": []
    }
    
    # Generate recommendations
    if coverage_percentage < 50:
        report["recommendations"].append(
            f"Faible couverture: seulement {coverage_percentage:.1f}% des sections sont couvertes. "
            f"Générez plus de questions ou utilisez --ensure-coverage pour mieux répartir."
        )
    
    if max_questions_per_chunk > avg_questions_per_chunk * 2:
        report["recommendations"].append(
            f"Distribution inégale: certaines sections ont {max_questions_per_chunk} questions "
            f"alors que la moyenne est {avg_questions_per_chunk:.1f}. "
            f"Considérez générer des questions pour les sections moins couvertes."
        )
    
    if chunks_without_questions > 0:
        uncovered_chunks = [i for i in range(total_chunks) if i not in chunk_usage]
        report["recommendations"].append(
            f"{chunks_without_questions} section(s) non couverte(s): {uncovered_chunks[:10]}. "
            f"Générez des questions spécifiquement pour ces sections."
        )
    
    if not report["recommendations"]:
        report["recommendations"].append("Couverture excellente! Les questions sont bien réparties.")
    
    # Save report if requested
    if output_file:
        output_path = Path(output_file)
        output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
        print(f"Coverage report saved to: {output_path}")
    
    # Print summary
    print("\n" + "=" * 60)
    print("Coverage Analysis")
    print("=" * 60)
    print(f"Total questions: {total_questions}")
    print(f"Total chunks: {total_chunks}")
    print(f"Chunks with questions: {chunks_with_questions}")
    print(f"Chunks without questions: {chunks_without_questions}")
    print(f"Coverage: {coverage_percentage:.1f}%")
    print(f"\nDistribution:")
    print(f"  Average questions per chunk: {avg_questions_per_chunk:.2f}")
    print(f"  Max questions per chunk: {max_questions_per_chunk}")
    print(f"  Min questions per chunk: {min_questions_per_chunk}")
    print(f"\nRecommendations:")
    for rec in report["recommendations"]:
        print(f"  - {rec}")
    
    return report


def main():
    parser = argparse.ArgumentParser(description="Analyze coverage of questions across text chunks")
    parser.add_argument("--questions", required=True, help="Path to generated questions JSON file")
    parser.add_argument("--chunks-metadata", help="Path to chunks metadata JSON file")
    parser.add_argument("--output", help="Path to save coverage report")
    
    args = parser.parse_args()
    
    try:
        analyze_coverage(args.questions, args.chunks_metadata, args.output)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

