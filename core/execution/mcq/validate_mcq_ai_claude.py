#!/usr/bin/env python3
"""
AI-based validation for multiple choice questions - Claude API Version.
Uses Haiku 4.5 for cost-efficient validation.
Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Tuple

# Try to load dotenv if available
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

try:
    import anthropic
except ImportError:
    print("Error: anthropic not installed. Install with: pip install anthropic")
    sys.exit(1)


# Model constant (4.5 series)
MODEL_HAIKU = "claude-haiku-4-5-20251001"


def load_validation_prompt(template_path: str) -> str:
    """Load validation prompt template."""
    template_file = Path(template_path)
    if not template_file.exists():
        raise FileNotFoundError(f"Validation prompt template not found: {template_path}")
    return template_file.read_text(encoding='utf-8')


def validate_question_ai(
    question: Dict,
    prompt_template: str,
    api_key: str,
    model: str = MODEL_HAIKU
) -> Tuple[bool, str, Dict]:
    """
    Validate question using Claude AI.

    Returns:
        Tuple of (is_valid, feedback, detailed_scores)
    """
    client = anthropic.Anthropic(api_key=api_key)

    # Format prompt
    prompt = prompt_template.format(
        question=question.get("question", ""),
        options=json.dumps(question.get("options", {}), indent=2, ensure_ascii=False),
        correct_answer=question.get("correct_answer", ""),
        explanation=question.get("explanation", "")
    )

    system_msg = (
        "Vous etes un expert dans l'evaluation de la qualite des questions a choix multiples "
        "pour les examens de finance reglementaire canadienne. Toutes vos reponses doivent etre en francais. "
        "Repondez UNIQUEMENT avec du JSON valide, sans markdown ni blocs de code."
    )

    max_retries = 3
    for attempt in range(max_retries):
        try:
            response = client.messages.create(
                model=model,
                max_tokens=2048,
                system=system_msg,
                messages=[{"role": "user", "content": prompt}]
            )

            content = response.content[0].text

            # Clean up response if wrapped in markdown
            if content.startswith("```json"):
                content = content[7:]
            if content.startswith("```"):
                content = content[3:]
            if content.endswith("```"):
                content = content[:-3]
            content = content.strip()

            result = json.loads(content)

            is_valid = result.get("approved", False)
            feedback = result.get("feedback", "")
            scores = result.get("scores", {})

            # Track token usage
            token_usage = {
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens
            }

            # Add token usage to scores for tracking
            scores["_token_usage"] = token_usage

            return is_valid, feedback, scores

        except json.JSONDecodeError as e:
            if attempt < max_retries - 1:
                time.sleep(1)
                continue
            print(f"JSON parse error for question {question.get('question_id', 'unknown')}: {e}", file=sys.stderr)
            return False, f"Validation error: JSON parse failed", {}

        except anthropic.RateLimitError as e:
            if attempt < max_retries - 1:
                wait_time = 2 ** (attempt + 1)
                time.sleep(wait_time)
                continue
            print(f"Rate limit error for question {question.get('question_id', 'unknown')}: {e}", file=sys.stderr)
            return False, f"Validation error: Rate limit", {}

        except Exception as e:
            print(f"Error validating question {question.get('question_id', 'unknown')}: {e}", file=sys.stderr)
            return False, f"Validation error: {str(e)}", {}

    return False, "Validation error: Max retries exceeded", {}


def validate_question_wrapper(args):
    """Wrapper function for parallel validation."""
    question, prompt_template, api_key, model, index, total = args
    try:
        is_valid, feedback, scores = validate_question_ai(question, prompt_template, api_key, model)
        question["ai_validation"] = {
            "approved": is_valid,
            "feedback": feedback,
            "scores": scores,
            "timestamp": datetime.now().isoformat(),
            "model": model
        }
        if is_valid:
            question["validation_status"] = "approved"
        else:
            question["validation_status"] = "rejected"
            question["rejection_reason"] = "ai_validation_failed"
        return (True, question, index)
    except Exception as e:
        print(f"\nError validating question {index + 1}: {e}", file=sys.stderr)
        question["validation_status"] = "rejected"
        question["rejection_reason"] = f"validation_error: {str(e)}"
        return (False, question, index)


def validate_questions_ai(
    input_file: str,
    output_dir: str,
    prompt_template_path: str,
    model: str = MODEL_HAIKU,
    max_workers: int = 5
) -> Dict:
    """
    Validate all questions using Claude AI-based checks with parallel processing.

    Args:
        input_file: Path to input questions JSON
        output_dir: Output directory for results
        prompt_template_path: Path to validation prompt template
        model: Claude model to use (default: Haiku 4.5)
        max_workers: Maximum number of parallel validation workers
    """
    input_path = Path(input_file)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Load API key
    api_key = os.getenv("CLAUDE_API_KEY")
    if not api_key:
        raise ValueError("CLAUDE_API_KEY not set in environment")

    # Load prompt template
    prompt_template = load_validation_prompt(prompt_template_path)

    # Load questions
    with open(input_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    questions = data.get("questions", [])

    validated = []
    rejected = []

    total_input_tokens = 0
    total_output_tokens = 0

    print(f"Validating {len(questions)} questions with Claude AI (Haiku 4.5, {max_workers} workers)...")

    # Prepare arguments for parallel processing
    validation_args = [
        (question, prompt_template, api_key, model, i, len(questions))
        for i, question in enumerate(questions)
    ]

    # Process questions in parallel
    completed = 0
    results = {}

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit all tasks
        future_to_index = {
            executor.submit(validate_question_wrapper, args): args[4]
            for args in validation_args
        }

        # Process completed tasks as they finish
        for future in as_completed(future_to_index):
            completed += 1
            index = future_to_index[future]
            print(f"Validating question {completed}/{len(questions)}...", end='\r')

            try:
                success, question, _ = future.result()
                results[index] = (success, question)

                # Track token usage
                if "ai_validation" in question:
                    scores = question["ai_validation"].get("scores", {})
                    token_usage = scores.get("_token_usage", {})
                    total_input_tokens += token_usage.get("input_tokens", 0)
                    total_output_tokens += token_usage.get("output_tokens", 0)

            except Exception as e:
                print(f"\nError processing question {index + 1}: {e}", file=sys.stderr)
                questions[index]["validation_status"] = "rejected"
                questions[index]["rejection_reason"] = f"processing_error: {str(e)}"
                results[index] = (False, questions[index])

    print()  # New line after progress

    # Sort results by index and categorize
    for index in sorted(results.keys()):
        success, question = results[index]
        if success and question.get("validation_status") == "approved":
            validated.append(question)
        else:
            rejected.append(question)

    # Save validated questions
    validated_file = output_dir / "ai_validated_questions.json"
    validated_file.write_text(json.dumps({
        "questions": validated,
        "total_approved": len(validated),
        "timestamp": datetime.now().isoformat(),
        "api": "claude",
        "model": model
    }, indent=2, ensure_ascii=False), encoding='utf-8')

    # Save rejected questions
    rejected_file = output_dir / "ai_rejected_questions.json"
    rejected_file.write_text(json.dumps({
        "questions": rejected,
        "total_rejected": len(rejected),
        "timestamp": datetime.now().isoformat(),
        "api": "claude",
        "model": model
    }, indent=2, ensure_ascii=False), encoding='utf-8')

    # Calculate cost estimate
    # Haiku 4.5: $1/MTok input, $5/MTok output
    estimated_cost = (total_input_tokens * 1 + total_output_tokens * 5) / 1_000_000

    print(f"\nAI validation complete (Claude Haiku 4.5):")
    print(f"  Approved: {len(validated)}")
    print(f"  Rejected: {len(rejected)}")
    print(f"  Tokens: {total_input_tokens:,} in, {total_output_tokens:,} out")
    print(f"  Estimated cost: ${estimated_cost:.4f}")
    print(f"  Approved questions: {validated_file}")
    print(f"  Rejected questions: {rejected_file}")

    return {
        "approved": len(validated),
        "rejected": len(rejected),
        "validated_file": str(validated_file),
        "rejected_file": str(rejected_file),
        "tokens": {
            "input": total_input_tokens,
            "output": total_output_tokens
        },
        "estimated_cost": estimated_cost
    }


def main():
    parser = argparse.ArgumentParser(description="Validate MCQ using Claude AI-based checks")
    parser.add_argument("--input", required=True, help="Path to input questions JSON file")
    parser.add_argument("--output", default=".tmp/ai_validated", help="Output directory")
    parser.add_argument("--prompt-template", default='core/prompts/mcq/mcq_validation_prompt.txt", help="Path to validation prompt template")
    parser.add_argument("--model", default=MODEL_HAIKU, help="Claude model to use")
    parser.add_argument("--max-workers", type=int, default=5, help="Maximum number of parallel workers (default: 5)")

    args = parser.parse_args()

    try:
        validate_questions_ai(args.input, args.output, args.prompt_template, args.model, args.max_workers)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
