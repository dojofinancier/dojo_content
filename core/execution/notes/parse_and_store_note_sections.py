#!/usr/bin/env python3
"""
Parse notes into sections and store them in the database.

Extracts sections from markdown notes (based on headers) and stores them
in the note_sections table with embeddings for semantic search.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import sys
import re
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

SCRIPT_NAME = "parse_and_store_note_sections"


def parse_note_into_sections(note_content: str) -> List[Dict[str, any]]:
    """
    Parse note into sections based on markdown headers.
    
    Returns list of sections with headers, content, levels, and paths.
    """
    sections = []
    lines = note_content.split('\n')
    
    current_section = None
    current_content = []
    current_level = 0
    current_path = []
    section_index = 0
    
    for line in lines:
        # Check for markdown headers (# ## ###)
        header_match = re.match(r'^(#{1,6})\s+(.+)$', line)
        
        if header_match:
            # Save previous section
            if current_section:
                sections.append({
                    "header": current_section,
                    "level": current_level,
                    "content": '\n'.join(current_content).strip(),
                    "index": section_index,
                    "path": " > ".join(current_path) if current_path else current_section
                })
                section_index += 1
            
            # Start new section
            current_level = len(header_match.group(1))
            current_section = header_match.group(2).strip()
            current_content = []
            
            # Update path based on header level
            # Remove deeper levels from path
            current_path = [p for p in current_path if sections and sections[-1].get("level", 0) < current_level]
            current_path.append(current_section)
        else:
            if current_section:
                current_content.append(line)
            else:
                # Content before first header - create intro section
                if not sections:
                    sections.append({
                        "header": "Introduction",
                        "level": 1,
                        "content": "",
                        "index": 0,
                        "path": "Introduction"
                    })
                    current_section = "Introduction"
                    current_level = 1
                    current_path = ["Introduction"]
                    section_index = 1
                sections[0]["content"] += line + '\n'
    
    # Save last section
    if current_section:
        sections.append({
            "header": current_section,
            "level": current_level,
            "content": '\n'.join(current_content).strip(),
            "index": section_index,
            "path": " > ".join(current_path) if current_path else current_section
        })
    
    return sections


def generate_embeddings_for_sections(
    openai_client: OpenAI,
    sections: List[Dict]
) -> List[List[float]]:
    """
    Generate embeddings for all sections.
    
    Uses text-embedding-3-small model.
    """
    # Prepare texts for embedding (header + content preview)
    texts = []
    for section in sections:
        # Combine header and first 500 chars of content for embedding
        text_for_embedding = f"{section['header']}\n{section['content'][:500]}"
        texts.append(text_for_embedding)
    
    try:
        response = openai_client.embeddings.create(
            model="text-embedding-3-small",
            input=texts
        )
        
        embeddings = [item.embedding for item in response.data]
        
        # Return usage data for tracking
        usage_data = None
        if hasattr(response, 'usage') and response.usage:
            usage_data = {
                "tokens": response.usage.total_tokens
            }
        
        return embeddings, usage_data
        
    except Exception as e:
        print(f"  ERROR: Failed to generate embeddings: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return [], None


def store_sections_in_database(
    supabase: Client,
    element_id: str,
    note_id: Optional[str],
    sections: List[Dict],
    embeddings: List[List[float]]
) -> int:
    """
    Store sections in note_sections table.
    
    Returns number of sections stored.
    """
    if len(sections) != len(embeddings):
        print(f"  WARNING: Mismatch between sections ({len(sections)}) and embeddings ({len(embeddings)})", file=sys.stderr)
        return 0
    
    # Delete existing sections for this element (if re-parsing)
    try:
        supabase.table("note_sections").delete().eq("element_id", element_id).execute()
    except Exception as e:
        print(f"  WARNING: Failed to delete existing sections: {e}", file=sys.stderr)
    
    # Prepare section records
    section_records = []
    for section, embedding in zip(sections, embeddings):
        # Calculate token count (rough estimate: chars / 4)
        token_count = len(section['content']) // 4
        
        section_record = {
            "element_id": element_id,
            "note_id": note_id,
            "section_header": section['header'],
            "section_content": section['content'],
            "section_index": section['index'],
            "section_level": section['level'],
            "section_path": section['path'],
            "embedding": embedding,
            "token_count": token_count,
            "metadata": {
                "word_count": len(section['content'].split()),
                "char_count": len(section['content']),
                "parsed_at": datetime.now().isoformat()
            }
        }
        section_records.append(section_record)
    
    # Insert sections in batches
    batch_size = 50
    stored_count = 0
    
    for i in range(0, len(section_records), batch_size):
        batch = section_records[i:i + batch_size]
        try:
            result = supabase.table("note_sections").insert(batch).execute()
            stored_count += len(batch)
        except Exception as e:
            print(f"  WARNING: Failed to insert batch {i//batch_size + 1}: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc()
    
    return stored_count


def main():
    parser = argparse.ArgumentParser(description="Parse notes into sections and store in database")
    parser.add_argument("--element", required=True, help="Element ID to parse (e.g., '1.1')")
    parser.add_argument("--course", default="erci", help="Course name")
    parser.add_argument("--all", action="store_true", help="Parse all notes with sections")
    parser.add_argument("--force", action="store_true", help="Re-parse even if sections already exist")
    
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
    output_dir = Path(f"courses/{args.course}/tmp/primary_store")
    lock_path = get_lock_path(SCRIPT_NAME, output_dir)
    lock = LockFile(lock_path, SCRIPT_NAME)
    
    if not lock.acquire():
        print(f"Error: Script already running. Lock file: {lock_path}", file=sys.stderr)
        sys.exit(1)
    
    try:
        if args.all:
            # Parse all notes
            print("Fetching all notes from database...")
            notes_result = supabase.table("primary_store_notes").select("*").execute()
            
            if not notes_result.data:
                print("No notes found in database", file=sys.stderr)
                sys.exit(0)
            
            notes = notes_result.data
            print(f"Found {len(notes)} notes to parse")
            
        else:
            # Parse single note
            print(f"Fetching note for element {args.element}...")
            note_result = supabase.table("primary_store_notes").select("*").eq("element_id", args.element).execute()
            
            if not note_result.data:
                print(f"Error: No note found for element {args.element}", file=sys.stderr)
                sys.exit(1)
            
            notes = note_result.data
        
        total_sections = 0
        cost_tracker = None
        
        for note in notes:
            element_id = note.get("element_id", "")
            note_id = note.get("note_id", "")
            note_content = note.get("content_md", "")
            
            if not note_content:
                print(f"  Skipping {element_id}: empty content")
                continue
            
            print(f"\nProcessing element {element_id}...")
            print(f"  Note length: {len(note_content)} characters")

            if not args.force:
                try:
                    existing_sections = supabase.table("note_sections").select("section_id", count="exact").eq("element_id", element_id).execute()
                    if getattr(existing_sections, "count", 0) and existing_sections.count > 0:
                        print("  [OK] Sections already stored, skipping")
                        continue
                except Exception:
                    pass
            
            # Parse into sections
            print("  Parsing note into sections...")
            sections = parse_note_into_sections(note_content)
            print(f"  Found {len(sections)} sections")
            
            if not sections:
                print("  WARNING: No sections found")
                continue
            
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
                notes_dir = Path(f"courses/{args.course}/output/notes")
                cost_tracker = get_tracker(course=args.course, notes_dir=notes_dir)
            except Exception as e:
                print(f"  WARNING: Could not import element cost tracker: {e}", file=sys.stderr)
                cost_tracker = None
            
            # Generate embeddings
            print("  Generating embeddings for sections...")
            embeddings, usage_data = generate_embeddings_for_sections(openai_client, sections)
            
            if not embeddings or len(embeddings) != len(sections):
                print("  ERROR: Failed to generate embeddings", file=sys.stderr)
                continue
            
            # Track token usage
            if cost_tracker and usage_data:
                cost_tracker.add_embedding(
                    element_id=element_id,
                    tokens=usage_data["tokens"],
                    operation="section_embeddings"
                )
                print(f"  Token usage: {usage_data['tokens']:,} tokens")
            
            # Store in database
            print("  Storing sections in database...")
            stored_count = store_sections_in_database(
                supabase,
                element_id,
                note_id,
                sections,
                embeddings
            )
            
            print(f"  [OK] Stored {stored_count} sections")
            total_sections += stored_count
            
            # Save cost tracker after each element
            if cost_tracker:
                cost_tracker.save()
        
        print(f"\n[OK] Parsed and stored {total_sections} sections total")
        
        # Print final cost summary
        if cost_tracker:
            totals = cost_tracker.get_totals()
            print(f"\n[OK] Cost tracking updated. Total: ${totals['total_cost']:.4f}")
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        lock.release()


if __name__ == "__main__":
    main()
