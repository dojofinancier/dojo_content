#!/usr/bin/env python3
"""
Export all search queries from database to a single JSON file.
Removes duplicates and organizes by element.
"""

import json
import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, List

# Add core directory to path
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))

try:
    from supabase import create_client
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


def export_queries(output_path: Path, course: str = "erci"):
    """Export all queries from database to JSON, removing duplicates."""
    
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_KEY")
    
    if not supabase_url or not supabase_key:
        print("Error: SUPABASE_URL and SUPABASE_KEY must be set in environment", file=sys.stderr)
        sys.exit(1)
    
    supabase = create_client(supabase_url, supabase_key)
    
    # Fetch all queries
    print("Fetching queries from database...")
    response = supabase.table("search_queries").select("*").order("element_id").order("created_at").execute()
    
    queries_data = response.data if hasattr(response, 'data') else []
    
    if not queries_data:
        print("Warning: No queries found in database", file=sys.stderr)
        return
    
    print(f"Found {len(queries_data)} total query records")
    
    # Deduplicate: keep only unique (element_id, query) pairs, preferring most recent
    seen = {}
    unique_queries = []
    
    for query_entry in queries_data:
        element_id = query_entry.get("element_id", "")
        query_text = query_entry.get("query", "").strip()
        
        if not element_id or not query_text:
            continue
        
        # Create a key for deduplication (case-insensitive)
        key = (element_id.lower(), query_text.lower())
        
        # If we haven't seen this combination, or this one is newer, keep it
        if key not in seen:
            seen[key] = query_entry
            unique_queries.append(query_entry)
        else:
            # Compare timestamps - keep the most recent
            existing_time = seen[key].get("created_at", "")
            new_time = query_entry.get("created_at", "")
            if new_time > existing_time:
                # Replace the existing one
                unique_queries.remove(seen[key])
                seen[key] = query_entry
                unique_queries.append(query_entry)
    
    print(f"Deduplicated to {len(unique_queries)} unique queries")
    
    # Organize by element
    queries_by_element = {}
    for query_entry in unique_queries:
        element_id = query_entry.get("element_id", "")
        if element_id not in queries_by_element:
            queries_by_element[element_id] = []
        queries_by_element[element_id].append({
            "query": query_entry.get("query", ""),
            "language": query_entry.get("language", "fr"),
            "created_at": query_entry.get("created_at", "")
        })
    
    # Create output structure
    output_data = {
        "course": course,
        "exported_at": datetime.now().isoformat(),
        "total_queries": len(unique_queries),
        "elements_count": len(queries_by_element),
        "queries_by_element": queries_by_element,
        "all_queries": [
            {
                "element_id": q.get("element_id", ""),
                "query": q.get("query", ""),
                "language": q.get("language", "fr"),
                "created_at": q.get("created_at", "")
            }
            for q in unique_queries
        ]
    }
    
    # Save to JSON
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(output_data, f, indent=2, ensure_ascii=False)
    
    print(f"\n[OK] Exported {len(unique_queries)} unique queries")
    print(f"[OK] Saved to: {output_path}")
    
    # Summary
    print(f"\nQueries per element:")
    for element_id in sorted(queries_by_element.keys()):
        count = len(queries_by_element[element_id])
        print(f"  {element_id}: {count} queries")


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Export all search queries to JSON")
    parser.add_argument("--output", required=True, help="Output JSON file path")
    parser.add_argument("--course", default="erci", help="Course name")
    
    args = parser.parse_args()
    
    output_path = Path(args.output)
    export_queries(output_path, args.course)
