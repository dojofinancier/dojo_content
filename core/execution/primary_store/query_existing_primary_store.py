#!/usr/bin/env python3
"""
Query existing PrimaryStore chunks for a new element.
This runs BEFORE source discovery to identify existing relevant sources.

When processing element 1.2, we check if sources already ingested for 1.1 
(or other elements) might also be relevant to 1.2, avoiding duplicate ingestion.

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
    from .utils import LockFile, check_model_before_api_call, get_lock_path
except ImportError:
    utils_path = Path(__file__).parent
    sys.path.insert(0, str(utils_path))
    from utils import LockFile, check_model_before_api_call, get_lock_path

SCRIPT_NAME = "query_existing_primary_store"


def search_existing_primary_store_chunks(
    supabase: Client,
    openai_client: OpenAI,
    query_text: str,
    element_id: str,
    course: str = "erci",
    top_k: int = 20,
    similarity_threshold: float = 0.75
) -> List[Dict]:
    """
    Search existing PrimaryStore chunks using semantic search.
    Returns chunks that are relevant to the query but NOT yet linked to this element.
    
    Args:
        supabase: Supabase client
        openai_client: OpenAI client for embeddings
        query_text: Query text (element description + keywords)
        element_id: Target element ID (e.g., "1.2")
        course: Course identifier
        top_k: Number of chunks to return
        similarity_threshold: Minimum cosine similarity (0-1)
    
    Returns:
        List of relevant chunks with similarity scores and source info
    """
    # Generate query embedding
    try:
        response = openai_client.embeddings.create(
            model="text-embedding-3-small",
            input=query_text
        )
        query_embedding = response.data[0].embedding
    except Exception as e:
        print(f"  ERROR: Failed to generate embedding: {e}", file=sys.stderr)
        return []
    
    # Query using RPC function (filters out chunks already linked to this element)
    try:
        result = supabase.rpc(
            "match_primary_store_chunks",
            {
                "query_embedding": query_embedding,
                "match_course": course,
                "match_element_id": None,  # Don't filter by element - we want chunks NOT yet linked
                "match_tier": None,
                "match_threshold": similarity_threshold,
                "match_count": top_k * 2  # Get more, then filter
            }
        ).execute()
        
        chunks = result.data if result.data else []
        
        # Filter out chunks already linked to this element
        # Get all chunk_ids already linked to this element
        existing_links = supabase.table("chunk_elements").select("chunk_id").eq("element_id", element_id).execute()
        existing_chunk_ids = {link["chunk_id"] for link in (existing_links.data or [])}
        
        # Filter chunks
        filtered_chunks = [
            chunk for chunk in chunks
            if chunk.get("chunk_id") not in existing_chunk_ids
        ]
        
        return filtered_chunks[:top_k]
        
    except Exception as e:
        print(f"  ERROR: Semantic search failed: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return []


def group_chunks_by_source(chunks: List[Dict]) -> Dict[str, List[Dict]]:
    """Group chunks by source_id to identify reusable sources."""
    sources = {}
    for chunk in chunks:
        source_id = chunk.get("source_id")
        canonical_url = chunk.get("canonical_url", "")
        
        if source_id:
            if source_id not in sources:
                sources[source_id] = {
                    "source_id": source_id,
                    "canonical_url": canonical_url,
                    "title": chunk.get("title", ""),
                    "tier": chunk.get("tier", "C"),
                    "reliability_score": chunk.get("reliability_score"),
                    "chunks": [],
                    "max_similarity": 0.0,
                    "avg_similarity": 0.0
                }
            
            similarity = chunk.get("similarity_score", 0.0)
            sources[source_id]["chunks"].append({
                "chunk_id": chunk.get("chunk_id"),
                "similarity_score": similarity,
                "chunk_text_preview": chunk.get("chunk_text", "")[:200]
            })
            
            sources[source_id]["max_similarity"] = max(
                sources[source_id]["max_similarity"], 
                similarity
            )
    
    # Calculate average similarity for each source
    for source_id, source_data in sources.items():
        similarities = [c["similarity_score"] for c in source_data["chunks"]]
        source_data["avg_similarity"] = sum(similarities) / len(similarities) if similarities else 0.0
    
    return sources


def main():
    parser = argparse.ArgumentParser(description="Query existing PrimaryStore chunks for element reuse")
    parser.add_argument("--syllabus", required=True, help="Path to syllabus_elements.json")
    parser.add_argument("--output", required=True, help="Output JSON file path")
    parser.add_argument("--course", default="erci", help="Course name")
    parser.add_argument("--element", required=True, help="Element ID to process (e.g., '1.2')")
    parser.add_argument("--top-k", type=int, default=20, help="Number of chunks to retrieve")
    parser.add_argument("--similarity-threshold", type=float, default=0.75, help="Minimum similarity score (0-1)")
    parser.add_argument("--min-source-similarity", type=float, default=0.70, help="Minimum avg similarity for a source to be considered reusable")
    
    args = parser.parse_args()
    
    syllabus_path = Path(args.syllabus)
    output_path = Path(args.output)
    
    if not syllabus_path.exists():
        print(f"Error: Syllabus file not found: {syllabus_path}", file=sys.stderr)
        sys.exit(1)
    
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
        print("Error: OPENAI_API_KEY not set in environment", file=sys.stderr)
        sys.exit(1)
    openai_client = OpenAI(api_key=openai_key)
    
    # Check for lock file
    lock_path = get_lock_path(SCRIPT_NAME, output_path.parent)
    lock = LockFile(lock_path, SCRIPT_NAME)
    
    if not lock.acquire():
        print(f"Error: Script already running. Lock file: {lock_path}", file=sys.stderr)
        sys.exit(1)
    
    try:
        # Load syllabus
        with open(syllabus_path, 'r', encoding='utf-8') as f:
            syllabus_data = json.load(f)
        
        # Find the target element
        elements = syllabus_data.get("elements", [])
        target_element = next((e for e in elements if e.get("element_id") == args.element), None)
        
        if not target_element:
            print(f"Error: Element {args.element} not found in syllabus", file=sys.stderr)
            sys.exit(1)
        
        element_title = target_element.get("title", "")
        element_description = target_element.get("description", "")
        keywords_fr = target_element.get("keywords_fr", [])
        keywords_en = target_element.get("keywords_en", [])
        
        # Build query from element description and keywords
        query_parts = [element_description]
        query_parts.extend(keywords_fr[:5])
        query_parts.extend(keywords_en[:5])
        query_text = " ".join(query_parts)
        
        print(f"Querying existing PrimaryStore chunks for element {args.element}...")
        print(f"Element: {element_title[:60]}...")
        print(f"Similarity threshold: {args.similarity_threshold}")
        print(f"Top K: {args.top_k}\n")
        
        # Search existing chunks
        chunks = search_existing_primary_store_chunks(
            supabase,
            openai_client,
            query_text,
            args.element,
            course=args.course,
            top_k=args.top_k,
            similarity_threshold=args.similarity_threshold
        )
        
        print(f"Found {len(chunks)} relevant chunks not yet linked to element {args.element}")
        
        if chunks:
            avg_similarity = sum(c.get("similarity_score", 0) for c in chunks) / len(chunks)
            max_similarity = max(c.get("similarity_score", 0) for c in chunks)
            print(f"  Avg similarity: {avg_similarity:.3f}, Max: {max_similarity:.3f}")
        
        # Group chunks by source to identify reusable sources
        sources_by_id = group_chunks_by_source(chunks)
        
        # Filter sources by minimum similarity
        reusable_sources = {
            sid: sdata for sid, sdata in sources_by_id.items()
            if sdata["avg_similarity"] >= args.min_source_similarity
        }
        
        print(f"Found {len(reusable_sources)} reusable sources (avg similarity >= {args.min_source_similarity})")
        
        # Save results
        output_data = {
            "course": args.course,
            "element_id": args.element,
            "element_title": element_title,
            "queried_at": datetime.now().isoformat(),
            "query_text": query_text,
            "similarity_threshold": args.similarity_threshold,
            "min_source_similarity": args.min_source_similarity,
            "top_k": args.top_k,
            "chunks_found": len(chunks),
            "sources_found": len(sources_by_id),
            "reusable_sources": len(reusable_sources),
            "chunks": [
                {
                    "chunk_id": chunk.get("chunk_id"),
                    "source_id": chunk.get("source_id"),
                    "canonical_url": chunk.get("canonical_url"),
                    "similarity_score": round(chunk.get("similarity_score", 0), 4),
                    "chunk_text_preview": chunk.get("chunk_text", "")[:300]
                }
                for chunk in chunks
            ],
            "reusable_sources": [
                {
                    "source_id": sid,
                    "canonical_url": sdata["canonical_url"],
                    "title": sdata["title"],
                    "tier": sdata["tier"],
                    "reliability_score": float(sdata["reliability_score"]) if sdata["reliability_score"] else None,
                    "chunk_count": len(sdata["chunks"]),
                    "max_similarity": round(sdata["max_similarity"], 4),
                    "avg_similarity": round(sdata["avg_similarity"], 4),
                    "chunks": sdata["chunks"]
                }
                for sid, sdata in reusable_sources.items()
            ]
        }
        
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)
        
        print(f"\n[OK] Saved results to: {output_path}")
        print(f"  - {len(chunks)} relevant chunks found")
        print(f"  - {len(reusable_sources)} reusable sources identified")
        
        if reusable_sources:
            print(f"\nReusable sources:")
            for sid, sdata in list(reusable_sources.items())[:5]:
                print(f"  - {sdata['canonical_url'][:60]}... (avg similarity: {sdata['avg_similarity']:.3f}, {len(sdata['chunks'])} chunks)")
    
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        lock.release()


if __name__ == "__main__":
    main()
