#!/usr/bin/env python3
"""
CLI interface for exam content generation system.
Orchestrates the workflow according to directives.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from datetime import datetime

# Try to load dotenv if available
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Try to import requests for webhook
try:
    import requests
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False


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


def send_webhook_notification(
    chapter_number: str,
    chapter_name: str,
    questions_requested: int,
    questions_approved: int,
    questions_needs_review: int,
    acceptance_rate: float,
    pipeline_stats: dict = None
):
    """
    Send webhook notification when question generation completes.
    Reads WEBHOOK_URL from environment variables.
    """
    webhook_url = os.getenv("WEBHOOK_URL")
    
    if not webhook_url:
        return  # No webhook configured, silently skip
    
    if not REQUESTS_AVAILABLE:
        print("Warning: requests library not available, cannot send webhook notification", file=sys.stderr)
        return
    
    # Prepare webhook payload
    payload = {
        "event": "question_generation_complete",
        "timestamp": datetime.now().isoformat(),
        "chapter": {
            "number": chapter_number,
            "name": chapter_name
        },
        "statistics": {
            "requested": questions_requested,
            "approved": questions_approved,
            "needs_review": questions_needs_review,
            "acceptance_rate": round(acceptance_rate, 1)
        },
        "status": "success" if questions_approved > 0 else "warning"
    }
    
    # Add pipeline stats if available
    if pipeline_stats:
        payload["pipeline_stats"] = {}
        for stage in ["stage1", "stage2", "stage3"]:
            if stage in pipeline_stats:
                s = pipeline_stats[stage]
                payload["pipeline_stats"][stage] = {
                    "success": s.get("success", 0),
                    "failed": s.get("failed", 0)
                }
    
    try:
        response = requests.post(
            webhook_url,
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=10
        )
        response.raise_for_status()
        print(f"\n[OK] Webhook notification sent successfully")
    except requests.exceptions.RequestException as e:
        print(f"\nWarning: Failed to send webhook notification: {e}", file=sys.stderr)
        # Don't fail the entire process if webhook fails


def generate_mcq(
    input_pdf: str, 
    count: int, 
    output_dir: str = "output", 
    model: str = "gpt-5-mini",
    max_chunks: int = 5,
    max_chunk_length: int = 8000,
    parallel: bool = True,
    max_workers: int = 3
):
    """
    Generate multiple choice questions using the multi-stage pipeline.
    This approach has higher acceptance rates due to decomposed generation.

    Stages:
    1. Core Question Draft - Generate question + correct answer only
    2. Distractor Generation - Create 3 high-quality distractors
    3. Explanation Enhancement - Write pedagogical explanations
    4. Format Normalization - Equalize lengths, randomize positions
    5. AI Validation - Quality control
    """
    print("=" * 60)
    print("Multi-Stage MCQ Generation Pipeline")
    print("=" * 60)
    print(f"Input: {input_pdf}")
    print(f"Target count: {count}")
    print(f"Model: {model}")
    print()

    # Step 1: Extract text from PDF
    print("Step 1: Extracting text from PDF...")
    result = run_script("extract_pdf_text.py", [
        "--input", input_pdf,
        "--output", ".tmp/extracted_text"
    ])

    if not result["success"]:
        print(f"Error extracting PDF: {result['stderr']}", file=sys.stderr)
        return False

    print(result["stdout"])

    # Find extracted text file
    pdf_name = Path(input_pdf).stem
    extracted_text = Path(".tmp/extracted_text") / f"{pdf_name}.txt"
    if not extracted_text.exists():
        print(f"Error: Extracted text file not found: {extracted_text}", file=sys.stderr)
        return False

    # Step 2: Chunk text (if needed)
    print("\nStep 2: Processing text...")
    result = run_script("chunk_text.py", [
        "--input", str(extracted_text),
        "--output", ".tmp/chunks"
    ])

    if not result["success"]:
        print(f"Error chunking text: {result['stderr']}", file=sys.stderr)
        return False

    print(result["stdout"])

    # Step 3: Run multi-stage pipeline (Stages 1-3)
    print(f"\nStep 3: Running multi-stage pipeline (Stages 1-3)...")
    pipeline_args = [
        "--input", ".tmp/chunks",
        "--count", str(count),
        "--output", ".tmp/pipeline",
        "--model", model,
        "--batch-size", "3",
        "--max-chunks", str(max_chunks),
        "--max-chunk-length", str(max_chunk_length),
        "--max-workers", str(max_workers)
    ]
    
    if parallel:
        pipeline_args.append("--parallel")
    
    result = run_script("multistage_pipeline.py", pipeline_args)

    if not result["success"]:
        print(f"Error in pipeline: {result['stderr']}", file=sys.stderr)
        return False

    print(result["stdout"])

    assembled_file = Path(".tmp/pipeline/stage3_assembled_questions.json")
    if not assembled_file.exists():
        print(f"Error: Pipeline output not found: {assembled_file}", file=sys.stderr)
        return False

    # Step 4: Format Normalization
    print("\nStep 4: Format Normalization (Stage 4)...")
    result = run_script("stage4_normalize.py", [
        "--input", str(assembled_file),
        "--output", ".tmp/normalized"
    ])

    if not result["success"]:
        print(f"Error in normalization: {result['stderr']}", file=sys.stderr)
        return False

    print(result["stdout"])

    normalized_file = Path(".tmp/normalized/normalized_questions.json")
    if not normalized_file.exists():
        print(f"Error: Normalized file not found: {normalized_file}", file=sys.stderr)
        return False

    # Step 5: Rule-based validation
    print("\nStep 5: Rule-based validation...")
    result = run_script("validate_mcq_rules.py", [
        "--input", str(normalized_file),
        "--output", ".tmp/rule_validated_v2"
    ])

    if not result["success"]:
        print(f"Error in rule-based validation: {result['stderr']}", file=sys.stderr)
        return False

    print(result["stdout"])

    validated_file = Path(".tmp/rule_validated_v2/rule_validated_questions.json")
    if not validated_file.exists():
        print(f"Error: Validated questions file not found: {validated_file}", file=sys.stderr)
        return False

    # Check if we have any validated questions
    with open(validated_file, 'r', encoding='utf-8') as f:
        validated_data = json.load(f)

    validated_count = len(validated_data.get("questions", []))
    if validated_count == 0:
        print("Warning: No questions passed rule-based validation", file=sys.stderr)
        return False

    # Step 6: AI-based validation (Stage 5)
    print(f"\nStep 6: AI-based validation ({validated_count} questions)...")
    validation_prompt = "core/prompts/mcq/mcq_validation_prompt.txt"
    result = run_script("validate_mcq_ai.py", [
        "--input", str(validated_file),
        "--output", ".tmp/ai_validated_v2",
        "--prompt-template", validation_prompt,
        "--model", model,
        "--max-workers", "5"
    ])

    if not result["success"]:
        print(f"Error in AI validation: {result['stderr']}", file=sys.stderr)
        return False

    print(result["stdout"])

    approved_file = Path(".tmp/ai_validated_v2/ai_validated_questions.json")
    rejected_file = Path(".tmp/ai_validated_v2/ai_rejected_questions.json")
    
    if not approved_file.exists():
        print(f"Error: Approved questions file not found: {approved_file}", file=sys.stderr)
        return False

    # Step 7: Improve rejected questions instead of discarding them
    improved_count = 0
    if rejected_file.exists():
        with open(rejected_file, 'r', encoding='utf-8') as f:
            rejected_data = json.load(f)
        rejected_questions = rejected_data.get("questions", [])
        
        if rejected_questions:
            print(f"\nStep 7: Improving {len(rejected_questions)} rejected questions...")
            
            # Load chunks for improvement
            chunks_dir = Path(".tmp/chunks")
            all_chunks = []
            if chunks_dir.exists():
                chunk_files = sorted(chunks_dir.glob("chunk_*.txt"))
                all_chunks = [f.read_text(encoding='utf-8') for f in chunk_files]
            
            # Use regenerate_rejected_batch.py to improve questions
            result = run_script("regenerate_rejected_batch.py", [
                "--rejected", str(rejected_file),
                "--text", ".tmp/chunks",
                "--output", ".tmp/improved",
                "--prompt-template", "core/prompts/mcq/regenerate_question.txt",
                "--model", model,
                "--max-workers", "3"
            ])
            
            if result["success"]:
                print(result["stdout"])
                
                # Load improved questions
                improved_file = Path(".tmp/improved/regenerated_questions.json")
                if improved_file.exists():
                    with open(improved_file, 'r', encoding='utf-8') as f:
                        improved_data = json.load(f)
                    improved_questions = improved_data.get("questions", [])
                    improved_count = len(improved_questions)
                    
                    if improved_questions:
                        print(f"Successfully improved {improved_count} questions")
                    else:
                        print("Warning: No improved questions generated")
                else:
                    print("Warning: Improved questions file not found")
            else:
                print(f"Warning: Improvement step had errors: {result['stderr']}")

    # Step 8: Export approved questions
    print("\nStep 8: Exporting approved questions...")
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    # Extract chapter name and number from PDF filename
    chapter_name = pdf_name if "Ch" in pdf_name or "Chapitre" in pdf_name else "Chapitre"

    # Extract chapter number
    chapter_number = None
    patterns = [
        r'[Cc]h\s*(\d+)',
        r'[Cc]hapitre\s*(\d+)',
        r'[Cc]h\.\s*(\d+)',
    ]
    for pattern in patterns:
        match = re.search(pattern, pdf_name)
        if match:
            chapter_number = match.group(1)
            break

    if chapter_number is None:
        numbers = re.findall(r'\d+', pdf_name)
        if numbers:
            chapter_number = numbers[-1]

    result = run_script("export_questions.py", [
        "--input", str(approved_file),
        "--output", str(output_path),
        "--formats", "json", "csv", "markdown",
        "--chapter-name", chapter_name,
        "--chapter-number", chapter_number if chapter_number else "",
        "--status", "approved"
    ])

    if not result["success"]:
        print(f"Error exporting approved questions: {result['stderr']}", file=sys.stderr)
        return False

    print(result["stdout"])
    
    # Step 9: Export improved questions (if any) to needs_review folder (MD only)
    if improved_count > 0:
        improved_file = Path(".tmp/improved/regenerated_questions.json")
        if improved_file.exists():
            print("\nStep 9: Exporting improved questions for manual review (MD only)...")
            
            # Create needs_review/md subdirectory
            review_output = output_path / "needs_review" / "md"
            review_output.mkdir(parents=True, exist_ok=True)
            
            # Export only markdown to needs_review/md/
            result = run_script("export_questions.py", [
                "--input", str(improved_file),
                "--output", str(output_path / "needs_review"),  # needs_review/ directory
                "--formats", "markdown",  # Only markdown for review
                "--chapter-name", chapter_name,
                "--chapter-number", chapter_number if chapter_number else "",
                "--status", "needs_review"
            ])
            
            if result["success"]:
                print(result["stdout"])
                print(f"\nQuestions ready for review in: {review_output}")
                print("After review and editing, approve them using:")
                print(f"  python cli.py approve-questions --input {review_output}/questions_needs_review_{chapter_number if chapter_number else 'X'}_*.md")
                print("Or to approve all files in the directory:")
                print(f"  python cli.py approve-questions --input {review_output} --all")
            else:
                print(f"Warning: Error exporting improved questions: {result['stderr']}", file=sys.stderr)

    # Summary
    with open(approved_file, 'r', encoding='utf-8') as f:
        approved_data = json.load(f)

    approved_count = len(approved_data.get("questions", []))

    # Load pipeline stats
    pipeline_stats = {}
    pipeline_file = Path(".tmp/pipeline/stage3_assembled_questions.json")
    if pipeline_file.exists():
        with open(pipeline_file, 'r', encoding='utf-8') as f:
            pipeline_data = json.load(f)
        pipeline_stats = pipeline_data.get("stats", {})

    print("\n" + "=" * 60)
    print("Multi-Stage Pipeline Complete!")
    print("=" * 60)
    print(f"Questions requested: {count}")
    print(f"Questions approved: {approved_count}")
    if improved_count > 0:
        print(f"Questions improved (needs review): {improved_count}")
    print(f"Acceptance rate: {approved_count/count*100:.1f}%")

    if pipeline_stats:
        print(f"\nPipeline Statistics:")
        for stage in ["stage1", "stage2", "stage3"]:
            if stage in pipeline_stats:
                s = pipeline_stats[stage]
                print(f"  {stage.title()}: {s.get('success', 0)} success, {s.get('failed', 0)} failed")

    print(f"\nOutput directory: {output_path}")
    print(f"  Approved questions: {output_path / 'csv'} / {output_path / 'json'} / {output_path / 'md'}")
    if improved_count > 0:
        print(f"  Improved questions (needs review): {output_path / 'needs_review'}")
    print()

    # Send webhook notification
    send_webhook_notification(
        chapter_number=chapter_number or "unknown",
        chapter_name=chapter_name,
        questions_requested=count,
        questions_approved=approved_count,
        questions_needs_review=improved_count,
        acceptance_rate=approved_count/count*100 if count > 0 else 0,
        pipeline_stats=pipeline_stats
    )

    return True


def main():
    parser = argparse.ArgumentParser(
        description="Generate exam preparation content using AI",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    subparsers = parser.add_subparsers(dest="command", help="Command to execute")

    # Generate MCQ command (multi-stage pipeline)
    mcq_parser = subparsers.add_parser(
        "generate-mcq",
        help="Generate MCQ using multi-stage pipeline"
    )
    mcq_parser.add_argument("--input", required=True, help="Path to input PDF file")
    mcq_parser.add_argument("--count", type=int, required=True, help="Number of questions to generate")
    mcq_parser.add_argument("--output", default="output", help="Output directory")
    mcq_parser.add_argument("--model", default="gpt-5-mini", help="OpenAI model to use")
    mcq_parser.add_argument("--max-chunks", type=int, default=5, help="Max chunks to send per batch (default: 5)")
    mcq_parser.add_argument("--max-chunk-length", type=int, default=8000, help="Max characters per chunk (default: 8000)")
    mcq_parser.add_argument("--no-parallel", action="store_true", help="Disable parallel processing of Stages 2 and 3")
    mcq_parser.add_argument("--max-workers", type=int, default=3, help="Max parallel workers (default: 3)")

    # Approve reviewed questions command
    approve_parser = subparsers.add_parser(
        "approve-questions",
        help="Approve reviewed questions from Markdown files and convert to JSON/CSV"
    )
    approve_parser.add_argument("--input", required=True, help="Path to markdown file or directory")
    approve_parser.add_argument("--output", default="output", help="Output directory (default: output)")
    approve_parser.add_argument("--chapter-name", default="Chapitre", help="Chapter name for CSV settings row")
    approve_parser.add_argument("--all", action="store_true", help="Process all MD files in the input directory")
    approve_parser.add_argument("--no-archive", action="store_true", help="Delete MD files instead of archiving them")

    # Generate practice exam command
    exam_parser = subparsers.add_parser(
        "generate-practice-exam",
        help="Generate practice exam with 100 questions distributed across chapters"
    )
    
    # Generate single chapter command (for testing/resuming)
    chapter_parser = subparsers.add_parser(
        "generate-chapter",
        help="Generate questions for a single chapter (useful for testing or resuming)"
    )
    chapter_parser.add_argument("--chapter", type=int, required=True, help="Chapter number")
    chapter_parser.add_argument("--file-id", help="OpenAI file_id (auto-detected if not provided)")
    chapter_parser.add_argument("--required", type=int, help="Required question count (from exam_weights.md if not provided)")
    chapter_parser.add_argument("--output", default=".tmp/exam_generation", help="Output directory")
    chapter_parser.add_argument("--model", default="gpt-5-mini", help="OpenAI model to use")
    chapter_parser.add_argument("--vector-store-id", help="Optional vector store ID")
    chapter_parser.add_argument("--max-attempts", type=int, default=5, help="Max generation attempts")
    chapter_parser.add_argument("--batch-size", type=int, default=10, help="Questions per batch")
    exam_parser.add_argument("--weights-file", default="exam_weights.md", help="Path to exam_weights.md")
    exam_parser.add_argument("--file-ids-cache", default="courses/negp/config/chapter_file_ids.json", 
                            help="Path to file_ids cache file")
    exam_parser.add_argument("--output-dir", default="exam", help="Output directory for exam (default: exam/)")
    exam_parser.add_argument("--questions-dir", default=".tmp/exam_generation", 
                            help="Directory for intermediate question files")
    exam_parser.add_argument("--model", default="gpt-5-mini", help="OpenAI model to use (gpt-5-mini supported via Chat Completions API)")
    exam_parser.add_argument("--vector-store-id", help="Optional vector store ID")
    exam_parser.add_argument("--seed", type=int, help="Random seed for shuffling (reproducibility)")
    exam_parser.add_argument("--max-attempts", type=int, default=5, help="Max generation attempts per chapter")
    exam_parser.add_argument("--batch-size", type=int, default=10, help="Questions per batch")
    exam_parser.add_argument("--no-resume", action="store_true", help="Don't resume from checkpoint (start fresh)")
    exam_parser.add_argument("--no-skip", action="store_true", help="Don't skip already-completed chapters")
    
    # Generate short answer command
    short_answer_parser = subparsers.add_parser(
        "generate-short-answer",
        help="Generate short answer questions for a module using Supabase semantic search"
    )
    short_answer_parser.add_argument("--course", required=True, help="Course name (e.g., ccvm_2)")
    short_answer_parser.add_argument("--module", type=int, required=True, help="Module number")
    short_answer_parser.add_argument("--count", type=int, required=True, help="Number of questions to generate")
    short_answer_parser.add_argument("--model", default="gpt-5-mini", help="OpenAI model to use")
    short_answer_parser.add_argument("--max-attempts", type=int, default=5, help="Max generation attempts")
    short_answer_parser.add_argument("--batch-size", type=int, default=5, help="Questions per batch")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    if args.command == "generate-mcq":
        success = generate_mcq(
            args.input, 
            args.count, 
            args.output, 
            args.model,
            max_chunks=getattr(args, 'max_chunks', 5),
            max_chunk_length=getattr(args, 'max_chunk_length', 8000),
            parallel=not getattr(args, 'no_parallel', False),
            max_workers=getattr(args, 'max_workers', 3)
        )
        sys.exit(0 if success else 1)
    elif args.command == "generate-short-answer":
        result = run_script("short_answer/generate_module_questions.py", [
            "--module", str(args.module),
            "--required", str(args.count),
            "--course", args.course,
            "--model", args.model,
            "--max-attempts", str(args.max_attempts),
            "--batch-size", str(args.batch_size)
        ])
        sys.exit(0 if result["success"] else 1)
    elif args.command == "approve-questions":
        result = run_script("approve_reviewed_questions.py", [
            "--input", args.input,
            "--output", args.output,
            "--chapter-name", args.chapter_name
        ] + (["--all"] if args.all else []) + (["--no-archive"] if args.no_archive else []))
        sys.exit(0 if result["success"] else 1)
    elif args.command == "generate-practice-exam":
        result = run_script("generate_practice_exam.py", [
            "--weights-file", args.weights_file,
            "--file-ids-cache", args.file_ids_cache,
            "--output-dir", args.output_dir,
            "--questions-dir", args.questions_dir,
            "--model", args.model,
            "--max-attempts", str(args.max_attempts),
            "--batch-size", str(args.batch_size)
        ] + (["--vector-store-id", args.vector_store_id] if args.vector_store_id else []) +
        (["--seed", str(args.seed)] if args.seed is not None else []) +
        (["--no-resume"] if args.no_resume else []) +
        (["--no-skip"] if args.no_skip else []))
        sys.exit(0 if result["success"] else 1)
    elif args.command == "generate-chapter":
        # Auto-detect file_id and required count if not provided
        import json
        from pathlib import Path
        
        # Add execution directory to path for imports
        execution_dir = Path('core/execution')
        if str(execution_dir.absolute()) not in sys.path:
            sys.path.insert(0, str(execution_dir.absolute()))
        
        if not args.file_id:
            file_ids_path = Path("courses/negp/config/chapter_file_ids.json")
            if file_ids_path.exists():
                with open(file_ids_path, 'r') as f:
                    file_ids = json.load(f)
                file_id = file_ids.get(str(args.chapter))
                if not file_id:
                    print(f"Error: No file_id found for chapter {args.chapter}", file=sys.stderr)
                    sys.exit(1)
            else:
                print("Error: file_ids cache not found. Run generate-practice-exam first or provide --file-id", file=sys.stderr)
                sys.exit(1)
        else:
            file_id = args.file_id
        
        if not args.required:
            # Try to get from exam_weights.md
            from parse_exam_weights import parse_exam_weights
            weights = parse_exam_weights("exam_weights.md")
            required = weights.get(args.chapter, 4)  # Default to 4 if not found
        else:
            required = args.required
        
        result = run_script("generate_chapter_questions.py", [
            "--chapter", str(args.chapter),
            "--file-id", file_id,
            "--required", str(required),
            "--output", args.output,
            "--model", args.model,
            "--max-attempts", str(args.max_attempts),
            "--batch-size", str(args.batch_size)
        ] + (["--vector-store-id", args.vector_store_id] if args.vector_store_id else []))
        sys.exit(0 if result["success"] else 1)
    else:
        print(f"Unknown command: {args.command}", file=sys.stderr)
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()

