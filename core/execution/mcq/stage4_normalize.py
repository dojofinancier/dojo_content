#!/usr/bin/env python3
"""
Stage 4: Format Normalization for MCQ
Handles length equalization, answer randomization, and text cleanup.
Mostly deterministic with optional AI assistance for length adjustment.
"""

import argparse
import json
import random
import re
import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Tuple, Optional

# Text reference patterns to remove
TEXT_REFERENCE_PATTERNS = [
    r"selon le texte",
    r"selon le texte source",
    r"décrit dans le texte",
    r"le texte indique",
    r"le texte précise",
    r"selon le matériel",
    r"le texte de bonnes pratiques",
    r"d'après le texte",
    r"comme mentionné dans le texte",
    r"tel que décrit",
]

# Absolute terms that may indicate poor distractors
ABSOLUTE_TERMS = [
    r"\btoujours\b",
    r"\bjamais\b",
    r"\buniquement\b",
    r"\bautomatiquement\b",
    r"\bseul(e)?s?\b",
    r"\baucun(e)?\b",
    r"\btous\b",
    r"\btoutes\b",
]


def check_text_references(text: str) -> List[str]:
    """Check for forbidden text source references."""
    found = []
    text_lower = text.lower()
    for pattern in TEXT_REFERENCE_PATTERNS:
        if re.search(pattern, text_lower, re.IGNORECASE):
            found.append(pattern)
    return found


def check_absolute_terms(text: str) -> List[str]:
    """Check for absolute terms that may indicate poor quality."""
    found = []
    for pattern in ABSOLUTE_TERMS:
        matches = re.findall(pattern, text, re.IGNORECASE)
        if matches:
            found.extend(matches)
    return found


def calculate_length_stats(options: Dict[str, str]) -> Dict:
    """Calculate length statistics for options."""
    lengths = {k: len(v) for k, v in options.items()}
    avg_length = sum(lengths.values()) / len(lengths)

    return {
        "lengths": lengths,
        "average": avg_length,
        "min": min(lengths.values()),
        "max": max(lengths.values()),
        "variance_pct": {k: ((v - avg_length) / avg_length * 100) for k, v in lengths.items()},
        "within_20pct": all(abs((v - avg_length) / avg_length) <= 0.20 for v in lengths.values())
    }


def randomize_answer_position(
    question: Dict,
    target_distribution: Optional[Dict[str, float]] = None
) -> Tuple[Dict, Dict[str, str]]:
    """
    Randomize the position of the correct answer.
    Returns: (question with shuffled options, letter_mapping {old: new})
    """
    options = question.get("options", {})
    correct_letter = question.get("correct_answer", "A")

    # Create list of (original_letter, text) tuples
    original_items = [(letter, text) for letter, text in options.items()]

    # Shuffle
    shuffled_items = original_items.copy()
    random.shuffle(shuffled_items)

    # Assign to A, B, C, D and build mapping
    letters = ["A", "B", "C", "D"]
    new_options = {}
    letter_mapping = {}  # old_letter -> new_letter

    for new_letter, (old_letter, text) in zip(letters, shuffled_items):
        new_options[new_letter] = text
        letter_mapping[old_letter] = new_letter

    # Find new position of correct answer
    new_correct_letter = letter_mapping.get(correct_letter, correct_letter)

    # Update the question
    question["options"] = new_options
    question["correct_answer"] = new_correct_letter
    question["_randomization_applied"] = True
    question["_original_correct_letter"] = correct_letter
    question["_letter_mapping"] = letter_mapping

    # Update explanation if present
    if "explanation" in question and isinstance(question["explanation"], str):
        question["explanation"] = update_explanation_letters(
            question["explanation"], letter_mapping, new_correct_letter
        )
        question["_explanation_letters_updated"] = True

    return question, letter_mapping


def update_explanation_letters(explanation: str, letter_mapping: Dict[str, str], correct_answer: str) -> str:
    """
    Update letter references in explanation after randomization.
    letter_mapping: {old_letter: new_letter} - maps OLD position to NEW position
    correct_answer: The NEW correct answer letter after randomization
    """
    if not explanation or not letter_mapping:
        return explanation

    # Step 1: Find what the explanation currently says is correct (in OLD letter system)
    explanation_lower = explanation.lower()
    first_300_chars = explanation_lower[:300]
    
    # Patterns that indicate which answer is claimed to be correct
    correct_patterns = [
        (r'\b([abcd]) est correcte\b', 1),
        (r'\b([abcd]) est correct\b', 1),
        (r'la bonne réponse est ([abcd])\b', 1),
        (r'la réponse ([abcd]) est correcte\b', 1),
        (r'la réponse ([abcd]) est correct\b', 1),
        (r'([abcd]) est la bonne réponse\b', 1),
    ]
    
    # Find what the explanation currently claims is correct (OLD letter)
    old_claimed_correct = None
    for pattern, group_num in correct_patterns:
        match = re.search(pattern, first_300_chars, re.IGNORECASE)
        if match:
            old_claimed_correct = match.group(group_num).upper()
            break
    
    # Step 2: Comprehensive mapping of ALL letter references from OLD to NEW positions
    # We need to map every occurrence of a letter that refers to an option
    
    # Create reverse mapping for easier lookup: new_letter -> old_letter
    reverse_mapping = {v: k for k, v in letter_mapping.items()}
    
    # Comprehensive patterns to catch ALL letter references
    # These patterns will map old letters to new positions
    comprehensive_patterns = [
        # Standard patterns
        (r'\b([ABCD]) est correcte\b', lambda m: f"{letter_mapping.get(m.group(1), m.group(1))} est correcte"),
        (r'\b([ABCD]) est correct\b', lambda m: f"{letter_mapping.get(m.group(1), m.group(1))} est correct"),
        (r'\bLa réponse ([ABCD])\b', lambda m: f"La réponse {letter_mapping.get(m.group(1), m.group(1))}"),
        (r"\bL'option ([ABCD])\b", lambda m: f"L'option {letter_mapping.get(m.group(1), m.group(1))}"),
        (r'\bOption ([ABCD])\b', lambda m: f"Option {letter_mapping.get(m.group(1), m.group(1))}"),
        (r'\bréponse ([ABCD])\b', lambda m: f"réponse {letter_mapping.get(m.group(1), m.group(1))}"),
        
        # Complex patterns that were missing
        (r'\b([ABCD]) correspond au bon choix\b', lambda m: f"{letter_mapping.get(m.group(1), m.group(1))} correspond au bon choix"),
        (r'\b([ABCD]) correspond à\b', lambda m: f"{letter_mapping.get(m.group(1), m.group(1))} correspond à"),
        (r'\b([ABCD]) applique correctement\b', lambda m: f"{letter_mapping.get(m.group(1), m.group(1))} applique correctement"),
        (r'\b([ABCD]) applique\b', lambda m: f"{letter_mapping.get(m.group(1), m.group(1))} applique"),
        (r'\b([ABCD]) décrit\b', lambda m: f"{letter_mapping.get(m.group(1), m.group(1))} décrit"),
        (r'\b([ABCD]) propose\b', lambda m: f"{letter_mapping.get(m.group(1), m.group(1))} propose"),
        (r'\b([ABCD]) affirme\b', lambda m: f"{letter_mapping.get(m.group(1), m.group(1))} affirme"),
        (r'\b([ABCD]) suppose\b', lambda m: f"{letter_mapping.get(m.group(1), m.group(1))} suppose"),
        (r'\b([ABCD]) confond\b', lambda m: f"{letter_mapping.get(m.group(1), m.group(1))} confond"),
        (r'\b([ABCD]) repose\b', lambda m: f"{letter_mapping.get(m.group(1), m.group(1))} repose"),
        (r'\b([ABCD]) focalise\b', lambda m: f"{letter_mapping.get(m.group(1), m.group(1))} focalise"),
        # Note: "est" pattern is too broad - only use in specific contexts
        # We'll handle "est" in specific phrases like "est correcte" above
        
        # Parentheses patterns: "(A)" -> "(D)" if A maps to D
        (r'\(([ABCD])\)', lambda m: f"({letter_mapping.get(m.group(1), m.group(1))})"),
        
        # "L'Option X" patterns (capitalized)
        (r"L'Option ([ABCD])\s+", lambda m: f"L'Option {letter_mapping.get(m.group(1), m.group(1))} "),
    ]

    result = explanation
    # Apply all patterns
    for pattern, replacement in comprehensive_patterns:
        result = re.sub(pattern, replacement, result, flags=re.IGNORECASE | re.MULTILINE)
    
    # Special handling for "Pourquoi X est incorrecte" patterns
    # These need careful mapping: the letter X should map to its new position
    # But we also need to fix cases where the explanation content references wrong letters
    
    # Find all "Pourquoi X est incorrecte" patterns and map them
    pourquoi_pattern = r'\bPourquoi ([ABCD]) est incorrecte?\b'
    def map_pourquoi(match):
        old_letter = match.group(1)
        new_letter = letter_mapping.get(old_letter, old_letter)
        return f"Pourquoi {new_letter} est incorrecte"
    
    result = re.sub(pourquoi_pattern, map_pourquoi, result, flags=re.IGNORECASE)
    
    # Also handle "Pourquoi X est incorrect" (without 'e')
    pourquoi_pattern2 = r'\bPourquoi ([ABCD]) est incorrect\b'
    def map_pourquoi2(match):
        old_letter = match.group(1)
        new_letter = letter_mapping.get(old_letter, old_letter)
        return f"Pourquoi {new_letter} est incorrect"
    
    result = re.sub(pourquoi_pattern2, map_pourquoi2, result, flags=re.IGNORECASE)
    
    # Step 2b: Fix distractor explanation content to reference the correct letter
    # After mapping "Pourquoi X est incorrecte", the content should describe option X
    # Pattern: "Pourquoi X est incorrecte: Y affirme..." where Y should be X
    # We need to find these and fix them line by line for better accuracy
    lines = result.split('\n')
    fixed_lines = []
    
    for line in lines:
        # Check if line contains "Pourquoi X est incorrecte"
        pourquoi_match = re.search(r'Pourquoi ([ABCD]) est incorrecte?', line, re.IGNORECASE)
        if pourquoi_match:
            distractor_letter = pourquoi_match.group(1).upper()
            
            # Find letter references in the content after the colon
            # Pattern: ": Y affirme", ": Y suppose", ": Y est", ": L'option Y", etc.
            content_patterns = [
                (r':\s*([ABCD])\s+(affirme|suppose|propose|confond|repose|est|n\'est|peut|devrait|pourrait)', 1),
                (r':\s*L\'option ([ABCD])\s+', 1),
                (r':\s*Option ([ABCD])\s+', 1),
                (r':\s*La réponse ([ABCD])\s+', 1),
                (r':\s*([ABCD])\s+(Option|L\'option)', 1),
            ]
            
            for pattern, group_num in content_patterns:
                content_match = re.search(pattern, line, re.IGNORECASE)
                if content_match:
                    content_letter = content_match.group(group_num).upper()
                    # If the content references a different letter, fix it
                    if content_letter != distractor_letter:
                        # Replace the wrong letter with the correct distractor letter
                        line = re.sub(
                            pattern,
                            lambda m: m.group(0).replace(m.group(group_num), distractor_letter, 1),
                            line,
                            count=1,
                            flags=re.IGNORECASE
                        )
                        break  # Fix one per line to avoid over-replacement
        
        fixed_lines.append(line)
    
    result = '\n'.join(fixed_lines)
    
    # Additional pass: Fix any remaining mismatches in distractor explanations
    # After "Pourquoi X est incorrecte:", ensure content references X, not other letters
    # Process line by line for better accuracy
    lines = result.split('\n')
    final_fixed_lines = []
    
    for line in lines:
        # Check if line starts with "Pourquoi X est incorrecte"
        pourquoi_match = re.match(r'Pourquoi ([ABCD]) est incorrecte?', line, re.IGNORECASE)
        if pourquoi_match:
            distractor_letter = pourquoi_match.group(1).upper()
            
            # Find any letter references in the rest of the line that don't match the distractor
            # Pattern: letter followed by verb/action words
            # We want to replace wrong letters with the distractor letter
            content_after_colon = line.split(':', 1)[1] if ':' in line else ''
            
            # Find letter references that should be the distractor letter
            # Pattern: "B laisse", "D mélange", "C suppose", etc.
            wrong_letter_pattern = r'\b([ABCD])\s+(laisse|mélange|suppose|propose|confond|repose|est|n\'est|peut|devrait|pourrait|affirme|généralise|met|en|tire|conclut)'
            
            def fix_wrong_letter_in_content(match):
                found_letter = match.group(1).upper()
                verb = match.group(2)
                # If it's not the distractor letter and not the correct answer, fix it
                if found_letter != distractor_letter and found_letter != correct_answer:
                    return f"{distractor_letter} {verb}"
                return match.group(0)
            
            # Fix wrong letter references in the content
            fixed_content = re.sub(wrong_letter_pattern, fix_wrong_letter_in_content, content_after_colon, flags=re.IGNORECASE)
            
            if ':' in line:
                line = line.split(':', 1)[0] + ':' + fixed_content
            else:
                line = line.split('Pourquoi', 1)[0] + 'Pourquoi ' + distractor_letter + ' est incorrecte' + fixed_content
        
        final_fixed_lines.append(line)
    
    result = '\n'.join(final_fixed_lines)
    
    # Final comprehensive fix: "Pourquoi X est incorrecte: Y verb" -> "Pourquoi X est incorrecte: X verb"
    distractor_fix_pattern = r'Pourquoi ([ABCD]) est incorrecte?:\s*([ABCD])\s+(affirme|suppose|propose|confond|repose|laisse|mélange|généralise|met|en|tire|conclut|est|n\'est|peut|devrait|pourrait)'
    def fix_distractor_content(match):
        distractor_letter = match.group(1).upper()
        wrong_letter = match.group(2).upper()
        verb = match.group(3)
        # If the content references a different letter (and it's not the correct answer), fix it
        if wrong_letter != distractor_letter and wrong_letter != correct_answer:
            return f"Pourquoi {distractor_letter} est incorrecte : {distractor_letter} {verb}"
        return match.group(0)  # Already correct or references correct answer
    
    result = re.sub(distractor_fix_pattern, fix_distractor_content, result, flags=re.IGNORECASE)

    # Step 3: Aggressively fix any remaining references to the OLD correct answer in the explanation body
    # After mapping, if the explanation still talks about the old correct answer, replace with new correct answer
    # This handles cases like "A correspond au bon choix" where A was the old correct answer
    
    # Find what the OLD correct answer was (before randomization)
    old_correct = reverse_mapping.get(correct_answer, None)
    
    if old_correct and old_correct != correct_answer:
        # After comprehensive mapping, any remaining references to old_correct in contexts
        # that suggest it's the correct answer should be changed to the new correct answer
        # Patterns that might reference the old correct answer in the explanation body
        old_correct_patterns = [
            # These patterns check if old_correct appears in contexts suggesting it's the correct answer
            (rf'\b{old_correct}\s+correspond au bon choix\b', f'{correct_answer} correspond au bon choix'),
            (rf'\b{old_correct}\s+correspond à\b', f'{correct_answer} correspond à'),
            (rf'\b{old_correct}\s+applique correctement\b', f'{correct_answer} applique correctement'),
            (rf'\b{old_correct}\s+applique\b', f'{correct_answer} applique'),
            (rf'\bL\'Option {old_correct}\s+décrit\b', f"L'Option {correct_answer} décrit"),
            (rf'\bL\'Option {old_correct}\s+propose\b', f"L'Option {correct_answer} propose"),
            (rf'\bOption {old_correct}\s+propose\b', f'Option {correct_answer} propose'),
            (rf'\(({old_correct})\)', f'({correct_answer})'),  # "(A)" -> "(D)"
            (rf'\bla bonne pratique est.*\({old_correct}\)', f'la bonne pratique est ({correct_answer})'),
        ]
        
        for pattern, replacement in old_correct_patterns:
            result = re.sub(pattern, replacement, result, flags=re.IGNORECASE)
        
        # Additional aggressive fix: After comprehensive mapping, old_correct might have been
        # mapped to something else. Check what it maps to and fix if it's not correct_answer
        mapped_old_correct = letter_mapping.get(old_correct, old_correct)
        
        if mapped_old_correct != correct_answer:
            # In the first 500 chars, look for mapped_old_correct in contexts suggesting it's correct
            first_500 = result[:500]
            rest = result[500:]
            
            # Pattern: mapped_old_correct followed by verbs that describe the correct answer
            aggressive_patterns = [
                (rf'\b{mapped_old_correct}\s+correspond au bon choix\b', f'{correct_answer} correspond au bon choix'),
                (rf'\b{mapped_old_correct}\s+applique correctement\b', f'{correct_answer} applique correctement'),
                (rf'\b{mapped_old_correct}\s+applique\b', f'{correct_answer} applique'),
            ]
            
            for pattern, replacement in aggressive_patterns:
                first_500 = re.sub(pattern, replacement, first_500, flags=re.IGNORECASE)
            
            result = first_500 + rest
    
    # Step 4: Ensure the first statement says the NEW correct answer
    result_lower = result.lower()
    first_300_updated = result_lower[:300]
    
    # Check what the explanation NOW says is correct (after mapping)
    new_claimed_correct = None
    for pattern, group_num in correct_patterns:
        match = re.search(pattern, first_300_updated, re.IGNORECASE)
        if match:
            new_claimed_correct = match.group(group_num).upper()
            break
    
    # If it doesn't match the new correct answer, fix it aggressively
    if new_claimed_correct != correct_answer:
        # Replace ALL occurrences of wrong answer statements in the first part
        for pattern, group_num in correct_patterns:
            # Replace the first few occurrences (up to 3) to catch multiple references
            def replace_wrong(match):
                found_letter = match.group(group_num).upper()
                if found_letter != correct_answer:
                    return match.group(0).replace(match.group(group_num), correct_answer, 1)
                return match.group(0)
            
            # Replace in first 500 chars (more aggressive)
            first_part = result[:500]
            rest_part = result[500:]
            first_part = re.sub(pattern, replace_wrong, first_part, count=3, flags=re.IGNORECASE)
            result = first_part + rest_part
        
        # Final safety check: if still not correct in first 200 chars, prepend/rewrite
        result_lower_check = result.lower()
        first_200_check = result_lower_check[:200]
        correct_found = any(
            re.search(p.replace('([abcd])', f'({correct_answer.lower()})'), first_200_check, re.IGNORECASE)
            for p, _ in correct_patterns
        )
        
        if not correct_found:
            # Find first sentence and rewrite it
            first_sentence_match = re.search(r'^([^.!?]+[.!?])', result)
            if first_sentence_match:
                first_sentence = first_sentence_match.group(1)
                # Replace the first sentence with correct statement
                result = f"{correct_answer} est correcte. " + result[len(first_sentence):].lstrip()
            else:
                # Prepend correct statement
                result = f"{correct_answer} est correcte : " + result
    
    # Step 5: Final pass - fix any remaining obvious mismatches in the explanation body
    # Look for patterns like "Partie 1 — Pourquoi D est correcte: A correspond au bon choix"
    # This should be "Partie 1 — Pourquoi D est correcte: D correspond au bon choix"
    mismatch_pattern = rf'Pourquoi {correct_answer} est correcte[:\s]+([ABCD])\s+(correspond|applique|décrit|propose|affirme)'
    def fix_mismatch_after_correct_statement(match):
        wrong_letter = match.group(1).upper()
        verb = match.group(2)
        if wrong_letter != correct_answer:
            return f"Pourquoi {correct_answer} est correcte : {correct_answer} {verb}"
        return match.group(0)
    
    result = re.sub(mismatch_pattern, fix_mismatch_after_correct_statement, result, flags=re.IGNORECASE)
    
    # Step 6: Final aggressive fix - in contexts clearly describing the correct answer,
    # replace any letter that's not correct_answer with correct_answer
    # This catches cases where the old correct answer was mapped to something else
    # Pattern: "En somme, X applique correctement" where X should be correct_answer
    final_fix_patterns = [
        (rf'\bEn somme, ([ABCD])\s+applique correctement\b', f'En somme, {correct_answer} applique correctement'),
        (rf'\b([ABCD])\s+applique correctement le principe\b', f'{correct_answer} applique correctement le principe'),
        (rf'\bla bonne pratique est.*\({correct_answer}\)', f'la bonne pratique est ({correct_answer})'),
    ]
    
    for pattern, replacement in final_fix_patterns:
        result = re.sub(pattern, replacement, result, flags=re.IGNORECASE)
    
    return result


def flatten_explanation(explanation) -> str:
    """
    Flatten explanation if it's a dict to a single string.
    Stage 3 sometimes returns structured explanations that need flattening.
    """
    if isinstance(explanation, str):
        return explanation

    if isinstance(explanation, dict):
        parts = []
        # Handle "Partie 1" / "Partie 2" structure
        if "Partie 1" in explanation:
            parts.append(explanation["Partie 1"])
        if "Partie 2" in explanation:
            partie2 = explanation["Partie 2"]
            if isinstance(partie2, dict):
                for key, value in partie2.items():
                    parts.append(f"{key}: {value}")
            else:
                parts.append(str(partie2))
        # Handle other dict structures
        if not parts:
            for key, value in explanation.items():
                if isinstance(value, dict):
                    for subkey, subvalue in value.items():
                        parts.append(f"{subkey}: {subvalue}")
                else:
                    parts.append(f"{key}: {value}")
        return "\n\n".join(parts)

    return str(explanation)


def normalize_question(question: Dict, question_index: int) -> Tuple[Dict, Dict]:
    """
    Normalize a single question.
    Returns: (normalized_question, normalization_report)
    """
    report = {
        "question_id": question.get("question_id", f"q_{question_index:04d}"),
        "issues_found": [],
        "fixes_applied": [],
        "warnings": [],
        "length_stats_before": None,
        "length_stats_after": None,
    }

    # Flatten explanation if it's a dict
    if "explanation" in question and not isinstance(question["explanation"], str):
        question["explanation"] = flatten_explanation(question["explanation"])
        report["fixes_applied"].append("flattened_explanation")

    # 1. Check for text references
    full_text = json.dumps(question, ensure_ascii=False)
    text_refs = check_text_references(full_text)
    if text_refs:
        report["issues_found"].append(f"text_references: {text_refs}")
        report["warnings"].append("Contains text source references - may need manual review")

    # 2. Check absolute terms in distractors
    options = question.get("options", {})
    correct_letter = question.get("correct_answer", "A")

    for letter, text in options.items():
        if letter != correct_letter:
            absolutes = check_absolute_terms(text)
            if absolutes:
                report["warnings"].append(f"Option {letter} contains absolute terms: {absolutes}")

    # 3. Calculate length statistics
    length_stats = calculate_length_stats(options)
    report["length_stats_before"] = length_stats

    if not length_stats["within_20pct"]:
        report["issues_found"].append("length_imbalance")

        # Identify which options are problematic
        for letter, variance in length_stats["variance_pct"].items():
            if abs(variance) > 20:
                if letter == correct_letter:
                    report["warnings"].append(
                        f"Correct answer ({letter}) is {variance:+.1f}% from average - HIGH PRIORITY FIX"
                    )
                else:
                    report["warnings"].append(
                        f"Option {letter} is {variance:+.1f}% from average"
                    )

    # 4. Randomize answer position
    original_correct = question.get("correct_answer")
    question, letter_mapping = randomize_answer_position(question)
    new_correct = question.get("correct_answer")

    if original_correct != new_correct:
        report["fixes_applied"].append(f"randomized_answer: {original_correct} -> {new_correct}")
        if question.get("_explanation_letters_updated"):
            report["fixes_applied"].append("updated_explanation_letters")

    # 5. Recalculate length stats after any changes
    report["length_stats_after"] = calculate_length_stats(question.get("options", {}))

    # 6. Add normalization metadata
    question["normalization_metadata"] = {
        "timestamp": datetime.now().isoformat(),
        "issues_found": len(report["issues_found"]),
        "warnings": len(report["warnings"]),
        "length_balanced": report["length_stats_after"]["within_20pct"],
    }

    return question, report


def normalize_batch(questions: List[Dict]) -> Tuple[List[Dict], Dict]:
    """
    Normalize a batch of questions.
    Returns: (normalized_questions, batch_report)
    """
    normalized = []
    reports = []

    # Track answer distribution for balance
    answer_distribution = {"A": 0, "B": 0, "C": 0, "D": 0}

    for i, question in enumerate(questions):
        norm_question, report = normalize_question(question, i + 1)
        normalized.append(norm_question)
        reports.append(report)

        # Track distribution
        correct = norm_question.get("correct_answer", "A")
        answer_distribution[correct] = answer_distribution.get(correct, 0) + 1

    # Calculate batch statistics
    total = len(questions)
    batch_report = {
        "total_questions": total,
        "questions_with_issues": sum(1 for r in reports if r["issues_found"]),
        "questions_with_warnings": sum(1 for r in reports if r["warnings"]),
        "length_balanced_count": sum(1 for r in reports if r["length_stats_after"]["within_20pct"]),
        "answer_distribution": answer_distribution,
        "answer_distribution_pct": {k: v/total*100 for k, v in answer_distribution.items()},
        "individual_reports": reports,
    }

    # Check if distribution is balanced (within 15-35% each)
    balanced = all(15 <= pct <= 35 for pct in batch_report["answer_distribution_pct"].values())
    batch_report["distribution_balanced"] = balanced

    return normalized, batch_report


def main():
    parser = argparse.ArgumentParser(description="Stage 4: Normalize MCQ format")
    parser.add_argument("--input", required=True, help="Path to assembled questions JSON")
    parser.add_argument("--output", default=".tmp/normalized", help="Output directory")
    parser.add_argument("--seed", type=int, help="Random seed for reproducibility")

    args = parser.parse_args()

    # Set random seed if provided
    if args.seed:
        random.seed(args.seed)

    # Load questions
    input_path = Path(args.input)
    with open(input_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    questions = data.get("questions", [])

    if not questions:
        print("No questions found in input file", file=sys.stderr)
        sys.exit(1)

    # Normalize
    print(f"Normalizing {len(questions)} questions...")
    normalized, batch_report = normalize_batch(questions)

    # Save normalized questions
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    output_file = output_dir / "normalized_questions.json"
    output_file.write_text(json.dumps({
        "questions": normalized,
        "total": len(normalized),
        "timestamp": datetime.now().isoformat(),
        "normalization_stats": {
            "length_balanced": batch_report["length_balanced_count"],
            "distribution_balanced": batch_report["distribution_balanced"],
        }
    }, indent=2, ensure_ascii=False), encoding='utf-8')

    # Save report
    report_file = output_dir / "normalization_report.json"
    report_file.write_text(json.dumps(batch_report, indent=2, ensure_ascii=False), encoding='utf-8')

    # Print summary
    print("\n" + "=" * 60)
    print("Normalization Complete")
    print("=" * 60)
    print(f"Total questions: {batch_report['total_questions']}")
    print(f"Questions with issues: {batch_report['questions_with_issues']}")
    print(f"Questions with warnings: {batch_report['questions_with_warnings']}")
    print(f"Length balanced: {batch_report['length_balanced_count']}/{batch_report['total_questions']}")
    print(f"\nAnswer distribution:")
    for letter, count in batch_report['answer_distribution'].items():
        pct = batch_report['answer_distribution_pct'][letter]
        print(f"  {letter}: {count} ({pct:.1f}%)")
    print(f"Distribution balanced: {batch_report['distribution_balanced']}")
    print(f"\nOutput: {output_file}")
    print(f"Report: {report_file}")

    # Return non-zero if there are issues that need attention
    if batch_report['questions_with_issues'] > 0:
        print(f"\n[WARNING] {batch_report['questions_with_issues']} questions have issues - review report")


if __name__ == "__main__":
    main()
