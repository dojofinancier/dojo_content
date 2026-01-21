#!/usr/bin/env python3
"""
Main orchestrator for practice exam generation workflow.
Coordinates all steps: weights parsing, file_id detection, question generation, collection, shuffling, and export.
Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from datetime import datetime

import sys
from pathlib import Path

# Add execution directory to path for imports
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))

from parse_exam_weights import parse_exam_weights
from detect_chapter_file_ids import detect_chapter_file_ids


def run_script(script_path: str, args: list) -> dict:
    """Run an execution script and return results."""
    script = Path('core/execution') / script_path
    if not script.exists():
        raise FileNotFoundError(f"Script not found: {script}")
    
    cmd = ["python", str(script)] + args
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    return {
        "success": result.returncode == 0,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "returncode": result.returncode
    }


def generate_practice_exam(
    weights_file: str = "exam_weights.md",
    file_ids_cache: str = 'courses/negp/config/chapter_file_ids.json",
    output_dir: str = "exam",
    questions_dir: str = ".tmp/exam_generation",
    model: str = "gpt-5-mini",  # Using Chat Completions API which supports gpt-5-mini
    vector_store_id: str = None,
    seed: int = None,
    max_attempts: int = 5,
    batch_size: int = 10,
    resume: bool = True,
    skip_completed: bool = True
) -> dict:
    """
    Generate a complete practice exam.
    
    Args:
        weights_file: Path to exam_weights.md
        file_ids_cache: Path to cache file for file_ids
        output_dir: Output directory for final exam
        questions_dir: Directory for intermediate question files
        model: OpenAI model to use
        vector_store_id: Optional vector store ID
        seed: Random seed for reproducibility
        max_attempts: Maximum generation attempts per chapter
        batch_size: Questions per batch
    
    Returns:
        Dictionary with generation results
    """
    print("=" * 60)
    print("PRACTICE EXAM GENERATION WORKFLOW")
    print("=" * 60)
    print(f"Weights file: {weights_file}")
    print(f"Output directory: {output_dir}")
    print(f"Model: {model}")
    print()
    
    # Step 1: Parse exam weights
    print("Step 1: Parsing exam weights...")
    chapter_weights = parse_exam_weights(weights_file)
    print(f"  Found {len(chapter_weights)} chapters")
    print(f"  Total questions required: {sum(chapter_weights.values())}")
    
    # Step 2: Detect file_ids
    print("\nStep 2: Detecting chapter file_ids...")
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OPENAI_API_KEY not set in environment")
    
    chapter_file_ids = detect_chapter_file_ids(api_key, file_ids_cache)
    print(f"  Found {len(chapter_file_ids)} chapter file_ids")
    
    # Verify all chapters have file_ids
    missing_chapters = []
    for chapter_num in chapter_weights.keys():
        if chapter_num not in chapter_file_ids:
            missing_chapters.append(chapter_num)
    
    if missing_chapters:
        print(f"\nWARNING: Missing file_ids for chapters: {missing_chapters}")
        print("  These chapters will be skipped")
    
    # Step 3: Generate questions for each chapter (with resume support)
    print("\nStep 3: Generating questions for each chapter...")
    print("=" * 60)
    
    # Checkpoint file to track progress
    checkpoint_file = Path(questions_dir) / "generation_checkpoint.json"
    completed_chapters = set()
    
    # Load checkpoint if it exists and resume is enabled
    if resume and checkpoint_file.exists():
        try:
            with open(checkpoint_file, 'r', encoding='utf-8') as f:
                checkpoint_data = json.load(f)
                completed_chapters = set(checkpoint_data.get("completed_chapters", []))
                if completed_chapters:
                    print(f"  Resuming from checkpoint: {len(completed_chapters)} chapters already completed")
        except Exception as e:
            print(f"  Warning: Could not load checkpoint: {e}")
    elif not resume:
        print("  Resume disabled - will regenerate all chapters")
    
    generation_results = []
    for chapter_num in sorted(chapter_weights.keys()):
        if chapter_num not in chapter_file_ids:
            print(f"\nSkipping Chapter {chapter_num}: No file_id found")
            continue
        
        # Check if chapter is already complete (if skip_completed is enabled)
        chapter_output = Path(questions_dir) / f"chapter_{chapter_num}" / "approved_questions_final.json"
        required_count = chapter_weights[chapter_num]
        
        if skip_completed and chapter_output.exists():
            try:
                with open(chapter_output, 'r', encoding='utf-8') as f:
                    chapter_data = json.load(f)
                approved_count = chapter_data.get("total", 0)
                
                if approved_count >= required_count:
                    print(f"\nChapter {chapter_num}: Already complete ({approved_count}/{required_count} approved) - SKIPPING")
                    completed_chapters.add(chapter_num)
                    generation_results.append({
                        "chapter": chapter_num,
                        "required": required_count,
                        "approved": approved_count,
                        "attempts": chapter_data.get("attempts", 0),
                        "status": "skipped_already_complete"
                    })
                    # Update checkpoint
                    checkpoint_data = {"completed_chapters": list(completed_chapters)}
                    checkpoint_file.write_text(json.dumps(checkpoint_data, indent=2), encoding='utf-8')
                    continue
                else:
                    print(f"\nChapter {chapter_num}: Partial completion ({approved_count}/{required_count}), continuing generation...")
            except Exception as e:
                print(f"  Warning: Could not read chapter {chapter_num} output: {e}")
        
        # Generate questions for this chapter
        file_id = chapter_file_ids[chapter_num]
        
        print(f"\nGenerating Chapter {chapter_num}...")
        result = run_script("generate_chapter_questions.py", [
            "--chapter", str(chapter_num),
            "--file-id", file_id,
            "--required", str(required_count),
            "--output", questions_dir,
            "--model", model,
            "--max-attempts", str(max_attempts),
            "--batch-size", str(batch_size)
        ] + (["--vector-store-id", vector_store_id] if vector_store_id else []))
        
        if result["success"]:
            print(result["stdout"])
        else:
            print(f"ERROR: Chapter {chapter_num} generation failed:", file=sys.stderr)
            print(result["stderr"], file=sys.stderr)
        
        # Parse result and update checkpoint
        try:
            if chapter_output.exists():
                with open(chapter_output, 'r', encoding='utf-8') as f:
                    chapter_data = json.load(f)
                approved_count = chapter_data.get("total", 0)
                
                if approved_count >= required_count:
                    completed_chapters.add(chapter_num)
                
                generation_results.append({
                    "chapter": chapter_num,
                    "required": required_count,
                    "approved": approved_count,
                    "attempts": chapter_data.get("attempts", 0)
                })
                
                # Update checkpoint after each chapter
                checkpoint_data = {"completed_chapters": list(completed_chapters)}
                checkpoint_file.write_text(json.dumps(checkpoint_data, indent=2), encoding='utf-8')
        except Exception as e:
            print(f"  Warning: Could not parse results for Chapter {chapter_num}: {e}", file=sys.stderr)
    
    # Step 4: Collect questions (only if all chapters are complete or we have enough)
    print("\n" + "=" * 60)
    print("Step 4: Collecting questions from all chapters...")
    print("=" * 60)
    
    # Check if we have enough questions to proceed
    total_available = 0
    for chapter_num in sorted(chapter_weights.keys()):
        chapter_output = Path(questions_dir) / f"chapter_{chapter_num}" / "approved_questions_final.json"
        if chapter_output.exists():
            try:
                with open(chapter_output, 'r', encoding='utf-8') as f:
                    chapter_data = json.load(f)
                total_available += min(chapter_data.get("total", 0), chapter_weights[chapter_num])
            except:
                pass
    
    total_required = sum(chapter_weights.values())
    if total_available < total_required:
        print(f"\nWARNING: Only {total_available}/{total_required} questions available.")
        print("Some chapters are incomplete.")
        print("\nOptions:")
        print("  1. Run the command again to continue generating missing chapters")
        print("  2. Use 'python cli.py generate-chapter --chapter N' to generate specific chapters")
        print("  3. Proceeding with collection using available questions (exam may be incomplete)")
        print()
    
    # Save weights to temp file for collection script
    weights_temp = Path(questions_dir) / "chapter_weights.json"
    weights_temp.parent.mkdir(parents=True, exist_ok=True)
    weights_temp.write_text(
        json.dumps(chapter_weights, indent=2),
        encoding='utf-8'
    )
    
    collected_file = Path(questions_dir) / "collected_questions.json"
    result = run_script("collect_exam_questions.py", [
        "--weights", str(weights_temp),
        "--questions-dir", questions_dir,
        "--output", str(collected_file)
    ] + (["--seed", str(seed)] if seed is not None else []))
    
    if not result["success"]:
        raise RuntimeError(f"Failed to collect questions: {result['stderr']}")
    
    print(result["stdout"])
    
    # Step 5: Shuffle questions
    print("\n" + "=" * 60)
    print("Step 5: Shuffling questions...")
    print("=" * 60)
    
    shuffled_file = Path(questions_dir) / "shuffled_questions.json"
    result = run_script("shuffle_exam_questions.py", [
        "--input", str(collected_file),
        "--output", str(shuffled_file)
    ] + (["--seed", str(seed)] if seed is not None else []))
    
    if not result["success"]:
        raise RuntimeError(f"Failed to shuffle questions: {result['stderr']}")
    
    print(result["stdout"])
    
    # Step 6: Export exam
    print("\n" + "=" * 60)
    print("Step 6: Exporting practice exam...")
    print("=" * 60)
    
    exam_name = f"practice_exam_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    result = run_script("export_exam.py", [
        "--input", str(shuffled_file),
        "--output", output_dir,
        "--exam-name", exam_name
    ])
    
    if not result["success"]:
        raise RuntimeError(f"Failed to export exam: {result['stderr']}")
    
    print(result["stdout"])
    
    # Final summary
    print("\n" + "=" * 60)
    print("PRACTICE EXAM GENERATION COMPLETE")
    print("=" * 60)
    
    # Load final exam data for summary
    with open(shuffled_file, 'r', encoding='utf-8') as f:
        exam_data = json.load(f)
    
    total_questions = len(exam_data.get("questions", []))
    total_required = sum(chapter_weights.values())
    
    print(f"Total questions required: {total_required}")
    print(f"Total questions generated: {total_questions}")
    
    if total_questions < total_required:
        print(f"\nWARNING: Only {total_questions}/{total_required} questions generated")
    
    print(f"\nExam saved to: {output_dir}/")
    print(f"  JSON: {output_dir}/json/{exam_name}.json")
    print(f"  CSV: {output_dir}/csv/{exam_name}.csv")
    print(f"  Markdown: {output_dir}/md/{exam_name}.md")
    print(f"  Metadata: {output_dir}/{exam_name}_metadata.json")
    
    return {
        "success": True,
        "exam_name": exam_name,
        "total_questions": total_questions,
        "total_required": total_required,
        "output_dir": output_dir,
        "generation_results": generation_results
    }


def main():
    parser = argparse.ArgumentParser(description="Generate practice exam")
    parser.add_argument("--weights-file", default="exam_weights.md", help="Path to exam_weights.md")
    parser.add_argument("--file-ids-cache", default='courses/negp/config/chapter_file_ids.json", 
                       help="Path to file_ids cache file")
    parser.add_argument("--output-dir", default="exam", help="Output directory for exam")
    parser.add_argument("--questions-dir", default=".tmp/exam_generation", 
                       help="Directory for intermediate question files")
    parser.add_argument("--model", default="gpt-5-mini", help="OpenAI model to use (gpt-5-mini supported via Chat Completions API)")
    parser.add_argument("--vector-store-id", help="Optional vector store ID")
    parser.add_argument("--seed", type=int, help="Random seed for reproducibility")
    parser.add_argument("--max-attempts", type=int, default=5, help="Max generation attempts per chapter")
    parser.add_argument("--batch-size", type=int, default=10, help="Questions per batch")
    parser.add_argument("--no-resume", action="store_true", help="Don't resume from checkpoint (start fresh)")
    parser.add_argument("--no-skip", action="store_true", help="Don't skip already-completed chapters")
    
    args = parser.parse_args()
    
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
            resume=not args.no_resume,
            skip_completed=not args.no_skip
        )
        
        if result["total_questions"] < result["total_required"]:
            print("\nWARNING: Not all required questions were generated", file=sys.stderr)
            sys.exit(1)
        
        print("\n[OK] Practice exam generation complete!")
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
