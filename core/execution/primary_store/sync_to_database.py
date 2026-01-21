#!/usr/bin/env python3
"""
Sync syllabus elements from JSON to database (or vice versa).
Keeps JSON and database in sync.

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

# Try to load dotenv
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import os


def sync_json_to_db(json_path: Path, supabase: Client, course: str) -> Dict:
    """Sync elements from JSON file to database."""
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    elements = data.get("elements", [])
    
    print(f"Syncing {len(elements)} elements from JSON to database...")
    
    synced = 0
    errors = 0
    
    for element in elements:
        try:
            # Prepare element for database
            db_element = {
                "element_id": element.get("element_id"),
                "section_id": element.get("section_id"),
                "section_title": element.get("section_title"),
                "title": element.get("title"),
                "description": element.get("description"),
                "cognitive_level": element.get("cognitive_level"),
                "sub_points": json.dumps(element.get("sub_points", [])) if element.get("sub_points") else None,
                "keywords_fr": element.get("keywords_fr", []),
                "keywords_en": element.get("keywords_en", []),
                "exam_weight": element.get("exam_weight"),
                "status": element.get("status", "todo"),
                "coverage_score": element.get("coverage_score"),
                "updated_at": datetime.now().isoformat()
            }
            
            # Remove None values
            db_element = {k: v for k, v in db_element.items() if v is not None}
            
            # Upsert
            supabase.table("syllabus_elements").upsert(db_element).execute()
            synced += 1
            
        except Exception as e:
            print(f"  ERROR syncing {element.get('element_id')}: {e}", file=sys.stderr)
            errors += 1
    
    return {
        "synced": synced,
        "errors": errors,
        "total": len(elements)
    }


def sync_db_to_json(supabase: Client, json_path: Path, course: str) -> Dict:
    """Sync elements from database to JSON file."""
    print("Loading elements from database...")
    
    try:
        result = supabase.table("syllabus_elements").select("*").order("element_id").execute()
        elements = result.data
        
        # Convert database format to JSON format
        json_elements = []
        for db_element in elements:
            json_element = {
                "element_id": db_element.get("element_id"),
                "section_id": db_element.get("section_id"),
                "section_title": db_element.get("section_title"),
                "title": db_element.get("title"),
                "description": db_element.get("description"),
                "cognitive_level": db_element.get("cognitive_level"),
                "sub_points": json.loads(db_element.get("sub_points")) if isinstance(db_element.get("sub_points"), str) else db_element.get("sub_points", []),
                "keywords_fr": db_element.get("keywords_fr", []),
                "keywords_en": db_element.get("keywords_en", []),
                "exam_weight": db_element.get("exam_weight"),
                "status": db_element.get("status", "todo"),
                "coverage_score": db_element.get("coverage_score")
            }
            json_elements.append(json_element)
        
        # Create output structure
        output_data = {
            "course": course,
            "syllabus_version": "Janvier 2025",
            "source": "database",
            "synced_at": datetime.now().isoformat(),
            "total_elements": len(json_elements),
            "elements": json_elements
        }
        
        # Save to JSON
        json_path.parent.mkdir(parents=True, exist_ok=True)
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)
        
        return {
            "synced": len(json_elements),
            "errors": 0,
            "total": len(json_elements)
        }
        
    except Exception as e:
        print(f"ERROR: Failed to sync from database: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return {
            "synced": 0,
            "errors": 1,
            "total": 0
        }


def main():
    parser = argparse.ArgumentParser(description="Sync syllabus elements between JSON and database")
    parser.add_argument("--json", required=True, help="Path to syllabus_elements.json")
    parser.add_argument("--direction", choices=["json-to-db", "db-to-json", "both"], default="json-to-db",
                       help="Sync direction")
    parser.add_argument("--course", default="erci", help="Course name")
    
    args = parser.parse_args()
    
    json_path = Path(args.json)
    
    # Get Supabase credentials
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_KEY")
    
    if not supabase_url or not supabase_key:
        print("Error: SUPABASE_URL and SUPABASE_KEY must be set in environment", file=sys.stderr)
        sys.exit(1)
    
    supabase = create_client(supabase_url, supabase_key)
    
    if args.direction in ["json-to-db", "both"]:
        if not json_path.exists():
            print(f"Error: JSON file not found: {json_path}", file=sys.stderr)
            sys.exit(1)
        
        result = sync_json_to_db(json_path, supabase, args.course)
        print(f"\n✓ Synced {result['synced']} elements to database")
        if result['errors'] > 0:
            print(f"✗ {result['errors']} errors")
    
    if args.direction in ["db-to-json", "both"]:
        result = sync_db_to_json(supabase, json_path, args.course)
        print(f"\n✓ Synced {result['synced']} elements from database to JSON")
        print(f"✓ Saved to: {json_path}")
        if result['errors'] > 0:
            print(f"✗ {result['errors']} errors")


if __name__ == "__main__":
    main()
