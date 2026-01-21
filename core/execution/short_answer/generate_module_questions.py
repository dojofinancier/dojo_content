#!/usr/bin/env python3
"""
Generate short answer questions for a module with retry logic.
Uses Supabase for semantic search and GPT-5-mini for generation.
Includes quality control with feedback-based regeneration.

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

# Add core directory to path
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))

# Try to load dotenv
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
    """
    if not rejected_questions:
        return ""
    
    feedback_sections = []
    feedback_sections.append("\n## Questions Rejetées - À Éviter (Feedback des Tentatives Précédentes)")
    feedback_sections.append("\nLes questions suivantes ont été rejetées lors de la validation. Utilisez ce feedback pour améliorer la qualité des nouvelles questions:")
    
    for i, q in enumerate(rejected_questions[:5], 1):  # Limit to 5 examples
        ai_validation = q.get("ai_validation", {})
        feedback = ai_validation.get("feedback", "Aucun feedback disponible")
        original_q = q.get("question", {})
        
        feedback_sections.append(f"\n### Exemple {i} - Question Rejetée:")
        feedback_sections.append(f"**Question:** {original_q.get('Question', 'N/A')[:200]}...")
        feedback_sections.append(f"**Réponses:**")
        for j in range(1, 4):
            answer = original_q.get(f"CorrectAnswer{j}", "")
            if answer:
                feedback_sections.append(f"  Réponse {j}: {answer[:150]}...")
        feedback_sections.append(f"**Feedback de rejet:** {feedback[:300]}...")
        feedback_sections.append("")
    
    feedback_sections.append("\n**Instructions importantes:**")
    feedback_sections.append("- Évitez les problèmes identifiés dans les questions rejetées ci-dessus")
    feedback_sections.append("- Améliorez la qualité du contenu, la précision des réponses, et la clarté")
    feedback_sections.append("- Assurez-vous que les questions sont basées sur le module correct")
    feedback_sections.append("- Variez les formats et assurez-vous que les réponses multiples sont valides")
    
    return "\n".join(feedback_sections)


def generate_module_questions(
    module_num: int,
    required_count: int,
    course: str = "ccvm_2",
    output_dir: str = ".tmp/short_answer_generation",
    max_attempts: int = 5,
    batch_size: int = 5
) -> dict:
    """
    Generate short answer questions for a module with retry logic.
    
    Args:
        module_num: Module number
        required_count: Minimum number of approved questions needed
        course: Course name
        output_dir: Base output directory
        max_attempts: Maximum generation attempts
        batch_size: Questions per batch
    
    Returns:
        Dictionary with generation results
    """
    # Get Supabase credentials
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_KEY")
    
    if not supabase_url or not supabase_key:
        raise ValueError("SUPABASE_URL and SUPABASE_KEY must be set in environment")
    
    # Determine paths
    workspace_root = Path(__file__).parent.parent.parent.parent
    course_dir = workspace_root / "courses" / course
    module_output_dir = Path(output_dir) / f"module_{module_num}"
    module_output_dir.mkdir(parents=True, exist_ok=True)
    
    print(f"\n{'='*60}")
    print(f"Generating short answer questions for Module {module_num}")
    print(f"{'='*60}")
    print(f"Required: {required_count} approved questions")
    print(f"Model: GPT-5-mini (Chat Completions API)")
    print(f"Vector Store: Supabase (pgvector)")
    print()
    
    all_approved_questions = []
    attempt = 0
    total_generated = 0
    rejected_questions_with_feedback = []
    
    # Initialize cost tracker
    import sys
    cost_tracker_path = Path(__file__).parent / "cost_tracker.py"
    import importlib.util
    spec = importlib.util.spec_from_file_location("cost_tracker", cost_tracker_path)
    cost_tracker_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cost_tracker_module)
    CostTracker = cost_tracker_module.CostTracker
    total_cost_tracker = CostTracker()
    
    while len(all_approved_questions) < required_count and attempt < max_attempts:
        attempt += 1
        deficit = required_count - len(all_approved_questions)
        questions_to_generate = deficit  # Generate exactly the missing count
        
        print(f"\n--- Attempt {attempt}/{max_attempts} ---")
        print(f"Generating {questions_to_generate} questions...")
        print(f"Current approved: {len(all_approved_questions)}/{required_count}")
        
        try:
            # Step 1: Generate questions
            generation_output = module_output_dir / f"attempt_{attempt}_generated"
            generation_output.mkdir(parents=True, exist_ok=True)
            
            generated_file = generation_output / "generated_questions.json"
            
            # Format feedback for generation
            rejected_feedback_text = format_rejected_questions_for_feedback(rejected_questions_with_feedback)
            if rejected_feedback_text:
                print(f"  Using feedback from {len(rejected_questions_with_feedback)} rejected questions from previous attempt(s)")
                # Save feedback to temp file
                feedback_file = generation_output / "previous_feedback.txt"
                feedback_file.write_text(rejected_feedback_text, encoding='utf-8')
            
            # Generate questions
            gen_args = [
                "--course", course,
                "--module", str(module_num),
                "--count", str(questions_to_generate),
                "--supabase-url", supabase_url,
                "--supabase-key", supabase_key,
                "--output", str(generated_file),
                "--batch-size", str(batch_size)
            ]
            if rejected_feedback_text:
                gen_args.extend(["--previous-questions-file", str(feedback_file)])
            
            result = run_script("short_answer/generate_short_answer_batch.py", gen_args)
            
            if not result["success"]:
                print(f"  Error generating questions: {result['stderr']}", file=sys.stderr)
                continue
            
            if not generated_file.exists():
                print(f"  Error: Generated file not found: {generated_file}", file=sys.stderr)
                continue
            
            # Load generated questions
            with open(generated_file, 'r', encoding='utf-8') as f:
                generated_data = json.load(f)
            
            generated_questions = generated_data.get("questions", [])
            total_generated += len(generated_questions)
            print(f"  Generated {len(generated_questions)} questions")
            
            # Accumulate costs from generation
            if "cost" in generated_data:
                cost_breakdown = generated_data["cost"]
                if "gpt5_mini_input" in cost_breakdown:
                    total_cost_tracker.gpt5_mini_input_tokens += generated_data.get("usage", {}).get("gpt5_mini_input_tokens", 0)
                if "gpt5_mini_output" in cost_breakdown:
                    total_cost_tracker.gpt5_mini_output_tokens += generated_data.get("usage", {}).get("gpt5_mini_output_tokens", 0)
                if "embeddings" in cost_breakdown:
                    total_cost_tracker.embedding_tokens += generated_data.get("usage", {}).get("embedding_tokens", 0)
            
            # Step 2: Rule-based validation
            rule_validated_output = module_output_dir / f"attempt_{attempt}_rule_validated"
            rule_validated_output.mkdir(parents=True, exist_ok=True)
            
            result = run_script("short_answer/validate_short_answer_rules.py", [
                "--input", str(generated_file),
                "--output", str(rule_validated_output),
                "--module", str(module_num)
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
            
            # Step 3: AI-based validation
            ai_validated_output = module_output_dir / f"attempt_{attempt}_ai_validated"
            ai_validated_output.mkdir(parents=True, exist_ok=True)
            
            validation_prompt = workspace_root / "core/prompts/short_answer/validate_short_answer.txt"
            
            result = run_script("short_answer/validate_short_answer_ai.py", [
                "--input", str(rule_validated_file),
                "--output", str(ai_validated_output),
                "--prompt-template", str(validation_prompt),
                "--model", "gpt-5-mini",
                "--max-workers", "5"
            ])
            
            if not result["success"]:
                print(f"  Error in AI validation: {result['stderr']}", file=sys.stderr)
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
            
            # Accumulate costs from validation
            if "cost" in approved_data:
                if "gpt5_mini_input" in approved_data["cost"]:
                    total_cost_tracker.gpt5_mini_input_tokens += approved_data.get("usage", {}).get("gpt5_mini_input_tokens", 0)
                if "gpt5_mini_output" in approved_data["cost"]:
                    total_cost_tracker.gpt5_mini_output_tokens += approved_data.get("usage", {}).get("gpt5_mini_output_tokens", 0)
            
            # Load rejected questions with feedback
            rejected_file = ai_validated_output / "ai_rejected_questions.json"
            if rejected_file.exists():
                with open(rejected_file, 'r', encoding='utf-8') as f:
                    rejected_data = json.load(f)
                new_rejected = rejected_data.get("rejected_questions", [])
                # Add course metadata to rejected questions
                for rq in new_rejected:
                    rq["course"] = course
                rejected_questions_with_feedback.extend(new_rejected)
                print(f"  Rejected: {len(new_rejected)} questions this attempt (total accumulated: {len(rejected_questions_with_feedback)})")
            
            # Add to collection
            all_approved_questions.extend(approved_questions)
            
            print(f"  Total approved so far: {len(all_approved_questions)}/{required_count}")
            
        except Exception as e:
            print(f"  Attempt {attempt} failed: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc()
            time.sleep(2)
            continue
    
    # Step 4: Regenerate rejected questions (if any)
    if rejected_questions_with_feedback and len(all_approved_questions) < required_count:
        print(f"\n--- Regeneration Phase ---")
        print(f"Regenerating {len(rejected_questions_with_feedback)} rejected questions with feedback...")
        print(f"Using Supabase semantic search (FREE on free tier - better quality than keyword matching)")
        
        regeneration_output = module_output_dir / "regenerated"
        regeneration_output.mkdir(parents=True, exist_ok=True)
        
        # Save rejected questions for regeneration
        rejected_for_regen = regeneration_output / "rejected_for_regeneration.json"
        rejected_for_regen.write_text(
            json.dumps({
                "rejected_questions": rejected_questions_with_feedback
            }, indent=2, ensure_ascii=False),
            encoding='utf-8'
        )
        
        regenerated_file = regeneration_output / "regenerated_questions.json"
        regeneration_prompt = workspace_root / "core/prompts/short_answer/regenerate_short_answer.txt"
        
        result = run_script("short_answer/regenerate_short_answer.py", [
            "--rejected-file", str(rejected_for_regen),
            "--supabase-url", supabase_url,
            "--supabase-key", supabase_key,
            "--prompt-template", str(regeneration_prompt),
            "--output", str(regenerated_file),
            "--model", "gpt-5-mini"
        ])
        
        if result["success"] and regenerated_file.exists():
            # Re-validate regenerated questions
            with open(regenerated_file, 'r', encoding='utf-8') as f:
                regen_data = json.load(f)
            
            regen_questions = regen_data.get("questions", [])
            
            if regen_questions:
                # Validate regenerated questions
                regen_validated_output = regeneration_output / "validated"
                regen_validated_output.mkdir(parents=True, exist_ok=True)
                
                # Save regenerated questions for validation
                regen_input = regeneration_output / "regen_input.json"
                regen_input.write_text(
                    json.dumps({"questions": regen_questions}, indent=2, ensure_ascii=False),
                    encoding='utf-8'
                )
                
                # Rule-based validation
                result = run_script("short_answer/validate_short_answer_rules.py", [
                    "--input", str(regen_input),
                    "--output", str(regen_validated_output),
                    "--module", str(module_num)
                ])
                
                if result["success"]:
                    regen_rule_validated = regen_validated_output / "rule_validated_questions.json"
                    if regen_rule_validated.exists():
                        # AI validation
                        result = run_script("short_answer/validate_short_answer_ai.py", [
                            "--input", str(regen_rule_validated),
                            "--output", str(regen_validated_output),
                            "--prompt-template", str(validation_prompt),
                            "--model", "gpt-5-mini",
                            "--max-workers", "5"
                        ])
                        
                        if result["success"]:
                            regen_approved_file = regen_validated_output / "ai_validated_questions.json"
                            if regen_approved_file.exists():
                                with open(regen_approved_file, 'r', encoding='utf-8') as f:
                                    regen_approved_data = json.load(f)
                                regen_approved = regen_approved_data.get("questions", [])
                                all_approved_questions.extend(regen_approved)
                                print(f"  Regenerated and approved: {len(regen_approved)} questions")
    
    # Final summary
    print(f"\n{'='*60}")
    print(f"Module {module_num} Generation Complete")
    print(f"{'='*60}")
    print(f"Required: {required_count}")
    print(f"Generated: {total_generated}")
    print(f"Approved: {len(all_approved_questions)}")
    print(f"Attempts: {attempt}")
    
    # Display cost summary
    print(total_cost_tracker.get_summary())
    
    if len(all_approved_questions) < required_count:
        print(f"\nWARNING: Only {len(all_approved_questions)} approved questions, need {required_count}")
    
    # Save final approved questions
    final_file = module_output_dir / "approved_questions_final.json"
    final_file.write_text(json.dumps({
        "questions": all_approved_questions,
        "total": len(all_approved_questions),
        "required": required_count,
        "attempts": attempt,
        "total_generated": total_generated,
        "timestamp": datetime.now().isoformat(),
        "model": "gpt-5-mini",
        "vector_store": "supabase",
        "cost": total_cost_tracker.get_breakdown(),
        "usage": {
            "gpt5_mini_input_tokens": total_cost_tracker.gpt5_mini_input_tokens,
            "gpt5_mini_output_tokens": total_cost_tracker.gpt5_mini_output_tokens,
            "embedding_tokens": total_cost_tracker.embedding_tokens
        }
    }, indent=2, ensure_ascii=False), encoding='utf-8')
    
    print(f"\nSaved to: {final_file}")
    
    # Export to CSV in course output folder (short_answer subfolder)
    workspace_root = Path(__file__).parent.parent.parent.parent
    course_output_dir = workspace_root / "courses" / course / "output" / "short_answer"
    course_output_dir.mkdir(parents=True, exist_ok=True)
    
    csv_file = course_output_dir / f"short_answer_module_{module_num}.csv"
    
    # Import export function
    import sys
    export_module_path = Path(__file__).parent / "export_short_answer.py"
    if export_module_path.exists():
        import importlib.util
        spec = importlib.util.spec_from_file_location("export_short_answer", export_module_path)
        export_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(export_module)
        export_to_csv = export_module.export_to_csv
    else:
        # Fallback: direct CSV writing
        import csv
        def export_to_csv(questions: list, output_file: Path):
            output_file.parent.mkdir(parents=True, exist_ok=True)
            with open(output_file, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow([
                    "ActivityType", "Module", "Instructions", "Question",
                    "CorrectAnswer1", "CorrectAnswer2", "CorrectAnswer3"
                ])
                for q in questions:
                    writer.writerow([
                        q.get("ActivityType", "SHORT_ANSWER"),
                        q.get("Module", f"Module {module_num}"),
                        q.get("Instructions", ""),
                        q.get("Question", ""),
                        q.get("CorrectAnswer1", ""),
                        q.get("CorrectAnswer2", ""),
                        q.get("CorrectAnswer3", "")
                    ])
            print(f"Exported {len(questions)} questions to CSV: {output_file}")
    
    # Clean questions for CSV export (remove metadata fields)
    csv_questions = []
    for q in all_approved_questions:
        csv_questions.append({
            "ActivityType": q.get("ActivityType", "SHORT_ANSWER"),
            "Module": q.get("Module", f"Module {module_num}"),
            "Instructions": q.get("Instructions", ""),
            "Question": q.get("Question", ""),
            "CorrectAnswer1": q.get("CorrectAnswer1", ""),
            "CorrectAnswer2": q.get("CorrectAnswer2", ""),
            "CorrectAnswer3": q.get("CorrectAnswer3", "")
        })
    
    export_to_csv(csv_questions, csv_file)
    print(f"Exported CSV to: {csv_file}")
    
    return {
        "module": module_num,
        "required": required_count,
        "approved": len(all_approved_questions),
        "generated": total_generated,
        "attempts": attempt,
        "output_file": str(final_file),
        "csv_file": str(csv_file)
    }


def main():
    parser = argparse.ArgumentParser(description="Generate short answer questions for a module")
    parser.add_argument("--module", type=int, required=True, help="Module number")
    parser.add_argument("--required", type=int, required=True, help="Required number of approved questions")
    parser.add_argument("--course", default="ccvm_2", help="Course name")
    parser.add_argument("--output", default=".tmp/short_answer_generation", help="Output directory")
    parser.add_argument("--max-attempts", type=int, default=5, help="Maximum generation attempts")
    parser.add_argument("--batch-size", type=int, default=5, help="Questions per batch")
    
    args = parser.parse_args()
    
    try:
        result = generate_module_questions(
            module_num=args.module,
            required_count=args.required,
            course=args.course,
            output_dir=args.output,
            max_attempts=args.max_attempts,
            batch_size=args.batch_size
        )
        
        print(f"\n[OK] Module {args.module} complete: {result['approved']}/{result['required']} approved")
        
        if result['approved'] < result['required']:
            sys.exit(1)
    
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
