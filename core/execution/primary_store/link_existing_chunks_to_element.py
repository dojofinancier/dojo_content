#!/usr/bin/env python3
"""
Link existing PrimaryStore chunks to a new element.
Used when existing chunks are found to be relevant to a new element.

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

# Import utilities
try:
    from .utils import LockFile, get_lock_path
except ImportError:
    utils_path = Path(__file__).parent
    sys.path.insert(0, str(utils_path))
    from utils import LockFile, get_lock_path

SCRIPT_NAME = "link_existing_chunks_to_element"


def link_chunks_to_element(
    supabase: Client,
    chunks: List[Dict],
    element_id: str,
    discovered_via: str = "semantic_search",
    relevance_score: Optional[float] = None
) -> int:
    """
    Link existing chunks to a new element via chunk_elements junction table.
    
    Args:
        supabase: Supabase client
        chunks: List of chunk dictionaries with chunk_id
        element_id: Element ID to link to
        discovered_via: How chunks were discovered ("semantic_search", "manual", etc.)
        relevance_score: Optional relevance score (if None, uses chunk similarity_score)
    
    Returns:
        Number of chunks successfully linked
    """
    if not chunks:
        return 0
    
    link_records = []
    for chunk in chunks:
        chunk_id = chunk.get("chunk_id")
        if not chunk_id:
            continue
        
        # Use provided relevance_score or chunk's similarity_score
        score = relevance_score
        if score is None:
            score = chunk.get("similarity_score")
            if score:
                score = float(score) * 100  # Convert 0-1 to 0-100
        
        link_records.append({
            "chunk_id": chunk_id,
            "element_id": element_id,
            "relevance_score": score,
            "discovered_via": discovered_via
        })
    
    if not link_records:
        return 0
    
    try:
        # Use upsert to handle duplicates gracefully
        result = supabase.table("chunk_elements").upsert(
            link_records,
            on_conflict="chunk_id,element_id"
        ).execute()
        
        return len(link_records)
    except Exception as e:
        print(f"  ERROR: Failed to link chunks: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return 0


def link_sources_to_element(
    supabase: Client,
    sources: List[Dict],
    element_id: str
) -> int:
    """
    Link existing sources to a new element via element_sources junction table.
    
    Args:
        supabase: Supabase client
        sources: List of source dictionaries with source_id or canonical_url
        element_id: Element ID to link to
    
    Returns:
        Number of sources successfully linked
    """
    if not sources:
        return 0
    
    link_records = []
    for source in sources:
        source_id = source.get("source_id")
        canonical_url = source.get("canonical_url", "")
        
        if not source_id and not canonical_url:
            continue
        
        # Try to find source_id from canonical_url if not provided
        if not source_id and canonical_url:
            try:
                existing = supabase.table("sources").select("source_id").eq("canonical_url", canonical_url).execute()
                if existing.data:
                    source_id = existing.data[0]["source_id"]
            except:
                pass
        
        if source_id:
            link_records.append({
                "element_id": element_id,
                "source_id": source_id,
                "coverage_score": source.get("avg_similarity")  # Use similarity as coverage score
            })
    
    if not link_records:
        return 0
    
    try:
        # Use upsert to handle duplicates gracefully
        result = supabase.table("element_sources").upsert(
            link_records,
            on_conflict="element_id,source_id"
        ).execute()
        
        return len(link_records)
    except Exception as e:
        print(f"  ERROR: Failed to link sources: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return 0


def main():
    parser = argparse.ArgumentParser(description="Link existing chunks/sources to a new element")
    parser.add_argument("--query-results", required=True, help="Path to query_existing_primary_store.json results")
    parser.add_argument("--element", required=True, help="Element ID to link to (e.g., '1.2')")
    parser.add_argument("--discovered-via", default="semantic_search", help="How chunks were discovered")
    
    args = parser.parse_args()
    
    query_results_path = Path(args.query_results)
    
    if not query_results_path.exists():
        print(f"Error: Query results file not found: {query_results_path}", file=sys.stderr)
        sys.exit(1)
    
    # Get Supabase credentials
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_KEY")
    
    if not supabase_url or not supabase_key:
        print("Error: SUPABASE_URL and SUPABASE_KEY must be set in environment", file=sys.stderr)
        sys.exit(1)
    
    supabase = create_client(supabase_url, supabase_key)
    
    # Check for lock file
    lock_path = get_lock_path(SCRIPT_NAME, query_results_path.parent)
    lock = LockFile(lock_path, SCRIPT_NAME)
    
    if not lock.acquire():
        print(f"Error: Script already running. Lock file: {lock_path}", file=sys.stderr)
        sys.exit(1)
    
    try:
        # Load query results
        with open(query_results_path, 'r', encoding='utf-8') as f:
            query_data = json.load(f)
        
        chunks = query_data.get("chunks", [])
        reusable_sources = query_data.get("reusable_sources", [])
        
        print(f"Linking existing content to element {args.element}...")
        print(f"  Chunks to link: {len(chunks)}")
        print(f"  Sources to link: {len(reusable_sources)}\n")
        
        # Link chunks to element
        chunks_linked = 0
        if chunks:
            chunks_linked = link_chunks_to_element(
                supabase,
                chunks,
                args.element,
                discovered_via=args.discovered_via
            )
            print(f"[OK] Linked {chunks_linked} chunks to element {args.element}")
        
        # Link sources to element
        sources_linked = 0
        if reusable_sources:
            sources_linked = link_sources_to_element(
                supabase,
                reusable_sources,
                args.element
            )
            print(f"[OK] Linked {sources_linked} sources to element {args.element}")
        
        print(f"\n[OK] Summary:")
        print(f"  Chunks linked: {chunks_linked}/{len(chunks)}")
        print(f"  Sources linked: {sources_linked}/{len(reusable_sources)}")
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        lock.release()


if __name__ == "__main__":
    main()
