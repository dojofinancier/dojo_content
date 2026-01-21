#!/usr/bin/env python3
"""
AI-based validation for deep dive questions using GPT-5-mini.
Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, List, Tuple
from datetime import datetime

# Add core directory to path
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))

try:
    from openai import OpenAI
except ImportError:
    print("Error: openai not installed. Install with: pip install openai", file=sys.stderr)
    sys.exit(1)

# Try to load dotenv
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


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
    model: str = "gpt-5-mini",
    cost_tracker=None
) -> Tuple[bool, str, Dict]:
    """
    Validate deep dive question using AI.
    
    Returns:
        Tuple of (is_valid, feedback, detailed_scores)
    """
    client = OpenAI(api_key=api_key)
    
    # Format prompt
    prompt = prompt_template.format(
        instructions=question.get("Instructions", ""),
        topic=question.get("Topic", ""),
        question1=question.get("Question1", ""),
        question2=question.get("Question2", ""),
        question3=question.get("Question3", ""),
        module=question.get("Module", "")
    )
    
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": "Vous êtes un expert dans l'évaluation de la qualité des questions approfondies (deep dive) pour les examens de finance réglementaire canadienne (CCVM). Toutes vos réponses doivent être en français. Répondez uniquement en JSON valide."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            response_format={"type": "json_object"}
        )
        
        result = json.loads(response.choices[0].message.content)
        
        # Track usage for cost calculation
        if cost_tracker and response.usage:
            cost_tracker.add_chat_completion({
                "prompt_tokens": response.usage.prompt_tokens,
                "completion_tokens": response.usage.completion_tokens,
                "total_tokens": response.usage.total_tokens
            })
        
        is_valid = result.get("approved", False)
        feedback = result.get("feedback", "")
        scores = result.get("scores", {})
        
        return is_valid, feedback, scores
        
    except Exception as e:
        print(f"  ERROR validating question {question.get('question_id', 'unknown')}: {e}", file=sys.stderr)
        return False, f"Validation error: {str(e)}", {}


def validate_questions(
    input_file: str,
    output_dir: str,
    prompt_template_path: str,
    model: str = "gpt-5-mini",
    max_workers: int = 5,
    cost_tracker=None
) -> Dict:
    """
    Validate all deep dive questions using AI.
    
    Returns:
        Dictionary with validation results
    """
    input_path = Path(input_file)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Load questions
    with open(input_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    questions = data.get("questions", [])
    
    # Load prompt template
    prompt_template = load_validation_prompt(prompt_template_path)
    
    # Get API key
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OPENAI_API_KEY not set in environment")
    
    # Initialize cost tracker if not provided
    if cost_tracker is None:
        import sys
        cost_tracker_path = Path(__file__).parent / "cost_tracker.py"
        import importlib.util
        spec = importlib.util.spec_from_file_location("cost_tracker", cost_tracker_path)
        cost_tracker_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cost_tracker_module)
        CostTracker = cost_tracker_module.CostTracker
        cost_tracker = CostTracker()
    
    print(f"Validating {len(questions)} deep dive questions using {model}...")
    
    approved = []
    rejected = []
    
    # Validate in parallel
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(validate_question_ai, q, prompt_template, api_key, model, cost_tracker): q
            for q in questions
        }
        
        for future in as_completed(futures):
            question = futures[future]
            try:
                is_valid, feedback, scores = future.result()
                
                if is_valid:
                    question["ai_validation"] = {
                        "approved": True,
                        "scores": scores
                    }
                    approved.append(question)
                else:
                    rejected.append({
                        "question_id": question.get("question_id", "unknown"),
                        "question": question,
                        "ai_validation": {
                            "approved": False,
                            "feedback": feedback,
                            "scores": scores
                        }
                    })
                
            except Exception as e:
                print(f"  ERROR processing question: {e}", file=sys.stderr)
                rejected.append({
                    "question_id": question.get("question_id", "unknown"),
                    "question": question,
                    "ai_validation": {
                        "approved": False,
                        "feedback": f"Validation error: {str(e)}",
                        "scores": {}
                    }
                })
            
            # Rate limiting
            time.sleep(0.1)
    
    # Save results
    approved_data = {
        "total_input": len(questions),
        "approved_count": len(approved),
        "rejected_count": len(rejected),
        "validated_at": datetime.now().isoformat(),
        "questions": approved,
        "cost": cost_tracker.get_breakdown(),
        "usage": {
            "gpt5_mini_input_tokens": cost_tracker.gpt5_mini_input_tokens,
            "gpt5_mini_output_tokens": cost_tracker.gpt5_mini_output_tokens
        }
    }
    
    approved_file = output_dir / "ai_validated_questions.json"
    approved_file.write_text(
        json.dumps(approved_data, indent=2, ensure_ascii=False),
        encoding='utf-8'
    )
    
    if rejected:
        rejected_data = {
            "total_rejected": len(rejected),
            "rejected_at": datetime.now().isoformat(),
            "rejected_questions": rejected
        }
        rejected_file = output_dir / "ai_rejected_questions.json"
        rejected_file.write_text(
            json.dumps(rejected_data, indent=2, ensure_ascii=False),
            encoding='utf-8'
        )
    
    print(f"\nAI validation complete:")
    print(f"  Approved: {len(approved)}/{len(questions)}")
    print(f"  Rejected: {len(rejected)}/{len(questions)}")
    
    return {
        "approved": approved,
        "rejected": rejected,
        "approved_file": str(approved_file),
        "rejected_file": str(output_dir / "ai_rejected_questions.json") if rejected else None
    }


def main():
    parser = argparse.ArgumentParser(description="AI-based validation for deep dive questions")
    parser.add_argument("--input", required=True, help="Input JSON file with rule-validated questions")
    parser.add_argument("--output", required=True, help="Output directory")
    parser.add_argument("--prompt-template", required=True, help="Path to validation prompt template")
    parser.add_argument("--model", default="gpt-5-mini", help="OpenAI model to use")
    parser.add_argument("--max-workers", type=int, default=5, help="Max parallel workers")
    
    args = parser.parse_args()
    
    try:
        validate_questions(
            args.input,
            args.output,
            args.prompt_template,
            args.model,
            args.max_workers
        )
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
