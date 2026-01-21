#!/usr/bin/env python3
"""
Generate questions for a single chapter with retry logic - Claude API Version.
Uses tiered model approach:
- Opus 4.5 for core question generation (highest quality)
- Sonnet 4.5 for distractors and explanations (balanced)
- Haiku 4.5 for content analysis and validation (cost-efficient)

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

# Add execution directory to path for imports
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))

# Try to load dotenv if available
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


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


def format_rejected_questions_for_feedback(rejected_questions: list) -> str:
    """
    Format rejected questions with feedback for inclusion in the next generation prompt.
    This helps the model learn from previous mistakes.
    """
    if not rejected_questions:
        return ""
    
    feedback_sections = []
    feedback_sections.append("\n## Questions Rejetées - À Éviter (Feedback des Tentatives Précédentes)")
    feedback_sections.append("\nLes questions suivantes ont été rejetées lors de la validation. Utilisez ce feedback pour améliorer la qualité des nouvelles questions:")
    
    for i, q in enumerate(rejected_questions[:5], 1):  # Limit to 5 examples to avoid token bloat
        ai_validation = q.get("ai_validation", {})
        feedback = ai_validation.get("feedback", "Aucun feedback disponible")
        scores = ai_validation.get("scores", {})
        
        feedback_sections.append(f"\n### Exemple {i} - Question Rejetée:")
        feedback_sections.append(f"**Question:** {q.get('question', 'N/A')[:200]}...")
        feedback_sections.append(f"**Options:**")
        options = q.get("options", {})
        for letter in ["A", "B", "C", "D"]:
            if letter in options:
                feedback_sections.append(f"  {letter}: {options[letter][:150]}...")
        feedback_sections.append(f"**Bonne réponse:** {q.get('correct_answer', 'N/A')}")
        feedback_sections.append(f"**Feedback de rejet:** {feedback[:300]}...")
        
        # Add score summary if available
        if scores:
            low_scores = [k for k, v in scores.items() if isinstance(v, (int, float)) and v < 0.7]
            if low_scores:
                feedback_sections.append(f"**Scores faibles:** {', '.join(low_scores)}")
        
        feedback_sections.append("")
    
    feedback_sections.append("\n**Instructions importantes:**")
    feedback_sections.append("- Évitez les problèmes identifiés dans les questions rejetées ci-dessus")
    feedback_sections.append("- Améliorez la qualité des distracteurs, la difficulté, et la clarté")
    feedback_sections.append("- Assurez-vous que les questions sont auto-suffisantes et ne référencent pas le texte source")
    feedback_sections.append("- Variez les formats et évitez les anti-modèles détectés")
    
    return "\n".join(feedback_sections)


def generate_chapter_questions_claude(
    chapter_num: int,
    required_count: int,
    output_dir: str = ".tmp/exam_generation",
    max_attempts: int = 5
) -> dict:
    """
    Generate questions for a chapter with retry logic using Claude API.
    Uses tiered model approach for optimal quality/cost balance.

    Efficient generation strategy:
    - First attempt: generate exactly required_count
    - Subsequent attempts: generate only the deficit (needed - approved)

    Args:
        chapter_num: Chapter number
        required_count: Minimum number of approved questions needed
        output_dir: Base output directory
        max_attempts: Maximum generation attempts

    Returns:
        Dictionary with generation results
    """
    api_key = os.getenv("CLAUDE_API_KEY")
    if not api_key:
        raise ValueError("CLAUDE_API_KEY not set in environment")

    chapter_output_dir = Path(output_dir) / f"chapter_{chapter_num}"
    chapter_output_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n{'='*60}")
    print(f"Generating questions for Chapter {chapter_num} (Claude API)")
    print(f"{'='*60}")
    print(f"Required: {required_count} approved questions")
    print(f"Models: Opus (Stage 1), Sonnet (Stages 2-3), Haiku (validation)")
    print()

    all_approved_questions = []
    attempt = 0
    total_generated = 0
    total_cost = 0.0
    cached_content_analysis = None  # Cache content analysis across retries (optimization #2)
    rejected_questions_with_feedback = []  # Track rejected questions with feedback for next attempt

    while len(all_approved_questions) < required_count and attempt < max_attempts:
        attempt += 1
        deficit = required_count - len(all_approved_questions)

        # Generate exactly the missing count (no buffer)
        questions_to_generate = deficit

        print(f"\n--- Attempt {attempt}/{max_attempts} ---")
        print(f"Generating {questions_to_generate} questions...")
        print(f"Current approved: {len(all_approved_questions)}/{required_count}")

        # Determine PDF path
        pdf_path = Path("negp_chapters") / f"NEGP volume {1 if chapter_num <= 16 else 2}-Ch {chapter_num}.pdf"

        if not pdf_path.exists():
            print(f"  ERROR: PDF not found: {pdf_path}", file=sys.stderr)
            print(f"  Cannot generate questions without PDF file", file=sys.stderr)
            continue

        pipeline_output = chapter_output_dir / f"attempt_{attempt}_pipeline"
        pipeline_output.mkdir(parents=True, exist_ok=True)

        try:
            # Step 1: Extract PDF text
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

            # Step 2: Chunk text
            chunks_output = chapter_output_dir / f"attempt_{attempt}_chunks"
            chunks_output.mkdir(parents=True, exist_ok=True)

            result = run_script("chunk_text.py", [
                "--input", str(extracted_text),
                "--output", str(chunks_output)
            ])

            if not result["success"]:
                print(f"  Error chunking text: {result['stderr']}", file=sys.stderr)
                continue

            # Step 3: Run Claude multi-stage pipeline (optimized)
            from multistage_pipeline_claude import MultiStagePipelineClaude

            # Format rejected questions with feedback for next attempt
            rejected_feedback_text = format_rejected_questions_for_feedback(rejected_questions_with_feedback)
            if rejected_feedback_text:
                print(f"  Using feedback from {len(rejected_questions_with_feedback)} rejected questions from previous attempt(s)")

            pipeline = MultiStagePipelineClaude(
                api_key=api_key,
                output_dir=str(pipeline_output),
                verbose=True,
                cached_content_analysis=cached_content_analysis  # Reuse analysis from previous attempts
            )

            questions = pipeline.run_pipeline(
                text=str(chunks_output),
                count=questions_to_generate,
                batch_size=3,
                parallel_stages=True,
                max_workers=3,
                rejected_questions_feedback=rejected_feedback_text  # Pass feedback to pipeline
            )

            # Cache content analysis for subsequent attempts (optimization #2)
            if cached_content_analysis is None:
                cached_content_analysis = pipeline.get_content_analysis()

            # Print summary and track cost
            pipeline.print_summary()

            # Calculate cost from pipeline stats (using combined stage2_3)
            stats = pipeline.stats
            ca_cost = (stats['content_analysis']['input_tokens'] * 1 + stats['content_analysis']['output_tokens'] * 5) / 1_000_000
            s1_regular = stats['stage1']['input_tokens'] - stats['stage1']['cache_read'] - stats['stage1']['cache_write']
            opus_cost = (s1_regular * 5 + stats['stage1']['cache_read'] * 0.50 + stats['stage1']['cache_write'] * 6.25 + stats['stage1']['output_tokens'] * 25) / 1_000_000
            sonnet_cost = (stats['stage2_3']['input_tokens'] * 3 + stats['stage2_3']['output_tokens'] * 15) / 1_000_000
            attempt_cost = ca_cost + opus_cost + sonnet_cost
            total_cost += attempt_cost

            if not questions:
                print(f"  Attempt {attempt}: No questions generated, retrying...")
                time.sleep(2)
                continue

            total_generated += len(questions)
            print(f"  Generated {len(questions)} questions (cost: ${attempt_cost:.4f})")

        except Exception as e:
            print(f"  Attempt {attempt} failed: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc()
            time.sleep(2)
            continue

        # Step 4: Format Normalization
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

        # Step 5: Rule-based validation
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

        # Step 6: AI-based validation with Claude Haiku
        ai_validated_output = chapter_output_dir / f"attempt_{attempt}_ai_validated"
        ai_validated_output.mkdir(parents=True, exist_ok=True)

        validation_prompt = 'core/prompts/mcq/mcq_validation_prompt.txt"

        # Use Claude validation script
        result = run_script("validate_mcq_ai_claude.py", [
            "--input", str(rule_validated_file),
            "--output", str(ai_validated_output),
            "--prompt-template", validation_prompt,
            "--max-workers", "5"
        ])

        if not result["success"]:
            print(f"  Error in AI validation: {result['stderr']}", file=sys.stderr)
            # Try to continue anyway - check if output exists
            approved_file = ai_validated_output / "ai_validated_questions.json"
            if not approved_file.exists():
                continue
        else:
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

        # Load rejected questions with feedback and accumulate across attempts
        rejected_file = ai_validated_output / "ai_rejected_questions.json"
        if rejected_file.exists():
            with open(rejected_file, 'r', encoding='utf-8') as f:
                rejected_data = json.load(f)
            new_rejected = rejected_data.get("questions", [])
            # Accumulate rejected questions from all attempts (for feedback in next attempt)
            rejected_questions_with_feedback.extend(new_rejected)
            print(f"  Rejected: {len(new_rejected)} questions this attempt (total accumulated: {len(rejected_questions_with_feedback)})")
        else:
            print(f"  Rejected: 0 questions this attempt (total accumulated: {len(rejected_questions_with_feedback)})")

        # Add to collection
        all_approved_questions.extend(approved_questions)

        print(f"  Total approved so far: {len(all_approved_questions)}/{required_count}")

        # Save intermediate results
        intermediate_file = chapter_output_dir / f"approved_questions_after_attempt_{attempt}.json"
        intermediate_file.write_text(json.dumps({
            "questions": all_approved_questions,
            "total": len(all_approved_questions),
            "attempt": attempt,
            "timestamp": datetime.now().isoformat(),
            "api": "claude"
        }, indent=2, ensure_ascii=False), encoding='utf-8')

    # Final summary
    print(f"\n{'='*60}")
    print(f"Chapter {chapter_num} Generation Complete (Claude API)")
    print(f"{'='*60}")
    print(f"Required: {required_count}")
    print(f"Generated: {total_generated}")
    print(f"Approved: {len(all_approved_questions)}")
    print(f"Attempts: {attempt}")
    print(f"Total Cost: ${total_cost:.4f}")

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
        "total_cost": total_cost,
        "timestamp": datetime.now().isoformat(),
        "api": "claude",
        "models": {
            "content_analysis": "claude-haiku-4-5-20251001",
            "stage1": "claude-opus-4-5-20251101",
            "stage2": "claude-sonnet-4-5-20250929",
            "stage3": "claude-sonnet-4-5-20250929",
            "validation": "claude-haiku-4-5-20251001"
        }
    }, indent=2, ensure_ascii=False), encoding='utf-8')

    print(f"\nSaved to: {final_file}")

    return {
        "chapter": chapter_num,
        "required": required_count,
        "approved": len(all_approved_questions),
        "generated": total_generated,
        "attempts": attempt,
        "total_cost": total_cost,
        "output_file": str(final_file)
    }


def main():
    parser = argparse.ArgumentParser(description="Generate questions for a chapter with retry logic (Claude API)")
    parser.add_argument("--chapter", type=int, required=True, help="Chapter number")
    parser.add_argument("--required", type=int, required=True, help="Required number of approved questions")
    parser.add_argument("--output", default=".tmp/exam_generation", help="Output directory")
    parser.add_argument("--max-attempts", type=int, default=5, help="Maximum generation attempts")

    args = parser.parse_args()

    try:
        result = generate_chapter_questions_claude(
            chapter_num=args.chapter,
            required_count=args.required,
            output_dir=args.output,
            max_attempts=args.max_attempts
        )

        print(f"\n[OK] Chapter {args.chapter} complete: {result['approved']}/{result['required']} approved")
        print(f"[OK] Total cost: ${result['total_cost']:.4f}")

        if result['approved'] < result['required']:
            sys.exit(1)

    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
