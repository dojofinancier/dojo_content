#!/usr/bin/env python3
"""
Regenerate rejected questions with improvements based on rejection feedback.
Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import os
import random
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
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

# Import comprehensive explanation mapping function
# Add execution directory to path to allow importing stage4_normalize
_execution_dir = Path(__file__).parent
if str(_execution_dir) not in sys.path:
    sys.path.insert(0, str(_execution_dir))

try:
    from stage4_normalize import update_explanation_letters
except ImportError:
    # If import fails, define a fallback (shouldn't happen in normal usage)
    def update_explanation_letters(explanation: str, letter_mapping: Dict[str, str], correct_answer: str) -> str:
        """Fallback simple mapping if import fails."""
        if not explanation or not letter_mapping:
            return explanation
        result = explanation
        for old_letter, new_letter in letter_mapping.items():
            patterns = [
                (f"{old_letter} est correcte", f"{new_letter} est correcte"),
                (f"{old_letter} est correct", f"{new_letter} est correct"),
                (f"La réponse {old_letter} est", f"La réponse {new_letter} est"),
                (f"L'option {old_letter} est", f"L'option {new_letter} est"),
                (f"Pourquoi {old_letter} est", f"Pourquoi {new_letter} est"),
            ]
            for old_pattern, new_pattern in patterns:
                result = re.sub(rf'\b{re.escape(old_pattern)}\b', new_pattern, result, flags=re.IGNORECASE)
        return result


def load_prompt_template(template_path: str) -> str:
    """Load prompt template from file."""
    template_file = Path(template_path)
    if not template_file.exists():
        raise FileNotFoundError(f"Prompt template not found: {template_path}")
    return template_file.read_text(encoding='utf-8')


def get_relevant_text(question: dict, all_chunks: List[str], max_length: int = 12000) -> str:
    """
    Get relevant text for regeneration - use chunk from original question if available,
    otherwise use truncated full text.
    """
    # Try to get chunk index from original question metadata
    gen_meta = question.get("generation_metadata", {})
    chunk_idx = gen_meta.get("chunk_index")
    
    if chunk_idx is not None and 0 <= chunk_idx < len(all_chunks):
        # Use the specific chunk that was used for original generation
        relevant_text = all_chunks[chunk_idx]
        # Include adjacent chunks for context if available
        if chunk_idx > 0:
            relevant_text = all_chunks[chunk_idx - 1] + "\n\n---\n\n" + relevant_text
        if chunk_idx < len(all_chunks) - 1:
            relevant_text = relevant_text + "\n\n---\n\n" + all_chunks[chunk_idx + 1]
    else:
        # Fallback: use full text but truncate if too long
        relevant_text = "\n\n---\n\n".join(all_chunks)
    
    # Truncate if still too long (token optimization)
    if len(relevant_text) > max_length:
        relevant_text = relevant_text[:max_length] + "\n\n[... texte tronqué pour optimisation ...]"
    
    return relevant_text


def regenerate_question_with_feedback(
    question: dict,
    rejection_feedback: str,
    scores: dict,
    all_chunks: List[str],
    prompt_template: str,
    api_key: str,
    model: str = "gpt-5-mini"
) -> dict:
    """
    Regenerate a question with specific feedback on what to improve.
    """
    client = OpenAI(api_key=api_key)
    
    # Extract key issues from feedback
    issues = []
    if scores.get("distractor_quality", 1.0) < 0.7:
        issues.append("Améliorer la qualité des distracteurs - ils doivent être plus plausibles et refléter des erreurs courantes des candidats")
    if scores.get("difficulty_calibration", 1.0) < 0.7:
        issues.append("Augmenter la difficulté - nécessiter plus de jugement/application, moins de simple mémorisation")
    if scores.get("cognitive_skill", 1.0) < 0.7:
        issues.append("Tester l'application/analyse plutôt que la simple définition")
    if scores.get("anti_pattern_detection", 1.0) < 1.0:
        issues.append("Corriger les anti-modèles détectés (ex: changer la position de la bonne réponse si elle est toujours A)")
    
    # Get relevant text (optimized - only relevant chunks)
    relevant_text = get_relevant_text(question, all_chunks)
    
    # Build enhanced prompt
    issues_text = "\n".join(f"- {issue}" for issue in issues) if issues else "- Améliorer la qualité globale"
    
    enhanced_prompt = f"""{prompt_template}

**RÉGÉNÉRATION D'UNE QUESTION REJETÉE**

La question suivante a été rejetée lors de la validation. Veuillez la régénérer en corrigeant les problèmes identifiés.

**Question originale:**
{question.get('question', '')}

**Options originales:**
A: {question.get('options', {}).get('A', '')}
B: {question.get('options', {}).get('B', '')}
C: {question.get('options', {}).get('C', '')}
D: {question.get('options', {}).get('D', '')}

**Bonne réponse originale:** {question.get('correct_answer', 'A')}

**Problèmes identifiés:**
{issues_text}

**Feedback détaillé:**
{rejection_feedback[:500]}...

**Instructions pour la régénération (CRITIQUE - Suivez TOUS ces points):**

1. **Anti-modèles (OBLIGATOIRE):**
   - ✅ Vérifiez que toutes les options ont une longueur similaire (±20% de variation)
   - ✅ La bonne réponse ne doit PAS être 2-3x plus longue que les autres
   - ✅ L'explication DOIT correspondre exactement à la bonne réponse dans "correct_answer"
   - ✅ Évitez les placeholders génériques ("cette option ne correspond pas")
   - ✅ Fournissez des explications spécifiques pour chaque distracteur

2. **Difficulté/Cognitif (OBLIGATOIRE):**
   - ✅ Incluez TOUJOURS un scénario client ou situation professionnelle (conseiller, KYC, convenance)
   - ✅ Requérez un raisonnement en plusieurs étapes (analyse → évaluation → recommandation)
   - ✅ Testez le jugement professionnel, pas seulement la mémorisation
   - ✅ Ajoutez des informations incomplètes ou incertaines (comme dans la vraie vie)

3. **Réalisme du scénario (OBLIGATOIRE):**
   - ✅ Utilisez des contraintes réalistes (timelines, montants, réglementations)
   - ✅ Cadrez comme une décision de conseiller professionnel
   - ✅ Incluez des priorités conflictuelles (fiscalité vs liquidité, risque vs rendement)

4. **Qualité des distracteurs (OBLIGATOIRE):**
   - ✅ Chaque distracteur doit être factuellement correct dans un autre contexte
   - ✅ Basez-les sur des confusions courantes (REER vs CELI, provincial vs fédéral)
   - ✅ Évitez les absolus ("toujours", "jamais") qui rendent les distracteurs trop évidents
   - ✅ Évitez les distracteurs évidemment faux ou absurdes

5. **Corrections spécifiques:**
   - Gardez le concept principal de la question si possible
   - Corrigez les problèmes spécifiques mentionnés dans le feedback
   - Si la bonne réponse était toujours "A", changez-la pour B, C ou D (randomisez)
   - Si la question était trop facile/définitionnelle, ajoutez des conditions, compromis ou raisonnement multi-étapes

6. **CRITIQUE - Auto-suffisance:**
   - ❌ Supprimez TOUTES les références au texte source ("selon le texte", "décrit dans le texte", etc.)
   - ✅ Rendez la question auto-suffisante - incluez toutes les informations nécessaires directement dans la question ou les options
   - ✅ Si une règle est nécessaire, incluez-la dans la question

7. **CRITIQUE - Correspondance explication/réponse:**
   - L'explication DOIT commencer par indiquer que la bonne réponse (dans le champ "correct_answer") est correcte
   - Par exemple, si correct_answer = "B", l'explication doit commencer par "B est correcte" ou "La réponse B est correcte"
   - VÉRIFIEZ que l'explication correspond exactement au champ "correct_answer" avant de finaliser
   - Vérifiez que les explications des distracteurs correspondent aux bonnes lettres (A, B, C, D)

8. Assurez-vous que la nouvelle version est de meilleure qualité et auto-suffisante

Générez UNE nouvelle version améliorée de cette question.
"""
    
    try:
        # gpt-5-mini only supports temperature=1 (default), so we omit it
        create_params = {
            "model": model,
            "messages": [
                {"role": "system", "content": "Vous êtes un expert dans la création de questions à choix multiples de haute qualité pour les examens de finance réglementaire canadienne. Toutes vos réponses doivent être en français."},
                {"role": "user", "content": enhanced_prompt.format(
                    text=relevant_text,
                    count=1,
                    total_needed=1,
                    already_generated=0,
                    previous_questions=""
                )}
            ],
            "response_format": {"type": "json_object"}
        }
        # Only add temperature for models that support it
        if not model.startswith("gpt-5-mini"):
            create_params["temperature"] = 0.8  # Slightly higher for more variation
        
        response = client.chat.completions.create(**create_params)
        
        result = json.loads(response.choices[0].message.content)
        questions = result.get("questions", [])
        
        if questions:
            new_question = questions[0]
            
            # Fix explanation if it doesn't match correct answer
            correct_answer = new_question.get("correct_answer", "A").upper()
            explanation = new_question.get("explanation", "")
            
            # Check if explanation mentions wrong answer first (more comprehensive patterns)
            # Common pattern: "B est correcte" but correct_answer is "A"
            explanation_lower = explanation.lower()
            first_300_chars = explanation_lower[:300]  # Check more characters
            
            # Find which answer the explanation claims is correct (check multiple patterns)
            claimed_correct = None
            patterns_to_find = [
                (f"{letter} est correcte", letter) for letter in ["a", "b", "c", "d"]
            ] + [
                (f"{letter} est correct", letter) for letter in ["a", "b", "c", "d"]
            ] + [
                (f"la bonne réponse est {letter}", letter) for letter in ["a", "b", "c", "d"]
            ] + [
                (f"la réponse {letter} est correcte", letter) for letter in ["a", "b", "c", "d"]
            ] + [
                (f"{letter} est la meilleure réponse", letter) for letter in ["a", "b", "c", "d"]
            ] + [
                (f"réponse {letter}", letter) for letter in ["a", "b", "c", "d"]
            ] + [
                (f"l'option {letter} est", letter) for letter in ["a", "b", "c", "d"]
            ]
            
            # Check all patterns and find the first match
            for pattern, letter in patterns_to_find:
                # Use word boundaries to avoid partial matches
                if re.search(rf'\b{re.escape(pattern)}\b', first_300_chars, re.IGNORECASE):
                    claimed_correct = letter.upper()
                    break
            
            # If explanation claims wrong answer, fix it comprehensively
            if claimed_correct and claimed_correct != correct_answer:
                # Replace all instances of wrong answer being called correct (case-insensitive, word boundaries)
                for pattern, letter in patterns_to_find:
                    if letter.upper() == claimed_correct:
                        # Replace with correct answer (case-insensitive)
                        replacement = pattern.replace(letter, correct_answer.lower())
                        # Use regex with word boundaries for precise replacement
                        explanation = re.sub(
                            rf'\b{re.escape(pattern)}\b',
                            replacement,
                            explanation,
                            flags=re.IGNORECASE
                        )
                
                # Also fix if explanation says correct answer is incorrect
                wrong_patterns = [
                    (f"{correct_answer} est incorrecte", f"{correct_answer} est correcte"),
                    (f"{correct_answer} est incorrect", f"{correct_answer} est correcte"),
                    (f"La réponse {correct_answer} est incorrecte", f"La réponse {correct_answer} est correcte"),
                    (f"L'option {correct_answer} est incorrecte", f"L'option {correct_answer} est correcte"),
                ]
                for wrong_pattern, correct_pattern in wrong_patterns:
                    if wrong_pattern.lower() in explanation_lower:
                        explanation = re.sub(
                            re.escape(wrong_pattern),
                            correct_pattern,
                            explanation,
                            flags=re.IGNORECASE
                        )
                
                # Ensure explanation starts with correct answer statement
                if not any(pattern in explanation_lower[:100] for pattern in [
                    f"{correct_answer.lower()} est correcte",
                    f"{correct_answer.lower()} est correct",
                    f"la bonne réponse est {correct_answer.lower()}",
                    f"la réponse {correct_answer.lower()} est correcte"
                ]):
                    # Prepend correct statement
                    explanation = f"{correct_answer} est correcte : " + explanation
                
                new_question["explanation"] = explanation
            
            # Final validation: ensure explanation matches correct_answer (re-check after fixes)
            explanation_lower_updated = explanation.lower()
            final_check = explanation_lower_updated[:300]
            final_claimed = None
            for pattern, letter in patterns_to_find:
                if re.search(rf'\b{re.escape(pattern)}\b', final_check, re.IGNORECASE):
                    final_claimed = letter.upper()
                    break
            
            if final_claimed and final_claimed != correct_answer:
                # Last resort: completely rewrite first part to match correct answer
                # Find first sentence/paragraph and replace it
                # Split by period, newline, or paragraph break
                parts = re.split(r'([.\n])', explanation, maxsplit=1)
                if len(parts) >= 3:
                    # Extract reasoning from first part if present
                    first_part = parts[0]
                    reasoning = ""
                    if ":" in first_part:
                        reasoning = first_part.split(":", 1)[-1].strip()
                    elif "car" in first_part.lower():
                        reasoning = first_part.split("car", 1)[-1].strip()
                    elif "car elle" in first_part.lower():
                        reasoning = first_part.split("car elle", 1)[-1].strip()
                    
                    if reasoning:
                        first_sentence = f"{correct_answer} est correcte : {reasoning}"
                    else:
                        first_sentence = f"{correct_answer} est correcte"
                    
                    explanation = first_sentence + "".join(parts[1:])
                else:
                    # If no clear break, prepend correct statement
                    explanation = f"{correct_answer} est correcte : " + explanation
                
                new_question["explanation"] = explanation
                
                # Final aggressive check - if still wrong, force replace at very start
                explanation_lower_final = explanation.lower()
                for letter in ["a", "b", "c", "d"]:
                    if letter.upper() != correct_answer:
                        # Check if this letter appears as "correct" in first 100 chars
                        if re.search(rf'\b{letter}\s+est\s+(correcte?|la\s+meilleure)', explanation_lower_final[:100], re.IGNORECASE):
                            # Force replace at start of explanation
                            explanation = re.sub(
                                rf'^[^\n]*?\b{letter.upper()}\s+est\s+(correcte?|la\s+meilleure\s+réponse)',
                                f"{correct_answer} est correcte",
                                explanation,
                                count=1,
                                flags=re.IGNORECASE | re.MULTILINE
                            )
                            break
                new_question["explanation"] = explanation
            
            # Remove all references to "texte", "texte source", etc.
            text_references = [
                "selon le texte",
                "selon le texte source",
                "décrit dans le texte",
                "le texte indique",
                "le texte précise",
                "selon le matériel",
                "mentionné dans le texte",
                "le texte mentionne",
                "le texte dit",
                "conforme au texte source",
                "conforme au texte",
                "d'après le texte"
            ]
            
            # Clean question
            question_text = new_question.get("question", "")
            for ref in text_references:
                question_text = question_text.replace(ref, "")
                question_text = question_text.replace(ref.capitalize(), "")
            new_question["question"] = question_text.strip()
            
            # Clean options
            options = new_question.get("options", {})
            for key, value in options.items():
                cleaned_value = value
                for ref in text_references:
                    cleaned_value = cleaned_value.replace(ref, "")
                    cleaned_value = cleaned_value.replace(ref.capitalize(), "")
                options[key] = cleaned_value.strip()
            new_question["options"] = options
            
            # Clean explanation
            for ref in text_references:
                explanation = explanation.replace(ref, "")
                explanation = explanation.replace(ref.capitalize(), "")
            new_question["explanation"] = explanation.strip()
            
            # Randomize correct answer position to avoid anti-patterns
            # NOTE: After randomization, explanation content may not perfectly match new positions
            # We'll fix obvious incoherences, but semantic mismatches may remain
            old_correct = new_question.get("correct_answer", "A").upper()
            new_correct = random.choice(["A", "B", "C", "D"])
            
            if new_correct != old_correct:
                options = new_question.get("options", {})
                correct_text = options.get(old_correct, "")
                
                # Get other options with their labels
                other_options = [(letter, options.get(letter, "")) for letter in ["A", "B", "C", "D"] if letter != old_correct]
                random.shuffle(other_options)
                
                # Create new options and mapping: old_letter -> new_letter
                new_options = {}
                option_mapping = {}
                other_idx = 0
                
                for letter in ["A", "B", "C", "D"]:
                    if letter == new_correct:
                        # Place correct answer at new position
                        new_options[letter] = correct_text
                        option_mapping[old_correct] = new_correct
                    else:
                        # Place shuffled other options
                        old_letter, old_text = other_options[other_idx]
                        new_options[letter] = old_text
                        option_mapping[old_letter] = letter
                        other_idx += 1
                
                new_question["options"] = new_options
                new_question["correct_answer"] = new_correct
                
                # CRITICAL: Update explanation to match new correct_answer and remap all option references
                # Use comprehensive mapping function from stage4_normalize
                explanation = new_question.get("explanation", "")
                explanation = update_explanation_letters(explanation, option_mapping, new_correct)
                new_question["explanation"] = explanation
            
            # Fix explanation incoherences after randomization
            explanation = new_question.get("explanation", "")
            final_correct = new_question.get("correct_answer", "A").upper()
            options = new_question.get("options", {})
            
            # 1. Remove any statement saying the correct answer is incorrect
            explanation = re.sub(
                rf'\b{re.escape(final_correct)}\s+est\s+incorrecte\b',
                f"{final_correct} est correcte",
                explanation,
                flags=re.IGNORECASE
            )
            
            # 2. Remove "Pourquoi X est incorrecte" sections where X is the correct answer
            # Match "Pourquoi X est incorrecte" followed by content until next "Pourquoi" or end
            pattern = rf'Pourquoi\s+{re.escape(final_correct)}\s+est\s+incorrecte[^P]*?(?=Pourquoi|$)'
            explanation = re.sub(pattern, '', explanation, flags=re.IGNORECASE | re.DOTALL)
            
            # 3. Remove duplicate "Pourquoi X est incorrecte" sections
            incorrect_options = [letter for letter in ["A", "B", "C", "D"] if letter != final_correct]
            seen_letters = set()
            
            # Split explanation into sections by "Pourquoi X est incorrecte"
            # Pattern: (Pourquoi X est incorrecte)(content until next Pourquoi or end)
            sections = []
            current_pos = 0
            
            # Find all "Pourquoi X" matches
            matches = list(re.finditer(r'Pourquoi\s+([A-D])\s+est\s+incorrecte', explanation, re.IGNORECASE))
            
            for i, match in enumerate(matches):
                letter = match.group(1).upper()
                start = match.start()
                
                # Add text before this match
                if start > current_pos:
                    sections.append(("text", explanation[current_pos:start]))
                
                # Determine end of this section
                if i + 1 < len(matches):
                    section_end = matches[i + 1].start()
                else:
                    section_end = len(explanation)
                
                section_content = explanation[start:section_end]
                
                # Only keep if: not correct, not duplicate, is incorrect option
                if letter != final_correct and letter not in seen_letters and letter in incorrect_options:
                    seen_letters.add(letter)
                    sections.append(("pourquoi", section_content))
                
                current_pos = section_end
            
            # Add remaining text
            if current_pos < len(explanation):
                sections.append(("text", explanation[current_pos:]))
            
            # Rebuild explanation
            explanation = "".join(content for _, content in sections)
            
            # 4. Remove generic placeholder explanations that appear after detailed ones
            # Pattern: "Pourquoi X est incorrecte : cette option ne correspond pas à la réponse correcte."
            generic_pattern = r'Pourquoi\s+([A-D])\s+est\s+incorrecte\s*:\s*cette option ne correspond pas à la réponse correcte\.'
            explanation = re.sub(generic_pattern, '', explanation, flags=re.IGNORECASE)
            
            # 5. Ensure all incorrect options have explanations (add missing ones)
            # Check for both formats: "Pourquoi X est incorrecte" and "X est incorrecte"
            for letter in incorrect_options:
                pattern1 = rf'Pourquoi\s+{re.escape(letter)}\s+est\s+incorrecte'
                pattern2 = rf'\b{re.escape(letter)}\s+est\s+incorrecte'
                # Check if explanation exists in either format
                has_explanation = (
                    re.search(pattern1, explanation, re.IGNORECASE) or
                    re.search(pattern2, explanation, re.IGNORECASE)
                )
                if not has_explanation:
                    # Add basic explanation only if none exists
                    explanation += f"\n\nPourquoi {letter} est incorrecte : cette option ne correspond pas à la réponse correcte."
            
            # 6. Clean up extra whitespace and ensure proper formatting
            explanation = re.sub(r'\n{3,}', '\n\n', explanation)  # Max 2 newlines
            explanation = explanation.strip()
            
            # 7. Ensure explanation starts with correct answer statement
            explanation_lower = explanation.lower()
            if not any(re.search(rf'\b{re.escape(pattern)}\b', explanation_lower[:200], re.IGNORECASE) for pattern in [
                f"{final_correct.lower()} est correcte",
                f"{final_correct.lower()} est correct",
                f"la bonne réponse est {final_correct.lower()}",
                f"la réponse {final_correct.lower()} est correcte"
            ]):
                # Prepend correct statement
                sentences = explanation.split(".", 1)
                if len(sentences) > 1:
                    explanation = f"{final_correct} est correcte." + sentences[1]
                else:
                    explanation = f"{final_correct} est correcte : " + explanation
            
            new_question["explanation"] = explanation.strip()
            
            # Final validation: ensure explanation matches correct_answer after all processing
            final_explanation = new_question.get("explanation", "").lower()
            final_check = final_explanation[:200]
            
            # Check if explanation correctly states the final correct answer
            final_claimed = None
            for pattern, letter in patterns_to_find:
                if re.search(rf'\b{re.escape(pattern)}\b', final_check, re.IGNORECASE):
                    final_claimed = letter.upper()
                    break
            
            if final_claimed != final_correct:
                # Last resort: force rewrite first part
                explanation_parts = re.split(r'([.\n])', new_question["explanation"], maxsplit=2)
                if len(explanation_parts) >= 3:
                    # Extract any reasoning
                    first_part = explanation_parts[0]
                    reasoning = ""
                    if ":" in first_part:
                        reasoning = first_part.split(":", 1)[-1].strip()
                    elif "car" in first_part.lower():
                        reasoning = first_part.split("car", 1)[-1].strip()
                    
                    if reasoning:
                        new_first = f"{final_correct} est correcte : {reasoning}"
                    else:
                        new_first = f"{final_correct} est correcte"
                    new_question["explanation"] = new_first + "".join(explanation_parts[1:])
                else:
                    new_question["explanation"] = f"{final_correct} est correcte : " + new_question["explanation"]
            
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
            
            new_question["regeneration_metadata"] = {
                "original_question_id": question.get("question_id", "unknown"),
                "rejection_reason": question.get("rejection_reason", "unknown"),
                "regeneration_timestamp": datetime.now().isoformat(),
                "retry_count": question.get("regeneration_metadata", {}).get("retry_count", 0) + 1,
                "original_scores": scores,
                "token_usage": token_usage
            }
            
            return new_question
        else:
            raise ValueError("No question generated in response")
            
    except Exception as e:
        print(f"Error regenerating question: {e}", file=sys.stderr)
        raise


def regenerate_question_wrapper(args):
    """Wrapper function for parallel regeneration."""
    question, all_chunks, prompt_template, api_key, model, index, total = args
    try:
        ai_validation = question.get("ai_validation", {})
        feedback = ai_validation.get("feedback", "")
        scores = ai_validation.get("scores", {})
        
        new_question = regenerate_question_with_feedback(
            question,
            feedback,
            scores,
            all_chunks,
            prompt_template,
            api_key,
            model
        )
        
        # Preserve original question_id
        new_question["question_id"] = question.get("question_id", f"q_{index+1:04d}")
        
        return (True, new_question, index)
    except Exception as e:
        print(f"\nError regenerating question {index + 1}: {e}", file=sys.stderr)
        return (False, question, index)


def regenerate_rejected_questions(
    rejected_file: str,
    all_chunks: List[str],
    prompt_template: str,
    api_key: str,
    model: str = "gpt-5-mini",
    max_retries: int = 1,
    max_workers: int = 3
) -> Dict:
    """
    Regenerate all rejected questions with improvements using parallel processing.
    
    Args:
        max_workers: Maximum number of parallel regeneration workers (default: 3)
    """
    rejected_path = Path(rejected_file)
    
    # Load rejected questions
    with open(rejected_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    rejected_questions = data.get("questions", [])
    
    if not rejected_questions:
        print("No rejected questions to regenerate")
        return {"regenerated": [], "failed": [], "token_usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}}
    
    regenerated = []
    failed = []
    total_tokens = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    
    print(f"Regenerating {len(rejected_questions)} rejected questions (parallel, {max_workers} workers)...")
    
    # Prepare arguments for parallel processing
    regeneration_args = [
        (question, all_chunks, prompt_template, api_key, model, i, len(rejected_questions))
        for i, question in enumerate(rejected_questions)
    ]
    
    # Process questions in parallel
    completed = 0
    results = {}
    
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit all tasks
        future_to_index = {
            executor.submit(regenerate_question_wrapper, args): args[5]
            for args in regeneration_args
        }
        
        # Process completed tasks as they finish
        for future in as_completed(future_to_index):
            completed += 1
            index = future_to_index[future]
            print(f"Regenerating question {completed}/{len(rejected_questions)}...", end='\r')
            
            try:
                success, question_result, _ = future.result()
                results[index] = (success, question_result)
            except Exception as e:
                print(f"\nError processing question {index + 1}: {e}", file=sys.stderr)
                results[index] = (False, rejected_questions[index])
    
    print()  # New line
    
    # Sort results by index and categorize
    for index in sorted(results.keys()):
        success, question_result = results[index]
        if success:
            # Track tokens
            regen_meta = question_result.get("regeneration_metadata", {})
            token_usage = regen_meta.get("token_usage", {})
            total_tokens["prompt_tokens"] += token_usage.get("prompt_tokens", 0)
            total_tokens["completion_tokens"] += token_usage.get("completion_tokens", 0)
            total_tokens["total_tokens"] += token_usage.get("total_tokens", 0)
            regenerated.append(question_result)
        else:
            failed.append(question_result)
    
    print(f"\nRegeneration complete:")
    print(f"  Regenerated: {len(regenerated)}")
    print(f"  Failed: {len(failed)}")
    print(f"  Token usage: {total_tokens['total_tokens']} total ({total_tokens['prompt_tokens']} prompt + {total_tokens['completion_tokens']} completion)")
    
    return {
        "regenerated": regenerated,
        "failed": failed,
        "token_usage": total_tokens
    }


def main():
    parser = argparse.ArgumentParser(description="Regenerate rejected questions with improvements")
    parser.add_argument("--rejected", required=True, help="Path to rejected questions JSON file")
    parser.add_argument("--text", required=True, help="Path to source text file")
    parser.add_argument("--output", default=".tmp/regenerated_questions", help="Output directory")
    parser.add_argument("--prompt-template", default='core/prompts/mcq/regenerate_question.txt", help="Path to prompt template")
    parser.add_argument("--model", default="gpt-5-mini", help="OpenAI model to use")
    parser.add_argument("--max-retries", type=int, default=1, help="Maximum regeneration attempts")
    parser.add_argument("--max-workers", type=int, default=3, help="Maximum number of parallel workers (default: 3)")
    
    args = parser.parse_args()
    
    # Load API key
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
    
    # Load text content as chunks
    text_path = Path(args.text)
    if text_path.is_file():
        all_chunks = [text_path.read_text(encoding='utf-8')]
    elif text_path.is_dir():
        # Load all chunks
        chunk_files = sorted(text_path.glob("chunk_*.txt"))
        all_chunks = [f.read_text(encoding='utf-8') for f in chunk_files]
    else:
        print(f"Error: Text path not found: {text_path}", file=sys.stderr)
        sys.exit(1)
    
    # Regenerate questions
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    try:
        result = regenerate_rejected_questions(
            args.rejected,
            all_chunks,
            prompt_template,
            api_key,
            args.model,
            args.max_retries,
            args.max_workers
        )
        
        # Save regenerated questions
        if result["regenerated"]:
            regenerated_file = output_dir / "regenerated_questions.json"
            regenerated_file.write_text(json.dumps({
                "questions": result["regenerated"],
                "total_regenerated": len(result["regenerated"]),
                "token_usage": result["token_usage"],
                "timestamp": datetime.now().isoformat()
            }, indent=2, ensure_ascii=False), encoding='utf-8')
            print(f"\nRegenerated questions saved to: {regenerated_file}")
        
        if result["failed"]:
            failed_file = output_dir / "failed_regenerations.json"
            failed_file.write_text(json.dumps({
                "questions": result["failed"],
                "total_failed": len(result["failed"]),
                "timestamp": datetime.now().isoformat()
            }, indent=2, ensure_ascii=False), encoding='utf-8')
            print(f"Failed regenerations saved to: {failed_file}")
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

