#!/usr/bin/env python3
"""
Automated assessment and improvement pipeline for PrimaryStore notes.

Runs assessment, applies high-priority improvements, re-assesses, and saves
consolidated assessment results.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Dict, Optional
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

# Import assessment function
try:
    from .assess_coverage_ai import assess_coverage_with_ai
except ImportError:
    try:
        from core.execution.primary_store.assess_coverage_ai import assess_coverage_with_ai
    except ImportError:
        assess_coverage_with_ai = None

# Try to load dotenv
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import os

# Import utilities
try:
    from .utils import LockFile, check_model_before_api_call, get_lock_path, ensure_utf8_output
except ImportError:
    try:
        from core.execution.primary_store.utils import LockFile, check_model_before_api_call, get_lock_path, ensure_utf8_output
    except ImportError:
        utils_path = Path(__file__).parent
        sys.path.insert(0, str(utils_path))
        from utils import LockFile, check_model_before_api_call, get_lock_path, ensure_utf8_output

SCRIPT_NAME = "assess_and_improve_pipeline"


def load_consolidated_assessments(assessments_dir: Path, section: str) -> Dict:
    """Load consolidated assessments file for a section."""
    consolidated_file = assessments_dir / f"element_{section}_assessments.json"
    
    if consolidated_file.exists():
        try:
            with open(consolidated_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"  WARNING: Failed to load consolidated assessments: {e}", file=sys.stderr)
    
    # Return empty structure
    return {
        "section": section,
        "last_updated": datetime.now().isoformat(),
        "assessments": {}
    }


def save_consolidated_assessments(assessments_dir: Path, section: str, data: Dict):
    """Save consolidated assessments file for a section."""
    assessments_dir.mkdir(parents=True, exist_ok=True)
    consolidated_file = assessments_dir / f"element_{section}_assessments.json"
    
    data["last_updated"] = datetime.now().isoformat()
    
    try:
        with open(consolidated_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print(f"[OK] Saved consolidated assessments to: {consolidated_file}")
    except Exception as e:
        print(f"  WARNING: Failed to save consolidated assessments: {e}", file=sys.stderr)


def run_smart_assessment_fallback(
    element_id: str,
    course: str,
    assessments_dir: Path
) -> Optional[Dict]:
    """Run assess_coverage_smart.py and return its assessment payload."""
    script_path = Path(__file__).parent / "assess_coverage_smart.py"
    if not script_path.exists():
        print("  WARNING: assess_coverage_smart.py not found", file=sys.stderr)
        return None

    cmd = [
        sys.executable,
        str(script_path),
        "--element",
        element_id,
        "--course",
        course,
        "--output-dir",
        str(assessments_dir)
    ]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print("  WARNING: Smart assessment failed", file=sys.stderr)
            if result.stderr:
                print(result.stderr.strip(), file=sys.stderr)
            return None
    except Exception as e:
        print(f"  WARNING: Smart assessment subprocess error: {e}", file=sys.stderr)
        return None

    assessment_file = assessments_dir / f"{element_id}_coverage_assessment_smart.json"
    if not assessment_file.exists():
        print("  WARNING: Smart assessment file not found", file=sys.stderr)
        return None

    try:
        with open(assessment_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("assessment")
    except Exception as e:
        print(f"  WARNING: Failed to read smart assessment file: {e}", file=sys.stderr)
        return None


def run_assessment_and_improvement(
    element_id: str,
    course: str,
    assessments_dir: Path,
    max_iterations: int = 1,
    time_budget_minutes: int = 20
) -> Dict:
    """
    Run assessment, apply high-priority improvements, and re-assess.
    
    **Stopping Conditions (prevents infinite loops):**
    1. Hard limit: max_iterations (default: 1)
    2. No high-priority improvements found
    3. Score >= 90/100 (excellent quality)
    4. Any error during assessment or improvement
    
    Returns final assessment data.
    """
    import subprocess
    
    section = element_id.split('.')[0]
    consolidated = load_consolidated_assessments(assessments_dir, section)
    
    print(f"\n{'='*60}")
    print(f"ASSESSMENT & IMPROVEMENT PIPELINE FOR ELEMENT {element_id}")
    print(f"{'='*60}\n")
    print(f"Max iterations: {max_iterations} (will stop after {max_iterations} improvement cycle(s))\n")

    start_time = time.time()
    
    iteration = 0
    final_assessment = None
    
    while iteration < max_iterations:
        if (time.time() - start_time) > time_budget_minutes * 60:
            print(f"\n  [OK] Time budget reached ({time_budget_minutes} min). Stopping.")
            break
        iteration += 1
        print(f"\n--- Iteration {iteration}/{max_iterations} ---\n")
        
        # Step 1: Run assessment
        print(f"[{iteration}.1] Running coverage assessment...")
        assessment_file = assessments_dir / f"{element_id}_coverage_assessment.json"
        
        try:
            # Get element and note data first
            supabase_url = os.getenv("SUPABASE_URL")
            supabase_key = os.getenv("SUPABASE_KEY")
            if not supabase_url or not supabase_key:
                print("  ERROR: SUPABASE_URL and SUPABASE_KEY must be set", file=sys.stderr)
                break
            
            supabase = create_client(supabase_url, supabase_key)
            
            openai_key = os.getenv("OPENAI_API_KEY")
            if not openai_key:
                print("  ERROR: OPENAI_API_KEY must be set", file=sys.stderr)
                break
            openai_client = OpenAI(api_key=openai_key)
            
            # Fetch element and note
            element_result = supabase.table("syllabus_elements").select("*").eq("element_id", element_id).execute()
            if not element_result.data:
                print(f"  ERROR: Element {element_id} not found", file=sys.stderr)
                break
            element = element_result.data[0]
            
            note_result = supabase.table("primary_store_notes").select("*").eq("element_id", element_id).execute()
            if not note_result.data:
                print(f"  ERROR: No note found for element {element_id}", file=sys.stderr)
                break
            note = note_result.data[0]
            note_content = note.get("content_md", "")
            
            if not note_content:
                print(f"  ERROR: Note content is empty", file=sys.stderr)
                break
            
            # Run assessment directly (avoid lock file conflicts)
            # Import assessment function
            assess_func = None
            try:
                from core.execution.primary_store.assess_coverage_ai import assess_coverage_with_ai as assess_func
            except ImportError:
                try:
                    assess_path = Path(__file__).parent / "assess_coverage_ai.py"
                    import importlib.util
                    spec = importlib.util.spec_from_file_location("assess_coverage_ai", assess_path)
                    assess_module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(assess_module)
                    assess_func = assess_module.assess_coverage_with_ai
                except Exception as e:
                    print(f"  ERROR: Failed to import assess_coverage_with_ai: {e}", file=sys.stderr)
                    break
            
            if not assess_func:
                print(f"  ERROR: Could not import assessment function", file=sys.stderr)
                break
            
            assessment, usage_data = assess_func(openai_client, element, note_content)
            if not assessment:
                print("  WARNING: Standard assessment failed; trying smart assessment fallback...", file=sys.stderr)
                assessment = run_smart_assessment_fallback(element_id, course, assessments_dir)
                usage_data = None
            
            # Track cost if usage_data available
            try:
                try:
                    from core.execution.primary_store.element_cost_tracker import get_tracker
                except ImportError:
                    element_tracker_path = Path(__file__).parent / "element_cost_tracker.py"
                    import importlib.util
                    spec = importlib.util.spec_from_file_location("element_cost_tracker", element_tracker_path)
                    element_tracker_module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(element_tracker_module)
                    get_tracker = element_tracker_module.get_tracker
                
                notes_dir = Path(f"courses/{course}/output/notes")
                cost_tracker = get_tracker(course=course, notes_dir=notes_dir)
                
                if usage_data:
                    cost_tracker.add_chat_completion(
                        element_id=element_id,
                        model="gpt-5-mini",
                        input_tokens=usage_data["input_tokens"],
                        output_tokens=usage_data["output_tokens"],
                        operation="coverage_assessment"
                    )
                cost_tracker.save()
            except Exception:
                pass  # Non-critical
            
            if not assessment:
                print(f"  ERROR: Assessment failed", file=sys.stderr)
                break
            
            overall_score = assessment.get("overall_score", 0)
            improvements = assessment.get("improvements", [])
            high_priority = [imp for imp in improvements if imp.get("priority", "").lower() == "high"]
            
            print(f"  Score: {overall_score}/100")
            print(f"  High-priority improvements: {len(high_priority)}")
            
            # Save assessment file
            assessment_data = {
                "element_id": element_id,
                "assessed_at": datetime.now().isoformat(),
                "assessment": assessment,
                "element_title": element.get("title", ""),
                "note_version": note.get("version", 1)
            }
            
            with open(assessment_file, 'w', encoding='utf-8') as f:
                json.dump(assessment_data, f, indent=2, ensure_ascii=False)
            
            # Update database with assessment
            try:
                note_metadata = note.get("metadata", {}) or {}
                note_metadata["coverage_assessment"] = {
                    "assessed_at": datetime.now().isoformat(),
                    "overall_score": overall_score,
                    "thoroughness_score": assessment.get("thoroughness_score", 0),
                    "clarity_score": assessment.get("clarity_score", 0),
                    "succinctness_score": assessment.get("succinctness_score", 0),
                    "improvements_count": len(improvements)
                }
                
                supabase.table("primary_store_notes").update({
                    "metadata": note_metadata
                }).eq("element_id", element_id).execute()
                
                # Update syllabus_elements status
                if overall_score >= 80:
                    status = "covered"
                elif overall_score >= 60:
                    status = "partial"
                else:
                    status = "needs_sources"
                
                supabase.table("syllabus_elements").update({
                    "status": status,
                    "coverage_score": int(round(overall_score))
                }).eq("element_id", element_id).execute()
            except Exception as e:
                print(f"  WARNING: Failed to update database: {e}", file=sys.stderr)
            
            # Don't save assessment yet - we'll save the post-improvement assessment
            final_assessment = assessment_data
            
            # Step 2: Apply high-priority improvements if any
            # STOPPING CONDITIONS (prevents infinite loops):
            if not high_priority:
                print(f"\n  [OK] No high-priority improvements found. Stopping at iteration {iteration}.")
                # Save assessment since no improvements will be applied
                consolidated["assessments"][element_id] = {
                    "iteration": iteration,
                    "assessed_at": assessment_data.get("assessed_at", datetime.now().isoformat()),
                    "assessment": assessment,
                    "note_version": assessment_data.get("note_version", note.get("version", 1))
                }
                save_consolidated_assessments(assessments_dir, section, consolidated)
                break
            
            if overall_score >= 90:
                print(f"\n  [OK] Score >=90/100 (excellent quality). Stopping improvements.")
                # Save assessment since no improvements will be applied
                consolidated["assessments"][element_id] = {
                    "iteration": iteration,
                    "assessed_at": assessment_data.get("assessed_at", datetime.now().isoformat()),
                    "assessment": assessment,
                    "note_version": assessment_data.get("note_version", note.get("version", 1))
                }
                save_consolidated_assessments(assessments_dir, section, consolidated)
                break
            
            print(f"\n[{iteration}.2] Applying {len(high_priority)} high-priority improvements...")
            
            try:
                # Import improvement function directly
                try:
                    from core.execution.notes.improve_note_from_feedback import improve_note_with_feedback
                except ImportError:
                    improve_path = Path(__file__).parent.parent / "notes" / "improve_note_from_feedback.py"
                    import importlib.util
                    spec = importlib.util.spec_from_file_location("improve_note_from_feedback", improve_path)
                    improve_module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(improve_module)
                    improve_note_with_feedback = improve_module.improve_note_with_feedback
                
                # Apply improvements
                improved_note, usage_data_improve = improve_note_with_feedback(
                    openai_client,
                    element,
                    note_content,
                    assessment,
                    priority_filter="high"
                )
                
                if not improved_note:
                    print(f"  ERROR: Improvement failed", file=sys.stderr)
                    break
                
                # Update note in database
                current_version = note.get("version", 1)
                new_version = current_version + 1
                
                # Backup if needed
                backup_metadata = note.get("metadata", {}) or {}
                if "backups" not in backup_metadata:
                    backup_metadata["backups"] = []
                backup_metadata["backups"].append({
                    "version": current_version,
                    "content": note_content,
                    "backed_up_at": datetime.now().isoformat(),
                    "reason": "pre_improvement"
                })
                
                updated_metadata = note.get("metadata", {}) or {}
                updated_metadata["last_improved_at"] = datetime.now().isoformat()
                updated_metadata["improvement_priority_filter"] = "high"
                updated_metadata["backups"] = backup_metadata.get("backups", [])
                
                supabase.table("primary_store_notes").update({
                    "content_md": improved_note,
                    "version": new_version,
                    "metadata": updated_metadata,
                    "status": "draft",
                    "updated_at": datetime.now().isoformat()
                }).eq("element_id", element_id).execute()
                
                # Save improved note to file
                import re
                title_slug = element.get("title", "").lower()[:50]
                title_slug = re.sub(r'[^a-z0-9]+', '_', title_slug)
                section_id = element_id.split('.')[0]
                notes_dir = Path(f"courses/{course}/output/notes")
                element_dir = notes_dir / f"element_{section_id}"
                element_dir.mkdir(parents=True, exist_ok=True)
                filename = f"{element_id}_{title_slug}.md"
                note_path = element_dir / filename
                
                with open(note_path, 'w', encoding='utf-8') as f:
                    f.write(improved_note)
                
                print(f"  [OK] Improvements applied (version {new_version})")
                
                # Track cost
                try:
                    try:
                        from core.execution.primary_store.element_cost_tracker import get_tracker
                    except ImportError:
                        element_tracker_path = Path(__file__).parent / "element_cost_tracker.py"
                        import importlib.util
                        spec = importlib.util.spec_from_file_location("element_cost_tracker", element_tracker_path)
                        element_tracker_module = importlib.util.module_from_spec(spec)
                        spec.loader.exec_module(element_tracker_module)
                        get_tracker = element_tracker_module.get_tracker
                    
                    cost_tracker = get_tracker(course=course, notes_dir=notes_dir)
                    if usage_data_improve:
                        cost_tracker.add_chat_completion(
                            element_id=element_id,
                            model="gpt-5-mini",
                            input_tokens=usage_data_improve["input_tokens"],
                            output_tokens=usage_data_improve["output_tokens"],
                            operation="note_improvement"
                        )
                    cost_tracker.save()
                except Exception:
                    pass  # Non-critical
                
                # Re-parse sections
                print(f"\n[{iteration}.3] Re-parsing sections...")
                try:
                    try:
                        from ..notes.parse_and_store_note_sections import (
                            parse_note_into_sections,
                            generate_embeddings_for_sections,
                            store_sections_in_database
                        )
                    except ImportError:
                        try:
                            from core.execution.notes.parse_and_store_note_sections import (
                                parse_note_into_sections,
                                generate_embeddings_for_sections,
                                store_sections_in_database
                            )
                        except ImportError:
                            module_path = Path(__file__).parent.parent / "notes" / "parse_and_store_note_sections.py"
                            import importlib.util
                            spec = importlib.util.spec_from_file_location("parse_and_store_note_sections", module_path)
                            module = importlib.util.module_from_spec(spec)
                            spec.loader.exec_module(module)
                            parse_note_into_sections = module.parse_note_into_sections
                            generate_embeddings_for_sections = module.generate_embeddings_for_sections
                            store_sections_in_database = module.store_sections_in_database
                    
                    sections = parse_note_into_sections(improved_note)
                    if sections:
                        embeddings, emb_usage_data = generate_embeddings_for_sections(openai_client, sections)
                        if embeddings and len(embeddings) == len(sections):
                            stored_count = store_sections_in_database(
                                supabase,
                                element_id,
                                note.get("note_id"),
                                sections,
                                embeddings
                            )
                            print(f"  [OK] Re-parsed {stored_count} sections")
                            
                            # Track embedding cost
                            try:
                                cost_tracker = get_tracker(course=course, notes_dir=notes_dir)
                                if emb_usage_data:
                                    cost_tracker.add_embedding(
                                        element_id=element_id,
                                        tokens=emb_usage_data["tokens"],
                                        operation="section_embeddings"
                                    )
                                cost_tracker.save()
                            except Exception:
                                pass
                except Exception as e:
                    print(f"  WARNING: Section parsing failed (non-critical): {e}", file=sys.stderr)
                
                # Update note_content for next iteration (if any)
                note_content = improved_note
                note = supabase.table("primary_store_notes").select("*").eq("element_id", element_id).execute().data[0]
                
                # Re-assess after improvements to get post-improvement score
                print(f"\n[{iteration}.4] Re-assessing after improvements...")
                try:
                    assessment_after, usage_data_after = assess_func(openai_client, element, improved_note)
                    
                    if assessment_after:
                        overall_score_after = assessment_after.get("overall_score", 0)
                        print(f"  Post-improvement score: {overall_score_after}/100")
                        
                        # Track cost
                        try:
                            try:
                                from core.execution.primary_store.element_cost_tracker import get_tracker
                            except ImportError:
                                element_tracker_path = Path(__file__).parent / "element_cost_tracker.py"
                                import importlib.util
                                spec = importlib.util.spec_from_file_location("element_cost_tracker", element_tracker_path)
                                element_tracker_module = importlib.util.module_from_spec(spec)
                                spec.loader.exec_module(element_tracker_module)
                                get_tracker = element_tracker_module.get_tracker
                            
                            cost_tracker = get_tracker(course=course, notes_dir=notes_dir)
                            if usage_data_after:
                                cost_tracker.add_chat_completion(
                                    element_id=element_id,
                                    model="gpt-5-mini",
                                    input_tokens=usage_data_after["input_tokens"],
                                    output_tokens=usage_data_after["output_tokens"],
                                    operation="coverage_assessment"
                                )
                            cost_tracker.save()
                        except Exception:
                            pass
                        
                        # Save POST-IMPROVEMENT assessment to consolidated file
                        assessment_data_after = {
                            "element_id": element_id,
                            "assessed_at": datetime.now().isoformat(),
                            "assessment": assessment_after,
                            "element_title": element.get("title", ""),
                            "note_version": new_version
                        }
                        
                        consolidated["assessments"][element_id] = {
                            "iteration": iteration,
                            "assessed_at": assessment_data_after.get("assessed_at", datetime.now().isoformat()),
                            "assessment": assessment_after,
                            "note_version": new_version
                        }
                        save_consolidated_assessments(assessments_dir, section, consolidated)
                        
                        # Update final assessment
                        final_assessment = assessment_data_after
                        
                        # Update database with post-improvement assessment
                        try:
                            note_metadata_after = note.get("metadata", {}) or {}
                            note_metadata_after["coverage_assessment"] = {
                                "assessed_at": datetime.now().isoformat(),
                                "overall_score": overall_score_after,
                                "thoroughness_score": assessment_after.get("thoroughness_score", 0),
                                "clarity_score": assessment_after.get("clarity_score", 0),
                                "succinctness_score": assessment_after.get("succinctness_score", 0),
                                "improvements_count": len(assessment_after.get("improvements", [])),
                                "post_improvement": True
                            }
                            
                            supabase.table("primary_store_notes").update({
                                "metadata": note_metadata_after
                            }).eq("element_id", element_id).execute()
                            
                            # Update syllabus_elements status
                            if overall_score_after >= 80:
                                status = "covered"
                            elif overall_score_after >= 60:
                                status = "partial"
                            else:
                                status = "needs_sources"
                            
                            supabase.table("syllabus_elements").update({
                                "status": status,
                                "coverage_score": int(round(overall_score_after))
                            }).eq("element_id", element_id).execute()
                        except Exception as e:
                            print(f"  WARNING: Failed to update database: {e}", file=sys.stderr)
                    else:
                        print(f"  WARNING: Re-assessment failed, saving pre-improvement assessment")
                        # Fallback: save pre-improvement assessment
                        consolidated["assessments"][element_id] = {
                            "iteration": iteration,
                            "assessed_at": assessment_data.get("assessed_at", datetime.now().isoformat()),
                            "assessment": assessment,
                            "note_version": new_version
                        }
                        save_consolidated_assessments(assessments_dir, section, consolidated)
                except Exception as e:
                    print(f"  WARNING: Re-assessment failed: {e}", file=sys.stderr)
                    # Fallback: save pre-improvement assessment
                    consolidated["assessments"][element_id] = {
                        "iteration": iteration,
                        "assessed_at": assessment_data.get("assessed_at", datetime.now().isoformat()),
                        "assessment": assessment,
                        "note_version": new_version
                    }
                    save_consolidated_assessments(assessments_dir, section, consolidated)
                
                # Safety check: Stop after applying improvements if we've reached max_iterations
                if iteration >= max_iterations:
                    print(f"\n  [OK] Applied improvements. Reached max_iterations ({max_iterations}). Stopping.")
                    break
                
            except Exception as e:
                print(f"  ERROR: Improvement step failed: {e}", file=sys.stderr)
                import traceback
                traceback.print_exc()
                break
        
        except Exception as e:
            print(f"  ERROR: Assessment step failed: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc()
            break
    
    return final_assessment


def main():
    ensure_utf8_output()
    parser = argparse.ArgumentParser(description="Automated assessment and improvement pipeline")
    parser.add_argument("--element", required=True, help="Element ID (e.g., '1.3')")
    parser.add_argument("--course", default="erci", help="Course name")
    parser.add_argument("--output-dir", default="courses/erci/tmp/primary_store/assessments", help="Output directory for assessments")
    parser.add_argument("--max-iterations", type=int, default=1, help="Maximum improvement iterations (default: 1, stops after 1 improvement cycle)")
    parser.add_argument("--time-budget-minutes", type=int, default=20, help="Time budget in minutes before stopping (default: 20)")
    
    args = parser.parse_args()
    
    assessments_dir = Path(args.output_dir)
    assessments_dir.mkdir(parents=True, exist_ok=True)
    
    # Run pipeline
    final_assessment = run_assessment_and_improvement(
        element_id=args.element,
        course=args.course,
        assessments_dir=assessments_dir,
        max_iterations=args.max_iterations,
        time_budget_minutes=args.time_budget_minutes
    )
    
    if final_assessment:
        overall_score = final_assessment.get("assessment", {}).get("overall_score", 0)
        print(f"\n{'='*60}")
        print(f"FINAL RESULT: Element {args.element} - Score: {overall_score}/100")
        print(f"{'='*60}\n")
    else:
        print(f"\n  ERROR: Pipeline did not complete successfully", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
