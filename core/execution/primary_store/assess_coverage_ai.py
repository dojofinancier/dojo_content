#!/usr/bin/env python3
"""
AI-based coverage assessment for PrimaryStore notes.

Uses gpt-5-mini to evaluate if notes thoroughly, clearly, and succinctly
answer the syllabus element requirements. Provides improvement recommendations.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime

# Add core directory to path
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))

try:
    from supabase import create_client, Client
except ImportError:
    print("Error: supabase-py not installed. Install with: pip install supabase", file=sys.stderr)
    sys.exit(1)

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

import os

# Import utilities
try:
    from ..primary_store.utils import LockFile, check_model_before_api_call, get_lock_path
except ImportError:
    try:
        from core.execution.primary_store.utils import LockFile, check_model_before_api_call, get_lock_path
    except ImportError:
        utils_path = Path(__file__).parent
        sys.path.insert(0, str(utils_path))
        from utils import LockFile, check_model_before_api_call, get_lock_path

SCRIPT_NAME = "assess_coverage_ai"


def assess_coverage_with_ai(
    openai_client: OpenAI,
    element: Dict,
    note_content: str
) -> Dict:
    """
    Use AI to assess if notes thoroughly, clearly, and succinctly answer the element.
    
    Returns assessment with score, feedback, and recommendations.
    """
    element_id = element.get("element_id", "")
    title = element.get("title", "")
    description = element.get("description", "")
    cognitive_level = element.get("cognitive_level", "")
    sub_points = element.get("sub_points", [])
    keywords_fr = element.get("keywords_fr", [])
    
    # Build element text
    element_text = f"""ÉLÉMENT {element_id}: {title}

DESCRIPTION:
{description}

NIVEAU COGNITIF: {cognitive_level}

SOUS-POINTS À COUVRIR:
{chr(10).join(f"- {sp}" for sp in sub_points) if sub_points else "Aucun sous-point spécifique"}

MOTS-CLÉS: {', '.join(keywords_fr[:15]) if keywords_fr else "Aucun mot-clé spécifique"}
"""
    
    def build_prompt(note_text: str, limit: int, concise: bool = False) -> str:
        note_preview = note_text[:limit] if len(note_text) > limit else note_text
        if len(note_text) > limit:
            note_preview += f"\n\n[... (note tronquée, {len(note_text)} caractères au total) ...]"

        concise_instructions = ""
        if concise:
            concise_instructions = (
                "\nIMPORTANT: Réponds de manière très concise. "
                "Limite chaque champ de feedback à 2 phrases maximum, "
                "limite la liste des améliorations à 3 éléments, "
                "et garde les champs 'section' courts."
            )

        return f"""Tu es un expert en évaluation pédagogique pour la réglementation des valeurs mobilières au Canada. 

Évalue si les notes fournies répondent de manière THOROUGH (complète), CLEAR (claire) et SUCCINCT (succincte) aux exigences de l'élément suivant.{concise_instructions}

ÉLÉMENT À ÉVALUER:
{element_text}

NOTES À ÉVALUER:
{note_preview}

INSTRUCTIONS D'ÉVALUATION:

1. **THOROUGHNESS (Complétude) - 0-100 points**
   - Les notes couvrent-elles TOUS les sous-points listés?
   - Y a-t-il des aspects importants manquants?
   - La profondeur est-elle appropriée pour le niveau cognitif?
   - Les exemples sont-ils suffisants (si niveau "Appliquer" ou "Analyser")?

2. **CLARITY (Clarté) - 0-100 points**
   - Les concepts sont-ils expliqués de manière claire et compréhensible?
   - Le langage est-il approprié pour le niveau du candidat?
   - Y a-t-il des ambiguïtés ou des confusions possibles?
   - La structure est-elle logique et facile à suivre?

3. **SUCCINCTNESS (Concision) - 0-100 points**
   - Les notes sont-elles concises sans être superficielles?
   - Y a-t-il des redondances inutiles?
   - L'information est-elle présentée de manière efficace?
   - La longueur est-elle appropriée pour l'élément?

4. **OVERALL SCORE (Score global) - 0-100 points**
   - Score global basé sur la moyenne pondérée:
     * Thoroughness: 40%
     * Clarity: 35%
     * Succinctness: 25%

5. **IMPROVEMENT RECOMMENDATIONS**
   - Liste 3-5 recommandations concrètes et actionnables pour améliorer les notes
   - Priorise les améliorations les plus importantes
   - Sois spécifique: indique quelles sections améliorer et comment

RÉPONDS EN JSON avec cette structure exacte:
{{
  "thoroughness_score": <0-100>,
  "thoroughness_feedback": "<explication détaillée>",
  "clarity_score": <0-100>,
  "clarity_feedback": "<explication détaillée>",
  "succinctness_score": <0-100>,
  "succinctness_feedback": "<explication détaillée>",
  "overall_score": <0-100>,
  "overall_feedback": "<résumé général>",
  "improvements": [
    {{
      "priority": "<high|medium|low>",
      "category": "<thoroughness|clarity|succinctness|structure|examples|other>",
      "recommendation": "<recommandation spécifique et actionnable>",
      "section": "<section des notes à améliorer, si applicable>"
    }}
  ],
  "missing_sub_points": ["<sous-points manquants, si applicable>"],
  "strengths": ["<points forts des notes>"]
}}"""

    def build_compact_prompt(note_text: str, limit: int) -> str:
        note_preview = note_text[:limit] if len(note_text) > limit else note_text
        if len(note_text) > limit:
            note_preview += f"\n\n[... (note tronquee, {len(note_text)} caracteres au total) ...]"

        return f"""Evalue ces notes par rapport a l'element ci-dessous.

ELEMENT:
{element_text}

NOTES:
{note_preview}

Rends EXACTEMENT ce JSON (aucun texte en dehors):
{{
  "thoroughness_score": <0-100>,
  "thoroughness_feedback": "<160 caracteres max>",
  "clarity_score": <0-100>,
  "clarity_feedback": "<160 caracteres max>",
  "succinctness_score": <0-100>,
  "succinctness_feedback": "<160 caracteres max>",
  "overall_score": <0-100>,
  "overall_feedback": "<160 caracteres max>",
  "improvements": [
    {{"priority": "<high|medium|low>", "category": "<thoroughness|clarity|succinctness|structure|examples|other>", "recommendation": "<160 caracteres max>", "section": "<court>"}}
  ],
  "missing_sub_points": ["<court>", "<court>"] ,
  "strengths": ["<court>", "<court>"]
}}

Contraintes:
- 2 ameliorations max.
- 2 elements max par liste.
- Si rien a ajouter, utiliser des listes vides.
"""

    # Check model before API call
    model = "gpt-5"
    check_model_before_api_call(model, "assess_coverage_ai", allow_gpt5=True)

    if model == "gpt-5":
        prompt = build_compact_prompt(note_content, limit=3000)
        primary_max = 1200
        fallback_max = 800
        compact_max = 600
    else:
        prompt = build_prompt(note_content, limit=15000, concise=False)
        primary_max = 2500
        fallback_max = 1400
        compact_max = 600
    
    # GPT-5 models only support default temperature (1.0)
    # Note: gpt-5-mini may not support response_format parameter
    def call_model(content: str, max_tokens: int) -> Optional[Dict]:
        system_message = "Tu es un expert en évaluation pédagogique. Tu évalues des notes de cours en français et réponds UNIQUEMENT en JSON valide, sans texte supplémentaire."

        if model == "gpt-5":
            try:
                response = openai_client.responses.create(
                    model=model,
                    input=[
                        {"role": "system", "content": system_message},
                        {"role": "user", "content": content}
                    ],
                    max_output_tokens=max_tokens,
                    reasoning={"effort": "low"}
                )
            except Exception as e:
                print(f"  ERROR: Failed to assess coverage: {e}", file=sys.stderr)
                import traceback
                traceback.print_exc()
                return None

            result_text = ""
            for item in getattr(response, "output", []) or []:
                if getattr(item, "type", None) == "message":
                    for part in getattr(item, "content", []) or []:
                        if getattr(part, "type", None) == "output_text":
                            result_text += part.text

            usage_data = None
            if hasattr(response, "usage") and response.usage:
                usage_data = {
                    "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens,
                    "total_tokens": response.usage.total_tokens
                }
        else:
            api_params = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_message},
                    {"role": "user", "content": content}
                ],
                "max_completion_tokens": max_tokens,
                "response_format": {"type": "json_object"}
            }

            try:
                response = openai_client.chat.completions.create(**api_params)
            except Exception as e:
                if "response_format" in str(e):
                    api_params.pop("response_format", None)
                    try:
                        response = openai_client.chat.completions.create(**api_params)
                    except Exception as retry_error:
                        print(f"  ERROR: Failed to assess coverage: {retry_error}", file=sys.stderr)
                        import traceback
                        traceback.print_exc()
                        return None
                else:
                    print(f"  ERROR: Failed to assess coverage: {e}", file=sys.stderr)
                    import traceback
                    traceback.print_exc()
                    return None

            if not response.choices:
                print(f"  ERROR: No choices in API response", file=sys.stderr)
                if hasattr(response, 'error'):
                    print(f"  API Error: {response.error}", file=sys.stderr)
                return None

            result_text = response.choices[0].message.content

            if not result_text:
                print(f"  ERROR: Empty response from API", file=sys.stderr)
                print(f"  Response object: {response}", file=sys.stderr)
                if hasattr(response, 'choices') and response.choices:
                    choice = response.choices[0]
                    print(f"  Finish reason: {choice.finish_reason}", file=sys.stderr)
                    print(f"  Message role: {choice.message.role if hasattr(choice.message, 'role') else 'N/A'}", file=sys.stderr)
                    print(f"  Message content length: {len(choice.message.content) if hasattr(choice.message, 'content') and choice.message.content else 0}", file=sys.stderr)
                    if hasattr(choice.message, 'content') and choice.message.content:
                        print(f"  Message content preview: {choice.message.content[:200]}...", file=sys.stderr)
                if hasattr(response, 'usage'):
                    print(f"  Token usage: {response.usage}", file=sys.stderr)
                if hasattr(response, 'model'):
                    print(f"  Model: {response.model}", file=sys.stderr)
                if hasattr(response, 'id'):
                    print(f"  Response ID: {response.id}", file=sys.stderr)
                return None

            usage_data = None
            if hasattr(response, 'usage') and response.usage:
                usage_data = {
                    "input_tokens": response.usage.prompt_tokens,
                    "output_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens
                }

        result_text = result_text.strip()
        if result_text.startswith("```json"):
            result_text = result_text[7:]
        elif result_text.startswith("```"):
            result_text = result_text[3:]
        if result_text.endswith("```"):
            result_text = result_text[:-3]
        result_text = result_text.strip()

        def repair_json(text: str) -> Optional[Dict]:
            if model != "gpt-5":
                return None
            repair_prompt = f"""Transforme le texte suivant en JSON valide respectant EXACTEMENT ce schema.
Rends uniquement le JSON, sans texte additionnel.

Schema:
{{
  "thoroughness_score": 0,
  "thoroughness_feedback": "",
  "clarity_score": 0,
  "clarity_feedback": "",
  "succinctness_score": 0,
  "succinctness_feedback": "",
  "overall_score": 0,
  "overall_feedback": "",
  "improvements": [
    {{"priority": "high", "category": "thoroughness", "recommendation": "", "section": ""}}
  ],
  "missing_sub_points": [""],
  "strengths": [""]
}}

TEXTE:
{text}
"""
            try:
                repair_resp = openai_client.responses.create(
                    model=model,
                    input=repair_prompt,
                    max_output_tokens=400,
                    reasoning={"effort": "low"}
                )
            except Exception:
                return None

            repaired_text = ""
            for item in getattr(repair_resp, "output", []) or []:
                if getattr(item, "type", None) == "message":
                    for part in getattr(item, "content", []) or []:
                        if getattr(part, "type", None) == "output_text":
                            repaired_text += part.text
            try:
                return json.loads(repaired_text)
            except Exception:
                return None

        try:
            assessment = json.loads(result_text)
        except json.JSONDecodeError as e:
            print(f"  WARNING: Failed to parse JSON response: {e}", file=sys.stderr)
            print(f"  Response length: {len(result_text)} chars", file=sys.stderr)
            print(f"  Response (first 500 chars): {result_text[:500]}", file=sys.stderr)
            import re
            json_match = re.search(r'\{.*\}', result_text, re.DOTALL)
            if json_match:
                try:
                    assessment = json.loads(json_match.group(0))
                    print("  Successfully extracted JSON from response", file=sys.stderr)
                except json.JSONDecodeError as e2:
                    print(f"  ERROR: Failed to parse extracted JSON: {e2}", file=sys.stderr)
                    assessment = repair_json(result_text)
                    if not assessment:
                        return None
            else:
                print(f"  ERROR: No JSON object found in response", file=sys.stderr)
                assessment = repair_json(result_text)
                if not assessment:
                    return None

        required_fields = ["thoroughness_score", "clarity_score", "succinctness_score", "overall_score"]
        for field in required_fields:
            if field not in assessment:
                print(f"  WARNING: Missing field '{field}' in assessment", file=sys.stderr)
                return None

        return {
            "assessment": assessment,
            "usage_data": usage_data
        }

    try:
        primary = call_model(prompt, max_tokens=primary_max)
        if primary and primary.get("assessment"):
            return primary["assessment"], primary.get("usage_data")

        fallback_prompt = build_compact_prompt(note_content, limit=2000)
        fallback = call_model(fallback_prompt, max_tokens=fallback_max)
        if fallback and fallback.get("assessment"):
            return fallback["assessment"], fallback.get("usage_data")

        compact_prompt = build_compact_prompt(note_content, limit=1200)
        compact = call_model(compact_prompt, max_tokens=compact_max)
        if compact and compact.get("assessment"):
            return compact["assessment"], compact.get("usage_data")

        return None, None

    except Exception as e:
        print(f"  ERROR: Failed to assess coverage: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return None, None



def main():
    parser = argparse.ArgumentParser(description="AI-based coverage assessment for PrimaryStore notes")
    parser.add_argument("--element", required=True, help="Element ID to assess (e.g., '1.1')")
    parser.add_argument("--course", default="erci", help="Course name")
    parser.add_argument("--output-dir", help="Output directory for assessment results (optional)")
    parser.add_argument("--update-db", action="store_true", help="Update database with assessment results")
    
    args = parser.parse_args()
    
    # Get Supabase credentials
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_KEY")
    
    if not supabase_url or not supabase_key:
        print("Error: SUPABASE_URL and SUPABASE_KEY must be set in environment", file=sys.stderr)
        sys.exit(1)
    
    supabase = create_client(supabase_url, supabase_key)
    
    # Get OpenAI client
    openai_key = os.getenv("OPENAI_API_KEY")
    if not openai_key:
        print("Error: OPENAI_API_KEY must be set in environment", file=sys.stderr)
        sys.exit(1)
    openai_client = OpenAI(api_key=openai_key)
    
    # Check for lock file
    output_dir = Path(args.output_dir) if args.output_dir else Path(f"courses/{args.course}/tmp/primary_store")
    lock_path = get_lock_path(SCRIPT_NAME, output_dir)
    lock = LockFile(lock_path, SCRIPT_NAME)
    
    if not lock.acquire():
        print(f"Error: Script already running. Lock file: {lock_path}", file=sys.stderr)
        sys.exit(1)
    
    try:
        # Fetch element from database
        print(f"Fetching element {args.element} from database...")
        element_result = supabase.table("syllabus_elements").select("*").eq("element_id", args.element).execute()
        
        if not element_result.data:
            print(f"Error: Element {args.element} not found in database", file=sys.stderr)
            sys.exit(1)
        
        element = element_result.data[0]
        print(f"  Title: {element.get('title', '')[:60]}...")
        
        # Fetch note from database
        print(f"Fetching note for element {args.element}...")
        note_result = supabase.table("primary_store_notes").select("*").eq("element_id", args.element).execute()
        
        if not note_result.data:
            print(f"Error: No note found for element {args.element}", file=sys.stderr)
            sys.exit(1)
        
        note = note_result.data[0]
        note_content = note.get("content_md", "")
        
        if not note_content:
            print(f"Error: Note content is empty for element {args.element}", file=sys.stderr)
            sys.exit(1)
        
        print(f"  Note length: {len(note_content)} characters")
        print()
        
        # Initialize element cost tracker
        try:
            try:
                from core.execution.primary_store.element_cost_tracker import get_tracker
            except ImportError:
                # Fallback: try relative import
                element_tracker_path = Path(__file__).parent / "element_cost_tracker.py"
                import importlib.util
                spec = importlib.util.spec_from_file_location("element_cost_tracker", element_tracker_path)
                element_tracker_module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(element_tracker_module)
                get_tracker = element_tracker_module.get_tracker
            notes_dir = Path(args.output_dir).parent if args.output_dir else Path(f"courses/{args.course}/output/notes")
            cost_tracker = get_tracker(course=args.course, notes_dir=notes_dir)
        except Exception as e:
            print(f"  WARNING: Could not import element cost tracker: {e}", file=sys.stderr)
            cost_tracker = None
        
        # Assess coverage with AI
        print("Assessing coverage with AI (gpt-5-mini)...")
        assessment, usage_data = assess_coverage_with_ai(openai_client, element, note_content)
        
        if not assessment:
            print("  ERROR: Failed to generate assessment", file=sys.stderr)
            sys.exit(1)
        
        # Track token usage
        if cost_tracker and usage_data:
            cost_tracker.add_chat_completion(
                element_id=args.element,
                model="gpt-5-mini",
                input_tokens=usage_data["input_tokens"],
                output_tokens=usage_data["output_tokens"],
                operation="coverage_assessment"
            )
            print(f"  Token usage: {usage_data['input_tokens']:,} in + {usage_data['output_tokens']:,} out = {usage_data['total_tokens']:,} total")
        
        # Display results (handle Unicode encoding for Windows console)
        import io
        
        # Use UTF-8 encoding for stdout
        if sys.stdout.encoding != 'utf-8':
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
        
        print("\n" + "="*60)
        print("COVERAGE ASSESSMENT RESULTS")
        print("="*60)
        print(f"\nThoroughness: {assessment.get('thoroughness_score', 0)}/100")
        feedback = assessment.get('thoroughness_feedback', '')
        print(f"  {feedback[:200]}..." if len(feedback) > 200 else f"  {feedback}")
        print(f"\nClarity: {assessment.get('clarity_score', 0)}/100")
        feedback = assessment.get('clarity_feedback', '')
        print(f"  {feedback[:200]}..." if len(feedback) > 200 else f"  {feedback}")
        print(f"\nSuccinctness: {assessment.get('succinctness_score', 0)}/100")
        feedback = assessment.get('succinctness_feedback', '')
        print(f"  {feedback[:200]}..." if len(feedback) > 200 else f"  {feedback}")
        print(f"\nOVERALL SCORE: {assessment.get('overall_score', 0)}/100")
        feedback = assessment.get('overall_feedback', '')
        print(f"  {feedback[:300]}..." if len(feedback) > 300 else f"  {feedback}")
        
        # Display improvements
        improvements = assessment.get("improvements", [])
        if improvements:
            print(f"\nIMPROVEMENT RECOMMENDATIONS ({len(improvements)}):")
            for i, imp in enumerate(improvements, 1):
                priority = imp.get("priority", "medium").upper()
                category = imp.get("category", "other")
                rec = imp.get("recommendation", "")
                section = imp.get("section", "")
                print(f"\n  {i}. [{priority}] {category}")
                if section:
                    print(f"     Section: {section}")
                print(f"     {rec}")
        
        # Display missing sub-points
        missing = assessment.get("missing_sub_points", [])
        if missing:
            print(f"\nMISSING SUB-POINTS ({len(missing)}):")
            for sp in missing:
                print(f"  - {sp}")
        
        # Display strengths
        strengths = assessment.get("strengths", [])
        if strengths:
            print(f"\nSTRENGTHS ({len(strengths)}):")
            for strength in strengths:
                print(f"  ✓ {strength}")
        
        print("\n" + "="*60)
        
        # Save assessment to file
        if args.output_dir:
            output_dir = Path(args.output_dir)
            output_dir.mkdir(parents=True, exist_ok=True)
            
            assessment_file = output_dir / f"{args.element}_coverage_assessment.json"
            
            assessment_data = {
                "element_id": args.element,
                "assessed_at": datetime.now().isoformat(),
                "assessment": assessment,
                "element_title": element.get("title", ""),
                "note_version": note.get("version", 1)
            }
            
            with open(assessment_file, 'w', encoding='utf-8') as f:
                json.dump(assessment_data, f, indent=2, ensure_ascii=False)
            
            print(f"\n[OK] Saved assessment to: {assessment_file}")
        
        # Update database if requested
        if args.update_db:
            try:
                # Update note metadata with assessment
                note_metadata = note.get("metadata", {}) or {}
                note_metadata["coverage_assessment"] = {
                    "assessed_at": datetime.now().isoformat(),
                    "overall_score": assessment.get("overall_score", 0),
                    "thoroughness_score": assessment.get("thoroughness_score", 0),
                    "clarity_score": assessment.get("clarity_score", 0),
                    "succinctness_score": assessment.get("succinctness_score", 0),
                    "improvements_count": len(improvements)
                }
                
                # Update syllabus_elements with coverage score
                supabase.table("primary_store_notes").update({
                    "metadata": note_metadata
                }).eq("element_id", args.element).execute()
                
                # Update syllabus_elements status based on score
                overall_score = assessment.get("overall_score", 0)
                if overall_score >= 80:
                    status = "covered"
                elif overall_score >= 60:
                    status = "partial"
                else:
                    status = "needs_sources"
                
                supabase.table("syllabus_elements").update({
                    "status": status,
                    "coverage_score": int(round(overall_score))
                }).eq("element_id", args.element).execute()
                
                print(f"[OK] Updated database with assessment results")
                print(f"     Status: {status}, Coverage Score: {int(round(overall_score))}")
                
            except Exception as e:
                print(f"  WARNING: Failed to update database: {e}", file=sys.stderr)
        
        # Save cost tracker
        if cost_tracker:
            cost_tracker.save()
            totals = cost_tracker.get_totals()
            print(f"\n[OK] Cost tracking updated. Total: ${totals['total_cost']:.4f}")
        
        # Also save to consolidated assessments file
        try:
            section = args.element.split('.')[0]
            consolidated_file = Path(args.output_dir) / f"element_{section}_assessments.json"
            
            # Load existing consolidated assessments
            consolidated = {}
            if consolidated_file.exists():
                try:
                    with open(consolidated_file, 'r', encoding='utf-8') as f:
                        consolidated = json.load(f)
                except Exception:
                    pass
            
            # Initialize structure if needed
            if "assessments" not in consolidated:
                consolidated = {
                    "section": section,
                    "last_updated": datetime.now().isoformat(),
                    "assessments": {}
                }
            
            # Add this assessment
            consolidated["assessments"][args.element] = {
                "assessed_at": assessment_data.get("assessed_at", datetime.now().isoformat()),
                "assessment": assessment,
                "note_version": assessment_data.get("note_version", note.get("version", 1))
            }
            consolidated["last_updated"] = datetime.now().isoformat()
            
            # Save consolidated file
            consolidated_file.parent.mkdir(parents=True, exist_ok=True)
            with open(consolidated_file, 'w', encoding='utf-8') as f:
                json.dump(consolidated, f, indent=2, ensure_ascii=False)
            
            print(f"[OK] Saved to consolidated assessments: {consolidated_file}")
        except Exception as e:
            print(f"  WARNING: Failed to save consolidated assessments: {e}", file=sys.stderr)
        
        print(f"\n[OK] Coverage assessment complete for element {args.element}")
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        lock.release()


if __name__ == "__main__":
    main()
