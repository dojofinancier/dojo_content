#!/usr/bin/env python3
"""
Improve notes based on AI coverage assessment feedback.

Takes assessment recommendations and uses AI to improve the notes accordingly.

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
        utils_path = Path(__file__).parent.parent / "primary_store"
        sys.path.insert(0, str(utils_path))
        from utils import LockFile, check_model_before_api_call, get_lock_path

SCRIPT_NAME = "improve_note_from_feedback"


def improve_note_with_feedback(
    openai_client: OpenAI,
    element: Dict,
    current_note: str,
    assessment: Dict,
    priority_filter: Optional[str] = None
) -> str:
    """
    Use AI to improve notes based on assessment feedback.
    
    Args:
        priority_filter: Only apply improvements with this priority ("high", "medium", "low", or None for all)
    """
    element_id = element.get("element_id", "")
    title = element.get("title", "")
    description = element.get("description", "")
    sub_points = element.get("sub_points", [])
    
    improvements = assessment.get("improvements", [])
    
    # Filter by priority if specified
    if priority_filter:
        improvements = [imp for imp in improvements if imp.get("priority", "").lower() == priority_filter.lower()]
    
    if not improvements:
        print(f"  No improvements to apply (filter: {priority_filter})")
        return current_note
    
    # Build improvements list
    improvements_text = "\n".join([
        f"{i+1}. [{imp.get('priority', 'medium').upper()}] {imp.get('category', 'other')}"
        f"{' - Section: ' + imp.get('section', '') if imp.get('section') else ''}\n"
        f"   {imp.get('recommendation', '')}"
        for i, imp in enumerate(improvements)
    ])
    
    # Build prompt
    prompt = f"""Tu es un expert en rédaction pédagogique pour la réglementation des valeurs mobilières au Canada.

AMÉLIORE les notes suivantes en appliquant les recommandations fournies.

ÉLÉMENT: {element_id} - {title}

DESCRIPTION: {description}

SOUS-POINTS À COUVRIR:
{chr(10).join(f"- {sp}" for sp in sub_points) if sub_points else "Aucun sous-point spécifique"}

NOTES ACTUELLES:
{current_note}

RECOMMANDATIONS D'AMÉLIORATION:
{improvements_text}

SCORES ACTUELS:
- Thoroughness: {assessment.get('thoroughness_score', 0)}/100
- Clarity: {assessment.get('clarity_score', 0)}/100
- Succinctness: {assessment.get('succinctness_score', 0)}/100

INSTRUCTIONS:
1. Applique TOUTES les recommandations listées ci-dessus
2. Améliore les notes en conservant leur structure générale
3. Assure-toi que tous les sous-points sont couverts
4. Améliore la clarté et la concision selon les recommandations
5. Conserve les exemples existants s'ils sont pertinents
6. Ajoute des exemples si recommandé
7. Corrige les ambiguïtés ou confusions identifiées
8. Supprime les redondances inutiles
9. Améliore la structure si nécessaire

IMPORTANT:
- Ne change PAS le format markdown de base
- Conserve les sections existantes (Résumé, Objectifs, Contenu détaillé, etc.)
- Améliore le contenu, ne le réécris pas complètement
- Les notes améliorées doivent être en français
- Longueur cible: 2000-3500 mots (ou similaire à la version actuelle)

Génère maintenant les notes améliorées:"""

    # Check model before API call
    model = "gpt-5-mini"
    check_model_before_api_call(model, "improve_note_from_feedback")
    
    # GPT-5 models only support default temperature (1.0)
    api_params = {
        "model": model,
        "messages": [
            {"role": "system", "content": "Tu es un expert en rédaction pédagogique. Tu améliores des notes de cours en français en conservant leur structure et en appliquant des recommandations spécifiques."},
            {"role": "user", "content": prompt}
        ],
        "max_completion_tokens": 10000  # Allow for comprehensive improvements
    }
    
    try:
        response = openai_client.chat.completions.create(**api_params)
        
        improved_note = response.choices[0].message.content
        
        # Return usage data for tracking
        usage_data = None
        if hasattr(response, 'usage') and response.usage:
            usage_data = {
                "input_tokens": response.usage.prompt_tokens,
                "output_tokens": response.usage.completion_tokens,
                "total_tokens": response.usage.total_tokens
            }
        
        return improved_note, usage_data
        
    except Exception as e:
        print(f"  ERROR: Failed to improve note: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return None, None


def main():
    parser = argparse.ArgumentParser(description="Improve notes based on AI coverage assessment feedback")
    parser.add_argument("--element", required=True, help="Element ID to improve (e.g., '1.1')")
    parser.add_argument("--assessment-file", help="Path to assessment JSON file (if not provided, will fetch from database)")
    parser.add_argument("--priority", choices=["high", "medium", "low"], help="Only apply improvements with this priority (default: all)")
    parser.add_argument("--output-dir", help="Output directory for improved notes (optional)")
    parser.add_argument("--update-db", action="store_true", help="Update database with improved note")
    parser.add_argument("--backup", action="store_true", help="Create backup of original note before updating")
    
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
    output_dir = Path(args.output_dir) if args.output_dir else Path(f"courses/erci/output/notes")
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
        current_note = note.get("content_md", "")
        current_version = note.get("version", 1)
        
        if not current_note:
            print(f"Error: Note content is empty for element {args.element}", file=sys.stderr)
            sys.exit(1)
        
        print(f"  Current note length: {len(current_note)} characters")
        print(f"  Current version: {current_version}")
        
        # Load assessment
        if args.assessment_file:
            print(f"Loading assessment from file: {args.assessment_file}")
            with open(args.assessment_file, 'r', encoding='utf-8') as f:
                assessment_data = json.load(f)
            assessment = assessment_data.get("assessment", {})
        else:
            # Try to get assessment from note metadata
            print("Fetching assessment from note metadata...")
            metadata = note.get("metadata", {}) or {}
            coverage_assessment = metadata.get("coverage_assessment", {})
            
            if not coverage_assessment:
                print("  WARNING: No assessment found in metadata. Run assess_coverage_ai.py first.", file=sys.stderr)
                sys.exit(1)
            
            # We need the full assessment with improvements, not just scores
            # For now, require assessment file
            print("  ERROR: Full assessment with improvements not available in metadata.", file=sys.stderr)
            print("  Please provide --assessment-file", file=sys.stderr)
            sys.exit(1)
        
        improvements = assessment.get("improvements", [])
        if not improvements:
            print("  No improvements found in assessment")
            sys.exit(0)
        
        print(f"  Found {len(improvements)} improvement recommendations")
        if args.priority:
            filtered = [imp for imp in improvements if imp.get("priority", "").lower() == args.priority.lower()]
            print(f"  Applying {len(filtered)} improvements with priority '{args.priority}'")
        else:
            print(f"  Applying all {len(improvements)} improvements")
        
        print()
        
        # Initialize element cost tracker
        try:
            try:
                from core.execution.primary_store.element_cost_tracker import get_tracker
            except ImportError:
                # Fallback: try relative import
                element_tracker_path = Path(__file__).parent.parent / "primary_store" / "element_cost_tracker.py"
                import importlib.util
                spec = importlib.util.spec_from_file_location("element_cost_tracker", element_tracker_path)
                element_tracker_module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(element_tracker_module)
                get_tracker = element_tracker_module.get_tracker
            notes_dir = Path(args.output_dir) if args.output_dir else Path(f"courses/erci/output/notes")
            cost_tracker = get_tracker(course="erci", notes_dir=notes_dir)
        except Exception as e:
            print(f"  WARNING: Could not import element cost tracker: {e}", file=sys.stderr)
            cost_tracker = None
        
        # Improve note
        print("Improving note with AI (gpt-5-mini)...")
        improved_note, usage_data = improve_note_with_feedback(
            openai_client,
            element,
            current_note,
            assessment,
            priority_filter=args.priority
        )
        
        if not improved_note:
            print("  ERROR: Failed to improve note", file=sys.stderr)
            sys.exit(1)
        
        print(f"  Improved note length: {len(improved_note)} characters")
        print(f"  Change: {len(improved_note) - len(current_note):+d} characters")
        
        # Track token usage
        if cost_tracker and usage_data:
            cost_tracker.add_chat_completion(
                element_id=args.element,
                model="gpt-5-mini",
                input_tokens=usage_data["input_tokens"],
                output_tokens=usage_data["output_tokens"],
                operation="note_improvement"
            )
            print(f"  Token usage: {usage_data['input_tokens']:,} in + {usage_data['output_tokens']:,} out = {usage_data['total_tokens']:,} total")
        
        # Save improved note (replaces original file)
        # Try to find original file path from database or use standard location
        import re
        title_slug = element.get("title", "").lower()[:50]
        title_slug = re.sub(r'[^a-z0-9]+', '_', title_slug)
        section_id = args.element.split('.')[0]
        
        if args.output_dir:
            output_dir = Path(args.output_dir)
        else:
            # Default output directory (infer course from element or use default)
            # Try to infer from element metadata or use default
            course = element.get("course_id", "erci")  # Default to erci for ERCI course
            output_dir = Path(f"courses/{course}/output/notes")
        
        output_dir.mkdir(parents=True, exist_ok=True)
        element_dir = output_dir / f"element_{section_id}"
        element_dir.mkdir(parents=True, exist_ok=True)
        
        # Use same filename as original (replaces the file)
        filename = f"{args.element}_{title_slug}.md"
        note_path = element_dir / filename
        
        with open(note_path, 'w', encoding='utf-8') as f:
            f.write(improved_note)
        
        print(f"[OK] Saved improved note to: {note_path} (replaced original file)")
        
        # Update database if requested
        if args.update_db:
            try:
                # Backup if requested
                if args.backup:
                    backup_metadata = note.get("metadata", {}) or {}
                    if "backups" not in backup_metadata:
                        backup_metadata["backups"] = []
                    
                    backup_metadata["backups"].append({
                        "version": current_version,
                        "content": current_note,
                        "backed_up_at": datetime.now().isoformat(),
                        "reason": "pre_improvement"
                    })
                    
                    # Store backup in metadata (truncated if too large)
                    # Note: For large notes, consider storing backups separately
                    supabase.table("primary_store_notes").update({
                        "metadata": backup_metadata
                    }).eq("element_id", args.element).execute()
                    
                    print(f"[OK] Created backup of version {current_version}")
                
                # Update note
                new_version = current_version + 1
                updated_metadata = note.get("metadata", {}) or {}
                updated_metadata["last_improved_at"] = datetime.now().isoformat()
                updated_metadata["improvement_priority_filter"] = args.priority
                
                supabase.table("primary_store_notes").update({
                    "content_md": improved_note,
                    "version": new_version,
                    "metadata": updated_metadata,
                    "status": "draft",  # Reset to draft for review
                    "updated_at": datetime.now().isoformat()
                }).eq("element_id", args.element).execute()
                
                print(f"[OK] Updated database with improved note (version {new_version})")
                print(f"     Status reset to 'draft' for review")
                
                # Re-parse and update sections in note_sections table
                try:
                    print("Re-parsing sections from improved note...")
                    from core.execution.notes.parse_and_store_note_sections import (
                        parse_note_into_sections,
                        generate_embeddings_for_sections,
                        store_sections_in_database
                    )
                    
                    sections = parse_note_into_sections(improved_note)
                    print(f"  Found {len(sections)} sections")
                    
                    if sections:
                        print("  Generating embeddings for updated sections...")
                        embeddings, emb_usage_data = generate_embeddings_for_sections(openai_client, sections)
                        
                        if embeddings and len(embeddings) == len(sections):
                            # Track embedding usage
                            if cost_tracker and emb_usage_data:
                                cost_tracker.add_embedding(
                                    element_id=args.element,
                                    tokens=emb_usage_data["tokens"],
                                    operation="section_embeddings"
                                )
                            
                            print("  Updating sections in database...")
                            stored_count = store_sections_in_database(
                                supabase,
                                args.element,
                                note.get("note_id"),
                                sections,
                                embeddings
                            )
                            print(f"  [OK] Updated {stored_count} sections in database")
                        else:
                            print("  WARNING: Failed to generate embeddings for sections", file=sys.stderr)
                    
                except ImportError:
                    print("  WARNING: Could not import section parsing functions. Run parse_and_store_note_sections.py separately.", file=sys.stderr)
                except Exception as e:
                    print(f"  WARNING: Failed to update sections: {e}", file=sys.stderr)
                    import traceback
                    traceback.print_exc()
                
            except Exception as e:
                print(f"  WARNING: Failed to update database: {e}", file=sys.stderr)
                import traceback
                traceback.print_exc()
        
        # Save cost tracker
        if cost_tracker:
            cost_tracker.save()
            totals = cost_tracker.get_totals()
            print(f"\n[OK] Cost tracking updated. Total: ${totals['total_cost']:.4f}")
        
        print(f"\n[OK] Note improvement complete for element {args.element}")
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        lock.release()


if __name__ == "__main__":
    main()
