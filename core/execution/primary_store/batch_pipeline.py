#!/usr/bin/env python3
"""
Batch pipeline runner for multiple syllabus elements.

Runs the complete pipeline (source discovery → note generation → assessment & improvement)
for multiple elements sequentially, with automatic progression and error handling.

Usage:
    python batch_pipeline.py --elements 1.6 1.7 1.8 1.9 1.10 1.11 --course erci
    python batch_pipeline.py --start 1.6 --end 1.11 --course erci
"""

import argparse
import json
import sys
import subprocess
import atexit
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional

# Add core directory to path
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))

try:
    from supabase import create_client
except ImportError:
    print("Error: supabase-py not installed. Install with: pip install supabase", file=sys.stderr)
    sys.exit(1)

try:
    import psutil
except ImportError:
    print("Error: psutil not installed. Install with: pip install psutil", file=sys.stderr)
    sys.exit(1)

# Try to load dotenv
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import os


def safe_print(text: str):
    """Print text safely, handling Unicode encoding issues."""
    try:
        print(text)
    except UnicodeEncodeError:
        # Fallback: encode to ASCII, ignoring problematic characters
        print(text.encode('ascii', 'ignore').decode('ascii'))


def acquire_lock(lock_path: Path):
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    if lock_path.exists():
        try:
            lock_data = json.loads(lock_path.read_text(encoding="utf-8"))
            pid = lock_data.get("pid")
        except Exception:
            pid = None
        if pid and psutil.pid_exists(pid):
            safe_print(f"ERROR: Lock file exists and process {pid} is running: {lock_path}")
            sys.exit(1)
        try:
            lock_path.unlink()
        except Exception:
            pass

    lock_data = {"pid": os.getpid(), "timestamp": datetime.now().isoformat()}
    lock_path.write_text(json.dumps(lock_data), encoding="utf-8")

    def cleanup():
        try:
            if lock_path.exists():
                lock_path.unlink()
        except Exception:
            pass

    atexit.register(cleanup)


def export_element_to_json(element_id: str, output_path: Path, supabase) -> bool:
    """Export element from database to JSON file."""
    try:
        elem_result = supabase.table("syllabus_elements").select("*").eq("element_id", element_id).execute()
        if not elem_result.data:
            safe_print(f"  ERROR: Element {element_id} not found in database")
            return False
        
        elem = elem_result.data[0]
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump({'elements': [elem]}, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        safe_print(f"  ERROR: Failed to export element {element_id}: {e}")
        return False


def run_command(cmd: List[str], description: str, element_id: str) -> bool:
    """Run a command and return True if successful."""
    safe_print(f"\n{'='*60}")
    safe_print(f"{description} for element {element_id}")
    safe_print(f"{'='*60}")
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            cwd=str(Path(__file__).parent.parent.parent.parent)  # Run from project root
        )
        
        if result.returncode != 0:
            safe_print(f"  ERROR: Command failed with exit code {result.returncode}")
            if result.stderr:
                # Print last 20 lines of stderr
                stderr_lines = result.stderr.split('\n')
                for line in stderr_lines[-20:]:
                    if line.strip():
                        safe_print(f"  {line}")
            return False
        
        # Print output (last 30 lines to avoid overwhelming output)
        if result.stdout:
            lines = result.stdout.split('\n')
            for line in lines[-30:]:  # Last 30 lines
                if line.strip():
                    safe_print(f"  {line}")
        
        return True
    except Exception as e:
        safe_print(f"  ERROR: Failed to run command: {e}")
        import traceback
        traceback.print_exc()
        return False


def run_full_pipeline_for_element(element_id: str, course: str, base_dir: Path, max_iterations: int, assessment_time_budget: Optional[int]) -> Dict:
    """Run the complete pipeline for a single element."""
    safe_print(f"\n{'#'*80}")
    safe_print(f"# PROCESSING ELEMENT {element_id}")
    safe_print(f"{'#'*80}\n")
    
    start_time = datetime.now()
    results = {
        "element_id": element_id,
        "started_at": start_time.isoformat(),
        "completed_at": None,
        "status": "in_progress",
        "steps_completed": [],
        "errors": []
    }
    
    # Initialize Supabase client
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_KEY")
    if not supabase_url or not supabase_key:
        results["errors"].append("SUPABASE_URL and SUPABASE_KEY must be set")
        results["status"] = "failed"
        return results
    
    supabase = create_client(supabase_url, supabase_key)
    
    # Create temporary directory for this element
    tmp_dir = base_dir / "courses" / course / "tmp" / "primary_store"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    
    # Step 1: Export element to JSON
    syllabus_file = tmp_dir / f"syllabus_{element_id}.json"
    if not export_element_to_json(element_id, syllabus_file, supabase):
        results["errors"].append("Failed to export element")
        results["status"] = "failed"
        return results
    results["steps_completed"].append("export_element")
    
    # Step 2: Generate queries
    queries_file = tmp_dir / f"search_queries_{element_id}.json"
    if not run_command(
        [
            sys.executable,
            "core/execution/primary_store/generate_queries.py",
            "--input", str(syllabus_file.relative_to(base_dir)),
            "--element", element_id,
            "--output", str(queries_file.relative_to(base_dir)),
            "--course", course
        ],
        "Generate queries",
        element_id
    ):
        results["errors"].append("Failed to generate queries")
        results["status"] = "failed"
        return results
    results["steps_completed"].append("generate_queries")
    
    # Step 3: Discover sources
    candidates_file = tmp_dir / f"source_candidates_{element_id}.json"
    if not run_command(
        [
            sys.executable,
            "core/execution/primary_store/discover_sources.py",
            "--queries", str(queries_file.relative_to(base_dir)),
            "--output", str(candidates_file.relative_to(base_dir)),
            "--course", course,
            "--max-results-per-query", "10",
            "--delay", "1"
        ],
        "Discover sources",
        element_id
    ):
        results["errors"].append("Failed to discover sources")
        results["status"] = "failed"
        return results
    results["steps_completed"].append("discover_sources")
    
    # Step 4: Score sources
    selected_file = tmp_dir / f"sources_selected_{element_id}.json"
    if not run_command(
        [
            sys.executable,
            "core/execution/primary_store/score_sources.py",
            "--candidates", str(candidates_file.relative_to(base_dir)),
            "--syllabus", str(syllabus_file.relative_to(base_dir)),
            "--output", str(selected_file.relative_to(base_dir)),
            "--course", course,
            "--element", element_id
        ],
        "Score and select sources",
        element_id
    ):
        results["errors"].append("Failed to score sources")
        results["status"] = "failed"
        return results
    results["steps_completed"].append("score_sources")
    
    # Step 5: Ingest sources
    ingested_dir = tmp_dir / f"ingested_{element_id}"
    if not run_command(
        [
            sys.executable,
            "core/execution/primary_store/ingest_sources.py",
            "--sources", str(selected_file.relative_to(base_dir)),
            "--output", str(ingested_dir.relative_to(base_dir)),
            "--course", course,
            "--element", element_id
        ],
        "Ingest sources",
        element_id
    ):
        results["errors"].append("Failed to ingest sources")
        results["status"] = "failed"
        return results
    results["steps_completed"].append("ingest_sources")
    
    # Step 6: Embed chunks
    ingestion_summary = ingested_dir / "ingestion_summary.json"
    if not ingestion_summary.exists():
        results["errors"].append("Ingestion summary not found")
        results["status"] = "failed"
        return results
    
    if not run_command(
        [
            sys.executable,
            "core/execution/primary_store/embed_chunks.py",
            "--ingestion-summary", str(ingestion_summary.relative_to(base_dir)),
            "--sources", str(selected_file.relative_to(base_dir)),
            "--course", course
        ],
        "Embed chunks",
        element_id
    ):
        results["errors"].append("Failed to embed chunks")
        results["status"] = "failed"
        return results
    results["steps_completed"].append("embed_chunks")
    
    # Step 7: Generate note
    notes_dir = base_dir / "courses" / course / "output" / "notes"
    if not run_command(
        [
            sys.executable,
            "core/execution/notes/generate_note.py",
            "--syllabus", str(syllabus_file.relative_to(base_dir)),
            "--sources", str(selected_file.relative_to(base_dir)),
            "--output-dir", str(notes_dir.relative_to(base_dir)),
            "--course", course,
            "--element", element_id
        ],
        "Generate note",
        element_id
    ):
        results["errors"].append("Failed to generate note")
        results["status"] = "failed"
        return results
    results["steps_completed"].append("generate_note")
    
    # Step 8: Assessment & Improvement Pipeline
    assessments_dir = tmp_dir / "assessments"
    assessment_cmd = [
        sys.executable,
        "core/execution/primary_store/assess_and_improve_pipeline.py",
        "--element", element_id,
        "--course", course,
        "--output-dir", str(assessments_dir.relative_to(base_dir)),
        "--max-iterations", str(max_iterations)
    ]
    if assessment_time_budget:
        assessment_cmd.extend(["--time-budget-minutes", str(assessment_time_budget)])

    if not run_command(
        assessment_cmd,
        "Assessment & Improvement",
        element_id
    ):
        fallback_cmd = [
            sys.executable,
            "core/execution/primary_store/assess_and_improve_pipeline.py",
            "--element", element_id,
            "--course", course,
            "--output-dir", str(assessments_dir.relative_to(base_dir)),
            "--max-iterations", "1",
            "--time-budget-minutes", "10"
        ]
        run_command(fallback_cmd, "Assessment fallback", element_id)
        results["errors"].append("Failed assessment/improvement (non-critical)")
        results["steps_completed"].append("assessment_improvement")
    else:
        results["steps_completed"].append("assessment_improvement")
    
    # Mark as completed
    results["status"] = "completed"
    results["completed_at"] = datetime.now().isoformat()
    results["duration_seconds"] = (datetime.now() - start_time).total_seconds()
    
    safe_print(f"\n{'#'*80}")
    safe_print(f"# ELEMENT {element_id} COMPLETED")
    safe_print(f"# Duration: {results['duration_seconds']:.1f} seconds")
    safe_print(f"# Steps completed: {len(results['steps_completed'])}")
    safe_print(f"{'#'*80}\n")
    
    return results


def main():
    parser = argparse.ArgumentParser(description="Batch pipeline runner for multiple elements")
    parser.add_argument("--elements", nargs="+", help="List of element IDs (e.g., 1.6 1.7 1.8)")
    parser.add_argument("--start", help="Start element ID (e.g., 1.6)")
    parser.add_argument("--end", help="End element ID (e.g., 1.11)")
    parser.add_argument("--course", default="erci", help="Course name")
    parser.add_argument("--max-iterations", type=int, default=3, help="Max improvement iterations per element")
    parser.add_argument("--assessment-time-budget-minutes", type=int, default=None, help="Time budget for assessment step")
    parser.add_argument("--base-dir", type=Path, default=None, help="Base directory (default: auto-detect from script location)")
    parser.add_argument("--stop-on-error", action="store_true", help="Stop pipeline if an element fails")
    
    args = parser.parse_args()
    
    # Auto-detect base directory if not provided
    if args.base_dir is None:
        # Assume script is in core/execution/primary_store/
        script_dir = Path(__file__).parent
        args.base_dir = script_dir.parent.parent.parent  # Go up to project root
    
    # Ensure base_dir is absolute
    args.base_dir = args.base_dir.resolve()

    lock_path = args.base_dir / "courses" / args.course / "tmp" / "primary_store" / ".batch_pipeline.lock"
    acquire_lock(lock_path)
    
    # Determine element list
    elements = []
    if args.elements:
        elements = args.elements
    elif args.start and args.end:
        # Generate range (e.g., 1.6 to 1.11)
        start_parts = args.start.split('.')
        end_parts = args.end.split('.')
        if len(start_parts) == 2 and len(end_parts) == 2:
            section = start_parts[0]
            start_num = int(start_parts[1])
            end_num = int(end_parts[1])
            elements = [f"{section}.{i}" for i in range(start_num, end_num + 1)]
        else:
            print("Error: Invalid element ID format. Use format like '1.6' and '1.11'", file=sys.stderr)
            sys.exit(1)
    else:
        print("Error: Must provide either --elements or both --start and --end", file=sys.stderr)
        sys.exit(1)
    
    if not elements:
        print("Error: No elements to process", file=sys.stderr)
        sys.exit(1)
    
    safe_print(f"\n{'='*80}")
    safe_print(f"BATCH PIPELINE RUNNER")
    safe_print(f"{'='*80}")
    safe_print(f"Course: {args.course}")
    safe_print(f"Elements to process: {', '.join(elements)}")
    safe_print(f"Total elements: {len(elements)}")
    safe_print(f"Stop on error: {args.stop_on_error}")
    safe_print(f"{'='*80}\n")
    
    # Run pipeline for each element
    all_results = []
    for i, element_id in enumerate(elements, 1):
        safe_print(f"\n\n{'='*80}")
        safe_print(f"PROCESSING ELEMENT {i}/{len(elements)}: {element_id}")
        safe_print(f"{'='*80}\n")
        
        result = run_full_pipeline_for_element(
            element_id,
            args.course,
            args.base_dir,
            args.max_iterations,
            args.assessment_time_budget_minutes
        )
        all_results.append(result)
        
        # Check if we should stop on error
        if result["status"] == "failed" and args.stop_on_error:
            print(f"\n{'!'*80}")
            print(f"STOPPING PIPELINE: Element {element_id} failed and --stop-on-error is set")
            print(f"{'!'*80}\n")
            break
    
    # Print summary
    safe_print(f"\n\n{'='*80}")
    safe_print(f"BATCH PIPELINE SUMMARY")
    safe_print(f"{'='*80}")
    
    completed = [r for r in all_results if r["status"] == "completed"]
    failed = [r for r in all_results if r["status"] == "failed"]
    
    safe_print(f"Total elements: {len(all_results)}")
    safe_print(f"Completed: {len(completed)}")
    safe_print(f"Failed: {len(failed)}")
    
    if completed:
        total_duration = sum(r.get("duration_seconds", 0) for r in completed)
        safe_print(f"Total duration: {total_duration:.1f} seconds ({total_duration/60:.1f} minutes)")
    
    if failed:
        safe_print(f"\nFailed elements:")
        for r in failed:
            safe_print(f"  - {r['element_id']}: {', '.join(r['errors'])}")
    
    # Save results to file
    results_file = args.base_dir / "courses" / args.course / "tmp" / "primary_store" / f"batch_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    results_file.parent.mkdir(parents=True, exist_ok=True)
    with open(results_file, 'w', encoding='utf-8') as f:
        json.dump({
            "timestamp": datetime.now().isoformat(),
            "course": args.course,
            "elements": elements,
            "results": all_results
        }, f, indent=2, ensure_ascii=False)
    
    safe_print(f"\nResults saved to: {results_file}")
    safe_print(f"{'='*80}\n")
    
    # Exit with error code if any failed
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
