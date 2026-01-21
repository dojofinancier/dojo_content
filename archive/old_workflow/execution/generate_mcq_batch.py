#!/usr/bin/env python3
"""
Generate multiple choice questions using AI API.
Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import os
import random
import re
import sys
from pathlib import Path
from datetime import datetime
from typing import List, Dict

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


def load_prompt_template(template_path: str) -> str:
    """Load prompt template from file."""
    template_file = Path(template_path)
    if not template_file.exists():
        raise FileNotFoundError(f"Prompt template not found: {template_path}")
    return template_file.read_text(encoding='utf-8')


def generate_questions_batch(
    text_chunks: List[str],
    count: int,
    prompt_template: str,
    api_key: str,
    model: str = "gpt-5-mini",
    batch_size: int = 5,
    ensure_coverage: bool = True,
    max_chunk_length: int = 8000  # Max tokens per chunk to send
) -> List[Dict]:
    """
    Generate multiple choice questions from text chunks with coverage tracking.
    
    Args:
        text_chunks: List of text chunks to generate questions from
        count: Total number of questions to generate
        prompt_template: Prompt template string
        api_key: OpenAI API key
        model: Model to use
        batch_size: Number of questions to generate per API call
        ensure_coverage: If True, rotate through chunks to ensure coverage
        max_chunk_length: Maximum characters to send per chunk (token optimization)
        
    Returns:
        List of generated questions with chunk tracking
    """
    client = OpenAI(api_key=api_key)
    
    all_questions = []
    chunk_usage = [0] * len(text_chunks)  # Track how many questions from each chunk
    total_token_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    
    # Truncate chunks if too long (token optimization)
    optimized_chunks = []
    for chunk in text_chunks:
        if len(chunk) > max_chunk_length:
            # Take first part (usually most important) and last part (context)
            optimized_chunk = chunk[:max_chunk_length//2] + "\n[...]\n" + chunk[-max_chunk_length//2:]
            optimized_chunks.append(optimized_chunk)
        else:
            optimized_chunks.append(chunk)
    
    # Generate questions in batches
    batches_needed = (count + batch_size - 1) // batch_size
    
    for batch_num in range(batches_needed):
        questions_in_batch = min(batch_size, count - len(all_questions))
        
        # Select chunks for this batch (ensure coverage)
        if ensure_coverage and len(text_chunks) > 1:
            # Rotate through chunks, prioritizing less-used ones
            chunk_indices = []
            for _ in range(questions_in_batch):
                # Find chunk with least usage
                min_usage = min(chunk_usage)
                least_used_idx = chunk_usage.index(min_usage)
                chunk_indices.append(least_used_idx)
                chunk_usage[least_used_idx] += 1
            
            # Combine selected chunks (avoid duplicates)
            unique_indices = list(set(chunk_indices))
            selected_chunks = [optimized_chunks[i] for i in unique_indices]
            text_for_batch = "\n\n---\n\n".join(selected_chunks)
        else:
            # Use all chunks (original behavior)
            text_for_batch = "\n\n---\n\n".join(optimized_chunks)
        
        # Prepare previously generated questions (for duplicate avoidance)
        previous_questions_summary = ""
        if all_questions:
            # Include summaries of previous questions (token-efficient)
            prev_summaries = []
            for q in all_questions[-10:]:  # Only last 10 to save tokens
                question_text = q.get('question', '')
                if question_text:
                    prev_summaries.append(f"- {question_text[:100]}...")
            if prev_summaries:
                previous_questions_summary = "\n\nQuestions déjà générées (évitez les doublons):\n" + "\n".join(prev_summaries)
        
        # Format prompt (handle optional previous_questions)
        prompt = prompt_template.replace("{previous_questions}", previous_questions_summary).format(
            text=text_for_batch,
            count=questions_in_batch,
            total_needed=count,
            already_generated=len(all_questions)
        )
        
        try:
            # gpt-5-mini only supports temperature=1 (default), so we omit it
            create_params = {
                "model": model,
                "messages": [
                    {"role": "system", "content": "Vous êtes un expert dans la création de questions à choix multiples de haute qualité pour les examens de finance réglementaire canadienne. Toutes vos réponses doivent être en français."},
                    {"role": "user", "content": prompt}
                ],
                "response_format": {"type": "json_object"}
            }
            # Only add temperature for models that support it
            if not model.startswith("gpt-5-mini"):
                create_params["temperature"] = 0.7
            
            response = client.chat.completions.create(**create_params)
            
            # Parse response
            content = response.choices[0].message.content
            result = json.loads(content)
            
            # Extract questions
            questions = result.get("questions", [])
            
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
            
            # Accumulate total usage
            total_token_usage["prompt_tokens"] += token_usage["prompt_tokens"]
            total_token_usage["completion_tokens"] += token_usage["completion_tokens"]
            total_token_usage["total_tokens"] += token_usage["total_tokens"]
            
            # Randomize correct answer positions to ensure distribution
            # Check if we need better distribution
            correct_answers = [q.get("correct_answer", "A").upper() for q in questions]
            answer_counts = {letter: correct_answers.count(letter) for letter in ["A", "B", "C", "D"]}
            
            # If all answers are the same, or distribution is very uneven, randomize
            if len(set(correct_answers)) == 1 or max(answer_counts.values()) > len(questions) * 0.6:
                # Randomize positions to ensure better distribution
                options_order = ["A", "B", "C", "D"]
                target_distribution = [len(questions) // 4] * 4
                remainder = len(questions) % 4
                for i in range(remainder):
                    target_distribution[i] += 1
                
                # Shuffle target positions
                target_positions = []
                for i, count in enumerate(target_distribution):
                    target_positions.extend([options_order[i]] * count)
                random.shuffle(target_positions)
                
                for i, q in enumerate(questions):
                    new_correct = target_positions[i]
                    old_correct = q.get("correct_answer", "A").upper()
                    
                    if new_correct != old_correct:
                        # Reorder options
                        options = q.get("options", {})
                        correct_text = options.get(old_correct, "")
                        
                        # Get other options
                        other_texts = [options.get(letter, "") for letter in options_order if letter != old_correct]
                        random.shuffle(other_texts)
                        
                        # Insert correct answer at new position
                        new_options = {}
                        other_idx = 0
                        for letter in options_order:
                            if letter == new_correct:
                                new_options[letter] = correct_text
                            else:
                                new_options[letter] = other_texts[other_idx]
                                other_idx += 1
                        
                        q["options"] = new_options
                        q["correct_answer"] = new_correct
            
            # Add metadata with chunk tracking
            for q in questions:
                # Determine which chunk this question likely came from
                chunk_idx = 0
                if ensure_coverage and len(text_chunks) > 1:
                    # Find chunk with highest usage (most recent)
                    chunk_idx = chunk_usage.index(max(chunk_usage))
                
                q["generation_metadata"] = {
                    "batch": batch_num + 1,
                    "model": model,
                    "timestamp": datetime.now().isoformat(),
                    "chunk_index": chunk_idx if ensure_coverage else None,
                    "total_chunks": len(text_chunks),
                    "token_usage": token_usage
                }
            
            # Post-generation validation: Fix common issues before saving
            for q in questions:
                # Fix explanation mismatches
                correct_answer = q.get("correct_answer", "A").upper()
                explanation = q.get("explanation", "")
                
                # Check if explanation mentions wrong answer first
                explanation_lower = explanation.lower()
                first_200_chars = explanation_lower[:200]
                
                # Find which answer the explanation claims is correct
                claimed_correct = None
                patterns = [
                    (f"{letter} est correcte", letter) for letter in ["a", "b", "c", "d"]
                ] + [
                    (f"{letter} est correct", letter) for letter in ["a", "b", "c", "d"]
                ] + [
                    (f"la bonne réponse est {letter}", letter) for letter in ["a", "b", "c", "d"]
                ] + [
                    (f"la réponse {letter} est correcte", letter) for letter in ["a", "b", "c", "d"]
                ]
                
                for pattern, letter in patterns:
                    if re.search(rf'\b{re.escape(pattern)}\b', first_200_chars, re.IGNORECASE):
                        claimed_correct = letter.upper()
                        break
                
                # Fix if explanation claims wrong answer
                if claimed_correct and claimed_correct != correct_answer:
                    # Replace wrong answer with correct one
                    for pattern, letter in patterns:
                        if letter.upper() == claimed_correct:
                            replacement = pattern.replace(letter, correct_answer.lower())
                            explanation = re.sub(
                                rf'\b{re.escape(pattern)}\b',
                                replacement,
                                explanation,
                                flags=re.IGNORECASE
                            )
                            break
                    
                    # Ensure explanation starts with correct answer
                    if not any(p in explanation_lower[:100] for p in [
                        f"{correct_answer.lower()} est correcte",
                        f"{correct_answer.lower()} est correct",
                        f"la bonne réponse est {correct_answer.lower()}",
                        f"la réponse {correct_answer.lower()} est correcte"
                    ]):
                        explanation = f"{correct_answer} est correcte : " + explanation
                    
                    q["explanation"] = explanation
                
                # Remove generic placeholder explanations
                explanation = q.get("explanation", "")
                explanation = re.sub(
                    r'cette option ne correspond pas à la réponse correcte\.?',
                    '',
                    explanation,
                    flags=re.IGNORECASE
                )
                q["explanation"] = explanation.strip()
            
            all_questions.extend(questions)
            print(f"Generated batch {batch_num + 1}/{batches_needed}: {len(questions)} questions")
            print(f"  Token usage: {token_usage['total_tokens']} total ({token_usage['prompt_tokens']} prompt + {token_usage['completion_tokens']} completion)")
            
        except Exception as e:
            print(f"Error generating batch {batch_num + 1}: {e}", file=sys.stderr)
            # Continue with next batch
    
    # Add total token usage to metadata
    for q in all_questions[:count]:
        if "generation_metadata" in q:
            q["generation_metadata"]["total_session_tokens"] = total_token_usage
    
    print(f"\nTotal token usage for generation: {total_token_usage['total_tokens']} tokens")
    print(f"  Prompt: {total_token_usage['prompt_tokens']} tokens")
    print(f"  Completion: {total_token_usage['completion_tokens']} tokens")
    
    return all_questions[:count]  # Ensure we don't exceed count


def main():
    parser = argparse.ArgumentParser(description="Generate multiple choice questions from text")
    parser.add_argument("--input", required=True, help="Path to input text file or chunks directory")
    parser.add_argument("--count", type=int, required=True, help="Number of questions to generate")
    parser.add_argument("--output", default=".tmp/generated_questions", help="Output directory")
    parser.add_argument("--prompt-template", default="prompts/mcq_generation_prompt.txt", help="Path to prompt template")
    parser.add_argument("--model", default="gpt-5-mini", help="OpenAI model to use")
    parser.add_argument("--batch-size", type=int, default=5, help="Questions per API call")
    parser.add_argument("--ensure-coverage", action="store_true", default=True, help="Rotate through chunks to ensure coverage")
    parser.add_argument("--max-chunk-length", type=int, default=8000, help="Max characters per chunk (token optimization)")
    
    args = parser.parse_args()
    
    # Load API key from environment
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("Error: OPENAI_API_KEY not set in environment", file=sys.stderr)
        sys.exit(1)
    
    # Load prompt template
    try:
        prompt_template = load_prompt_template(args.prompt_template)
    except Exception as e:
        print(f"Error loading prompt template: {e}", file=sys.stderr)
        sys.exit(1)
    
    # Load input text
    input_path = Path(args.input)
    if input_path.is_file():
        text_chunks = [input_path.read_text(encoding='utf-8')]
    elif input_path.is_dir():
        # Load all chunk files
        chunk_files = sorted(input_path.glob("chunk_*.txt"))
        text_chunks = [f.read_text(encoding='utf-8') for f in chunk_files]
    else:
        print(f"Error: Input path not found: {input_path}", file=sys.stderr)
        sys.exit(1)
    
    # Generate questions
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    try:
        questions = generate_questions_batch(
            text_chunks,
            args.count,
            prompt_template,
            api_key,
            args.model,
            args.batch_size,
            args.ensure_coverage,
            args.max_chunk_length
        )
        
        # Save questions
        output_file = output_dir / "generated_questions.json"
        # Calculate total token usage from metadata
        total_tokens = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        for q in questions:
            meta = q.get("generation_metadata", {})
            token_usage = meta.get("token_usage", {})
            if token_usage:
                total_tokens["prompt_tokens"] += token_usage.get("prompt_tokens", 0)
                total_tokens["completion_tokens"] += token_usage.get("completion_tokens", 0)
                total_tokens["total_tokens"] += token_usage.get("total_tokens", 0)
        
        output_file.write_text(json.dumps({
            "questions": questions,
            "total_generated": len(questions),
            "token_usage": total_tokens,
            "timestamp": datetime.now().isoformat()
        }, indent=2, ensure_ascii=False), encoding='utf-8')
        
        print(f"\nGenerated {len(questions)} questions")
        print(f"Saved to: {output_file}")
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

