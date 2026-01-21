#!/usr/bin/env python3
"""
Generate practice exam using Claude API with batch processing and progress tracking.
Uses optimized Claude pipeline with feedback loops and cost optimizations.
Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Tuple

# Add execution directory to path for imports
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))

from parse_exam_weights import parse_exam_weights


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


def format_time(seconds: float) -> str:
    """Format seconds into human-readable time."""
    if seconds < 60:
        return f"{seconds:.1f}s"
    elif seconds < 3600:
        return f"{seconds/60:.1f}m"
    else:
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        return f"{hours}h {minutes}m"


def print_progress_bar(current: int, total: int, prefix: str = "", suffix: str = "", length: int = 40):
    """Print a progress bar."""
    if total == 0:
        return
    
    percent = 100 * (current / total)
    filled = int(length * current / total)
    bar = '█' * filled + '░' * (length - filled)
    
    print(f'\r{prefix} |{bar}| {current}/{total} ({percent:.1f}%) {suffix}', end='', flush=True)
    
    if current >= total:
        print()  # New line when complete


def load_checkpoint(checkpoint_file: Path) -> Dict:
    """Load checkpoint data."""
    if checkpoint_file.exists():
        try:
            with open(checkpoint_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"  Warning: Could not load checkpoint: {e}")
    return {
        "completed_chapters": [],
        "failed_chapters": [],
        "start_time": None,
        "total_cost": 0.0,
        "generation_results": []
    }


def save_checkpoint(checkpoint_file: Path, data: Dict):
    """Save checkpoint data."""
    checkpoint_file.parent.mkdir(parents=True, exist_ok=True)
    checkpoint_file.write_text(json.dumps(data, indent=2), encoding='utf-8')


def get_chapter_status(chapter_num: int, required_count: int, questions_dir: Path) -> Tuple[str, int, float]:
    """
    Get status of a chapter.
    Returns: (status, approved_count, cost)
    Status: 'complete', 'partial', 'failed', 'not_started'
    """
    chapter_output = questions_dir / f"chapter_{chapter_num}" / "approved_questions_final.json"
    
    if not chapter_output.exists():
        return ("not_started", 0, 0.0)
    
    try:
        with open(chapter_output, 'r', encoding='utf-8') as f:
            chapter_data = json.load(f)
        approved_count = chapter_data.get("total", 0)
        cost = chapter_data.get("total_cost", 0.0)
        
        if approved_count >= required_count:
            return ("complete", approved_count, cost)
        elif approved_count > 0:
            return ("partial", approved_count, cost)
        else:
            return ("failed", approved_count, cost)
    except Exception as e:
        return ("failed", 0, 0.0)


def generate_practice_exam_claude(
    weights_file: str = "exam_weights.md",
    output_dir: str = "exam",
    questions_dir: str = ".tmp/exam_generation",
    max_attempts: int = 5,
    batch_size: int = 5,  # Process chapters in batches
    resume: bool = True,
    skip_completed: bool = True,
    progress_update_interval: int = 1  # Update progress every N chapters
) -> dict:
    """
    Generate a complete practice exam using Claude API with batch processing and progress tracking.
    
    Args:
        weights_file: Path to exam_weights.md
        output_dir: Output directory for final exam
        questions_dir: Directory for intermediate question files
        max_attempts: Maximum generation attempts per chapter
        batch_size: Number of chapters to process in parallel (for progress tracking, actual processing is sequential)
        resume: Resume from checkpoint if available
        skip_completed: Skip chapters that are already complete
        progress_update_interval: Update progress display every N chapters
    
    Returns:
        Dictionary with generation results
    """
    print("=" * 80)
    print("PRACTICE EXAM GENERATION WORKFLOW (Claude API - Optimized)")
    print("=" * 80)
    print(f"Weights file: {weights_file}")
    print(f"Output directory: {output_dir}")
    print(f"Models: Opus (Stage 1), Sonnet (Stages 2-3), Haiku (validation)")
    print()
    
    # Step 1: Parse exam weights
    print("Step 1: Parsing exam weights...")
    chapter_weights = parse_exam_weights(weights_file)
    total_chapters = len(chapter_weights)
    total_required = sum(chapter_weights.values())
    print(f"  Found {total_chapters} chapters")
    print(f"  Total questions required: {total_required}")
    print()
    
    # Step 2: Load checkpoint
    checkpoint_file = Path(questions_dir) / "generation_checkpoint_claude.json"
    checkpoint = load_checkpoint(checkpoint_file)
    
    if resume and checkpoint.get("completed_chapters"):
        print(f"Step 2: Resuming from checkpoint...")
        print(f"  {len(checkpoint['completed_chapters'])} chapters already completed")
        print(f"  Total cost so far: ${checkpoint.get('total_cost', 0.0):.4f}")
    else:
        print("Step 2: Starting fresh generation...")
        checkpoint = {
            "completed_chapters": [],
            "failed_chapters": [],
            "start_time": datetime.now().isoformat(),
            "total_cost": 0.0,
            "generation_results": []
        }
    
    print()
    
    # Step 3: Generate questions for each chapter
    print("Step 3: Generating questions for each chapter...")
    print("=" * 80)
    
    questions_dir_path = Path(questions_dir)
    questions_dir_path.mkdir(parents=True, exist_ok=True)
    
    start_time = time.time()
    generation_results = checkpoint.get("generation_results", [])
    completed_chapters = set(checkpoint.get("completed_chapters", []))
    failed_chapters = set(checkpoint.get("failed_chapters", []))
    total_cost = checkpoint.get("total_cost", 0.0)
    
    # Get list of chapters to process
    chapters_to_process = []
    for chapter_num in sorted(chapter_weights.keys()):
        required_count = chapter_weights[chapter_num]
        status, approved_count, cost = get_chapter_status(chapter_num, required_count, questions_dir_path)
        
        if skip_completed and status == "complete":
            completed_chapters.add(chapter_num)
            if chapter_num not in [r["chapter"] for r in generation_results]:
                generation_results.append({
                    "chapter": chapter_num,
                    "required": required_count,
                    "approved": approved_count,
                    "attempts": 0,
                    "status": "skipped_already_complete",
                    "cost": cost
                })
            print(f"Chapter {chapter_num}: Already complete ({approved_count}/{required_count} approved) - SKIPPING")
            continue
        
        chapters_to_process.append((chapter_num, required_count, status))
    
    total_to_process = len(chapters_to_process)
    
    if total_to_process == 0:
        print("\nAll chapters are already complete!")
    else:
        print(f"\nProcessing {total_to_process} chapter(s)...")
        print()
        
        for idx, (chapter_num, required_count, previous_status) in enumerate(chapters_to_process, 1):
            # Progress display
            elapsed = time.time() - start_time
            avg_time_per_chapter = elapsed / idx if idx > 0 else 0
            remaining_chapters = total_to_process - idx
            eta_seconds = avg_time_per_chapter * remaining_chapters
            
            print(f"[{idx}/{total_to_process}] Chapter {chapter_num} (Required: {required_count})")
            print(f"  Elapsed: {format_time(elapsed)} | ETA: {format_time(eta_seconds)}")
            
            if previous_status == "partial":
                print(f"  Resuming partial generation...")
            
            chapter_start_time = time.time()
            
            # Generate questions for this chapter
            result = run_script("generate_chapter_questions_claude.py", [
                "--chapter", str(chapter_num),
                "--required", str(required_count),
                "--output", questions_dir,
                "--max-attempts", str(max_attempts)
            ])
            
            chapter_elapsed = time.time() - chapter_start_time
            
            if result["success"]:
                # Parse result
                chapter_output = questions_dir_path / f"chapter_{chapter_num}" / "approved_questions_final.json"
                if chapter_output.exists():
                    try:
                        with open(chapter_output, 'r', encoding='utf-8') as f:
                            chapter_data = json.load(f)
                        approved_count = chapter_data.get("total", 0)
                        chapter_cost = chapter_data.get("total_cost", 0.0)
                        attempts = chapter_data.get("attempts", 0)
                        
                        total_cost += chapter_cost
                        
                        if approved_count >= required_count:
                            completed_chapters.add(chapter_num)
                            if chapter_num in failed_chapters:
                                failed_chapters.remove(chapter_num)
                            status = "complete"
                        else:
                            failed_chapters.add(chapter_num)
                            status = "partial"
                        
                        # Update or add result
                        result_idx = next((i for i, r in enumerate(generation_results) if r.get("chapter") == chapter_num), None)
                        result_data = {
                            "chapter": chapter_num,
                            "required": required_count,
                            "approved": approved_count,
                            "attempts": attempts,
                            "status": status,
                            "cost": chapter_cost,
                            "time_elapsed": chapter_elapsed
                        }
                        
                        if result_idx is not None:
                            generation_results[result_idx] = result_data
                        else:
                            generation_results.append(result_data)
                        
                        print(f"  ✓ Approved: {approved_count}/{required_count} | Cost: ${chapter_cost:.4f} | Time: {format_time(chapter_elapsed)}")
                        
                    except Exception as e:
                        print(f"  ✗ Error parsing results: {e}", file=sys.stderr)
                        failed_chapters.add(chapter_num)
                else:
                    print(f"  ✗ No output file found", file=sys.stderr)
                    failed_chapters.add(chapter_num)
            else:
                print(f"  ✗ Generation failed:", file=sys.stderr)
                print(f"    {result['stderr']}", file=sys.stderr)
                failed_chapters.add(chapter_num)
            
            # Update checkpoint after each chapter
            checkpoint_data = {
                "completed_chapters": list(completed_chapters),
                "failed_chapters": list(failed_chapters),
                "start_time": checkpoint.get("start_time", datetime.now().isoformat()),
                "total_cost": total_cost,
                "generation_results": generation_results,
                "last_updated": datetime.now().isoformat()
            }
            save_checkpoint(checkpoint_file, checkpoint_data)
            
            # Progress summary
            completed_count = len(completed_chapters)
            print(f"  Progress: {completed_count}/{total_chapters} chapters complete | Total cost: ${total_cost:.4f}")
            print()
    
    # Final summary
    total_elapsed = time.time() - start_time
    print("=" * 80)
    print("GENERATION SUMMARY")
    print("=" * 80)
    print(f"Chapters processed: {total_to_process}")
    print(f"Chapters completed: {len(completed_chapters)}/{total_chapters}")
    print(f"Chapters failed/partial: {len(failed_chapters)}")
    print(f"Total cost: ${total_cost:.4f}")
    print(f"Total time: {format_time(total_elapsed)}")
    print()
    
    # Calculate total approved questions
    total_approved = 0
    for chapter_num in sorted(chapter_weights.keys()):
        status, approved_count, _ = get_chapter_status(chapter_num, chapter_weights[chapter_num], questions_dir_path)
        total_approved += min(approved_count, chapter_weights[chapter_num])
    
    print(f"Total questions required: {total_required}")
    print(f"Total questions approved: {total_approved}")
    
    if total_approved < total_required:
        print(f"\n⚠ WARNING: Only {total_approved}/{total_required} questions available.")
        print("Some chapters are incomplete. You can:")
        print("  1. Run the command again to continue generating missing chapters")
        print("  2. Use 'python execution/generate_chapter_questions_claude.py --chapter N' for specific chapters")
        print()
        
        if len(failed_chapters) > 0:
            print(f"Failed/Partial chapters: {sorted(failed_chapters)}")
            print()
    
    # Step 4: Collect questions (if we have enough)
    if total_approved >= total_required or len(completed_chapters) == total_chapters:
        print("=" * 80)
        print("Step 4: Collecting questions from all chapters...")
        print("=" * 80)
        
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
        ])
        
        if not result["success"]:
            print(f"Warning: Failed to collect questions: {result['stderr']}", file=sys.stderr)
        else:
            print(result["stdout"])
            
            # Step 5: Shuffle questions
            print("\n" + "=" * 80)
            print("Step 5: Shuffling questions...")
            print("=" * 80)
            
            shuffled_file = Path(questions_dir) / "shuffled_questions.json"
            result = run_script("shuffle_exam_questions.py", [
                "--input", str(collected_file),
                "--output", str(shuffled_file)
            ])
            
            if not result["success"]:
                print(f"Warning: Failed to shuffle questions: {result['stderr']}", file=sys.stderr)
            else:
                print(result["stdout"])
                
                # Step 6: Export exam
                print("\n" + "=" * 80)
                print("Step 6: Exporting practice exam...")
                print("=" * 80)
                
                exam_name = f"practice_exam_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
                result = run_script("export_exam.py", [
                    "--input", str(shuffled_file),
                    "--output", output_dir,
                    "--exam-name", exam_name
                ])
                
                if not result["success"]:
                    print(f"Warning: Failed to export exam: {result['stderr']}", file=sys.stderr)
                else:
                    print(result["stdout"])
                    print(f"\n✓ Exam saved to: {output_dir}/")
    
    return {
        "success": len(completed_chapters) == total_chapters,
        "total_chapters": total_chapters,
        "completed_chapters": len(completed_chapters),
        "failed_chapters": len(failed_chapters),
        "total_questions_required": total_required,
        "total_questions_approved": total_approved,
        "total_cost": total_cost,
        "total_time": total_elapsed,
        "generation_results": generation_results,
        "checkpoint_file": str(checkpoint_file)
    }


def main():
    parser = argparse.ArgumentParser(description="Generate practice exam using Claude API with progress tracking")
    parser.add_argument("--weights-file", default="exam_weights.md", help="Path to exam_weights.md")
    parser.add_argument("--output-dir", default="exam", help="Output directory for exam")
    parser.add_argument("--questions-dir", default=".tmp/exam_generation", 
                       help="Directory for intermediate question files")
    parser.add_argument("--max-attempts", type=int, default=5, help="Max generation attempts per chapter")
    parser.add_argument("--batch-size", type=int, default=5, help="Chapters per batch (for progress tracking)")
    parser.add_argument("--no-resume", action="store_true", help="Don't resume from checkpoint (start fresh)")
    parser.add_argument("--no-skip", action="store_true", help="Don't skip already-completed chapters")
    
    args = parser.parse_args()
    
    try:
        result = generate_practice_exam_claude(
            weights_file=args.weights_file,
            output_dir=args.output_dir,
            questions_dir=args.questions_dir,
            max_attempts=args.max_attempts,
            batch_size=args.batch_size,
            resume=not args.no_resume,
            skip_completed=not args.no_skip
        )
        
        if result["total_questions_approved"] < result["total_questions_required"]:
            print("\n⚠ WARNING: Not all required questions were generated", file=sys.stderr)
            print(f"Checkpoint saved to: {result['checkpoint_file']}", file=sys.stderr)
            print("Run the command again to continue.", file=sys.stderr)
            sys.exit(1)
        
        print("\n✓ Practice exam generation complete!")
        print(f"Checkpoint saved to: {result['checkpoint_file']}")
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
