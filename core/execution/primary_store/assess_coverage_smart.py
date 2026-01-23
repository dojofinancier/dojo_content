#!/usr/bin/env python3
"""
Smart AI-based coverage assessment for PrimaryStore notes.

Uses a multi-pass strategy to handle large notes:
1. First pass: Assess overall structure and identify key sections
2. Second pass: Deep dive into specific sections based on element requirements
3. Uses note sections/chunks from database when available

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import sys
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple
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

SCRIPT_NAME = "assess_coverage_smart"

# Maximum characters per section when passing to AI
MAX_SECTION_LENGTH = 2500
MAX_TOTAL_LENGTH = 20000  # Total note length before we switch to chunked strategy


def safe_print(text: str):
    """Print safely on Windows consoles with limited encodings."""
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode('ascii', 'ignore').decode('ascii'))



def split_note_into_sections(note_content: str) -> List[Dict[str, str]]:
    """
    Split note into sections based on markdown headers.
    
    Returns list of sections with their headers and content.
    """
    sections = []
    lines = note_content.split('\n')
    
    current_section = None
    current_content = []
    current_level = 0
    
    for line in lines:
        # Check for markdown headers (# ## ###)
        header_match = re.match(r'^(#{1,6})\s+(.+)$', line)
        
        if header_match:
            # Save previous section
            if current_section:
                sections.append({
                    "header": current_section,
                    "level": current_level,
                    "content": '\n'.join(current_content).strip()
                })
            
            # Start new section
            current_level = len(header_match.group(1))
            current_section = header_match.group(2).strip()
            current_content = []
        else:
            if current_section:
                current_content.append(line)
            else:
                # Content before first header
                if not sections:
                    sections.append({
                        "header": "Introduction",
                        "level": 1,
                        "content": ""
                    })
                sections[0]["content"] += line + '\n'
    
    # Save last section
    if current_section:
        sections.append({
            "header": current_section,
            "level": current_level,
            "content": '\n'.join(current_content).strip()
        })
    
    return sections


def assess_note_structure(
    openai_client: OpenAI,
    element: Dict,
    note_sections: List[Dict[str, str]]
) -> Dict:
    """
    First pass: Assess note structure and identify key sections.
    """
    element_id = element.get("element_id", "")
    title = element.get("title", "")
    description = element.get("description", "")
    sub_points = element.get("sub_points", [])
    
    # Build section outline
    section_outline = "\n".join([
        f"{i+1}. {sec['header']} (niveau {sec['level']}, {len(sec['content'])} caractères)"
        for i, sec in enumerate(note_sections)
    ])
    if len(section_outline) > 5000:
        section_outline = section_outline[:5000] + "\n[... (structure tronquée) ...]"

    def build_structure_prompt(outline_text: str, concise: bool = False) -> str:
        concise_note = ""
        if concise:
            concise_note = (
                "\nIMPORTANT: Réponds de manière très concise. "
                "Limite le feedback à 2 phrases et garde les listes courtes."
            )

        return f"""Tu es un expert en évaluation pédagogique. Analyse la structure des notes suivantes.{concise_note}

ÉLÉMENT: {element_id} - {title}

DESCRIPTION: {description}

SOUS-POINTS À COUVRIR:
{chr(10).join(f"- {sp}" for sp in sub_points) if sub_points else "Aucun sous-point spécifique"}

STRUCTURE DES NOTES:
{outline_text}

ÉVALUE:
1. La structure est-elle logique et complète?
2. Quelles sections semblent couvrir quels sous-points?
3. Y a-t-il des sections manquantes pour couvrir tous les sous-points?
4. Quelles sections nécessitent une évaluation plus approfondie?

RÉPONDS EN JSON:
{{
  "structure_score": <0-100>,
  "structure_feedback": "<commentaire>",
  "section_mapping": [
    {{
      "section_index": <0-based index>,
      "section_header": "<nom>",
      "covers_sub_points": ["<sous-points couverts>"],
      "needs_deep_review": <true/false>,
      "estimated_quality": "<high|medium|low>"
    }}
  ],
  "missing_sections": ["<sections manquantes>"],
  "recommended_focus": [<indices des sections à examiner en détail>]
}}"""

    model = "gpt-5"
    check_model_before_api_call(model, "assess_note_structure", allow_gpt5=True)

    def call_model(prompt_text: str, max_tokens: int) -> Optional[Dict]:
        system_message = "Tu es un expert en évaluation pédagogique. Tu analyses la structure de notes de cours et réponds en JSON valide."

        if model == "gpt-5":
            try:
                response = openai_client.responses.create(
                    model=model,
                    input=[
                        {"role": "system", "content": system_message},
                        {"role": "user", "content": prompt_text}
                    ],
                    max_output_tokens=max_tokens,
                    reasoning={"effort": "low"}
                )
            except Exception as e:
                print(f"  WARNING: Failed to assess structure: {e}", file=sys.stderr)
                return None

            result_text = ""
            for item in getattr(response, "output", []) or []:
                if getattr(item, "type", None) == "message":
                    for part in getattr(item, "content", []) or []:
                        if getattr(part, "type", None) == "output_text":
                            result_text += part.text
        else:
            api_params = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_message},
                    {"role": "user", "content": prompt_text}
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
                        print(f"  WARNING: Failed to assess structure: {retry_error}", file=sys.stderr)
                        return None
                else:
                    print(f"  WARNING: Failed to assess structure: {e}", file=sys.stderr)
                    return None

            if not response.choices:
                print(f"  ERROR: No choices in API response", file=sys.stderr)
                return None

            result_text = response.choices[0].message.content
        if not result_text:
            if model == "gpt-5":
                retry_params = {
                    "model": model,
                    "input": [
                        {"role": "system", "content": "Reponds UNIQUEMENT en JSON valide. Reponse courte."},
                        {"role": "user", "content": prompt_text}
                    ],
                    "max_output_tokens": min(400, max_tokens)
                }
                try:
                    retry = openai_client.responses.create(**retry_params)
                    retry_text = ""
                    for item in getattr(retry, "output", []) or []:
                        if getattr(item, "type", None) == "message":
                            for part in getattr(item, "content", []) or []:
                                if getattr(part, "type", None) == "output_text":
                                    retry_text += part.text
                    if retry_text:
                        result_text = retry_text
                except Exception:
                    result_text = None
            if not result_text:
                print(f"  ERROR: Empty response from API", file=sys.stderr)
                return None

        result_text = result_text.strip()
        if result_text.startswith("```json"):
            result_text = result_text[7:]
        elif result_text.startswith("```"):
            result_text = result_text[3:]
        if result_text.endswith("```"):
            result_text = result_text[:-3]
        result_text = result_text.strip()

        try:
            return json.loads(result_text)
        except json.JSONDecodeError as e:
            print(f"  WARNING: Failed to parse JSON response: {e}", file=sys.stderr)
            print(f"  Response (first 500 chars): {result_text[:500]}", file=sys.stderr)
            import re
            json_match = re.search(r'\{.*\}', result_text, re.DOTALL)
            if json_match:
                try:
                    return json.loads(json_match.group(0))
                except Exception:
                    return None
            return None

    prompt = build_structure_prompt(section_outline, concise=False)
    structure_assessment = call_model(prompt, max_tokens=1500)
    if structure_assessment:
        return structure_assessment

    fallback_outline = section_outline
    if len(fallback_outline) > 6000:
        fallback_outline = fallback_outline[:6000] + "\n[... (structure tronquée) ...]"
    fallback_prompt = build_structure_prompt(fallback_outline, concise=True)
    fallback = call_model(fallback_prompt, max_tokens=900)
    if fallback:
        return fallback

    tight_outline = fallback_outline
    if len(tight_outline) > 3000:
        tight_outline = tight_outline[:3000] + "\n[... (structure tronquée) ...]"
    tight_prompt = build_structure_prompt(tight_outline, concise=True)
    return call_model(tight_prompt, max_tokens=600)


def build_fallback_structure_assessment(note_sections: List[Dict[str, str]], element: Dict) -> Dict:
    """Fallback structure assessment when model fails."""
    section_mapping = []
    for idx, sec in enumerate(note_sections):
        section_mapping.append({
            "section_index": idx,
            "section_header": sec.get("header", ""),
            "covers_sub_points": [],
            "needs_deep_review": True,
            "estimated_quality": "medium"
        })

    recommended_focus = list(range(min(len(note_sections), 10)))

    return {
        "structure_score": 50,
        "structure_feedback": "Analyse structurelle automatique (fallback).",
        "section_mapping": section_mapping,
        "missing_sections": [],
        "recommended_focus": recommended_focus
    }



def assess_section_detail(
    openai_client: OpenAI,
    element: Dict,
    section: Dict[str, str],
    sub_points_to_check: List[str]
) -> Dict:
    """
    Assess a specific section in detail.
    """
    element_id = element.get("element_id", "")
    title = element.get("title", "")
    
    # Truncate section if too long
    section_content = section["content"]
    if len(section_content) > MAX_SECTION_LENGTH:
        section_content = section_content[:MAX_SECTION_LENGTH] + "\n[... (section tronquée) ...]"

    def build_section_prompt(content: str, concise: bool = False) -> str:
        concise_note = ""
        if concise:
            concise_note = (
                "\nIMPORTANT: Réponds de manière très concise. "
                "Limite les feedbacks à 2 phrases et les améliorations à 3 éléments."
            )

        return f"""Tu es un expert en évaluation pédagogique. Évalue cette section spécifique des notes.{concise_note}

ÉLÉMENT: {element_id} - {title}

SECTION: {section['header']}

CONTENU DE LA SECTION:
{content}

SOUS-POINTS À VÉRIFIER DANS CETTE SECTION:
{chr(10).join(f"- {sp}" for sp in sub_points_to_check) if sub_points_to_check else "Aucun sous-point spécifique"}

ÉVALUE:
1. Cette section couvre-t-elle les sous-points listés?
2. La clarté et la précision du contenu
3. La concision (pas de redondances)
4. Les exemples et applications pratiques

RÉPONDS EN JSON:
{{
  "section_header": "{section['header']}",
  "thoroughness_score": <0-100>,
  "thoroughness_feedback": "<commentaire>",
  "clarity_score": <0-100>,
  "clarity_feedback": "<commentaire>",
  "succinctness_score": <0-100>,
  "succinctness_feedback": "<commentaire>",
  "covers_sub_points": [<true/false pour chaque sous-point>],
  "improvements": [
    {{
      "priority": "<high|medium|low>",
      "category": "<thoroughness|clarity|succinctness|examples|other>",
      "recommendation": "<recommandation spécifique>"
    }}
  ]
}}"""

    model = "gpt-5"
    check_model_before_api_call(model, "assess_section_detail", allow_gpt5=True)

    def call_model(prompt_text: str, max_tokens: int) -> Optional[Dict]:
        system_message = "Tu es un expert en évaluation pédagogique. Tu évalues des sections de notes de cours et réponds en JSON valide."

        if model == "gpt-5":
            try:
                response = openai_client.responses.create(
                    model=model,
                    input=[
                        {"role": "system", "content": system_message},
                        {"role": "user", "content": prompt_text}
                    ],
                    max_output_tokens=max_tokens,
                    reasoning={"effort": "low"}
                )
            except Exception as e:
                print(f"  WARNING: Failed to assess section '{section['header']}': {e}", file=sys.stderr)
                return None

            result_text = ""
            for item in getattr(response, "output", []) or []:
                if getattr(item, "type", None) == "message":
                    for part in getattr(item, "content", []) or []:
                        if getattr(part, "type", None) == "output_text":
                            result_text += part.text
        else:
            api_params = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_message},
                    {"role": "user", "content": prompt_text}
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
                        print(f"  WARNING: Failed to assess section '{section['header']}': {retry_error}", file=sys.stderr)
                        return None
                else:
                    print(f"  WARNING: Failed to assess section '{section['header']}': {e}", file=sys.stderr)
                    return None

            if not response.choices:
                print(f"  ERROR: No choices in API response for section '{section['header']}'", file=sys.stderr)
                return None

            result_text = response.choices[0].message.content
        if not result_text:
            if model == "gpt-5":
                retry_params = {
                    "model": model,
                    "input": [
                        {"role": "system", "content": "Reponds UNIQUEMENT en JSON valide. Reponse courte."},
                        {"role": "user", "content": prompt_text}
                    ],
                    "max_output_tokens": min(400, max_tokens)
                }
                try:
                    retry = openai_client.responses.create(**retry_params)
                    retry_text = ""
                    for item in getattr(retry, "output", []) or []:
                        if getattr(item, "type", None) == "message":
                            for part in getattr(item, "content", []) or []:
                                if getattr(part, "type", None) == "output_text":
                                    retry_text += part.text
                    if retry_text:
                        result_text = retry_text
                except Exception:
                    result_text = None
            if not result_text:
                print(f"  ERROR: Empty response from API for section '{section['header']}'", file=sys.stderr)
                return None

        result_text = result_text.strip()
        if result_text.startswith("```json"):
            result_text = result_text[7:]
        elif result_text.startswith("```"):
            result_text = result_text[3:]
        if result_text.endswith("```"):
            result_text = result_text[:-3]
        result_text = result_text.strip()

        try:
            return json.loads(result_text)
        except json.JSONDecodeError as e:
            print(f"  WARNING: Failed to parse JSON for section '{section['header']}': {e}", file=sys.stderr)
            import re
            json_match = re.search(r'\{.*\}', result_text, re.DOTALL)
            if json_match:
                try:
                    return json.loads(json_match.group(0))
                except Exception:
                    return None
            return None

    primary_prompt = build_section_prompt(section_content, concise=False)
    primary = call_model(primary_prompt, max_tokens=1500)
    if primary:
        return primary

    shorter_content = section_content
    if len(shorter_content) > 6000:
        shorter_content = shorter_content[:6000] + "\n[... (section tronquée) ...]"
    fallback_prompt = build_section_prompt(shorter_content, concise=True)
    fallback = call_model(fallback_prompt, max_tokens=900)
    if fallback:
        return fallback

    tight_content = section_content
    if len(tight_content) > 4000:
        tight_content = tight_content[:4000] + "\n[... (section tronquée) ...]"
    tight_prompt = build_section_prompt(tight_content, concise=True)
    return call_model(tight_prompt, max_tokens=600)



def synthesize_assessment(
    openai_client: OpenAI,
    element: Dict,
    structure_assessment: Dict,
    section_assessments: List[Dict]
) -> Dict:
    """
    Synthesize all assessments into final coverage assessment.
    """
    element_id = element.get("element_id", "")
    title = element.get("title", "")
    
    # Build summary
    structure_summary = f"Structure score: {structure_assessment.get('structure_score', 0)}/100\n{structure_assessment.get('structure_feedback', '')}"

    section_summaries = []
    for sec_ass in section_assessments:
        if sec_ass:
            section_summaries.append(
                f"Section '{sec_ass.get('section_header', 'Unknown')}': "
                f"Thoroughness {sec_ass.get('thoroughness_score', 0)}/100, "
                f"Clarity {sec_ass.get('clarity_score', 0)}/100, "
                f"Succinctness {sec_ass.get('succinctness_score', 0)}/100"
            )

    # Collect all improvements
    all_improvements = []
    for sec_ass in section_assessments:
        if sec_ass and sec_ass.get("improvements"):
            for imp in sec_ass["improvements"]:
                imp["section"] = sec_ass.get("section_header", "Unknown")
                all_improvements.append(imp)

    # Calculate weighted scores
    thoroughness_scores = [s.get("thoroughness_score", 0) for s in section_assessments if s]
    clarity_scores = [s.get("clarity_score", 0) for s in section_assessments if s]
    succinctness_scores = [s.get("succinctness_score", 0) for s in section_assessments if s]

    avg_thoroughness = sum(thoroughness_scores) / len(thoroughness_scores) if thoroughness_scores else 0
    avg_clarity = sum(clarity_scores) / len(clarity_scores) if clarity_scores else 0
    avg_succinctness = sum(succinctness_scores) / len(succinctness_scores) if succinctness_scores else 0

    # Weighted overall score
    overall_score = (
        avg_thoroughness * 0.40 +
        avg_clarity * 0.35 +
        avg_succinctness * 0.25
    )

    # Build final assessment (deterministic, no extra model calls)
    final_assessment = {
        "thoroughness_score": round(avg_thoroughness, 1),
        "thoroughness_feedback": f"Évaluation basée sur {len(section_assessments)} sections. Score moyen: {avg_thoroughness:.1f}/100.",
        "clarity_score": round(avg_clarity, 1),
        "clarity_feedback": f"Évaluation basée sur {len(section_assessments)} sections. Score moyen: {avg_clarity:.1f}/100.",
        "succinctness_score": round(avg_succinctness, 1),
        "succinctness_feedback": f"Évaluation basée sur {len(section_assessments)} sections. Score moyen: {avg_succinctness:.1f}/100.",
        "overall_score": round(overall_score, 1),
        "overall_feedback": f"Évaluation complète basée sur l'analyse structurelle et détaillée de {len(section_assessments)} sections. Structure: {structure_assessment.get('structure_score', 0)}/100.",
        "improvements": all_improvements,
        "missing_sub_points": structure_assessment.get("missing_sections", []),
        "strengths": [
            f"Structure bien organisée (score: {structure_assessment.get('structure_score', 0)}/100)",
            f"Moyenne de {len(section_assessments)} sections évaluées"
        ],
        "structure_assessment": structure_assessment,
        "section_assessments": section_assessments
    }

    return final_assessment



def main():
    parser = argparse.ArgumentParser(description="Smart AI-based coverage assessment for PrimaryStore notes")
    parser.add_argument("--element", required=True, help="Element ID to assess (e.g., '1.1')")
    parser.add_argument("--course", default="erci", help="Course name")
    parser.add_argument("--output-dir", help="Output directory for assessment results (optional)")
    parser.add_argument("--update-db", action="store_true", help="Update database with assessment results")
    parser.add_argument("--max-sections", type=int, default=10, help="Maximum sections to assess in detail")
    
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
    output_dir = Path(args.output_dir) if args.output_dir else Path(f"courses/{args.course}/tmp/primary_store/assessments")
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
        
        note_length = len(note_content)
        note_id = note.get("note_id", "")
        print(f"  Note length: {note_length} characters")
        
        # Check if sections are already stored in database
        print("  Checking for stored sections in database...")
        sections_result = supabase.table("note_sections").select("*").eq("element_id", args.element).order("section_index").execute()
        stored_sections = sections_result.data if sections_result.data else []
        
        if stored_sections:
            print(f"  Found {len(stored_sections)} sections in database - using stored sections")
            # Convert stored sections to format expected by assessment functions
            sections = [
                {
                    "header": sec.get("section_header", ""),
                    "level": sec.get("section_level", 1),
                    "content": sec.get("section_content", ""),
                    "index": sec.get("section_index", 0),
                    "path": sec.get("section_path", "")
                }
                for sec in stored_sections
            ]
            # Always use chunked strategy when sections are stored
            use_chunked = True
        else:
            print("  No stored sections found - parsing note...")
            sections = split_note_into_sections(note_content)
            print(f"  Parsed {len(sections)} sections")
            # Decide on strategy based on note length
            use_chunked = note_length > MAX_TOTAL_LENGTH
        
        # Decide on strategy
        if not use_chunked:
            print("  Using simple assessment (note is small enough)")
            # Use simple assessment from assess_coverage_ai.py
            from core.execution.primary_store.assess_coverage_ai import assess_coverage_with_ai
            assessment = assess_coverage_with_ai(openai_client, element, note_content)
        else:
            print("  Using chunked assessment")
            
            # First pass: Assess structure
            print("  Pass 1: Assessing structure...")
            structure_assessment = assess_note_structure(openai_client, element, sections)

            if not structure_assessment:
                print("  WARNING: Failed to assess structure, using fallback", file=sys.stderr)
                structure_assessment = build_fallback_structure_assessment(sections, element)

            
            print(f"    Structure score: {structure_assessment.get('structure_score', 0)}/100")
            
            # Second pass: Assess key sections in detail
            recommended_focus = structure_assessment.get("recommended_focus", [])
            section_mapping = structure_assessment.get("section_mapping", [])
            
            # Determine which sections to assess
            sections_to_assess = recommended_focus[:args.max_sections]
            if not sections_to_assess:
                # Fallback: assess all sections that need deep review
                sections_to_assess = [
                    i for i, mapping in enumerate(section_mapping)
                    if mapping.get("needs_deep_review", False)
                ][:args.max_sections]
            
            if not sections_to_assess:
                # Fallback: assess first few sections
                sections_to_assess = list(range(min(len(sections), args.max_sections)))
            
            print(f"  Pass 2: Assessing {len(sections_to_assess)} sections in detail...")
            section_assessments = []
            
            for idx in sections_to_assess:
                if idx >= len(sections):
                    continue
                
                section = sections[idx]
                safe_print(f"    Assessing section {idx+1}/{len(sections_to_assess)}: {section['header'][:50]}...")

                
                # Get sub-points this section should cover
                sub_points_to_check = []
                if idx < len(section_mapping):
                    sub_points_to_check = section_mapping[idx].get("covers_sub_points", [])
                
                section_ass = assess_section_detail(
                    openai_client,
                    element,
                    section,
                    sub_points_to_check
                )
                
                if section_ass:
                    section_assessments.append(section_ass)
            
            # Synthesize assessment
            print("  Synthesizing final assessment...")
            assessment = synthesize_assessment(
                openai_client,
                element,
                structure_assessment,
                section_assessments
            )
        
        if not assessment:
            print("  ERROR: Failed to generate assessment", file=sys.stderr)
            sys.exit(1)
        
        # Display results (same as assess_coverage_ai.py)
        import io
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
            
            assessment_file = output_dir / f"{args.element}_coverage_assessment_smart.json"
            
            assessment_data = {
                "element_id": args.element,
                "assessed_at": datetime.now().isoformat(),
                "assessment": assessment,
                "element_title": element.get("title", ""),
                "note_version": note.get("version", 1),
                "note_length": note_length,
                "strategy": "chunked" if note_length > MAX_TOTAL_LENGTH else "simple"
            }
            
            with open(assessment_file, 'w', encoding='utf-8') as f:
                json.dump(assessment_data, f, indent=2, ensure_ascii=False)
            
            print(f"\n[OK] Saved assessment to: {assessment_file}")
        
        # Update database if requested (same as assess_coverage_ai.py)
        if args.update_db:
            try:
                note_metadata = note.get("metadata", {}) or {}
                note_metadata["coverage_assessment"] = {
                    "assessed_at": datetime.now().isoformat(),
                    "overall_score": assessment.get("overall_score", 0),
                    "thoroughness_score": assessment.get("thoroughness_score", 0),
                    "clarity_score": assessment.get("clarity_score", 0),
                    "succinctness_score": assessment.get("succinctness_score", 0),
                    "improvements_count": len(improvements),
                    "strategy": "chunked" if note_length > MAX_TOTAL_LENGTH else "simple"
                }
                
                supabase.table("primary_store_notes").update({
                    "metadata": note_metadata
                }).eq("element_id", args.element).execute()
                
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
        
        print(f"\n[OK] Smart coverage assessment complete for element {args.element}")
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        lock.release()


if __name__ == "__main__":
    main()
