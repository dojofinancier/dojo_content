#!/usr/bin/env python3
"""
Generate questions for a single chapter with retry logic.
Ensures we get enough validated questions by regenerating if needed.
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

import sys
from pathlib import Path

# Add execution directory to path for imports
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))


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


def generate_chapter_questions(
    chapter_num: int,
    file_id: str,  # Not used anymore, but kept for API compatibility
    required_count: int,
    output_dir: str = ".tmp/exam_generation",
    model: str = "gpt-5-mini",  # Using Chat Completions API which supports gpt-5-mini
    vector_store_id: str = None,  # Not used anymore
    max_attempts: int = 5,
    batch_size: int = 10
) -> dict:
    """
    Generate questions for a chapter with retry logic.
    Continues generating until we have at least required_count approved questions.
    
    Args:
        chapter_num: Chapter number
        file_id: OpenAI file_id for the chapter
        required_count: Minimum number of approved questions needed
        output_dir: Base output directory
        model: OpenAI model to use
        vector_store_id: Optional vector store ID
        max_attempts: Maximum generation attempts
        batch_size: Questions to generate per batch
    
    Returns:
        Dictionary with generation results
    """
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OPENAI_API_KEY not set in environment")
    
    chapter_output_dir = Path(output_dir) / f"chapter_{chapter_num}"
    chapter_output_dir.mkdir(parents=True, exist_ok=True)
    
    print(f"\n{'='*60}")
    print(f"Generating questions for Chapter {chapter_num}")
    print(f"{'='*60}")
    print(f"File ID: {file_id}")
    print(f"Required: {required_count} approved questions")
    print(f"Model: {model}")
    print()
    
    all_approved_questions = []
    attempt = 0
    total_generated = 0
    
    while len(all_approved_questions) < required_count and attempt < max_attempts:
        attempt += 1
        questions_to_generate = max(batch_size, required_count - len(all_approved_questions) + 2)  # Generate a few extra
        
        print(f"\n--- Attempt {attempt}/{max_attempts} ---")
        print(f"Generating {questions_to_generate} questions...")
        print(f"Current approved: {len(all_approved_questions)}/{required_count}")
        
        # Step 1: Use existing generate_mcq workflow (extracts PDF, chunks, uses gpt-5-mini)
        # Note: Since files uploaded for Assistants API can't be retrieved for Chat Completions,
        # we use local PDF extraction with the original workflow that supports gpt-5-mini
        pdf_path = Path("negp_chapters") / f"NEGP volume {1 if chapter_num <= 16 else 2}-Ch {chapter_num}.pdf"
        
        if not pdf_path.exists():
            print(f"  ERROR: PDF not found: {pdf_path}", file=sys.stderr)
            print(f"  Cannot generate questions without PDF file", file=sys.stderr)
            continue
        
        # Use the existing generate_mcq workflow via CLI
        # This handles: PDF extraction -> chunking -> pipeline -> normalization -> validation
        pipeline_output = chapter_output_dir / f"attempt_{attempt}_pipeline"
        pipeline_output.mkdir(parents=True, exist_ok=True)
        
        # We'll use the existing workflow but need to adapt it
        # For now, let's use the multistage_pipeline directly with local PDF extraction
        try:
            # Extract and chunk first
            extracted_output = chapter_output_dir / f"attempt_{attempt}_extracted"
            extracted_output.mkdir(parents=True, exist_ok=True)
            
            result = run_script("extract_pdf_text.py", [
                "--input", str(pdf_path),
                "--output", str(extracted_output)
            ])
            
            if not result["success"]:
                print(f"  Error extracting PDF: {result['stderr']}", file=sys.stderr)
                continue
            
            pdf_name = pdf_path.stem
            extracted_text = extracted_output / f"{pdf_name}.txt"
            if not extracted_text.exists():
                print(f"  Error: Extracted text file not found", file=sys.stderr)
                continue
            
            chunks_output = chapter_output_dir / f"attempt_{attempt}_chunks"
            chunks_output.mkdir(parents=True, exist_ok=True)
            
            result = run_script("chunk_text.py", [
                "--input", str(extracted_text),
                "--output", str(chunks_output)
            ])
            
            if not result["success"]:
                print(f"  Error chunking text: {result['stderr']}", file=sys.stderr)
                continue
            
            # Run original multi-stage pipeline (supports gpt-5-mini)
            from multistage_pipeline import MultiStagePipeline
            
            pipeline = MultiStagePipeline(
                api_key=api_key,
                model=model,
                output_dir=str(pipeline_output),
                verbose=True
            )
            
            questions = pipeline.run_pipeline(
                text=str(chunks_output),  # Pass chunks directory path
                count=questions_to_generate,
                batch_size=3,
                parallel_stages=True,
                max_workers=3
            )
            
            if not questions:
                print(f"  Attempt {attempt}: No questions generated, retrying...")
                time.sleep(2)
                continue
            
            total_generated += len(questions)
            print(f"  Generated {len(questions)} questions")
            
        except Exception as e:
            print(f"  Attempt {attempt} failed: {e}", file=sys.stderr)
            time.sleep(2)
            continue
        
        # Step 2: Format Normalization (Stage 4)
        assembled_file = pipeline_output / "stage3_assembled_questions.json"
        if not assembled_file.exists():
            print(f"  Error: Pipeline output not found: {assembled_file}", file=sys.stderr)
            continue
        
        normalized_output = chapter_output_dir / f"attempt_{attempt}_normalized"
        normalized_output.mkdir(parents=True, exist_ok=True)
        
        result = run_script("stage4_normalize.py", [
            "--input", str(assembled_file),
            "--output", str(normalized_output)
        ])
        
        if not result["success"]:
            print(f"  Error in normalization: {result['stderr']}", file=sys.stderr)
            continue
        
        normalized_file = normalized_output / "normalized_questions.json"
        if not normalized_file.exists():
            print(f"  Error: Normalized file not found: {normalized_file}", file=sys.stderr)
            continue
        
        # Step 3: Rule-based validation
        rule_validated_output = chapter_output_dir / f"attempt_{attempt}_rule_validated"
        rule_validated_output.mkdir(parents=True, exist_ok=True)
        
        result = run_script("validate_mcq_rules.py", [
            "--input", str(normalized_file),
            "--output", str(rule_validated_output)
        ])
        
        if not result["success"]:
            print(f"  Error in rule-based validation: {result['stderr']}", file=sys.stderr)
            continue
        
        rule_validated_file = rule_validated_output / "rule_validated_questions.json"
        if not rule_validated_file.exists():
            print(f"  Error: Rule-validated file not found: {rule_validated_file}", file=sys.stderr)
            continue
        
        # Check rule-validated count
        with open(rule_validated_file, 'r', encoding='utf-8') as f:
            rule_data = json.load(f)
        rule_validated_count = len(rule_data.get("questions", []))
        
        if rule_validated_count == 0:
            print(f"  No questions passed rule-based validation, retrying...")
            continue
        
        # Step 4: AI-based validation
        ai_validated_output = chapter_output_dir / f"attempt_{attempt}_ai_validated"
        ai_validated_output.mkdir(parents=True, exist_ok=True)
        
        validation_prompt = 'core/prompts/mcq/mcq_validation_prompt.txt"
        result = run_script("validate_mcq_ai.py", [
            "--input", str(rule_validated_file),
            "--output", str(ai_validated_output),
            "--prompt-template", validation_prompt,
            "--model", model,
            "--max-workers", "5"
        ])
        
        if not result["success"]:
            print(f"  Error in AI validation: {result['stderr']}", file=sys.stderr)
            continue
        
        approved_file = ai_validated_output / "ai_validated_questions.json"
        if not approved_file.exists():
            print(f"  Error: Approved questions file not found: {approved_file}", file=sys.stderr)
            continue
        
        # Load approved questions
        with open(approved_file, 'r', encoding='utf-8') as f:
            approved_data = json.load(f)
        
        approved_questions = approved_data.get("questions", [])
        approved_count = len(approved_questions)
        
        print(f"  Approved: {approved_count}/{rule_validated_count} questions")
        
        # Add to collection
        all_approved_questions.extend(approved_questions)
        
        print(f"  Total approved so far: {len(all_approved_questions)}/{required_count}")
        
        # Save intermediate results
        intermediate_file = chapter_output_dir / f"approved_questions_after_attempt_{attempt}.json"
        intermediate_file.write_text(json.dumps({
            "questions": all_approved_questions,
            "total": len(all_approved_questions),
            "attempt": attempt,
            "timestamp": datetime.now().isoformat()
        }, indent=2, ensure_ascii=False), encoding='utf-8')
    
    # Final summary
    print(f"\n{'='*60}")
    print(f"Chapter {chapter_num} Generation Complete")
    print(f"{'='*60}")
    print(f"Required: {required_count}")
    print(f"Generated: {total_generated}")
    print(f"Approved: {len(all_approved_questions)}")
    print(f"Attempts: {attempt}")
    
    if len(all_approved_questions) < required_count:
        print(f"\nWARNING: Only {len(all_approved_questions)} approved questions, need {required_count}")
        print(f"  Consider increasing max_attempts or checking quality control settings")
    
    # Save final approved questions
    final_file = chapter_output_dir / "approved_questions_final.json"
    final_file.write_text(json.dumps({
        "questions": all_approved_questions,
        "total": len(all_approved_questions),
        "required": required_count,
        "attempts": attempt,
        "total_generated": total_generated,
        "timestamp": datetime.now().isoformat()
    }, indent=2, ensure_ascii=False), encoding='utf-8')
    
    print(f"\nSaved to: {final_file}")
    
    return {
        "chapter": chapter_num,
        "file_id": file_id,
        "required": required_count,
        "approved": len(all_approved_questions),
        "generated": total_generated,
        "attempts": attempt,
        "output_file": str(final_file)
    }


def main():
    parser = argparse.ArgumentParser(description="Generate questions for a chapter with retry logic")
    parser.add_argument("--chapter", type=int, required=True, help="Chapter number")
    parser.add_argument("--file-id", required=True, help="OpenAI file_id for the chapter")
    parser.add_argument("--required", type=int, required=True, help="Required number of approved questions")
    parser.add_argument("--output", default=".tmp/exam_generation", help="Output directory")
    parser.add_argument("--model", default="gpt-5-mini", help="OpenAI model to use (gpt-5-mini supported via Chat Completions API)")
    parser.add_argument("--vector-store-id", help="Optional vector store ID")
    parser.add_argument("--max-attempts", type=int, default=5, help="Maximum generation attempts")
    parser.add_argument("--batch-size", type=int, default=10, help="Questions per batch")
    
    args = parser.parse_args()
    
    try:
        result = generate_chapter_questions(
            chapter_num=args.chapter,
            file_id=args.file_id,
            required_count=args.required,
            output_dir=args.output,
            model=args.model,
            vector_store_id=args.vector_store_id,
            max_attempts=args.max_attempts,
            batch_size=args.batch_size
        )
        
        print(f"\n[OK] Chapter {args.chapter} complete: {result['approved']}/{result['required']} approved")
        
        if result['approved'] < result['required']:
            sys.exit(1)  # Exit with error if not enough questions
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
