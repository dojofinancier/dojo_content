#!/usr/bin/env python3
"""
AI-based validation for multiple choice questions.
Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import os
import sys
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
    from openai import OpenAI
except ImportError:
    print("Error: openai not installed. Install with: pip install openai")
    sys.exit(1)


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
    model: str = "gpt-5-mini"
) -> Tuple[bool, str, Dict]:
    """
    Validate question using AI.
    
    Returns:
        Tuple of (is_valid, feedback, detailed_scores)
    """
    client = OpenAI(api_key=api_key)
    
    # Format prompt
    prompt = prompt_template.format(
        question=question.get("question", ""),
        options=json.dumps(question.get("options", {}), indent=2),
        correct_answer=question.get("correct_answer", ""),
        explanation=question.get("explanation", "")
    )
    
    try:
        # gpt-5-mini only supports temperature=1 (default), so we omit it
        create_params = {
            "model": model,
            "messages": [
                {"role": "system", "content": "Vous êtes un expert dans l'évaluation de la qualité des questions à choix multiples pour les examens de finance réglementaire canadienne. Toutes vos réponses doivent être en français."},
                {"role": "user", "content": prompt}
            ],
            "response_format": {"type": "json_object"}
        }
        # Only add temperature for models that support it
        if not model.startswith("gpt-5-mini"):
            create_params["temperature"] = 0.3
        
        response = client.chat.completions.create(**create_params)
        
        result = json.loads(response.choices[0].message.content)
        
        is_valid = result.get("approved", False)
        feedback = result.get("feedback", "")
        scores = result.get("scores", {})
        
        # Track token usage
        usage = getattr(response, 'usage', None)
        if usage:
            token_usage = {
                "prompt_tokens": getattr(usage, 'prompt_tokens', 0),
                "completion_tokens": getattr(usage, 'completion_tokens', 0),
                "total_tokens": getattr(usage, 'total_tokens', 0)
            }
        else:
            token_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        
        # Add token usage to scores for tracking
        scores["_token_usage"] = token_usage
        
        return is_valid, feedback, scores
        
    except Exception as e:
        print(f"Error validating question {question.get('question_id', 'unknown')}: {e}", file=sys.stderr)
        # On error, reject the question
        return False, f"Validation error: {str(e)}", {}


def validate_question_wrapper(args):
    """Wrapper function for parallel validation."""
    question, prompt_template, api_key, model, index, total = args
    try:
        is_valid, feedback, scores = validate_question_ai(question, prompt_template, api_key, model)
        question["ai_validation"] = {
            "approved": is_valid,
            "feedback": feedback,
            "scores": scores,
            "timestamp": datetime.now().isoformat()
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


def validate_questions_ai(input_file: str, output_dir: str, prompt_template_path: str, model: str = "gpt-5-mini", max_workers: int = 5) -> Dict:
    """
    Validate all questions using AI-based checks with parallel processing.
    
    Args:
        max_workers: Maximum number of parallel validation workers (default: 5)
    """
    input_path = Path(input_file)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Load API key
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OPENAI_API_KEY not set in environment")
    
    # Load prompt template
    prompt_template = load_validation_prompt(prompt_template_path)
    
    # Load questions
    with open(input_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    questions = data.get("questions", [])
    
    validated = []
    rejected = []
    
    print(f"Validating {len(questions)} questions with AI (parallel, {max_workers} workers)...")
    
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
            except Exception as e:
                print(f"\nError processing question {index + 1}: {e}", file=sys.stderr)
                # Mark as rejected on error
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
        "timestamp": datetime.now().isoformat()
    }, indent=2), encoding='utf-8')
    
    # Save rejected questions
    rejected_file = output_dir / "ai_rejected_questions.json"
    rejected_file.write_text(json.dumps({
        "questions": rejected,
        "total_rejected": len(rejected),
        "timestamp": datetime.now().isoformat()
    }, indent=2), encoding='utf-8')
    
    print(f"AI validation complete:")
    print(f"  Approved: {len(validated)}")
    print(f"  Rejected: {len(rejected)}")
    print(f"  Approved questions: {validated_file}")
    print(f"  Rejected questions: {rejected_file}")
    
    return {
        "approved": len(validated),
        "rejected": len(rejected),
        "validated_file": str(validated_file),
        "rejected_file": str(rejected_file)
    }


def main():
    parser = argparse.ArgumentParser(description="Validate MCQ using AI-based checks")
    parser.add_argument("--input", required=True, help="Path to input questions JSON file")
    parser.add_argument("--output", default=".tmp/ai_validated", help="Output directory")
    parser.add_argument("--prompt-template", default='core/prompts/mcq/mcq_validation_prompt.txt", help="Path to validation prompt template")
    parser.add_argument("--model", default="gpt-5-mini", help="OpenAI model to use")
    parser.add_argument("--max-workers", type=int, default=5, help="Maximum number of parallel workers (default: 5)")
    
    args = parser.parse_args()
    
    try:
        validate_questions_ai(args.input, args.output, args.prompt_template, args.model, args.max_workers)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

